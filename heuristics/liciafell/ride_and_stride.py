"""Liciafell: Ride Line, Habitable Zone Discard & Persona Ride Mixin."""

from typing import List
from core.models import CardInstance, PlayerState, UnitState

_SOUL_PROTECT = ["リヴェサル", "ルティカ", "チェルナーチカ", "エルベリーナ", "ミーファ", "赫月"]


def _ride_sort_cards(cards: List[CardInstance]) -> List[CardInstance]:
    return sorted(cards, key=lambda c: (-c.base_power, -c.base_grade, c.name, c.uid))


def _ride_pick_by_pref(cards: List[CardInstance], prefs: tuple) -> CardInstance:
    ordered = _ride_sort_cards(cards)
    for pref in prefs:
        for c in ordered:
            if pref in c.name:
                return c
    return ordered[0]


class RideStrideMixin:
    """Handles Ride Deck discard search, on-ride triggers, and Turn 4+ Persona Ride."""

    def on_ride_deck_discard(self, p: PlayerState, disc: CardInstance):
        """Habitable Zone: When discarded for Ride Deck -> COST[SB1 or EB3] -> Search Crimson Moon."""
        if "ハビタブルゾォン" not in disc.name:
            return
        targets = _ride_sort_cards([c for c in p.deck if "赫月" in c.name])
        if not targets:
            return

        paid = False
        if p.energy >= 3:
            paid = self.game.pay_eb(p, 3)
        elif len(p.soul) >= 1:
            paid = self.game.pay_sb(p, 1, exclude_names=_SOUL_PROTECT)

        if paid:
            target = targets[0]
            p.deck.remove(target)
            p.hand.append(target)
            p.drawn_set_this_game.add(target.name)
            self.game.rng.shuffle(p.deck)
            self.game.record_stat(p, disc.name, "skill_activations", 1)
            self.game.log(
                f"  [Habitable Zone Ride Discard]: Searched '{target.name}' from Deck to Hand!"
            )

    def on_ride(self, p: PlayerState, old_vg: CardInstance, new_vg: CardInstance):
        """Resolves rideline AUTOs: Miris G0 (standalone), Vilea G1, Rutica G2."""
        if "ミリス" in old_vg.name and p.going_second and "Energy Generator" not in p.crest_zone:
            self.game.draw_cards(p, 1, reason="Starter Draw (Second Player)", source_card=old_vg.name)

        if "ヴィレア" in old_vg.name and "ルティカ" in new_vg.name and not getattr(p, "vilea_ride_used_game", False):
            p.vilea_ride_used_game = True
            mf_cards = [c for c in p.deck if "月華" in c.name]
            mf_low = [c for c in mf_cards if c.base_grade < 3] or mf_cards
            mf_target = _ride_pick_by_pref(
                mf_low, ("リヴェサル", "チェルナーチカ", "エルベリーナ")
            ) if mf_low else None

            cm_cards = _ride_sort_cards([c for c in p.deck if "赫月" in c.name])
            cm_target = cm_cards[0] if cm_cards else None

            added_names = []
            if mf_target and mf_target in p.deck:
                p.deck.remove(mf_target)
                p.soul.append(mf_target)
                added_names.append(mf_target.name)
            if cm_target and cm_target in p.deck:
                p.deck.remove(cm_target)
                p.soul.append(cm_target)
                added_names.append(cm_target.name)

            self.game.rng.shuffle(p.deck)
            if added_names:
                self.game.record_stat(p, old_vg.name, "skill_activations", len(added_names))
                self.game.log(
                    f"  [Vilea On-Ride AUTO]: Placed into Soul: {', '.join(added_names)}!"
                )

        if "ルティカ" in old_vg.name and "リシアフェール" in new_vg.name and not getattr(p, "rutica_ride_used_game", False):
            p.rutica_ride_used_game = True
            has_cm_hand = any("赫月" in c.name for c in p.hand)
            orders_drop = _ride_sort_cards([
                c for c in p.drop
                if c.is_normal_order and not ("Regalis" in c.card_type or "法陣" in c.name)
            ])
            if orders_drop and not has_cm_hand:
                ord_c = orders_drop[0]
                p.drop.remove(ord_c)
                p.hand.append(ord_c)
                p.drawn_set_this_game.add(ord_c.name)
                self.game.record_stat(p, old_vg.name, "skill_activations", 1)
                self.game.log(f"  [Rutica On-Ride AUTO]: Retrieved '{ord_c.name}' from Drop to Hand!")
                return

            open_rcs = [s for s in ("FL", "FR", "BL", "BC", "BR") if p.rc.get(s) is None]
            if open_rcs:
                mf_drop = [c for c in p.drop if "月華" in c.name and c.is_unit and not c.is_trigger and not c.is_sentinel]
                mf_soul = [c for c in p.soul if "月華" in c.name and c.is_unit and not c.is_trigger and not c.is_sentinel]
                mf_units, from_zone = (mf_drop, "Drop") if mf_drop else (mf_soul if len(p.soul) >= 2 else [], "Soul")
                if mf_units:
                    target_u = _ride_pick_by_pref(mf_units, ("エルベリーナ", "チェルナーチカ", "リヴェサル"))
                    (p.drop if from_zone == "Drop" else p.soul).remove(target_u)
                    pref_slots = [s for s in ("FL", "FR") if s in open_rcs] if target_u.base_grade >= 2 else [s for s in ("BL", "BR", "BC") if s in open_rcs]
                    call_slot = pref_slots[0] if pref_slots else open_rcs[0]
                    u_state = self.game.place_unit_on_rc(
                        p, target_u, call_slot, called_by_ability=True, source_card=old_vg.name
                    )
                    u_state.called_from_drop_or_soul = True
                    self.game.record_stat(p, old_vg.name, "skill_activations", 1)
                    self.game.log(f"  [Rutica On-Ride AUTO]: Called '{target_u.name}' from {from_zone} to {call_slot}!")
                    self.on_place_rc_deck(p, u_state, from_hand=False)
                    return

            if orders_drop:
                ord_c = orders_drop[0]
                p.drop.remove(ord_c)
                p.hand.append(ord_c)
                p.drawn_set_this_game.add(ord_c.name)
                self.game.record_stat(p, old_vg.name, "skill_activations", 1)
                return

            if not any("赫月" in c.name for c in p.hand + p.drop):
                orders_soul = _ride_sort_cards([
                    c for c in p.soul
                    if c.is_normal_order and not ("Regalis" in c.card_type or "法陣" in c.name)
                ])
                if orders_soul:
                    ord_c = orders_soul[0]
                    p.soul.remove(ord_c)
                    p.hand.append(ord_c)
                    p.drawn_set_this_game.add(ord_c.name)
                    self.game.record_stat(p, old_vg.name, "skill_activations", 1)
                    self.game.log(f"  [Rutica On-Ride AUTO]: Retrieved '{ord_c.name}' from Soul to Hand!")

    def execute_g3_plus_normal_ride(self, p: PlayerState):
        """Resolves Normal Ride on Turn 4+ (Persona Ride CR 6.3.8)."""
        if p.vc is None or getattr(p, "ridden_this_turn", False) or p.vg_grade() < 3:
            return
        if not any("リシアフェール" in n for n in p.vg_names()):
            return

        liciafells = _ride_sort_cards([
            c for c in p.hand if c.base_grade >= 3 and "リシアフェール" in c.name
        ])
        if not liciafells:
            return

        ride_card = liciafells[0]
        p.hand.remove(ride_card)
        old_vg = p.vc.card
        p.soul.append(old_vg)
        p.vc = UnitState(card=ride_card, circle="VC", rested=False)
        p.ridden_this_turn = True
        self.game.record_stat(p, ride_card.name, "ridden_or_stridden", 1)

        if old_vg.name == ride_card.name:
            p.persona_ride_active = True
            self.game.draw_cards(p, 1, reason="Persona Ride (Liciafell Hand Ride)", source_card=ride_card.name)
            self.game.log(f"  [Persona Ride]: Rode '{ride_card.name}' from hand! (Drew 1, Front Row +10k)")
        else:
            self.game.log(f"  [Normal Ride]: Rode '{ride_card.name}' over '{old_vg.name}'.")

        self.on_ride(p, old_vg, ride_card)
