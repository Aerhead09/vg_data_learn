"""
Altmile Policy: Mulligan & Discard Priority Mixin
=================================================
Handles opening hand mulligan selection and cost discard scoring for Altmile decks.
"""

from typing import Any, Dict, List, Optional, Tuple
from core.models import PlayerState, CardInstance

_ALTMILE_MULLIGAN_SPEC: Dict[str, Any] = {
    "sort_hand": False,
    "preferred_fodder_names": (
        "G1 Laurel Knight, Sicilus",
        "G3 Blue Sky Knight, Altmile",
        "Great Spear",
    ),
    "fodder_patterns": (
        "G1 Laurel Knight, Sicilus",
        "G3 Blue Sky Knight, Altmile",
        "Great Spear",
    ),
    "max_pg": 1,
    "keep_orders": (
        "Twincast",
        "Fire Regalis",
        "Primordial Heartblaze",
        "Oriflamme",
        "Nebula Knight Order",
    ),
    "max_orders": None,
    "key_g2_patterns": (
        "Twin Sword",
        "Livarot",
        "Zero",
        "Yscudyyd",
        "Whitfred",
        "Exalted Dragon",
        "Turnarr",
    ),
    "max_g2": 2,
    "key_g1_patterns": ("Cerrgaon", "Lien", "Bradiark", "Inflame Lion"),
    "max_g1": 1,
}


class MulliganDiscardMixin:
    """Mixin for Mulligan and Discard decisions in Altmile decks."""

    def get_mulligan_spec(self, p: PlayerState) -> Optional[Dict[str, Any]]:
        return _ALTMILE_MULLIGAN_SPEC

    def deck_specific_discard_score(self, p: PlayerState, c: CardInstance, for_stride: bool = False) -> Optional[int]:
        if c.is_pseudo_ticket or "Persona Shield" in c.name:
            return -1000
        if for_stride and c.name == "G3 Knight of Great Spear (G2 in Deck/Drop)":
            return 100
        if "Primordial Heartblaze" in c.name and not for_stride:
            return 94
        if c.name == "G2 Protection Twincast (Regalis Piece)":
            return 90
        if c.name == "G2 Soaring Knight, Whitfred":
            return 85
        if c.name == "G3 Knight of Great Spear (G2 in Deck/Drop)":
            return 80
        if c.name == "G1 Lake Maiden, Lien (Aichi)":
            lien_cnt = sum(1 for x in p.hand if x.name == "G1 Lake Maiden, Lien (Aichi)")
            if lien_cnt >= 2:
                return 75
        if "Bradiark" in c.name and not for_stride:
            bradiark_in_drop = any("Bradiark" in x.name for x in p.drop)
            if not bradiark_in_drop:
                return 96
        if c.name in ("G3 Blue Sky Knight, Altmile", "G1 Laurel Knight, Sicilus"):
            fodder_cnt = sum(
                1 for x in p.hand if x.name in ("G3 Blue Sky Knight, Altmile", "G1 Laurel Knight, Sicilus")
            )
            return 60 if fodder_cnt >= 2 else -50
        return None
