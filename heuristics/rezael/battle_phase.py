"""Rezael Veritas: Battle Phase, Multi-Call, Freivulvz Restand & EOB."""

from typing import List, Optional
from core.models import CardInstance, PlayerState, UnitState
from heuristics.rezael.main_phase import (
    _BACK as _B, _DIS, _FLO, _FRE, _FRONT as _F, _G3R, _NIL, _ORC, _REF, _VER, _mkey,
)

MAX_ATTACKS_PER_TURN = 6
_PTB = "Phantasm True Beast"
_RG3 = ((_NIL, 95), (_REF, 90), (_ORC, 85), (_FLO, 80), (_FRE, 78), (_DIS, 75))
_RV2 = ((_FRE, 100), (_REF, 96), (_NIL, 92), (_ORC, 88), (_FLO, 70))
_RVH = ((_FRE, 95), (_VER, 90), (_REF, 80))
_RV3 = ((_DIS, 98), (_FLO, 90), (_REF, 82), (_ORC, 80))


def _st(u: Optional[UnitState]) -> Optional[UnitState]:
    return u if u and not u.rested and not getattr(u, "cannot_attack", False) else None


def _av(p: PlayerState, slots: tuple, used: List[str]) -> List[str]:
    avail = [s for s in slots if s not in used]
    return [s for s in avail if not p.rc.get(s)] + [s for s in avail if (u := p.rc.get(s)) and u.rested]


def _ok(x: CardInstance) -> bool:
    return x.is_unit and not x.is_trigger and not x.is_sentinel


def _top(cards: List[CardInstance], ranks: tuple) -> List[CardInstance]:
    return sorted(cards, key=lambda c: _mkey(c, ranks))


