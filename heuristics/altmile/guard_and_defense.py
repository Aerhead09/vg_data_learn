"""
Altmile Policy: Guard & Defense Step Mixin
==========================================
Handles Whitfred [AUTO](Drop) +10k VG shield, Lustration Dragon on-GC cost,
and hand/intercept preservation rules during the opponent's Battle Phase.
"""

from typing import Dict
from core.models import PlayerState, CardInstance, UnitState


class GuardDefenseMixin:
    """Mixin for Guard Step and defensive preservation decisions in Altmile decks."""

    def on_when_vg_attacked_auto(
        self,
        defender_p: PlayerState,
        attacker_p: PlayerState,
        attacker_unit: UnitState,
        atk_power: int,
        cur_def_power: int,
    ) -> int:
        if defender_p.vc is None:
            return cur_def_power

        whitfred_in_drop = [
            c for c in defender_p.drop if c.name == "G2 Soaring Knight, Whitfred"
        ]
        if (
            whitfred_in_drop
            and defender_p.has_altmile_crest
            and not defender_p.whitfred_drop_guard_used_turn
        ):
            cur_dmg = len(defender_p.damage)
            is_lethal = (cur_dmg >= 5)
            atk_crit = self.game.get_unit_crit(attacker_p, attacker_unit)
            diff = atk_power - cur_def_power

            should_activate = False
            if 0 <= diff <= 25000:
                if is_lethal or cur_dmg >= 2 or atk_crit >= 2 or diff <= 5000 or diff >= 10000:
                    should_activate = True

            if should_activate:
                wf = whitfred_in_drop[0]
                defender_p.drop.remove(wf)
                self.game.move_card_to_deck_bottom(defender_p, wf)
                defender_p.whitfred_drop_guard_used_turn = True
                defender_p.vc.power_battle += 10000
                cur_def_power += 10000
                self.game.record_stat(defender_p, wf.name, "guarded_with", 1)
                self.game.record_stat(defender_p, wf.name, "total_shield_value", 10000)
                self.game.log(
                    f"  🛡️ [Whitfred [AUTO](Drop)]: Returned '{wf.name}' from Drop to bottom -> VG gets +10000 Power ({cur_def_power})!"
                )
        return cur_def_power

    def pay_special_gc_cost_on_place(self, defender_p: PlayerState, card: CardInstance, sh: int):
        if card.name == "G0 Effect Draw Trigger (Idylon 20k)" and sh == 20000 and defender_p.energy >= 2:
            self.game.pay_eb(defender_p, 2)
        elif card.name == "G1 Lustration Dragon" and sh == 15000:
            g2_drop = [
                x for x in defender_p.drop
                if x.is_unit
                and defender_p.effective_grade_in_zone(x, "drop") == 2
                and x.name != "G2 Protection Twincast (Regalis Piece)"
            ]
            by_n: Dict[str, CardInstance] = {}
            for x in sorted(
                g2_drop,
                key=lambda card_x: (1 if "Whitfred" in card_x.name else 0, -card_x.base_power, card_x.name, card_x.uid),
            ):
                if x.name not in by_n:
                    by_n[x.name] = x
            if len(by_n) >= 2:
                for x in list(by_n.values())[:2]:
                    defender_p.drop.remove(x)
                    self.game.move_card_to_deck_bottom(defender_p, x)

    def should_preserve_in_hand_for_guard(
        self, defender_p: PlayerState, card: CardInstance, is_lethal: bool
    ) -> bool:
        if is_lethal:
            return False

        if card.base_grade == 3 and "Altmile" in card.name:
            alt_count = sum(1 for c in defender_p.hand if c.base_grade == 3 and "Altmile" in c.name)
            if alt_count <= 1:
                return True

        if card.name == "G1 Laurel Knight, Sicilus":
            stride_fuel = sum(
                1 for c in defender_p.hand
                if (c.base_grade == 3 and not c.is_pseudo_ticket) or c.name == "G1 Laurel Knight, Sicilus"
            )
            if stride_fuel <= 1:
                return True

        return False

    def should_preserve_intercept(
        self, defender_p: PlayerState, slot: str, unit: UnitState, sh: int, is_lethal: bool
    ) -> bool:
        if is_lethal:
            return False

        opp = self.game.opponent_of(defender_p)
        opp_vg = opp.vc.card.name if (opp is not None and opp.vc is not None) else ""
        if any(k in opp_vg for k in ("Varga", "ヴァルガ", "Overlord", "オーバーロード")):
            return False

        if "Yscudyyd" in unit.card.name:
            return True

        return False
