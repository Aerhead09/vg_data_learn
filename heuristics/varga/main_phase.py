"""Varga Dragres "Tensei": Main Phase, Orders, Varga ACT & On-Place RC Mixin."""

from typing import List, Optional, Tuple
from core.models import CardInstance, PlayerState, UnitState

MAX_MAIN_ACTIONS = 12
_FR, _BK, _ALL = ("FL", "FR"), ("BL", "BC", "BR"), ("FL", "FR", "BL", "BC", "BR")
_ROK_SLOTS = ("BL", "BR", "BC")
_VAR, _ASH, _SHU = "ヴァルガ", "燼華のドラグリッター シュウラ", "シュウラ"
_BEL, _ROK, _DIN = "ベリジェアクロ", "ロクセイ", "ディノフェスト"
_FUG, _GOJ, _REG = "ボルダーアクス", "ゴジョー", "煌結晶"


def _open(p: PlayerState, slots: Tuple[str, ...]) -> List[str]:
    return [s for s in slots if p.rc.get(s) is None]


def _key(ranks: Tuple[Tuple[str, int], ...], default: int = 60):
    def _fn(c: CardInstance):
        sc = next((v for pat, v in ranks if pat in c.name), default)
        return (-sc, -c.base_power, -c.base_grade, c.name, c.uid)
    return _fn


_REG_KEY = _key(((_VAR, 100), (_ASH, 95), (_SHU, 90), (_BEL, 80), (_ROK, 75), (_DIN, 75)), 50)
_G2_KEY = _key(((_SHU, 95), (_BEL, 88)), 70)
_G1_KEY = _key(((_DIN, 95), (_ROK, 90)), 70)
_FC_KEY = _key(((_ASH, 98), (_SHU, 95), (_FUG, 82), (_BEL, 75)), 60)
_BC_KEY = _key(((_DIN, 92), (_BEL, 88), (_ROK, 82), (_GOJ, 75)), 70)


