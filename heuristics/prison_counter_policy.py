"""
Universal Heuristics Module: Anti-Prison Counterplay & Bail-Out Engine
======================================================================
Compliant with Bushiroad Comprehensive Rules ver. 4.45 and `agent.md`.

Official Mechanics (CR 9.9.4 & 'Galaxy Central Prison, Galactolus' Set Order):
When playing against a Brandt Gate Prison deck (e.g. Seraph Snow / Purelight),
the opponent's Set Order 'Galaxy Central Prison, Galactolus' (銀河中央監獄 ギャラクトラズ)
in the Order Zone grants the turn player the following universal abilities during their Main Phase:
1. [ACT](Order Zone): COST [Soul-Blast 1] -> Choose 1 of your imprisoned cards, and call it to (RC).
2. [ACT](Order Zone): COST [Counter-Blast 1] -> Choose 1 of your imprisoned cards, and call it to (RC).

Critical Rule Invariants (CR ver. 4.45):
- NO BAIL-OUT TO HAND: Cards in prison can NEVER be added directly to hand. Both abilities
  strictly call cards to (RC).
- STRICT 1-FOR-1 COST RATIO: 1 SB = 1 unit called to RC; 1 CB = 1 unit called to RC.
- CR 6.2 (NON-UNITS CANNOT BE CALLED TO RC): Normal Orders, Blitz Orders, and Regalis Pieces
  cannot be called to RC. Therefore, any Order cards imprisoned are trapped permanently for
  the remainder of the game.
- SENTINELS & TRIGGERS LOSE SHIELD: If called from prison, Sentinels (0 Power, 0 Shield on RC)
  and Triggers (Power 4k-5k) sit on RC and cannot be used to guard from hand.
"""

from typing import List, Optional, Tuple, Dict, Any, Set
from core.models import PlayerState, CardInstance, UnitState
from core.engine import VanguardGameEngine


