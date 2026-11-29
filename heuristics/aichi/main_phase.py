"""Aichi Icon ("maxtune_aichi"): Main Phase & On-Place RC Mixin."""

from core.models import CardInstance, PlayerState, UnitState

MAX_MAIN_ACTIONS = 12
_FRONT = ("FL", "FR")
_BACK = ("BL", "BC", "BR")
_ALL = ("FL", "FR", "BL", "BC", "BR")

_ALF = "G3 King of Knights, Alfred (Aichi)"
_SSD = "G3 Soul Saver Dragon (Aichi)"
_GAN = "G3 Solitary Knight, Gancelot"
_BB = "G2 Blaster Blade (Aichi)"
_AKA = "G2 High Dog Breeder, Akane (Aichi)"
_GAL = "G2 Knight of Silence, Gallatin (Aichi)"
_LIEN = "G1 Lake Maiden, Lien (Aichi)"
_PON = "G1 Pongal (Aichi)"
_CER = "G1 Cerrgaon"
_WIN = "G1 Wingal (Aichi)"
_NEB = "G3 Nebula Knight Order (Path)"
_REG = "G3 Fire Regalis (Piece)"


def _front_key(c: CardInstance, bb_on: bool):
    pr = (
        100 if "Yscudyyd" in c.name else
        98 if (c.name == _GAN and bb_on) else
        95 if c.name == _AKA else
        92 if c.name == _BB else
        90 if "Zero" in c.name else
        88 if c.name == _GAL else 70
    )
    return (-pr, -c.base_power, -c.base_grade, c.name, c.uid)


def _back_key(c: CardInstance, front_name: str):
    pr = (
        96 if (c.name == _WIN and "Blaster Blade" in front_name) else
        94 if (c.name == _PON and "Akane" in front_name) else
        92 if c.name == _PON else
        90 if c.name == _CER else
        85 if c.name == _LIEN else 80
    )
    return (-pr, -c.base_power, -c.base_grade, c.name, c.uid)


