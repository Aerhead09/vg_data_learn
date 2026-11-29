"""Lubna & Santhi: Main Phase Mixin."""

from typing import Optional
from core.models import PlayerState, CardInstance, UnitState

MAX_MAIN_ACTIONS = 12
_ALL_RC = ("FL", "FR", "BL", "BC", "BR")
_FRONTS, _BACKS = ("FL", "FR"), ("BL", "BC", "BR")
_PARTNER = {"FL": "BL", "BL": "FL", "FR": "BR", "BR": "FR"}
_LUB, _SAN = "ルブナ", "サンティ"


def _ckey(c: CardInstance, front: bool = True):
    return (-c.base_grade if front else 0, -c.base_power, c.name, c.uid)


def _open(p: PlayerState, slots):
    return [s for s in slots if p.rc.get(s) is None]


def _norms(cards, grades=None, max_g=None):
    return [
        c for c in cards if c.is_unit and not c.is_sentinel and not c.is_trigger
        and (grades is None or c.base_grade in grades) and (max_g is None or c.base_grade <= max_g)
    ]


def _ser_eb(p: PlayerState) -> int:
    return 5 if (p.is_in_legion and getattr(p, "vg_attack_count_turn", 0) < 2) else 2


class MainPhaseMixin:
    def execute_main_phase(self, p: PlayerState):
        p.petie_used_turn = False
        self.execute_prison_bailout(p)
        for _ in range(MAX_MAIN_ACTIONS):
            if self.game.check_timing() or not any((
                self._main_play_fire_regalis(p), self._ride_superior_ride_santi(p),
                self._ride_try_d_legion(p), self._main_call_higana(p),
                self._main_call_serjean(p), self._main_call_santi_rc(p),
                self._main_call_front_row(p), self._main_call_back_row(p),
            )):
                break

    def _place(self, p: PlayerState, card: CardInstance, slot: str) -> UnitState:
        p.hand.remove(card)
        u = self.game.place_unit_on_rc(p, card, slot, source_card=card.name)
        self.on_place_rc_deck(p, u, from_hand=True)
        return u

    def _top_call(self, p: PlayerState, n: int, src: str, lbl: str, draw_fail: bool = False) -> bool:
        g, vg = self.game, p.vg_grade()
        cands = _norms(p.deck[:n], max_g=vg)
        of, ob = _open(p, _FRONTS), _open(p, _BACKS)
        chosen, c_slot = None, None
        if cands and of:
            chosen = min([c for c in cands if c.base_grade in (2, 3)] or cands, key=lambda c: _ckey(c, True))
            c_slot = of[0]
        elif cands and ob:
            bk = [c for c in cands if c.base_grade == 1 or ("ヒガナ" in c.name and vg >= 3)]
            if bk:
                chosen = min(bk, key=lambda c: _ckey(c, False))
                c_slot = "BC" if ("ペチー" in chosen.name and "BC" in ob) else ob[0]
        if chosen and c_slot:
            p.deck.remove(chosen)
            g.rng.shuffle(p.deck)
            u = g.place_unit_on_rc(p, chosen, c_slot, called_by_ability=True, source_card=src)
            self.on_place_rc_deck(p, u, from_hand=False)
            g.log(f"  [{lbl}]: Called '{chosen.name}' to {c_slot}!")
            return True
        g.rng.shuffle(p.deck)
        if draw_fail:
            g.draw_cards(p, 1, reason=f"{lbl} Draw", source_card=src)
            g.log(f"  [{lbl}]: Drew 1!")
        return False

    def _main_play_fire_regalis(self, p: PlayerState) -> bool:
        if (p.vg_grade() < 3 or getattr(p, "regalis_piece_used_game", False)
                or p.orders_played_this_turn >= p.order_limit_this_turn
                or getattr(p, "only_persona_shield_order", False)):
            return False
        fire = [c for c in p.hand + p.drop if "煌結晶" in c.name]
        if not fire:
            return False
        rp = fire[0]
        (p.hand if rp in p.hand else p.drop).remove(rp)
        p.bind.append(rp)
        p.orders_played_this_turn += 1
        p.regalis_piece_used_game = True
        self.game.record_stat(p, rp.name, "played_as_order", 1)
        return self._top_call(p, 5, rp.name, "Fire Regalis", True) or True

    def _hig_fodder(self, p: PlayerState, exc: Optional[CardInstance] = None):
        return [c for c in p.hand if c is not exc and not c.is_pseudo_ticket and "Persona Shield" not in c.name]

    def _can_hig_cb(self, p: PlayerState) -> bool:
        return p.face_up_damage_count >= 2 or (
            p.face_up_damage_count >= 1 and (len(p.hand) <= 3 or p.vg_grade() < 3 or self.game.phase == "BATTLE")
        )

    def _main_call_higana(self, p: PlayerState) -> bool:
        higs = [c for c in p.hand if "ヒガナ" in c.name]
        of, ob, vg = _open(p, _FRONTS), _open(p, _BACKS), p.vg_grade()
        if higs and vg >= 2 and p.vg_has_name(_LUB) and len(p.deck) >= 2 and (of or (vg >= 3 and ob)) and self._hig_fodder(p, higs[0]) and self._can_hig_cb(p):
            self._place(p, higs[0], of[0] if of else ob[0])
            return True
        return False

    def _main_call_serjean(self, p: PlayerState) -> bool:
        sers, of = [c for c in p.hand if "セルジャーン" in c.name], _open(p, _FRONTS)
        if sers and p.vg_grade() >= 2 and of and (p.energy >= _ser_eb(p) or len(p.hand) > 2):
            self._place(p, sers[0], of[0])
            return True
        return False

    def _main_call_santi_rc(self, p: PlayerState) -> bool:
        santis, of = [c for c in p.hand if _SAN in c.name and c.base_grade == 2], _open(p, _FRONTS)
        if p.vg_grade() >= 2 and santis and of and sum(1 for c in p.hand if c.is_unit and not c.is_sentinel) > 1:
            self._place(p, santis[0], of[0])
            return True
        return False

    def _main_call_front_row(self, p: PlayerState) -> bool:
        of, cands = _open(p, _FRONTS), _norms(p.hand, grades=(2, 3), max_g=p.vg_grade())
        if len(p.hand) > 2 and of and cands:
            self._place(p, min(cands, key=lambda c: _ckey(c, True)), of[0])
            return True
        return False

    def _main_call_back_row(self, p: PlayerState) -> bool:
        vg = p.vg_grade()
        cands = _norms(p.hand, grades=(1,)) if vg >= 1 else []
        if not cands:
            return False
        petie = next((c for c in cands if "ペチー" in c.name), None)
        if petie and p.rc.get("BC") is None:
            self._place(p, petie, "BC")
            return True
        elig = [s for s, fs in (("BL", "FL"), ("BR", "FR")) if p.rc.get(s) is None and (p.rc.get(fs) or vg >= 3)]
        if p.rc.get("BC") is None:
            elig.append("BC")
        if elig:
            self._place(p, min(cands, key=lambda c: _ckey(c, False)), elig[0])
            return True
        return False

    def on_place_rc_deck(self, p: PlayerState, unit: UnitState, from_hand: bool):
        g, c, opp = self.game, unit.card, self.game.opponent_of(p)
        ps = _PARTNER.get(unit.circle)
        if opp.vg_grade() >= 3 and ps:
            pt = p.rc.get(ps)
            if pt and pt is not unit and "ユイカ" in pt.card.name and not getattr(pt, "yuika_buff_used_turn", False):
                pt.yuika_buff_used_turn = True
                pt.power_turn += 5000
                g.record_stat(p, pt.card.name, "skill_activations", 1)
                g.log("  [Yuika [AUTO]]: Column -> +5000 Power!")

        if "ヒガナ" in c.name and p.vc and p.vg_has_name(_LUB) and len(p.deck) >= 2:
            fod = self._hig_fodder(p)
            if fod and self._can_hig_cb(p) and g.pay_cb(p, 1, source_card=c.name):
                g.record_stat(p, c.name, "skill_activations", 1)
                g3c = sum(1 for x in fod if x.base_grade == 3 and _LUB in x.name)
                ong3 = p.vg_grade() >= 3 and p.vg_has_name(_LUB)

                def _sk(x: CardInstance):
                    sc = self.deck_specific_discard_score(p, x, for_stride=False) or 0
                    if x.base_grade == 3 and _LUB in x.name and (g3c > 1 or ong3):
                        sc = 200 if not any(s.base_grade == 3 and _LUB in s.name for s in p.soul) else 160
                    elif "ライブへの道" in x.name:
                        sc = 190 if not any("ライブへの道" in s.name for s in p.soul) else 150
                    return (-sc, -x.base_power, -x.base_grade, x.name, x.uid)

                tgt = min(fod, key=_sk)
                p.hand.remove(tgt)
                p.soul.append(tgt)
                g.draw_cards(p, 2, reason="Higana On-Place", source_card=c.name)
                g.log(f"  [Higana]: CB1 & Soul '{tgt.name}' -> Draw 2!")

        elif "セルジャーン" in c.name:
            if p.energy >= _ser_eb(p) and g.pay_eb(p, 2):
                g.record_stat(p, c.name, "skill_activations", 1)
                tc = [x for x in p.deck[:5] if not x.is_sentinel and ((x.is_order and not getattr(x, "is_regalis_piece", False)) or _LUB in x.name or _SAN in x.name)]
                if tc:
                    ch = min(tc, key=lambda x: (-x.base_grade, -x.base_power, x.name, x.uid))
                    p.deck.remove(ch)
                    p.hand.append(ch)
                    p.drawn_set_this_game.add(ch.name)
                    g.record_stat(p, ch.name, "total_drawn", 1)
                    g.log(f"  [Serjean]: Added '{ch.name}'!")
                g.rng.shuffle(p.deck)
                if p.vg_grade() >= 3:
                    ls = [p.rc[s] for s in _ALL_RC if p.rc.get(s) and (_LUB in p.rc[s].card.name or _SAN in p.rc[s].card.name)]
                    st = [u for u in ls if not u.rested]
                    bt = (st[0] if st else ls[0]) if ls else (p.vc if p.vc and (p.vg_has_name(_LUB) or p.vg_has_name(_SAN)) else None)
                    if bt is not None:
                        bt.power_turn += 5000

        elif _SAN in c.name and c.base_grade == 2 and p.vc and p.vg_has_name(_LUB):
            mcb = 2 if not getattr(p, "lubna_restand_used", False) else 1
            mode2 = g.phase != "BATTLE" and bool(_open(p, _ALL_RC))
            opp_rg = any((u := opp.rc.get(s)) and not getattr(u, "cannot_be_chosen", False) for s in _ALL_RC)
            if p.face_up_damage_count >= mcb and (mode2 or opp_rg) and g.pay_cb(p, 1, source_card=c.name):
                g.record_stat(p, c.name, "skill_activations", 1)
                if mode2:
                    self._top_call(p, 7, c.name, "Santi [AUTO]", False)
                else:
                    self._ride_retire_opp_rg(p, c.name, "Santi [AUTO]")
