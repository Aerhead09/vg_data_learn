"""Chronojet Policy: Main Phase & On-Place RC Mixin."""

from typing import Optional, Tuple
from core.models import CardInstance, PlayerState, UnitState

MAX_MAIN_ACTIONS = 12
_F, _B, _ALL = ("FL", "FR"), ("BL", "BR", "BC"), ("FL", "FR", "BL", "BC", "BR")
_SB_R = (("バリフ", 100), ("ノクタルジオ", 95), ("クロノジェット", 85))
_VL_R = (("ジジ", 90), ("クロノジェット", 85), ("バリフ", 80))
_NM_R = (("バリフ", 90), ("ノクタルジオ", 88), ("アップストリーム", 82))
_MG_R = (("アップストリーム", 95), ("ナアマ", 85))
_FR_R = (("ヴァラック", 100), ("ナアマ", 90), ("アップストリーム", 85))
_BK_R = (("ジジ", 95), ("クロックワイズ", 85))


def _norm(c: CardInstance) -> bool:
    return c.is_unit and not c.is_sentinel and not c.is_trigger


def _rkey(c: CardInstance, rules: Tuple[Tuple[str, int], ...], d: int = 60):
    return (-next((v for p, v in rules if p in c.name), d), -c.base_power, -c.base_grade, c.name, c.uid)


def _chrono(p: PlayerState) -> bool:
    return p.has_chrono_icon or p.has_chronojet_crest


