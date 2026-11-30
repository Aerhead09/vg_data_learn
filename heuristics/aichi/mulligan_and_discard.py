"""
Aichi Icon ("maxtune_aichi") - Mulligan & Discard Phase Mixin
============================================================
Handles opening hand mulligan, CR 15.5 Ticket: Persona Shield protection,
and deterministic discard scoring.
"""

from typing import Any, Dict, List, Optional, Tuple
from core.models import CardInstance, PlayerState

_ALFRED = "G3 King of Knights, Alfred (Aichi)"
_SSD = "G3 Soul Saver Dragon (Aichi)"
_GANCELOT = "G3 Solitary Knight, Gancelot"
_BLASTER_BLADE = "G2 Blaster Blade (Aichi)"
_AKANE = "G2 High Dog Breeder, Akane (Aichi)"
_GALLATIN = "G2 Knight of Silence, Gallatin (Aichi)"
_ZERO = "G2 Knight of Starry Skies, Zero (Gallatin)"
_YSCUDYYD = "G2 Knight of Divine White, Yscudyyd (Ace)"
_LIEN = "G1 Lake Maiden, Lien (Aichi)"
_CERRGAON = "G1 Cerrgaon"
_NEBULA = "G3 Nebula Knight Order (Path)"
_FIRE_REGALIS = "G3 Fire Regalis (Piece)"

_AICHI_MULLIGAN_SPEC: Dict[str, Any] = {
    "sort_hand": True,
    "keep_one_groups": ((_ALFRED, _SSD),),
    "max_pg": 1,
    "keep_orders": (_NEBULA, _FIRE_REGALIS),
    "max_orders": 1,
    "card_caps": {
        _LIEN: 2,
        _CERRGAON: 2,
        _AKANE: 1,
        _BLASTER_BLADE: 1,
        _YSCUDYYD: 1,
        _ZERO: 1,
        _GANCELOT: 1,
    },
}


class MulliganDiscardMixin:
    """Stateless Mixin handling opening hand mulligan and cost discard choices."""

    mulligan_mixin_called_count: int = 0

    def get_mulligan_spec(self, p: PlayerState) -> Optional[Dict[str, Any]]:
        return _AICHI_MULLIGAN_SPEC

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
        if (
            self.game.phase == "RIDE"
            and c.name == _LIEN
            and not getattr(p, "_aichi_lien_loot_discard", False)
        ):
            return 99  # Calls self to RC when discarded for Ride Deck cost
        if c.name == _GALLATIN:
            return 86  # Binds from Drop for +10k VG shield
        if c.name == _GANCELOT:
            ganc_cnt = sum(1 for x in p.hand if x.name == c.name)
            return 82 if ganc_cnt >= 2 else 65
        if c.name in (_ALFRED, _SSD):
            persona_cnt = sum(1 for x in p.hand if x.name in (_ALFRED, _SSD))
            return 75 if persona_cnt >= 2 else -70
        if c.name == _LIEN and getattr(p, "_aichi_lien_loot_discard", False):
            return 20
        return None
