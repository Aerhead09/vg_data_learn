"""
Shallow Battle Phase Lookahead Search (Phase 3C)
================================================
Information-Set (determinized) 1-battle-phase lookahead search over legal
`(slot, boost)` attack actions using `VanguardGameEngine.clone_state()`,
`VanguardStepEnv`, and `StateValueModel` (`V(state)`).

Properties:
- Fair: determinizes (shuffles) hidden deck zones on each cloned rollout with a
  local deterministic seed so the searcher never peeks at true top-deck cards.
- Isolated: never mutates the live game state, live RNG, or telemetry.
- Bounded: evaluates only distinct legal attack choices with a configurable
  rollout budget (`rollouts_per_action`, default 2) for fast CPU execution.
"""

from __future__ import annotations

import random
from typing import Any, List, Optional, Tuple

from core.models import PlayerState
from core.state_env import BattleAction, VanguardStepEnv
from heuristics.state_value import DEFAULT_STATE_VALUE_MODEL, StateValueModel


class ShallowBattleSearch:
    """Stateless determinized shallow lookahead planner for Battle Phase."""

    @staticmethod
    def choose_best_battle_action(
        game: Any,
        orchestrator: Any,
        p: PlayerState,
        *,
        rollouts_per_action: int = 2,
        value_model: StateValueModel = DEFAULT_STATE_VALUE_MODEL,
    ) -> Optional[BattleAction]:
        """
        Evaluates all legal `ATTACK` actions in the current Battle Phase via
        determinized battle-phase rollouts and returns the highest-value `BattleAction`
        (or `None` when no attack is legal).
        """
        env = VanguardStepEnv(game, orchestrator)
        legal = [a for a in env.get_legal_battle_actions(p) if a.kind == "ATTACK"]
        if not legal:
            return None
        if len(legal) == 1:
            return legal[0]

        n_rollouts = max(1, int(rollouts_per_action))
        base_seed = (
            (game.turn * 10007)
            + (getattr(p, "battles_this_turn", 0) * 977)
            + (len(p.hand) * 31)
            + (len(game.opponent_of(p).damage) * 13)
        )

        best_action: Optional[BattleAction] = None
        best_key: Tuple[float, int, int] = (-1e9, -1, -1)

        for act_idx, act in enumerate(legal):
            total_val = 0.0
            for r_idx in range(n_rollouts):
                r_seed = base_seed + act_idx * 101 + r_idx * 17
                sim_env = env.clone(rng_seed=r_seed)
                sim_game = sim_env.game
                sim_p = sim_game.players[p.key]
                sim_opp = sim_game.opponent_of(sim_p)

                # Guard against nested search recursion inside rollouts
                setattr(sim_p, "_in_shallow_search", True)
                setattr(sim_opp, "_in_shallow_search", True)

                # Fair ISMCTS determinization: shuffle hidden decks on the clone
                det_rng = random.Random(r_seed + 7919)
                det_rng.shuffle(sim_p.deck)
                det_rng.shuffle(sim_opp.deck)

                _rew, done, _info = sim_env.step_battle(sim_p, act)
                if not done:
                    sim_env.rollout_rest_of_battle_phase(sim_p)

                total_val += value_model.evaluate_state(sim_game, sim_p)

            avg_val = total_val / n_rollouts
            # Deterministic tie-break: prefer FL -> FR -> VC, boost=True over False
            slot_tie = {"FL": 2, "FR": 1, "VC": 0}.get(act.slot or "", -1)
            boost_tie = 1 if act.boost else 0
            cand_key = (round(avg_val, 6), slot_tie, boost_tie)
            if cand_key > best_key:
                best_key = cand_key
                best_action = act

        return best_action
