"""Liael=Odium: Guard Step, Puppeteer GC Cost & Preservation Mixin."""

from core.models import CardInstance, PlayerState, UnitState


class GuardDefenseMixin:
    """Handles Sneering Puppeteer GC costs, Persona Ride hand preservation, and intercept holds."""

    def on_when_vg_attacked_auto(
        self,
        defender_p: PlayerState,
        attacker_p: PlayerState,
        attacker_unit: UnitState,
        atk_power: int,
        cur_def_power: int,
    ) -> int:
        return cur_def_power

    def pay_special_gc_cost_on_place(
        self, defender_p: PlayerState, card: CardInstance, sh: int
    ):
        """Sneering Puppeteer [AUTO](GC): COST [SB1 or EB2] -> +10k (+15k if opp VG G3+)."""
        if ("パペティアー" in card.name or "Puppeteer" in card.name) and sh >= 15000:
            if defender_p.energy >= 2 and self.game.pay_eb(defender_p, 2):
                self.game.record_stat(defender_p, card.name, "skill_activations", 1)
            elif len(defender_p.soul) >= 1 and self.game.pay_sb(defender_p, 1, exclude_names=None):
                self.game.record_stat(defender_p, card.name, "skill_activations", 1)

    def should_preserve_in_hand_for_guard(
        self, defender_p: PlayerState, card: CardInstance, is_lethal: bool
    ) -> bool:
        if is_lethal:
            return False

        if "アニムス" in card.name or "オディウム" in card.name:
            copies = sum(1 for c in defender_p.hand if "アニムス" in c.name or "オディウム" in c.name)
            if copies <= 1:
                return True

        if ("パペティアー" in card.name or "Puppeteer" in card.name):
            if defender_p.energy < 2 and len(defender_p.soul) <= 1:
                return True

        return False

    def should_preserve_intercept(
        self, defender_p: PlayerState, slot: str, unit: UnitState, sh: int, is_lethal: bool
    ) -> bool:
        if is_lethal or len(defender_p.damage) >= 3:
            return False

        opp = self.game.opponent_of(defender_p)
        opp_vg = opp.vc.card.name if (opp is not None and opp.vc is not None) else ""
        if any(k in opp_vg for k in ("Varga", "ヴァルガ", "Overlord", "オーバーロード")):
            return False

        if "ウルト" in unit.card.name or "ナアマ" in unit.card.name:
            return True

        return False
