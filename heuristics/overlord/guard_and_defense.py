"""Dragonic Overlord (172REC): Guard & Defensive Response Mixin."""

from core.models import CardInstance, PlayerState, UnitState


class GuardDefenseMixin:
    """Handles Misbah GC cost (protecting Kai G3 & Elmo in Soul) and hand/intercept preservation."""

    def on_when_vg_attacked_auto(
        self,
        defender_p: PlayerState,
        attacker_p: PlayerState,
        attacker_unit: UnitState,
        atk_power: int,
        cur_def_power: int,
    ) -> int:
        """No Drop/Soul auto-guard triggers in Overlord 172REC."""
        return cur_def_power

    def pay_special_gc_cost_on_place(self, defender_p: PlayerState, card: CardInstance, sh: int):
        """Dragritter Misbah [AUTO](GC): Pay EB2 or SB1 (excluding G3 Kai/Elmo if possible)."""
        if "ミスバーフ" in card.name and sh >= 15000:
            if defender_p.energy >= 2 and self.game.pay_eb(defender_p, 2):
                self.game.record_stat(defender_p, card.name, "skill_activations", 1)
            elif len(defender_p.soul) >= 1:
                exclude = ["オーバーロード", "ボーテックス", "エルモ"]
                if self.game.pay_sb(defender_p, 1, exclude_names=exclude):
                    self.game.record_stat(defender_p, card.name, "skill_activations", 1)

    def should_preserve_in_hand_for_guard(
        self, defender_p: PlayerState, card: CardInstance, is_lethal: bool
    ) -> bool:
        """Preserves last G3 Kai Persona Ride piece unless facing lethal damage."""
        if is_lethal:
            return False

        if card.is_unit and card.base_grade == 3 and defender_p.is_kai_card(card):
            g3_count = sum(
                1 for c in defender_p.hand
                if c.is_unit and c.base_grade == 3 and defender_p.is_kai_card(c)
            )
            if g3_count <= 1:
                return True

        return False

    def should_preserve_intercept(
        self, defender_p: PlayerState, slot: str, unit: UnitState, sh: int, is_lethal: bool
    ) -> bool:
        """Allows intercepting when needed."""
        return False
