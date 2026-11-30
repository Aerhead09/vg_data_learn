"""Liael=Odium: Mulligan, Discard Scoring & Laela Discard-Call Mixin."""

from typing import Any, Dict, List, Optional, Tuple
from core.models import CardInstance, PlayerState

_BACK_SLOTS = ("BL", "BC", "BR")

_ODIUM_MULLIGAN_SPEC: Dict[str, Any] = {
    "sort_hand": False,
    "max_pg": 1,
    "keep_orders": ("断罪", "Distorted"),
    "max_orders": 1,
    "keep_one_groups": (
        ("アニムス", "Animus"),
        ("アナクロノス", "ウルト", "アヴァリス"),
    ),
}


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

    def get_mulligan_spec(self, p: PlayerState) -> Optional[Dict[str, Any]]:
        return _ODIUM_MULLIGAN_SPEC

    def select_mulligan_keeps(
        self, p: PlayerState
    ) -> Tuple[List[CardInstance], List[CardInstance]]:
        """Delegates opening-hand selection to BaseDeckPolicy's UniversalMulliganHelper."""
        MulliganDiscardMixin.mulligan_mixin_called_count += 1
        return super().select_mulligan_keeps(p)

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

        is_opponent_turn = (self.game is not None and self.game.turn_player_key != p.key)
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
