"""Varga Dragres "Tensei": Ride Line Progression, Ride Discards & Persona Ride Mixin."""

from core.models import CardInstance, PlayerState, UnitState

_BACK_SLOTS = ("BC", "BL", "BR")
_ALL_SLOTS = ("FL", "FR", "BL", "BC", "BR")
_BACK_FIRST = ("BL", "BC", "BR", "FL", "FR")


class RideStrideMixin:
    """Handles Ride Deck discard AUTOs, Touen/Fugan rideline skills, and Varga Persona Ride."""

    def on_ride_deck_discard(self, p: PlayerState, disc: CardInstance):
        """Resolves Belligeacro & Gojo [AUTO] when discarded during own Ride Phase."""
        g = self.game
        if disc not in p.drop:
            return

        if "ベリジェアクロ" in disc.name:
            open_rcs = [s for s in _ALL_SLOTS if p.rc.get(s) is None]
            if not open_rcs:
                return
            p.drop.remove(disc)
            target_s = open_rcs[0]
            u = g.place_unit_on_rc(p, disc, target_s, called_by_ability=True, source_card=disc.name)
            u.rested = (p.vg_grade() < 2)
            g.record_stat(p, disc.name, "skill_activations", 1)
            g.log(f"  🐉 [Belligeacro AUTO]: Called to {target_s} (Rested: {u.rested})!")
            if hasattr(self, "on_place_rc_deck"):
                self.on_place_rc_deck(p, u, from_hand=False)

        elif "ゴジョー" in disc.name:
            open_rcs = [s for s in _BACK_FIRST if p.rc.get(s) is None]
            if not open_rcs:
                return
            p.drop.remove(disc)
            target_s = open_rcs[0]
            rested = True
            has_non_varga_soul = any("ヴァルガ" not in c.name for c in p.soul)
            if p.vg_grade() >= 2 and has_non_varga_soul:
                if g.pay_sb(p, 1, exclude_names=["ヴァルガ"]):
                    rested = False
            u = g.place_unit_on_rc(p, disc, target_s, called_by_ability=True, source_card=disc.name)
            u.rested = rested
            g.record_stat(p, disc.name, "skill_activations", 1)
            g.log(f"  🥋 [Gojo AUTO]: Called to {target_s} (Rested: {rested})!")
            if hasattr(self, "on_place_rc_deck"):
                self.on_place_rc_deck(p, u, from_hand=False)

    def on_ride(self, p: PlayerState, old_vg: CardInstance, new_vg: CardInstance):
        """Resolves G0 going-second fallback, Touen call+SC1, and Fugan call+CB reduction."""
        g = self.game
        if (
            old_vg.base_grade == 0
            and new_vg.base_grade == 1
            and p.going_second
            and "Energy Generator" not in p.crest_zone
        ):
            g.draw_cards(p, 1, reason="Starter Going Second [AUTO]", source_card=old_vg.name)

        if "ブレイズザンバー" in old_vg.name and "ボルダーアクス" in new_vg.name and old_vg in p.soul:
            open_back = [s for s in _BACK_SLOTS if p.rc.get(s) is None]
            target_s = open_back[0] if open_back else "BC"
            p.soul.remove(old_vg)
            u = g.place_unit_on_rc(p, old_vg, target_s, called_by_ability=True, source_card=old_vg.name)
            g.record_stat(p, old_vg.name, "skill_activations", 1)
            g.log(f"  🔥 [Touen On-Ride]: Called '{old_vg.name}' from Soul to {target_s}!")
            if hasattr(self, "on_place_rc_deck"):
                self.on_place_rc_deck(p, u, from_hand=False)
            if p.deck:
                p.soul.append(p.deck.pop(0))

        if "ボルダーアクス" in old_vg.name and "ヴァルガ" in new_vg.name and new_vg.base_grade >= 3 and old_vg in p.soul:
            open_front = [s for s in ("FL", "FR") if p.rc.get(s) is None]
            open_back = [s for s in _BACK_SLOTS if p.rc.get(s) is None]
            rested_any = [s for s in _ALL_SLOTS if p.rc.get(s) is not None and p.rc[s].rested]
            cands = open_front or open_back or rested_any
            if cands:
                target_s = cands[0]
                p.soul.remove(old_vg)
                u = g.place_unit_on_rc(p, old_vg, target_s, called_by_ability=True, source_card=old_vg.name)
                p.varga_cb_reduction_turn = True
                g.record_stat(p, old_vg.name, "skill_activations", 1)
                g.log(f"  👑 [Fugan On-Ride]: Called '{old_vg.name}' to {target_s} & Next VG AUTO CB cost -1!")
                if hasattr(self, "on_place_rc_deck"):
                    self.on_place_rc_deck(p, u, from_hand=False)

    def execute_g3_plus_normal_ride(self, p: PlayerState):
        """Normal Ride G3 Varga from hand over G3+ Varga VG -> Persona Ride (CR 6.3.8)."""
        if (
            p.vc is None
            or getattr(p, "ridden_this_turn", False)
            or p.vg_grade() < 3
            or getattr(p, "is_in_legion", False)
        ):
            return

        vargas_in_hand = sorted(
            [c for c in p.hand if "ヴァルガ" in c.name and c.base_grade >= 3],
            key=lambda c: (-c.base_power, -c.base_grade, c.name, c.uid),
        )
        if not vargas_in_hand:
            return

        ride_c = vargas_in_hand[0]
        p.hand.remove(ride_c)
        old_vg = p.vc.card
        p.soul.append(old_vg)
        p.vc = UnitState(card=ride_c, circle="VC", rested=False)
        p.ridden_this_turn = True
        self.game.record_stat(p, ride_c.name, "ridden_or_stridden", 1)

        if old_vg.base_grade >= 3 and "ヴァルガ" in old_vg.name and "ヴァルガ" in ride_c.name:
            p.persona_ride_active = True
            self.game.log(f"  👑 [{p.name} PERSONA RIDE]: Rode '{ride_c.name}' over '{old_vg.name}'!")
            self.game.draw_cards(p, 1, reason="Persona Ride Draw", source_card=ride_c.name)
            self.game.log("    -> Persona Ride Active: Front row units get Power +10,000 this turn!")

        self.on_ride(p, old_vg, ride_c)
