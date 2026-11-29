"""Nirvana Bagarvan (266KX6) - Main Phase & X-overDress."""

from typing import List, Optional
from core.models import PlayerState, CardInstance, UnitState
from heuristics.nirvana.mulligan_and_discard import (
    _NIRV as _N, _ARS, _STRA as _STR, _BAUR as _BAU, _GARNA as _GAR, _MIR,
    _APA, _ARG, _CINDI as _CIN, _BLESS as _BLE, _TS, _VAI, _FR, _BK, _ALL,
    _is_xod as _xod, _is_pd as _pd, _srt, _xrk, _pds,
)

MAX_MAIN_ACTIONS = 12


class MainPhaseMixin:
    """Main phase ignition skills, X-overDress, Prison bailout & board setup."""

    def on_place_rc_deck(self, p: PlayerState, unit: UnitState, from_hand: bool = False):
        self._main_on_place(p, unit, False)

    def _st(self, p: PlayerState, nm: str) -> None:
        self.game.record_stat(p, nm, "skill_activations", 1)

    def _main_slot(self, p: PlayerState, front: bool = True) -> Optional[str]:
        return next((s for s in ((_FR + _BK) if front else (_BK + _FR)) if p.rc.get(s) is None), None)

    def _detach(self, p: PlayerState, s: str) -> List[CardInstance]:
        u = p.rc.get(s)
        if not u:
            return []
        res = [u.card] + list(getattr(u, "original_dress", []))
        if hasattr(u, "original_dress"):
            u.original_dress.clear()
        p.rc[s] = None
        return res

    def _dcall(self, p: PlayerState, c: CardInstance, s: str, src: str, vg: bool = False) -> UnitState:
        p.drop.remove(c)
        return self.game.place_unit_on_rc(p, c, s, called_by_ability=True, called_by_vg=vg, source_card=src)

    def _main_on_place(self, p: PlayerState, u: UnitState, from_deck: bool = False) -> None:
        if not u:
            return
        g, nm = self.game, u.card.name
        if _APA in nm and not from_deck and p.soul and p.hand:
            pds, sl, dc = _pds(p.deck, True), self._main_slot(p, False), self._mulligan_pick_discard(p)
            if pds and sl and dc and (self.deck_specific_discard_score(p, dc, False, False) or 0) >= 32 and g.pay_sb(p, 1):
                g.discard_from_hand(p, dc, reason="Aparajea")
                self._mulligan_on_discard_triggers(p, dc)
                if pds[0] in p.deck:
                    p.deck.remove(pds[0])
                    self._main_on_place(p, g.place_unit_on_rc(p, pds[0], sl, called_by_ability=True, source_card=nm), True)
                    self._st(p, nm)
                g.rng.shuffle(p.deck)
        elif _ARG in nm and p.vg_grade() >= 3 and p.vg_has_name(_N) and p.energy >= 3:
            if (dx := _srt([c for c in p.drop if _xod(c)], _xrk)) and g.pay_eb(p, 3):
                p.drop.remove(dx[0])
                p.hand.append(dx[0])
                self._st(p, nm)

    def _main_nirvana_revive(self, p: PlayerState) -> bool:
        g = self.game
        if not (p.vc and p.vc.card.base_grade >= 3 and _N in p.vc.card.name) or p.vc.used_1_per_turn.get("nirvana_revive") or not self._main_slot(p, True):
            return False
        dc = self._mulligan_pick_discard(p)
        if not dc or (not any(_TS in c.name or _pd(c) for c in p.drop) and not (_TS in dc.name or _pd(dc) or _ARS in dc.name)):
            return False
        vnm = p.vc.card.name
        p.vc.used_1_per_turn["nirvana_revive"] = True
        g.discard_from_hand(p, dc, reason="Nirvana ACT")
        self._mulligan_on_discard_triggers(p, dc)
        self._st(p, vnm)
        called_ts = False
        if (dts := _srt([c for c in p.drop if _TS in c.name and not c.is_sentinel], lambda _: 0)) and (s := self._main_slot(p, True)):
            self._dcall(p, dts[0], s, vnm, True)
            called_ts = True
        if (dpd := _pds(p.drop)) and (s := self._main_slot(p, False)):
            self._main_on_place(p, self._dcall(p, dpd[0], s, vnm, True), False)
        if called_ts and not any(u and _CIN in u.card.name for u in p.rc.values()):
            if (cs := _srt([c for c in p.drop if _CIN in c.name], lambda _: 0)) and (s := self._main_slot(p, False)):
                self._dcall(p, cs[0], s, cs[0].name)
        return True

    def _main_support_acts(self, p: PlayerState) -> bool:
        if p.vg_grade() < 3 or not p.vg_has_name(_N):
            return False
        rc = p.rc
        cs = [s for s in _ALL if (u := rc.get(s)) and _CIN in u.card.name]
        if cs and (sum(1 for c in p.hand if _xod(c)) < 2 or len(p.soul) < 2) and (dx := _srt([c for c in p.drop if _xod(c)], _xrk)):
            u, rc[cs[0]] = rc[cs[0]], None
            p.soul.append(u.card)
            p.drop.remove(dx[0])
            p.hand.append(dx[0])
            self._st(p, u.card.name)
            return True
        bs = [s for s in _ALL if (u := rc.get(s)) and _BLE in u.card.name]
        if bs and (dpd := _pds(p.drop)) and len(p.soul) >= 2 and (not any(u and _pd(u.card) for u in rc.values()) or len(p.soul) >= 4) and self.game.pay_sb(p, 2):
            u, rc[bs[0]] = rc[bs[0]], None
            p.drop.append(u.card)
            self._main_on_place(p, self._dcall(p, dpd[0], bs[0], u.card.name), False)
            self._st(p, u.card.name)
            return True
        return False

    def _main_x_overdress(self, p: PlayerState) -> bool:
        g, vg, rc = self.game, p.vg_grade(), p.rc
        xa = g.is_x_overdress_active
        xods = _srt([c for c in p.hand if _xod(c) and c.base_grade <= vg and not c.is_sentinel], _xrk)
        ts_s = [s for s in _ALL if (u := rc.get(s)) and _TS in u.card.name and not xa(u)]
        pd_s = [s for s in _ALL if (u := rc.get(s)) and _pd(u.card) and not xa(u)]
        if not xods or not ts_s:
            return False
        for xod in xods:
            if len(xods) > 1 and any((u := rc.get(fs)) and u.card.name == xod.name and xa(u) for fs in _FR):
                continue
            mats = [ts_s[0]]
            if _STR in xod.name:
                if not pd_s:
                    continue
                seen = set()
                mats.extend(ps for ps in pd_s if not (rc[ps].card.name in seen or seen.add(rc[ps].card.name)))
            elif _ARS not in xod.name and pd_s:
                mats.append(pd_s[0])
            tgt = next((fs for fs in _FR if rc.get(fs) is None or fs in mats), None)
            if tgt is None and _GAR in xod.name:
                tgt = next((bs for bs in _BK if rc.get(bs) is None or bs in mats), None)
            if tgt is None:
                continue
            orig = [c for ms in mats for c in self._detach(p, ms)]
            p.hand.remove(xod)
            nu = g.place_unit_on_rc(p, xod, tgt, source_card=xod.name)
            nu.is_x_overdress, nu.original_dress = True, list(orig)
            if _ARS in xod.name:
                if p.drop:
                    nu.original_dress.extend(p.drop)
                    p.drop.clear()
                    self._st(p, xod.name)
                return True
            for od in orig:
                if _APA in od.name:
                    if p.deck:
                        g.draw_cards(p, 1, reason="Aparajea", source_card=od.name)
                    nu.cannot_be_chosen, nu.cannot_be_chosen_until_turn = True, g.turn + 1
                elif _ARG in od.name and p.face_down_damage_count >= 1 and p.soul and g.pay_sb(p, 1):
                    g.counter_charge(p, 1, source_card=od.name)
            if _MIR in xod.name:
                for vc in _srt([c for c in p.drop if _VAI in c.name], lambda _: 0)[:2]:
                    p.drop.remove(vc)
                    nu.original_dress.append(vc)
            elif _GAR in xod.name and p.deck:
                cb_req = 3 if any((u := rc.get(fs)) and _STR in u.card.name and xa(u) for fs in _FR) else 2
                if p.face_up_damage_count >= cb_req and g.pay_cb(p, 1, source_card=xod.name):
                    g.draw_cards(p, 1, reason="Garna", source_card=xod.name)
            return True
        return False

    def _main_retire(self, p: PlayerState) -> bool:
        g, opp = self.game, self.game.opponent_of(p)
        tgts = sorted([s for s in _ALL if (u := opp.rc.get(s)) and not getattr(u, "cannot_be_chosen", False) and getattr(u, "cannot_be_chosen_until_turn", 0) < g.turn], key=lambda s: (0 if s in _FR else 1, -opp.rc[s].card.base_power, s))
        if not tgts or len(p.soul) < 2:
            return False
        if p.vc and _N in p.vc.card.name and not p.vc.used_1_per_turn.get("nirvana_retire") and g.pay_sb(p, 2):
            p.vc.used_1_per_turn["nirvana_retire"], src = True, p.vc.card.name
        else:
            src = next((u.card.name for s in _ALL if (u := p.rc.get(s)) and _BAU in u.card.name and g.is_x_overdress_active(u) and g.pay_sb(p, 2)), None)
        if not src:
            return False
        ret, opp.rc[tgts[0]] = opp.rc[tgts[0]], None
        if "Token" not in ret.card.card_type:
            opp.drop.append(ret.card)
        self._st(p, src)
        return True

    def _main_deploy(self, p: PlayerState, mats_only: bool = False) -> bool:
        g, vg = self.game, p.vg_grade()
        hx = any(_xod(c) and c.base_grade <= vg for c in p.hand)
        ok = (_TS, _APA, _ARG, _CIN, _BLE)
        cands = _srt([c for c in p.hand if c.is_unit and not c.is_sentinel and not c.is_trigger and c.base_grade <= vg and not _xod(c) and _N not in c.name], lambda c: (next((i for i, k in enumerate(ok) if k in c.name and (i > 0 or hx)), 5), -c.base_power))
        for c in cands:
            if mats_only and not (_TS in c.name or _pd(c)):
                continue
            if (g.turn == 1 and p.key == "p1") or (vg < 3 and (len(p.hand) <= 4 or _ARG in c.name or _CIN in c.name)):
                continue
            if not (sl := self._main_slot(p, c.base_grade >= 2 or (_TS in c.name and hx))):
                return False
            p.hand.remove(c)
            self._main_on_place(p, g.place_unit_on_rc(p, c, sl, source_card=c.name), False)
            return True
        return False

    def execute_main_phase(self, p: PlayerState):
        self.execute_prison_bailout(p)
        for _ in range(MAX_MAIN_ACTIONS):
            if self.game.check_timing() or not (self._main_support_acts(p) or self._main_nirvana_revive(p) or self._main_deploy(p, True) or self._main_x_overdress(p) or self._main_deploy(p, False) or self._main_retire(p)):
                break
