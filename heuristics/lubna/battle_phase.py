"""Lubna & Santhi: Battle Phase & Multi-Attack Mixin."""

from typing import Optional
from core.models import PlayerState, UnitState

MAX_ATTACKS_PER_TURN = 6
_LUBNA_SOUL_NAMES = ["( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", "ライブへの道 ルブナ"]


def _distinct_field_names(p: PlayerState) -> int:
    names = {u.card.name for u in p.rc.values() if u is not None}
    if p.vc is not None:
        names.add(p.vc.card.name)
    if getattr(p, "is_in_legion", False) and getattr(p, "legion_mate", None) is not None:
        names.add(p.legion_mate.card.name)
    return len(names)


class BattlePhaseMixin:
    """Battle Phase sequencing, Santi multi-call, Lubna restand, and RG EOB triggers."""

    def pick_next_attacker_slot(self, p: PlayerState) -> Optional[str]:
        if getattr(p, "battles_this_turn", 0) >= MAX_ATTACKS_PER_TURN:
            return None
        _ok = lambda u: u is not None and not u.rested and not getattr(u, "cannot_attack", False)
        can_call_front = (
            getattr(p, "is_in_legion", False)
            and p.energy >= 3
            and any(c.is_unit and not c.is_sentinel for c in p.hand)
        )
        if can_call_front and not getattr(p, "rg_pre_vg_attacked", False):
            if _ok(p.rc.get("FL")):
                p.rg_pre_vg_attacked = True
                return "FL"
            if p.rc.get("FL") is not None and _ok(p.rc.get("FR")):
                p.rg_pre_vg_attacked = True
                return "FR"
        if _ok(p.vc):
            return "VC"
        return next((s for s in ("FL", "FR") if _ok(p.rc.get(s))), None)

    def should_boost_attack(self, p: PlayerState, slot: str, attacker: UnitState, booster: UnitState) -> bool:
        return True

    def on_attack_deck(
        self, p: PlayerState, opp: PlayerState, attacker: UnitState, booster: Optional[UnitState] = None
    ):
        g, c = self.game, attacker.card

        # 1. Vanguard Attack in D-Legion (Santi VC AUTOs)
        if attacker.circle == "VC":
            p.vg_attack_count_turn = getattr(p, "vg_attack_count_turn", 0) + 1
            if getattr(p, "is_in_legion", False) and p.legion_mate:
                for s in ("FL", "FR"):
                    if (u_rg := p.rc.get(s)) is not None:
                        u_rg.power_turn += 5000
                g.record_stat(p, p.legion_mate.card.name, "skill_activations", 1)
                g.log("  [Santi [AUTO](VC)]: Front row RGs get +5000 Power!")

                if getattr(p, "vg_attack_count_turn", 0) >= 2 and p.energy >= 3 and p.hand:
                    vg_g = p.vg_grade()
                    non_trig = [
                        x for x in p.hand
                        if x.is_unit and not x.is_sentinel and not x.is_trigger and x.base_grade <= vg_g
                    ]
                    call_cands = non_trig or [
                        x for x in p.hand if x.is_unit and not x.is_sentinel and x.base_grade <= vg_g
                    ]
                    c_slot = next(
                        (s for s in ("FL", "FR") if p.rc.get(s) and p.rc[s].rested),
                        next((s for s in ("FL", "FR") if p.rc.get(s) is None), None),
                    )
                    if call_cands and c_slot and g.pay_eb(p, 3):
                        chosen_c = min(call_cands, key=lambda x: (-x.base_power, -x.base_grade, x.name, x.uid))
                        p.hand.remove(chosen_c)

                        called_u = g.place_unit_on_rc(
                            p, chosen_c, c_slot, called_by_ability=True, source_card=p.legion_mate.card.name
                        )
                        called_u.power_turn += 10000
                        self.on_place_rc_deck(p, called_u, from_hand=False)

                        if getattr(p, "legioned_this_turn", False):
                            b_slot = "BL" if c_slot == "FL" else "BR"
                            if (bu := p.rc.get(b_slot)) is not None and bu.rested and not getattr(bu, "cannot_stand", False):
                                bu.rested = False
                                g.log(f"  [Santi [AUTO](VC)]: Stood booster at {b_slot}!")

                        g.record_stat(p, p.legion_mate.card.name, "skill_activations", 1)
                        g.log(f"  [Santi [AUTO](VC)]: EB3 -> Called '{chosen_c.name}' to {c_slot} (+10000 Power)!")

        # 2. G2 Road to a Live, Lubna [AUTO](RC)
        if "ライブへの道" in c.name and attacker.circle != "VC":
            if p.vg_grade() >= 3 and p.vg_has_name("ルブナ"):
                attacker.power_battle += 5000
                g.record_stat(p, c.name, "skill_activations", 1)

        # 3. Petie Booster Skill
        if booster and "ペチー" in booster.card.name:
            if p.vg_has_name("ルブナ") or p.vg_has_name("サンティ") or p.orders_played_this_turn > 0 or p.order_area or p.order_zone:
                booster.power_battle += 5000
                g.record_stat(p, booster.card.name, "skill_activations", 1)

        # 4. Francette Attacker Skill (3+ distinct names -> +5000 until end of turn)
        if "フランセット" in c.name and _distinct_field_names(p) >= 3:
            attacker.power_turn += 5000
            g.record_stat(p, c.name, "skill_activations", 1)

    def on_end_of_battle_deck(
        self, p: PlayerState, attacker: UnitState, booster: Optional[UnitState], back_slot: str
    ):
        g, c = self.game, attacker.card

        # 1. Lubna VC Restand (G3 only)
        if (
            attacker.circle == "VC"
            and "ルブナ" in c.name
            and c.base_grade >= 3
            and not getattr(p, "lubna_restand_used", False)
            and not getattr(attacker, "cannot_stand", False)
        ):
            if p.face_up_damage_count >= 1 and g.pay_cb(p, 1, source_card=c.name):
                p.lubna_restand_used = True
                p.vg_restood_this_battle_phase = True
                attacker.rested = False
                attacker.drive_turn = -1
                g.record_stat(p, c.name, "skill_activations", 1)
                g.log("  [Lubna [AUTO](VC)]: CB1 -> STOOD VANGUARD! (Drive = 1)")

        # 2. G2 Lubna on RC puts itself into Soul at end of battle (if G3+ Lubna VG)
        if attacker.circle != "VC" and "ライブへの道" in c.name:
            if p.vg_grade() >= 3 and p.vg_has_name("ルブナ") and p.rc.get(attacker.circle) == attacker:
                p.rc[attacker.circle] = None
                p.soul.append(attacker.card)
                g.record_stat(p, c.name, "skill_activations", 1)
                g.log("  [Road to a Live, Lubna [AUTO]]: Moved to Soul!")

        # 3. Francette [AUTO](RC): 4+ distinct names -> Bounce 1 rested RG (preserving Santi stand target)
        if attacker.circle != "VC" and "フランセット" in c.name and _distinct_field_names(p) >= 4:
            will_stand_back = (
                getattr(p, "is_in_legion", False)
                and getattr(p, "legioned_this_turn", False)
                and getattr(p, "vg_attack_count_turn", 0) < 2
                and p.energy >= 3
            )
            targets = [
                u for s in ("FL", "FR", "BL", "BC", "BR")
                if (u := p.rc.get(s)) is not None
                and u != attacker
                and u.rested
                and not (will_stand_back and s == back_slot)
            ]
            if targets:
                def _bounce_key(u: UnitState):
                    nm = u.card.name
                    pr = 100 if "ヒガナ" in nm else (90 if "セルジャーン" in nm else (85 if "カレット" in nm else (70 if "サンティ" in nm else 50)))
                    return (-pr, -u.card.base_power, nm, u.circle)

                tgt = min(targets, key=_bounce_key)
                t_slot = tgt.circle
                p.rc[t_slot] = None
                p.hand.append(tgt.card)
                g.record_stat(p, c.name, "skill_activations", 1)
                g.log(f"  [Francette [AUTO]]: 4+ names -> Returned '{tgt.card.name}' from {t_slot} to Hand!")

        # 4. Petie End-of-Battle Resource Engine (prioritize EC2 if Santi 2nd VG attack still needs EB3)
        if booster and "ペチー" in booster.card.name and not getattr(p, "petie_used_turn", False):
            p.petie_used_turn = True
            b_slot = booster.circle
            need_eb3_for_santi = (
                getattr(p, "is_in_legion", False)
                and p.vc is not None
                and not p.vc.rested
                and getattr(p, "vg_attack_count_turn", 0) < 2
                and p.energy < 3
                and p.energy + 2 >= 3
                and any(x.is_unit and not x.is_sentinel and x.base_grade <= p.vg_grade() for x in p.hand)
            )
            if not need_eb3_for_santi and p.face_up_damage_count == 0 and p.damage and p.rc.get(b_slot) == booster:
                p.rc[b_slot] = None
                p.soul.append(booster.card)
                g.counter_charge(p, 1, source_card=booster.card.name)
                g.record_stat(p, booster.card.name, "skill_activations", 1)
                g.log("  [Miss Petie [AUTO]]: Moved to Soul -> CC(1)!")
            else:
                p.energy = min(10, p.energy + 2)
                g.record_stat(p, booster.card.name, "skill_activations", 1)
                g.log(f"  [Miss Petie [AUTO]]: EC(2)! (Energy: {p.energy})")

        # 5. Yuika End-of-Battle Bounce (check attacker still on RC before SB1; protect Lubna in Soul)
        if booster and "ユイカ" in booster.card.name and attacker.circle != "VC":
            slot = attacker.circle
            if p.rc.get(slot) == attacker and p.rc.get(back_slot) == booster and len(p.soul) >= 2:
                if g.pay_sb(p, 1, exclude_names=_LUBNA_SOUL_NAMES):
                    p.rc[slot] = None
                    p.hand.append(attacker.card)
                    g.record_stat(p, booster.card.name, "skill_activations", 1)
                    g.log(f"  [Yuika [AUTO]]: SB1 -> Returned '{attacker.card.name}' from {slot} to Hand!")
