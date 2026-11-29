"""Bavsargra Aksayya (1B1KJY + New Trickmoon) - Battle Phase & DressBoost."""

from typing import Optional
from core.models import PlayerState, UnitState
from heuristics.bavsargra.mulligan_and_discard import (
    _BAV, _HALI, _YYUG, _VAIR, _MIG, _DYAAVA,
    _FR, _ALL,
    _is_new_tm, _is_orig_tm,
)

MAX_ATTACKS_PER_TURN = 6


class BattlePhaseMixin:
    """Attack sequencing (Yyugmashad -> VC+Vairlord/Trickmoon -> Restood Yyugmashad), DressBoost & Dyaava Drive +1."""

    def _battle_est_power(self, p: PlayerState, u: UnitState, opp: PlayerState) -> int:
        pw = self.game.get_unit_power(p, u, is_turn_player=True)
        nm = u.card.name
        if u.circle != "VC":
            if _MIG in nm and opp.vg_grade() >= 3:
                no_opp = not any(opp.rc.get(s) is not None for s in _ALL)
                pw += 10000 if (no_opp or getattr(p, "opp_rg_retired_this_turn", False)) else 5000
            elif _HALI in nm and p.armed_count >= 1:
                pw += 5000
            elif _is_new_tm(u.card) and p.vg_has_name(_BAV):
                pw += 5000 * p.armed_count
        return pw

    def _battle_est_booster(self, p: PlayerState, b: UnitState) -> int:
        pw = self.game.get_unit_power(p, b, is_turn_player=True)
        if _VAIR in b.card.name and self.game.is_overdress_active(b):
            pw += 5000 * p.armed_count
        elif _is_new_tm(b.card) and p.vg_has_name(_BAV):
            pw += 5000 * p.armed_count
        elif _is_orig_tm(b.card) and p.vg_has_name(_BAV):
            pw += 10000 * p.armed_count
        return pw

    def pick_next_attacker_slot(self, p: PlayerState) -> Optional[str]:
        if p.battles_this_turn >= MAX_ATTACKS_PER_TURN:
            return None
        opp = self.game.opponent_of(p)
        opp_pow = self.game.get_unit_power(opp, opp.vc, is_turn_player=False) if opp.vc else 10000
        vc_ready = p.vc is not None and not p.vc.rested and not p.vc.cannot_attack

        # Swing with Yyugmashad BEFORE VC only up to available CB count so excess copies get VC Vairlord/Drive buffs!
        if vc_ready and _BAV in p.vc.card.name and opp.vg_grade() >= 3 and self.game.can_pay_cb(p, 1):
            rested_yy = sum(
                1 for s in _FR
                if (u := p.rc.get(s)) is not None and u.rested
                and _YYUG in u.card.name and not u.used_1_per_turn.get("yyug_stand", False)
                and not getattr(u, "cannot_stand", False)
            )
            if rested_yy < p.face_up_damage_count:
                yy_slots = [
                    s for s in _FR
                    if (u := p.rc.get(s)) is not None
                    and not u.rested and not u.cannot_attack
                    and _YYUG in u.card.name
                    and not u.used_1_per_turn.get("yyug_stand", False)
                ]
                if yy_slots:
                    yy_slots.sort(key=lambda s: (-self._battle_est_power(p, p.rc[s], opp), s))
                    return yy_slots[0]

        # Swing VC next so Vairlord DressBoost (+5k/Arms to all front row) & Triple Drive buff remaining RGs
        if vc_ready:
            return "VC"

        ready = []
        for s in _FR:
            u = p.rc.get(s)
            if u is None or u.rested or u.cannot_attack:
                continue
            pw = self._battle_est_power(p, u, opp)
            bu = p.rc.get("BL" if s == "FL" else "BR")
            if bu is not None and not bu.rested and self.game.can_unit_boost(p, bu):
                pw += self._battle_est_booster(p, bu)
            if pw >= opp_pow or len(opp.damage) >= 5:
                ready.append((s, pw))
        if ready:
            ready.sort(key=lambda x: (-x[1], x[0]))
            return ready[0][0]
        return None

    def should_boost_attack(self, p: PlayerState, slot: str, attacker: UnitState, booster: UnitState) -> bool:
        if booster is None or booster.rested or not self.game.can_unit_boost(p, booster):
            return False
        if slot == "VC" or getattr(attacker, "stood_by_ability_this_turn", False):
            return True
        # Save back-row booster for Yyugmashad's 2nd swing if its 1st swing already hits opp VG unboosted
        opp = self.game.opponent_of(p)
        will_restand = (
            _YYUG in attacker.card.name
            and p.vc is not None and not p.vc.rested and _BAV in p.vc.card.name
            and opp.vg_grade() >= 3 and self.game.can_pay_cb(p, 1)
        )
        if will_restand:
            opp_pow = self.game.get_unit_power(opp, opp.vc, is_turn_player=False) if opp.vc else 10000
            if self._battle_est_power(p, attacker, opp) >= opp_pow:
                return False
        return True

    def on_attack_deck(
        self, p: PlayerState, opp: PlayerState, attacker: UnitState, booster: Optional[UnitState] = None
    ):
        g = self.game
        armed = p.armed_count

        # 1. Booster [DressBoost] abilities
        if booster is not None and armed > 0:
            bnm = booster.card.name
            if _VAIR in bnm and g.is_overdress_active(booster):
                buff = 5000 * armed
                if p.vc is not None:
                    p.vc.power_turn += buff
                for fs in _FR:
                    fu = p.rc.get(fs)
                    if fu is not None:
                        fu.power_turn += buff
                g.record_stat(p, bnm, "skill_activations", 1)
                g.log(f"  🔥 [Vairlord DressBoost]: All front row units get +{buff} Power until end of turn!")
            elif _is_new_tm(booster.card) and p.vg_has_name(_BAV):
                buff = 5000 * armed
                booster.power_battle += buff
                g.record_stat(p, bnm, "skill_activations", 1)
                g.log(f"  🔥 [New Trickmoon DressBoost]: Booster +{buff} Power!")
            elif _is_orig_tm(booster.card) and p.vg_has_name(_BAV):
                buff = 10000 * armed
                attacker.power_battle += buff
                g.record_stat(p, bnm, "skill_activations", 1)
                g.log(f"  🔥 [Trickmoon DressBoost]: Boosted unit +{buff} Power!")

        # 2. Attacker [AUTO] abilities
        anm = attacker.card.name
        if attacker.circle == "VC":
            if (
                p.armed_right is not None
                and _DYAAVA in p.armed_right.name
                and opp.vg_grade() >= 3
                and len(p.deck) >= 4
            ):
                attacker.drive_turn += 1
                attacker._dyaava_drive_battle = True
                p.dyaava_drop_at_eot = True
                g.record_stat(p, p.armed_right.name, "skill_activations", 1)
                g.log(f"  ⚔️ [Dyaava Drive +1]: VG gains +1 Drive (will put Dyaava to Drop at EOT)!")
        else:
            if _is_new_tm(attacker.card) and p.vg_has_name(_BAV) and armed > 0:
                attacker.power_battle += 5000 * armed
                g.record_stat(p, anm, "skill_activations", 1)
            elif _MIG in anm and opp.vg_grade() >= 3:
                no_opp = not any(opp.rc.get(s) is not None for s in _ALL)
                buff = 10000 if (no_opp or getattr(p, "opp_rg_retired_this_turn", False)) else 5000
                attacker.power_battle += buff
                g.record_stat(p, anm, "skill_activations", 1)
            elif _HALI in anm and armed >= 1:
                attacker.power_battle += 5000
                g.record_stat(p, anm, "skill_activations", 1)

    def on_end_of_battle_deck(
        self, p: PlayerState, attacker: UnitState, booster: Optional[UnitState], back_slot: Optional[str]
    ):
        g = self.game
        if getattr(attacker, "_dyaava_drive_battle", False):
            attacker.drive_turn = max(0, attacker.drive_turn - 1)
            attacker._dyaava_drive_battle = False

        # Yyugmashad [AUTO](RC)[1/Turn]: At end of battle Bavsargra VG attacked, if opp VG G3+, CB1 -> Stand
        if attacker.circle == "VC" and _BAV in attacker.card.name and g.opponent_of(p).vg_grade() >= 3:
            for fs in _FR:
                u = p.rc.get(fs)
                if (
                    u is not None
                    and u.rested
                    and _YYUG in u.card.name
                    and not u.used_1_per_turn.get("yyug_stand", False)
                    and not getattr(u, "cannot_stand", False)
                    and g.can_pay_cb(p, 1)
                    and g.pay_cb(p, 1, source_card=u.card.name)
                ):
                    u.rested = False
                    u.used_1_per_turn["yyug_stand"] = True
                    u.stood_by_ability_this_turn = True
                    g.record_stat(p, u.card.name, "skill_activations", 1)
                    g.log(f"  🔥 [Yyugmashad EOB]: CB1 -> Stood {fs} '{u.card.name}'!")