class PrisonCounterPolicyMixin:
    """
    Modular Mixin providing universal anti-Prison counterplay to any DeckPolicy.
    Can be inherited by `BaseDeckPolicy` or included directly into individual policies.
    """

    def detect_opponent_prison(self, p: PlayerState) -> Tuple[bool, List[CardInstance]]:
        """
        Detects if the opponent has an active Galaxy Central Prison and returns
        the list of imprisoned cards belonging to player `p`.
        """
        opp = self.game.opponent_of(p)
        has_prison = getattr(opp, "has_prison", False)

        if not has_prison:
            # Pengecekan 1: order_area (list CardInstance)
            if hasattr(opp, "order_area") and opp.order_area:
                has_prison = any("ギャラクトラズ" in c.name or "Galactolus" in c.name for c in opp.order_area)
            # Pengecekan 2 (Fallback): order_zone (list string nama kartu)
            if not has_prison and hasattr(opp, "order_zone") and opp.order_zone:
                has_prison = any("ギャラクトラズ" in n or "Galactolus" in n for n in opp.order_zone)
            if has_prison:
                setattr(opp, "has_prison", True)

        prison_cards: List[CardInstance] = getattr(opp, "prison_cards", [])
        return has_prison, prison_cards

    def get_min_soul_reserve_against_prison(self, p: PlayerState) -> int:
        """
        Minimum Soul to reserve for the deck's own vital mechanics.
        Subclasses may override (e.g. Altmile reserves 1 for Crest bounce, Rezael reserves 1 for Divine Skill).
        """
        if any("Altmile" in n or "アルトマイル" in n for n in p.vg_names()):
            return 1
        if any("Rezael" in n or "レザエル" in n for n in p.vg_names()):
            return 1
        return 1

    def get_min_cb_reserve_against_prison(self, p: PlayerState) -> int:
        """
        Minimum face-up Counter-Blast to reserve for the deck's own vital mechanics.
        Subclasses may override (e.g. Altmile reserves 1 CB for Stride/Twin Sword).
        """
        return 1

    def select_prison_bailout_unit(
        self, p: PlayerState, prison: List[CardInstance], open_slots: List[str]
    ) -> Tuple[Optional[CardInstance], Optional[str]]:
        """
        Selects 1 unit card from prison to superior call to an open RC slot via SB1 or CB1.
        CR 6.2: Only units may be called to (RC). Order cards in prison cannot be bailed out!
        Returns (chosen_card, target_slot) or (None, None).
        """
        unit_candidates = [c for c in prison if c.is_unit]
        if not unit_candidates or not open_slots:
            return None, None

        has_open_front = any(s in ("FL", "FR") for s in open_slots)
        has_open_back = any(s in ("BL", "BR", "BC") for s in open_slots)

        # Prioritas 1: Jika baris depan kosong, utamakan G2/G3 beater normal unit
        if has_open_front:
            front_slot = next(s for s in ("FL", "FR") if s in open_slots)
            g2_beaters = [c for c in unit_candidates if c.base_grade in (2, 3) and not c.is_trigger]
            if g2_beaters:
                best_beater = max(g2_beaters, key=lambda c: (c.base_power, c.base_grade))
                return best_beater, front_slot

        # Prioritas 2: Jika baris belakang kosong, panggil G1 booster normal unit
        if has_open_back:
            back_slot = next(s for s in ("BL", "BR", "BC") if s in open_slots)
            g1_boosters = [c for c in unit_candidates if c.base_grade == 1 and not c.is_trigger]
            if g1_boosters:
                best_booster = max(g1_boosters, key=lambda c: c.base_power)
                return best_booster, back_slot

        # Prioritas 3: Panggil kandidat unit terbaik ke slot yang tersisa (non-trigger jika ada)
        target_slot = open_slots[0]
        chosen = max(unit_candidates, key=lambda c: (not c.is_trigger, c.base_power, c.base_grade))
        return chosen, target_slot

    def execute_prison_bailout(self, p: PlayerState) -> int:
        """
        Executes rule-compliant bail-out actions against opponent's Prison (CR 9.9.4 & Galactolus).
        Official abilities:
        - COST [Soul-Blast 1] -> Call 1 of your imprisoned cards to (RC).
        - COST [Counter-Blast 1] -> Call 1 of your imprisoned cards to (RC).
        Returns the total number of units successfully bailed out to RC this turn.
        """
        has_prison, prison_cards = self.detect_opponent_prison(p)
        if not has_prison or not prison_cards:
            return 0

        total_bailed = 0
        min_soul = self.get_min_soul_reserve_against_prison(p)
        min_cb = self.get_min_cb_reserve_against_prison(p)
        open_slots = [s for s in ("FL", "FR", "BL", "BR", "BC") if p.rc.get(s) is None]

        # ---------------------------------------------------------------------
        # LANGKAH 1: BAILOUT VIA SOUL-BLAST 1 (Panggil 1 Unit ke RC)
        # ---------------------------------------------------------------------
        while open_slots and prison_cards:
            # Status ancaman diperbarui secara dinamis di setiap tebusan kartu
            is_emergency = (len(prison_cards) >= 10)
            is_high_threat = (len(prison_cards) >= 6)
            front_open = any(s in ("FL", "FR") for s in open_slots)

            if is_emergency:
                can_afford_sb = (len(p.soul) >= 1)
            elif (is_high_threat or front_open) and len(p.soul) > min_soul:
                can_afford_sb = True
            elif len(p.soul) >= 3:
                can_afford_sb = True
            else:
                can_afford_sb = False

            if not can_afford_sb:
                break

            chosen_card, target_slot = self.select_prison_bailout_unit(p, prison_cards, open_slots)
            if chosen_card is None or target_slot is None:
                break

            if self.game.pay_sb(p, 1):
                prison_cards.remove(chosen_card)
                open_slots.remove(target_slot)
                total_bailed += 1
                unit = self.game.place_unit_on_rc(
                    p, chosen_card, slot=target_slot, called_by_ability=True, source_card="Galaxy Central Prison, Galactolus"
                )
                self.game.record_stat(p, "Galaxy Central Prison, Galactolus", "bailout_to_rc_sb", 1)
                self.game.log(
                    f"  ⛓️🔓 [Prison Bail-Out]: Paid SB1 -> Called '{chosen_card.name}' from Prison to {target_slot}! "
                    f"(Remaining Prison: {len(prison_cards)})"
                )
                if hasattr(self, "on_place_rc_deck"):
                    self.on_place_rc_deck(p, unit, from_hand=False)
            else:
                break

        # ---------------------------------------------------------------------
        # LANGKAH 2: BAILOUT VIA COUNTER-BLAST 1 (Panggil 1 Unit ke RC)
        # ---------------------------------------------------------------------
        while open_slots and prison_cards:
            # Status ancaman diperbarui secara dinamis di setiap tebusan kartu
            is_emergency = (len(prison_cards) >= 10)
            front_open = any(s in ("FL", "FR") for s in open_slots)

            if is_emergency and p.face_up_damage_count >= 1:
                can_afford_cb = True
            elif front_open and p.face_up_damage_count > min_cb:
                can_afford_cb = True
            else:
                can_afford_cb = False

            if not can_afford_cb:
                break

            chosen_card, target_slot = self.select_prison_bailout_unit(p, prison_cards, open_slots)
            if chosen_card is None or target_slot is None:
                break

            if self.game.pay_cb(p, 1, source_card="Galaxy Central Prison, Galactolus"):
                prison_cards.remove(chosen_card)
                open_slots.remove(target_slot)
                total_bailed += 1
                unit = self.game.place_unit_on_rc(
                    p, chosen_card, slot=target_slot, called_by_ability=True, source_card="Galaxy Central Prison, Galactolus"
                )
                self.game.record_stat(p, "Galaxy Central Prison, Galactolus", "bailout_to_rc_cb", 1)
                self.game.log(
                    f"  ⛓️🔓 [Prison Bail-Out]: Paid CB1 -> Called '{chosen_card.name}' from Prison to {target_slot}! "
                    f"(Remaining Prison: {len(prison_cards)})"
                )
                if hasattr(self, "on_place_rc_deck"):
                    self.on_place_rc_deck(p, unit, from_hand=False)
            else:
                break

        return total_bailed

    def should_conserve_rear_guards_against_prison(self, p: PlayerState) -> bool:
        """
        Heuristic check: Evaluates whether the player should refrain from overcommitting
        units to RC from hand to avoid feeding the opponent's upcoming Purelight superior ride.
        Returns True if the board already has adequate pressure and units should be preserved in hand.
        """
        has_prison, prison_cards = self.detect_opponent_prison(p)
        if not has_prison:
            return False

        opp = self.game.opponent_of(p)
        opp_g3_plus = (opp.vg_grade() >= 3)
        fl_occupied = (p.rc.get("FL") is not None)
        fr_occupied = (p.rc.get("FR") is not None)

        if opp_g3_plus and fl_occupied and fr_occupied:
            return True

        return False
