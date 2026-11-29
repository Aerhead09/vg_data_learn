"""Lubna & Santhi: Ride, Superior Ride & D-Legion Transitions Mixin."""

from typing import Optional
from core.models import PlayerState, CardInstance, UnitState

_RG_SLOTS = ("FL", "FR", "BL", "BC", "BR")


def _trigger_pref(c: CardInstance) -> int:
    t = c.card_type.lower()
    if "ロティエス" in c.name or "ロティス" in c.name or "critical" in t:
        return 100
    if "カレット" in c.name or "front" in t:
        return 80
    if "キャトリーナ" in c.name or "over" in t or c.base_shield == 50000:
        return 75
    if "ベレトア" in c.name or "heal" in t:
        return 70
    if "パルヴィ" in c.name or "draw" in t:
        return 60
    return 50


class RideStrideMixin:
    """Handles rideline AUTOs, Normal Ride, Days of Lesson Santi Superior Ride, and D-Legion."""

    def on_ride_deck_discard(self, p: PlayerState, disc: CardInstance):
        pass

    def _ride_retire_opp_rg(self, p: PlayerState, source_name: str, label: str) -> bool:
        """Retires 1 chooseable opponent RG (handles Tokens per CR 3.10.2)."""
        g = self.game
        opp = g.opponent_of(p)
        opp_rgs = [
            (s, u) for s in _RG_SLOTS
            if (u := opp.rc.get(s)) is not None and not getattr(u, "cannot_be_chosen", False)
        ]
        if not opp_rgs:
            return False
        t_slot, ret_u = min(
            opp_rgs,
            key=lambda item: (-item[1].card.base_power, -item[1].card.base_grade, item[0]),
        )
        opp.rc[t_slot] = None
        if "Token" not in ret_u.card.card_type:
            opp.drop.append(ret_u.card)
        p.opp_rg_retired_this_turn = True
        g.record_stat(p, source_name, "skill_activations", 1)
        g.log(f"  [{label}]: Retired '{ret_u.card.name}' at {t_slot}!")
        return True

    def on_ride(self, p: PlayerState, old_vg: CardInstance, new_vg: CardInstance):
        """Starter going-second draw (when standalone), G1 Santi / G2 Lubna AUTOs, and BC Yuika."""
        g = self.game
        if "アイドル目指して！" in old_vg.name and p.going_second and "Energy Generator" not in p.crest_zone:
            g.draw_cards(p, 1, reason="Starter Going Second [AUTO]", source_card=old_vg.name)

        if "ライブへの道" in new_vg.name and "レッスンの日々" in old_vg.name:
            if not self._ride_retire_opp_rg(p, old_vg.name, "Santi On-Ride [AUTO]"):
                g.draw_cards(p, 1, reason="Santi On-Ride Draw", source_card=old_vg.name)
                g.record_stat(p, old_vg.name, "skill_activations", 1)
            g.draw_cards(p, 1, reason="Lubna On-Ride Draw", source_card=new_vg.name)
            g.record_stat(p, new_vg.name, "skill_activations", 1)

        opp = g.opponent_of(p)
        bc_u = p.rc.get("BC")
        if opp.vg_grade() >= 3 and bc_u and "ユイカ" in bc_u.card.name and not getattr(bc_u, "yuika_buff_used_turn", False):
            bc_u.yuika_buff_used_turn = True
            bc_u.power_turn += 5000
            g.record_stat(p, bc_u.card.name, "skill_activations", 1)

    def _ride_can_re_legion(self, p: PlayerState, reserve_drop_normals: int = 0) -> bool:
        trig_cnt = sum(1 for c in p.drop if c.is_trigger)
        norm_cnt = sum(1 for c in p.drop if not c.is_trigger) - reserve_drop_normals
        santi_avail = any("サンティ" in c.name and c.base_grade == 2 for c in p.deck + p.drop)
        return trig_cnt >= 2 and norm_cnt >= 2 and santi_avail

    def _ride_move_old_vg_to_soul(self, p: PlayerState, ride_c: CardInstance) -> CardInstance:
        """Places previous VG (and Legion Mate per CR 9.10.7) into Soul and rides `ride_c`."""
        old_vg = p.vc.card
        p.soul.append(old_vg)
        if getattr(p, "is_in_legion", False) and p.legion_mate:
            p.soul.append(p.legion_mate.card)
            p.legion_mate = None
            p.is_in_legion = False

        p.vc = UnitState(card=ride_c, circle="VC", rested=False)
        p.ridden_this_turn = True
        self.game.record_stat(p, ride_c.name, "ridden_or_stridden", 1)
        return old_vg

    def execute_g3_plus_normal_ride(self, p: PlayerState):
        """Normal Ride G3 Lubna from Hand; honors CR 6.4.1.3.1 Persona Ride loss while in D-Legion."""
        if p.vc is None or getattr(p, "ridden_this_turn", False) or p.vg_grade() < 3:
            return
        g3_lubnas = sorted(
            [c for c in p.hand if c.base_grade == 3 and "ルブナ" in c.name],
            key=lambda c: (-c.base_power, c.name, c.uid),
        )
        was_in_legion = getattr(p, "is_in_legion", False)
        if not g3_lubnas or (was_in_legion and not self._ride_can_re_legion(p)):
            return

        ride_c = g3_lubnas[0]
        p.hand.remove(ride_c)
        old_vg = self._ride_move_old_vg_to_soul(p, ride_c)

        if not was_in_legion and old_vg.base_grade >= 3 and old_vg.name == ride_c.name:
            p.persona_ride_active = True
            self.game.draw_cards(p, 1, reason="Persona Ride Draw", source_card=ride_c.name)
            self.game.log(f"  [Persona Ride]: Rode '{ride_c.name}' -> Persona Ride & Drew 1!")
        else:
            self.game.log(f"  [Normal Ride]: Rode '{ride_c.name}' over '{old_vg.name}'.")
        self.on_ride(p, old_vg, ride_c)

    def _ride_superior_ride_santi(self, p: PlayerState) -> bool:
        """Days of Lesson Santi [ACT](Soul/Drop): CB1 & Bind -> Superior Ride G3+ Lubna from Deck."""
        was_in_legion = getattr(p, "is_in_legion", False)
        if (
            p.vg_grade() < 3 or p.vc is None or "ルブナ" not in p.vc.card.name
            or getattr(p, "ridden_this_turn", False)
            or p.face_up_damage_count < (2 if was_in_legion else 1)
        ):
            return False

        lubnas = sorted(
            [c for c in p.deck if c.base_grade >= 3 and "ルブナ" in c.name],
            key=lambda c: (-c.base_power, c.name, c.uid),
        )
        if not lubnas:
            return False

        santis_soul = [c for c in p.soul if "レッスンの日々" in c.name]
        santis_drop = [c for c in p.drop if "レッスンの日々" in c.name]
        cand: Optional[CardInstance] = None
        if santis_soul:
            if not was_in_legion or self._ride_can_re_legion(p, 0):
                cand = santis_soul[0]
        elif santis_drop:
            opp = self.game.opponent_of(p)
            can_drop = (
                self._ride_can_re_legion(p, 1)
                if was_in_legion
                else not (opp.vg_grade() >= 3 and self._ride_can_re_legion(p, 0) and not self._ride_can_re_legion(p, 1))
            )
            if can_drop:
                cand = santis_drop[0]

        if cand is None or not self.game.pay_cb(p, 1, source_card=cand.name):
            return False

        ride_c = lubnas[0]
        (p.soul if cand in p.soul else p.drop).remove(cand)
        p.bind.append(cand)
        p.deck.remove(ride_c)
        self.game.rng.shuffle(p.deck)

        old_vg = self._ride_move_old_vg_to_soul(p, ride_c)
        self.game.record_stat(p, cand.name, "skill_activations", 1)
        self.game.log(f"  [Days of Lesson Santi [ACT]]: CB1 & Bind -> Superior Rode '{ride_c.name}'!")
        self.on_ride(p, old_vg, ride_c)
        return True

    def _ride_try_d_legion(self, p: PlayerState) -> bool:
        opp = self.game.opponent_of(p)
        if p.vc and "ルブナ" in p.vc.card.name and p.vg_grade() >= 3 and not p.is_in_legion and opp.vg_grade() >= 3:
            return self._ride_attempt_d_legion(p)
        return False

    def _ride_attempt_d_legion(self, p: PlayerState) -> bool:
        """Executes D-Legion (CR 9.10): 2 triggers + 2 normal cards from Drop -> Mate Santi on VC."""
        g = self.game
        if p.vc is None or len(p.drop) < 4:
            return False

        valid_triggers = sorted(
            [c for c in p.drop if c.is_trigger],
            key=lambda c: (-_trigger_pref(c), -c.base_power, c.name, c.uid),
        )
        non_triggers = sorted(
            [c for c in p.drop if not c.is_trigger],
            key=lambda c: (-c.base_power, -c.base_grade, c.name, c.uid),
        )
        if len(valid_triggers) < 2 or len(non_triggers) < 2:
            return False

        chosen_trigs, chosen_norms = valid_triggers[:2], non_triggers[:2]
        if not any("サンティ" in c.name and c.base_grade == 2 for c in p.deck):
            santis_drop = [c for c in non_triggers if "サンティ" in c.name and c.base_grade == 2]
            if not santis_drop:
                return False
            if santis_drop[0] not in chosen_norms:
                chosen_norms = [santis_drop[0], chosen_norms[0]]

        for rc in chosen_trigs + chosen_norms:
            if rc in p.drop:
                p.drop.remove(rc)
                p.deck.append(rc)
        g.rng.shuffle(p.deck)

        santi_search = [c for c in p.deck if "サンティ" in c.name and c.base_grade == 2]
        if not santi_search:
            return False
        mate = santi_search[0]
        p.deck.remove(mate)
        g.rng.shuffle(p.deck)

        p.is_in_legion = True
        p.legion_mate = UnitState(mate, circle="VC")
        p.legioned_this_turn = True
        p.persona_ride_active = False
        g.record_stat(p, p.vc.card.name, "skill_activations", 1)
        g.log(f"  [{p.name} D-LEGION]: '{p.vc.card.name}' + '{mate.name}'!")

        if any(p.rc.get(s) is None for s in _RG_SLOTS) and hasattr(self, "_main_call_from_top_n"):
            g.record_stat(p, mate.name, "skill_activations", 1)
            self._main_call_from_top_n(p, 7, mate.name, "Santi On-Place [AUTO](VC)", draw_on_fail=False)
        else:
            self._ride_retire_opp_rg(p, mate.name, "Santi On-Place [AUTO](VC)")
        return True

    _attempt_d_legion = _ride_attempt_d_legion
