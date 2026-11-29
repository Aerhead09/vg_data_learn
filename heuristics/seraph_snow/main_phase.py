"""Seraph Snow: Main Phase Deployment, Orders, ACT Skills & On-Place Mixin."""

from typing import List, Optional, Tuple
from core.models import CardInstance, PlayerState, UnitState

MAX_MAIN_ACTIONS = 12
_F, _B, _ALL = ("FL", "FR"), ("BL", "BC", "BR"), ("FL", "FR", "BL", "BC", "BR")
_PUR, _UPG, _CLR = "ピュアライト", "アップグレーダー", "セラス・クリアライト"
_LAI, _CIT, _EXO = "フロウレス・ライラ", "コーナー・シトラス", "ヴェイルメール"
_VAL, _ROY, _AQU = "ヴァルトロッサ", "リーフル・ロイヤー", "ペネトレイト・アクアス"
_RANKS = ((_CLR, 100), (_LAI, 95), (_CIT, 90), (_EXO, 85), ("テイザー", 80), (_AQU, 75), (_VAL, 70), (_ROY, 90), ("ミューナ", 85))


def _norm(c: CardInstance) -> bool:
    return c.is_unit and not c.is_sentinel and not c.is_trigger


def _ckey(c: CardInstance):
    return (-next((v for p, v in _RANKS if p in c.name), 50), -c.base_power, -c.base_grade, c.name, c.uid)


