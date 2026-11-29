"""
Chronojet Policy: Guard & Defense Step Mixin
============================================
Handles Sneering Puppeteer on-GC cost (SB1 or EB2) and hand/intercept
preservation during the opponent's Battle Phase.
"""

from core.models import CardInstance, PlayerState, UnitState


class GuardDefenseMixin:
    """Mixin for Guard Step and defensive preservation decisions in Chronojet decks."""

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
        """Sneering Puppeteer [AUTO](GC): COST [SB(1) or EB(2)] -> Shield +10000 (+15000 vs G3+ VG)."""
        if "パペティアー" in card.name and sh >= 15000:
            if defender_p.energy >= 2 and self.game.pay_eb(defender_p, 2):
                self.game.record_stat(defender_p, card.name, "skill_activations", 1)
            elif len(defender_p.soul) >= 1 and self.game.pay_sb(defender_p, 1):
                self.game.record_stat(defender_p, card.name, "skill_activations", 1)

    def should_preserve_in_hand_for_guard(
        self, defender_p: PlayerState, card: CardInstance, is_lethal: bool
    ) -> bool:
        """Preserves last Stride fodder / Upstream Dragon unless facing lethal damage."""
        if is_lethal:
            return False

        fodders = [
            c for c in defender_p.hand
            if any(k in c.name for k in ("バリフ", "ノクタルジオ", "スチームブレス"))
            or (c.base_grade == 3 and ("Chronojet" in c.name or "クロノジェット" in c.name))
        ]
        if ("バリフ" in card.name or "ノクタルジオ" in card.name) and len(fodders) <= 1 and defender_p.vg_grade() >= 2:
            return True

        if "アップストリーム" in card.name:
            if sum(1 for c in defender_p.hand if "アップストリーム" in c.name) <= 1 and defender_p.vg_grade() >= 2:
                return True

        return False

    def should_preserve_intercept(
        self, defender_p: PlayerState, slot: str, unit: UnitState, sh: int, is_lethal: bool
    ) -> bool:
        """Preserves Upstream Dragon at <4 damage unless lethal or opponent VG retires front row."""
        if is_lethal:
            return False

        opp = self.game.opponent_of(defender_p)
        opp_vg = opp.vc.card.name if (opp is not None and opp.vc is not None) else ""
        if any(k in opp_vg for k in ("Varga", "ヴァルガ", "Overlord", "オーバーロード")):
            return False

        if "アップストリーム" in unit.card.name and len(defender_p.damage) < 4:
            return True

        return False
