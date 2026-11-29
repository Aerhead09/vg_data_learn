"""
Aichi Icon ("maxtune_aichi") - Mulligan & Discard Phase Mixin
============================================================
Handles opening hand mulligan, CR 15.5 Ticket: Persona Shield protection,
and deterministic discard scoring.
"""

from typing import List, Optional, Tuple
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


class MulliganDiscardMixin:
    """Stateless Mixin handling opening hand mulligan and cost discard choices."""

    mulligan_mixin_called_count: int = 0

    def select_mulligan_keeps(
        self, p: PlayerState
    ) -> Tuple[List[CardInstance], List[CardInstance]]:
        """Keep 1 Persona G3, 1 PG, key G1/G2 pieces (capped duplicates), and up to 1 Order."""
        MulliganDiscardMixin.mulligan_mixin_called_count += 1
        keep: List[CardInstance] = []
        put_back: List[CardInstance] = []

        has_persona_g3 = False
        has_pg = False
        gancelot_kept = 0
        order_kept = 0
        kept_counts = {}

        ordered_hand = sorted(
            p.hand, key=lambda c: (c.base_grade, -c.base_power, c.name, c.uid)
        )
        for c in ordered_hand:
            cnt = kept_counts.get(c.name, 0)
            if c.is_trigger:
                put_back.append(c)
            elif c.name in (_ALFRED, _SSD) and not has_persona_g3:
                has_persona_g3 = True
                keep.append(c)
            elif c.is_sentinel and not has_pg:
                has_pg = True
                keep.append(c)
            elif c.name in (_LIEN, _CERRGAON) and cnt < 2:
                kept_counts[c.name] = cnt + 1
                keep.append(c)
            elif c.name in (_AKANE, _BLASTER_BLADE, _YSCUDYYD, _ZERO) and cnt < 1:
                kept_counts[c.name] = cnt + 1
                keep.append(c)
            elif c.name in (_NEBULA, _FIRE_REGALIS) and order_kept == 0:
                order_kept += 1
                keep.append(c)
            elif c.name == _GANCELOT and gancelot_kept == 0:
                gancelot_kept += 1
                keep.append(c)
            else:
                put_back.append(c)

        return keep, put_back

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

    def choose_discard_card(
        self, p: PlayerState, for_stride: bool = False, is_guard_step: bool = False
    ) -> Optional[CardInstance]:
        """Selects discard fodder while enforcing CR 15.5 Persona Shield protection on own turn."""
        is_opponent_turn = self.game.turn_player_key != p.key
        if is_guard_step and is_opponent_turn:
            candidates = list(p.hand)
        else:
            candidates = [
                c
                for c in p.hand
                if not c.is_pseudo_ticket and "Persona Shield" not in c.name
            ]
        if not candidates:
            return None

        def _score_key(c: CardInstance):
            if c.is_pseudo_ticket or "Persona Shield" in c.name:
                score = 98
            else:
                custom = self.deck_specific_discard_score(p, c, for_stride=for_stride)
                if custom is not None:
                    score = custom
                elif c.name == _NEBULA:
                    score = 95
                elif c.name == _FIRE_REGALIS and not getattr(
                    p, "regalis_piece_used_game", False
                ):
                    score = 92
                elif c.is_sentinel:
                    score = -80
                elif c.is_trigger:
                    if "OverTrigger" in c.name:
                        score = -90
                    elif "Heal" in c.name or "Front" in c.name or "Idylon" in c.name:
                        score = 30
                    else:
                        score = 40
                else:
                    score = 50
            return (-score, -c.base_power, -c.base_grade, c.name, c.uid)

        return min(candidates, key=_score_key)
