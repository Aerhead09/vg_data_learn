"""Liael=Draconis: Battle Phase Sequencing, Bind-Call, Gabwelius Drive & Divine Skill Mixin."""

from typing import Optional
from core.models import PlayerState, UnitState
from heuristics.liael_draconis._cards import (
    FRONT_SLOTS, ALMOV, AMORTA, DRACONIS, GAB, GURA, KIKIL, REL, URTE,
    has_any, has_kikil_on_rc,
    pick_battle_call_slot, pick_rg_to_bind, resolve_booster_eob, resolve_urte_bind,
)
from heuristics.liael_draconis._helpers import (
    pick_divine_candidate, resolve_euphyuria_boost, resolve_kikil_eob,
)

MAX_ATTACKS_PER_TURN = 6


class BattlePhaseMixin:
    """Multi-attack sequencing, Draconis/Amorta VG bind-call, Gabwelius drive, and Divine Skill."""

    def _battle_standing(self, u: Optional[UnitState]) -> Optional[UnitState]:
        return u if (u is not None and not u.rested and not getattr(u, "cannot_attack", False)) else None

    def pick_next_attacker_slot(self, p: PlayerState) -> Optional[str]:
        """Attack order: Almov column -> Gabwelius RG drive -> Kikil -> Urte -> other RGs -> VC."""
        if getattr(p, "battles_this_turn", 0) >= MAX_ATTACKS_PER_TURN:
            return None

        rgs = []
        for s in FRONT_SLOTS:
            u = self._battle_standing(p.rc.get(s))
            if u is None:
                continue
            back = p.rc.get("BL" if s == "FL" else "BR")
            if back is not None and not back.rested and has_any(back.card.name, ALMOV):
                pri = 0
            elif has_any(u.card.name, GAB) and u.called_by_vg_ability and not getattr(p, "rg_drive_check_performed_this_turn", False):
                pri = 1
            elif has_any(u.card.name, KIKIL):
                pri = 2
            elif has_any(u.card.name, URTE):
                pri = 3
            else:
                pri = 4
            rgs.append((pri, s))

        if rgs:
            rgs.sort()
            return rgs[0][1]
        return "VC" if self._battle_standing(p.vc) is not None else None

    def should_boost_attack(
        self, p: PlayerState, slot: str, attacker_unit: UnitState, back_cand: UnitState
    ) -> bool:
        if slot == "VC" or has_any(back_cand.card.name, ALMOV):
            return True
        if (
            has_any(back_cand.card.name, GURA)
            and not getattr(p, "unit_placed_by_divine_vg_this_turn", False)
            and p.vc is not None and not p.vc.rested and p.face_down_damage_count > 0
        ):
            return False
        return True

    def _battle_divine_candidate(self, p: PlayerState, opp: Optional[PlayerState]):
        return pick_divine_candidate(self.game, p, opp)

    def _battle_resolve_euphyuria(self, p: PlayerState, opp: PlayerState, attacker: UnitState, booster: Optional[UnitState]):
        resolve_euphyuria_boost(self.game, p, opp, attacker, booster)

    def _battle_resolve_vg_bind_call(
        self, p: PlayerState, attacker: UnitState, booster: Optional[UnitState], same_name_only: bool
    ):
        """Draconis/Amorta [AUTO](VC): CB(1) -> bind 1 RG -> call matching unit from deck + shuffle."""
        if not self.game.can_pay_cb(p, 1) or not p.deck:
            return
        bind_slot = pick_rg_to_bind(p, booster, same_name_only)
        if bind_slot is None or p.rc.get(bind_slot) is None:
            return
        target_u = p.rc[bind_slot]

        allowed = {target_u.card.name} if same_name_only else ({b.name for b in p.bind} | {target_u.card.name})
        hits = [c for c in p.deck if c.name in allowed and c.is_unit and not c.is_sentinel and not c.is_trigger]
        if not hits and not has_any(target_u.card.name, URTE):
            return
        if not self.game.pay_cb(p, 1, source_card=attacker.card.name):
            return

        bound_c = target_u.card
        p.rc[bind_slot] = None
        p.bind.append(bound_c)
        self.game.record_stat(p, attacker.card.name, "skill_activations", 1)
        resolve_urte_bind(self.game, p, bound_c)

        allowed2 = {bound_c.name} if same_name_only else {b.name for b in p.bind}
        has_k = has_kikil_on_rc(p)
        gab_drv = (
            len(p.damage) >= 4
            and self.game.can_pay_cb(p, 1)
            and not getattr(p, "rg_drive_check_performed_this_turn", False)
            and len(p.deck) >= 2
        )
        cands = sorted(
            [c for c in p.deck if c.name in allowed2 and c.is_unit and not c.is_sentinel and not c.is_trigger],
            key=lambda c: (
                0 if (has_any(c.name, GAB) and gab_drv) else (
                    1 if (has_any(c.name, KIKIL) and not has_k) else (
                        2 if has_any(c.name, REL) else (3 if has_any(c.name, GAB) else 4)
                    )
                ),
                -c.base_power, -c.base_grade, c.name, c.uid,
            ),
        )
        if cands:
            ch = cands[0]
            slot = pick_battle_call_slot(p, ch)
            if slot is not None:
                p.deck.remove(ch)
                self.game.rng.shuffle(p.deck)
                nu = self.game.place_unit_on_rc(
                    p, ch, slot, called_by_ability=True, called_by_vg=True, source_card=attacker.card.name
                )
                p.unit_placed_by_divine_vg_this_turn = True
                self.game.log(f"  [{attacker.card.name}]: Bound '{bound_c.name}' -> Called '{ch.name}' to {slot}!")
                self.resolve_on_place_rc(p, nu, from_hand=False)
                return
        self.game.rng.shuffle(p.deck)

    def on_attack_deck(
        self, p: PlayerState, opp: PlayerState, attacker: UnitState, booster: Optional[UnitState] = None
    ):
        if attacker.circle == "VC":
            # Resolve VG bind-call BEFORE Euphyuria so Euphyuria can buff the newly called RG on Divine turns!
            if has_any(attacker.card.name, DRACONIS):
                self._battle_resolve_vg_bind_call(p, attacker, booster, same_name_only=False)
            elif has_any(attacker.card.name, AMORTA):
                self._battle_resolve_vg_bind_call(p, attacker, booster, same_name_only=True)
            self._battle_resolve_euphyuria(p, opp, attacker, booster)
            return

        self._battle_resolve_euphyuria(p, opp, attacker, booster)
        if has_any(attacker.card.name, GAB) and len(p.damage) >= 4:
            fated = p.vc is not None and ("運命者" in p.vc.card.name or "Fated One" in p.vc.card.name)
            if (
                attacker.called_by_vg_ability and fated
                and not getattr(p, "rg_drive_check_performed_this_turn", False)
                and self.game.can_pay_cb(p, 1) and len(p.deck) >= 2
            ):
                if self.game.pay_cb(p, 1, source_card=attacker.card.name):
                    attacker.power_battle += 10000
                    attacker.drive_turn = 1
                    self.game.record_stat(p, attacker.card.name, "skill_activations", 1)
                    return
            attacker.power_battle += 5000

    def on_end_of_battle_deck(
        self, p: PlayerState, attacker: UnitState, booster: Optional[UnitState], back_slot: str
    ):
        opp = self.game.opponent_of(p)
        resolve_kikil_eob(self.game, p, attacker)
        resolve_booster_eob(self.game, p, opp, booster, back_slot)

        if (
            attacker.circle == "VC" and has_any(attacker.card.name, DRACONIS)
            and not p.divine_skill_used_game and opp is not None and opp.vg_grade() >= 3
        ):
            self._battle_try_divine_skill(p, opp)

    def _battle_try_divine_skill(self, p: PlayerState, opp: PlayerState):
        pick = self._battle_divine_candidate(p, opp)
        if pick is None:
            return
        z_name, ride_c = pick
        (p.soul if z_name == "soul" else p.drop).remove(ride_c)
        old_vg = p.vc.card
        p.soul.append(old_vg)
        p.vc = UnitState(card=ride_c, circle="VC", rested=False, drive_turn=-1)
        p.divine_skill_used_game = True
        p.vg_restood_this_battle_phase = True
        self.game.record_stat(p, old_vg.name, "skill_activations", 1)
        self.game.record_stat(p, ride_c.name, "ridden_or_stridden", 1)
        self.game.log(f"  [DIVINE SKILL]: Superior Rode '{ride_c.name}' from {z_name.upper()} as [Stand] (Drive=1)!")
