"""
Varga Dragres "Tensei" - Mulligan & Discard Phase Mixin
=====================================================
Implements opening hand selection and cost discard prioritization strictly
following EngineAPI.md and CRCheatsheet.md specifications.
"""

from typing import Any, Dict, List, Optional, Tuple
from core.models import CardInstance, PlayerState

_VARGA_MULLIGAN_SPEC: Dict[str, Any] = {
    "sort_hand": False,
    "reject_patterns": ("煌結晶", "Fire Regalis"),
    "max_pg": 1,
    "card_caps": {
        "ヴァルガ": 1,
        "シュウラ": 1,
        "ベリジェアクロ": 1,
        "ゴジョー": 1,
    },
}


class MulliganDiscardMixin:
    """Handles opening hand mulligan and discard scoring for Varga Dragres."""

    mulligan_mixin_called_count: int = 0

    def get_mulligan_spec(self, p: PlayerState) -> Optional[Dict[str, Any]]:
        return _VARGA_MULLIGAN_SPEC

    def select_mulligan_keeps(
        self, p: PlayerState
    ) -> Tuple[List[CardInstance], List[CardInstance]]:
        """Delegates opening-hand selection to BaseDeckPolicy's UniversalMulliganHelper."""
        MulliganDiscardMixin.mulligan_mixin_called_count += 1
        return super().select_mulligan_keeps(p)

    def deck_specific_discard_score(
        self, p: PlayerState, c: CardInstance, for_stride: bool = False
    ) -> Optional[int]:
        """Higher score = discarded first; separates own-turn Ride/Main vs opponent Guard Step."""
        is_opponent_turn = (self.game.turn_player_key != p.key)

        if is_opponent_turn:
            if c.is_sentinel:
                return 5
            if c.base_shield == 50000 or "イドスファロ" in c.name:
                return -90
            if "煌結晶" in c.name or "Fire Regalis" in c.name:
                return 97
            if "ナビーラ" in c.name:
                return 95
            if "ヴァルガ" in c.name:
                varga_cnt = sum(1 for x in p.hand if "ヴァルガ" in x.name)
                return 92 if varga_cnt > 1 else 65
            if c.base_shield == 0 and not c.is_blitz_order:
                return 90
            if "ボルダーアクス" in c.name or "ブレイズザンバー" in c.name:
                return 75
            if "シュウラ" in c.name:
                return 70
            if "ゴジョー" in c.name or "ロクセイ" in c.name or "ディノフェスト" in c.name:
                return 65
            if "ベリジェアクロ" in c.name:
                return 35
            if c.is_trigger:
                return 15
            return None

        if c.is_sentinel:
            return 5
        if c.base_shield == 50000 or "イドスファロ" in c.name:
            return -90
        if "ベリジェアクロ" in c.name:
            return 97
        if "ゴジョー" in c.name:
            return 96
        if "燼華のドラグリッター シュウラ" in c.name:
            can_pay_shuura = (p.energy >= 3) or (len(p.soul) >= 1)
            return 95 if can_pay_shuura else 48
        if "煌結晶" in c.name or "Fire Regalis" in c.name:
            return 92
        if "ナビーラ" in c.name:
            return 90
        if "ヴァルガ" in c.name and sum(1 for x in p.hand if "ヴァルガ" in x.name) > 1:
            return 85
        return None
