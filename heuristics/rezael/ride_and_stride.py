"""Rezael Veritas: Ride Line Progression & Grade 4 Normal Ride Mixin."""

from typing import List, Optional
from core.models import CardInstance, PlayerState, UnitState

_AZENCIEL = "G2 Knight of True Courage, Azenciel"
_G3_REZAEL = "G3 Fated One of Miracles, Rezael"
_VERITAS = "G4 Miracle of the Moon, Rezael Veritas"


def _ride_search_key(c: CardInstance, prefer_veritas: bool):
    if c.name == _VERITAS:
        pri = 100 if prefer_veritas else 70
    elif "Refistol" in c.name:
        pri = 90
    elif "Freivulvz" in c.name:
        pri = 85
    elif "Rezael" in c.name:
        pri = 80
    else:
        pri = 50
    return (-pri, -c.base_power, -c.base_grade, c.name, c.uid)


class RideStrideMixin:
    """Handles Bentesta & Azenciel rideline triggers and G4 Rezael Veritas Normal Ride."""

    def on_ride(self, p: PlayerState, old_vg: CardInstance, new_vg: CardInstance):
        """Resolves Bentesta top-7 search/BC call+SC1 and Azenciel Gate of the Moon placement."""
        if new_vg.name == _AZENCIEL and "Bentesta" in old_vg.name:
            top7 = p.deck[:7]
            matches = [
                c for c in top7
                if ("Rezael" in c.name or "Phantasm True Beast" in c.name)
            ]
            veritas_in_hand = any(c.name == _VERITAS for c in p.hand)
            chosen: Optional[CardInstance] = None
            if matches:
                chosen = min(matches, key=lambda c: _ride_search_key(c, not veritas_in_hand))

            if chosen is not None:
                p.deck.remove(chosen)
                p.hand.append(chosen)
                p.drawn_set_this_game.add(chosen.name)
                self.game.record_stat(p, chosen.name, "total_drawn", 1)
                self.game.record_stat(p, old_vg.name, "skill_activations", 1)
                self.game.rng.shuffle(p.deck)
                self.game.log(f"  [Bentesta [AUTO]]: Looked at top 7 -> Added '{chosen.name}' to Hand!")
            else:
                self.game.rng.shuffle(p.deck)
                b_slot = next((s for s in ("BC", "BL", "BR") if p.rc.get(s) is None), None)
                if old_vg in p.soul and b_slot is not None:
                    p.soul.remove(old_vg)
                    self.game.place_unit_on_rc(
                        p, old_vg, b_slot, called_by_ability=True, source_card=old_vg.name
                    )
                    self.game.record_stat(p, old_vg.name, "skill_activations", 1)
                    if len(p.deck) > 0:
                        sc = p.deck.pop(0)
                        p.soul.append(sc)
                        self.game.log(f"  [Bentesta [AUTO]]: Called Bentesta to BC & Soul-Charged '{sc.name}'!")

        elif new_vg.name == _G3_REZAEL and "Azenciel" in old_vg.name:
            if not p.has_gate_of_the_moon:
                p.order_zone.append("Token: Gate of the Moon")
                self.game.record_stat(p, old_vg.name, "skill_activations", 1)
                self.game.log("  🌙 [Azenciel [AUTO]]: Placed 'Token: Gate of the Moon' into Order Zone!")

    def execute_g3_plus_normal_ride(self, p: PlayerState):
        """Normal Ride G4 Miracle of the Moon, Rezael Veritas over G3 Rezael (respects ride locks)."""
        if (
            p.vc is None
            or getattr(p, "ridden_this_turn", False)
            or p.vg_grade() < 3
            or p.vc.card.name == _VERITAS
            or "Rezael" not in p.vc.card.name
        ):
            return

        cands: List[CardInstance] = sorted(
            [
                c for c in p.hand
                if c.name == _VERITAS
                and (not p.divine_skill_used_game or "Rezael" in c.name)
                and (not p.has_gate_of_the_moon or "Rezael Veritas" in c.name)
            ],
            key=lambda c: (-c.base_power, c.name, c.uid),
        )
        if not cands:
            return

        ride_card = cands[0]
        p.hand.remove(ride_card)
        old_vg = p.vc.card
        p.soul.append(old_vg)
        p.vc = UnitState(card=ride_card, circle="VC", rested=False)
        p.ridden_this_turn = True
        self.game.record_stat(p, ride_card.name, "ridden_or_stridden", 1)
        self.game.log(
            f"  🌕 [{p.name} Normal Ride -> VC]: Rode Grade 4 '{ride_card.name}' over '{old_vg.name}'!"
        )
        self.on_ride(p, old_vg, ride_card)
