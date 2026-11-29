"""
Chronojet Policy: Mulligan & Discard Priority Mixin
=================================================
Handles opening hand mulligan selection and cost discard scoring.
"""

from typing import List, Optional, Tuple
from core.models import CardInstance, PlayerState

_STRIDE_FODDER = ("バリフ", "ノクタルジオ")


def _mull_is_chronojet_g3(c: CardInstance) -> bool:
    return c.base_grade == 3 and ("Chronojet" in c.name or "クロノジェット" in c.name)


def _mull_is_stride_fodder(c: CardInstance) -> bool:
    return any(k in c.name for k in _STRIDE_FODDER) or _mull_is_chronojet_g3(c)


class MulliganDiscardMixin:
    """Mixin for Mulligan and Discard decisions in Chronojet Dragon decks."""

    def select_mulligan_keeps(
        self, p: PlayerState
    ) -> Tuple[List[CardInstance], List[CardInstance]]:
        """Keeps 1 each of Sentinel, Stride fodder, Upstream, Naama, Clockwize, and fallback Steam Breath."""
        keep: List[CardInstance] = []
        put_back: List[CardInstance] = []

        has_primary_fodder = any(_mull_is_stride_fodder(c) for c in p.hand)
        kept_sentinel = False
        kept_fodder = False
        kept_upstream = False
        kept_naama = False
        kept_clockwise = False
        kept_steam_breath = False

        for c in p.hand:
            if c.is_trigger:
                put_back.append(c)
            elif c.is_sentinel and not kept_sentinel:
                keep.append(c)
                kept_sentinel = True
            elif _mull_is_stride_fodder(c) and not kept_fodder:
                keep.append(c)
                kept_fodder = True
            elif "アップストリーム" in c.name and not kept_upstream:
                keep.append(c)
                kept_upstream = True
            elif "ナアマ" in c.name and not kept_naama:
                keep.append(c)
                kept_naama = True
            elif "クロックワイズ" in c.name and not kept_clockwise:
                keep.append(c)
                kept_clockwise = True
            elif "スチームブレス" in c.name and not has_primary_fodder and not kept_steam_breath:
                keep.append(c)
                kept_steam_breath = True
            else:
                put_back.append(c)

        return keep, put_back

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

        is_opponent_turn = self.game.turn_player_key != p.key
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
            if self.game.phase == "RIDE" and (p.energy >= 3 or p.face_up_damage_count >= 1):
                return 100
            return 5
        if "クロックワイズ" in c.name:
            return 90
        if "ノクタルジオ" in c.name:
            return 85 if (self.game.phase == "RIDE" and p.vg_grade() == 2) else 65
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

    def choose_discard_card(
        self, p: PlayerState, for_stride: bool = False, is_guard_step: bool = False
    ) -> Optional[CardInstance]:
        """Selects discard fodder deterministically while respecting CR 15.5 Persona Shield."""
        is_opponent_turn = self.game.turn_player_key != p.key
        if is_guard_step and is_opponent_turn:
            candidates = list(p.hand)
        else:
            candidates = [
                c for c in p.hand
                if not c.is_pseudo_ticket and "Persona Shield" not in c.name
            ]
        if not candidates:
            return None

        def _discard_key(c: CardInstance):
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

        return min(candidates, key=_discard_key)
