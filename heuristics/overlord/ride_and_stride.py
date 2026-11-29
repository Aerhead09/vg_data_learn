"""Dragonic Overlord (172REC): Ride Line Progression & Kai Persona Ride Mixin."""

from core.models import CardInstance, PlayerState, UnitState

_BACK_SLOTS = ("BL", "BC", "BR")
_FRONT_SLOTS = ("FL", "FR")


def _ride_g1_key(c: CardInstance):
    if "紅蓮" in c.name:
        pr = 95
    elif "エルモ" in c.name:
        pr = 90
    elif "ジャラン" in c.name:
        pr = 85
    elif c.is_sentinel:
        pr = 80
    else:
        pr = 50
    return (-pr, -c.base_power, c.name, c.uid)


def _ride_nehalem_key(c: CardInstance):
    if "オーバーロード" in c.name:
        pr = 95
    elif "ボーテックス" in c.name:
        pr = 90
    elif "バーサーク" in c.name:
        pr = 80
    elif "エルモ" in c.name:
        pr = 75
    elif "ジャラン" in c.name:
        pr = 70
    elif "ゴジョー" in c.name:
        pr = 65
    elif not c.is_trigger:
        pr = 55
    else:
        pr = 20
    return (-pr, -c.base_power, -c.base_grade, c.name, c.uid)


