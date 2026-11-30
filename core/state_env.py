"""
Step-Based RL / Tree-Search Environment Wrapper (Phase 3B)
==========================================================
Provides a clean `clone() -> get_legal_actions() -> step(action)` interface
on top of `VanguardGameEngine` and `HeuristicPolicyEngine` without breaking
the high-throughput procedural `run_full_game()` loop used by `run.py` and `run_ga.py`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from core.engine import VanguardGameEngine
from core.models import PlayerState, UnitState
from core.orchestrator import HeuristicPolicyEngine


@dataclass(frozen=True)
class BattleAction:
    """Discrete decision action during Battle Phase."""

    kind: str  # "ATTACK" or "END_BATTLE"
    slot: Optional[str] = None  # "FL", "FR", "VC"
    boost: bool = True


class VanguardStepEnv:
    """
    Lightweight `clone / get_legal_actions / step` wrapper focused on Battle Phase
    decision points (extensible to Main/Guard decision points).
    """

    def __init__(
        self,
        game: VanguardGameEngine,
        orchestrator: Optional[HeuristicPolicyEngine] = None,
    ):
        self.game = game
        self.orchestrator = orchestrator if orchestrator is not None else HeuristicPolicyEngine(game)

    def clone(self, rng_seed: Optional[int] = None) -> "VanguardStepEnv":
        cloned_game = self.game.clone_state(rng_seed=rng_seed)
        cloned_orch = HeuristicPolicyEngine(cloned_game, state_logger=None)
        cloned_orch._vg_grade_at_turn_start = self.orchestrator._vg_grade_at_turn_start
        return VanguardStepEnv(cloned_game, cloned_orch)

    def get_legal_battle_actions(self, p: PlayerState) -> List[BattleAction]:
        """Enumerates legal `(slot, boost)` attack actions plus `END_BATTLE`."""
        pol = self.orchestrator.policy_for(p)
        max_atk = getattr(pol, "MAX_ATTACKS_PER_TURN", 6)
        if self.game.winner is not None or getattr(p, "battles_this_turn", 0) >= max_atk:
            return [BattleAction(kind="END_BATTLE")]

        actions: List[BattleAction] = []
        candidates: List[Tuple[str, Optional[UnitState]]] = [
            ("FL", p.rc.get("FL")),
            ("FR", p.rc.get("FR")),
            ("VC", p.vc),
        ]
        back_map = {"FL": "BL", "VC": "BC", "FR": "BR"}

        for slot, u in candidates:
            if u is None or u.rested or getattr(u, "cannot_attack", False):
                continue
            back_u = p.rc.get(back_map[slot])
            can_boost = (
                back_u is not None
                and not back_u.rested
                and self.game.can_unit_boost(p, back_u)
            )
            # Respect hard card-rule boost prohibitions (e.g. Alfred cannot be boosted)
            if can_boost:
                hard_override = pol.get_boost_override(p, slot, u, back_u) if hasattr(pol, "get_boost_override") else None
                if hard_override is False:
                    actions.append(BattleAction(kind="ATTACK", slot=slot, boost=False))
                else:
                    actions.append(BattleAction(kind="ATTACK", slot=slot, boost=True))
                    actions.append(BattleAction(kind="ATTACK", slot=slot, boost=False))
            else:
                actions.append(BattleAction(kind="ATTACK", slot=slot, boost=False))

        if not actions:
            actions.append(BattleAction(kind="END_BATTLE"))
        return actions

    def step_battle(
        self,
        p: PlayerState,
        action: BattleAction,
    ) -> Tuple[float, bool, Dict[str, Any]]:
        """
        Executes exactly one Battle Phase action (`ATTACK` with explicit boost choice
        or `END_BATTLE`) and returns `(reward, done, info)`.
        """
        if action.kind == "END_BATTLE" or action.slot is None:
            done = self.game.check_timing()
            reward = 1.0 if self.game.winner == p.key else (-1.0 if self.game.winner else 0.0)
            return reward, done, {"ended_battle": True}

        opp = self.game.opponent_of(p)
        pol = self.orchestrator.policy_for(p)
        dmg_before = len(opp.damage)

        # Temporarily force the chosen boost decision for this single battle
        orig_should_boost = pol.should_boost_attack

        def _forced_boost(pl, sl, atk_u, bk_u):
            if pl is p and sl == action.slot:
                return bool(action.boost)
            return orig_should_boost(pl, sl, atk_u, bk_u)

        pol.should_boost_attack = _forced_boost  # type: ignore[method-assign]
        try:
            self.game.phase = "BATTLE"
            self.orchestrator._conduct_single_battle(p, opp, action.slot)
        finally:
            pol.should_boost_attack = orig_should_boost  # type: ignore[method-assign]

        done = self.game.check_timing()
        dmg_dealt = len(opp.damage) - dmg_before
        if self.game.winner == p.key:
            reward = 1.0
        elif self.game.winner is not None:
            reward = -1.0
        else:
            reward = 0.05 * dmg_dealt

        return reward, done, {
            "slot": action.slot,
            "boost": action.boost,
            "damage_dealt": dmg_dealt,
            "ended_battle": False,
        }

    def rollout_rest_of_battle_phase(self, p: PlayerState) -> bool:
        """Continues the remainder of the current Battle Phase using the default policy."""
        self.orchestrator.execute_battle_phase(p)
        return self.game.check_timing()
