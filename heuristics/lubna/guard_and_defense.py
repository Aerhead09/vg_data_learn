"""Lubna & Santhi: Guard & Soul Defense Mixin."""

from core.models import PlayerState, CardInstance, UnitState

_LUBNA_SOUL_NAMES = ["( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", "ライブへの道 ルブナ"]


class GuardDefenseMixin:
    """Handles Lubna Soul Defense AUTO abilities, Carret GC costs, and hand guard preservation."""

    def on_when_vg_attacked_auto(
        self,
        defender_p: PlayerState,
        attacker_p: PlayerState,
        attacker_unit: UnitState,
        atk_power: int,
        cur_def_power: int,
    ) -> int:
        """G3 Lubna in Soul (+20k) and G2 Lubna in Soul (+10k) when VG with 'ルブナ' is attacked."""
        if not defender_p.vc or not defender_p.vg_has_name("ルブナ"):
            return cur_def_power
        if atk_power < cur_def_power:
            return cur_def_power

        g = self.game
        cur_dmg = len(defender_p.damage)
        atk_crit = g.get_unit_crit(attacker_p, attacker_unit)
        atk_drive = g.get_unit_drive(attacker_p, attacker_unit)
        is_lethal = (cur_dmg + atk_crit >= 6)

        g3_avail = (
            [c for c in defender_p.soul if "ルブナ" in c.name and c.base_grade == 3]
            if not getattr(defender_p, "lubna_g3_soul_guard_used_turn", False)
            else []
        )
        g2_avail = (
            [c for c in defender_p.soul if "ライブへの道" in c.name]
            if not getattr(defender_p, "lubna_g2_soul_guard_used_turn", False)
            else []
        )
        if not g3_avail and not g2_avail:
            return cur_def_power

        # Skip burning Soul Guard if PG handles an unguardable high-power / lethal attack
        can_blitz = (
            defender_p.orders_played_this_turn < defender_p.order_limit_this_turn
            and not defender_p.only_persona_shield_order
        )
        pg_locked = getattr(attacker_p, "sentinel_restrict_current_battle", False)
        has_pg = any(
            c.is_sentinel and (can_blitz if c.is_blitz_order else not pg_locked)
            for c in defender_p.hand
        )
        max_soul_def = (20000 if g3_avail else 0) + (10000 if g2_avail else 0)
        if has_pg and (cur_def_power + max_soul_def <= atk_power) and (atk_power - (cur_def_power + max_soul_def) >= 25000):
            return cur_def_power

        def _use_soul_guard(sc: CardInstance, boost: int, flag_attr: str, label: str):
            nonlocal cur_def_power
            setattr(defender_p, flag_attr, True)
            defender_p.soul.remove(sc)
            g.move_card_to_deck_bottom(defender_p, sc)
            defender_p.vc.power_battle += boost
            cur_def_power += boost
            g.record_stat(defender_p, sc.name, "skill_activations", 1)
            g.record_stat(defender_p, sc.name, "total_shield_value", boost)
            g.log(f"  [{label}]: Put to bottom -> +{boost:,} Power! (Def: {cur_def_power})")

        # Prefer G2 (+10k) alone when +10k cleanly beats a 0-drive attack (saves G3 +20k for VG attacks)
        if g2_avail and atk_drive == 0 and cur_def_power + 10000 > atk_power and (is_lethal or cur_dmg >= 1):
            _use_soul_guard(g2_avail[0], 10000, "lubna_g2_soul_guard_used_turn", "Lubna G2 [AUTO](Soul)")
            return cur_def_power

        needed = atk_power - cur_def_power
        if g3_avail and (cur_def_power + 20000 > atk_power or is_lethal or atk_crit >= 2 or (cur_dmg >= 3 and needed >= 10000)):
            _use_soul_guard(g3_avail[0], 20000, "lubna_g3_soul_guard_used_turn", "Lubna G3 [AUTO](Soul)")

        needed_after = atk_power - cur_def_power
        if needed_after >= 0 and g2_avail:
            if cur_def_power + 10000 > atk_power or is_lethal or atk_crit >= 2 or (cur_dmg >= 3 and needed_after >= 5000):
                _use_soul_guard(g2_avail[0], 10000, "lubna_g2_soul_guard_used_turn", "Lubna G2 [AUTO](Soul)")

        return cur_def_power

    def pay_special_gc_cost_on_place(self, defender_p: PlayerState, card: CardInstance, sh: int):
        """Cerise-Chu LiP Carret pays EB2 or SB1 (protecting Lubna in Soul)."""
        if "カレット" in card.name and sh > 5000:
            if defender_p.energy >= 2 and self.game.pay_eb(defender_p, 2):
                self.game.record_stat(defender_p, card.name, "skill_activations", 1)
            elif len(defender_p.soul) >= 1 and self.game.pay_sb(defender_p, 1, exclude_names=_LUBNA_SOUL_NAMES):
                self.game.record_stat(defender_p, card.name, "skill_activations", 1)

    def should_preserve_in_hand_for_guard(self, defender_p: PlayerState, card: CardInstance, is_lethal: bool) -> bool:
        """Preserves last callable unit for Santi EB3 only at safe damage; allows guarding with Santi into Drop."""
        if is_lethal:
            return False
        if "ルブナ" in card.name and card.base_grade == 3 and sum(1 for c in defender_p.hand if "ルブナ" in c.name and c.base_grade == 3) <= 1:
            return True
        if (
            len(defender_p.damage) <= 3
            and getattr(defender_p, "is_in_legion", False)
            and defender_p.energy >= 3
            and card.is_unit
            and not card.is_sentinel
            and not card.is_trigger
        ):
            callable_cnt = sum(1 for c in defender_p.hand if c.is_unit and not c.is_sentinel and not c.is_trigger)
            if callable_cnt <= 1:
                return True
        return False

    def should_preserve_intercept(self, defender_p: PlayerState, slot: str, unit: UnitState, sh: int, is_lethal: bool) -> bool:
        return False
