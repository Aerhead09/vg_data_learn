"""Bavsargra Aksayya (1B1KJY + New Trickmoon) - Main Phase Orders, ACTs & Deployment."""

from typing import Optional
from core.models import PlayerState, CardInstance, UnitState
from heuristics.bavsargra.mulligan_and_discard import (
    _BAV, _SEALED, _YYUG, _APAL, _KAAN, _CINDI, _VAIR,
    _DYAAVA, _BOW, _SUR, _REG, _MIG, _FR, _BK, _ALL,
    _is_arms, _is_any_tm, _is_new_tm, _srt,
)
from heuristics.bavsargra.arms_helpers import (
    arm_prio,
    open_slot,
    arm_card,
    perform_overdress_vairlord,
)
from heuristics.bavsargra.rc_helpers import (
    resolve_on_place_rc,
    play_fire_regalis,
)

MAX_MAIN_ACTIONS = 12


class MainPhaseMixin:
    """Main phase Orders, Aksayya ACTs, Support ACTs, on-place RC abilities & board deployment."""

    def _main_open_slot(self, p: PlayerState, pref: tuple) -> Optional[str]:
        return open_slot(p, pref)

    def _main_can_order(self, p: PlayerState) -> bool:
        return (
            p.orders_played_this_turn < p.order_limit_this_turn
            and not getattr(p, "only_persona_shield_order", False)
        )

    def _main_arm_card(self, p: PlayerState, arm: CardInstance, source_card: str = "") -> None:
        arm_card(self, p, arm, source_card=source_card)

    def on_place_rc_deck(self, p: PlayerState, unit: UnitState, from_hand: bool = False):
        resolve_on_place_rc(self, p, unit, from_hand=from_hand)

    def _main_regalis(self, p: PlayerState) -> bool:
        return play_fire_regalis(self, p)

    def _main_aksayya_arm_act(self, p: PlayerState) -> bool:
        if not (p.vc and p.vc.card.base_grade >= 3 and _BAV in p.vc.card.name) or p.vc.used_1_per_turn.get("aksayya_arm_act"):
            return False
        da, sf = _srt([c for c in p.drop if _is_arms(c)], lambda c: arm_prio(c, p)), self._mull_pick_soul_fodder(p)
        if not da or sf is None or (p.armed_count >= 2 and p.dyaava_front_buff_turn and _BOW not in da[0].name):
            return False
        p.vc.used_1_per_turn["aksayya_arm_act"] = True
        p.hand.remove(sf); p.soul.append(sf); p.drop.remove(da[0])
        self.game.record_stat(p, p.vc.card.name, "skill_activations", 1)
        arm_card(self, p, da[0], source_card=p.vc.card.name)
        return True

    def _main_play_arms(self, p: PlayerState) -> bool:
        g = self.game
        if p.vg_grade() < 3 or not p.vg_has_name(_BAV) or not self._main_can_order(p):
            return False
        # Let Yyugmashad discard hand Arms -> Draw 2 & let Aksayya ACT arm it from Drop for 0 CB!
        if (
            p.vc and not p.vc.used_1_per_turn.get("aksayya_arm_act")
            and p.energy >= 3 and len(p.deck) >= 2 and open_slot(p, _FR) is not None
            and any(_YYUG in c.name for c in p.hand) and not any(_is_arms(c) for c in p.drop)
        ):
            return False
        yy_cb = sum(1 for fs in _FR if (u := p.rc.get(fs)) and _YYUG in u.card.name) if g.opponent_of(p).vg_grade() >= 3 else 0
        for arm in _srt([c for c in p.hand if _is_arms(c)], lambda c: arm_prio(c, p)):
            if p.armed_count >= 2:
                if _DYAAVA in arm.name and (p.dyaava_front_buff_turn or (p.armed_right and _DYAAVA in p.armed_right.name and p.face_up_damage_count <= yy_cb)):
                    continue
                if _BOW in arm.name and p.face_up_damage_count <= max(1, yy_cb):
                    continue
            if (_DYAAVA in arm.name or _BOW in arm.name) and not (g.can_pay_cb(p, 1) and g.pay_cb(p, 1, source_card=arm.name)):
                continue
            p.hand.remove(arm); p.orders_played_this_turn += 1
            g.record_stat(p, arm.name, "played_as_order", 1)
            arm_card(self, p, arm, source_card=arm.name)
            return True
        return False

    def _main_support_acts(self, p: PlayerState) -> bool:
        if p.vg_grade() < 3 or not p.vg_has_name(_BAV):
            return False
        if cs := [s for s in _ALL if (u := p.rc.get(s)) and _CINDI in u.card.name]:
            has_tm = any(u and _is_any_tm(u.card) for u in p.rc.values())
            rec = _srt([c for c in p.drop if _is_arms(c) or _VAIR in c.name], lambda c: 0 if (_VAIR in c.name and has_tm) else (1 if _DYAAVA in c.name else (2 if _BOW in c.name else 3)))
            if rec and (len(p.soul) < 2 or has_tm or p.armed_count < 2 or any(_YYUG in x.name for x in p.hand)):
                u, p.rc[cs[0]] = p.rc[cs[0]], None
                p.soul.append(u.card); p.drop.remove(rec[0]); p.hand.append(rec[0])
                self.game.record_stat(p, u.card.name, "skill_activations", 1)
                return True
        tm_s = [s for s in ("BC", "BL", "BR", "FL", "FR") if (u := p.rc.get(s)) and _is_any_tm(u.card)]
        if tm_s and (vh := _srt([c for c in p.hand if _VAIR in c.name])):
            p.hand.remove(vh[0]); perform_overdress_vairlord(self, p, vh[0], tm_s[0], vh[0].name)
            return True
        # Kaankshati [ACT](RC)[1/Turn]: CB1 + put VC Arms to Soul -> Draw 1 & +5k when we can re-arm
        can_rearm = (p.vc and not p.vc.used_1_per_turn.get("aksayya_arm_act") and any(_is_arms(c) for c in p.drop)) or (self._main_can_order(p) and any(_is_arms(c) for c in p.hand))
        if can_rearm and p.armed_count >= 1 and self.game.can_pay_cb(p, 2) and p.deck:
            for ks in _FR:
                if (u := p.rc.get(ks)) and _KAAN in u.card.name and not u.used_1_per_turn.get("kaan_act"):
                    if self.game.pay_cb(p, 1, source_card=u.card.name):
                        u.used_1_per_turn["kaan_act"] = True
                        sac = p.armed_right if (p.armed_right and _SUR in p.armed_right.name) else (p.armed_right or p.armed_left)
                        if sac is p.armed_right:
                            p.armed_right = None
                        else:
                            p.armed_left = None
                        p.soul.append(sac)
                        self.game.draw_cards(p, 1, reason="Kaankshati ACT", source_card=u.card.name)
                        u.power_turn += 5000
                        self.game.record_stat(p, u.card.name, "skill_activations", 1)
                        return True
        return False

    def _main_aksayya_wipe(self, p: PlayerState) -> bool:
        g = self.game
        if not (p.vc and p.vc.card.base_grade >= 3 and _BAV in p.vc.card.name) or p.vc.used_1_per_turn.get("aksayya_wipe"):
            return False
        if p.armed_count < 2 or len(p.soul) < 2 or not g.pay_sb(p, 2):
            return False
        p.vc.used_1_per_turn["aksayya_wipe"] = True
        g.record_stat(p, p.vc.card.name, "skill_activations", 1)
        opp, retired = g.opponent_of(p), 0
        for fs in _FR:
            if (ou := opp.rc.get(fs)) is not None:
                g.flush_original_dress(opp, ou); opp.rc[fs] = None
                if "Token" not in ou.card.card_type:
                    opp.drop.append(ou.card)
                retired += 1
        p.vc.crit_turn += 1
        if retired > 0:
            p.opp_rg_retired_this_turn = True
        elif p.deck:
            g.draw_cards(p, 1, reason="Aksayya Wipe ACT", source_card=p.vc.card.name)
        return True

    def _main_deploy(self, p: PlayerState) -> bool:
        g, vg = self.game, p.vg_grade()
        if g.turn == 1 and p.key == "p1":
            return False
        prio_p = (_YYUG, _APAL, _KAAN, _MIG, _CINDI)
        cands = _srt([c for c in p.hand if c.is_unit and not c.is_sentinel and not c.is_trigger and c.base_grade <= vg and _BAV not in c.name],
                     lambda c: next((i for i, k in enumerate(prio_p) if k in c.name), 5 if _is_any_tm(c) else 6))
        for c in cands:
            if (vg < 3 and len(p.hand) <= 4 and _APAL not in c.name) or (_is_any_tm(c) and vg < 3 and not any(_VAIR in x.name for x in p.hand)):
                continue
            if _VAIR in c.name and any(_is_any_tm(x) for x in p.drop + p.hand + p.deck):
                continue
            if _MIG in c.name and not getattr(p, "unique_skill_used_game", False) and p.energy < 3 and len(p.hand) > 2:
                continue
            pref = _FR if c.base_grade >= 2 else (("BC", "BL", "BR") if _is_any_tm(c) else ("BL", "BR", "BC"))
            if (sl := open_slot(p, pref)) is None:
                continue
            p.hand.remove(c)
            self.on_place_rc_deck(p, g.place_unit_on_rc(p, c, sl, source_card=c.name), from_hand=True)
            return True
        return False

    def execute_main_phase(self, p: PlayerState):
        self.execute_prison_bailout(p)
        for _ in range(MAX_MAIN_ACTIONS):
            if self.game.check_timing() or not (
                self._main_regalis(p) or self._main_aksayya_arm_act(p) or self._main_play_arms(p)
                or self._main_support_acts(p) or self._main_aksayya_wipe(p) or self._main_deploy(p)
            ):
                break
