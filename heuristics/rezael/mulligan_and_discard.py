"""
Rezael Veritas - Mulligan & Discard Phase Mixin
=============================================
Implements opening hand selection and turn-aware cost discard prioritization
strictly following EngineAPI.md and CRCheatsheet.md (including CR 15.5).
"""

from typing import List, Optional, Tuple
from core.models import CardInstance, PlayerState

_VERITAS = "G4 Miracle of the Moon, Rezael Veritas"
_FREIVULVZ = "G3 Phantasm True Beast of Twin Skies, Freivulvz"
_ORCADES = "G2 Knight of Vast Grace, Orcades"
_FLOWER = "G2 Flower Rain Angel"
_REFISTOL = "G2 Phantasm True Beast of Miracles, Refistol"
_NILBERIS = "G2 Knight of Swift Bow, Nilberis"
_DISSECTION = "G1 Dissection Angel"
_ORIFLAMME = "G2 Forefront Oriflamme (Sworn Battle Flag)"
_TWINCAST = "G2 Protection Twincast (Regalis Piece)"


class MulliganDiscardMixin:
    """Handles opening hand mulligan and deterministic discard scoring for Rezael Veritas."""

    mulligan_mixin_called_count: int = 0

    def select_mulligan_keeps(
        self, p: PlayerState
    ) -> Tuple[List[CardInstance], List[CardInstance]]:
        """Keep 1 Veritas, 1 Sentinel, key turn-2/3 setups (Orcades/Dissection/Flower/Refistol), reject triggers."""
        MulliganDiscardMixin.mulligan_mixin_called_count += 1
        keep: List[CardInstance] = []
        put_back: List[CardInstance] = []

        kept_veritas = False
        kept_pg = False
        kept_oriflamme = False
        kept_freivulvz = False
        kept_refistol = False
        kept_flower = False
        orcades_count = 0
        dissection_count = 0

        for c in p.hand:
            if c.is_trigger:
                put_back.append(c)
            elif c.name == _VERITAS and not kept_veritas:
                kept_veritas = True
                keep.append(c)
            elif c.is_sentinel and not kept_pg:
                kept_pg = True
                keep.append(c)
            elif c.name == _ORCADES and orcades_count < 2:
                orcades_count += 1
                keep.append(c)
            elif c.name == _DISSECTION and dissection_count < 2:
                dissection_count += 1
                keep.append(c)
            elif c.name == _FLOWER and not kept_flower:
                kept_flower = True
                keep.append(c)
            elif c.name == _REFISTOL and not kept_refistol:
                kept_refistol = True
                keep.append(c)
            elif c.name == _ORIFLAMME and p.going_second and not kept_oriflamme:
                kept_oriflamme = True
                keep.append(c)
            elif c.name == _FREIVULVZ and not kept_freivulvz and len(keep) < 4:
                kept_freivulvz = True
                keep.append(c)
            else:
                put_back.append(c)

        return keep, put_back

    def deck_specific_discard_score(
        self, p: PlayerState, c: CardInstance, for_stride: bool = False
    ) -> Optional[int]:
        """Higher score = discarded first; protects 10k shield Freivulvz & Oriflamme on opponent turn."""
        is_opponent_turn = (self.game.turn_player_key != p.key)
        already_on_veritas = (p.vc is not None and p.vc.card.name == _VERITAS)
        veritas_count = sum(1 for x in p.hand if x.name == _VERITAS)

        if is_opponent_turn:
            if c.is_sentinel:
                return 5
            if c.base_shield >= 50000 or "OverTrigger" in c.name or "Idosfaro" in c.name:
                return -90
            if _TWINCAST in c.name or "Twincast" in c.name:
                return 95
            if c.name == _VERITAS:
                if already_on_veritas:
                    return 94 if veritas_count >= 2 else 88
                return 80 if veritas_count >= 2 else 15
            if c.name == _ORIFLAMME:
                return 10
            if c.name == _FREIVULVZ:
                return 35
            if c.name in (_NILBERIS, _REFISTOL):
                return 75
            if c.name in (_ORCADES, _FLOWER):
                return 70
            if c.is_trigger:
                return 15
            return None

        if c.is_sentinel:
            return 5
        if c.base_shield >= 50000 or "OverTrigger" in c.name or "Idosfaro" in c.name:
            return -90
        if _TWINCAST in c.name or "Twincast" in c.name:
            return 96
        if c.name == _FREIVULVZ:
            return 88
        if c.name in (_NILBERIS, _REFISTOL):
            return 82
        if c.name == _VERITAS:
            if already_on_veritas:
                return 94
            return 75 if veritas_count >= 2 else -100
        if c.name == _ORIFLAMME:
            return 25
        return None

    def choose_discard_card(
        self, p: PlayerState, for_stride: bool = False, is_guard_step: bool = False
    ) -> Optional[CardInstance]:
        """Selects discard fodder deterministically while enforcing CR 15.5 Persona Shield protection."""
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
                score = 98
            else:
                custom = self.deck_specific_discard_score(p, c, for_stride=for_stride)
                if custom is not None:
                    score = custom
                elif c.is_sentinel:
                    score = -80
                elif c.is_trigger:
                    score = 30 if ("Heal" in c.name or "Front" in c.name or "Idylon" in c.name) else 40
                else:
                    score = 50
            return (-score, -c.base_power, -c.base_grade, c.name, c.uid)

        return min(candidates, key=_score_key)
