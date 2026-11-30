"""Nirvana Bagarvan (266KX6) - Battle Phase Sequencing & On-Attack AUTOs."""

from typing import Optional
from core.models import PlayerState, UnitState

MAX_ATTACKS_PER_TURN = 6

_NIRV = "ニルヴァーナ"
_ARS = "アルスヴェルリーナ"
_STRA = "ストラヴェルリーナ"
_BAUR = "バウルヴェルリーナ"
_GARNA = "ガルナヴェルリーナ"
_MIR = "ミラズヴェルリーナ"
_APA = "アパラジア"
_ARG = "アルグネアス"
_TS = "トリクスタ"
_VAIR = "ヴェルリーナ"

_FR = ("FL", "FR")
_BK = ("BL", "BC", "BR")
_ALL = ("FL", "FR", "BL", "BC", "BR")
_TAL_PD = (_ARS, _STRA, _BAUR, _GARNA, _MIR, _TS, _APA, _ARG)


class BattlePhaseMixin:
    """Attack sequencing, booster management, and X-overDress on-attack skills."""

    def _battle_est_power(self, p: PlayerState, u: UnitState) -> int:
        pw = self.game.get_unit_power(p, u, is_turn_player=True)
        if self.game.is_x_overdress_active(u):
            if _ARS in u.card.name:
                pw += 1000 * len(getattr(u, "original_dress", []))
            elif _MIR in u.card.name:
                pw += 10000
        return pw

    def pick_next_attacker_slot(self, p: PlayerState) -> Optional[str]:
        if p.battles_this_turn >= MAX_ATTACKS_PER_TURN:
            return None
        opp = self.game.opponent_of(p)
        opp_pow = self.game.get_unit_power(opp, opp.vc, is_turn_player=False) if opp.vc else 10000
        vc_ready = p.vc is not None and not p.vc.rested and not p.vc.cannot_attack
        can_restand = (
            vc_ready and _NIRV in p.vc.card.name and p.vc.card.base_grade >= 3
            and not p.vc.used_1_per_turn.get("nirvana_atk", False) and self.game.can_pay_cb(p, 1)
        )
        xod_fr = [s for s in _FR if (u := p.rc.get(s)) is not None and not u.rested and not u.cannot_attack and self.game.is_x_overdress_active(u)]
        if can_restand and xod_fr:
            xod_fr.sort(key=lambda s: (0 if _MIR in p.rc[s].card.name else (1 if _STRA in p.rc[s].card.name else 2), s))
            return xod_fr[0]
        if vc_ready:
            return "VC"
        ready = []
        for s in _FR:
            u = p.rc.get(s)
            if u is None or u.rested or u.cannot_attack:
                continue
            pw = self._battle_est_power(p, u)
            bu = p.rc.get("BL" if s == "FL" else "BR")
            if bu is not None and not bu.rested and self.game.can_unit_boost(p, bu):
                pw += self.game.get_unit_power(p, bu, is_turn_player=True)
            if pw >= opp_pow or len(opp.damage) >= 5:
                ready.append((s, pw))
        if ready:
            ready.sort(key=lambda x: (-x[1], x[0]))
            return ready[0][0]
        return None

    def get_boost_override(
        self, p: PlayerState, slot: str, attacker_unit: UnitState, back_cand: UnitState
    ) -> Optional[bool]:
        if slot == "VC" or getattr(attacker_unit, "stood_by_ability_this_turn", False):
            return True
        will_restand = (
            p.vc is not None and not p.vc.rested and _NIRV in p.vc.card.name
            and self.game.can_pay_cb(p, 1) and self.game.is_x_overdress_active(attacker_unit)
        )
        booster_restands = (
            any(k in back_cand.card.name for k in _TAL_PD)
            and any((u := p.rc.get(fs)) is not None and _STRA in u.card.name and self.game.is_x_overdress_active(u) for fs in _FR)
            and self.game.can_pay_cb(p, 2) and self.game.opponent_of(p).vg_grade() >= 3
        )
        if will_restand and not booster_restands:
            opp = self.game.opponent_of(p)
            opp_pow = self.game.get_unit_power(opp, opp.vc, is_turn_player=False) if opp.vc else 10000
            if self._battle_est_power(p, attacker_unit) >= opp_pow:
                return False
        return None

    def _battle_stra_stand(self, p: PlayerState, opp: PlayerState, stra: UnitState, already_planned=()) -> None:
        if opp.vg_grade() < 3 or not self.game.can_pay_cb(p, 1):
            return
        standable = [
            u for s in _ALL
            if (u := p.rc.get(s)) is not None and u is not stra and u not in already_planned
            and any(k in u.card.name for k in _TAL_PD) and u.rested and not getattr(u, "cannot_stand", False)
        ]
        can_wipe = len(getattr(stra, "original_dress", [])) >= 5 and any(opp.rc.get(s) is not None for s in _ALL)
        if not standable and not can_wipe:
            return
        if not self.game.pay_cb(p, 1, source_card=stra.card.name):
            return
        self.game.record_stat(p, stra.card.name, "skill_activations", 1)
        for u in standable:
            u.rested = False
            u.stood_by_ability_this_turn = True
        if len(getattr(stra, "original_dress", [])) >= 5:
            opp.crimson_moon_markers.clear()
            for s in _ALL:
                ou = opp.rc.get(s)
                if ou is not None:
                    self.game.flush_original_dress(opp, ou)
                    opp.rc[s] = None
                    if "Token" not in ou.card.card_type:
                        opp.drop.append(ou.card)
            self.game.log("  🔥 [Stravairina 5+ originalDress]: Wiped opp markers & RGs!")

    def on_attack_deck(self, p: PlayerState, opp: PlayerState, attacker: UnitState, booster: Optional[UnitState] = None):
        nm = attacker.card.name
        if attacker.circle == "VC" and _NIRV in nm and attacker.card.base_grade >= 3:
            if not attacker.used_1_per_turn.get("nirvana_atk", False):
                rested = [(s, u) for s in _ALL if (u := p.rc.get(s)) is not None and u.rested and self.game.is_x_overdress_active(u) and not getattr(u, "cannot_stand", False)]
                if rested and self.game.can_pay_cb(p, 1) and self.game.pay_cb(p, 1, source_card=nm):
                    attacker.used_1_per_turn["nirvana_atk"] = True
                    self.game.record_stat(p, nm, "skill_activations", 1)
                    def _stand_prio(item):
                        u = item[1]
                        if _STRA in u.card.name and opp.vg_grade() >= 3 and self.game.can_pay_cb(p, 1):
                            return (0, item[0])
                        if _ARS in u.card.name:
                            return (1, item[0])
                        return (2 if _STRA in u.card.name else 3, item[0])
                    rested.sort(key=_stand_prio)
                    targets = []
                    if p.persona_ride_active:
                        seen = set()
                        for s, u in rested:
                            if u.card.name not in seen:
                                seen.add(u.card.name)
                                targets.append((s, u))
                    else:
                        targets = [rested[0]]
                    planned_units = [u for _, u in targets]
                    for s, u in targets:
                        u.rested = False
                        u.stood_by_ability_this_turn = True
                        self.game.log(f"  🔥 [Nirvana On-Attack]: CB1 -> Stood {s} '{u.card.name}'!")
                        if _STRA in u.card.name:
                            self._battle_stra_stand(p, opp, u, already_planned=planned_units)
            return

        if _ARS in nm and self.game.is_x_overdress_active(attacker):
            od = len(getattr(attacker, "original_dress", []))
            if od > 0:
                attacker.power_battle += 1000 * od
                self.game.record_stat(p, nm, "skill_activations", 1)
            if getattr(attacker, "stood_by_ability_this_turn", False):
                attacker.crit_battle += 1
                attacker.ars_retire_at_eot = True
        elif _MIR in nm and self.game.is_x_overdress_active(attacker):
            attacker.power_battle += 10000
            self.game.record_stat(p, nm, "skill_activations", 1)
            od_list = getattr(attacker, "original_dress", [])
            vs = sorted([c for c in od_list if _VAIR in c.name], key=lambda c: (c.name, c.uid))
            want_cc = p.face_down_damage_count >= 1 and p.face_up_damage_count <= 1
            if vs and (want_cc or len(p.deck) >= 1):
                od_list.remove(vs[0])
                p.drop.append(vs[0])
                if not od_list:
                    attacker.is_x_overdress = False
                if want_cc:
                    self.game.counter_charge(p, 1, source_card=nm)
                else:
                    self.game.draw_cards(p, 1, reason="Mirrors Vairina", source_card=nm)
        elif _BAUR in nm and self.game.is_x_overdress_active(attacker):
            open_opp = sum(1 for s in _ALL if opp.rc.get(s) is None)
            if open_opp > 0:
                attacker.power_battle += 2000 * open_opp
                self.game.record_stat(p, nm, "skill_activations", 1)
            vc_needs = p.vc is not None and not p.vc.rested and _NIRV in p.vc.card.name
            if (5 - open_opp) <= 1 and self.game.can_pay_cb(p, 1) and (p.face_up_damage_count >= 2 or not vc_needs):
                if self.game.pay_cb(p, 1, source_card=nm):
                    attacker.drive_turn = 1
                    attacker._baur_drive_battle = True
        elif _GARNA in nm and p.vg_grade() >= 3 and p.vg_has_name(_NIRV):
            attacker.power_battle += 5000
            self.game.record_stat(p, nm, "skill_activations", 1)

    def on_end_of_battle_deck(self, p: PlayerState, attacker: UnitState, booster: Optional[UnitState], back_slot: Optional[str]):
        if getattr(attacker, "_baur_drive_battle", False):
            attacker.drive_turn = max(0, attacker.drive_turn - 1)
            attacker._baur_drive_battle = False
