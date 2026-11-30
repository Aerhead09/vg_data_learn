"""
Chronojet Policy: Mulligan & Discard Priority Mixin
=================================================
Handles opening hand mulligan selection and cost discard scoring.
"""

from typing import Any, Dict, Optional
from core.models import CardInstance, PlayerState

_STRIDE_FODDER = ("バリフ", "ノクタルジオ")
_CHRONOJET_CARD_CAPS: Dict[str, int] = {
    "アップストリーム": 1,
    "ナアマ": 1,
    "クロックワイズ": 1,
}
_CHRONOJET_SPEC_WITH_FODDER: Dict[str, Any] = {
    "sort_hand": False,
    "keep_one_groups": (("バリフ", "ノクタルジオ", "Chronojet", "クロノジェット"),),
    "max_pg": 1,
    "card_caps": _CHRONOJET_CARD_CAPS,
}
_CHRONOJET_SPEC_NO_FODDER: Dict[str, Any] = {
    "sort_hand": False,
    "keep_one_groups": (("バリフ", "ノクタルジオ", "Chronojet", "クロノジェット"),),
    "max_pg": 1,
    "card_caps": {**_CHRONOJET_CARD_CAPS, "スチームブレス": 1},
}


def _mull_is_chronojet_g3(c: CardInstance) -> bool:
    return c.base_grade == 3 and ("Chronojet" in c.name or "クロノジェット" in c.name)


def _mull_is_stride_fodder(c: CardInstance) -> bool:
    return any(k in c.name for k in _STRIDE_FODDER) or _mull_is_chronojet_g3(c)


class MulliganDiscardMixin:
    """Mixin for Mulligan and Discard decisions in Chronojet Dragon decks."""

    def get_mulligan_spec(self, p: PlayerState) -> Optional[Dict[str, Any]]:
        """Keeps 1 each of Sentinel, Stride fodder, Upstream, Naama, Clockwize, and fallback Steam Breath."""
        has_primary_fodder = any(_mull_is_stride_fodder(c) for c in p.hand)
        return _CHRONOJET_SPEC_WITH_FODDER if has_primary_fodder else _CHRONOJET_SPEC_NO_FODDER

    def deck_specific_discard_score(
        self, p: PlayerState, c: CardInstance, for_stride: bool = False
    ) -> Optional[int]:
        """Higher score = discarded first."""
        if c.is_pseudo_ticket or "Persona Shield" in c.name:
            return -1000
        if "ニクラスゼリア" in c.name or "OverTrigger" in c.name or "OverTrigger" in c.card_type:
            return -95
        if c.is_sentinel:
            return -80

        if for_stride:
            has_balih_rc = any(u is not None and "バリフ" in u.card.name for u in p.rc.values())
            if "バリフ" in c.name:
                return 100 if not has_balih_rc else 45
            if "ノクタルジオ" in c.name:
                return 95
            if "スチームブレス" in c.name:
                return 90
            if _mull_is_chronojet_g3(c):
                return 80
            if "クロックワイズ" in c.name:
                return 60
            return -50 if c.is_trigger else 50

        is_opponent_turn = self.game is not None and self.game.turn_player_key != p.key
        if is_opponent_turn:
            if _mull_is_chronojet_g3(c):
                g3_cnt = sum(1 for x in p.hand if _mull_is_chronojet_g3(x))
                return 95 if (g3_cnt > 1 or p.vg_grade() >= 3) else 30
            if any(k in c.name for k in ("ジジ", "クロックワイズ", "スチームブレス", "ナアマ")):
                return 40
            if "アップストリーム" in c.name:
                return 35
            if "バリフ" in c.name:
                return 20
            if "ノクタルジオ" in c.name:
                return 15
            if "パペティアー" in c.name:
                return 10
            if c.is_trigger:
                return -50
            return None

        if "天へと導く絆の翼" in c.name:
            if self.game is not None and self.game.phase == "RIDE" and (p.energy >= 3 or p.face_up_damage_count >= 1):
                return 100
            return 5
        if "クロックワイズ" in c.name:
            return 90
        if "ノクタルジオ" in c.name:
            return 85 if (self.game is not None and self.game.phase == "RIDE" and p.vg_grade() == 2) else 65
        if "バリフ" in c.name:
            return 80
        if _mull_is_chronojet_g3(c):
            has_jet_drop = any("Chronojet" in x.name or "クロノジェット" in x.name for x in p.drop)
            return 65 if has_jet_drop else 75
        if any(k in c.name for k in ("ジジ", "スチームブレス", "ナアマ")):
            return 50
        if c.is_trigger:
            return -50
        return None
