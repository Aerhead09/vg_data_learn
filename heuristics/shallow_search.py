"""
Selective UCB1 Information-Set MCTS Search (Phase 3C+)
======================================================
Fair Information-Set (determinized hidden-deck) UCB1 Monte Carlo Tree Search
built on top of `VanguardGameEngine.clone_state()`, `VanguardStepEnv`, and
trained `StateValueModel` (`DEFAULT_STATE_VALUE_MODEL` loaded from
`data/models/state_value_weights.json`).

Properties:
- Fair: determinizes (shuffles) hidden deck zones on every simulation with a
  local deterministic seed so search never peeks at true top-deck cards.
- Isolated: never mutates the live game state, live RNG, or telemetry.
- Selective & Adaptive: skips search immediately when <=1 legal action exists;
  scales iteration budget adaptively (default 8-16 iterations) based on
  branching factor, turn stage, and lethal/damage urgency.
- Extensible: supports Battle Phase SO-ISMCTS (availability-aware UCB1),
  optional 1-turn lookahead (`lookahead_turns=1`), and opt-in Guard Step
  macro search (`choose_best_guard_plan`).
"""

from __future__ import annotations

import math
import random
from typing import Any, Dict, List, Optional, Sequence, Tuple

from core.models import PlayerState, UnitState
from core.state_env import BattleAction, GuardAction, VanguardStepEnv
from heuristics.state_value import DEFAULT_STATE_VALUE_MODEL, StateValueModel
from heuristics.universal_guard import GuardPlan


class _ISMCTSNode:
    """Single-Observer Information-Set MCTS node keyed by canonical BattleAction."""

    __slots__ = ("action", "parent", "children", "visits", "avail_count", "total_value")

    def __init__(
        self,
        action: Optional[BattleAction] = None,
        parent: Optional["_ISMCTSNode"] = None,
    ):
        self.action = action
        self.parent = parent
        self.children: Dict[BattleAction, "_ISMCTSNode"] = {}
        self.visits: int = 0
        self.avail_count: int = 0
        self.total_value: float = 0.0

    @property
    def mean_value(self) -> float:
        return (self.total_value / self.visits) if self.visits > 0 else 0.0


def _battle_action_tie_key(act: Optional[BattleAction]) -> Tuple[int, int]:
    """Canonical tie-break: FL -> FR -> VC, boost=True over False."""
    if act is None:
        return (-1, -1)
    slot_tie = {"FL": 2, "FR": 1, "VC": 0}.get(act.slot or "", -1)
    boost_tie = 1 if act.boost else 0
    return (slot_tie, boost_tie)


def _ucb1_score(
    total_value: float,
    visits: int,
    avail_count: int,
    exploration_c: float,
) -> float:
    if visits <= 0:
        return float("inf")
    mean_v = total_value / visits
    avail = max(1, avail_count)
    return mean_v + exploration_c * math.sqrt(math.log(avail) / visits)


def compute_adaptive_budget(
    game: Any,
    p: PlayerState,
    num_legal_actions: int,
    *,
    min_iterations: int = 8,
    max_iterations: int = 16,
    iterations: Optional[int] = None,
) -> int:
    """
    Computes adaptive ISMCTS simulation budget:
    - 0 simulations when <= 1 legal action exists (fast-path bypass).
    - Scales smoothly within `[min_iterations, max_iterations]` (default 8-16)
      according to branching factor, lethal/damage urgency, and turn stage.
    """
    if num_legal_actions <= 1:
        return 0
    if iterations is not None:
        return max(1, int(iterations))

    lo = max(1, int(min_iterations))
    hi = max(lo, int(max_iterations))
    span = hi - lo

    opp = game.opponent_of(p)
    opp_dmg = len(opp.damage)
    self_dmg = len(p.damage)
    turn = int(getattr(game, "turn", 1))

    # Urgency score in [0, 4] mapped linearly onto [lo, hi]
    urgency = 0
    if num_legal_actions >= 3:
        urgency += 1
    if num_legal_actions >= 5:
        urgency += 1
    if opp_dmg >= 4 or self_dmg >= 4:
        urgency += 1
    if turn >= 5:
        urgency += 1

    budget = lo + int(round((span * urgency) / 4.0))
    # Guarantee every root action can be explored at least once when hi allows
    budget = max(budget, min(hi, num_legal_actions))
    return max(lo, min(hi, budget))


