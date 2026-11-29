"""Liael=Odium Main Phase Mixin."""

MAX_MAIN_ACTIONS = 12
_FR = ("FL", "FR")
_BK = ("BL", "BC", "BR")
_ALL = _FR + _BK
_AN, _OD, _LI, _BN = ("アニムス", "Animus"), ("オディウム", "Odium"), ("リィエル", "Liael"), ("断罪", "Distorted")
_AC, _UR, _NA, _TK = ("アナクロノス", "Anachronos"), ("ウルト", "Urte"), ("ナアマ", "Naama"), ("ティックダウン", "Tick-down")
_AV, _MN, _LA = ("アヴァリス", "Avaris"), ("アン・ムーナ", "Moona"), ("ラエラ",)


def _hn(c, *ks):
    nm = c.name
    return any(k in nm for g in ks for k in g)


def _s1(xs, pred=lambda c: True, key=lambda c: ()):
    cs = [c for c in xs if pred(c)]
    return sorted(cs, key=lambda c: (key(c), c.name, c.uid))[0] if cs else None


def _nu(c):
    return c.is_unit and not c.is_sentinel and not c.is_trigger


def _es(p, ss):
    return next((s for s in ss if not p.rc.get(s)), None)


def _dmg(p, *ks):
    return _s1((d["card"] for d in p.damage if d["face_up"]), lambda c: _hn(c, *ks))


def _do(c, t):
    return getattr(c, "_playable_from_drop_turn", -1) == t


