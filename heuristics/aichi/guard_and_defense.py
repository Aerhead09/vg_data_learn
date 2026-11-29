"""
Aichi Icon ("maxtune_aichi") - Guard & Defensive Response Mixin
=============================================================
Handles Gallatin Drop-zone bind +10k guard and Persona Ride hand preservation.
"""

from core.models import CardInstance, PlayerState, UnitState

_ALFRED = "G3 King of Knights, Alfred (Aichi)"
_SSD = "G3 Soul Saver Dragon (Aichi)"
_GALLATIN = "G2 Knight of Silence, Gallatin (Aichi)"


class GuardDefenseMixin:
    """Stateless Mixin handling Gallatin Drop [AUTO] guard and Persona G3 holds."""

    def on_when_vg_attacked_auto(
        self,
        defender_p: PlayerState,
        attacker_p: PlayerState,
        attacker_unit: UnitState,
        atk_power: int,
        cur_def_power: int,
    ) -> int:
        """Gallatin [AUTO](Drop)[1/Turn]: Bind from Drop -> G3+ Aichi VG gets +10,000 Power."""
        if (
            defender_p.vc is None
            or defender_p.vg_grade() < 3
            or not defender_p.vg_has_aichi_icon()
            or getattr(defender_p, "gallatin_drop_guard_used_turn", False)
            or atk_power < cur_def_power
        ):
            return cur_def_power

        cur_dmg = len(defender_p.damage)
        atk_crit = self.game.get_unit_crit(attacker_p, attacker_unit)
        is_lethal = cur_dmg + atk_crit >= 6
        if not is_lethal and atk_crit == 1 and cur_dmg == 0:
            return cur_def_power

        gallatin_in_drop = sorted(
            [c for c in defender_p.drop if c.name == _GALLATIN],
            key=lambda c: (c.name, c.uid),
        )
        if not gallatin_in_drop:
            return cur_def_power

        if cur_def_power + 10000 > atk_power or (
            atk_power - cur_def_power <= 25000 and (is_lethal or cur_dmg >= 1)
        ):
            gal = gallatin_in_drop[0]
            defender_p.drop.remove(gal)
            defender_p.bind.append(gal)
            defender_p.gallatin_drop_guard_used_turn = True
            defender_p.vc.power_battle += 10000
            cur_def_power += 10000
            self.game.record_stat(defender_p, gal.name, "skill_activations", 1)
            self.game.record_stat(defender_p, gal.name, "guarded_with", 1)
            self.game.record_stat(defender_p, gal.name, "total_shield_value", 10000)
            self.game.log(
                f"  [Gallatin [AUTO](Drop)]: Bound '{gal.name}' from Drop -> VG +10000 Power (VG Power: {cur_def_power})!"
            )
        return cur_def_power

    def should_preserve_in_hand_for_guard(
        self, defender_p: PlayerState, card: CardInstance, is_lethal: bool
    ) -> bool:
        """Preserve the last Aichi Persona Ride G3 in hand against non-lethal attacks."""
        if card.name == _SSD and not is_lethal:
            persona_g3_cnt = sum(
                1 for x in defender_p.hand if x.name in (_ALFRED, _SSD)
            )
            if persona_g3_cnt <= 1:
                return True
        return False

    def should_preserve_intercept(
        self, defender_p: PlayerState, slot: str, unit: UnitState, sh: int, is_lethal: bool
    ) -> bool:
        """Allow all legal intercepts (including rested front-row RGs per CR 14.4.2)."""
        return False
