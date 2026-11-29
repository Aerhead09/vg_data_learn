"""
Nirvana Bagarvan (266KX6) - Ride Phase, Rideline AUTOs & Persona Ride
=====================================================================
Handles:
- G1 Reunion Blaze Maiden, Rino [AUTO]: Rode from G0 -> reveal G3 Nirvana in ride deck -> search "Trickstar" to hand + shuffle.
- G2 Weaving Prayers Blaze Maiden, Reiyu [AUTO]: Rode upon by G3 Nirvana -> SB1 -> top 7 search Blaze Maiden / <Talisman> / <Prayer Dragon> + shuffle.
- on_ride_deck_discard: Triggers Ars Vairina, Blessia, and Argneas on-discard AUTOs.
- execute_g3_plus_normal_ride: Persona Ride into Chakrabarthi Deity Dragon, Nirvana Bagarvan.
"""

from typing import Optional
from core.models import PlayerState, CardInstance, UnitState

_NIRVANA = "ニルヴァーナ"
_RINO = "リノ"
_REIYU = "レイユ"
_TRICKSTAR = "トリクスタ"
_ARS = "アルスヴェルリーナ"
_STRA = "ストラヴェルリーナ"
_APARAJEA = "アパラジア"
_ARGNEAS = "アルグネアス"
_CINDI = "シンディ"
_BLESSIA = "ブレシア"
_VAIRINA = "ヴェルリーナ"


def _is_reiyu_target(c: CardInstance) -> bool:
    nm = c.name
    return (
        "焔の巫女" in nm
        or _VAIRINA in nm
        or _TRICKSTAR in nm
        or _APARAJEA in nm
        or _ARGNEAS in nm
    )


class RideStrideMixin:
    """Rideline search abilities, ride-deck discard hooks, and Persona Ride."""

    def on_ride_deck_discard(self, p: PlayerState, disc: CardInstance):
        self._mulligan_on_discard_triggers(p, disc)

    def on_ride(self, p: PlayerState, old_vg: Optional[CardInstance], new_vg: CardInstance):
        # 1. G1 Reunion Blaze Maiden, Rino [AUTO]: Placed by riding from G0 -> reveal G3 Nirvana -> search Trickstar
        if _RINO in new_vg.name and old_vg is not None and old_vg.base_grade == 0:
            has_nirvana_rd = any(c.base_grade >= 3 and _NIRVANA in c.name for c in getattr(p, "ride_deck", []))
            if has_nirvana_rd:
                ts_cands = sorted(
                    [c for c in p.deck if _TRICKSTAR in c.name],
                    key=lambda c: (c.name, c.uid),
                )
                if ts_cands:
                    chosen = ts_cands[0]
                    p.deck.remove(chosen)
                    p.hand.append(chosen)
                    self.game.record_stat(p, new_vg.name, "skill_activations", 1)
                    self.game.log(f"  [Rino On-Ride]: Revealed G3 Nirvana -> Searched '{chosen.name}' to Hand!")
                self.game.rng.shuffle(p.deck)

        # 2. G2 Weaving Prayers Blaze Maiden, Reiyu [AUTO]: Rode upon by G3 Nirvana -> SB1 -> top 7 search
        if old_vg is not None and _REIYU in old_vg.name and new_vg.base_grade == 3 and _NIRVANA in new_vg.name:
            if len(p.soul) >= 1 and len(p.deck) >= 1:
                if self.game.pay_sb(p, 1):
                    top7 = p.deck[:7]
                    cands = [c for c in top7 if _is_reiyu_target(c)]
                    if cands:
                        has_ars = any(_ARS in h.name for h in p.hand)
                        has_stra = any(_STRA in h.name for h in p.hand)
                        has_apa = any(_APARAJEA in h.name for h in p.hand)
                        has_cindi = any(_CINDI in h.name for h in p.hand) or any(_CINDI in d.name for d in p.drop)

                        def _reiyu_prio(c: CardInstance):
                            nm = c.name
                            if not has_ars and _ARS in nm:
                                return (0, nm, c.uid)
                            if not has_apa and _APARAJEA in nm:
                                return (1, nm, c.uid)
                            if not has_stra and _STRA in nm:
                                return (2, nm, c.uid)
                            if not has_cindi and _CINDI in nm:
                                return (3, nm, c.uid)
                            if _VAIRINA in nm:
                                return (4, nm, c.uid)
                            if _ARGNEAS in nm or _TRICKSTAR in nm:
                                return (5, nm, c.uid)
                            if not c.is_trigger:
                                return (6, nm, c.uid)
                            return (7, nm, c.uid)

                        cands.sort(key=_reiyu_prio)
                        chosen = cands[0]
                        p.deck.remove(chosen)
                        p.hand.append(chosen)
                        self.game.record_stat(p, old_vg.name, "skill_activations", 1)
                        self.game.log(f"  [Reiyu Rode-Upon]: Paid SB1 -> Top 7 picked '{chosen.name}' to Hand!")
                    self.game.rng.shuffle(p.deck)

    def execute_g3_plus_normal_ride(self, p: PlayerState) -> bool:
        """Persona Ride into Chakrabarthi Deity Dragon, Nirvana Bagarvan from hand (CR 6.3.8)."""
        if p.vc is None or p.vc.card.base_grade < 3 or _NIRVANA not in p.vc.card.name:
            return False

        nirv_in_hand = sorted(
            [c for c in p.hand if c.base_grade == 3 and _NIRVANA in c.name],
            key=lambda c: (c.name, c.uid),
        )
        if not nirv_in_hand:
            return False

        ride_card = nirv_in_hand[0]
        old_vg = p.vc.card
        p.hand.remove(ride_card)
        p.soul.append(old_vg)
        p.vc = UnitState(card=ride_card, circle="VC", rested=False)
        p.ridden_this_turn = True
        self.game.record_stat(p, ride_card.name, "ridden_or_stridden", 1)

        if old_vg.base_grade >= 3 and old_vg.name == ride_card.name:
            p.persona_ride_active = True
            self.game.log(f"  🔥 [{p.name} PERSONA RIDE]: '{ride_card.name}'! Front Row +10,000 & Draw 1!")
            self.game.draw_cards(p, 1, reason="Persona Ride", source_card=ride_card.name)
        else:
            self.game.log(f"  [{p.name} Normal Ride]: Rode '{ride_card.name}'.")

        self.on_ride(p, old_vg, ride_card)
        return True