class MainPhaseMixin:
    """Stateless Mixin handling Main Phase actions and On-Place RC abilities."""

    def _main_blaster_blade_retire(self, p: PlayerState, bb_card: CardInstance) -> bool:
        """Blaster Blade [AUTO](VC/RC): Reveal G3 Aichi in Ride Deck or G3+ Aichi VG & EB3/CB1."""
        g = self.game
        has_rd = any(c.base_grade == 3 and p.is_aichi_card(c) for c in getattr(p, "ride_deck", []))
        if not (has_rd or (p.vg_grade() >= 3 and p.vg_has_aichi_icon())):
            return False

        opp = g.opponent_of(p)
        rgs = [(s, u) for s, u in opp.rc.items() if u is not None and not getattr(u, "cannot_be_chosen", False)]
        if not rgs:
            return False

        vc = p.vc
        cb_ok = g.can_pay_cb(p, 1) and (
            p.vg_grade() < 3
            or p.face_up_damage_count >= 2
            or (vc is not None and vc.card.name == _ALF and vc.used_1_per_turn.get("alfred_atk"))
            or (vc is not None and vc.card.name == _SSD and getattr(p, "soul_saver_armed_this_turn", False))
        )
        paid = g.pay_eb(p, 3) if p.energy >= 3 else (g.pay_cb(p, 1, source_card=bb_card.name) if cb_ok else False)
        if not paid:
            return False

        rgs.sort(key=lambda x: (0 if x[0] in _FRONT else 1, -x[1].card.base_power, _ALL.index(x[0]), x[1].card.name, x[1].card.uid))
        slot, target = rgs[0]
        opp.rc[slot] = None
        opp.drop.append(target.card)
        g.record_stat(p, bb_card.name, "skill_activations", 1)
        g.log(f"  [Blaster Blade [AUTO]]: Retired {opp.name}'s {slot} '{target.card.name}'!")
        return True

    def on_place_rc_deck(self, p: PlayerState, unit: UnitState, from_hand: bool):
        """Resolves Blaster Blade retire, Akane High Beast search, and Lien loot."""
        g, c = self.game, unit.card

        if c.name == _BB:
            self._main_blaster_blade_retire(p, c)

        elif c.name == _AKA and p.vg_has_aichi_icon() and unit.circle in _FRONT:
            back_col = "BL" if unit.circle == "FL" else "BR"
            if p.rc.get(back_col) is not None:
                return
            hbs = sorted(
                [x for x in p.deck if x.is_unit and not x.is_sentinel and x.name in (_PON, _CER)],
                key=lambda x: (-x.base_power, x.name, x.uid),
            )
            if hbs and g.can_pay_cb(p, 1) and p.face_up_damage_count >= 2 and g.pay_cb(p, 1, source_card=c.name):
                g.record_stat(p, c.name, "skill_activations", 1)
                has_pr = any(x.name in (_ALF, _SSD) for x in p.hand)
                pons = [x for x in hbs if x.name == _PON]
                cers = [x for x in hbs if x.name == _CER]
                chosen = pons[0] if (pons and not has_pr) else (cers[0] if cers else hbs[0])
                p.deck.remove(chosen)
                g.rng.shuffle(p.deck)
                u = g.place_unit_on_rc(p, chosen, back_col, called_by_ability=True, source_card=c.name)
                g.log(f"  [Akane [AUTO]]: Searched deck -> Called '{chosen.name}' to {back_col}!")
                self.resolve_on_place_rc(p, u, from_hand=False)

        elif c.name == _LIEN:
            lootable = [
                x for x in p.hand
                if x.name in (_NEB, _REG, _GAL)
                or (x.name == _GAN and sum(1 for y in p.hand if y.name == x.name) >= 2)
                or (x.name in (_ALF, _SSD) and sum(1 for y in p.hand if y.name in (_ALF, _SSD)) >= 2)
            ]
            if lootable and len(p.deck) >= 2:
                g.record_stat(p, c.name, "skill_activations", 1)
                g.draw_cards(p, 1, reason="Lien [AUTO] Loot", source_card=c.name)
                p._aichi_lien_loot_discard = True
                try:
                    disc = self.choose_discard_card(p, for_stride=False)
                finally:
                    p._aichi_lien_loot_discard = False
                if disc:
                    g.discard_from_hand(p, disc, reason="Lien [AUTO] Loot Discard")

    def execute_main_phase(self, p: PlayerState):
        """Bounded Main Phase loop (MAX_MAIN_ACTIONS = 12)."""
        self.execute_prison_bailout(p)
        for _ in range(MAX_MAIN_ACTIONS):
            if self.game.check_timing():
                break
            if not (
                self._main_play_orders(p)
                or self._main_call_front(p)
                or self._main_call_back(p)
                or self._main_soul_saver_act(p)
            ):
                break

    def _main_play_orders(self, p: PlayerState) -> bool:
        if (
            p.vg_grade() < 3
            or p.orders_played_this_turn >= p.order_limit_this_turn
            or getattr(p, "only_persona_shield_order", False)
            or not any(p.rc.get(s) is None or p.rc[s].rested for s in _FRONT)
        ):
            return False
        before = p.orders_played_this_turn
        self.play_keter_top_deck_orders(p)
        return p.orders_played_this_turn > before

    def _main_call_front(self, p: PlayerState) -> bool:
        vg_g = p.vg_grade()
        if vg_g < 2 or self.should_conserve_rear_guards_against_prison(p):
            return False
        open_f = [s for s in _FRONT if p.rc.get(s) is None]
        if not open_f:
            return False

        pr_cnt = sum(1 for x in p.hand if x.name in (_ALF, _SSD))
        atks = [
            c for c in p.hand
            if c.is_unit and not c.is_sentinel and not c.is_trigger
            and 2 <= c.base_grade <= vg_g
            and not (c.name in (_ALF, _SSD) and pr_cnt <= 1)
        ]
        if not atks:
            return False

        bb_on = p.has_blaster_blade_in_soul_or_rc()
        atks.sort(key=lambda c: _front_key(c, bb_on))
        chosen = atks[0]

        slot = open_f[0]
        if chosen.name == _AKA:
            open_cols = [s for s in open_f if p.rc.get("BL" if s == "FL" else "BR") is None]
            if open_cols:
                slot = open_cols[0]

        p.hand.remove(chosen)
        u = self.game.place_unit_on_rc(p, chosen, slot, called_by_ability=False)
        self.resolve_on_place_rc(p, u, from_hand=True)
        return True

    def _main_call_back(self, p: PlayerState) -> bool:
        if p.vg_grade() < 2:
            return False
        open_b = [s for s in _BACK if p.rc.get(s) is None]
        if not open_b:
            return False

        bst = [c for c in p.hand if c.is_unit and not c.is_sentinel and not c.is_trigger and c.base_grade == 1]
        if not bst:
            return False

        slot_order = [s for s in _BACK if s in open_b and s != "BC"]
        if "BC" in open_b:
            slot_order.append("BC")

        slot = slot_order[0]
        f_slot = {"BL": "FL", "BC": "VC", "BR": "FR"}[slot]
        f_unit = p.vc if f_slot == "VC" else p.rc.get(f_slot)
        f_name = f_unit.card.name if f_unit else ""
        bst.sort(key=lambda c: _back_key(c, f_name))
        chosen = bst[0]

        p.hand.remove(chosen)
        u = self.game.place_unit_on_rc(p, chosen, slot, called_by_ability=False)
        self.resolve_on_place_rc(p, u, from_hand=True)
        return True

    def _main_soul_saver_act(self, p: PlayerState) -> bool:
        g = self.game
        if (
            p.vc is None or p.vc.card.name != _SSD
            or getattr(p, "soul_saver_armed_this_turn", False)
            or not g.can_pay_cb(p, 1)
            or not any(p.rc.get(s) is not None for s in ("FL", "FR", "BL", "BR"))
        ):
            return False
        g3_aichi = [x for x in p.soul if x.base_grade == 3 and p.is_aichi_card(x)]
        if not g3_aichi:
            return False
        non_g3 = [x.name for x in p.soul if not (x.base_grade == 3 and p.is_aichi_card(x))]
        if not g.pay_cb(p, 1, source_card=p.vc.card.name) or not g.pay_sb(p, 1, exclude_names=non_g3):
            return False
        p.soul_saver_armed_this_turn = True
        g.record_stat(p, p.vc.card.name, "skill_activations", 1)
        g.log("  [Soul Saver Dragon [ACT](VC)]: Paid CB1 & SB1 G3 Aichi -> Armed Column Stand +5000!")
        return True
