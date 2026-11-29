"""Liael=Draconis: Rideline (Adolfus/Elgenia) & G3+ Normal/Persona Ride Mixin."""

from typing import List
from core.models import CardInstance, PlayerState, UnitState

_DRACONIS = ("ドラコニス", "Draconis")
_AMORTA = ("アモルタ", "Amorta")
_LIAEL = ("リィエル", "Liael")
_GAB = ("ガブエリウス", "Gabwelius")
_KIKIL = ("キキィル",)
_GRAIL = ("恩寵湛えし聖なる杯", "Gratias Gradale")


def _ride_has(name: str, keys) -> bool:
    return any(k in name for k in keys)


class RideStrideMixin:
    """Resolves Adolfus & Elgenia on-ride triggers and Draconis/Amorta G3 Normal Rides."""

    def on_ride(self, p: PlayerState, old_vg: CardInstance, new_vg: CardInstance):
        """Resolves G1 Adolfus (SB1 Draw 2 Discard 1 Normal/2 Any) and G2 Elgenia (Drop recycle + Draw 1)."""
        if ("アドルファス" in old_vg.name or "Adolfus" in old_vg.name) and (
            "エルジェニア" in new_vg.name or "Elegenia" in new_vg.name
        ):
            self._ride_resolve_adolfus(p, old_vg)
        elif ("エルジェニア" in old_vg.name or "Elegenia" in old_vg.name) and (
            new_vg.base_grade >= 3 and _ride_has(new_vg.name, _LIAEL)
        ):
            self._ride_resolve_elgenia(p, old_vg)

    def _ride_resolve_adolfus(self, p: PlayerState, old_vg: CardInstance):
        """Adolfus [AUTO]: COST [SB1], draw 2, discard up to 1 normal unit; if not, discard 2 cards."""
        if len(p.soul) < 1 or len(p.deck) < 2:
            return
        if not self.game.pay_sb(p, 1):
            return

        self.game.record_stat(p, old_vg.name, "skill_activations", 1)
        self.game.draw_cards(p, 2, reason="Adolfus [AUTO]", source_card=old_vg.name)

        norm_disc = self._mulligan_choose_adolfus_normal_discard(p)
        if norm_disc is not None:
            self.game.discard_from_hand(p, norm_disc, reason="Adolfus Normal Unit Discard")
            self.game.log(
                f"  [Adolfus [AUTO]]: SB(1) -> Drew 2, discarded Normal Unit '{norm_disc.name}'!"
            )
            return

        # Mandatory fallback: discard 2 cards from hand if no normal unit was discarded
        discarded_names: List[str] = []
        for _ in range(2):
            cand = self.choose_discard_card(p, for_stride=False)
            if cand is None:
                break
            self.game.discard_from_hand(p, cand, reason="Adolfus 2-Card Discard Fallback")
            discarded_names.append(cand.name)
        self.game.log(
            f"  [Adolfus [AUTO]]: SB(1) -> Drew 2, discarded {discarded_names} (no normal unit discarded)."
        )

    def _ride_resolve_elgenia(self, p: PlayerState, old_vg: CardInstance):
        """Elgenia [AUTO]: Return any number of normal units from Drop to deck bottom; if >=3, draw 1."""
        normals_in_drop = [
            c for c in p.drop
            if c.is_unit and not c.is_trigger and not c.is_order
        ]
        if len(normals_in_drop) < 3 or len(p.deck) < 1:
            return

        opp = self.game.opponent_of(p)
        need_divine_target = (
            opp is not None
            and opp.vg_grade() >= 3
            and not p.divine_skill_used_game
            and not any(s.base_grade >= 3 and _ride_has(s.name, _LIAEL) for s in p.soul)
        )

        # Protect 1 Divine Skill Liael in Drop (if needed) and 1 top ACT bind target (if >=4 normals exist)
        protected_uids = set()
        if need_divine_target:
            liael_drops = sorted(
                [c for c in normals_in_drop if c.base_grade >= 3 and _ride_has(c.name, _LIAEL)],
                key=lambda c: (0 if _ride_has(c.name, _DRACONIS) else 1, c.name, c.uid),
            )
            if liael_drops:
                protected_uids.add(liael_drops[0].uid)

        remaining = [c for c in normals_in_drop if c.uid not in protected_uids]
        if len(remaining) >= 4:
            # Keep 1 prime bind target (Gabwelius > Kikil) in Drop for Draconis ACT
            bind_pref = sorted(
                remaining,
                key=lambda c: (
                    0 if _ride_has(c.name, _GAB) else (1 if _ride_has(c.name, _KIKIL) else 2),
                    -c.base_power,
                    c.name,
                    c.uid,
                ),
            )
            if _ride_has(bind_pref[0].name, _GAB) or _ride_has(bind_pref[0].name, _KIKIL):
                protected_uids.add(bind_pref[0].uid)

        returnable = sorted(
            [c for c in normals_in_drop if c.uid not in protected_uids],
            key=lambda c: (
                0 if c.base_grade == 0 else (1 if _ride_has(c.name, _GAB) else 2),
                c.base_grade,
                c.name,
                c.uid,
            ),
        )
        if len(returnable) < 3:
            return

        to_return = returnable[:3]
        for c in to_return:
            p.drop.remove(c)
            self.game.move_card_to_deck_bottom(p, c)

        self.game.record_stat(p, old_vg.name, "skill_activations", 1)
        self.game.draw_cards(p, 1, reason="Elgenia [AUTO]", source_card=old_vg.name)
        self.game.log(
            f"  [Elgenia [AUTO]]: Returned 3 normal units {[c.name for c in to_return]} to deck bottom -> Drew 1!"
        )

    def execute_g3_plus_normal_ride(self, p: PlayerState):
        """Persona Ride Draconis (or re-ride Draconis over Amorta); holds ride if Gratias Gradale is planned."""
        if p.vc is None or getattr(p, "ridden_this_turn", False) or p.vg_grade() < 3:
            return

        drac_cands = sorted(
            [c for c in p.hand if c.base_grade == 3 and _ride_has(c.name, _DRACONIS)],
            key=lambda c: (-c.base_power, c.name, c.uid),
        )
        amorta_cands = sorted(
            [c for c in p.hand if c.base_grade == 3 and _ride_has(c.name, _AMORTA)],
            key=lambda c: (-c.base_power, c.name, c.uid),
        )
        has_live_grail = (
            not p.regalis_piece_used_game
            and any(_ride_has(c.name, _GRAIL) for c in p.hand)
        )

        old_vg = p.vc.card
        ride_card = None

        if drac_cands:
            ride_card = drac_cands[0]
        elif _ride_has(old_vg.name, _DRACONIS) and has_live_grail:
            # Stay on Draconis without riding so Main Phase Gratias Gradale can trigger Persona Ride!
            return
        elif _ride_has(old_vg.name, _AMORTA) and amorta_cands and not has_live_grail:
            # Persona Ride Amorta if stuck on Amorta with extra Amorta (keep 1 for PG if possible)
            if len(amorta_cands) >= 2 or len(p.bind) < 2:
                ride_card = amorta_cands[0]

        if ride_card is None:
            return

        p.hand.remove(ride_card)
        p.soul.append(old_vg)
        p.vc = UnitState(card=ride_card, circle="VC", rested=False)
        p.ridden_this_turn = True
        self.game.record_stat(p, ride_card.name, "ridden_or_stridden", 1)

        # CR 6.3.8: Persona Ride triggers ONLY when old_vg and new_vg share exact name & grade >= 3
        if old_vg.base_grade >= 3 and old_vg.name == ride_card.name:
            p.persona_ride_active = True
            self.game.log(
                f"  ✨ [{p.name} PERSONA RIDE]: Rode '{ride_card.name}' over '{old_vg.name}'! (+10000 Front Row & Draw 1)"
            )
            if len(p.deck) >= 1:
                self.game.draw_cards(p, 1, reason="Persona Ride", source_card=ride_card.name)
        else:
            self.game.log(
                f"  [{p.name} Normal Ride -> VC]: Rode '{ride_card.name}' over '{old_vg.name}'!"
            )

        self.on_ride(p, old_vg, ride_card)
