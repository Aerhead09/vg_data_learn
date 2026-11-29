"""Zerith Mirazh: Bounded Main Phase, Orders, Markers & On-Place RC Mixin."""

from typing import Callable, Optional
from core.models import CardInstance, PlayerState
from heuristics.zerith.ride_and_stride import _is_mirage as _mir

MAX_MAIN_ACTIONS = 12
_F, _B, _BM = ("FL", "FR"), ("BL", "BC", "BR"), ("BL", "BR", "BC")
_ZM, _RD = "ゼーリス “幻創”", "レインダルト"
_EXL, _VOX, _STK = "回復魔法 エクスルーナス", "促進魔法 ヴォクストール", "強化魔法 スタルキング"


def _norm(c: CardInstance) -> bool:
    return c.is_unit and not c.is_sentinel and not c.is_trigger


def _key(c: CardInstance) -> tuple:
    return (-c.base_power, -c.base_grade, c.name, c.uid)


def _pick(zone: list, pred: Callable[[CardInstance], bool]) -> list:
    return sorted([c for c in zone if pred(c)], key=_key)


def _ord_ok(p: PlayerState, n: str, g: int, k: str) -> bool:
    return bool(p.vc and n in p.order_zone and p.vg_grade() >= g and (p.vg_has_name("魔法師") or p.vg_has_name("ゼーリス")) and not p.vc.used_1_per_turn.get(k))


def _act(g, p: PlayerState, n: str) -> bool:
    g.record_stat(p, n, "skill_activations", 1)
    return True


