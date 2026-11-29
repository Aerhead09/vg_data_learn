"""
Lubna & Santhi (Ghost meets Gal) - Mulligan & Discard Phase Mixin
================================================================
Implements opening hand selection and cost discard prioritization strictly
following EngineAPI.md and CRCheatsheet.md specifications.
"""

from typing import List, Tuple, Optional
from core.models import PlayerState, CardInstance


class MulliganDiscardMixin:
    """Handles opening hand mulligan and discard scoring for Lubna & Santhi."""

    mulligan_mixin_called_count: int = 0

    def select_mulligan_keeps(
        self, p: PlayerState
    ) -> Tuple[List[CardInstance], List[CardInstance]]:
        """Opening hand mulligan: reject all triggers; keep 1 each of Sentinel, G3 Lubna, G2 Santi, G2 beater, G1 booster."""
        MulliganDiscardMixin.mulligan_mixin_called_count += 1
        keep: List[CardInstance] = []
        put_back: List[CardInstance] = []
        has_g3_lubna = False
        has_g2_santi = False
        has_g2_beater = False
        has_g1_booster = False
        has_sentinel = False

        for c in p.hand:
            if c.is_trigger:
                put_back.append(c)
            elif c.is_sentinel and not has_sentinel:
                keep.append(c)
                has_sentinel = True
            elif c.base_grade == 3 and "ルブナ" in c.name and not has_g3_lubna:
                keep.append(c)
                has_g3_lubna = True
            elif c.base_grade == 2 and "サンティ" in c.name and not has_g2_santi:
                keep.append(c)
                has_g2_santi = True
            elif c.is_unit and c.base_grade == 2 and not has_g2_beater:
                keep.append(c)
                has_g2_beater = True
            elif c.is_unit and c.base_grade == 1 and not has_g1_booster:
                keep.append(c)
                has_g1_booster = True
            else:
                put_back.append(c)

        return keep, put_back

    def deck_specific_discard_score(
        self, p: PlayerState, c: CardInstance, for_stride: bool = False
    ) -> Optional[int]:
        """Higher score = discarded first."""
        if c.is_sentinel:
            return 5
        if c.base_shield == 50000 or "キャトリーナ" in c.name or "over" in c.name.lower():
            return -90
        if "煌結晶" in c.name or c.name == "G3 Fire Regalis (Piece)":
            return 96 if getattr(p, "regalis_piece_used_game", False) else 92
        if c.is_normal_order and not c.is_regalis_piece:
            return 85
        if c.is_blitz_order or "雪舞う夜空" in c.name or "I Won What I Wanted" in c.name:
            blitz_count = sum(
                1 for card in p.hand
                if card.is_blitz_order or "雪舞う夜空" in card.name or "I Won What I Wanted" in card.name
            )
            return 80 if blitz_count > 1 else 5
        if "フランセット" in c.name or "セルジャーン" in c.name:
            return 70
        if "ライブへの道" in c.name:
            return 65
        if c.base_grade == 3 and "ルブナ" in c.name:
            lubna_count = sum(1 for card in p.hand if "ルブナ" in card.name and card.base_grade == 3)
            return 60 if lubna_count > 1 else 15
        if "ヒガナ" in c.name:
            return 50
        if "ペチー" in c.name:
            return 45
        if "ユイカ" in c.name:
            return 40
        if "サンティ" in c.name:
            return 30
        if c.is_trigger:
            return 20
        return None

    def choose_discard_card(
        self, p: PlayerState, for_stride: bool = False, is_guard_step: bool = False
    ) -> Optional[CardInstance]:
        """Selects discard fodder while enforcing Ticket: Persona Shield CR 3.10.2 protection on own turn."""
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
            if c.is_pseudo_ticket:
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
