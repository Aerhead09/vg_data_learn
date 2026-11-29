"""Liciafell: Main Phase Orders, Drop Revival & On-Place RC Mixin."""

from core.models import PlayerState, UnitState

MAX_MAIN_ACTIONS = 12
_ELB, _CHE, _HEN, _REV, _MIF, _LIC = (
    "エルベリーナ", "チェルナーチカ", "ヘニエイトラック", "リヴェサル", "ミーファ", "リシアフェール"
)
_PROTECT = [_REV, "ルティカ", _CHE, _ELB, _MIF, "赫月"]


def _sort_c(cards):
    return sorted(cards, key=lambda c: (-c.base_power, -c.base_grade, c.name, c.uid))


def _pick_c(cards, prefs):
    ordered = _sort_c(cards)
    for k in prefs:
        for c in ordered:
            if k in c.name:
                return c
    return ordered[0]


def _callable(c):
    return c.is_unit and not c.is_trigger and not c.is_sentinel


def _mf_pool(cards, exact_g=None):
    return [c for c in cards if "月華" in c.name and _callable(c) and _CHE not in c.name and (exact_g is None or c.base_grade == exact_g)]


class MainPhaseMixin:
    """Main Phase loop, Crimson Moonlight, Vilea revival, calls & on-place AUTOs."""

    def execute_main_phase(self, p: PlayerState):
        self.execute_prison_bailout(p)
        for _ in range(MAX_MAIN_ACTIONS):
            if self.game.check_timing():
                break
            if not any((
                self._dmg_cm(p), self._crimson_order(p), self._vilea_revive(p),
                self._call_hand(p, True), self._call_hand(p, False),
            )):
                break

    def _slot(self, p, c, skip=()):
        av = set(skip)
        ib = getattr(self.game, "phase", "") == "BATTLE" or getattr(p, "liciafell_vg_atk_turn", -1) == self.game.turn
        def _f(sq):
            return next((s for s in sq if s not in av and not p.rc.get(s)), None) or next((s for s in sq if s not in av and (u := p.rc.get(s)) and u.rested), None)
        if c.base_grade >= 2:
            return _f(("FL", "FR")) or (None if (ib or sum(1 for u in p.rc.values() if u) >= 4) else _f(("BL", "BR", "BC")))
        return _f(("BC", "FL", "FR", "BL", "BR") if (not ib and p.vg_grade() == 1) else ("BL", "BR", "BC", "FL", "FR"))

    def _top(self, p, n):
        return [p.deck.pop(0) for _ in range(min(n, len(p.deck)))]

    def _restore(self, p, cards):
        p.deck.extend(cards)
        self.game.rng.shuffle(p.deck)

    def _st(self, p, n, k="skill_activations"):
        self.game.record_stat(p, n, k, 1)

    def _call(self, p, c, s, src, ab=True, ds=False):
        u = self.game.place_unit_on_rc(p, c, s, called_by_ability=ab, source_card=src)
        if ds:
            u.called_from_drop_or_soul = True
        return u

    def _dmg_cm(self, p):
        if p.vg_grade() < 3 or len(p.damage) > 4 or len(p.deck) <= 10 or any("赫月" in c.name for c in p.drop + p.soul + p.hand):
            return False
        fu = [d for d in p.damage if d["face_up"] and "赫月光" in d["card"].name]
        if not fu:
            return False
        e = fu[0]
        p.damage.remove(e)
        p.drop.append(e["card"])
        p.damage.append({"card": p.deck.pop(0), "face_up": True})
        self._st(p, e["card"].name)
        self.game.check_timing()
        return True

    def _crimson_order(self, p):
        g = self.game
        if p.vc is None or p.orders_played_this_turn >= p.order_limit_this_turn or getattr(p, "only_persona_shield_order", False) or len(p.deck) <= 7:
            return False
        orders = _sort_c([c for c in p.hand if "赫月光" in c.name])
        if not orders:
            return False
        oc = orders[0]
        p.hand.remove(oc)
        p.drop.append(oc)
        p.orders_played_this_turn += 1
        self._st(p, oc.name, "played_as_order")
        top = self._top(p, 5)
        units = [c for c in top if _callable(c) and c.base_grade <= p.vg_grade()]
        ch = _pick_c(units, (_ELB, _CHE, _HEN, _REV, _MIF)) if units else None
        slot = self._slot(p, ch) if ch else None
        if ch and slot:
            top.remove(ch)
            self._restore(p, top)
            self.on_place_rc_deck(p, self._call(p, ch, slot, oc.name), False)
            return True
        cms = _sort_c([c for c in top if "赫月" in c.name])
        if cms:
            top.remove(cms[0])
            p.hand.append(cms[0])
            p.drawn_set_this_game.add(cms[0].name)
            self._restore(p, top)
        else:
            self._restore(p, top)
            if len(p.deck) > 6:
                g.draw_cards(p, 1, reason="Crimson Order Draw", source_card=oc.name)
        return True

    def _vilea_revive(self, p):
        g = self.game
        if p.vg_grade() < 3 or not p.vg_has_name(_LIC) or any(u and "ヴィレア" in u.card.name for u in p.rc.values()):
            return False
        ob = [s for s in ("BL", "BR", "BC") if not p.rc.get(s)]
        vs = _sort_c([c for c in p.drop if "ヴィレア" in c.name])
        if not ob or not vs or len(p.soul) < 2 or not g.pay_sb(p, 1, exclude_names=_PROTECT):
            return False
        vc = vs[0]
        p.drop.remove(vc)
        u = self._call(p, vc, ob[0], vc.name, ds=True)
        opp = g.opponent_of(p)
        if opp and opp.vg_grade() >= 3:
            u.power_turn += 2000
        self._st(p, vc.name)
        return True

    def _call_hand(self, p, front):
        if front:
            slots = [s for s in ("FL", "FR") if not p.rc.get(s)]
            lc = sum(1 for x in p.hand if _LIC in x.name and x.base_grade >= 3)
            cands = [c for c in p.hand if _callable(c) and 2 <= c.base_grade <= p.vg_grade() and not (_LIC in c.name and lc <= 1)]
            prefs = (_ELB, _CHE, _MIF, "ハビタブルゾォン")
        else:
            if p.vg_grade() < 1:
                return False
            bo = ("BC", "FL", "FR", "BL", "BR") if p.vg_grade() == 1 else ("BL", "BR", "BC")
            slots = [s for s in bo if not p.rc.get(s)]
            cands = [c for c in p.hand if _callable(c) and c.base_grade == 1]
            prefs = (_REV, _HEN) if (p.vg_grade() >= 3 and p.vg_has_name(_LIC)) else (_HEN, _REV)
        if not slots or not cands:
            return False
        ch = _pick_c(cands, prefs)
        p.hand.remove(ch)
        self.on_place_rc_deck(p, self._call(p, ch, slots[0], ch.name, ab=False), True)
        return True

    def on_place_rc_deck(self, p: PlayerState, unit: UnitState, from_hand: bool = False):
        self._henieytrack(p, unit, from_hand)
        self._elberina(p, unit, from_hand)
        self._chernarchka(p, unit)

    def _henieytrack(self, p, u, from_hand):
        g = self.game
        if _HEN not in u.card.name or p.vc is None or (not from_hand and getattr(u, "called_from_drop_or_soul", False)):
            return
        if getattr(p, "henieytrack_search_turn", -1) == g.turn or len(p.deck) < 6:
            return
        top5 = self._top(p, 5)
        matched = [c for c in top5 if "ハビタブルゾォン" in c.name or (c.base_grade >= 3 and not ("Regalis" in c.card_type or "法陣" in c.name))]
        if matched:
            ch = _pick_c(matched, (_LIC, _MIF, "ハビタブルゾォン"))
            top5.remove(ch)
            p.hand.append(ch)
            p.drawn_set_this_game.add(ch.name)
            p.henieytrack_search_turn = g.turn
            self._st(p, u.card.name)
        self._restore(p, top5)

    def _elberina(self, p, u, from_hand):
        g = self.game
        if _ELB not in u.card.name or p.vg_grade() < 2 or not p.vg_has_name("月華"):
            return
        need_cb = 2 if (p.vg_grade() >= 3 and p.vg_has_name(_LIC) and getattr(p, "liciafell_vg_atk_turn", -1) != g.turn) else 1
        if p.face_up_damage_count < need_cb or len(p.deck) < 7 or not g.pay_cb(p, 1, source_card=u.card.name):
            return
        self._st(p, u.card.name)
        top7 = self._top(p, 7)
        valid = [c for c in top7 if _callable(c) and c.base_grade <= p.vg_grade() and _ELB not in c.name]
        ch = _pick_c(valid, (_CHE, _MIF, _REV, _HEN)) if valid else None
        slot = self._slot(p, ch, [u.circle]) if ch else None
        if ch and slot:
            top7.remove(ch)
            self._restore(p, top7)
            self.on_place_rc_deck(p, self._call(p, ch, slot, u.card.name), False)
        else:
            self._restore(p, top7)
            if len(p.deck) >= 6:
                g.draw_cards(p, 1, reason="Elberina Draw", source_card=u.card.name)

    def _chernarchka(self, p, u):
        g = self.game
        if _CHE not in u.card.name or u.used_1_per_turn.get("chern_call"):
            return
        mf_drop = sorted(
            [c for c in p.drop if "月華" in c.name and _CHE not in c.name],
            key=lambda c: (2 if (_ELB in c.name or _MIF in c.name) else (1 if _REV in c.name else 0), c.base_grade, c.base_power, c.name, c.uid),
        )
        if len(mf_drop) < 2:
            return
        max_rec = min(3, len(mf_drop))
        rec_cnt = max_rec
        if len(p.soul) >= 1:
            for gp in (2, 3):
                if gp <= max_rec and _mf_pool([c for c in p.drop if c not in mf_drop[:gp]] + p.soul, gp):
                    rec_cnt = gp
                    break
        u.used_1_per_turn["chern_call"] = True
        for c in mf_drop[:rec_cnt]:
            p.drop.remove(c)
            g.move_card_to_deck_bottom(p, c)
        if len(p.soul) >= 1:
            g.pay_sb(p, 1, exclude_names=_PROTECT)
        dc, sc = _mf_pool(p.drop, rec_cnt), _mf_pool(p.soul, rec_cnt)
        tc, fz = (None, None)
        if dc or sc:
            tc = _pick_c(dc + sc, (_ELB, _MIF, _REV))
            fz = "Drop" if tc in dc else "Soul"
        elif len(p.deck) >= 6:
            dk = [c for c in _mf_pool(p.deck) if c.base_grade <= rec_cnt]
            if dk:
                tc = _pick_c(dk, (_ELB, _REV, _MIF))
                fz = "Deck"
        slot = self._slot(p, tc, [u.circle]) if tc else None
        if tc and fz and slot:
            (p.drop if fz == "Drop" else (p.soul if fz == "Soul" else p.deck)).remove(tc)
            if fz == "Deck":
                g.rng.shuffle(p.deck)
            cu = self._call(p, tc, slot, u.card.name, ds=(fz in ("Drop", "Soul")))
            self._st(p, u.card.name)
            self.on_place_rc_deck(p, cu, False)
        else:
            g.rng.shuffle(p.deck)
