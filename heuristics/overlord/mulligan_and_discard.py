"""
Dragonic Overlord (172REC) - Mulligan & Discard Phase Mixin
===========================================================
Implements opening hand selection and cost discard prioritization strictly
following EngineAPI.md and CRCheatsheet.md specifications.
"""

from typing import List, Optional, Tuple
from core.models import CardInstance, PlayerState


class MulliganDiscardMixin:
    """Handles opening hand mulligan and discard scoring for Dragonic Overlord."""

    def select_mulligan_keeps(
        self, p: PlayerState
    ) -> Tuple[List[CardInstance], List[CardInstance]]:
        """
        Opening hand selection:
        - NEVER keep triggers.
        - Keep at most 1 Sentinel, 1 G3 unit (Overlord/Vortex), 1 G2 unit, 1 Flames Order, and Elmo.
        - Ending branch always puts redundant/remaining cards back into deck.
        """
        keep: List[CardInstance] = []
        put_back: List[CardInstance] = []

        has_g3_persona = False
        has_g2 = False
        has_sentinel = False
        has_order = False

        for c in p.hand:
            if c.is_trigger:
                put_back.append(c)
            elif c.is_sentinel and not has_sentinel:
                keep.append(c)
                has_sentinel = True
            elif c.is_unit and c.base_grade == 3 and not has_g3_persona:
                keep.append(c)
                has_g3_persona = True
            elif c.is_unit and c.base_grade == 2 and not has_g2:
                keep.append(c)
                has_g2 = True
            elif "紅蓮" in c.name and not has_order:
                keep.append(c)
                has_order = True
            elif c.is_unit and not c.is_sentinel and "エルモ" in c.name and len(keep) < 4:
                keep.append(c)
            else:
                put_back.append(c)

        return keep, put_back

    def deck_specific_discard_score(
        self, p: PlayerState, c: CardInstance, for_stride: bool = False
    ) -> Optional[int]:
        """Higher score = discarded first."""
        is_opponent_turn = (self.game.turn_player_key != p.key)

        if "OverTrigger" in c.name or "ドラグヴェーダ" in c.name or c.base_shield == 50000:
            return -95

        if is_opponent_turn:
            if "紅蓮" in c.name:
                return 98
            if "原初の篝火" in c.name:
                return 95
            if c.is_unit and c.base_grade == 3:
                g3_count = sum(1 for x in p.hand if x.is_unit and x.base_grade == 3)
                if g3_count > 1 or p.persona_ride_active:
                    return 90
                return -75
            if "ゴジョー" in c.name or "エルモ" in c.name or "ジャラン" in c.name:
                return 40
            if "ネハーレン" in c.name or "バーサーク" in c.name:
                return 35
            if "ミグダルド" in c.name:
                return 30
            if "ミスバーフ" in c.name:
                return 10
            if c.is_trigger:
                return -50
            if c.is_sentinel:
                return -80
            return None

        if "ゴジョー" in c.name:
            return 100
        if "ネハーレン" in c.name:
            return 92
        if "紅蓮" in c.name:
            return 85
        if "原初の篝火" in c.name:
            return 80
        if "エルモ" in c.name:
            return 65
        if "ジャラン" in c.name:
            return 60
        if "バーサーク" in c.name or "ミグダルド" in c.name:
            return 50
        if c.is_unit and c.base_grade == 3 and ("オーバーロード" in c.name or "ボーテックス" in c.name):
            g3_count = sum(1 for x in p.hand if x.is_unit and x.base_grade == 3)
            if g3_count > 1:
                return 45
            return -75
        if c.is_trigger:
            return -50
        if c.is_sentinel:
            return -80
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