class MainPhaseMixin:
    """Main Phase & On-Place AUTOs."""

    def _rec(self, p, s):
        self.game.record_stat(p, s, "skill_activations", 1)

    def _need_eb3(self, p):
        vc = p.vc
        if not getattr(p, "divine_skill_used_game", 0) or not vc or not _hn(vc.card, _AN) or vc.used_1_per_turn.get("animus_restand"):
            return False
        return any(p.rc.get(s) for s in _FR) or any(_hn(c, _AC) for c in getattr(p, "regress_gauges", ()))

    def _eb(self, p):
        return max(0, p.energy - (3 if self._need_eb3(p) else 0))

    def _call_h(self, p, c, sl, res=True):
        p.hand.remove(c)
        nu = self.game.place_unit_on_rc(p, c, slot=sl, called_by_ability=False, source_card=c.name)
        if res:
            self.resolve_on_place_rc(p, nu, True)

    def _call_row(self, p, slots, pred, key=lambda c: ()):
        mut = False
        for s in slots:
            if not p.rc.get(s):
                b = _s1(p.hand, pred, key)
                if b:
                    self._call_h(p, b, s); mut = True
        return mut

    def _take(self, p, c, src):
        p.deck.remove(c); p.hand.append(c); p.drawn_set_this_game.add(c.name); self._rec(p, src)

    def _swap(self, p, tgt, src):
        if not p.deck:
            return False
        for d in p.damage:
            if d["face_up"] and d["card"] == tgt:
                p.damage.remove(d); p.hand.append(tgt)
                p.damage.append({"card": p.deck.pop(0), "face_up": False})
                self._rec(p, src); self.game.log(f"[AUTO] {src} swap {tgt.name}")
                return True
        return False

    def _fod(self, p, ex=None):
        return [x for x in self._mulligan_discardable_hand(p) if x != ex and not x.is_sentinel and "Over" not in x.card_type and "ヴァルナート" not in x.name and x.base_shield != 50000]

    def on_place_rc_deck(self, p, unit, from_hand):
        """On-place AUTOs."""
        g, c = self.game, unit.card
        nm = c.name
        if from_hand and _hn(c, _UR):
            if self._ride_has_g3_liael_rd_or_vc(p, False) and g.can_pay_cb(p, 1):
                r = _s1(p.drop, lambda x: _hn(x, _LI), lambda x: (0 if _hn(x, _AN) else 1, -x.base_power))
                if r and g.pay_cb(p, 1, source_card=nm):
                    p.drop.remove(r); p.hand.append(r); self._rec(p, nm)
            return
        if _hn(c, _TK):
            if self._ride_has_g3_liael_rd_or_vc(p, True) and self._eb(p) >= 3 and p.deck:
                db = _dmg(p, _BN)
                if db and g.pay_eb(p, 3):
                    self._swap(p, db, nm)
                elif g.pay_eb(p, 3):
                    g3 = _s1(p.deck[:7], lambda x: x.base_grade == 3 and not x.is_regalis_piece, lambda x: (0 if _hn(x, _AN) else (1 if _hn(x, _OD) else (2 if _hn(x, _BN) else 3)), -x.base_power))
                    if g3:
                        self._take(p, g3, nm)
                    g.rng.shuffle(p.deck)
            return
        if from_hand and _hn(c, _NA) and g.phase != "BATTLE":
            dt = _dmg(p, _BN, _AN)
            if dt and g.can_pay_cb(p, 1) and p.deck and (p.face_up_damage_count >= 2 or len(p.regress_gauges) < 5):
                if g.pay_cb(p, 1, source_card=nm):
                    self._swap(p, dt, nm)
            elif self._eb(p) >= 3 and p.deck and g.pay_eb(p, 3):
                t5 = [x for x in p.deck[:5] if x.base_grade <= p.vg_grade()]
                hc = _s1(t5, lambda x: x.is_sentinel or _hn(x, _BN, _AN, _OD), lambda x: 0 if x.is_sentinel else 1)
                uc = _s1(t5, _nu, lambda x: (-x.base_power, -x.base_grade))
                sl = _es(p, _ALL)
                if hc:
                    self._take(p, hc, nm); g.rng.shuffle(p.deck)
                elif uc and sl:
                    sl = _es(p, _BK if uc.base_grade <= 1 else _FR) or sl
                    p.deck.remove(uc); g.rng.shuffle(p.deck)
                    nu = g.place_unit_on_rc(p, uc, slot=sl, called_by_ability=True, source_card=nm)
                    self._rec(p, nm); self.resolve_on_place_rc(p, nu, False)
                else:
                    g.rng.shuffle(p.deck)
            return
        if from_hand and _hn(c, _AV) and not p.orders_played_this_turn and p.deck:
            oc = _s1(p.deck, lambda x: x.is_normal_order and not x.is_regalis_piece, lambda x: 0 if _hn(x, _BN) else 1)
            dc = _s1(self._fod(p, c), key=lambda x: (-(self.deck_specific_discard_score(p, x) or 50), -x.base_power))
            if oc and dc:
                g.discard_from_hand(p, dc, reason="Avaris")
                p.deck.remove(oc); p.drop.append(oc); oc._playable_from_drop_turn = g.turn
                g.rng.shuffle(p.deck); self._rec(p, nm)
                self._mulligan_resolve_laela_discard(p, dc, reserve_soul=1)

    def execute_main_phase(self, p):
        """Bounded Main Phase."""
        if not hasattr(p, "regress_gauges"):
            p.regress_gauges = []
        p._battle_phase_started_this_turn = p._extra_turn_pending = False
        if p.vc:
            p.vc.used_1_per_turn.clear()
        self.execute_prison_bailout(p)
        fs = (self._m_moona, self._m_avaris, self._m_order, self._m_calls, self._m_restand)
        for _ in range(MAX_MAIN_ACTIONS):
            if self.game.check_timing() or not any(f(p) for f in fs):
                break

    def _m_moona(self, p):
        g, rg = self.game, p.regress_gauges
        if p.vg_grade() < 3 or not self._ride_is_odium_vg(p) or p.orders_played_this_turn or not g.can_pay_cb(p, 1) or not p.deck:
            return False
        if any(_hn(c, _AC) for c in rg) and p.face_up_damage_count == 1 and len(rg) >= 4:
            return False
        t = _s1(p.drop, lambda c: _hn(c, _MN))
        u = _s1(p.drop, lambda c: c != t and c.is_unit, lambda c: (0 if _hn(c, _AC) else (3 if c.is_trigger else (2 if _hn(c, _LI) else 1)), -c.base_power)) if t else None
        if not t or not u or not g.pay_cb(p, 1, source_card=t.name):
            return False
        p.drop.remove(t); p.bind.append(t)
        g.draw_cards(p, 1, reason="Moona", source_card=t.name)
        p.drop.remove(u); rg.append(u); self._rec(p, t.name)
        return True

    def _m_ord_ok(self, p, lim):
        return p.vg_grade() >= 3 and self._ride_is_liael_vg(p) and p.orders_played_this_turn < lim and not getattr(p, "only_persona_shield_order", 0)

    def _m_avaris(self, p):
        g = self.game
        if not self._m_ord_ok(p, 1) or any(_hn(c, _BN) for c in p.hand) or any(_do(c, g.turn) for c in p.drop) or not any(c.is_normal_order and not c.is_regalis_piece for c in p.deck):
            return False
        av, sl = _s1(p.hand, lambda c: _hn(c, _AV)), _es(p, _BK + _FR)
        if not av or not sl or not self._fod(p, av):
            return False
        self._call_h(p, av, sl)
        return True

    def _m_order(self, p):
        g = self.game
        if not self._m_ord_ok(p, getattr(p, "order_limit_this_turn", 1)):
            return False
        oc = _s1(p.hand, lambda c: _hn(c, _BN))
        if oc:
            p.hand.remove(oc)
        else:
            oc = _s1(p.drop, lambda c: _do(c, g.turn))
            if not oc:
                return False
            p.drop.remove(oc); oc._playable_from_drop_turn = -1
        if len(p.deck) >= 3:
            p.soul.append(p.deck.pop(0))
        p.regress_gauges.append(oc); p.orders_played_this_turn += 1
        g.record_stat(p, oc.name, "played_as_order", 1)
        self._ride_resolve_gauge_auto(p, oc, False)
        return True

    def _m_calls(self, p):
        g, vg, mut = self.game, p.vg_grade(), False
        an = any(_hn(c, _AC) for c in p.regress_gauges) and g.can_pay_cb(p, 1) and bool(p.drop)
        if vg >= 2:
            slots = (("FL",) if not p.rc.get("FL") and not p.rc.get("FR") else ()) if an else _FR
            mut |= self._call_row(p, slots, lambda c: _nu(c) and 2 <= c.base_grade <= vg and not _hn(c, _LI), lambda c: (0 if _hn(c, _NA, _UR) else 1, -c.base_power, -c.base_grade))
        mut |= self._call_row(p, ("BC",), lambda c: _hn(c, _TK) and c.base_grade <= vg)
        mut |= self._call_row(p, _BK, lambda c: len(p.hand) >= 6 and _nu(c) and c.base_grade <= 1 and c.base_grade <= vg and not _hn(c, _MN), lambda c: (1 if _hn(c, _LA) else 0, -c.base_power))
        if vg >= 3 and g.opponent_of(p).vg_grade() >= 3 and not p.soul:
            os_, ar = _es(p, ("BL", "BR", "FL", "FR")), _s1(p.hand, lambda c: "10th anniversary" in c.name and "仲町" in c.name)
            if os_ and ar:
                self._call_h(p, ar, os_, False); mut = True
        return mut

    def _m_restand(self, p):
        if not self._need_eb3(p) or p.energy < 3:
            return False
        cs = [(s, u) for s in ("FR", "FL") if (u := p.rc.get(s)) and not getattr(u, "restand_after_battle", 0)]
        if cs and self.game.pay_eb(p, 3):
            _, tgt = max(cs, key=lambda x: (1 if _hn(x[1].card, _AC) else 0, x[1].card.base_power, 1 if x[0] == "FR" else 0))
            p.vc.used_1_per_turn["animus_restand"] = True; tgt.restand_after_battle = True
            self._rec(p, p.vc.card.name)
            return True
        return False