class RideStrideMixin:
    """Handles Gojo ride-discard, Bahr/Nehalem rideline AUTOs, Nehalem Drop skill, and Kai Persona Ride."""

    def on_ride_deck_discard(self, p: PlayerState, disc: CardInstance):
        """Dragon Monk Gojo [AUTO]: When discarded in Ride Phase, call to RC (Rest or SB1 Stand)."""
        if "ゴジョー" not in disc.name or disc not in p.drop:
            return

        open_slots = [s for s in ("BC", "BL", "BR", "FL", "FR") if p.rc.get(s) is None]
        if not open_slots:
            return

        slot = open_slots[0]
        p.drop.remove(disc)
        paid_sb = False
        if len(p.soul) >= 2:
            exclude = [c.name for c in p.soul if "エルモ" in c.name or (c.base_grade == 3 and p.is_kai_card(c))]
            paid_sb = self.game.pay_sb(p, 1, exclude_names=exclude)

        u_gojo = self.game.place_unit_on_rc(p, disc, slot, called_by_ability=True, source_card=disc.name)
        u_gojo.rested = not paid_sb
        self.game.record_stat(p, disc.name, "skill_activations", 1)
        self.game.log(f"  [Dragon Monk Gojo [AUTO]]: Discarded in Ride Phase -> Called to {slot} ({'Stand' if paid_sb else 'Rest'})!")

        if hasattr(self, "on_place_rc_deck"):
            self.on_place_rc_deck(p, u_gojo, from_hand=False)

    def on_ride(self, p: PlayerState, old_vg: CardInstance, new_vg: CardInstance):
        """Resolves Conroe fallback, Bahr G1 search, Nehalem VC top-7 search, and Nehalem Drop skill."""
        g = self.game
        if old_vg.base_grade == 2:
            p.overlord_rode_from_g2_turn = g.turn

        if "コンロー" in old_vg.name and p.going_second:
            p._starter_drawn = True
            if "Energy Generator" not in p.crest_zone:
                g.draw_cards(p, 1, reason="Conroe Going Second [AUTO]", source_card=old_vg.name)

        # 1. Bahr On-Ride: COST [CB1] -> Search deck for 1 Grade 1 card, add to hand, shuffle
        if "ネハーレン" in new_vg.name and "バー" in old_vg.name:
            has_order = any("紅蓮" in c.name for c in p.hand)
            if p.face_up_damage_count >= 2 or (p.face_up_damage_count >= 1 and not has_order):
                if g.pay_cb(p, 1, source_card=old_vg.name):
                    g.record_stat(p, old_vg.name, "skill_activations", 1)
                    g1_cards = [c for c in p.deck if c.base_grade == 1 and not c.is_trigger]
                    if g1_cards:
                        target_g1 = min(g1_cards, key=_ride_g1_key)
                        p.deck.remove(target_g1)
                        p.hand.append(target_g1)
                        p.drawn_set_this_game.add(target_g1.name)
                        g.record_stat(p, target_g1.name, "total_drawn", 1)
                        g.record_stat(p, old_vg.name, "cards_drawn_by_skill", 1)
                        g.log(f"  [Bahr On-Ride [AUTO]]: Searched deck -> Added '{target_g1.name}' to Hand!")
                    g.rng.shuffle(p.deck)

        # 2. Nehalem On-Ride: Look top 7, add Kai unit card (no Sentinel), shuffle
        if "ネハーレン" in new_vg.name:
            top7 = p.deck[:7]
            kai_targets = [c for c in top7 if p.is_kai_card(c) and not c.is_sentinel and c.is_unit]
            if kai_targets:
                target_k = min(kai_targets, key=_ride_nehalem_key)
                p.deck.remove(target_k)
                p.hand.append(target_k)
                p.drawn_set_this_game.add(target_k.name)
                g.record_stat(p, target_k.name, "total_drawn", 1)
                g.record_stat(p, new_vg.name, "cards_drawn_by_skill", 1)
                g.record_stat(p, new_vg.name, "skill_activations", 1)
                g.log(f"  [Nehalem On-Ride [AUTO]]: Looked top 7 -> Added '{target_k.name}' to Hand!")
            g.rng.shuffle(p.deck)

        # 3. G3+ with Kai icon placed on VC -> Nehalem [AUTO](Drop)
        if new_vg.base_grade >= 3 and p.is_kai_card(new_vg):
            self._ride_trigger_nehalem_drop_skill(p)

    def _ride_trigger_nehalem_drop_skill(self, p: PlayerState):
        """
        Nehalem [AUTO](Drop):
        - If no Nehalem on RC and open RC slot exists: Superior call to RC, VG & Nehalem +5000 Power.
        - Otherwise (Nehalem already on RC or front row full): Bind Nehalem from Drop -> next VG AUTO CB -1.
        """
        nehalem_in_drop = sorted(
            [c for c in p.drop if "ネハーレン" in c.name],
            key=lambda c: (c.name, c.uid),
        )
        if not nehalem_in_drop:
            return

        has_nehalem_on_rc = any(u is not None and "ネハーレン" in u.card.name for u in p.rc.values())
        neh_card = nehalem_in_drop[0]
        open_front = [s for s in _FRONT_SLOTS if p.rc.get(s) is None]
        open_back = [s for s in _BACK_SLOTS if p.rc.get(s) is None]

        if not has_nehalem_on_rc and (open_front or open_back):
            slot = open_front[0] if open_front else open_back[0]
            p.drop.remove(neh_card)
            u_neh = self.game.place_unit_on_rc(p, neh_card, slot, called_by_ability=True, source_card=neh_card.name)
            u_neh.power_turn += 5000
            if p.vc is not None:
                p.vc.power_turn += 5000
            self.game.record_stat(p, neh_card.name, "skill_activations", 1)
            self.game.log(f"  [Nehalem [AUTO](Drop)]: Superior-called '{neh_card.name}' to {slot}! (VG & Nehalem +5000 Power)")
        else:
            p.drop.remove(neh_card)
            p.bind.append(neh_card)
            p.nehalem_cb_discount_active = True
            self.game.record_stat(p, neh_card.name, "skill_activations", 1)
            self.game.log("  [Nehalem [AUTO](Drop)]: Bound itself -> Next VG AUTO Counter Blast reduced by 1!")

    def execute_g3_plus_normal_ride(self, p: PlayerState):
        """Normal Ride on Turn 4+ with Kai-icon cross-name Persona Ride CONT."""
        if p.vc is None or getattr(p, "ridden_this_turn", False) or p.vg_grade() < 3:
            return

        g3_kai_in_hand = [
            c for c in p.hand
            if c.is_unit and c.base_grade == 3 and p.is_kai_card(c)
        ]
        if not g3_kai_in_hand:
            return

        def _g3_ride_key(c: CardInstance):
            pr = 90 if "オーバーロード" in c.name else (85 if "ボーテックス" in c.name else 50)
            return (-pr, -c.base_power, c.name, c.uid)

        ride_card = min(g3_kai_in_hand, key=_g3_ride_key)
        p.hand.remove(ride_card)
        old_vg = p.vc.card
        p.soul.append(old_vg)
        p.vc = UnitState(card=ride_card, circle="VC", rested=False)
        p.ridden_this_turn = True
        self.game.record_stat(p, ride_card.name, "ridden_or_stridden", 1)

        if old_vg.base_grade >= 3 and (
            old_vg.name == ride_card.name or (p.is_kai_card(old_vg) and p.is_kai_card(ride_card))
        ):
            p.persona_ride_active = True
            self.game.draw_cards(p, 1, reason="Persona Ride (Kai Icon)", source_card=ride_card.name)
            self.game.log(f"  👑 [{p.name} PERSONA RIDE]: Rode '{ride_card.name}' over '{old_vg.name}' (Persona Ride Active + Draw 1)!")

        self.on_ride(p, old_vg, ride_card)