class MainPhaseMixin:
    """Orders, Erosion Fantome Cage, Phantom/Divine Skills & RC board deployment."""

    def execute_main_phase(self, p: PlayerState):
        """Bounded Main Phase action loop (MAX_MAIN_ACTIONS = 12)."""
        self.game.phase = "MAIN"
        p.nexloto_searched_this_turn = False
        if p.vg_grade() >= 3 and p.order_limit_this_turn < 1:
            p.order_limit_this_turn = 1
        self.execute_prison_bailout(p)
        steps = (self._m_rd_prep, self._m_vox, self._m_phan, self._m_div, self._main_raindalt_order, self._m_exl, self._m_stk, self._main_normal_calls)
        for _ in range(MAX_MAIN_ACTIONS):
            if self.game.check_timing() or not any(fn(p) for fn in steps):
                break

    def _m_rc(self, p: PlayerState, c: CardInstance, s: str, ab: bool = True, src: str = "") -> bool:
        if not ab:
            p.hand.remove(c)
        u = self.game.place_unit_on_rc(p, c, s, called_by_ability=ab, source_card=src or c.name)
        self.resolve_on_place_rc(p, u, from_hand=not ab)
        return True

    def _m_rd_prep(self, p: PlayerState) -> bool:
        g, drop, dmg_z = self.game, p.drop, p.damage
        if not p.has_erosion_fantome_cage and (rd := _pick(drop, lambda c: _RD in c.name)):
            drop.remove(rd[0])
            p.bind.append(rd[0])
            p.order_zone.append("泡沫結界・幻影侵蝕")
            return _act(g, p, rd[0].name)
        need = (not p.has_erosion_fantome_cage) or (p.orders_played_this_turn < p.order_limit_this_turn)
        if p.vg_grade() >= 3 and len(p.deck) > 4 and need and not any(_RD in c.name for c in drop):
            if hits := [d for d in dmg_z if d["face_up"] and _RD in d["card"].name]:
                dmg_z.remove(hits[0])
                drop.append(hits[0]["card"])
                dmg_z.append({"card": p.deck.pop(0), "face_up": True})
                return _act(g, p, hits[0]["card"].name)
        return False

    def _m_vox(self, p: PlayerState) -> bool:
        g = self.game
        if not _ord_ok(p, _VOX, 2, "voxtol_used") or len(p.deck) < 12 or len(p.hand) > 8:
            return False
        p.vc.used_1_per_turn["voxtol_used"] = True
        _act(g, p, _VOX)
        g.draw_cards(p, 1, reason="Voxtol", source_card=_VOX)
        if disc := self.choose_discard_card(p):
            g.discard_from_hand(p, disc, reason="Voxtol Discard")
            if "エィネルク" in disc.name:
                _act(g, p, disc.name)
                self._ride_resolve_einelk_skill(p, source_name=disc.name)
        return True

    def _m_phan(self, p: PlayerState) -> bool:
        g, vc, cm_m = self.game, p.vc, p.crimson_moon_markers
        if not vc or not p.vg_has_name(_ZM) or vc.used_1_per_turn.get("phantom_skill") or p.energy < 3:
            return False
        cm = _pick(p.bind, lambda c: "赫月" in c.name or "Crimson Moon" in c.name)
        unm = [s for s in _F if s not in cm_m] or ([s for s in _BM if s not in cm_m] if len(p.deck) >= 12 else [])
        if not cm or not unm or not g.pay_eb(p, 3):
            return False
        p.bind.remove(cm[0])
        cm_m.add(unm[0])
        vc.used_1_per_turn["phantom_skill"] = True
        vc.power_turn += 5000
        opp = g.opponent_of(p)
        if opp and opp.vg_grade() >= 3 and len(p.deck) >= 8:
            vc.drive_turn += 1
        return _act(g, p, vc.card.name)

    def _m_div(self, p: PlayerState) -> bool:
        vc, drop, rc = p.vc, p.drop, p.rc
        if not vc or p.divine_skill_used_game or not p.vg_has_name(_ZM) or not drop:
            return False
        vg_s = _pick(p.soul, lambda c: _ZM in c.name)
        dist = {c.name: c for c in _pick(drop, lambda c: c.base_grade >= 3 and _mir(c.name))}
        if not vg_s or not dist or not (len(dist) >= 2 or (not rc.get("FL") and not rc.get("FR"))):
            return False
        if not self._m_slot(p, next(iter(dist.values()))):
            return False
        p.soul.remove(vg_s[0])
        drop.append(vg_s[0])
        p.divine_skill_used_game = True
        _act(self.game, p, vc.card.name)
        for co in list(dist.values())[:5]:
            if not (s := self._m_slot(p, co)):
                break
            drop.remove(co)
            self._m_rc(p, co, s, True, vc.card.name)
        return True

    def _main_raindalt_order(self, p: PlayerState) -> bool:
        g, deck, drop = self.game, p.deck, p.drop
        if not p.vc or p.vg_grade() < 3 or not p.vg_has_name(_ZM) or p.orders_played_this_turn >= p.order_limit_this_turn or getattr(p, "only_persona_shield_order", False) or len(deck) < 8:
            return False
        ords = _pick(drop, lambda c: _RD in c.name) + _pick(p.hand, lambda c: _RD in c.name)
        excl = [_ZM] if not p.divine_skill_used_game else []
        mirs = _pick(deck, lambda c: c.base_grade == 3 and _mir(c.name))
        if not ords or not mirs or not any(not any(e in c.name for e in excl) for c in p.soul) or not (p.rg_count < 4 or len(deck) >= 12):
            return False
        if not (s := self._m_slot(p, mirs[0])) or not g.pay_sb(p, 1, exclude_names=excl or None):
            return False
        oc = ords[0]
        (drop if oc in drop else p.hand).remove(oc)
        p.bind.append(oc)
        p.orders_played_this_turn += 1
        g.record_stat(p, oc.name, "played_as_order", 1)
        _act(g, p, oc.name)
        deck.remove(mirs[0])
        g.rng.shuffle(deck)
        return self._m_rc(p, mirs[0], s, True, oc.name)

    def _m_exl(self, p: PlayerState) -> bool:
        if not _ord_ok(p, _EXL, 3, "exlunas_used") or not (pool := _pick(p.drop, lambda c: _norm(c) and c.base_grade <= p.vg_grade())):
            return False
        best = min(pool, key=lambda c: (0 if (c.base_grade == 3 and _mir(c.name)) else (1 if "フォンタイン" in c.name else 2), *_key(c)))
        if not (s := self._m_slot(p, best)):
            return False
        p.vc.used_1_per_turn["exlunas_used"] = True
        _act(self.game, p, _EXL)
        p.drop.remove(best)
        return self._m_rc(p, best, s, True, _EXL)

    def _m_stk(self, p: PlayerState) -> bool:
        if not _ord_ok(p, _STK, 1, "stalking_used"):
            return False
        p.vc.used_1_per_turn["stalking_used"] = True
        fu = [p.rc[s] for s in _F if p.rc.get(s) and not p.rc[s].rested]
        st = [u for u in fu if u.circle in p.crimson_moon_markers] or fu
        (st[0] if st else p.vc).power_turn += 5000
        return _act(self.game, p, _STK)

    def _main_normal_calls(self, p: PlayerState) -> bool:
        vg_g, rc, hand = p.vg_grade(), p.rc, p.hand
        if vg_g < 1:
            return False
        open_f = [s for s in _F if not rc.get(s)]
        if vg_g <= 2:
            if vg_g == 2 and len(open_f) == 2 and (g2s := _pick(hand, lambda c: _norm(c) and c.base_grade == 2)):
                return self._m_rc(p, g2s[0], open_f[0], False)
            return self._main_call_back_booster(p, 1)
        hold_z = sum(1 for x in hand if _ZM in x.name) <= 1 and not p.persona_ride_active
        avail = [c for c in hand if _norm(c) and c.base_grade <= vg_g and not (hold_z and _ZM in c.name)]
        g3s = sorted([c for c in avail if c.base_grade == 3 and (_mir(c.name) or _ZM in c.name)], key=lambda c: (0 if _mir(c.name) else 1, *_key(c)))
        if open_f and (pick := g3s or _pick(avail, lambda _: True)):
            return self._m_rc(p, pick[0], open_f[0], False)
        if self._main_call_back_booster(p, vg_g, no_zm=True):
            return True
        if (mirs := [c for c in g3s if _mir(c.name)]) and p.face_up_damage_count >= 1 and p.vg_has_name(_ZM):
            if ov := [s for s in _F if s in p.crimson_moon_markers and rc.get(s) and rc[s].card.base_grade < 3]:
                return self._m_rc(p, mirs[0], ov[0], False)
        return False

    def _main_call_back_booster(self, p: PlayerState, max_grade: int, no_zm: bool = False) -> bool:
        if not (open_b := [s for s in _B if not p.rc.get(s)]):
            return False
        cs = sorted([c for c in p.hand if _norm(c) and c.base_grade <= max_grade and not (no_zm and _ZM in c.name) and (c.base_grade <= 1 or _mir(c.name) or "フォンタイン" in c.name)], key=lambda c: (0 if "ネクスロト" in c.name else (1 if "フォンタイン" in c.name else 2), *_key(c)))
        return self._m_rc(p, cs[0], open_b[0], False) if cs else False

    def _m_slot(self, p: PlayerState, c: CardInstance) -> Optional[str]:
        rc, cm = p.rc, p.crimson_moon_markers
        if c.base_grade < 3:
            return next((s for s in _B if not rc.get(s)), next((s for s in _B if rc.get(s) and rc[s].rested), None))
        for slots, pred in (
            (_F, lambda s, u: s in cm and not u),
            (_F, lambda s, u: not u),
            (_F, lambda s, u: s in cm and u and u.card.base_grade < 3),
            (_B, lambda s, u: not u),
            (_B, lambda s, u: u and u.card.base_grade < 3),
        ):
            if s := next((s for s in slots if pred(s, rc.get(s))), None):
                return s
        return None
