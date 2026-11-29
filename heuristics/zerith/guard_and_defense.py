"""Zerith Mirazh: Guard, Intercept & Soul-Protection Mixin."""

from core.models import CardInstance, PlayerState, UnitState

_MAGICK_ORDERS = (
    "回復魔法 エクスルーナス",
    "促進魔法 ヴォクストール",
    "強化魔法 スタルキング",
)


def _is_mirage(name: str) -> bool:
    return ("幻影" in name or "Mirage" in name or "Fantôme" in name) and not (
        "幻創" in name or "Mirazh" in name
    )


def _has_non_zerith_soul(p: PlayerState) -> bool:
    if p.divine_skill_used_game:
        return len(p.soul) >= 1
    return any("ゼーリス “幻創”" not in c.name for c in p.soul)


class GuardDefenseMixin:
    """Handles intercept preservation, hand holds, and GC soul cost protection."""

    def should_preserve_intercept(
        self, defender_p: PlayerState, slot: str, unit: UnitState, sh: int, is_lethal: bool
    ) -> bool:
        """Preserve front-row G3 Mirage restanders on Crimson Moon markers when non-lethal."""
        if (
            not is_lethal
            and slot in ("FL", "FR")
            and slot in defender_p.crimson_moon_markers
            and unit.card.base_grade == 3
            and _is_mirage(unit.card.name)
        ):
            return True
        return False

    def should_preserve_in_hand_for_guard(
        self, defender_p: PlayerState, card: CardInstance, is_lethal: bool
    ) -> bool:
        if is_lethal:
            return False
        if "ゼーリス “幻創”" in card.name:
            persona_count = sum(1 for x in defender_p.hand if "ゼーリス “幻創”" in x.name)
            if persona_count <= 1:
                return True
        if card.name in _MAGICK_ORDERS and card.name not in defender_p.order_zone and defender_p.vg_grade() < 1:
            return True
        if "ネクスロト" in card.name and not _has_non_zerith_soul(defender_p) and len(defender_p.soul) >= 1:
            return True
        return False

    def pay_special_gc_cost_on_place(self, defender_p: PlayerState, card: CardInstance, sh: int):
        """Pays GC costs while protecting Zerith Mirazh in Soul before Divine Skill."""
        if card.name == "G0 Effect Draw Trigger (Idylon 20k)" and sh == 20000 and defender_p.energy >= 2:
            self.game.pay_eb(defender_p, 2)
        elif "リード・ラビット" in card.name and sh >= 15000:
            if defender_p.energy >= 2:
                self.game.pay_eb(defender_p, 2)
            elif _has_non_zerith_soul(defender_p):
                exclude = None if defender_p.divine_skill_used_game else ["ゼーリス “幻創”"]
                self.game.pay_sb(defender_p, 1, exclude_names=exclude)
        elif "ネクスロト" in card.name and sh == 10000 and _has_non_zerith_soul(defender_p):
            exclude = None if defender_p.divine_skill_used_game else ["ゼーリス “幻創”"]
            self.game.pay_sb(defender_p, 1, exclude_names=exclude)
