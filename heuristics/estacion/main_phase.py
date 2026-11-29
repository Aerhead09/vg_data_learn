"""Estacion "Kachidoki": Main Phase, Orders, Gauge Engine & On-Place RC Mixin."""

from core.models import CardInstance, PlayerState, UnitState

MAX_MAIN_ACTIONS = 12
_ALL = ("FL", "FR", "BL", "BC", "BR")
_FRONT, _BACK = _ALL[:2], _ALL[2:]
_EST, _KACHI, _BLAST = "エスタシオン", "華馳弩樹", "舞羅主疾"
_LUV, _IGN, _GRA = "ルヴァルグロス", "イグナシオ", "グラノリンド"
_FOR, _FRE, _PAN = "フォルリーバス", "フレデュール", "パンセ"
_RANKS = ((_LUV, 100), (_PAN, 95), (_IGN, 90), (_GRA, 80), (_FOR, 70), (_FRE, 60))

def _is_blast(c: CardInstance) -> bool:
    return c.is_unit and not c.is_sentinel and (_LUV in c.name or _IGN in c.name or _GRA in c.name)

def _norm(c: CardInstance) -> bool:
    return c.is_unit and not c.is_sentinel and not c.is_trigger

def _rank_key(c: CardInstance):
    return (-next((v for p, v in _RANKS if p in c.name), 40), -c.base_power, -c.base_grade, c.name, c.uid)

def _pick(seq):
    return sorted(seq, key=_rank_key)

def _open(p: PlayerState, slots: tuple):
    return [s for s in slots if p.rc.get(s) is None]

def _has_blast(p: PlayerState) -> bool:
    return any(p.rc.get(s) is not None and _BLAST in p.rc[s].card.name for s in _ALL)

def _can_ord(p: PlayerState) -> bool:
    return p.orders_played_this_turn < p.order_limit_this_turn and not getattr(p, "only_persona_shield_order", False)

def _stat(g, p: PlayerState, name: str):
    g.record_stat(p, name, "skill_activations", 1)

def _search_key(c: CardInstance, has_k: bool):
    sc = 15 if (_KACHI in c.name and not has_k) else (12 if c.is_sentinel else (10 if _FRE in c.name else (8 if _LUV in c.name else (7 if c.base_grade == 2 else 3))))
    return (-sc, -c.base_power, c.name, c.uid)