class MainPhaseMixin:
    """Handles Fire Regalis, Varga Tensei [ACT], RC calls, and On-Place RC abilities."""

    def _main_rc(self, p: PlayerState, c: CardInstance, slot: str, ab: bool = False, vg: bool = False, src: str = ""):
        u = self.game.place_unit_on_rc(p, c, slot, called_by_ability=ab, called_by_vg=vg, source_card=src or c.name)
        self.on_place_rc_deck(p, u, from_hand=not ab)
        return u

    def on_place_rc_deck(self, p: PlayerState, unit: UnitState, from_hand: bool):
        """Resolves Rokusei intercept-lock and Gojo optional Draw 1 / Discard 1 on RC placement."""
        g, c = self.game, unit.card
        if _ROK in c.name and p.vg_grade() >= 3 and p.vg_has_name(_VAR):
            g.opponent_of(p).cannot_intercept_this_turn = True
            g.record_stat(p, c.name, "skill_activations", 1)
            g.log(f"  🥋 [Rokusei On-Place ({unit.circle})]: Opponent CANNOT INTERCEPT this turn!")

        if _GOJ in c.name and len(p.deck) >= 2:
            g.record_stat(p, c.name, "skill_activations", 1)
            g.draw_cards(p, 1, reason="Gojo On-Place [AUTO]", source_card=c.name)
            disc = self.choose_discard_card(p, for_stride=False, is_guard_step=False)
            if disc is not None:
                g.discard_from_hand(p, disc, reason="Gojo Hand Filter")

    def execute_main_phase(self, p: PlayerState):
        """Bounded Main Phase action loop (MAX_MAIN_ACTIONS = 12)."""
        self.game.phase = "MAIN"
        p.varga_attacks_this_turn = 0
        p.varga_auto_used_turn = False
        p.varga_auto_restand_armed = False
        p.protected_bounce_target = None
        p.opp_rgs_retired_this_turn = 0

        self.execute_prison_bailout(p)
        for _ in range(MAX_MAIN_ACTIONS):
            if self.game.check_timing() or not any((
                self._main_regalis(p),
                self._main_varga_act(p),
                self._main_call_front(p),
                self._main_call_rokusei(p),
                self._main_call_back(p),
            )):
                break

    def _main_regalis(self, p: PlayerState) -> bool:
        """Plays Fire Regalis from Drop or Hand respecting CR 9.9.2.3 Order Limit."""
        can_ord = p.orders_played_this_turn < p.order_limit_this_turn and not getattr(p, "only_persona_shield_order", False)
        if p.vg_grade() < 3 or getattr(p, "regalis_piece_used_game", False) or not can_ord or not p.deck:
            return False

        is_reg = lambda c: _REG in c.name or "Fire Regalis" in c.name
        drop_r = sorted([c for c in p.drop if is_reg(c)], key=lambda c: (c.name, c.uid))
        hand_r = sorted([c for c in p.hand if is_reg(c)], key=lambda c: (c.name, c.uid))
        reg: Optional[CardInstance] = None
        if drop_r:
            reg = drop_r[0]; p.drop.remove(reg)
        elif hand_r:
            reg = hand_r[0]; p.hand.remove(reg)
        else:
            return False

        g = self.game
        p.bind.append(reg)
        p.orders_played_this_turn += 1
        p.regalis_piece_used_game = True
        g.record_stat(p, reg.name, "played_as_order", 1)
        g.record_stat(p, reg.name, "skill_activations", 1)

        wanted = sorted(
            [
                c for c in p.deck[:5]
                if c.is_unit and c.base_grade <= p.vg_grade()
                and (_VAR in c.name or _SHU in c.name or c.is_sentinel or not c.is_trigger)
            ],
            key=lambda c: (-85 if c.is_sentinel else _REG_KEY(c)[0], -c.base_power, -c.base_grade, c.name, c.uid),
        )
        if wanted:
            best = wanted[0]
            p.deck.remove(best)
            p.hand.append(best)
            p.drawn_set_this_game.add(best.name)
            g.record_stat(p, best.name, "total_drawn", 1)
            g.rng.shuffle(p.deck)
            g.log(f"  ✨ [Fire Regalis]: Bound -> Added '{best.name}' from top 5 to hand!")
        else:
            g.rng.shuffle(p.deck)
            g.draw_cards(p, 1, reason="Fire Regalis Default Draw", source_card=reg.name)
        return True

    def _main_varga_act(self, p: PlayerState) -> bool:
        """Varga Tensei [ACT](VC)[1/Turn]: Only binds Varga if valid revive targets & slots exist."""
        if p.vc is None or p.vg_grade() < 3 or not p.vg_has_name(_VAR) or getattr(p, "varga_act_used_turn", False):
            return False

        dmg = len(p.damage)
        if dmg < 1:
            return False

        valid = [c for c in p.drop if c.is_unit and not c.is_sentinel and not c.is_trigger]
        g2s = sorted([c for c in valid if c.base_grade == 2], key=_G2_KEY)
        g1s = sorted([c for c in valid if c.base_grade == 1], key=_G1_KEY)

        chosen: List[CardInstance] = []
        if g2s and dmg >= 2:
            chosen.append(g2s[0])
            if g1s and dmg >= 3:
                chosen.append(g1s[0])
        elif g1s and dmg >= 1:
            chosen.append(g1s[0])
        if not chosen:
            return False

        planned: List[Tuple[CardInstance, str]] = []
        taken: List[str] = []
        for rc in chosen:
            pref = (_FR + _BK) if rc.base_grade >= 2 else (_BK + _FR)
            slot = next((s for s in pref if s not in taken and p.rc.get(s) is None), None)
            if slot is None:
                slot = next((s for s in pref if s not in taken and p.rc.get(s) is not None and p.rc[s].rested), None)
            if slot is not None:
                planned.append((rc, slot))
                taken.append(slot)
        if not planned:
            return False

        v_soul = sorted([c for c in p.soul if _VAR in c.name], key=lambda c: (c.name, c.uid))
        v_hand = sorted([c for c in p.hand if _VAR in c.name], key=lambda c: (c.name, c.uid))
        cost: Optional[CardInstance] = None
        if v_soul:
            cost = v_soul[0]; p.soul.remove(cost)
        elif len(v_hand) >= 2 or (v_hand and (p.persona_ride_active or len(planned) >= 2)):
            cost = v_hand[0]; p.hand.remove(cost)
        else:
            return False

        p.bind.append(cost)
        p.varga_act_used_turn = True
        self.game.record_stat(p, p.vc.card.name, "skill_activations", 1)
        for rc, slot in planned:
            if rc in p.drop:
                p.drop.remove(rc)
                self._main_rc(p, rc, slot, ab=True, vg=True, src=p.vc.card.name)
                self.game.log(f"  👑 [Varga Tensei ACT]: Revived '{rc.name}' from Drop to {slot}!")
        return True

    def _main_call_front(self, p: PlayerState) -> bool:
        """Calls a Grade <= VG non-sentinel front-row attacker from hand to an open front slot."""
        of = _open(p, _FR)
        if not of:
            return False
        g3_v = (p.vg_grade() >= 3 and p.vg_has_name(_VAR))
        cands = sorted(
            [
                c for c in p.hand
                if c.is_unit and c.base_grade == 2 and c.base_grade <= p.vg_grade()
                and not c.is_sentinel and not c.is_trigger and not (g3_v and _BEL in c.name)
            ],
            key=_FC_KEY,
        )
        if not cands:
            return False
        p.hand.remove(cands[0])
        self._main_rc(p, cands[0], of[0], ab=False)
        return True

    def _main_call_rokusei(self, p: PlayerState) -> bool:
        """Calls Rokusei to back row (BL/BR first, then BC) when VG is G3+ Varga."""
        if p.vg_grade() < 3 or not p.vg_has_name(_VAR) or getattr(self.game.opponent_of(p), "cannot_intercept_this_turn", False):
            return False
        ob = _open(p, _ROK_SLOTS)
        roks = sorted([c for c in p.hand if _ROK in c.name and c.base_grade <= p.vg_grade() and not c.is_sentinel], key=lambda c: (c.name, c.uid))
        if not (ob and roks):
            return False
        p.hand.remove(roks[0])
        self._main_rc(p, roks[0], ob[0], ab=False)
        return True

    def _main_call_back(self, p: PlayerState) -> bool:
        """Calls G1 boosters or G3+ Belligeacro from hand to open back-row circles (BL, BC, BR)."""
        ob = _open(p, _BK)
        if not ob:
            return False
        g3_v = (p.vg_grade() >= 3 and p.vg_has_name(_VAR))
        cands = sorted(
            [
                c for c in p.hand
                if c.is_unit and not c.is_sentinel and not c.is_trigger and c.base_grade <= p.vg_grade()
                and (c.base_grade == 1 or (g3_v and _BEL in c.name))
            ],
            key=_BC_KEY,
        )
        if not cands:
            return False
        p.hand.remove(cands[0])
        self._main_rc(p, cands[0], ob[0], ab=False)
        return True
