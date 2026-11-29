"""Liael=Draconis: Main Phase Orders, Draconis ACT, On-Place RC & Deployment Mixin."""

from typing import List
from core.models import CardInstance, PlayerState, UnitState
from heuristics.liael_draconis._cards import (
    ALL_SLOTS, ALMOV, AMORTA, DRACONIS, FIRE, GRAIL, KIKIL, LIAEL, NEBULA,
    deploy_rank, has_any, has_kikil_on_rc,
    pick_deploy_slot, pick_draconis_act_bind, resolve_urte_bind,
)
from heuristics.liael_draconis._helpers import order_top_call_rank, resolve_on_place_liael_rc

MAX_MAIN_ACTIONS = 12


class MainPhaseMixin:
    """Executes Gratias Gradale, Nebula Knight Order, Draconis ACT, and optimal board calls."""

    def _main_play_orders(self, p: PlayerState) -> bool:
        """Plays Gratias Gradale (if not ridden) or Nebula Knight Order (Drop first, then Hand)."""
        if p.orders_played_this_turn >= p.order_limit_this_turn or p.vg_grade() < 3:
            return False

        if (
            not p.regalis_piece_used_game
            and not getattr(p, "ridden_this_turn", False)
            and p.vc is not None and p.vc.card.base_grade == 3 and has_any(p.vc.card.name, LIAEL)
        ):
            grails = sorted([c for c in p.hand if has_any(c.name, GRAIL)], key=lambda c: (c.name, c.uid))
            if grails:
                gr = grails[0]
                p.hand.remove(gr)
                p.drop.append(gr)
                p.orders_played_this_turn += 1
                p.regalis_piece_used_game = True
                p.persona_ride_active = True
                self.game.record_stat(p, gr.name, "played_as_order", 1)
                self.game.record_stat(p, gr.name, "skill_activations", 1)
                if p.deck:
                    self.game.draw_cards(p, 1, reason="Gratias Gradale", source_card=gr.name)
                return True

        if not any(p.rc.get(s) is None for s in ALL_SLOTS) or not p.deck:
            return False

        drop_f = sorted([c for c in p.drop if has_any(c.name, FIRE)], key=lambda c: (c.name, c.uid))
        hand_f = sorted([c for c in p.hand if has_any(c.name, FIRE)], key=lambda c: (c.name, c.uid))
        drop_n = sorted([c for c in p.drop if has_any(c.name, NEBULA)], key=lambda c: (c.name, c.uid))
        hand_n = sorted([c for c in p.hand if has_any(c.name, NEBULA)], key=lambda c: (c.name, c.uid))
        look_n = 7
        if drop_f and not p.regalis_piece_used_game:
            ord_c = drop_f[0]
            p.drop.remove(ord_c)
            p.bind.append(ord_c)
            p.regalis_piece_used_game = True
            look_n = 5
        elif drop_n:
            ord_c = drop_n[0]
            p.drop.remove(ord_c)
            p.bind.append(ord_c)
        elif hand_f and not p.regalis_piece_used_game:
            ord_c = hand_f[0]
            p.hand.remove(ord_c)
            p.bind.append(ord_c)
            p.regalis_piece_used_game = True
            look_n = 5
        elif hand_n:
            ord_c = hand_n[0]
            p.hand.remove(ord_c)
            p.drop.append(ord_c)
        else:
            return False

        p.orders_played_this_turn += 1
        self.game.record_stat(p, ord_c.name, "played_as_order", 1)
        self.game.record_stat(p, ord_c.name, "skill_activations", 1)
        self._main_resolve_top_call(p, ord_c, look_n)
        return True

    def _main_resolve_top_call(self, p: PlayerState, ord_c: CardInstance, look_n: int):
        vg_g, has_k = p.vg_grade(), has_kikil_on_rc(p)
        need_e4 = (
            p.vc is not None and has_any(p.vc.card.name, DRACONIS)
            and not p.vc.used_1_per_turn.get("draconis_act") and p.energy == 3
        )
        bc_empty = p.rc.get("BC") is None
        cands = sorted(
            [c for c in p.deck[:look_n] if c.is_unit and not c.is_trigger and not c.is_sentinel and c.base_grade <= vg_g],
            key=lambda c: (order_top_call_rank(p, c, has_k, need_e4, bc_empty), -c.base_power, -c.base_grade, c.name, c.uid),
        )
        if cands:
            ch = cands[0]
            slot = pick_deploy_slot(p, ch)
            if slot is not None:
                p.deck.remove(ch)
                self.game.rng.shuffle(p.deck)
                u = self.game.place_unit_on_rc(p, ch, slot, called_by_ability=True, source_card=ord_c.name)
                self.resolve_on_place_rc(p, u, from_hand=False)
                return
        self.game.rng.shuffle(p.deck)

    def _main_activate_draconis_act(self, p: PlayerState) -> bool:
        """Draconis [ACT](VC)[1/Turn]: EB(4) & bind 1 Normal Unit (RC/Drop) -> discard 1 (effect) -> Drive +1."""
        if p.vc is None or not has_any(p.vc.card.name, DRACONIS):
            return False
        if p.vc.used_1_per_turn.get("draconis_act") or p.energy < 4:
            return False

        disc_cand = self.choose_discard_card(p, for_stride=False)
        # Never sacrifice a sole Sentinel or OverTrigger just for +1 drive when hand has no other fodder
        if disc_cand is not None and (disc_cand.is_sentinel or disc_cand.base_shield == 50000):
            return False

        bind_slot, bind_card = pick_draconis_act_bind(self.game, p)
        if bind_card is None or not self.game.pay_eb(p, 4):
            return False

        if bind_slot is not None:
            p.rc[bind_slot] = None
        else:
            p.drop.remove(bind_card)
        p.bind.append(bind_card)

        disc = self.choose_discard_card(p, for_stride=False)
        if disc is not None:
            self.game.discard_from_hand(p, disc, reason="Draconis ACT Cost")

        p.vc.used_1_per_turn["draconis_act"] = True
        p.vc.drive_turn += 1
        self.game.record_stat(p, p.vc.card.name, "skill_activations", 1)
        self.game.log(f"  [Draconis ACT]: EB(4), Bound '{bind_card.name}' -> Drive +1!")
        resolve_urte_bind(self.game, p, bind_card)
        return True

    def _main_deploy_one(self, p: PlayerState) -> bool:
        vg_g, has_k = p.vg_grade(), has_kikil_on_rc(p)
        drac_n = sum(1 for c in p.hand if has_any(c.name, DRACONIS))
        amorta_n = sum(1 for c in p.hand if has_any(c.name, AMORTA))

        cands: List[CardInstance] = []
        for c in p.hand:
            if not c.is_unit or c.is_trigger or c.is_sentinel or c.base_grade > vg_g:
                continue
            if has_any(c.name, KIKIL) and has_k:
                continue
            if has_any(c.name, DRACONIS) and drac_n <= 1:
                continue
            if has_any(c.name, AMORTA) and amorta_n <= 1:
                continue
            if pick_deploy_slot(p, c) is not None:
                cands.append(c)

        if self.game.turn == 1 and not p.going_second:
            cands = [c for c in cands if has_any(c.name, ALMOV)]
        if not cands:
            return False

        cands.sort(key=lambda c: (deploy_rank(c.name), -c.base_power, -c.base_grade, c.name, c.uid))
        ch = cands[0]
        slot = pick_deploy_slot(p, ch)
        if slot is None:
            return False
        p.hand.remove(ch)
        u = self.game.place_unit_on_rc(p, ch, slot, source_card=ch.name)
        self.resolve_on_place_rc(p, u, from_hand=True)
        return True

    def on_place_rc_deck(self, p: PlayerState, unit: UnitState, from_hand: bool):
        """Resolves Almov EC1, Religeal SB1 top-7, Gabwelius SB1 top/bot, and Urte & Ruelle CB1."""
        resolve_on_place_liael_rc(self.game, p, unit, from_hand)

    def execute_main_phase(self, p: PlayerState):
        for _ in range(MAX_MAIN_ACTIONS):
            # 1. If Energy==3 & Almov in hand, deploy Almov first to unlock Draconis ACT EB(4)
            if p.vg_grade() >= 3 and p.energy == 3 and any(has_any(c.name, ALMOV) for c in p.hand):
                if self._main_deploy_one(p):
                    continue
            # 2. If Draconis ACT is ready and hand holds Nebula/Fire Regalis, ACT first to discard it for free!
            hand_ord = any(
                has_any(c.name, NEBULA) or (has_any(c.name, FIRE) and not p.regalis_piece_used_game)
                for c in p.hand
            )
            if hand_ord and self._main_activate_draconis_act(p):
                continue
            if self._main_play_orders(p) or self._main_activate_draconis_act(p) or self._main_deploy_one(p):
                continue
            break