class MainPhaseMixin:
    """Handles Regalis Piece, Clearlight/Lifful ACTs, RC Deployment & On-Place AUTOs."""

    def _main_slot(self, p: PlayerState, c: CardInstance) -> Optional[str]:
        return next((s for s in ((_B + _F) if c.base_grade <= 1 else (_F + _B)) if p.rc.get(s) is None), None)

    def _main_rc(self, p: PlayerState, c: CardInstance, slot: str, ab: bool, src: str) -> UnitState:
        u = self.game.place_unit_on_rc(p, c, slot=slot, called_by_ability=ab, source_card=src)
        self.on_place_rc_deck(p, u, from_hand=not ab)
        return u

    def _main_add(self, p: PlayerState, c: CardInstance, src: str):
        p.deck.remove(c)
        p.hand.append(c)
        p.drawn_set_this_game.add(c.name)
        self.game.record_stat(p, c.name, "total_drawn", 1)
        self.game.record_stat(p, src, "cards_drawn_by_skill", 1)

    def _main_draw(self, p: PlayerState, src: str, reason: str):
        self.game.draw_cards(p, 1, reason=reason, source_card=src)
        self.game.record_stat(p, src, "skill_activations", 1)

    def on_place_rc_deck(self, p: PlayerState, unit: UnitState, from_hand: bool):
        """Resolves Laila, Citrus, Aquas, Exordia, and Valtrossa & Reiel On-Place RC AUTOs."""
        g, opp, c = self.game, self.game.opponent_of(p), unit.card
        nm = c.name

        if _LAI in nm:
            self._ride_imprison_from_opp_drop(p, opp, 1)
            if p.prison_count >= 2 and g.can_pay_cb(p, 1) and p.deck and g.pay_cb(p, 1, nm):
                self._main_draw(p, nm, "Flawless Laila On-Place")
        elif from_hand and _CIT in nm:
            if self._ride_imprison_from_opp_drop(p, opp, 1) > 0 and p.energy >= 3 and p.deck and g.pay_eb(p, 3):
                self._main_draw(p, nm, "Corner Citrus On-Place")
        elif _AQU in nm:
            if opp is not None and opp.drop and p.soul and g.pay_sb(p, 1, exclude_names=["セラス", "Seraph"]):
                self._ride_imprison_from_opp_drop(p, opp, 1)
                if p.prison_count >= 3:
                    unit.power_turn += 5000
                g.record_stat(p, nm, "skill_activations", 1)
        elif g.phase != "BATTLE" and (_EXO in nm or "Exordia" in nm):
            unit.power_turn += 5000
            if p.energy >= 3 and p.has_prison and p.deck and g.pay_eb(p, 3):
                if top5 := p.deck[:5]:
                    pats = (_PUR, _UPG, "メルティング")
                    best = min(top5, key=lambda x: (next((i for i, pt in enumerate(pats) if pt in x.name), 3 if x.is_sentinel else (4 if x.base_grade == 2 else 5)), -x.base_power, x.name, x.uid))
                    self._main_add(p, best, nm)
                    g.record_stat(p, nm, "skill_activations", 1)
                g.rng.shuffle(p.deck)
        elif from_hand and g.phase != "BATTLE" and (_VAL in nm or "Valtrossa" in nm):
            fodders = sorted([d for d in p.drop if (d.is_unit or d.is_order) and not d.is_sentinel], key=lambda x: (0 if x.is_trigger else 1, x.base_grade, x.base_power, x.name, x.uid))
            if fodders and g.can_pay_cb(p, 1) and p.deck:
                p.drop.remove(fodders[0])
                g.move_card_to_deck_bottom(p, fodders[0])
                if g.pay_cb(p, 1, source_card=nm):
                    top5 = p.deck[:5]
                    ords = sorted([x for x in top5 if x.is_order], key=lambda x: (x.name, x.uid))
                    units = sorted([x for x in top5 if _norm(x) and x.base_grade <= p.vg_grade()], key=_ckey)
                    if ords:
                        self._main_add(p, ords[0], nm)
                        g.record_stat(p, nm, "skill_activations", 1)
                        g.rng.shuffle(p.deck)
                    elif units and (slot := self._main_slot(p, units[0])) is not None:
                        p.deck.remove(units[0])
                        g.rng.shuffle(p.deck)
                        g.record_stat(p, nm, "skill_activations", 1)
                        self._main_rc(p, units[0], slot, True, nm)
                    else:
                        g.rng.shuffle(p.deck)

    def execute_main_phase(self, p: PlayerState):
        """Bounded Main Phase action loop (MAX_MAIN_ACTIONS = 12)."""
        self._ride_ensure_prison(p)
        p.upgrader_used_this_turn = False
        p.exordia_rest_order_used_turn = False
        self.execute_prison_bailout(p)
        skip_up = p.vg_grade() >= 3 and not getattr(p, "ridden_this_turn", False)
        for _ in range(MAX_MAIN_ACTIONS):
            if self.game.check_timing() or not any((
                self._main_regalis(p),
                self._ride_superior_upgrader(p),
                self._main_clearlight(p),
                self._main_royer(p),
                self._main_call(p, _F, (2, 3)),
                self._main_call(p, _B, (1,), skip_up=skip_up),
            )):
                break

    def _main_regalis(self, p: PlayerState) -> bool:
        if getattr(p, "regalis_piece_used_game", False) or p.vg_grade() < 3 or p.orders_played_this_turn >= p.order_limit_this_turn or getattr(p, "only_persona_shield_order", False):
            return False
        regs = sorted([c for c in p.hand if "純黒の影" in c.name], key=lambda c: (c.name, c.uid))
        open_s = [s for s in _ALL if p.rc.get(s) is None]
        if not regs or not open_s:
            return False
        vg_g = p.vg_grade()
        can_sup = not getattr(p, "ridden_this_turn", False) and self._ride_has_purelight_available(p)
        rev = sorted([c for c in p.drop if _norm(c) and c.base_grade <= vg_g], key=lambda c: (-100 if (can_sup and _UPG in c.name) else 0, _ckey(c)))
        if not rev:
            return False
        chosen: List[CardInstance] = []
        if len(open_s) >= 2:
            for i, c1 in enumerate(rev):
                if c2 := next((x for x in rev[i + 1:] if x.name != c1.name and (c1.base_grade + x.base_grade) <= vg_g), None):
                    chosen = [c1, c2]
                    break
        if not chosen:
            chosen = [rev[0]]

        reg = regs[0]
        p.hand.remove(reg)
        p.drop.append(reg)
        p.regalis_piece_used_game = True
        p.orders_played_this_turn += 1
        self.game.record_stat(p, reg.name, "played_as_order", 1)
        self.game.record_stat(p, reg.name, "skill_activations", 1)
        for c in chosen:
            if (slot := self._main_slot(p, c)) is None:
                break
            p.drop.remove(c)
            self._main_rc(p, c, slot, True, reg.name)
        return True

    def _main_clearlight(self, p: PlayerState) -> bool:
        opp = self.game.opponent_of(p)
        if not p.soul or opp is None:
            return False
        opp_rgs = [s for s in _ALL if opp.rc.get(s) is not None]
        if not opp_rgs and not opp.drop:
            return False
        tgt = next((u for u in ([p.vc] + [p.rc.get(s) for s in _ALL]) if u is not None and (_CLR in u.card.name or "Clearlight" in u.card.name) and not u.used_1_per_turn.get("clearlight_act", False)), None)
        if tgt is None or not self.game.pay_sb(p, 1, exclude_names=["セラス", "Seraph"]):
            return False
        tgt.used_1_per_turn["clearlight_act"] = True
        self._ride_imprison_from_opp_rc(p, opp, 1) if opp_rgs else self._ride_imprison_from_opp_drop(p, opp, 1)
        self.game.record_stat(p, tgt.card.name, "skill_activations", 1)
        return True

    def _main_royer(self, p: PlayerState) -> bool:
        opp = self.game.opponent_of(p)
        if not getattr(p, "opp_imprisoned_this_turn", False) or not self.game.can_pay_cb(p, 1) or not p.deck or opp is None or not any(opp.rc.get(s) is not None for s in _ALL):
            return False
        roy = next((p.rc[s] for s in (_B + _F) if p.rc.get(s) is not None and (_ROY in p.rc[s].card.name or "Lifful Royer" in p.rc[s].card.name) and not p.rc[s].used_1_per_turn.get("lifful_act", False)), None)
        if roy is None or not self.game.pay_cb(p, 1, source_card=roy.card.name):
            return False
        roy.used_1_per_turn["lifful_act"] = True
        self._ride_imprison_from_opp_rc(p, opp, 1)
        self.game.record_stat(p, roy.card.name, "skill_activations", 1)
        cands = sorted([c for c in p.deck[:5] if _norm(c) and c.base_grade <= p.vg_grade()], key=_ckey)
        if cands and (slot := self._main_slot(p, cands[0])) is not None:
            p.deck.remove(cands[0])
            self.game.rng.shuffle(p.deck)
            self._main_rc(p, cands[0], slot, True, roy.card.name)
        else:
            self.game.rng.shuffle(p.deck)
        return True

    def _main_call(self, p: PlayerState, slots: Tuple[str, ...], grades: Tuple[int, ...], skip_up: bool = False) -> bool:
        vg_g = p.vg_grade()
        open_s = [s for s in slots if p.rc.get(s) is None]
        if not open_s or vg_g < min(grades):
            return False
        cands = sorted([c for c in p.hand if _norm(c) and c.base_grade in grades and c.base_grade <= vg_g and not (skip_up and (_UPG in c.name or "Upgrader" in c.name))], key=_ckey)
        if not cands:
            return False
        p.hand.remove(cands[0])
        self._main_rc(p, cands[0], open_s[0], False, cands[0].name)
        return True
