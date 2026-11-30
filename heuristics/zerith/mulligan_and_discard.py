"""Zerith Mirazh: Mulligan & Cost Discard Priority Mixin."""

from typing import Any, Dict, List, Optional, Tuple
from core.models import CardInstance, PlayerState

_MAGICK_ORDERS = (
    "回復魔法 エクスルーナス",
    "促進魔法 ヴォクストール",
    "強化魔法 スタルキング",
)

_ZERITH_MULLIGAN_SPEC: Dict[str, Any] = {
    "sort_hand": False,
    "reject_patterns": _MAGICK_ORDERS,
    "max_pg": 1,
    "keep_orders": ("レインダルト",),
    "max_orders": 1,
    "card_caps": {
        "ゼーリス “幻創”": 1,
        "エィネルク": 1,
        "フォンタイン": 1,
    },
}


def _is_mirage(name: str) -> bool:
    return ("幻影" in name or "Mirage" in name or "Fantôme" in name) and not (
        "幻創" in name or "Mirazh" in name
    )


class MulliganDiscardMixin:
    """Handles opening hand mulligan and discard scoring for Zerith Mirazh."""

    mulligan_mixin_called_count: int = 0

    def get_mulligan_spec(self, p: PlayerState) -> Optional[Dict[str, Any]]:
        return _ZERITH_MULLIGAN_SPEC

    def select_mulligan_keeps(
        self, p: PlayerState
    ) -> Tuple[List[CardInstance], List[CardInstance]]:
        """Delegates opening-hand selection to BaseDeckPolicy's UniversalMulliganHelper."""
        MulliganDiscardMixin.mulligan_mixin_called_count += 1
        return super().select_mulligan_keeps(p)

    def deck_specific_discard_score(
        self, p: PlayerState, c: CardInstance, for_stride: bool = False
    ) -> Optional[int]:
        """Higher score = discarded first."""
        is_opponent_turn = (self.game is not None and self.game.turn_player_key != p.key)
        if is_opponent_turn:
            if "レインダルト" in c.name:
                return 98
            if c.base_grade >= 3:
                return 95
            if c.base_shield == 0 and not c.is_sentinel and not c.is_trigger:
                return 92
            if c.base_grade in (1, 2) and not c.is_sentinel and not c.is_trigger:
                return 60
            if c.is_sentinel:
                return -80
            if c.is_trigger:
                return -50
            return 50

        if "Over" in c.card_type or "ニクラスゼリア" in c.name or c.base_shield == 50000:
            return -90
        if c.is_sentinel:
            return -80
        if c.name in _MAGICK_ORDERS and c.name not in p.order_zone:
            return -65
        if "エィネルク" in c.name:
            return 100
        if "レインダルト" in c.name:
            return 95
        if "双つに連なる守護の法陣" in c.name or c.is_regalis_piece:
            return 85 if getattr(p, "regalis_piece_used_game", False) else 90
        if c.base_grade == 3 and _is_mirage(c.name):
            return 85
        if "ゼーリス “幻創”" in c.name:
            persona_count = sum(1 for x in p.hand if "ゼーリス “幻創”" in x.name)
            return 70 if persona_count > 1 else 10
        if c.is_trigger:
            return 30
        return None
