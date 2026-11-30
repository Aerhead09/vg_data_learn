"""
Estacion "Kachidoki" - Mulligan & Discard Phase Mixin
====================================================
Implements opening hand selection and cost discard prioritization strictly
following EngineAPI.md and CRCheatsheet.md specifications.
"""

from typing import List, Optional, Tuple
from core.models import CardInstance, PlayerState


class MulliganDiscardMixin:
    """Handles opening hand mulligan and discard scoring for Estacion."""

    mulligan_mixin_called_count: int = 0

    def select_mulligan_keeps(
        self, p: PlayerState
    ) -> Tuple[List[CardInstance], List[CardInstance]]:
        """Opening hand mulligan: reject triggers & orders; keep PG, Kachidoki, Fredule, G2 beaters."""
        MulliganDiscardMixin.mulligan_mixin_called_count += 1
        keep: List[CardInstance] = []
        put_back: List[CardInstance] = []

        kept_pg = False
        kept_kachidoki = False
        kept_fredule = False
        kept_g2_beater = False

        for c in p.hand:
            if c.is_trigger:
                put_back.append(c)
            elif c.is_sentinel and not kept_pg:
                keep.append(c)
                kept_pg = True
            elif "華馳弩樹" in c.name:
                if not kept_kachidoki:
                    keep.append(c)
                    kept_kachidoki = True
                else:
                    put_back.append(c)
            elif "フレデュール" in c.name:
                if not kept_fredule:
                    keep.append(c)
                    kept_fredule = True
                elif len(keep) < 3:
                    keep.append(c)
                else:
                    put_back.append(c)
            elif "ルヴァルグロス" in c.name or "グラノリンド" in c.name or "イグナシオ" in c.name:
                if not kept_g2_beater:
                    keep.append(c)
                    kept_g2_beater = True
                elif len(keep) < 3:
                    keep.append(c)
                else:
                    put_back.append(c)
            elif c.is_normal_order:
                put_back.append(c)
            elif len(keep) < 3 and c.base_grade in (1, 2):
                keep.append(c)
            else:
                put_back.append(c)

        return keep, put_back

    def deck_specific_discard_score(
        self, p: PlayerState, c: CardInstance, for_stride: bool = False
    ) -> Optional[int]:
        """Higher score = discarded first."""
        is_opponent_turn = (self.game.turn_player_key != p.key)

        if is_opponent_turn:
            if c.is_sentinel:
                return 5
            if c.base_shield == 50000 or "ブレスファボール" in c.name:
                return -90
            if c.is_normal_order:
                return 95
            if "華馳弩樹" in c.name:
                return 92
            if c.base_shield == 0 and not c.is_blitz_order:
                return 90
            if "フレデュール" in c.name:
                return 75
            if "グラノリンド" in c.name:
                return 70
            if c.is_trigger:
                return 15
            return None

        if c.is_sentinel:
            return 5
        if c.base_shield == 50000 or "ブレスファボール" in c.name:
            return -90
        if "フレデュール" in c.name:
            return 100
        if "双つに連なる守護の法陣" in c.name and not getattr(p, "regalis_piece_used_game", False):
            return 91
        if "グラノリンド" in c.name:
            return 90
        if c.is_normal_order:
            orders_in_hand = sum(1 for x in p.hand if x.is_normal_order)
            return 88 if orders_in_hand > 1 else 80
        if "華馳弩樹" in c.name:
            kachidoki_count = sum(1 for x in p.hand if "華馳弩樹" in x.name)
            return 86 if kachidoki_count > 1 else 15
        if "ルヴァルグロス" in c.name or "イグナシオ" in c.name:
            return 70
        if "蟲の掟" in c.name:
            return 10
        if c.is_trigger:
            return 45
        return None
