"""
Universal Mulligan & Discard Helper (Phase 1A)
==============================================
Deck-agnostic, stateless opening-hand selector and deterministic discard helper.
Supports both:
- Declarative per-archetype Mulligan specs (`get_mulligan_spec(p)`), and
- Generic grade-curve fallback (G1 -> G2 -> G3 + 1 PG + reject triggers) for new decks.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from core.models import CardInstance, PlayerState


def _matches_any(name: str, patterns: Sequence[str]) -> bool:
    return any(pat in name for pat in patterns)


def _select_with_spec(
    p: PlayerState, spec: Dict[str, Any]
) -> Tuple[List[CardInstance], List[CardInstance]]:
    """
    Executes a declarative mulligan specification deterministically.

    Supported keys in `spec`:
      - `sort_hand`: bool (default False; True sorts hand by grade/-power/name/uid first)
      - `reject_patterns`: Sequence[str] (substring patterns always put back)
      - `preferred_fodder_groups`: Sequence[Sequence[str]] (ordered priority to keep 1 ride/stride fodder)
      - `keep_one_groups`: Sequence[Tuple[str, Sequence[str]]] (each group keeps at most 1 matching card)
      - `max_pg`: int (default 1)
      - `card_caps`: Dict[str, int] (substring pattern -> max copies to keep)
      - `keep_orders`: Sequence[str] (order substrings; kept up to `max_orders`, distinct by name)
      - `keep_orders_going_second`: Sequence[str] (kept up to 1 only when `p.going_second`)
      - `max_orders`: int (default 1; set None for distinct-per-name without total cap)
      - `key_g2_patterns`: Sequence[str] + `max_g2`: int (default 2, distinct by name)
      - `key_g1_patterns`: Sequence[str] + `max_g1`: int (default 1, distinct by name)
      - `max_total_keep`: Optional[int] (optional total hand keep cap)
    """
    keep: List[CardInstance] = []
    put_back: List[CardInstance] = []

    hand = (
        sorted(p.hand, key=lambda c: (c.base_grade, -c.base_power, c.name, str(c.uid)))
        if spec.get("sort_hand", False)
        else list(p.hand)
    )

    reject_patterns: Sequence[str] = spec.get("reject_patterns", ())
    preferred_fodder: Sequence[str] = spec.get("preferred_fodder_names", ())
    fodder_all_patterns: Sequence[str] = spec.get("fodder_patterns", ())
    keep_one_groups: Sequence[Sequence[str]] = spec.get("keep_one_groups", ())
    max_pg: int = spec.get("max_pg", 1)
    card_caps: Dict[str, int] = spec.get("card_caps", {})
    keep_orders: Sequence[str] = spec.get("keep_orders", ())
    keep_orders_g2nd: Sequence[str] = spec.get("keep_orders_going_second", ())
    max_orders: Optional[int] = spec.get("max_orders", 1)
    key_g2_patterns: Sequence[str] = spec.get("key_g2_patterns", ())
    max_g2: int = spec.get("max_g2", 2)
    key_g1_patterns: Sequence[str] = spec.get("key_g1_patterns", ())
    max_g1: int = spec.get("max_g1", 1)
    max_total_keep: Optional[int] = spec.get("max_total_keep", None)

    best_fodder_pat: Optional[str] = None
    if preferred_fodder:
        for pat in preferred_fodder:
            if any(pat in c.name for c in hand):
                best_fodder_pat = pat
                break

    has_fodder = False
    pg_kept = 0
    g2_kept = 0
    g1_kept = 0
    orders_kept = 0
    group_kept = [False] * len(keep_one_groups)
    kept_names: Dict[str, int] = {}
    cap_counts: Dict[str, int] = {}

    for c in hand:
        if max_total_keep is not None and len(keep) >= max_total_keep:
            put_back.append(c)
            continue

        if c.is_trigger or (reject_patterns and _matches_any(c.name, reject_patterns)):
            put_back.append(c)
            continue

        # 1. Preferred ride/stride fodder slot (keeps strictly 1 of highest priority available)
        if fodder_all_patterns and _matches_any(c.name, fodder_all_patterns):
            if not has_fodder and (best_fodder_pat is None or best_fodder_pat in c.name):
                has_fodder = True
                keep.append(c)
                kept_names[c.name] = kept_names.get(c.name, 0) + 1
            else:
                put_back.append(c)
            continue

        # 2. Mutually-exclusive keep-one groups (e.g. Persona G3 group: Alfred/SSD)
        matched_group = False
        for g_idx, g_pats in enumerate(keep_one_groups):
            if _matches_any(c.name, g_pats):
                matched_group = True
                if not group_kept[g_idx]:
                    group_kept[g_idx] = True
                    keep.append(c)
                    kept_names[c.name] = kept_names.get(c.name, 0) + 1
                else:
                    put_back.append(c)
                break
        if matched_group:
            continue

        # 3. Sentinels (PG)
        if c.is_sentinel:
            if pg_kept < max_pg:
                pg_kept += 1
                keep.append(c)
                kept_names[c.name] = kept_names.get(c.name, 0) + 1
            else:
                put_back.append(c)
            continue

        # 4. Going-second conditional orders (e.g. Oriflamme)
        if keep_orders_g2nd and _matches_any(c.name, keep_orders_g2nd):
            if p.going_second and kept_names.get(c.name, 0) == 0 and (max_orders is None or orders_kept < max_orders):
                orders_kept += 1
                keep.append(c)
                kept_names[c.name] = 1
            else:
                put_back.append(c)
            continue

        # 5. General keep orders
        if keep_orders and _matches_any(c.name, keep_orders):
            if kept_names.get(c.name, 0) == 0 and (max_orders is None or orders_kept < max_orders):
                orders_kept += 1
                keep.append(c)
                kept_names[c.name] = 1
            else:
                put_back.append(c)
            continue

        # 6. Explicit per-card copy caps
        matched_cap = False
        for pat, cap in card_caps.items():
            if pat in c.name:
                matched_cap = True
                cur_c = cap_counts.get(pat, 0)
                if cur_c < cap:
                    cap_counts[pat] = cur_c + 1
                    keep.append(c)
                    kept_names[c.name] = kept_names.get(c.name, 0) + 1
                else:
                    put_back.append(c)
                break
        if matched_cap:
            continue

        # 7. Key Grade 2 pool (distinct by name, capped at max_g2)
        if key_g2_patterns and c.base_grade == 2:
            if _matches_any(c.name, key_g2_patterns) and g2_kept < max_g2 and kept_names.get(c.name, 0) == 0:
                g2_kept += 1
                keep.append(c)
                kept_names[c.name] = 1
            else:
                put_back.append(c)
            continue

        # 8. Key Grade 1 pool (distinct by name, capped at max_g1)
        if key_g1_patterns and c.base_grade == 1:
            if _matches_any(c.name, key_g1_patterns) and g1_kept < max_g1 and kept_names.get(c.name, 0) == 0:
                g1_kept += 1
                keep.append(c)
                kept_names[c.name] = 1
            else:
                put_back.append(c)
            continue

        put_back.append(c)

    return keep, put_back


class UniversalMulliganHelper:
    """Stateless opening-hand mulligan helper called from BaseDeckPolicy."""

    @staticmethod
    def select_mulligan_keeps(
        policy: Any, p: PlayerState
    ) -> Tuple[List[CardInstance], List[CardInstance]]:
        spec = policy.get_mulligan_spec(p)
        if spec is not None:
            return _select_with_spec(p, spec)

        # Generic grade-curve fallback for archetypes without a custom spec:
        # Reject triggers; keep max 1 PG, max 1 G3 (Persona/ride target),
        # up to 2 distinct G2s, up to 2 distinct G1s, and max 1 Order.
        keep: List[CardInstance] = []
        put_back: List[CardInstance] = []
        kept_names = set()
        pg_kept = 0
        g3_kept = 0
        g2_kept = 0
        g1_kept = 0
        ord_kept = 0

        for c in sorted(p.hand, key=lambda x: (x.base_grade, -x.base_power, x.name, str(x.uid))):
            if c.is_trigger:
                put_back.append(c)
            elif c.is_sentinel:
                if pg_kept < 1:
                    pg_kept += 1
                    keep.append(c)
                else:
                    put_back.append(c)
            elif c.is_order:
                if ord_kept < 1 and c.name not in kept_names:
                    ord_kept += 1
                    kept_names.add(c.name)
                    keep.append(c)
                else:
                    put_back.append(c)
            elif c.base_grade >= 3:
                if g3_kept < 1 and c.name not in kept_names:
                    g3_kept += 1
                    kept_names.add(c.name)
                    keep.append(c)
                else:
                    put_back.append(c)
            elif c.base_grade == 2:
                if g2_kept < 2 and c.name not in kept_names:
                    g2_kept += 1
                    kept_names.add(c.name)
                    keep.append(c)
                else:
                    put_back.append(c)
            elif c.base_grade == 1:
                if g1_kept < 2 and c.name not in kept_names:
                    g1_kept += 1
                    kept_names.add(c.name)
                    keep.append(c)
                else:
                    put_back.append(c)
            else:
                put_back.append(c)

        return keep, put_back
