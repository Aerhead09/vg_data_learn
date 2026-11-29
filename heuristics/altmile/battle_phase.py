"""Altmile Policy: Battle Phase Mixin."""

from typing import Dict, List, Optional, Tuple
from core.models import PlayerState, CardInstance, UnitState

MAX_ATTACKS_PER_TURN = 6

_RG_CALLERS = ("G2 Knight of Absolute Blade, Livarot", "G2 Knight of Twin Sword (10k Shield)")
_AERIAL_RULES: Tuple[Tuple[str, int], ...] = (
    ("Whitfred", 98), ("Great Spear", 94), ("Zero", 90), ("Twin Sword", 88),
)
_RG_CALL_RULES: Tuple[Tuple[str, int], ...] = (("Whitfred", 95), ("Great Spear", 90))
_BOUNCE_RULES: Tuple[Tuple[str, int], ...] = (
    ("Twin Sword", 100), ("Livarot", 90), ("Zero", 80), ("Great Spear", 70), ("Whitfred", 10),
)


def _rank_key(c: CardInstance, rules: Tuple[Tuple[str, int], ...], default: int = 80):
    score = next((s for pat, s in rules if pat in c.name), default)
    return (-score, -c.base_power, -c.base_grade, c.name, c.uid)


class BattlePhaseMixin:
    """Mixin for Battle Phase attack ordering, boost logic, and on-attack skills in Altmile."""

    def _battle_can_rg_superior_call(self, p: PlayerState, u: UnitState) -> bool:
        if u.card.name not in _RG_CALLERS:
            return False
        cond_ok = (
            p.vg_grade() >= 3 and p.vg_has_name("Altmile")
            and (not p.stridden_this_turn or p.g_zone_face_up_count >= 2)
            and not p.rg_called_by_rg_skill_in_battle_phase
        )
        vg_needs_cb = p.vc is not None and not p.vc.rested and p.stridden_this_turn
        return cond_ok and p.face_up_damage_count >= (2 if vg_needs_cb else 1)

    def pick_next_attacker_slot(self, p: PlayerState) -> Optional[str]:
        if getattr(p, "battles_this_turn", 0) >= MAX_ATTACKS_PER_TURN:
            return None

        def _standing(u: Optional[UnitState]) -> Optional[UnitState]:
            return u if (u is not None and not u.rested and not getattr(u, "cannot_attack", False)) else None

        st_fl, st_fr = _standing(p.rc.get("FL")), _standing(p.rc.get("FR"))
        st_vc = p.vc if (p.vc is not None and not p.vc.rested) else None

        if st_vc is not None and not p.vg_restood_this_battle_phase:
            if st_fl is not None and st_fr is not None:
                fl_call = self._battle_can_rg_superior_call(p, st_fl)
                fr_call = self._battle_can_rg_superior_call(p, st_fr)
                return "FR" if (fl_call and not fr_call) else "FL"
            if st_fl is not None:
                return "FL"
            if st_fr is not None:
                return "FR"
            return "VC"

        if st_vc is not None:
            return "VC"
        return "FL" if st_fl is not None else ("FR" if st_fr is not None else None)

    def should_boost_attack(
        self, p: PlayerState, slot: str, attacker_unit: UnitState, back_cand: UnitState
    ) -> bool:
        if slot == "VC" or back_cand.card.name == "G1 Cerrgaon":
            return True
        if "Inflame Lion" in back_cand.card.name and p.energy >= 2:
            return True
        if attacker_unit.card.name == "G2 Magic of Alteration, Turnarr" and p.face_down_damage_count >= 3:
            return True

        g = self.game
        opp = g.opponent_of(p)
        opp_vg_pwr = g.get_unit_power(opp, opp.vc, is_turn_player=False) if opp.vc is not None else 13000
        if g.get_unit_power(p, attacker_unit, is_turn_player=True) < opp_vg_pwr:
            return True

        if p.vc is not None and p.vc.card.name == "G4 Shrouded Divine Knight, Gablade" and not p.vc.rested and p.stridden_this_turn:
            other_u = p.rc.get("FR" if slot == "FL" else "FL")
            if other_u is not None and other_u.rested:
                return True

        if p.vc is not None and not p.vc.rested and p.stridden_this_turn:
            return False
        return True

    def on_attack_deck(
        self, p: PlayerState, opp: PlayerState, attacker: UnitState, booster: Optional[UnitState] = None
    ):
        g, c = self.game, attacker.card

        # 1. Gablade [AUTO](VC)
        if c.name == "G4 Shrouded Divine Knight, Gablade" and attacker.circle == "VC":
            fd_g = [x for x in p.g_zone if not x.face_up]
            if not (g.can_pay_cb(p, 1) and fd_g and g.pay_cb(p, 1, source_card=c.name)):
                return
            fd_g[0].face_up = True
            g.record_stat(p, c.name, "skill_activations", 1)
            g.log(f"  [Gablade (VC)]: Flipped '{fd_g[0].name}' face-up (GB={p.gb_count})!")
            g2_plus = [
                x for x in p.deck
                if p.effective_grade_in_zone(x, "deck") >= 2 and p.is_royal_paladin_in_deck(x)
            ]
            if not g2_plus:
                return

            def _gablade_score(x: CardInstance):
                s = (
                    95 if x.name == "G2 Soaring Knight, Whitfred" else
                    90 if x.name == "G3 Knight of Great Spear (G2 in Deck/Drop)" else
                    89 if "Exalted Dragon" in x.name else
                    88 if ("Turnarr" in x.name and p.face_down_damage_count >= 3) or x.name == _RG_CALLERS[1] else 75
                )
                return (-s, -x.base_power, -x.base_grade, x.name, x.uid)

            chosen = min(g2_plus, key=_gablade_score)
            slot = self.pick_best_rc_slot_for_call(p, chosen, called_by_altmile=True)
            if slot is not None:
                p.deck.remove(chosen)
                g.rng.shuffle(p.deck)
                u = g.place_unit_on_rc(
                    p, chosen, slot, called_by_ability=True, called_by_vg=True, called_by_altmile=True, source_card=c.name
                )
                u.power_turn += 5000
                self.resolve_on_place_rc(p, u, from_hand=False)

        # 2. Aerial Altmile [AUTO](VC) GB2
        elif c.name == "G4 Aerial Divine Knight, Altmile" and attacker.circle == "VC" and p.gb_count >= 2:
            if not (g.can_pay_cb(p, 1) and g.pay_cb(p, 1, source_card=c.name)):
                return
            g.record_stat(p, c.name, "skill_activations", 1)
            g2_cands = [
                x for x in p.deck if x.is_unit and not x.is_sentinel and p.effective_grade_in_zone(x, "deck") == 2
            ]
            by_name: Dict[str, CardInstance] = {}
            for x in sorted(g2_cands, key=lambda cx: _rank_key(cx, _AERIAL_RULES)):
                if x.name not in by_name:
                    by_name[x.name] = x
            chosen_pair = list(by_name.values())[:2]
            can_bounce = p.has_altmile_crest and not getattr(p, "crest_altmile_bounce_used_turn", False)

            def _slot_prio(slot: str) -> int:
                u = p.rc.get(slot)
                if u is not None and not u.rested:
                    return -1000
                if (not can_bounce or len(chosen_pair) == 1) and u is None:
                    return 200
                if u is None or u.card.base_grade != 2:
                    return -100
                return next((sc for pat, sc in _BOUNCE_RULES if pat in u.card.name), 50)

            eligible = sorted(
                [s for s in ("FL", "FR") if p.rc.get(s) is None or p.rc.get(s).rested],
                key=_slot_prio,
                reverse=True,
            )
            placed: List[UnitState] = []
            for idx, ch in enumerate(chosen_pair):
                if idx >= len(eligible):
                    break
                p.deck.remove(ch)
                placed.append(
                    g.place_unit_on_rc(
                        p, ch, eligible[idx],
                        called_by_ability=True, called_by_vg=True, called_by_altmile=True, source_card=c.name,
                    )
                )
            g.rng.shuffle(p.deck)
            for pu in placed:
                self.resolve_on_place_rc(p, pu, from_hand=False)

        # 3. Livarot & Twin Sword [AUTO](RC)
        elif c.name in _RG_CALLERS and attacker.circle != "VC":
            if not self._battle_can_rg_superior_call(p, attacker):
                return
            valid_g2 = [
                x for x in p.deck
                if x.is_unit and not x.is_sentinel and p.effective_grade_in_zone(x, "deck") == 2
                and p.is_royal_paladin_in_deck(x) and x.name != c.name
            ]
            other_slot = "FR" if attacker.circle == "FL" else "FL"
            other_u = p.rc.get(other_slot)
            target_slot = other_slot if (other_u is None or other_u.rested) else (attacker.circle if p.vc and p.vc.rested else None)
            if not (valid_g2 and target_slot is not None and g.pay_cb(p, 1, source_card=c.name)):
                return

            p.rg_called_by_rg_skill_in_battle_phase = True
            g.record_stat(p, c.name, "skill_activations", 1)
            chosen = min(valid_g2, key=lambda x: _rank_key(x, _RG_CALL_RULES))
            p.deck.remove(chosen)
            g.rng.shuffle(p.deck)
            u = g.place_unit_on_rc(p, chosen, target_slot, called_by_ability=True, called_by_altmile=False, source_card=c.name)
            self.resolve_on_place_rc(p, u, from_hand=False)

        # 4. Whitfred [AUTO](RC)
        elif c.name == "G2 Soaring Knight, Whitfred" and attacker.circle != "VC":
            if p.vg_grade() >= 3 and p.vg_has_name("Altmile"):
                attacker.power_battle += 10000 if (attacker.called_this_turn and attacker.called_by_ability) else 5000
                g.record_stat(p, c.name, "skill_activations", 1)

    def on_end_of_battle_deck(
        self, p: PlayerState, attacker: UnitState, booster: Optional[UnitState], back_slot: str
    ):
        if (
            attacker.circle in ("FL", "FR")
            and attacker.card.name == "G2 Magic of Alteration, Turnarr"
            and booster is not None
            and p.face_down_damage_count >= 3
        ):
            slot = attacker.circle
            p.rc[slot] = None
            p.soul.append(attacker.card)
            self.game.counter_charge(p, 1, source_card=attacker.card.name)
            self.game.record_stat(p, attacker.card.name, "skill_activations", 1)
            self.game.log(f"  [Turnarr (RC)]: Put '{attacker.card.name}' from {slot} to Soul -> CC(1)!")
