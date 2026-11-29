"""Liciafell: Battle Phase Sequencing, On-Attack & End-of-Battle Mixin."""

from typing import List, Optional, Tuple
from core.models import CardInstance, PlayerState, UnitState

MAX_ATTACKS_PER_TURN = 6


def _battle_sort_cards(cards: List[CardInstance]) -> List[CardInstance]:
    return sorted(cards, key=lambda c: (-c.base_power, -c.base_grade, c.name, c.uid))


def _battle_pick_by_pref(cards: List[CardInstance], prefs: tuple) -> CardInstance:
    ordered = _battle_sort_cards(cards)
    for pref in prefs:
        for c in ordered:
            if pref in c.name:
                return c
    return ordered[0]


class BattlePhaseMixin:
    """Handles Liciafell 6-attack sequencing, VC on-attack, Mifa buff, and Elberina restand."""

    def pick_next_attacker_slot(self, p: PlayerState) -> Optional[str]:
        if getattr(p, "battles_this_turn", 0) >= MAX_ATTACKS_PER_TURN:
            return None

        def _standing(u: Optional[UnitState]) -> Optional[UnitState]:
            return u if (u is not None and not u.rested and not getattr(u, "cannot_attack", False)) else None

        if p.vg_grade() >= 3 and p.vg_has_name("リシアフェール"):
            total_rgs = sum(1 for u in p.rc.values() if u is not None)
            rested_rgs = sum(1 for s in ("FL", "FR", "BL", "BR") if (u := p.rc.get(s)) is not None and u.rested)
            vg_skill_pending = (
                getattr(p, "liciafell_vg_atk_turn", -1) != self.game.turn
                and p.face_up_damage_count >= 1
                and total_rgs >= 2
            )
            if _standing(p.vc) is not None and vg_skill_pending:
                if total_rgs < 4 and rested_rgs >= 2 and p.face_up_damage_count < 2:
                    return "VC"
                for s in ("FL", "FR"):
                    if _standing(p.rc.get(s)) is not None:
                        return s
                return "VC"

            if _standing(p.vc) is not None:
                return "VC"

            fl_u = _standing(p.rc.get("FL"))
            fr_u = _standing(p.rc.get("FR"))
            if fl_u is not None and fr_u is not None:
                if "エルベリーナ" in fl_u.card.name:
                    return "FR"
                if "エルベリーナ" in fr_u.card.name:
                    return "FL"

            for s in ("FR", "FL"):
                if _standing(p.rc.get(s)) is not None:
                    return s
            return None

        for s in ("FL", "FR"):
            if _standing(p.rc.get(s)) is not None:
                return s
        if _standing(p.vc) is not None:
            return "VC"
        return None

    def should_boost_attack(
        self, p: PlayerState, slot: str, attacker: UnitState, booster: UnitState
    ) -> bool:
        if booster.rested or slot not in ("VC", "FL", "FR"):
            return False
        if (
            slot in ("FL", "FR")
            and "エルベリーナ" in attacker.card.name
            and getattr(attacker, "called_by_liciafell_turn", -1) == self.game.turn
            and not attacker.used_1_per_turn.get("elberina_restand", False)
            and not getattr(attacker, "cannot_stand", False)
            and p.energy >= 3
            and self.game.get_unit_crit(p, attacker) >= 2
        ):
            opp = self.game.opponent_of(p)
            if opp is not None and opp.vg_grade() >= 3:
                return False
        return True

    def on_attack_deck(
        self,
        p: PlayerState,
        opp: PlayerState,
        attacker: UnitState,
        booster: Optional[UnitState] = None,
    ):
        if attacker is None:
            return

        if (
            attacker.circle == "VC"
            and p.vg_grade() >= 3
            and p.vg_has_name("リシアフェール")
            and getattr(p, "liciafell_vg_atk_turn", -1) != self.game.turn
            and p.face_up_damage_count >= 1
        ):
            self._battle_resolve_liciafell_vc_attack(p, attacker)

        if attacker.circle != "VC" and "ミーファ" in attacker.card.name and opp is not None and opp.vg_grade() >= 3:
            mf_drop = _battle_sort_cards([c for c in p.drop if "月華" in c.name and c.is_unit])
            if mf_drop:
                recycled = mf_drop[:2]
                for c_rec in recycled:
                    p.drop.remove(c_rec)
                    self.game.move_card_to_deck_bottom(p, c_rec)
                buff = 5000 * len(recycled)
                attacker.power_battle += buff
                self.game.record_stat(p, attacker.card.name, "skill_activations", 1)
                self.game.log(f"  [Mifa [AUTO](RC)]: Recycled {len(recycled)} -> +{buff} Power!")

    def _battle_resolve_liciafell_vc_attack(self, p: PlayerState, attacker: UnitState):
        available_rgs = [
            (s, u) for s in ("FL", "FR", "BL", "BC", "BR")
            if (u := p.rc.get(s)) is not None
        ]
        send_count = 4 if len(available_rgs) >= 4 else (2 if len(available_rgs) >= 2 else 0)
        if send_count < 2:
            return
        if not self.game.pay_cb(p, 1, source_card=attacker.card.name):
            return

        p.liciafell_vg_atk_turn = self.game.turn
        fl_u, bl_u = p.rc.get("FL"), p.rc.get("BL")
        fr_u, br_u = p.rc.get("FR"), p.rc.get("BR")
        left_open_or_rested = (fl_u is None or fl_u.rested) and (bl_u is None or bl_u.rested)
        right_both_rested = (fr_u is not None and fr_u.rested) and (br_u is not None and br_u.rested)
        target_col = ("FR", "BR") if (send_count == 2 and not left_open_or_rested and right_both_rested) else ("FL", "BL")

        slot_rank = {"FL": 0, "FR": 1, "BL": 2, "BR": 3, "BC": 4}
        sorted_rgs = sorted(
            available_rgs,
            key=lambda x: (
                0 if x[1].rested else 1,
                1 if x[0] == "BC" else 0,
                0 if x[0] in target_col else 1,
                0 if "リヴェサル" in x[1].card.name else 1,
                slot_rank[x[0]],
            ),
        )
        chosen_targets = sorted_rgs[:send_count]
        reversal_count = 0
        for s, u in chosen_targets:
            p.rc[s] = None
            p.soul.append(u.card)
            if "リヴェサル" in u.card.name:
                reversal_count += 1
                self.game.record_stat(p, u.card.name, "skill_activations", 1)

        if reversal_count > 0:
            safe_draw = min(reversal_count, max(0, len(p.deck) - 2))
            if safe_draw > 0:
                self.game.draw_cards(p, safe_draw, reason="Reversal Soul Trigger", source_card="月華忍鬼 リヴェサル")
            if p.vc is not None:
                p.vc.power_turn += 5000 * reversal_count
            self.game.log(f"  [Reversal [AUTO]]: {reversal_count} -> Drew {safe_draw}, VG +{5000 * reversal_count}!")

        can_call_count = min(2, max(0, len(p.deck) - 2))
        called_cards: List[Tuple[CardInstance, str]] = []
        if can_call_count >= 1:
            mf_deck = [c for c in p.deck if "月華" in c.name and c.is_unit and not c.is_trigger and not c.is_sentinel]
            if mf_deck:
                c1 = _battle_pick_by_pref(mf_deck, ("エルベリーナ", "チェルナーチカ", "ミーファ"))
                p.deck.remove(c1)
                called_cards.append((c1, target_col[0]))
                if can_call_count >= 2:
                    rem_mf = [
                        c for c in p.deck
                        if "月華" in c.name and c.is_unit and c.name != c1.name and not c.is_trigger and not c.is_sentinel
                    ]
                    if rem_mf:
                        c2 = _battle_pick_by_pref(rem_mf, ("リヴェサル", "ヘニエイトラック", "ヴィレア"))
                        p.deck.remove(c2)
                        called_cards.append((c2, target_col[1]))
            self.game.rng.shuffle(p.deck)

        new_units: List[UnitState] = []
        for c_card, c_slot in called_cards:
            new_u = self.game.place_unit_on_rc(
                p, c_card, c_slot, called_by_ability=True, called_by_vg=True, source_card=attacker.card.name
            )
            new_u.called_by_liciafell_turn = self.game.turn
            new_units.append(new_u)

        front_row_buff = 5000 * (send_count // 2)
        for fs in ("FL", "VC", "FR"):
            u_f = p.vc if fs == "VC" else p.rc.get(fs)
            if u_f is not None:
                u_f.power_turn += front_row_buff

        self.game.record_stat(p, attacker.card.name, "skill_activations", 1)
        self.game.log(
            f"  [Liciafell [AUTO](VC)]: Sent {send_count} RGs -> Front Row +{front_row_buff}, Called {[f'{c.name}->{s}' for c, s in called_cards]}"
        )
        for nu in new_units:
            self.on_place_rc_deck(p, nu, from_hand=False)

    def on_end_of_battle_deck(
        self,
        p: PlayerState,
        attacker: UnitState,
        booster: Optional[UnitState],
        back_slot: str,
    ):
        if attacker is None or attacker.circle not in ("FL", "FR") or p.rc.get(attacker.circle) != attacker:
            return
        opp = self.game.opponent_of(p)
        if opp is None or opp.vg_grade() < 3:
            return
        if "エルベリーナ" not in attacker.card.name:
            return
        if getattr(attacker, "called_by_liciafell_turn", -1) != self.game.turn:
            return
        if attacker.used_1_per_turn.get("elberina_restand", False) or getattr(attacker, "cannot_stand", False):
            return
        if p.energy >= 3 and self.game.pay_eb(p, 3):
            attacker.used_1_per_turn["elberina_restand"] = True
            attacker.rested = False
            if self.game.get_unit_crit(p, attacker) >= 2:
                attacker.power_turn += 10000
                attacker.crit_turn = 0
                attacker.crit_battle = 0
            self.game.record_stat(p, attacker.card.name, "skill_activations", 1)
            self.game.log(f"  [Elberina [AUTO](RC)]: EB3 -> [Stand] on {attacker.circle}!")
