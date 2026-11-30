"""
Step-Based RL / Tree-Search Environment Wrapper (Phase 3B+)
===========================================================
Provides a clean `clone() -> get_legal_actions() -> step(action)` interface
on top of `VanguardGameEngine` and `HeuristicPolicyEngine` without breaking
the high-throughput procedural `run_full_game()` loop used by `run.py` and `run_ga.py`.

Supports:
- Fair hidden-deck determinization (`determinize_hidden_decks`)
- Battle Phase step execution (`get_legal_battle_actions`, `step_battle`)
- Guard Step macro evaluation (`GuardAction`, `step_guard_and_rollout`)
- Selective multi-turn rollout horizon (`rollout_to_horizon(..., lookahead_turns=0|1)`)
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from core.engine import VanguardGameEngine
from core.models import PlayerState, UnitState
from core.orchestrator import HeuristicPolicyEngine
from heuristics.universal_guard import GuardPlan


@dataclass(frozen=True)
class BattleAction:
    """Discrete decision action during Battle Phase."""

    kind: str  # "ATTACK" or "END_BATTLE"
    slot: Optional[str] = None  # "FL", "FR", "VC"
    boost: bool = True


@dataclass(frozen=True)
class GuardAction:
    """Discrete macro decision action during Guard Step."""

    mode: str  # "no_guard", "pg", "normal"
    pass_level: int = 0
    needed_shield: int = 0


def determinize_hidden_decks(game: VanguardGameEngine, rng: random.Random) -> None:
    """
    Fair ISMCTS determinization: shuffles hidden deck zones on a cloned game state
    with a local deterministic RNG so search never peeks at true top-deck cards.
    """
    rng.shuffle(game.p1.deck)
    rng.shuffle(game.p2.deck)


class VanguardStepEnv:
    """
    Lightweight `clone / get_legal_actions / step / rollout_to_horizon` wrapper
    supporting Battle Phase, Guard Step, and selective multi-turn ISMCTS lookahead.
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
        cloned_orch._current_battle_slot = getattr(self.orchestrator, "_current_battle_slot", None)
        cloned_orch._current_battle_has_booster = getattr(self.orchestrator, "_current_battle_has_booster", False)
        return VanguardStepEnv(cloned_game, cloned_orch)

    def disable_nested_search(self) -> None:
        """Marks both players inside a clone to prevent recursive ISMCTS nesting."""
        setattr(self.game.p1, "_in_shallow_search", True)
        setattr(self.game.p2, "_in_shallow_search", True)

    def determinize_hidden_decks(self, rng: random.Random) -> None:
        """Shuffles both players' hidden decks on this cloned environment."""
        determinize_hidden_decks(self.game, rng)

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

    def _run_extra_turn_if_active(self, tp: PlayerState) -> bool:
        if getattr(tp, "has_extra_turn", False) and self.game.winner is None:
            tp.has_extra_turn = False
            if tp.vc:
                tp.vc.rested = False
            for u in tp.rc.values():
                if u and not getattr(u, "cannot_stand", False):
                    u.rested = False
            self.game.draw_cards(tp, 1, reason="Extra Turn Draw")
            if self.game.check_timing():
                return True
            if tp.vc:
                tp.vc.drive_turn = -1
            self.orchestrator.execute_battle_phase(tp)
            if self.game.check_timing():
                return True
            self.orchestrator.execute_end_phase(tp)
            return self.game.check_timing()
        return self.game.check_timing()

    def step_full_turn(self, max_turns: int = 30) -> bool:
        """Executes the next full turn (Stand -> Draw -> Ride -> Main -> Battle -> End)."""
        if self.game.check_timing() or self.game.turn >= max_turns:
            return True

        self.game.turn += 1
        tp_key = "p1" if (self.game.turn % 2 == 1) else "p2"
        self.game.turn_player_key = tp_key
        tp = self.game.players[tp_key]
        self.orchestrator._vg_grade_at_turn_start = tp.vg_grade()

        # Stand Phase
        self.game.phase = "STAND"
        if tp.vc:
            tp.vc.rested = False
        for u in tp.rc.values():
            if u:
                if getattr(u, "cannot_stand", False):
                    u.cannot_stand = False
                else:
                    u.rested = False
        if self.game.check_timing():
            return True

        # Draw Phase
        self.game.phase = "DRAW"
        self.game.draw_cards(tp, 1, reason="Turn Draw")
        if self.game.check_timing():
            return True

        # Ride Phase
        self.orchestrator.execute_ride_phase(tp)
        if self.game.check_timing():
            return True

        # Main Phase
        self.orchestrator.execute_main_phase(tp)
        if self.game.check_timing():
            return True

        # Battle Phase
        self.orchestrator.execute_battle_phase(tp)
        if self.game.check_timing():
            return True

        # End Phase + optional Extra Turn
        self.orchestrator.execute_end_phase(tp)
        return self._run_extra_turn_if_active(tp)

    def rollout_to_horizon(
        self,
        acting_player_key: Optional[str] = None,
        *,
        lookahead_turns: int = 0,
        max_turns: int = 30,
    ) -> bool:
        """
        Finishes the current Battle Phase and optionally simulates `lookahead_turns`
        subsequent full turns (e.g., `lookahead_turns=1` includes the opponent's full
        counter-turn) using fast heuristic policies.
        """
        self.disable_nested_search()
        tp_key = acting_player_key or self.game.turn_player_key
        tp = self.game.players[tp_key]

        if not self.game.check_timing() and self.game.phase == "BATTLE":
            self.orchestrator.execute_battle_phase(tp)

        if self.game.check_timing() or lookahead_turns <= 0:
            return self.game.check_timing()

        self.orchestrator.execute_end_phase(tp)
        if self._run_extra_turn_if_active(tp):
            return True

        for _ in range(int(lookahead_turns)):
            if self.step_full_turn(max_turns=max_turns):
                return True

        return self.game.check_timing()

    def step_guard_and_rollout(
        self,
        attacker_key: str,
        defender_key: str,
        guard_action: GuardAction,
        *,
        atk_power: int,
        cur_def_power: int,
        atk_crit: int,
        atk_drive: int,
        lookahead_turns: int = 0,
    ) -> Tuple[float, bool, Dict[str, Any]]:
        """
        Executes a macro `GuardAction` on a cloned mid-battle state, finishes the
        current battle (Drive -> Damage -> Close), completes the attacker's Battle
        Phase, and optionally simulates `lookahead_turns` subsequent full turns
        (e.g. `lookahead_turns=1` includes the defender's counter-turn).
        """
        self.disable_nested_search()
        attacker_p = self.game.players[attacker_key]
        defender_p = self.game.players[defender_key]
        def_pol = self.orchestrator.policy_for(defender_p)

        attacker_unit = self.game.current_battle_attacker
        slot = getattr(self.orchestrator, "_current_battle_slot", None)
        if attacker_unit is None and slot is not None:
            attacker_unit = attacker_p.vc if slot == "VC" else attacker_p.rc.get(slot)
        if attacker_unit is None:
            attacker_unit = attacker_p.vc
        if attacker_unit is None or defender_p.vc is None:
            done = self.game.check_timing()
            return 0.0, done, {"invalid_battle": True}

        slot = slot or attacker_unit.circle
        back_slot = {"FL": "BL", "VC": "BC", "FR": "BR"}.get(slot, "BC")
        has_booster = bool(getattr(self.orchestrator, "_current_battle_has_booster", False))
        booster_unit = attacker_p.rc.get(back_slot) if has_booster else None

        is_lethal = (len(defender_p.damage) + atk_crit >= 6)
        elem_in_hand = [
            c for c in defender_p.hand
            if "Elementaria Sanctitude" in c.name or "清浄の盾" in c.name
        ]
        can_play_blitz = (defender_p.orders_played_this_turn < defender_p.order_limit_this_turn)
        can_play_el, is_free_el = (
            self.orchestrator._eval_elementaria(attacker_p, defender_p, elem_in_hand[0])
            if elem_in_hand
            else (False, False)
        )

        ctx = self.orchestrator._collect_guard_step_context(
            attacker_p=attacker_p,
            defender_p=defender_p,
            def_pol=def_pol,
            attacker_unit=attacker_unit,
            is_lethal=is_lethal,
            elem_in_hand=elem_in_hand,
            can_play_blitz=can_play_blitz,
            can_play_el=can_play_el,
            is_free_el=is_free_el,
        )
        default_plan, cloned_plans = def_pol.enumerate_guard_plans(
            defender_p,
            attacker_p,
            attacker_unit,
            atk_power,
            cur_def_power,
            atk_crit,
            atk_drive,
            ctx["avail_intercepts"],
            ctx["avail_hand_guards"],
            has_free_elem=ctx["has_free_elem"],
            has_paid_elem=ctx["has_paid_elem"],
            has_unit_pg=ctx["has_unit_pg"],
            has_special_pg=False,
            avail_blitz_orders=ctx["avail_blitz_orders"],
        )

        chosen_plan: Optional[GuardPlan] = None
        for cand in cloned_plans:
            if (
                cand.mode == guard_action.mode
                and cand.pass_level == guard_action.pass_level
                and cand.needed_shield == guard_action.needed_shield
            ):
                chosen_plan = cand
                break
        if chosen_plan is None:
            for cand in cloned_plans:
                if cand.mode == guard_action.mode and cand.pass_level == guard_action.pass_level:
                    chosen_plan = cand
                    break
        if chosen_plan is None:
            for cand in cloned_plans:
                if cand.mode == guard_action.mode:
                    chosen_plan = cand
                    break
        if chosen_plan is None:
            chosen_plan = default_plan

        dmg_before = len(defender_p.damage)
        is_pged = self.orchestrator._apply_guard_plan(
            attacker_p=attacker_p,
            defender_p=defender_p,
            def_pol=def_pol,
            attacker_unit=attacker_unit,
            atk_power=atk_power,
            cur_def_power=cur_def_power,
            is_lethal=is_lethal,
            plan=chosen_plan,
            ctx=ctx,
        )
        self.orchestrator._finish_battle_after_guard(
            attacker_p, defender_p, attacker_unit, booster_unit, back_slot, is_pged
        )

        done = self.rollout_to_horizon(
            attacker_key,
            lookahead_turns=lookahead_turns,
        )
        dmg_taken = len(defender_p.damage) - dmg_before
        if self.game.winner == defender_key:
            reward = 1.0
        elif self.game.winner is not None:
            reward = -1.0
        else:
            reward = -0.05 * dmg_taken

        return reward, done, {
            "mode": chosen_plan.mode,
            "pass_level": chosen_plan.pass_level,
            "damage_taken": dmg_taken,
        }