class BattlePhaseMixin:
    """Attack order, boost holds, VG multi-calls, restand & EOB."""

    def _stat(self, p: PlayerState, nm: str):
        self.game.record_stat(p, nm, "skill_activations", 1)

    def _put(self, p: PlayerState, ch: CardInstance, src: str, used: List[str], bk: bool) -> Optional[UnitState]:
        pool = _av(p, _B if bk else _F, used)
        if not pool:
            return None
        used.append(pool[0])
        p.drop.remove(ch)
        return self.game.place_unit_on_rc(p, ch, pool[0], True, True, source_card=src)

    def pick_next_attacker_slot(self, p: PlayerState) -> Optional[str]:
        """Soul-vacaters -> VC/restand -> save Refistol for #5."""
        if getattr(p, "battles_this_turn", 0) >= MAX_ATTACKS_PER_TURN:
            return None
        fl, fr, vc = _st(p.rc.get("FL")), _st(p.rc.get("FR")), _st(p.vc)
        swap = bool(fl and fr and fl.card.name == _REF and fr.card.name != _REF)
        if vc and not p.vg_restood_this_battle_phase:
            if fl and fr:
                sv = (_ORC, _NIL)
                return "FR" if swap or (fr.card.name in sv and fl.card.name not in sv) else "FL"
            return "FL" if fl else ("FR" if fr else "VC")
        return "VC" if vc else ("FR" if swap else ("FL" if fl else ("FR" if fr else None)))

    def get_boost_override(self, p: PlayerState, slot: str, attacker_unit: UnitState, back_cand: UnitState) -> Optional[bool]:
        """Hold Dissection for VC CC1; hold Flower Rain for Refistol."""
        vc, bn, an = p.vc, back_cand.card.name, attacker_unit.card.name
        if not vc or vc.rested:
            return None
        if slot != "VC" and bn == _DIS and not p.dissection_cc_used_turn and len(p.soul) >= 2:
            if p.face_down_damage_count > 0 or (vc.card.name == _VER and p.face_up_damage_count >= 1):
                return False
        if slot in _F and vc.card.name == _VER and bn == _FLO and an in (_ORC, _NIL) and self.game.can_pay_cb(p, 1):
            opp = self.game.opponent_of(p)
            if opp.vc and self.game.get_unit_power(p, attacker_unit, True) >= self.game.get_unit_power(opp, opp.vc, False):
                return False
        return None

    def _battle_g3_call(self, p: PlayerState, c: CardInstance):
        g, lim = self.game, len(p.damage)
        du = _top([x for x in p.drop if _ok(x) and x.name != _G3R], _RG3) if g.can_pay_cb(p, 1) and lim >= 1 else []
        pair: List[CardInstance] = []
        for i, a in enumerate(du):
            if a.base_grade <= lim and not pair:
                pair = [a]
            for b in du[i + 1:]:
                if a.base_grade != b.base_grade and a.base_grade + b.base_grade <= lim and (
                        len(pair) < 2 or a.base_grade + b.base_grade > sum(x.base_grade for x in pair)):
                    pair = [a, b]
        if not pair or not g.pay_cb(p, 1, source_card=c.name):
            return
        self._stat(p, c.name)
        used: List[str] = []
        for ch in pair:
            if (u := self._put(p, ch, c.name, used, ch.base_grade <= 1 or (ch.name == _FLO and not _av(p, _F, used)))):
                self.resolve_on_place_rc(p, u, from_hand=False)

    def _battle_veritas_call(self, p: PlayerState, atk: UnitState):
        g, c, g3_ok = self.game, atk.card, p.divine_skill_used_game
        g2d = _top([x for x in p.drop if _ok(x) and x.base_grade >= 2 and (x.name != _G3R or g3_ok)], _RV2)
        hd = _top([x for x in p.hand if x.name == _VER or _PTB in x.name], _RVH)
        fa, ba = _av(p, _F, []), _av(p, _B, [])
        if not (g.can_pay_cb(p, 1) and (g2d or (hd and any(_ok(x) and x.base_grade <= 3 for x in p.drop + hd))) and (fa or ba) and g.pay_cb(p, 1, source_card=c.name)):
            return
        atk.used_1_per_turn["v_atk"] = True
        self._stat(p, c.name)
        fd, fh = [x for x in g2d if x.name == _FRE], [x for x in hd if x.name == _FRE]
        res_f = not fd and bool(fh) and len(fa) >= 2
        first, names = ([fd[0]], [fd[0].name]) if fd else ([], [])
        for oa in g2d:
            if len(first) >= 2 or (res_f and first and oa.name != _FLO):
                break
            if oa.name not in names:
                first.append(oa)
                names.append(oa.name)
        used: List[str] = []
        called = [u for ch in first if (u := self._put(
            p, ch, c.name, used, res_f and len(used) >= 1 and ch.name == _FLO and bool(ba)))]
        if hd:
            got_f = any(cu.card.name == _FRE for cu in called)
            vh, ph = [x for x in hd if x.name == _VER], [x for x in hd if _PTB in x.name]
            need_p = got_f and sum(1 for x in p.drop if _PTB in x.name) < 2 and bool(ph)
            g.discard_from_hand(p, fh[0] if (not got_f and fh) else (ph[-1] if need_p else (vh[0] if vh else hd[0])), reason="Veritas")
            fn = [x for x in _top(p.drop, ()) if x.name == _FRE]
            ptb_n = sum(1 for x in p.drop if _PTB in x.name)
            g3l = _top([x for x in p.drop if _ok(x) and x.base_grade <= 3 and (x.name != _G3R or g3_ok)
                        and not (got_f and p.has_gate_of_the_moon and _PTB in x.name and ptb_n == 2)], _RV3)
            use_f = not got_f and fn and _av(p, _F, used)
            ch3 = fn[0] if use_f else (g3l[0] if g3l else None)
            if ch3 and (u3 := self._put(p, ch3, c.name, used, not use_f and (ch3.base_grade <= 1 or (ch3.name == _FLO and bool(_av(p, _B, used)))))):
                called.append(u3)
            for cu in called:
                cu.power_turn += 5000
        for cu in called:
            if p.rc.get(cu.circle) == cu:
                self.resolve_on_place_rc(p, cu, from_hand=False)

    def on_attack_deck(self, p: PlayerState, opp: PlayerState, attacker: UnitState, booster: Optional[UnitState] = None):
        """G3 Rezael, G4 Veritas, Freivulvz, Orcades, and Refistol On-Attack."""
        a, nm, rz = attacker, attacker.card.name, p.vg_grade() >= 3 and p.vg_has_name("Rezael")
        if a.circle == "VC":
            if nm == _G3R:
                self._battle_g3_call(p, a.card)
            elif nm == _VER and not a.used_1_per_turn.get("v_atk"):
                self._battle_veritas_call(p, a)
            return
        if nm == _FRE and p.has_gate_of_the_moon and opp.vg_grade() >= 3:
            a.power_battle += 5000
        elif nm == _ORC and rz:
            a.power_battle += 10000 if p.divine_skill_used_game else 5000
        elif nm == _REF and rz:
            hi = a.called_this_turn and a.called_by_vg_ability and len(p.damage) >= 4
            a.power_battle += 10000 if hi else 5000
            if hi and p.battles_this_turn == 5:
                p.sentinel_restrict_current_battle = True
        else:
            return
        self._stat(p, nm)

    def on_end_of_battle_deck(self, p: PlayerState, attacker: UnitState, booster: Optional[UnitState], back_slot: str):
        """Freivulvz restand, Orcades/Nilberis soul-draw, Dissection EOB."""
        g, a, ac, rz = self.game, attacker, attacker.circle, p.vg_grade() >= 3 and p.vg_has_name("Rezael")
        if ac == "VC" and a.card.name == _VER and not p.vg_restood_this_battle_phase and p.has_gate_of_the_moon:
            for u in (p.rc.get(s) for s in _F):
                if u and u.card.name == _FRE and not u.rested and u.called_this_turn and u.called_by_vg_ability and not u.used_1_per_turn.get("f_re"):
                    ptb = _top([x for x in p.drop if _PTB in x.name], ())
                    if len(ptb) >= 2:
                        u.used_1_per_turn["f_re"] = u.rested = p.vg_restood_this_battle_phase = True
                        for x in ptb[:2]:
                            p.drop.remove(x)
                            g.move_card_to_deck_bottom(p, x)
                        a.rested, a.drive_turn, a.power_turn = False, a.drive_turn - 3, a.power_turn + g.get_unit_power(p, u, True)
                        self._stat(p, _FRE)
                        break
        if ac != "VC" and rz and p.rc.get(ac) == a:
            nm = a.card.name
            if nm == _ORC or (nm == _NIL and p.energy >= 3 and g.pay_eb(p, 3)):
                p.rc[ac] = None
                p.soul.append(a.card)
                self._stat(p, nm)
                g.draw_cards(p, 1, reason=nm, source_card=nm)
                if nm == _NIL and p.deck and not p.deck[0].is_trigger:
                    g.move_card_to_deck_bottom(p, p.deck.pop(0))
        keep = 0 if p.divine_skill_used_game else 1
        if booster and p.rc.get(back_slot) == booster and booster.card.name == _DIS and len(p.soul) >= 1 + keep and g.pay_sb(p, 1, exclude_names=[_G3R]):
            p.rc[back_slot] = None
            p.drop.append(booster.card)
            self._stat(p, _DIS)
            g.draw_cards(p, 1, reason=_DIS, source_card=_DIS)
