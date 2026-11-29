"""Overlord (172REC): Main Phase Mixin."""

from core.models import CardInstance, PlayerState, UnitState

MAX_MAIN_ACTIONS = 12
_FR, _BK, _ALL = ("FL", "FR"), ("BL", "BC", "BR"), ("FL", "FR", "BL", "BC", "BR")
_FLA, _BON, _ELM, _VOR = "紅蓮", "原初の篝火", "エルモ", "ボーテックス"
_OVL, _NEH, _MIG, _BER, _JAR, _GOJ = "オーバーロード", "ネハーレン", "ミグダルド", "バーサーク", "ジャラン", "ゴジョー"
_FP = ((_MIG, 100), (_BER, 95), (_OVL, 90), (_NEH, 85), (_VOR, 70))
_BP = ((_ELM, 95), (_JAR, 85), (_GOJ, 75))


def _gf(p: PlayerState, attr: str):
    return getattr(p, attr, False)


def _can_ord(p: PlayerState) -> bool:
    return p.orders_played_this_turn < p.order_limit_this_turn and not _gf(p, "only_persona_shield_order")


def _open(p: PlayerState, slots: tuple):
    return [s for s in slots if p.rc.get(s) is None]


def _pr(c: CardInstance, tbl: tuple, front: bool = True):
    return (-next((v for k, v in tbl if k in c.name), 50), -c.base_grade if front else 0, -c.base_power, c.name, c.uid)


def _cands(p: PlayerState, gr: tuple, guard_g3: bool = True):
    g3 = sum(1 for c in p.hand if c.is_unit and c.base_grade == 3)
    return [c for c in p.hand if c.is_unit and not c.is_sentinel and not c.is_trigger and c.base_grade in gr
            and c.base_grade <= p.vg_grade() and not (guard_g3 and c.base_grade == 3 and not p.persona_ride_active and g3 <= 1)]


def _retire(g, p: PlayerState, slots: tuple) -> bool:
    opp = g.opponent_of(p)
    tgts = [(s, u) for s in slots if (u := opp.rc.get(s)) is not None and not _gf(u, "cannot_be_chosen")]
    if not tgts:
        return False
    sl, ou = min(tgts, key=lambda x: (0 if x[0] in _FR else 1, -x[1].card.base_power, -x[1].card.base_grade, x[0]))
    opp.rc[sl] = None; opp.drop.append(ou.card); p.opp_rg_retired_this_turn = True
    return True


def _sk(g, p: PlayerState, name: str):
    g.record_stat(p, name, "skill_activations", 1)


def _drw(g, p: PlayerState, c: CardInstance, r: str):
    g.draw_cards(p, 1, reason=r, source_card=c.name)


def _play_ord(g, p: PlayerState, c: CardInstance, src: list, dst: list):
    src.remove(c); dst.append(c); p.orders_played_this_turn += 1
    g.record_stat(p, c.name, "played_as_order", 1); _sk(g, p, c.name)


