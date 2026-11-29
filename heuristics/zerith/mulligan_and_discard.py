"""Zerith Mirazh: Mulligan & Cost Discard Priority Mixin."""

from typing import List, Optional, Tuple
from core.models import CardInstance, PlayerState

_MAGICK_ORDERS = (
    "回復魔法 エクスルーナス",
    "促進魔法 ヴォクストール",
    "強化魔法 スタルキング",
)


def _is_mirage(name: str) -> bool:
    return ("幻影" in name or "Mirage" in name or "Fantôme" in name) and not (
        "幻創" in name or "Mirazh" in name
    )


class MulliganDiscardMixin:
    """Handles opening hand mulligan and discard scoring for Zerith Mirazh."""

    mulligan_mixin_called_count: int = 0

    def select_mulligan_keeps(
        self, p: PlayerState
    ) -> Tuple[List[CardInstance], List[CardInstance]]:
        """Keep PG, Persona Ride, Einelk, Raindalt, G2 beater; return Triggers, G3 Mirages & 1-of Set Orders."""
        MulliganDiscardMixin.mulligan_mixin_called_count += 1
        keep: List[CardInstance] = []
        put_back: List[CardInstance] = []

        kept_pg = False
        kept_einelk = False
        kept_raindalt = False
        kept_persona = False
        kept_g2_beater = False

        for c in p.hand:
            if c.is_trigger:
                put_back.append(c)
            elif c.name in _MAGICK_ORDERS:
                put_back.append(c)
            elif c.is_sentinel and not kept_pg:
                keep.append(c)
                kept_pg = True
            elif "ゼーリス “幻創”" in c.name and not kept_persona:
                keep.append(c)
                kept_persona = True
            elif "エィネルク" in c.name and not kept_einelk:
                keep.append(c)
                kept_einelk = True
            elif "レインダルト" in c.name and not kept_raindalt:
                keep.append(c)
                kept_raindalt = True
            elif ("フォンタイン" in c.name or "エィネルク" in c.name) and not kept_g2_beater:
                keep.append(c)
                kept_g2_beater = True
            elif c.base_grade >= 3 and _is_mirage(c.name):
                put_back.append(c)
            else:
                put_back.append(c)

        return keep, put_back

    def deck_specific_discard_score(
        self, p: PlayerState, c: CardInstance, for_stride: bool = False
    ) -> Optional[int]:
        """Higher score = discarded first."""
        is_opponent_turn = (self.game.turn_player_key != p.key)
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

    def choose_discard_card(
        self, p: PlayerState, for_stride: bool = False, is_guard_step: bool = False
    ) -> Optional[CardInstance]:
        """Selects discard fodder while enforcing Ticket: Persona Shield CR 15.5 protection."""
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
