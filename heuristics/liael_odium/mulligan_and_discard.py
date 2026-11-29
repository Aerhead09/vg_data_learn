"""Liael=Odium: Mulligan, Discard Scoring & Laela Discard-Call Mixin."""

from typing import List, Optional, Tuple
from core.models import CardInstance, PlayerState

_BACK_SLOTS = ("BL", "BC", "BR")


class MulliganDiscardMixin:
    """Handles opening hand selection, CR 15.5 discard scoring, and Laela discard triggers."""

    mulligan_mixin_called_count: int = 0

    def _mulligan_is_ticket(self, c: CardInstance) -> bool:
        return c.is_pseudo_ticket or "Persona Shield" in c.name

    def _mulligan_discardable_hand(self, p: PlayerState) -> List[CardInstance]:
        return [c for c in p.hand if not self._mulligan_is_ticket(c)]

    def _mulligan_resolve_laela_discard(
        self, p: PlayerState, disc: CardInstance, reserve_soul: int = 0
    ) -> bool:
        """Laela [AUTO]: When discarded during own turn with Destined Timepiece, SB1 -> call to back row."""
        if not ("ラエラ" in disc.name or "Laela" in disc.name):
            return False
        has_tp = getattr(p, "has_destined_timepiece", False) or any(
            "時辰儀" in z or "Destined Timepiece" in z for z in getattr(p, "order_zone", [])
        )
        if not has_tp or disc not in p.drop or len(p.soul) < 1 + reserve_soul:
            return False

        open_back = [s for s in _BACK_SLOTS if p.rc.get(s) is None]
        if not open_back:
            return False

        slot = open_back[0]
        if self.game.pay_sb(p, 1, exclude_names=None):
            p.drop.remove(disc)
            nu = self.game.place_unit_on_rc(
                p, disc, slot=slot, called_by_ability=True, source_card=disc.name
            )
            self.game.record_stat(p, disc.name, "skill_activations", 1)
            self.game.log(f"  ⚙️ [AUTO] 'スチームパフォーマー ラエラ' called to {slot} on discard!")
            self.resolve_on_place_rc(p, nu, from_hand=False)
            return True
        return False

    def select_mulligan_keeps(
        self, p: PlayerState
    ) -> Tuple[List[CardInstance], List[CardInstance]]:
        """Opening hand mulligan: reject triggers; keep 1 PG, 1 Distorted Bane, 1 Animus, 1 beater."""
        MulliganDiscardMixin.mulligan_mixin_called_count += 1
        keep: List[CardInstance] = []
        put_back: List[CardInstance] = []

        has_pg = False
        has_order = False
        has_animus = False
        has_beater = False

        for c in p.hand:
            if c.is_trigger:
                put_back.append(c)
            elif c.is_sentinel and not has_pg:
                keep.append(c)
                has_pg = True
            elif ("断罪" in c.name or "Distorted" in c.name) and not has_order:
                keep.append(c)
                has_order = True
            elif ("アニムス" in c.name or "Animus" in c.name) and not has_animus:
                keep.append(c)
                has_animus = True
            elif ("アナクロノス" in c.name or "ウルト" in c.name or "アヴァリス" in c.name) and not has_beater:
                keep.append(c)
                has_beater = True
            else:
                put_back.append(c)

        return keep, put_back

    def deck_specific_discard_score(
        self, p: PlayerState, c: CardInstance, for_stride: bool = False
    ) -> Optional[int]:
        """Higher score = discarded first. Strictly preserves OverTrigger, Sentinels, and sole Persona Ride."""
        if "Over" in c.card_type or "OverTrigger" in c.name or "ヴァルナート" in c.name or c.base_shield == 50000:
            return -90
        if c.is_sentinel:
            return -80
        if c.is_trigger:
            return -50

        is_opponent_turn = (self.game.turn_player_key != p.key)
        liael_copies = sum(
            1 for hc in p.hand if ("アニムス" in hc.name or "オディウム" in hc.name)
        )

        if is_opponent_turn:
            if "断罪" in c.name or "Distorted" in c.name:
                return 98
            if "アナクロノス" in c.name or "Anachronos" in c.name:
                return 95
            if "アニムス" in c.name or "オディウム" in c.name:
                return 75 if liael_copies >= 2 else -75
            if any(k in c.name for k in ("アヴァリス", "ティックダウン", "ウルト", "ナアマ")):
                return 40
            if "ラエラ" in c.name:
                return 30
            if "アン・ムーナ" in c.name:
                return 20
            if c.is_unit:
                return 35
            return 10

        has_tp = getattr(p, "has_destined_timepiece", False) or any(
            "時辰儀" in z or "Destined Timepiece" in z for z in getattr(p, "order_zone", [])
        )
        if ("ラエラ" in c.name or "Laela" in c.name) and has_tp:
            return 100
        if "アン・ムーナ" in c.name or "Moona" in c.name:
            return 90
        if "アナクロノス" in c.name or "Anachronos" in c.name:
            return 85
        if "断罪" in c.name or "Distorted" in c.name:
            return 80
        if c.is_unit:
            if "アニムス" in c.name or "オディウム" in c.name:
                return 60 if liael_copies >= 2 else 15
            return 65
        return None

    def choose_discard_card(
        self, p: PlayerState, for_stride: bool = False, is_guard_step: bool = False
    ) -> Optional[CardInstance]:
        """Selects discard fodder while enforcing Ticket: Persona Shield CR 15.5 protection on own turn."""
        is_opponent_turn = (self.game.turn_player_key != p.key)
        candidates = list(p.hand) if (is_guard_step and is_opponent_turn) else self._mulligan_discardable_hand(p)
        if not candidates:
            return None

        def _score_key(c: CardInstance):
            if self._mulligan_is_ticket(c):
                score = 98
            else:
                custom = self.deck_specific_discard_score(p, c, for_stride=for_stride)
                if custom is not None:
                    score = custom
                elif c.is_sentinel:
                    score = -80
                elif c.is_trigger:
                    score = -50
                else:
                    score = 50
            return (-score, -c.base_power, -c.base_grade, c.name, c.uid)

        return min(candidates, key=_score_key)
