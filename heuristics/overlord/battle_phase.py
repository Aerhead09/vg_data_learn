"""Dragonic Overlord (172REC): Battle Phase, Attack Sequencing & Restand Mixin."""

from typing import Optional
from core.models import PlayerState, UnitState

MAX_ATTACKS_PER_TURN = 6
_FRONT_SLOTS = ("FL", "FR")


class BattlePhaseMixin:
    """Handles Overlord/Vortex attack sequencing, on-attack buffs/column stands, and end-of-battle restands."""

    def pick_next_attacker_slot(self, p: PlayerState) -> Optional[str]:
        """Attack sequencing: Overlord VC attacks first (front-row +5k); Vortex waits for RGs to attack first."""
        if getattr(p, "battles_this_turn", 0) >= MAX_ATTACKS_PER_TURN:
            return None

        def _standing(u: Optional[UnitState]) -> Optional[UnitState]:
            return u if (u is not None and not u.rested and not getattr(u, "cannot_attack", False)) else None

        vc = _standing(p.vc)
        if vc is not None and "オーバーロード" in vc.card.name:
            return "VC"

        if vc is not None and "ボーテックス" in vc.card.name and getattr(p, "vortex_restand_columns_granted", 0) > 0:
            for s in _FRONT_SLOTS:
                if _standing(p.rc.get(s)) is not None:
                    return s
            return "VC"

        if vc is not None:
            return "VC"
        for s in _FRONT_SLOTS:
            if _standing(p.rc.get(s)) is not None:
                return s
        return None

    def should_boost_attack(
        self, p: PlayerState, slot: str, attacker: UnitState, booster: UnitState
    ) -> bool:
        return True

    def on_attack_deck(
        self, p: PlayerState, opp: PlayerState, attacker: UnitState, booster: Optional[UnitState] = None
    ):
        """Resolves VC attack counter, Migdald on-attack, Jarran boost, and Vortex column restand."""
        g, c = self.game, attacker.card

        if attacker.circle == "VC":
            p.vg_attack_count_turn = getattr(p, "vg_attack_count_turn", 0) + 1

        if attacker.circle != "VC" and "ミグダルド" in c.name and opp.vg_grade() >= 3:
            buff = 5000
            has_no_opp_rg = not any(opp.rc.get(s) is not None for s in ("FL", "FR", "BL", "BC", "BR"))
            if has_no_opp_rg or getattr(p, "opp_rg_retired_this_turn", False):
                buff += 5000
            attacker.power_battle += buff
            g.record_stat(p, c.name, "skill_activations", 1)
            g.log(f"  [Migdald [AUTO]]: Power +{buff} until end of battle!")

        if booster is not None and "ジャラン" in booster.card.name and p.vg_has_kai_icon():
            if not any(opp.rc.get(s) is not None for s in _FRONT_SLOTS):
                booster.power_battle += 5000
                g.record_stat(p, booster.card.name, "skill_activations", 1)
                g.log("  [Jarran [AUTO]]: Opponent front row empty -> Booster gets +5000 Power!")

        if attacker.circle == "VC" and "ボーテックス" in c.name and getattr(p, "vortex_restand_columns_granted", 0) > 0:
            cols_to_stand = getattr(p, "vortex_restand_columns_granted", 1)
            p.vortex_restand_columns_granted = 0

            cols = []
            for f_slot, b_slot in (("FL", "BL"), ("FR", "BR")):
                units = [u for u in (p.rc.get(f_slot), p.rc.get(b_slot)) if u is not None]
                if units:
                    rested_cnt = sum(1 for u in units if u.rested)
                    tot_pow = sum(g.get_unit_power(p, u, True) for u in units)
                    cols.append((rested_cnt, tot_pow, 1 if f_slot == "FL" else 0, units))

            cols.sort(key=lambda item: (-item[0], -item[1], -item[2]))
            chosen_cols = [item[3] for item in cols[:cols_to_stand]]

            for units in chosen_cols:
                for u in units:
                    if not getattr(u, "cannot_stand", False):
                        u.rested = False
                    u.power_turn += 5000
                    g.log(f"  [Vortex Dragon [AUTO]]: Column unit '{u.card.name}' at {u.circle} got +5000 Power (and Stood)!")

    def on_end_of_battle_deck(
        self, p: PlayerState, attacker: UnitState, booster: Optional[UnitState], back_slot: str
    ):
        """Resolves Overlord VC restand, Overlord RC restand (on RG attack), and Elmo boost draw."""
        g, c = self.game, attacker.card

        # 1. Dragonic Overlord [AUTO](VC)[1/Turn]
        if (
            attacker.circle == "VC"
            and "オーバーロード" in c.name
            and attacker.rested
            and not getattr(p, "overlord_vc_restand_used", False)
            and not getattr(attacker, "cannot_stand", False)
        ):
            cb_cost = 0 if getattr(p, "nehalem_cb_discount_active", False) else 1
            if cb_cost == 0 or g.can_pay_cb(p, cb_cost):
                p.overlord_vc_restand_used = True
                if getattr(p, "nehalem_cb_discount_active", False):
                    p.nehalem_cb_discount_active = False
                if cb_cost > 0:
                    g.pay_cb(p, cb_cost, source_card=c.name)

                attacker.rested = False
                attacker.drive_turn -= 1
                p.vg_restood_this_battle_phase = True
                g.record_stat(p, c.name, "skill_activations", 1)

                soul_cands = [x for x in p.hand if not x.is_pseudo_ticket and "Persona Shield" not in x.name]
                if p.persona_ride_active and soul_cands:
                    h_target = min(
                        soul_cands,
                        key=lambda card: (
                            -(self.deck_specific_discard_score(p, card, for_stride=False) or 0),
                            -card.base_power,
                            -card.base_grade,
                            card.name,
                            card.uid,
                        ),
                    )
                    p.hand.remove(h_target)
                    p.soul.append(h_target)
                    attacker.drive_turn += 1
                    for s in _FRONT_SLOTS:
                        if (u_f := p.rc.get(s)) is not None:
                            u_f.power_turn += 5000
                    attacker.power_turn += 5000
                    g.log(
                        f"  🔥🚀 [Dragonic Overlord [AUTO](VC)]: Paid CB & Soul-Charged '{h_target.name}' -> "
                        "STOOD VANGUARD with TWIN DRIVE! (All Front Row +5000 Power)!"
                    )
                else:
                    g.log("  🔥 [Dragonic Overlord [AUTO](VC)]: Paid CB -> STOOD VANGUARD! (Single Drive)")

        # 2. Dragonic Overlord [AUTO](RC)[1/Turn] (CR 10.8: Only if attacked a rear-guard)
        elif (
            attacker.circle != "VC"
            and "オーバーロード" in c.name
            and p.rc.get(attacker.circle) == attacker
            and not getattr(attacker, "rc_restand_used", False)
            and not getattr(attacker, "cannot_stand", False)
        ):
            defending_unit = getattr(g, "current_battle_defender", None)
            is_attacking_rg = (defending_unit is not None and defending_unit.circle != "VC")
            if is_attacking_rg and p.vg_has_kai_icon() and p.energy >= 3:
                attacker.rc_restand_used = True
                if g.pay_eb(p, 3):
                    attacker.rested = False
                    g.record_stat(p, c.name, "skill_activations", 1)
                    g.log(f"  [Dragonic Overlord [AUTO](RC)]: Paid EB3 -> STOOD '{c.name}' at {attacker.circle}!")

        # 3. Promised Fire Elmo [AUTO](RC): Put to soul & draw 1
        if (
            booster is not None
            and "エルモ" in booster.card.name
            and p.vg_has_kai_icon()
            and p.rc.get(booster.circle) == booster
            and len(p.deck) >= 1
        ):
            p.rc[booster.circle] = None
            p.soul.append(booster.card)
            g.record_stat(p, booster.card.name, "skill_activations", 1)
            g.draw_cards(p, 1, reason="Elmo Boost Skill", source_card=booster.card.name)
            g.log("  [Promised Fire Elmo [AUTO]]: Put into Soul -> Drew 1 card!")
