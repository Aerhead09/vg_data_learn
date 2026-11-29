"""Liciafell: Mulligan & Discard Phase Mixin."""

from typing import List, Optional, Tuple
from core.models import CardInstance, PlayerState


class MulliganDiscardMixin:
    """Handles opening hand mulligan and CR-compliant discard scoring for Liciafell."""

    def select_mulligan_keeps(
        self, p: PlayerState
    ) -> Tuple[List[CardInstance], List[CardInstance]]:
        keep: List[CardInstance] = []
        put_back: List[CardInstance] = []
        kept = {
            "pg": False,
            "persona": False,
            "habitable": False,
            "crimson": False,
            "elberina": False,
            "reversal": False,
        }

        for c in p.hand:
            if c.is_trigger or c.is_pseudo_ticket or "Persona Shield" in c.name:
                put_back.append(c)
            elif c.is_sentinel and not kept["pg"]:
                keep.append(c)
                kept["pg"] = True
            elif "リシアフェール" in c.name and c.base_grade >= 3 and not kept["persona"]:
                keep.append(c)
                kept["persona"] = True
            elif "ハビタブルゾォン" in c.name and not kept["habitable"]:
                keep.append(c)
                kept["habitable"] = True
            elif "赫月光" in c.name and not kept["crimson"]:
                keep.append(c)
                kept["crimson"] = True
            elif "エルベリーナ" in c.name and not kept["elberina"]:
                keep.append(c)
                kept["elberina"] = True
            elif "リヴェサル" in c.name and not kept["reversal"]:
                keep.append(c)
                kept["reversal"] = True
            elif len(keep) < 3 and c.base_grade in (1, 2):
                keep.append(c)
            else:
                put_back.append(c)

        return keep, put_back

    def deck_specific_discard_score(
        self, p: PlayerState, c: CardInstance, for_stride: bool = False
    ) -> Optional[int]:
        """Higher score = discarded first."""
        if c.base_shield == 50000 or "ドラグヴェーダ" in c.name or "Over" in c.card_type:
            return -90
        if c.is_sentinel:
            return -80
        if "双つに連なる守護の法陣" in c.name or "Twincast" in c.name:
            return 90 if not getattr(p, "regalis_piece_used_game", False) else 85

        is_opponent_turn = (self.game.turn_player_key != p.key)
        if is_opponent_turn:
            if "赫月" in c.name:
                return 98
            if "祭禮" in c.name or "炎麗剣舞" in c.name:
                return 5
            if "ミーファ" in c.name:
                return 20 if p.vg_has_name("月華") else 95
            if c.base_grade >= 3:
                return 95
            if c.is_order and not c.is_blitz_order:
                return 92
            if "ヴィレア" in c.name:
                return 85
            if c.is_trigger:
                return -50
            return 50

        if "ハビタブルゾォン" in c.name:
            return 100
        if "ヴィレア" in c.name:
            return 85
        if "赫月" in c.name:
            cm_cnt = sum(1 for x in p.hand if "赫月" in x.name)
            return 75 if cm_cnt > 1 else 35
        if "リシアフェール" in c.name and c.base_grade >= 3:
            l_cnt = sum(1 for x in p.hand if "リシアフェール" in x.name and x.base_grade >= 3)
            return 60 if l_cnt >= 2 else 15
        if "祭禮" in c.name or "炎麗剣舞" in c.name:
            return 10
        if c.is_trigger:
            return 25 if ("Heal" in c.card_type or "Front" in c.card_type) else 35
        return None

    def choose_discard_card(
        self, p: PlayerState, for_stride: bool = False, is_guard_step: bool = False
    ) -> Optional[CardInstance]:
        """Selects discard fodder while enforcing CR 15.5 Persona Shield Ticket protection."""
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
                score = 99
            else:
                custom = self.deck_specific_discard_score(p, c, for_stride=for_stride)
                if custom is not None:
                    score = custom
                elif c.is_sentinel:
                    score = -80
                elif c.is_trigger:
                    score = 30 if ("Heal" in c.card_type or "Front" in c.card_type) else 40
                else:
                    score = 50
            return (-score, -c.base_power, -c.base_grade, c.name, c.uid)

        return min(candidates, key=_score_key)
