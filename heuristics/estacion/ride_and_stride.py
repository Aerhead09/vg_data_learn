"""Estacion "Kachidoki": Ride Line Progression & Persona Ride Mixin."""

from core.models import CardInstance, PlayerState, UnitState


class RideStrideMixin:
    """Handles Ride Deck discard AUTOs, Estacion rideline skills, and Kachidoki Persona Ride."""

    def on_ride_deck_discard(self, p: PlayerState, disc: CardInstance):
        """Fredule [AUTO]: When discarded in Ride Phase with Estacion VG, call up to 1 Plant Token."""
        if "フレデュール" in disc.name and p.vg_has_name("エスタシオン"):
            self.game.record_stat(p, disc.name, "skill_activations", 1)
            self.game.log("  ✨ [Fredule Ride Discard AUTO]: Called Plant Token to RC!")
            if hasattr(self, "_main_tok"):
                self._main_tok(p, 1)

    def on_ride(self, p: PlayerState, old_vg: CardInstance, new_vg: CardInstance):
        """Resolves G0 going-second fallback, G1 Blast Token call, G2 order search, and G3 Kachidoki Persona Ride."""
        g = self.game
        if (
            old_vg.base_grade == 0
            and new_vg.base_grade == 1
            and p.going_second
            and "Energy Generator" not in p.crest_zone
        ):
            g.draw_cards(p, 1, reason="Starter Going Second [AUTO]", source_card=old_vg.name)

        # G1 Chaotic Dance ridden by G2 Raging Skies: SB1 Estacion & reveal G3 Estacion from ride deck -> Blast Token to BC
        if "乱舞の伝説" in old_vg.name and "羅上の伝説" in new_vg.name:
            has_g3_estacion = any(
                c.base_grade >= 3 and "エスタシオン" in c.name for c in getattr(p, "ride_deck", [])
            )
            estacion_in_soul = [c for c in p.soul if "エスタシオン" in c.name]
            if not has_g3_estacion:
                g.log("  ⚠️ [Legend of Chaotic Dance Estacion]: No G3 Estacion in ride deck or hand to reveal -> Could not call Blast Token.")
            elif estacion_in_soul and hasattr(p, "_make_card_fn"):
                non_estacion = [c.name for c in p.soul if "エスタシオン" not in c.name]
                if g.pay_sb(p, 1, exclude_names=non_estacion):
                    t_card = p._make_card_fn("舞羅主疾・トークン")
                    g.place_unit_on_rc(p, t_card, "BC", called_by_ability=True, source_card=old_vg.name)
                    if not hasattr(p, "plant_gauge_count"):
                        p.plant_gauge_count = 0
                    if not hasattr(p, "plant_gauges"):
                        p.plant_gauges = []
                    g.record_stat(p, old_vg.name, "skill_activations", 1)
                    g.log("  ✨ [Legend of Chaotic Dance Estacion]: Paid SB1 & revealed G3 Estacion -> Called Blast Token to BC!")

        # G2 Raging Skies ridden by G3 Estacion: Search '翆嶺の群英・舞羅主疾' from deck to hand & shuffle
        if "羅上の伝説" in old_vg.name and "エスタシオン" in new_vg.name and new_vg.base_grade >= 3:
            sui_reis = sorted(
                [c for c in p.deck if "翆嶺の群英・舞羅主疾" in c.name],
                key=lambda c: (c.name, c.uid),
            )
            if sui_reis:
                chosen = sui_reis[0]
                p.deck.remove(chosen)
                p.hand.append(chosen)
                p.drawn_set_this_game.add(chosen.name)
                g.record_stat(p, chosen.name, "total_drawn", 1)
                g.record_stat(p, old_vg.name, "skill_activations", 1)
                g.log(f"  ✨ [Legend of Raging Skies Estacion]: Ridden by G3 -> Searched '{chosen.name}' from deck to hand!")
            g.rng.shuffle(p.deck)

        # G3 Kachidoki ridden over G3 Estacion: copies base Estacion & activates Persona Ride if not active
        if "華馳弩樹" in new_vg.name and old_vg.base_grade >= 3 and "エスタシオン" in old_vg.name:
            p.est_copied = any("疾駆の伝説" in c.name for c in p.soul + p.drop)
            if not p.persona_ride_active:
                p.persona_ride_active = True
                g.draw_cards(p, 1, reason="Persona Ride (Kachidoki)", source_card=new_vg.name)
                g.log("  ✨ [Legend of Main Peak Estacion Kachidoki]: Ridden over G3 Estacion -> Activated Persona Ride!")
            g.record_stat(p, new_vg.name, "skill_activations", 1)

    def execute_g3_plus_normal_ride(self, p: PlayerState):
        """Normal Ride Kachidoki from hand over G3 Estacion VG."""
        if (
            p.vc is None
            or getattr(p, "ridden_this_turn", False)
            or p.vg_grade() < 3
            or not p.vg_has_name("エスタシオン")
        ):
            return
        kachidokis = sorted(
            [c for c in p.hand if "華馳弩樹" in c.name],
            key=lambda c: (-c.base_power, c.name, c.uid),
        )
        if not kachidokis:
            return

        ride_card = kachidokis[0]
        p.hand.remove(ride_card)
        old_vg = p.vc.card
        p.soul.append(old_vg)
        p.vc = UnitState(card=ride_card, circle="VC", rested=False)
        p.ridden_this_turn = True
        self.game.record_stat(p, ride_card.name, "ridden_or_stridden", 1)

        if old_vg.name == ride_card.name:
            p.persona_ride_active = True
            self.game.draw_cards(p, 1, reason="Persona Ride (Kachidoki Hand Ride)", source_card=ride_card.name)
            self.game.log(f"  ✨ [Persona Ride]: Rode '{ride_card.name}' from hand over VC! (Drew 1, Front Row +10,000 Power!)")
        self.on_ride(p, old_vg, ride_card)
