"""
Seraph Snow (Aurora Battle Princess) - Mulligan & Discard Phase Mixin
=====================================================================
Implements opening hand selection and cost discard prioritization strictly
following EngineAPI.md and CRCheatsheet.md specifications.
"""

from typing import Any, Dict, List, Optional, Tuple
from core.models import CardInstance, PlayerState

_SERAPH_MULLIGAN_SPEC: Dict[str, Any] = {
    "sort_hand": False,
    "max_pg": 1,
    "keep_one_groups": (
        ("アップグレーダー", "Upgrader"),
        ("ピュアライト", "Purelight"),
        ("メルティング・ハート", "Melting Heart"),
        ("フロウレス・ライラ", "コーナー・シトラス", "ヴェイルメール", "ヴァルトロッサ"),
        ("リーフル・ロイヤー", "ミューナ"),
    ),
}


class MulliganDiscardMixin:
    """Handles opening hand mulligan and discard scoring for Seraph Snow."""

    mulligan_mixin_called_count: int = 0

    def get_mulligan_spec(self, p: PlayerState) -> Optional[Dict[str, Any]]:
        return _SERAPH_MULLIGAN_SPEC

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
        if "Over" in c.card_type or "OverTrigger" in c.name or "エルドブレアス" in c.name:
            return -100
        if c.is_sentinel:
            return -90

        if "メルティング・ハート" in c.name or "Melting Heart" in c.name:
            mh_cnt = sum(1 for x in p.hand if "メルティング・ハート" in x.name or "Melting Heart" in x.name)
            return 25 if mh_cnt > 1 else -70

        if "アップグレーダー" in c.name or "Upgrader" in c.name:
            up_cnt = sum(1 for x in p.hand if "アップグレーダー" in x.name or "Upgrader" in x.name)
            return 35 if up_cnt > 1 else -60

        if "ピュアライト" in c.name or "Purelight" in c.name:
            g4_cnt = sum(1 for x in p.hand if "ピュアライト" in x.name or "Purelight" in x.name)
            return 45 if g4_cnt > 1 else -45

        if "純黒の影" in c.name:
            return 85 if getattr(p, "regalis_piece_used_game", False) else 30

        if "セラス・クリアライト" in c.name or "Seraph Clearlight" in c.name:
            has_g4 = any("ピュアライト" in x.name or "Purelight" in x.name for x in p.hand)
            return 40 if has_g4 else 15

        if "ブルムスタ" in c.name:
            return 10  # 25,000 shield against G3+ VG

        if "フロウレス・ライラ" in c.name or "コーナー・シトラス" in c.name:
            return 60  # Revivable from Drop by Regalis Piece

        if c.base_grade == 3 and not c.is_trigger:
            return 65

        if c.is_trigger:
            return 20

        return None
