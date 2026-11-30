"""
Universal Battle Phase Planner (Phase 1A)
=========================================
Deck-agnostic, stateless helper for:
1. Attack sequencing (`pick_next_attacker_slot`) using column power, shield pressure,
   lethal checks, and optional per-archetype slot priority hooks.
2. Boost allocation (`should_boost_attack`) evaluating threshold breaks, EOB booster
   triggers, and saving boosters when VC will call/restand front-row units.
"""

from __future__ import annotations

from typing import Any, Optional, Tuple

from core.models import PlayerState, UnitState


def _standing_unit(u: Optional[UnitState]) -> Optional[UnitState]:
    if u is None or u.rested or getattr(u, "cannot_attack", False):
        return None
    return u


def _estimate_column_power(game: Any, policy: Any, p: PlayerState, slot: str, unit: UnitState) -> int:
    pwr = game.get_unit_power(p, unit, is_turn_player=True)
    back_slot = {"FL": "BL", "VC": "BC", "FR": "BR"}[slot]
    back_u = p.rc.get(back_slot)
    if (
        back_u is not None
        and not back_u.rested
        and game.can_unit_boost(p, back_u)
        and policy.should_boost_attack(p, slot, unit, back_u)
    ):
        pwr += game.get_unit_power(p, back_u, is_turn_player=True)
    return pwr


class UniversalBattlePlanner:
    """Stateless universal Battle Phase planner called from BaseDeckPolicy."""

    @staticmethod
    def pick_next_attacker_slot(policy: Any, p: PlayerState) -> Optional[str]:
        max_atk = getattr(policy, "MAX_ATTACKS_PER_TURN", 6)
        if getattr(p, "battles_this_turn", 0) >= max_atk:
            return None

        st_fl = _standing_unit(p.rc.get("FL"))
        st_fr = _standing_unit(p.rc.get("FR"))
        st_vc = p.vc if (p.vc is not None and not p.vc.rested and not getattr(p.vc, "cannot_attack", False)) else None

        # Check optional archetype hook forcing VC before RGs
        if st_vc is not None and (
            getattr(p, "vg_restood_this_battle_phase", False)
            or policy.should_attack_vc_first(p)
        ):
            return "VC"

        if st_fl is not None and st_fr is not None:
            return UniversalBattlePlanner._choose_better_front_rg(policy, p, st_fl, st_fr)
        if st_fl is not None:
            return "FL"
        if st_fr is not None:
            return "FR"
        if st_vc is not None:
            return "VC"
        return None

    @staticmethod
    def _choose_better_front_rg(
        policy: Any, p: PlayerState, fl_u: UnitState, fr_u: UnitState
    ) -> str:
        # 1. Respect explicit archetype priority hook when provided
        fl_custom = policy.get_attack_slot_priority(p, "FL", fl_u)
        fr_custom = policy.get_attack_slot_priority(p, "FR", fr_u)
        if fl_custom is not None or fr_custom is not None:
            fl_v = fl_custom if fl_custom is not None else 0.0
            fr_v = fr_custom if fr_custom is not None else 0.0
            if fl_v != fr_v:
                return "FL" if fl_v > fr_v else "FR"

        game = policy.game
        if game is None:
            return "FL"

        opp = game.opponent_of(p)
        opp_vg_pwr = game.get_unit_power(opp, opp.vc, is_turn_player=False) if opp.vc is not None else 13000
        opp_dmg = len(opp.damage)

        fl_pwr = _estimate_column_power(game, policy, p, "FL", fl_u)
        fr_pwr = _estimate_column_power(game, policy, p, "FR", fr_u)
        fl_crit = game.get_unit_crit(p, fl_u)
        fr_crit = game.get_unit_crit(p, fr_u)

        def _rg_rank(slot: str, pwr: int, crit: int) -> Tuple[int, int, int, int]:
            can_hit = 1 if pwr >= opp_vg_pwr else 0
            # At non-lethal damage, poke with a hittable lower-power RG first to bait intercept/shield
            # while keeping a higher-crit or heavier RG for follow-up pressure; if one can't hit without trigger,
            # attack with the one that already hits first!
            is_lethal_crit = 1 if (opp_dmg + crit >= 6 and can_hit) else 0
            shield_steps = max(0, (pwr - opp_vg_pwr) // 5000 + 1) if can_hit else 0
            # Tie-break: FL before FR for deterministic stability
            slot_tie = 1 if slot == "FL" else 0
            if opp_dmg >= 5:
                # At 5 damage every hit is lethal -> pressure with highest shield requirement first
                return (can_hit, is_lethal_crit, shield_steps, slot_tie)
            # Otherwise: hittable unit first, then lower crit first (save high-crit for after baiting),
            # then moderate shield pressure first
            return (can_hit, -crit, -shield_steps if shield_steps > 0 else 0, slot_tie)

        if _rg_rank("FR", fr_pwr, fr_crit) > _rg_rank("FL", fl_pwr, fl_crit):
            return "FR"
        return "FL"

    @staticmethod
    def should_boost_attack(
        policy: Any, p: PlayerState, slot: str, attacker_unit: UnitState, back_cand: UnitState
    ) -> bool:
        # 1. Explicit deck-specific override (e.g., Alfred cannot be boosted, Turnarr, Dissection)
        override = policy.get_boost_override(p, slot, attacker_unit, back_cand)
        if override is not None:
            return override

        # 2. Always boost VC attacks by default
        if slot == "VC":
            return True

        # 3. Always trigger valuable generic EOB / restanding boosters
        bn = back_cand.card.name
        if "Cerrgaon" in bn or "せるがおん" in bn:
            return True
        if "Inflame Lion" in bn and p.energy >= 2:
            return True

        game = policy.game
        if game is None:
            return True

        opp = game.opponent_of(p)
        opp_vg_pwr = game.get_unit_power(opp, opp.vc, is_turn_player=False) if opp.vc is not None else 13000
        atk_pwr = game.get_unit_power(p, attacker_unit, is_turn_player=True)

        # 4. If attacker cannot even hit opponent VG unboosted, boost it!
        if atk_pwr < opp_vg_pwr:
            return True

        # 5. If VC hasn't attacked yet and will call/restand a new front-row attacker in this column,
        # save the booster for the stronger post-VC wave.
        if policy.should_save_booster_for_vc_call(p, slot, attacker_unit, back_cand):
            return False

        return True