class MainPhaseMixin:
    """Mixin for Main Phase, Masergear ACT Drop, and On-Place RC skills."""

    def _act(self, p: PlayerState, n: str):
        self.game.record_stat(p, n, "skill_activations", 1)

    def _slot(self, p: PlayerState, c: CardInstance) -> Optional[str]:
        return next((s for s in ((_B + _F) if c.base_grade <= 1 else (_F + _B)) if p.rc.get(s) is None), None)

    def _add(self, p: PlayerState, c: CardInstance, src: str):
        p.deck.remove(c)
        p.hand.append(c)
        p.drawn_set_this_game.add(c.name)
        self.game.record_stat(p, c.name, "total_drawn", 1)
        self.game.record_stat(p, src, "cards_drawn_by_skill", 1)

    def _call(self, p: PlayerState, c: CardInstance, slot: str, fh: bool, src: str, pwr: int = 0):
        u = self.game.place_unit_on_rc(p, c, slot, called_by_ability=not fh, source_card=src)
        if pwr:
            u.power_turn += pwr
        self.resolve_on_place_rc(p, u, from_hand=fh)

    def _sb(self, p: PlayerState, u: UnitState):
        g, n = self.game, u.card.name
        if not _chrono(p) or not g.can_pay_cb(p, 1):
            return
        hf = any(any(k in x.name for k in ("バリフ", "ノクタルジオ", "スチームブレス", "クロノジェット")) for x in p.hand)
        if (p.face_up_damage_count < 2 and hf) or not g.pay_cb(p, 1, source_card=n):
            return
        self._act(p, n)
        g3s = [x for x in p.deck[:7] if x.base_grade == 3 and x.is_unit]
        self._add(p, min(g3s, key=lambda x: _rkey(x, _SB_R, 70)), n) if g3s else g.counter_charge(p, 1, source_card=n)
        g.rng.shuffle(p.deck)
        if p.vg_grade() >= 3:
            u.power_turn += 5000

    def _noct(self, p: PlayerState, u: UnitState):
        g, n = self.game, u.card.name
        if p.vg_grade() < 4 or not p.deck or len(p.drop) < 2 or (p.face_up_damage_count < 2 and len(p.soul) >= 2):
            return
        if not g.pay_cb(p, 1, source_card=n):
            return
        self._act(p, n)
        g.draw_cards(p, 1, reason="Nocturgio RC [AUTO]", source_card=n)
        jets = [x for x in p.drop if "Chronojet" in x.name or "クロノジェット" in x.name]
        cands = sorted(p.drop, key=lambda x: (1 if (x in jets and len(jets) <= 1) else 0, 0 if x.is_trigger else 1, x.base_grade, -x.base_power, x.name, x.uid))
        for d in cands[:2]:
            p.drop.remove(d)
            p.soul.append(d)

    def _val(self, p: PlayerState, u: UnitState):
        g, n = self.game, u.card.name
        if g.phase == "BATTLE" or getattr(u, "valack_resolved", False):
            return
        u.valack_resolved = True
        u.power_turn += 5000
        if p.energy < 3 or not p.deck or not g.pay_eb(p, 3):
            return
        self._act(p, n)
        if p.deck[:7]:
            sp = min(p.deck[:7], key=lambda x: _rkey(x, _VL_R, 50))
            p.deck.remove(sp)
            p.soul.append(sp)
        g.rng.shuffle(p.deck)
        sc = sorted([x for x in p.soul if _norm(x) and x.base_grade <= p.vg_grade()], key=lambda x: (-x.base_grade, -x.base_power, x.name, x.uid))
        if sc and (slot := self._slot(p, sc[0])) is not None:
            p.soul.remove(sc[0])
            self._call(p, sc[0], slot, False, n)

    def _naama(self, p: PlayerState, u: UnitState, fh: bool):
        g, n = self.game, u.card.name
        if not fh or g.phase == "BATTLE" or not p.deck:
            return
        if p.energy >= 3 and g.pay_eb(p, 3):
            self._act(p, n)
            c = sorted([x for x in p.deck[:5] if x.is_unit and x.base_grade <= p.vg_grade()], key=lambda x: (-100 if x.is_sentinel else _rkey(x, _NM_R, 70)[0], -x.base_power, -x.base_grade, x.name, x.uid))
            if c:
                self._add(p, c[0], n)
            g.rng.shuffle(p.deck)
            return
        if p.face_up_damage_count >= 2:
            fu = [d for d in p.damage if d["face_up"] and (d["card"].is_sentinel or "バリフ" in d["card"].name or "アップストリーム" in d["card"].name)]
            if fu and g.pay_cb(p, 1, source_card=n):
                self._act(p, n)
                p.damage.remove(fu[0])
                p.hand.append(fu[0]["card"])
                p.drawn_set_this_game.add(fu[0]["card"].name)
                p.damage.append({"card": p.deck.pop(0), "face_up": False})

    def on_place_rc_deck(self, p: PlayerState, unit: UnitState, from_hand: bool):
        """Resolves Gigi, Clockwize, Steam Breath, Nocturgio, Valack, Naama."""
        g, c, opp = self.game, unit.card, self.game.opponent_of(p)
        if "ジジ" in c.name and _chrono(p) and p.vg_grade() >= 3:
            unit.power_turn += 5000
            self._act(p, c.name)
        elif "クロックワイズ" in c.name and opp is not None and p.vg_grade() <= opp.vg_grade() and p.deck:
            p.soul.append(p.deck.pop(0))
            unit.power_turn += 2000
            self._act(p, c.name)
        elif "スチームブレス" in c.name:
            self._sb(p, unit)
        elif "ノクタルジオ" in c.name:
            self._noct(p, unit)
        elif "ヴァラック" in c.name:
            self._val(p, unit)
        elif "ナアマ" in c.name:
            self._naama(p, unit, from_hand)

    def execute_main_phase(self, p: PlayerState):
        """Bounded Main Phase action loop (MAX_MAIN_ACTIONS = 12)."""
        self.execute_prison_bailout(p)
        p.crest_grade_0_applied_turn = p.clockwise_used_this_turn = False
        p.sb_paid_this_turn = 0
        if self.game.turn == 1:
            return
        for _ in range(MAX_MAIN_ACTIONS):
            if self.game.check_timing() or not any((self._mg_drop(p), self._df(p), self._db(p))):
                break

    def _mg_drop(self, p: PlayerState) -> bool:
        g, opp = self.game, self.game.opponent_of(p)
        mgs = sorted([c for c in p.drop if "メーザーギア" in c.name], key=lambda c: (-c.base_power, -c.base_grade, c.name, c.uid))
        if not mgs or not _chrono(p) or opp is None or opp.vg_grade() < 3:
            return False
        eg = lambda u: getattr(u, "effective_grade", u.card.base_grade)
        elig = [(s, p.rc[s]) for s in _ALL if p.rc.get(s) is not None and eg(p.rc[s]) <= 1]
        if not elig:
            return False
        sl, ul = min(elig, key=lambda x: (eg(x[1]), 0 if x[0] in _B else 1, x[0]))
        ts = sorted([x for x in p.deck if _norm(x) and x.base_grade == eg(ul) + 1], key=lambda x: _rkey(x, _MG_R, 60))
        if not ts:
            return False
        mg = mgs[0]
        p.drop.remove(mg)
        mg.face_up = True
        p.ride_deck.append(mg)
        p.rc[sl] = None
        g.move_card_to_deck_bottom(p, ul.card)
        cs = self._slot(p, ts[0])
        if cs is not None:
            p.deck.remove(ts[0])
            g.rng.shuffle(p.deck)
            self._act(p, mg.name)
            self._call(p, ts[0], cs, False, mg.name, 5000)
            return True
        g.rng.shuffle(p.deck)
        return False

    def _pick_call(self, p: PlayerState, cands, rules, slot: str, d: int) -> bool:
        if not cands:
            return False
        ch = min(cands, key=lambda x: _rkey(x, rules, d))
        p.hand.remove(ch)
        self._call(p, ch, slot, True, ch.name)
        return True

    def _df(self, p: PlayerState) -> bool:
        vg, open_f = p.vg_grade(), [s for s in _F if p.rc.get(s) is None]
        if vg < 2 or not open_f or self.should_conserve_rear_guards_against_prison(p):
            return False
        up_c = sum(1 for c in p.hand if "アップストリーム" in c.name)
        fd_c = sum(1 for c in p.hand if any(k in c.name for k in ("バリフ", "ノクタルジオ", "スチームブレス")) or (c.base_grade == 3 and "クロノジェット" in c.name))
        cs = [
            c for c in p.hand if _norm(c) and 2 <= c.base_grade <= vg
            and not any(k in c.name for k in ("ノクタルジオ", "クロノジェット", "Chronojet"))
            and not ("アップストリーム" in c.name and ((p.gb_count == 0 and not p.stridden_this_turn and up_c <= 1) or (vg < 3 and len(p.hand) < 5)))
            and not ("ナアマ" in c.name and vg < 3 and len(p.hand) < 5)
            and not ("バリフ" in c.name and (p.stridden_this_turn or p.gb_count > 0 or fd_c < 2))
        ]
        return self._pick_call(p, cs, _FR_R, open_f[0], 60)

    def _db(self, p: PlayerState) -> bool:
        open_b = [s for s in _B if p.rc.get(s) is None]
        if not open_b or self.should_conserve_rear_guards_against_prison(p) or (p.vg_grade() < 3 and len(p.hand) < 5):
            return False
        bs = [c for c in p.hand if _norm(c) and c.base_grade == 1 and c.base_grade <= p.vg_grade() and not ("スチームブレス" in c.name and not self.game.can_pay_cb(p, 2))]
        return self._pick_call(p, bs, _BK_R, open_b[0], 70)