class MainPhaseMixin:
    """Handles Estacion gauges, tokens, orders, ACT skills, RC deployment, and On-Place AUTOs."""

    def _main_rc(self, p: PlayerState, c: CardInstance, slot: str, ab: bool = True, src: str = ""):
        u = self.game.place_unit_on_rc(p, c, slot, ab, source_card=src or c.name)
        self.on_place_rc_deck(p, u, not ab)

    def _main_gauge(self, p: PlayerState, n: int = 1):
        g = self.game
        p.plant_gauge_count = getattr(p, "plant_gauge_count", 0) + n
        if getattr(g, "phase", "") != "MAIN" or not p.vg_has_name(_EST) or not g.can_pay_cb(p, 1) or getattr(p, "_in_gr", False):
            return
        gr, of = _pick([c for c in p.drop if _GRA in c.name]), _open(p, _FRONT)
        if gr and of:
            p._in_gr = True
            try:
                if g.pay_cb(p, 1, gr[0].name):
                    p.drop.remove(gr[0]); _stat(g, p, gr[0].name); self._main_rc(p, gr[0], of[0])
            finally:
                p._in_gr = False

    def _main_tok(self, p: PlayerState, n: int = 1, kg: bool = False):
        kr = getattr(p, "est_kachi_used", False) and _has_blast(p) and p.vc and _KACHI in p.vc.card.name
        if kg and kr:
            self._main_gauge(p, n)
            return
        os = _open(p, _BACK + _FRONT)
        for _ in range(n):
            if os and hasattr(p, "_make_card_fn"):
                tk = p._make_card_fn("プラント・トークン")
                self.game.place_unit_on_rc(p, tk, os.pop(0), True, source_card=tk.name)
            elif kr:
                self._main_gauge(p, 1)

    def on_place_rc_deck(self, p: PlayerState, unit: UnitState, from_hand: bool):
        """Resolves Forlibas, Granolind, and Ignacio On-Place RC abilities."""
        g, c = self.game, unit.card
        if _FOR in c.name and p.vg_has_name(_EST):
            _stat(g, p, c.name)
            self._main_tok(p, 1, True)
        if _GRA in c.name and p.vg_has_name(_EST) and p.energy >= 3 and g.pay_eb(p, 3):
            _stat(g, p, c.name)
            self._main_tok(p, 1, True)
        if _IGN in c.name and unit.called_by_ability and getattr(p, "plant_gauge_count", 0) >= 3:
            if cs := [(s, u) for s in _ALL if (u := g.opponent_of(p).rc.get(s)) is not None]:
                _, t = min(cs, key=lambda x: (0 if x[0] in _FRONT else 1, 0 if not x[1].rested else 1, -x[1].card.base_power, x[0]))
                t.cannot_intercept = t.cannot_stand = True
                _stat(g, p, c.name)

    def execute_main_phase(self, p: PlayerState):
        """Bounded Main Phase action loop (MAX_MAIN_ACTIONS = 12)."""
        p.est_fre_used = p.est_bt_used = p.est_g3_used = False
        p.est_kachi_used = p.est_stance_set = False
        p.plant_gauge_count = getattr(p, "plant_gauge_count", 0)
        self.execute_prison_bailout(p)
        for _ in range(MAX_MAIN_ACTIONS):
            if self.game.check_timing() or not any((
                self._main_fre(p), self._main_ord(p), self._main_g3(p), self._main_kachi(p),
                self._main_blast(p), self._main_call(p, _FRONT, True), self._main_call(p, _BACK, False),
            )):
                break

    def _main_fre(self, p: PlayerState) -> bool:
        if not (p.vg_grade() >= 3 and p.vg_has_name(_EST) and not p.est_fre_used):
            return False
        fs = sorted([c for c in p.drop if _FRE in c.name], key=lambda c: (c.name, c.uid))
        if not fs:
            return False
        p.drop.remove(fs[0])
        p.bind.append(fs[0])
        p.est_fre_used = True
        _stat(self.game, p, fs[0].name)
        self._main_tok(p, 2, True)
        return True

    def _main_res_ord(self, p: PlayerState, oc: CardInstance):
        g = self.game
        p.orders_played_this_turn += 1
        g.record_stat(p, oc.name, "played_as_order", 1)
        if _has_blast(p):
            self._main_gauge(p, 1)
        elif "御芽我" in oc.name:
            p.soul.append(oc)
        if "御芽我" in oc.name:
            g2 = _pick([c for c in p.drop if c.base_grade <= 2 and _is_blast(c)])
            op = _open(p, _ALL)
            if p.vg_grade() >= 2 and g2 and op:
                p.drop.remove(g2[0])
                self._main_rc(p, g2[0], op[0], True, oc.name)
            else:
                self._main_tok(p, 2)
            return
        cs = _pick([c for c in p.deck[:5] if _norm(c) and c.base_grade <= p.vg_grade()])
        ch = cs[0] if cs else None
        sl = _open(p, (_BACK + _FRONT) if (ch and ch.base_grade <= 1) else _ALL)
        if ch and sl:
            p.deck.remove(ch)
            g.rng.shuffle(p.deck)
            self._main_rc(p, ch, sl[0], True, oc.name)
        else:
            g.rng.shuffle(p.deck)
            self._main_tok(p, 1)

    def _main_ord(self, p: PlayerState) -> bool:
        if not _can_ord(p) or not p.vg_has_name(_EST):
            return False
        for pat, sb in (("御芽我", False), ("翆嶺の群英", True)):
            os = sorted([c for c in p.hand if pat in c.name and c.base_grade <= p.vg_grade()], key=lambda c: (c.name, c.uid))
            if os and (not sb or (_has_blast(p) and len(p.soul) >= 1 and self.game.pay_sb(p, 1, [_EST]))):
                p.hand.remove(os[0])
                self._main_res_ord(p, os[0])
                return True
        return False

    def _main_g3(self, p: PlayerState) -> bool:
        g, vc = self.game, p.vc
        if p.vg_grade() < 3 or not p.vg_has_name(_EST) or not _has_blast(p) or p.est_g3_used or not g.can_pay_cb(p, 1):
            return False
        if (vc and _KACHI in vc.card.name and not getattr(p, "est_copied", False)) or not g.pay_cb(p, 1, vc.card.name if vc else None):
            return False
        p.est_g3_used = True
        if vc:
            _stat(g, p, vc.card.name)
        self._main_gauge(p, 1)
        if top := p.deck[:5 if p.plant_gauge_count >= 6 else 3]:
            b = min(top, key=lambda c: _search_key(c, any(_KACHI in x.name for x in p.hand)))
            p.deck.remove(b); p.hand.append(b); p.drawn_set_this_game.add(b.name); g.record_stat(p, b.name, "total_drawn", 1)
        g.rng.shuffle(p.deck)
        return True

    def _main_kachi(self, p: PlayerState) -> bool:
        g, vc = self.game, p.vc
        if not vc or _KACHI not in vc.card.name or p.est_kachi_used or not any(_EST in c.name for c in p.soul):
            return False
        of, bd = _open(p, _FRONT), _pick([c for c in p.drop if _is_blast(c)])
        od = sorted([c for c in p.drop if c.is_normal_order and _BLAST in c.name], key=lambda c: (0 if "御芽我" in c.name else 1, c.name, c.uid)) if _can_ord(p) else []
        if not ((bd and of) or od) or not g.pay_sb(p, 1, [c.name for c in p.soul if _EST not in c.name]):
            return False
        p.est_kachi_used = True; _stat(g, p, vc.card.name)
        if bd and of:
            p.drop.remove(bd[0]); self._main_rc(p, bd[0], of[0], True, vc.card.name)
        else:
            p.drop.remove(od[0]); self._main_res_ord(p, od[0])
        return True

    def _main_blast(self, p: PlayerState) -> bool:
        g = self.game
        bs = next((s for s in _ALL if p.rc.get(s) and _BLAST in p.rc[s].card.name), None)
        if not bs or p.est_bt_used or len(p.deck) <= 4:
            return False
        bc = sum(1 for s in _BACK if s != bs and p.rc.get(s))
        cs = [s for s in _BACK + _FRONT if s != bs and (u := p.rc.get(s)) and not u.card.is_trigger and not u.card.is_sentinel and ("プラント" in u.card.name or (s in _BACK and bc >= 2) or (s in _FRONT and u.card.base_grade <= 1))]
        if len(cs) < 2:
            return False
        bu = p.rc[bs]
        for s in cs[:3]:
            p.rc[s] = None; self._main_gauge(p, 1)
        p.est_bt_used = True; _stat(g, p, bu.card.name); g.draw_cards(p, 1, reason="Blast Token ACT", source_card=bu.card.name)
        return True

    def _main_call(self, p: PlayerState, slots: tuple, is_front: bool) -> bool:
        os, gs = _open(p, slots), (2, 3) if is_front else (1,)
        cs = _pick([c for c in p.hand if _norm(c) and c.base_grade in gs and c.base_grade <= p.vg_grade() and (not is_front or _KACHI not in c.name)])
        if not (os and cs):
            return False
        p.hand.remove(cs[0]); self._main_rc(p, cs[0], os[0], False); return True