def _get_policy_default_battle_action(
    game: Any,
    orchestrator: Any,
    p: PlayerState,
    legal: Sequence[BattleAction],
) -> Optional[BattleAction]:
    """Queries the base policy's recommended `(slot, boost)` attack as a zero-cost prior."""
    pol = orchestrator.policy_for(p)
    slot = pol.pick_next_attacker_slot(p)
    if slot is None:
        return None
    u = p.vc if slot == "VC" else p.rc.get(slot)
    if u is None:
        return None
    back_slot = {"FL": "BL", "VC": "BC", "FR": "BR"}[slot]
    back_u = p.rc.get(back_slot)
    want_boost = bool(
        back_u is not None
        and not back_u.rested
        and game.can_unit_boost(p, back_u)
        and pol.should_boost_attack(p, slot, u, back_u)
    )
    exact = BattleAction(kind="ATTACK", slot=slot, boost=want_boost)
    if exact in legal:
        return exact
    for act in legal:
        if act.slot == slot:
            return act
    return None


class ShallowBattleSearch:
    """Stateless selective UCB1 Information-Set MCTS planner for Battle & Guard Steps."""

    @staticmethod
    def search_battle_action_with_stats(
        game: Any,
        orchestrator: Any,
        p: PlayerState,
        *,
        rollouts_per_action: int = 2,
        min_iterations: int = 8,
        max_iterations: int = 16,
        iterations: Optional[int] = None,
        exploration_c: float = 0.7,
        lookahead_turns: int = 0,
        value_model: StateValueModel = DEFAULT_STATE_VALUE_MODEL,
    ) -> Tuple[Optional[BattleAction], Dict[str, Any]]:
        """
        Runs fair, CRN-paired availability-aware UCB1 SO-ISMCTS over legal `ATTACK`
        actions in the current Battle Phase and returns `(best_action, search_stats)`.
        """
        _ = rollouts_per_action  # Retained for backward-compatible caller signatures
        env = VanguardStepEnv(game, orchestrator)
        legal = [a for a in env.get_legal_battle_actions(p) if a.kind == "ATTACK"]
        if not legal:
            return None, {"iterations": 0, "legal_actions": 0, "action_stats": {}}
        if len(legal) == 1:
            return legal[0], {"iterations": 0, "legal_actions": 1, "action_stats": {}}

        default_act = _get_policy_default_battle_action(game, orchestrator, p, legal)
        # Order root legal actions with policy prior first for clean initial exploration
        ordered_legal = list(legal)
        if default_act is not None and default_act in ordered_legal:
            ordered_legal.remove(default_act)
            ordered_legal.insert(0, default_act)

        n_iters = compute_adaptive_budget(
            game,
            p,
            len(ordered_legal),
            min_iterations=min_iterations,
            max_iterations=max_iterations,
            iterations=iterations,
        )
        opp = game.opponent_of(p)
        p_bias = 1 if p.key == "p1" else 2
        base_seed = (
            (int(getattr(game, "turn", 1)) * 10007)
            + (int(getattr(p, "battles_this_turn", 0)) * 977)
            + (len(p.hand) * 31)
            + (len(opp.damage) * 13)
            + (len(p.damage) * 7)
            + (len(p.deck) * 5)
            + (len(opp.deck) * 3)
            + p_bias
        )

        root = _ISMCTSNode()
        c_exp = max(0.0, float(exploration_c))
        horizon = max(0, int(lookahead_turns))

        for it in range(n_iters):
            # Step 1: Select root action first so paired CRN determinizations share identical
            # deck shuffles per visit index across competing root arms (huge variance reduction).
            for act in ordered_legal:
                ch = root.children.get(act)
                if ch is not None:
                    ch.avail_count += 1

            unexpanded_root = [act for act in ordered_legal if act not in root.children]
            if unexpanded_root:
                root_act = unexpanded_root[0]
                root_child = _ISMCTSNode(action=root_act, parent=root)
                root_child.avail_count = 1
                root.children[root_act] = root_child
                expanded_at_root = True
            else:
                root_child = max(
                    (root.children[act] for act in ordered_legal),
                    key=lambda ch: (
                        round(
                            _ucb1_score(ch.total_value, ch.visits, ch.avail_count, c_exp)
                            + (0.04 if ch.action == default_act else 0.0),
                            8,
                        ),
                        1 if ch.action == default_act else 0,
                        _battle_action_tie_key(ch.action),
                    ),
                )
                root_act = root_child.action  # type: ignore[assignment]
                expanded_at_root = False

            # Fair CRN-paired determinization seed: visit #k of any root arm sees the same fair shuffle
            pair_idx = root_child.visits
            it_seed = base_seed + pair_idx * 1013
            sim_env = env.clone(rng_seed=it_seed)
            sim_game = sim_env.game
            sim_p = sim_game.players[p.key]
            sim_env.disable_nested_search()
            sim_env.determinize_hidden_decks(random.Random(it_seed + 7919))

            visited: List[_ISMCTSNode] = [root, root_child]
            _rew, done, _info = sim_env.step_battle(sim_p, root_act)

            # Deeper SO-ISMCTS tree selection & expansion for subsequent battles in this phase
            node = root_child
            depth = 1
            while not expanded_at_root and not done and depth < 6:
                cur_legal = [
                    a for a in sim_env.get_legal_battle_actions(sim_p) if a.kind == "ATTACK"
                ]
                if not cur_legal:
                    break

                for act in cur_legal:
                    ch = node.children.get(act)
                    if ch is not None:
                        ch.avail_count += 1

                unexpanded = [act for act in cur_legal if act not in node.children]
                if unexpanded:
                    chosen_act = unexpanded[0]
                    child = _ISMCTSNode(action=chosen_act, parent=node)
                    child.avail_count = 1
                    node.children[chosen_act] = child
                    visited.append(child)
                    _rew, done, _info = sim_env.step_battle(sim_p, chosen_act)
                    break

                best_child = max(
                    (node.children[act] for act in cur_legal),
                    key=lambda ch: (
                        round(_ucb1_score(ch.total_value, ch.visits, ch.avail_count, c_exp), 8),
                        _battle_action_tie_key(ch.action),
                    ),
                )
                node = best_child
                visited.append(node)
                _rew, done, _info = sim_env.step_battle(sim_p, node.action)  # type: ignore[arg-type]
                depth += 1

            # Rollout remainder of Battle Phase (+ optional 1-turn lookahead)
            if not done:
                sim_env.rollout_to_horizon(p.key, lookahead_turns=horizon)

            val = float(value_model.evaluate_state(sim_game, sim_p))
            for vn in visited:
                vn.visits += 1
                vn.total_value += val

        # Robust prior-calibrated selection: require consistent UCB1 visit majority
        # and a meaningful V(state) gain to override the archetype policy's default action
        default_ch = root.children.get(default_act) if default_act is not None else None
        default_vis = default_ch.visits if default_ch is not None else 0
        default_val = default_ch.mean_value if (default_ch is not None and default_vis > 0) else -1e9
        min_override_visits = max(3, default_vis)
        override_margin = 0.035

        best_action: Optional[BattleAction] = None
        best_rank: Tuple[int, int, float, Tuple[int, int]] = (-1, -1, -1e9, (-1, -1))
        action_stats: Dict[BattleAction, Dict[str, float]] = {}

        for act in ordered_legal:
            ch = root.children.get(act)
            vis = ch.visits if ch is not None else 0
            mean_v = ch.mean_value if ch is not None else 0.0
            action_stats[act] = {
                "visits": float(vis),
                "mean_value": round(mean_v, 6),
                "avail_count": float(ch.avail_count if ch is not None else 0),
            }
            beats_prior = (
                act == default_act
                or default_act is None
                or (vis >= min_override_visits and mean_v > default_val + override_margin)
            )
            rank = (
                1 if beats_prior else 0,
                vis if act != default_act else max(vis, min_override_visits),
                round(mean_v + (override_margin if act == default_act else 0.0), 6),
                _battle_action_tie_key(act),
            )
            if rank > best_rank:
                best_rank = rank
                best_action = act

        return best_action, {
            "iterations": n_iters,
            "legal_actions": len(ordered_legal),
            "root_visits": root.visits,
            "lookahead_turns": horizon,
            "default_action": default_act,
            "action_stats": action_stats,
        }

    @staticmethod
    def choose_best_battle_action(
        game: Any,
        orchestrator: Any,
        p: PlayerState,
        *,
        rollouts_per_action: int = 2,
        min_iterations: int = 8,
        max_iterations: int = 16,
        iterations: Optional[int] = None,
        exploration_c: float = 0.7,
        lookahead_turns: int = 0,
        value_model: StateValueModel = DEFAULT_STATE_VALUE_MODEL,
    ) -> Optional[BattleAction]:
        """
        Evaluates legal `ATTACK` actions in the current Battle Phase via fair
        UCB1 Information-Set MCTS and returns the highest-confidence `BattleAction`
        (or `None` when no attack is legal).
        """
        best_action, _stats = ShallowBattleSearch.search_battle_action_with_stats(
            game,
            orchestrator,
            p,
            rollouts_per_action=rollouts_per_action,
            min_iterations=min_iterations,
            max_iterations=max_iterations,
            iterations=iterations,
            exploration_c=exploration_c,
            lookahead_turns=lookahead_turns,
            value_model=value_model,
        )
        return best_action

    @staticmethod
    def search_guard_plan_with_stats(
        game: Any,
        orchestrator: Any,
        *,
        attacker_p: PlayerState,
        defender_p: PlayerState,
        attacker_unit: UnitState,
        atk_power: int,
        cur_def_power: int,
        atk_crit: int,
        atk_drive: int,
        candidate_plans: Sequence[GuardPlan],
        min_iterations: int = 8,
        max_iterations: int = 16,
        iterations: Optional[int] = None,
        exploration_c: float = 0.7,
        lookahead_turns: int = 0,
        value_model: StateValueModel = DEFAULT_STATE_VALUE_MODEL,
    ) -> Tuple[GuardPlan, Dict[str, Any]]:
        """
        Selective fair UCB1 ISMCTS over macro Guard Step plans (`no_guard`,
        `1-to-pass`, `2-to-pass`, `3-to-pass`, `pg`). Returns `(best_plan, stats)`.
        """
        if not candidate_plans:
            raise ValueError("candidate_plans must be non-empty")
        if len(candidate_plans) == 1:
            return candidate_plans[0], {"iterations": 0, "candidates": 1, "plan_stats": []}

        n_iters = compute_adaptive_budget(
            game,
            defender_p,
            len(candidate_plans),
            min_iterations=min_iterations,
            max_iterations=max_iterations,
            iterations=iterations,
        )

        env = VanguardStepEnv(game, orchestrator)
        base_seed = (
            (int(getattr(game, "turn", 1)) * 10009)
            + (int(getattr(attacker_p, "battles_this_turn", 0)) * 983)
            + (len(defender_p.hand) * 37)
            + (len(defender_p.damage) * 19)
            + (atk_power // 1000)
            + (1 if defender_p.key == "p1" else 2)
        )

        k = len(candidate_plans)
        visits = [0] * k
        total_vals = [0.0] * k
        c_exp = max(0.0, float(exploration_c))
        horizon = max(0, int(lookahead_turns))

        for it in range(n_iters):
            if it < k:
                arm = it
            else:
                arm = max(
                    range(k),
                    key=lambda idx: (
                        round(
                            _ucb1_score(total_vals[idx], visits[idx], it, c_exp)
                            + (0.04 if idx == 0 else 0.0),
                            8,
                        ),
                        -idx,  # Prefer higher-ranked UniversalGuardSolver prior on ties
                    ),
                )

            plan = candidate_plans[arm]
            g_act = GuardAction(
                mode=plan.mode,
                pass_level=plan.pass_level,
                needed_shield=plan.needed_shield,
            )

            # Fair CRN-paired determinization: visit #m of each guard arm shares the same fair shuffle
            pair_idx = visits[arm]
            it_seed = base_seed + pair_idx * 1031
            sim_env = env.clone(rng_seed=it_seed)
            sim_env.disable_nested_search()
            sim_env.determinize_hidden_decks(random.Random(it_seed + 7919))

            sim_env.step_guard_and_rollout(
                attacker_p.key,
                defender_p.key,
                g_act,
                atk_power=atk_power,
                cur_def_power=cur_def_power,
                atk_crit=atk_crit,
                atk_drive=atk_drive,
                lookahead_turns=horizon,
            )

            sim_def = sim_env.game.players[defender_p.key]
            val = float(value_model.evaluate_state(sim_env.game, sim_def))
            visits[arm] += 1
            total_vals[arm] += val

        prior_vis = visits[0]
        prior_val = total_vals[0] / max(1, prior_vis)
        min_override_vis = max(3, prior_vis)
        guard_margin = 0.035
        best_idx = max(
            range(k),
            key=lambda idx: (
                1 if (idx == 0 or (visits[idx] >= min_override_vis and (total_vals[idx] / visits[idx]) > prior_val + guard_margin)) else 0,
                visits[idx] if idx != 0 else max(visits[idx], min_override_vis),
                round((total_vals[idx] / max(1, visits[idx])) + (guard_margin if idx == 0 else 0.0), 6),
                -idx,
            ),
        )
        plan_stats = [
            {
                "mode": p.mode,
                "pass_level": p.pass_level,
                "needed_shield": p.needed_shield,
                "visits": visits[i],
                "mean_value": round(total_vals[i] / max(1, visits[i]), 6),
            }
            for i, p in enumerate(candidate_plans)
        ]
        return candidate_plans[best_idx], {
            "iterations": n_iters,
            "candidates": k,
            "lookahead_turns": horizon,
            "plan_stats": plan_stats,
        }

    @staticmethod
    def choose_best_guard_plan(
        game: Any,
        orchestrator: Any,
        *,
        attacker_p: PlayerState,
        defender_p: PlayerState,
        attacker_unit: UnitState,
        atk_power: int,
        cur_def_power: int,
        atk_crit: int,
        atk_drive: int,
        candidate_plans: Sequence[GuardPlan],
        min_iterations: int = 8,
        max_iterations: int = 16,
        iterations: Optional[int] = None,
        exploration_c: float = 0.7,
        lookahead_turns: int = 0,
        value_model: StateValueModel = DEFAULT_STATE_VALUE_MODEL,
    ) -> GuardPlan:
        """Selects the highest-value macro `GuardPlan` via fair UCB1 ISMCTS."""
        best_plan, _stats = ShallowBattleSearch.search_guard_plan_with_stats(
            game,
            orchestrator,
            attacker_p=attacker_p,
            defender_p=defender_p,
            attacker_unit=attacker_unit,
            atk_power=atk_power,
            cur_def_power=cur_def_power,
            atk_crit=atk_crit,
            atk_drive=atk_drive,
            candidate_plans=candidate_plans,
            min_iterations=min_iterations,
            max_iterations=max_iterations,
            iterations=iterations,
            exploration_c=exploration_c,
            lookahead_turns=lookahead_turns,
            value_model=value_model,
        )
        return best_plan


# Explicit alias for readability in search/experiment scripts
UCB1ISMCTS = ShallowBattleSearch
