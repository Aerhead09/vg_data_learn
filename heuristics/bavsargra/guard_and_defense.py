"""Bavsargra Aksayya (1B1KJY + New Trickmoon) - Bowdhanath Shield & Defense Preservation."""

from core.models import PlayerState, CardInstance, UnitState
from heuristics.bavsargra.mulligan_and_discard import _BAV, _BOW, _YYUG, _VAIR


class GuardDefenseMixin:
    """Bowdhanath [AUTO](VC)[1/Turn] defensive buff (+10k / SB1 +20k) and combo preservation."""

    def on_when_vg_attacked_auto(
        self,
        defender_p: PlayerState,
        attacker_p: PlayerState,
        attacker_unit: UnitState,
        atk_power: int,
        cur_def_power: int,
    ) -> int:
        """
        Sealed Blaze Shield, Bowdhanath [AUTO](VC)[1/Turn]:
        MANDATORY on first attack against armed VG each turn: +10,000 Power until end of battle;
        OPTIONAL COST [SB(1)] to get +20,000 Power instead of +10,000.
        """
        g = self.game
        if (
            defender_p.vc is None
            or defender_p.armed_left is None
            or _BOW not in defender_p.armed_left.name
            or getattr(defender_p, "bowdhanath_guard_used_turn", False)
        ):
            return cur_def_power

        atk_crit = g.get_unit_crit(attacker_p, attacker_unit)
        atk_drive = g.get_unit_drive(attacker_p, attacker_unit)
        cur_dmg = len(defender_p.damage)
        is_lethal = (cur_dmg + atk_crit) >= 6

        defender_p.bowdhanath_guard_used_turn = True
        bow_name = defender_p.armed_left.name
        g.record_stat(defender_p, bow_name, "skill_activations", 1)

        # Do NOT waste SB(1) if OverTrigger (100M) or if free +10k already stops the attack cleanly
        free_blocks = (cur_def_power + 10000 > atk_power) and (atk_drive == 0)
        has_pg = any(c.is_sentinel for c in defender_p.hand) and not attacker_p.sentinel_restrict_current_battle
        pg_likely = has_pg and (atk_power >= 100_000_000 or (atk_power - (cur_def_power + 20000) >= 30000 and (is_lethal or atk_crit >= 2)))
        want_sb = (
            len(defender_p.soul) >= 1
            and atk_power < 100_000_000
            and not free_blocks
            and not pg_likely
            and (is_lethal or atk_power - cur_def_power >= 10000 or atk_drive >= 2)
            and (len(defender_p.soul) >= 2 or is_lethal or cur_dmg >= 4)
        )
        if want_sb and g.pay_sb(defender_p, 1):
            buff = 20000
            g.log(f"  🛡️ [Bowdhanath Guard]: SB1 -> VC +{buff} Power (Def={cur_def_power + buff})!")
        else:
            buff = 10000
            g.log(f"  🛡️ [Bowdhanath Guard]: Mandatory VC +{buff} Power (Def={cur_def_power + buff})!")

        defender_p.vc.power_battle += buff
        cur_def_power += buff
        g.record_stat(defender_p, bow_name, "guarded_with", 1)
        g.record_stat(defender_p, bow_name, "total_shield_value", buff)
        return cur_def_power

    def should_preserve_intercept(
        self,
        defender_p: PlayerState,
        slot: str,
        unit: UnitState,
        sh: int,
        is_lethal: bool,
    ) -> bool:
        if is_lethal:
            return False
        if _YYUG in unit.card.name and len(defender_p.damage) < 4:
            return True
        if _VAIR in unit.card.name:
            return True
        return False

    def should_preserve_in_hand_for_guard(
        self,
        defender_p: PlayerState,
        card: CardInstance,
        is_lethal: bool,
    ) -> bool:
        if is_lethal:
            return False
        nm = card.name
        if _BAV in nm and sum(1 for c in defender_p.hand if _BAV in c.name) <= 1:
            return True
        if _YYUG in nm and len(defender_p.damage) < 4 and sum(1 for c in defender_p.hand if _YYUG in c.name) <= 1:
            return True
        return False
