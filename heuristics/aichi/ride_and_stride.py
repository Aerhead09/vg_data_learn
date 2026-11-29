"""
Aichi Icon ("maxtune_aichi") - Ride Line & Cross-Name Persona Ride Mixin
=======================================================================
Handles Wingal + Barcgal rideline, Blaster Blade On-Ride retire,
Lien Ride-Phase discard self-call, and Alfred/Soul Saver cross-name Persona Ride.
"""

from typing import Optional
from core.models import CardInstance, PlayerState, UnitState

_BARCGAL = "G0 Barcgal (Aichi)"
_WINGAL = "G1 Wingal (Aichi)"
_BLASTER_BLADE = "G2 Blaster Blade (Aichi)"
_ALFRED = "G3 King of Knights, Alfred (Aichi)"
_SSD = "G3 Soul Saver Dragon (Aichi)"
_LIEN = "G1 Lake Maiden, Lien (Aichi)"
_BACK_SLOTS = ("BL", "BC", "BR")
_ALL_CALL_SLOTS = ("BL", "BC", "BR", "FL", "FR")


class RideStrideMixin:
    """Stateless Mixin handling rideline skills, Lien ride-discard, and Persona Ride."""

    def on_ride(self, p: PlayerState, old_vg: CardInstance, new_vg: CardInstance):
        """Resolves G1 Wingal (Barcgal call) and G2 Blaster Blade On-Ride retire."""
        if new_vg.name == _WINGAL:
            has_g3_aichi_rd = any(
                c.base_grade == 3 and p.is_aichi_card(c)
                for c in getattr(p, "ride_deck", [])
            )
            barc = sorted(
                [c for c in p.soul if c.name == _BARCGAL and c.is_unit and not c.is_sentinel],
                key=lambda c: (c.name, c.uid),
            )
            bc_occupied_standing = (
                p.rc.get("BC") is not None and not p.rc["BC"].rested
            )
            if has_g3_aichi_rd and barc and not bc_occupied_standing:
                b_card = barc[0]
                p.soul.remove(b_card)
                self.game.record_stat(p, new_vg.name, "skill_activations", 1)
                u = self.game.place_unit_on_rc(
                    p, b_card, "BC", called_by_ability=True, source_card=new_vg.name
                )
                self.game.log(
                    f"  [Wingal On-Ride [AUTO]]: Revealed G3 Aichi from Ride Deck -> Called '{b_card.name}' from Soul to BC!"
                )
                self.resolve_on_place_rc(p, u, from_hand=False)

        elif new_vg.name == _BLASTER_BLADE:
            if hasattr(self, "_main_blaster_blade_retire"):
                self._main_blaster_blade_retire(p, new_vg)

    def on_ride_deck_discard(self, p: PlayerState, disc: CardInstance):
        """Lien [AUTO]: When discarded from hand during Ride Phase -> Call to RC (SB1 for Stand)."""
        if disc.name != _LIEN or disc not in p.drop or not p.vg_has_aichi_icon():
            return

        slot = next((s for s in _BACK_SLOTS if p.rc.get(s) is None), None)
        if slot is None:
            slot = next((s for s in _ALL_CALL_SLOTS if p.rc.get(s) is None), None)
        if slot is None:
            return

        p.drop.remove(disc)
        protected_names = [_BLASTER_BLADE, _BARCGAL, _ALFRED, _SSD]
        non_protected_soul = [
            c for c in p.soul if c.name not in protected_names
        ]
        stand_it = False
        if non_protected_soul and self.game.pay_sb(
            p, 1, exclude_names=protected_names
        ):
            stand_it = True

        u = self.game.place_unit_on_rc(
            p, disc, slot, called_by_ability=True, source_card=disc.name
        )
        u.rested = not stand_it
        self.game.record_stat(p, disc.name, "skill_activations", 1)
        self.game.log(
            f"  [Lien Ride-Discard [AUTO]]: Called '{disc.name}' from Drop to {slot} in [{'Stand' if stand_it else 'Rest'}]!"
        )
        self.resolve_on_place_rc(p, u, from_hand=False)

    def execute_g3_plus_normal_ride(self, p: PlayerState):
        """Cross-Name Persona Ride: Alfred / Soul Saver over any G3 Aichi Icon VG."""
        if (
            p.vc is None
            or p.vc.card.base_grade < 3
            or not p.vg_has_aichi_icon()
            or getattr(p, "ridden_this_turn", False)
        ):
            return

        alfreds = sorted(
            [c for c in p.hand if c.name == _ALFRED],
            key=lambda c: (-c.base_power, c.name, c.uid),
        )
        ssds = sorted(
            [c for c in p.hand if c.name == _SSD],
            key=lambda c: (-c.base_power, c.name, c.uid),
        )
        ride_card: Optional[CardInstance] = None

        if ssds and p.rg_count >= 3 and self.game.can_pay_cb(p, 1):
            ride_card = ssds[0]
        elif alfreds:
            ride_card = alfreds[0]
        elif ssds:
            ride_card = ssds[0]

        if ride_card is None:
            return

        p.hand.remove(ride_card)
        old_vg = p.vc.card
        p.soul.append(old_vg)
        p.vc = UnitState(card=ride_card, circle="VC", rested=False)
        p.ridden_this_turn = True
        p.persona_ride_active = True
        self.game.record_stat(p, ride_card.name, "ridden_or_stridden", 1)
        self.game.log(
            f"  [PERSONA RIDE -> VC]: Rode '{ride_card.name}' over '{old_vg.name}'! "
            f"(Front Row +10000 Power this turn & Draw 1!)"
        )
        self.game.draw_cards(
            p, 1, reason="Persona Ride (CR 7.15.1.4)", source_card=ride_card.name
        )
        self.on_ride(p, old_vg, ride_card)
