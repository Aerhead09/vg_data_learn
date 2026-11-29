"""
Altmile Policy: Mulligan & Discard Priority Mixin
=================================================
Handles opening hand mulligan selection and cost discard scoring for Altmile decks.
"""

from typing import List, Optional, Tuple
from core.models import PlayerState, CardInstance


class MulliganDiscardMixin:
    """Mixin for Mulligan and Discard decisions in Altmile decks."""

    def select_mulligan_keeps(self, p: PlayerState) -> Tuple[List[CardInstance], List[CardInstance]]:
        keep: List[CardInstance] = []
        put_back: List[CardInstance] = []
        has_stride_fodder = False
        has_pg = False
        g2_kept_count = 0
        g1_support_kept = 0
        kept_names = set()
        best_fodder = (
            "G1 Laurel Knight, Sicilus"
            if any(x.name == "G1 Laurel Knight, Sicilus" for x in p.hand)
            else (
                "G3 Blue Sky Knight, Altmile"
                if any(x.name == "G3 Blue Sky Knight, Altmile" for x in p.hand)
                else "G3 Knight of Great Spear (G2 in Deck/Drop)"
            )
        )

        for c in p.hand:
            if c.is_trigger:
                put_back.append(c)
                continue

            is_stride_fodder = (
                c.name in ("G3 Blue Sky Knight, Altmile", "G1 Laurel Knight, Sicilus")
                or (c.base_grade == 3 and "Great Spear" in c.name)
            )
            if is_stride_fodder:
                if not has_stride_fodder and c.name == best_fodder:
                    has_stride_fodder = True
                    keep.append(c)
                else:
                    put_back.append(c)
                continue

            if c.is_sentinel:
                if not has_pg:
                    has_pg = True
                    keep.append(c)
                else:
                    put_back.append(c)
                continue

            if any(k in c.name for k in ("Twincast", "Fire Regalis", "Primordial Heartblaze", "Oriflamme", "Nebula Knight Order")):
                if c.name not in kept_names:
                    kept_names.add(c.name)
                    keep.append(c)
                else:
                    put_back.append(c)
                continue

            if c.base_grade == 2:
                is_key_g2 = any(
                    k in c.name
                    for k in (
                        "Twin Sword",
                        "Livarot",
                        "Zero",
                        "Yscudyyd",
                        "Whitfred",
                        "Exalted Dragon",
                        "Turnarr",
                    )
                )
                if is_key_g2 and g2_kept_count < 2 and c.name not in kept_names:
                    g2_kept_count += 1
                    kept_names.add(c.name)
                    keep.append(c)
                else:
                    put_back.append(c)
                continue

            if c.base_grade == 1 and any(k in c.name for k in ("Cerrgaon", "Lien", "Bradiark", "Inflame Lion")):
                if g1_support_kept < 1 and c.name not in kept_names:
                    g1_support_kept += 1
                    kept_names.add(c.name)
                    keep.append(c)
                else:
                    put_back.append(c)
                continue

            put_back.append(c)

        return keep, put_back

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
