"""
Varga Dragres "Tensei" - Mulligan & Discard Phase Mixin
=====================================================
Implements opening hand selection and cost discard prioritization strictly
following EngineAPI.md and CRCheatsheet.md specifications.
"""

from typing import List, Optional, Tuple
from core.models import CardInstance, PlayerState


class MulliganDiscardMixin:
    """Handles opening hand mulligan and discard scoring for Varga Dragres."""

    mulligan_mixin_called_count: int = 0

    def select_mulligan_keeps(
        self, p: PlayerState
    ) -> Tuple[List[CardInstance], List[CardInstance]]:
        """Opening hand mulligan: reject triggers & orders; keep 1 Varga, PG, Shuura, Belligeacro, Gojo."""
        MulliganDiscardMixin.mulligan_mixin_called_count += 1
        keep: List[CardInstance] = []
        put_back: List[CardInstance] = []
        has_g3_varga = False
        has_pg = False
        has_shura = False
        has_belli = False
        has_gojo = False

        for c in p.hand:
            if c.is_trigger or "煌結晶" in c.name or "Fire Regalis" in c.name:
                put_back.append(c)
            elif "ヴァルガ" in c.name and not has_g3_varga:
                has_g3_varga = True
                keep.append(c)
            elif c.is_sentinel and not has_pg:
                has_pg = True
                keep.append(c)
            elif "シュウラ" in c.name and not has_shura:
                has_shura = True
                keep.append(c)
            elif "ベリジェアクロ" in c.name and not has_belli:
                has_belli = True
                keep.append(c)
            elif "ゴジョー" in c.name and not has_gojo:
                has_gojo = True
                keep.append(c)
            else:
                put_back.append(c)

        return keep, put_back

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

    def choose_discard_card(
        self, p: PlayerState, for_stride: bool = False, is_guard_step: bool = False
    ) -> Optional[CardInstance]:
        """Selects discard fodder while enforcing Ticket: Persona Shield CR 15.5 protection on own turn."""
        is_opponent_turn = (self.game.turn_player_key != p.key)
        if is_guard_step and is_opponent_turn:
            candidates = list(p.hand)
        else:
            candidates = [
                c for c in p.hand
                if not c.is_pseudo_ticket and "Persona Shield" not in c.name
            ]
        if not candidates:
            return None

        def _score_key(c: CardInstance):
            if c.is_pseudo_ticket or "Persona Shield" in c.name:
                score = 98
            else:
                custom = self.deck_specific_discard_score(p, c, for_stride=for_stride)
                if custom is not None:
                    score = custom
                elif c.is_sentinel:
                    score = -80
                elif c.is_trigger:
                    score = 30 if ("Heal" in c.name or "Front" in c.name) else 40
                else:
                    score = 50
            return (-score, -c.base_power, -c.base_grade, c.name, c.uid)

        return min(candidates, key=_score_key)
