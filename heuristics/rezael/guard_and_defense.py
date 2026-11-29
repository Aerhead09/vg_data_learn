"""Rezael Veritas: Guard & Defensive Response Mixin."""

from core.models import CardInstance, PlayerState, UnitState

_GUARD_SLOTS = ("BL", "BC", "BR", "FL", "FR")
_PRESCRIPTION = "G1 Prescription Angel"
_VERITAS = "G4 Miracle of the Moon, Rezael Veritas"
_FREIVULVZ = "G3 Phantasm True Beast of Twin Skies, Freivulvz"
_ORCADES = "G2 Knight of Vast Grace, Orcades"


class GuardDefenseMixin:
    """Handles Prescription Angel damage-zone GC guard, hand combo preservation, and intercept policy."""

    def on_when_vg_attacked_auto(
        self,
        defender_p: PlayerState,
        attacker_p: PlayerState,
        attacker_unit: UnitState,
        atk_power: int,
        cur_def_power: int,
    ) -> int:
        """G1 Prescription Angel [AUTO](RC): CB1 + Retire -> Call face-up unit from Damage Zone to (GC)."""
        if defender_p.vc is None or atk_power < cur_def_power or len(defender_p.deck) < 2:
            return cur_def_power

        can_blitz = (
            defender_p.orders_played_this_turn < defender_p.order_limit_this_turn
            and not defender_p.only_persona_shield_order
        )
        pg_locked = getattr(attacker_p, "sentinel_restrict_current_battle", False)
        has_pg = any(
            c.is_sentinel and (can_blitz if c.is_blitz_order else not pg_locked)
            for c in defender_p.hand
        )
        atk_crit = self.game.get_unit_crit(attacker_p, attacker_unit)
        is_lethal = (len(defender_p.damage) + atk_crit >= 6)
        if has_pg and (is_lethal or atk_crit >= 2 or atk_power - cur_def_power >= 30000):
            return cur_def_power

        presc_slots = [
            s for s in _GUARD_SLOTS
            if (u := defender_p.rc.get(s)) is not None and u.card.name == _PRESCRIPTION
        ]
        fu_unit_dmg = [
            d for d in defender_p.damage
            if d["face_up"] and d["card"].is_unit
        ]
        if not presc_slots or len(fu_unit_dmg) == 0 or defender_p.face_up_damage_count < 2:
            return cur_def_power

        best_dmg = max(
            fu_unit_dmg,
            key=lambda d: (
                self.game.get_card_shield_value(defender_p, attacker_p, d["card"], from_hand=False),
                -d["card"].base_power,
                d["card"].name,
                d["card"].uid,
            ),
        )
        sh_val = self.game.get_card_shield_value(defender_p, attacker_p, best_dmg["card"], from_hand=False)
        if sh_val < 15000:
            return cur_def_power
        if not (cur_def_power + sh_val > atk_power or atk_power - cur_def_power <= sh_val + 15000):
            return cur_def_power

        other_fu = sorted(
            [d for d in defender_p.damage if d["face_up"] and d is not best_dmg],
            key=lambda d: (
                d["card"].is_unit,
                self.game.get_card_shield_value(defender_p, attacker_p, d["card"], from_hand=False),
                d["card"].base_power,
                d["card"].name,
                d["card"].uid,
            ),
        )
        if not other_fu:
            return cur_def_power

        other_fu[0]["face_up"] = False
        p_slot = presc_slots[0]
        presc_u = defender_p.rc[p_slot]
        defender_p.rc[p_slot] = None
        defender_p.drop.append(presc_u.card)
        defender_p.damage.remove(best_dmg)
        defender_p.gc.append(best_dmg["card"])
        if sh_val > best_dmg["card"].base_shield and hasattr(self, "pay_special_gc_cost_on_place"):
            self.pay_special_gc_cost_on_place(defender_p, best_dmg["card"], sh_val)

        top_new = defender_p.deck.pop(0)
        defender_p.damage.append({"card": top_new, "face_up": True})
        defender_p.vc.power_battle += sh_val
        cur_def_power += sh_val
        self.game.record_stat(defender_p, presc_u.card.name, "skill_activations", 1)
        self.game.record_stat(defender_p, presc_u.card.name, "guarded_with", 1)
        self.game.record_stat(defender_p, presc_u.card.name, "total_shield_value", sh_val)
        self.game.log(
            f"  🛡️ [Prescription Angel [AUTO](RC)]: Retired from {p_slot} & CB1 -> Called '{best_dmg['card'].name}' "
            f"(+{sh_val} Shield) to GC, placed '{top_new.name}' face-up in Damage!"
        )
        return cur_def_power

    def should_preserve_in_hand_for_guard(
        self, defender_p: PlayerState, card: CardInstance, is_lethal: bool
    ) -> bool:
        """Preserve ride target Veritas and last Veritas/Phantasm True Beast discard fodder on non-lethal hits."""
        if is_lethal or defender_p.vc is None:
            return False
        if card.name == _VERITAS and defender_p.vc.card.name != _VERITAS:
            return True
        if defender_p.vc.card.name == _VERITAS and (
            card.name == _VERITAS or "Phantasm True Beast" in card.name
        ):
            fodder_cnt = sum(
                1 for x in defender_p.hand if x.name == _VERITAS or "Phantasm True Beast" in x.name
            )
            if fodder_cnt <= 1:
                return True
        if card.name == _ORCADES and defender_p.vg_grade() < 3:
            if sum(1 for x in defender_p.hand if x.name == _ORCADES) <= 1:
                return True
        return False

    def should_preserve_intercept(
        self, defender_p: PlayerState, slot: str, unit: UnitState, sh: int, is_lethal: bool
    ) -> bool:
        """Allow intercept on lethal or to feed Freivulvz/Phantasm True Beasts into Drop for Veritas."""
        if is_lethal or unit is None:
            return False
        if unit.card.name == _FREIVULVZ or "Phantasm True Beast" in unit.card.name:
            return False
        return False