class MainPhaseMixin:
    """Main Phase orders, retire, soul/ACT skills, RC calls, and On-Place AUTOs."""

    def execute_main_phase(self, p: PlayerState):
        """Bounded Main Phase action loop (MAX_MAIN_ACTIONS = 12)."""
        self.execute_prison_bailout(p)
        p.overlord_vc_restand_used = p.flames_drop_used_this_turn = p.elmo_soul_used_turn = False
        p.vortex_act_used_turn = p.opp_rg_retired_this_turn = False
        p.vortex_restand_columns_granted = 0
        for _ in range(MAX_MAIN_ACTIONS):
            if self.game.check_timing() or not any((
                self._flames_h(p), self._flames_d(p), self._bonfire(p), self._elmo(p),
                self._vortex(p), self._call(p, _FR, True), self._call(p, ("BC", "BL", "BR"), False),
            )):
                break

    def _place(self, p: PlayerState, c: CardInstance, sl: str, ab: bool = False, src: str = "") -> UnitState:
        p.hand.remove(c)
        u = self.game.place_unit_on_rc(p, c, sl, called_by_ability=ab, source_card=src or c.name)
        self.on_place_rc_deck(p, u, from_hand=True)
        return u

    def _spare_cb(self, p: PlayerState) -> bool:
        return p.face_up_damage_count >= 2 or (p.face_up_damage_count >= 1 and (p.vg_grade() < 3 or _gf(p, "nehalem_cb_discount_active")))

    def _flames_h(self, p: PlayerState) -> bool:
        g, ords = self.game, [c for c in p.hand if _FLA in c.name]
        if not (ords and p.vg_grade() >= 1 and _can_ord(p) and p.deck):
            return False
        oc = ords[0]; _play_ord(g, p, oc, p.hand, p.drop); _drw(g, p, oc, "Flames")
        called = None
        if p.hand:
            of, ob = _open(p, _FR), _open(p, _BK)
            fc = sorted(_cands(p, (2, 3)), key=lambda c: _pr(c, _FP))
            bc = sorted(_cands(p, (0, 1), False), key=lambda c: _pr(c, _BP, False))
            ch, sl = ((fc[0], of[0]) if (fc and of) else
                      ((bc[0], "BC" if (_ELM in bc[0].name and "BC" in ob) else ob[0]) if (bc and ob) else
                       ((fc[0], ob[0]) if (fc and ob) else (None, None))))
            if ch and sl:
                called = self._place(p, ch, sl, True, oc.name)
            elif (dc := self.choose_discard_card(p, for_stride=False)) is not None:
                g.discard_from_hand(p, dc, reason="Flames")
        if not _retire(g, p, _FR) and called and p.rc.get(called.circle) == called:
            called.power_turn += 5000
        return True

    def _flames_d(self, p: PlayerState) -> bool:
        g, drops = self.game, [c for c in p.drop if _FLA in c.name]
        if not (drops and p.energy >= 3 and not _gf(p, "flames_drop_used_this_turn") and p.vg_grade() >= 3
                and p.vg_has_name(_OVL) and not p.persona_ride_active and getattr(p, "overlord_rode_from_g2_turn", -1) != g.turn and p.deck):
            return False
        dc = self.choose_discard_card(p, for_stride=False)
        if dc is None or not g.pay_eb(p, 3):
            return False
        p.flames_drop_used_this_turn = True; oc = drops[0]; p.drop.remove(oc); p.bind.append(oc)
        _sk(g, p, oc.name); g.discard_from_hand(p, dc, reason="Flames")
        p.persona_ride_active = True; _drw(g, p, oc, "Flames")
        return True

    def _bonfire(self, p: PlayerState) -> bool:
        g, bfs = self.game, [c for c in p.hand + p.drop if _BON in c.name]
        if not (bfs and p.vg_grade() >= 3 and p.vg_has_kai_icon() and not p.persona_ride_active
                and not _gf(p, "ridden_this_turn") and not _gf(p, "regalis_piece_used_game") and _can_ord(p) and p.deck):
            return False
        bf = bfs[0]; _play_ord(g, p, bf, p.hand if bf in p.hand else p.drop, p.removed_from_fight)
        p.regalis_piece_used_game = p.persona_ride_active = True; _drw(g, p, bf, "Bonfire")
        return True

    def _elmo(self, p: PlayerState) -> bool:
        elmos = sorted([c for c in p.soul if _ELM in c.name], key=lambda c: (c.name, c.uid))
        if not (elmos and p.vc and p.vg_grade() >= 3 and p.vg_has_kai_icon() and self.game.opponent_of(p).vg_grade() >= 3 and not _gf(p, "elmo_soul_used_turn")):
            return False
        p.elmo_soul_used_turn = True; ec = elmos[0]; p.soul.remove(ec); p.bind.append(ec)
        p.vc.power_turn += max(0, 18000 - p.vc.card.base_power); _sk(self.game, p, ec.name)
        return True

    def _vortex(self, p: PlayerState) -> bool:
        g = self.game
        if not (p.vc and _VOR in p.vc.card.name and not _gf(p, "vortex_act_used_turn")):
            return False
        if not ([c for c in p.soul if c.base_grade == 3 and p.is_kai_card(c)] and g.can_pay_cb(p, 1) and g.pay_cb(p, 1, source_card=p.vc.card.name)):
            return False
        p.vortex_act_used_turn = True
        g.pay_sb(p, 1, exclude_names=[c.name for c in p.soul if not (c.base_grade == 3 and p.is_kai_card(c))])
        _sk(g, p, p.vc.card.name); opp = g.opponent_of(p)
        for s in _FR:
            if (ou := opp.rc.get(s)) is not None:
                opp.rc[s] = None; opp.drop.append(ou.card); p.opp_rg_retired_this_turn = True
        p.vortex_restand_columns_granted = 2 if p.persona_ride_active else 1
        return True

    def _call(self, p: PlayerState, slots: tuple, front: bool) -> bool:
        if p.vg_grade() < 1 or not (os := _open(p, slots)):
            return False
        cands = _cands(p, (2, 3) if front else (1,), front)
        if p.vg_grade() < 3 and len(p.hand) < 5:
            cands = [c for c in cands if front and (_MIG in c.name or _BER in c.name)]
        if not cands:
            return False
        ch = min(cands, key=lambda c: _pr(c, _FP if front else _BP, front))
        self._place(p, ch, "BC" if (not front and _ELM in ch.name and "BC" in os) else os[0])
        return True

    def on_place_rc_deck(self, p: PlayerState, unit: UnitState, from_hand: bool):
        """Resolves Migdald, Berserk Dragon, Wyvern Strike Jarran, and Gojo On-Place RC skills."""
        g, c = self.game, unit.card
        if p.rc.get(unit.circle) != unit:
            return
        if _MIG in c.name and g.phase != "BATTLE":
            unit.power_turn += 5000
            if not _gf(p, "unique_skill_used_game") and p.energy >= 3 and p.deck and g.pay_eb(p, 3):
                p.unique_skill_used_game = True; _sk(g, p, c.name); _drw(g, p, c, "Migdald"); _retire(g, p, _ALL)
        elif _BER in c.name and from_hand and p.vg_has_kai_icon():
            excl = [x.name for x in p.soul if _ELM in x.name or (x.base_grade == 3 and p.is_kai_card(x))]
            paid = g.pay_sb(p, 2, exclude_names=excl) if len(p.soul) >= 2 else (g.pay_cb(p, 1, source_card=c.name) if self._spare_cb(p) else False)
            if paid:
                _sk(g, p, c.name)
                if not _retire(g, p, _ALL):
                    if len(p.deck) >= 2:
                        _drw(g, p, c, "Berserk")
                    elif p.vg_grade() >= 3:
                        unit.power_turn += 5000
        elif _JAR in c.name and p.deck and self._spare_cb(p) and g.pay_cb(p, 1, source_card=c.name):
            _sk(g, p, c.name)
            kai = [x for x in p.deck[:5] if x.is_unit and not x.is_sentinel and p.is_kai_card(x)]
            pool = [x for x in kai if not x.is_trigger] or ([] if p.face_down_damage_count >= 1 else kai)
            if pool:
                ch = min(pool, key=lambda x: (-x.base_grade, -x.base_power, x.name, x.uid))
                p.deck.remove(ch); p.hand.append(ch); p.drawn_set_this_game.add(ch.name)
                g.record_stat(p, ch.name, "total_drawn", 1); g.record_stat(p, c.name, "cards_drawn_by_skill", 1)
            g.rng.shuffle(p.deck)
            if not pool:
                g.counter_charge(p, 1, source_card=c.name)
        elif _GOJ in c.name and len(p.deck) >= 2:
            _sk(g, p, c.name); _drw(g, p, c, "Gojo")
            if p.hand and (dc := self.choose_discard_card(p, for_stride=False)) is not None:
                g.discard_from_hand(p, dc, reason="Gojo")
