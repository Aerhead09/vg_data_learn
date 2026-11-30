"""
Cardfight!! Vanguard Simulation Environment - Core Game Engine (CR ver. 4.45)
=============================================================================
100% Rule-Compliant State Machine Engine based on Official CR ver. 4.45 (Sept 12, 2025).

Implements:
- Section 3 & 4: Player State (vanguard_damage, energy) and all 13 Official Zones.
- Section 9 & 10: Full Turn Phase Progression & Battle Sub-Steps.
- Section 11.6 & 13: Check Timing & Rule Actions.
"""

import copy
import json
import os
import random
from typing import Dict, List, Optional, Tuple, Any

import config
from core.models import CardInstance, UnitState, CardTelemetry, PlayerState, _RearGuardDict


def load_card_db() -> Dict[str, Any]:
    """Loads master card database using config resolver."""
    return config.load_card_database()

class VanguardGameEngine:

    def __init__(
        self,
        p1_profile: str,
        p2_profile: str,
        seed: Optional[int] = None,
        verbose: bool = False,
        telemetry: Optional[Dict[str, Dict[str, CardTelemetry]]] = None,
        db: Optional[Dict[str, Any]] = None,
    ):

        self.db = db if db is not None else load_card_db()

        self.cards_db = self.db["cards"]

        self.rng = random.Random(seed) if seed is not None else random.SystemRandom()

        self.verbose = verbose

        self.logs: List[str] = []

        self.uid_counter = [0]



        prof1 = self.db["deck_profiles"][p1_profile]

        prof2 = self.db["deck_profiles"][p2_profile]



        self.p1 = PlayerState("p1", p1_profile, prof1, self.cards_db, self.uid_counter)

        self.p2 = PlayerState("p2", p2_profile, prof2, self.cards_db, self.uid_counter)

        self.players = {"p1": self.p1, "p2": self.p2}



        self.turn = 0

        self.turn_player_key = "p1"

        self.phase = "SETUP"

        self.winner: Optional[str] = None

        self.win_reason: str = ""

        self.telemetry = telemetry

        self.current_battle_defender: Optional[Any] = None
        self.current_battle_attacker: Optional[Any] = None



    def log(self, msg: str):

        if self.verbose:

            try:

                print(msg)

            except UnicodeEncodeError:

                print(msg.encode('ascii', errors='replace').decode('ascii'))

        self.logs.append(msg)



    def record_stat(self, p: PlayerState, card_name: str, field_name: str, amount: int = 1):

        if not self.telemetry:

            return

        p_tel = self.telemetry.get(p.profile_key)

        if p_tel and card_name in p_tel:
            if hasattr(p_tel[card_name], field_name):
                setattr(p_tel[card_name], field_name, getattr(p_tel[card_name], field_name) + amount)
            else:
                p_tel[card_name].skill_activations += amount



    @staticmethod
    def is_overdress_active(unit: Optional[UnitState]) -> bool:
        """CR 6.8: Unit is in [overDress] state iff flagged and (when tracked) has >= 1 originalDress."""
        if unit is None or not getattr(unit, "is_overdress", False):
            return False
        if hasattr(unit, "original_dress"):
            return len(unit.original_dress) > 0
        return True

    @staticmethod
    def is_x_overdress_active(unit: Optional[UnitState]) -> bool:
        """CR 6.8: Unit is in [X-overDress] state iff flagged and (when tracked) has >= 1 originalDress."""
        if unit is None or not getattr(unit, "is_x_overdress", False):
            return False
        if hasattr(unit, "original_dress"):
            return len(unit.original_dress) > 0
        return True

    @staticmethod
    def flush_original_dress(owner: PlayerState, unit: Optional[UnitState]) -> int:
        """Moves any originalDress cards beneath `unit` to `owner.drop` and clears overDress/X-overDress state."""
        if unit is None:
            return 0
        od = getattr(unit, "original_dress", None)
        cnt = 0
        if od:
            cnt = len(od)
            owner.drop.extend(od)
            od.clear()
        if hasattr(unit, "is_x_overdress"):
            unit.is_x_overdress = False
        if hasattr(unit, "is_overdress"):
            unit.is_overdress = False
        return cnt

    def opponent_of(self, p: PlayerState) -> PlayerState:

        return self.p2 if p.key == "p1" else self.p1

    def clone_state(self, rng_seed: Optional[int] = None) -> "VanguardGameEngine":
        """
        Creates a fast, isolated deep snapshot of the live game state for shallow
        lookahead search / rollouts. Shares read-only `db`/`cards_db` references,
        disables verbose logging and telemetry, and isolates RNG and all mutable zones.
        """
        cloned = object.__new__(VanguardGameEngine)
        cloned.db = self.db
        cloned.cards_db = self.cards_db
        cloned.verbose = False
        cloned.logs = []
        cloned.telemetry = None
        cloned.uid_counter = list(self.uid_counter)
        cloned.turn = self.turn
        cloned.turn_player_key = self.turn_player_key
        cloned.phase = self.phase
        cloned.winner = self.winner
        cloned.win_reason = self.win_reason

        if rng_seed is not None:
            cloned.rng = random.Random(rng_seed)
        elif isinstance(self.rng, random.Random):
            new_rng = random.Random()
            new_rng.setstate(self.rng.getstate())
            cloned.rng = new_rng
        else:
            cloned.rng = random.Random(0)

        card_memo: Dict[int, CardInstance] = {}
        unit_memo: Dict[int, UnitState] = {}

        def _clone_card(c: Optional[CardInstance]) -> Optional[CardInstance]:
            if c is None:
                return None
            oid = id(c)
            if oid not in card_memo:
                card_memo[oid] = copy.copy(c)
            return card_memo[oid]

        def _clone_unit(u: Optional[UnitState]) -> Optional[UnitState]:
            if u is None:
                return None
            oid = id(u)
            if oid in unit_memo:
                return unit_memo[oid]
            nu = copy.copy(u)
            nu.card = _clone_card(u.card)
            nu.used_1_per_turn = dict(u.used_1_per_turn)
            if hasattr(u, "original_dress") and isinstance(u.original_dress, list):
                nu.original_dress = [_clone_card(x) for x in u.original_dress]
            unit_memo[oid] = nu
            return nu

        def _clone_player(orig_p: PlayerState) -> PlayerState:
            cp = copy.copy(orig_p)
            cp.vc = _clone_unit(orig_p.vc)
            cp.legion_mate = _clone_unit(orig_p.legion_mate)
            cp.rc = _RearGuardDict(
                cp,
                {slot: _clone_unit(u) for slot, u in orig_p.rc.items()},
            )
            cp.hearts = [_clone_card(c) for c in orig_p.hearts]
            cp.ride_deck = [_clone_card(c) for c in orig_p.ride_deck]
            cp.g_zone = [_clone_card(c) for c in orig_p.g_zone]
            cp.deck = [_clone_card(c) for c in orig_p.deck]
            cp.hand = [_clone_card(c) for c in orig_p.hand]
            cp.gc = [_clone_card(c) for c in orig_p.gc]
            cp.trigger_zone = [_clone_card(c) for c in orig_p.trigger_zone]
            cp.soul = [_clone_card(c) for c in orig_p.soul]
            cp.drop = [_clone_card(c) for c in orig_p.drop]
            cp.bind = [_clone_card(c) for c in orig_p.bind]
            cp.removed_from_fight = [_clone_card(c) for c in orig_p.removed_from_fight]
            cp.order_area = [_clone_card(c) for c in orig_p.order_area]
            cp.prison_cards = [_clone_card(c) for c in orig_p.prison_cards]
            cp.damage = [
                {"card": _clone_card(d["card"]), "face_up": bool(d["face_up"])}
                for d in orig_p.damage
            ]
            cp.order_zone = list(orig_p.order_zone)
            cp.crest_zone = list(orig_p.crest_zone)
            cp.crimson_moon_markers = set(orig_p.crimson_moon_markers)
            cp.drawn_set_this_game = set(orig_p.drawn_set_this_game)
            cp.armed_left = _clone_card(orig_p.armed_left)
            cp.armed_right = _clone_card(orig_p.armed_right)
            if hasattr(orig_p, "regress_gauges") and isinstance(orig_p.regress_gauges, list):
                cp.regress_gauges = [_clone_card(c) for c in orig_p.regress_gauges]
            if getattr(orig_p, "protected_bounce_target", None) is not None:
                pbt = orig_p.protected_bounce_target
                cp.protected_bounce_target = (
                    _clone_unit(pbt) if isinstance(pbt, UnitState) else pbt
                )
            if isinstance(getattr(orig_p, "policy_params", None), dict):
                cp.policy_params = dict(orig_p.policy_params)
            return cp

        cloned.p1 = _clone_player(self.p1)
        cloned.p2 = _clone_player(self.p2)
        cloned.players = {"p1": cloned.p1, "p2": cloned.p2}
        cloned.current_battle_attacker = _clone_unit(self.current_battle_attacker)
        cloned.current_battle_defender = _clone_unit(self.current_battle_defender)
        return cloned



    # =========================================================================

    # CR SECTION 13: RULE ACTIONS & CHECK TIMING (11.6.1)

    # =========================================================================

    def check_timing(self) -> bool:

        """

        CR 11.6.1: Check timing resolves Rule Actions (Section 13) first.

        Returns True if the game has ended, False otherwise.

        """

        if self.winner is not None:

            return True



        # 13.13: Excess Energy Cap (10 max with Energy Generator)

        for p in (self.p1, self.p2):

            if "Energy Generator" in p.crest_zone and p.energy > 10:

                p.energy = 10



        # 13.2: Losing the Game Checks

        for p in (self.p1, self.p2):

            opp = self.opponent_of(p)

            if len(p.damage) >= 6:

                self.winner = opp.key

                self.win_reason = f"{p.name} reached {len(p.damage)} Damage (CR 13.2.2)"

                self.log(f"🏆 [GAME OVER] {opp.name} WINS! ({self.win_reason})")

                return True

            if len(p.deck) == 0:

                self.winner = opp.key

                self.win_reason = f"{p.name} decked out (0 cards in Deck Zone, CR 13.2.3)"

                self.log(f"🏆 [GAME OVER] {opp.name} WINS! ({self.win_reason})")

                return True

            if p.vc is None and not p.hearts and not p.soul:

                self.winner = opp.key

                self.win_reason = f"{p.name} has no Vanguard and no Soul (CR 13.2.4)"

                self.log(f"🏆 [GAME OVER] {opp.name} WINS! ({self.win_reason})")

                return True



        return False



    # =========================================================================

    # ZONE MOVEMENT HELPERS (INCLUDING CR 4.18.4 RIDE DECK REPLACEMENT)

    # =========================================================================

    def move_card_to_deck_bottom(self, p: PlayerState, card: CardInstance):

        """

        CR 4.18.4: When a card that was in the ride deck would move to the main deck,

        it is moved to the ride deck zone face up instead.

        """

        if card.from_ride_deck:

            card.face_up = True

            p.ride_deck.append(card)

            self.log(f"  [CR 4.18.4] '{card.name}' returned face-up to Ride Deck Zone.")

        else:

            card.face_up = False

            p.deck.append(card)



    def draw_cards(self, p: PlayerState, count: int, reason: str = "Rule", source_card: Optional[str] = None) -> List[CardInstance]:

        drawn = []

        for _ in range(count):

            if self.check_timing():

                break

            c = p.deck.pop(0)

            p.hand.append(c)

            drawn.append(c)

            p.drawn_set_this_game.add(c.name)

            self.record_stat(p, c.name, "total_drawn", 1)

            if source_card:

                self.record_stat(p, source_card, "cards_drawn_by_skill", 1)

            self.check_timing()

        if drawn:

            self.log(f"  [{p.name} Draw ({reason})]: +{[c.name for c in drawn]} (Hand={len(p.hand)}, Deck={len(p.deck)})")

        return drawn



    def can_pay_cb(self, p: PlayerState, count: int) -> bool:
        return p.face_up_damage_count >= count

    def pay_cb(self, p: PlayerState, count: int, source_card: Optional[str] = None) -> bool:

        if p.face_up_damage_count < count:

            return False

        flipped = 0

        for d in p.damage:

            if d["face_up"] and flipped < count:

                d["face_up"] = False

                flipped += 1

        if count > 0:

            self.log(f"  [{p.name} COST]: Counter-Blast ({count}) (Open CB left: {p.face_up_damage_count})")

        return True



    def counter_charge(self, p: PlayerState, count: int, source_card: Optional[str] = None):

        flipped = 0

        for d in p.damage:

            if not d["face_up"] and flipped < count:

                d["face_up"] = True

                flipped += 1

        if flipped > 0:

            if source_card:

                self.record_stat(p, source_card, "counter_charged", flipped)

            self.log(f"  [{p.name} CC]: Counter-Charged ({flipped}) (Open CB: {p.face_up_damage_count})")



    def pay_sb(self, p: PlayerState, count: int, exclude_names: Optional[List[str]] = None) -> bool:

        if len(p.soul) < count:

            return False

        exclude_names = exclude_names or []

        candidates = [c for c in p.soul if not any(ex in c.name for ex in exclude_names)]

        if len(candidates) < count:

            candidates = list(p.soul)

        chosen = candidates[:count]

        for c in chosen:

            p.soul.remove(c)

            p.drop.append(c)

        self.log(f"  [{p.name} COST]: Soul-Blast ({count}) -> {[c.name for c in chosen]}")

        return True



    def pay_eb(self, p: PlayerState, count: int) -> bool:

        if p.energy < count:

            return False

        p.energy -= count

        self.log(f"  [{p.name} COST]: Energy-Blast ({count}) (Energy left: {p.energy})")

        return True



    def discard_from_hand(self, p: PlayerState, card: CardInstance, reason: str = "Cost"):

        if card in p.hand:

            p.hand.remove(card)

            self.record_stat(p, card.name, "discarded_for_cost", 1)

            if card.is_pseudo_ticket:

                # CR 3.10.2 / 4.19: Tickets/Tokens cease to exist when leaving designated zone

                self.log(f"  [{p.name} Discard ({reason})]: '{card.name}' [Ticket Ceases to Exist per CR 3.10.2]")

                return

            p.drop.append(card)

            self.log(f"  [{p.name} Discard ({reason})]: '{card.name}'")

            # Check G3 Knight of Great Spear Stride discard trigger

            if "Stride" in reason and card.name == "G3 Knight of Great Spear (G2 in Deck/Drop)":

                self.record_stat(p, card.name, "skill_activations", 1)

                self.draw_cards(p, 1, reason="Great Spear Stride Discard [AUTO]", source_card=card.name)



            is_turn_player = (p.key == self.turn_player_key)

            # Check G2 Shuura DZ-BT17 discard auto-draw
            if "燼華のドラグリッター シュウラ" in card.name and is_turn_player:
                if p.energy >= 3:
                    self.pay_eb(p, 3)
                    self.draw_cards(p, 1, reason="Shuura DZ-BT17 Discard [AUTO]", source_card=card.name)
                    self.record_stat(p, card.name, "skill_activations", 1)
                elif len(p.soul) >= 1:
                    self.pay_sb(p, 1)
                    self.draw_cards(p, 1, reason="Shuura DZ-BT17 Discard [AUTO]", source_card=card.name)
                    self.record_stat(p, card.name, "skill_activations", 1)

            # Check G2 Exalted Dragon discard-to-RC skill

            if (

                ("Exalted Dragon" in card.name or "イグゾールテッド" in card.name)

                and is_turn_player

                and p.vg_grade() >= 2

                and len(p.soul) >= 1

            ):

                open_rcs = [s for s in ("FL", "FR", "BL", "BR", "BC") if p.rc[s] is None]

                if open_rcs:

                    if self.phase == "BATTLE":

                        open_back = [s for s in ("BL", "BR", "BC") if p.rc[s] is None]

                        target_s = open_back[0] if open_back else open_rcs[0]

                    else:

                        open_front = [s for s in ("FL", "FR") if p.rc[s] is None]

                        target_s = open_front[0] if open_front else open_rcs[0]



                    if self.pay_sb(p, 1):

                        p.drop.remove(card)

                        new_u = self.place_unit_on_rc(p, card, target_s, called_by_ability=True, source_card=card.name)

                        if self.phase == "BATTLE":

                            new_u.cannot_attack = True

                        self.record_stat(p, card.name, "skill_activations", 1)

                        self.log(

                            f"  🐉 [Exalted Dragon [AUTO]]: Paid SB1 on discard -> Called to {target_s}!"

                            + (" (Cannot attack this turn)" if self.phase == "BATTLE" else "")

                        )



    def place_unit_on_rc(

        self,

        p: PlayerState,

        card: CardInstance,

        slot: str,

        called_by_ability: bool = False,

        called_by_vg: bool = False,

        called_by_altmile: bool = False,

        source_card: Optional[str] = None,

    ) -> UnitState:

        """

        Places a Unit card onto RC[slot], handling CR 13.3.5 Overloaded Circle Retire

        and checking Crest: Blue Sky Knight, Altmile [AUTO][1/Turn] bounce!

        """

        assert card.is_unit, f"CR 6.2 Violation: Cannot call non-unit '{card.name}' ({card.card_type}) to RC!"

        old_unit = p.rc.get(slot)

        retired_g2_card: Optional[CardInstance] = None



        if old_unit is not None:

            # CR 11.9.6.1.2: Check grade while on the field (base_grade)

            was_grade_2_on_field = (old_unit.card.base_grade == 2)

            if "Token" not in old_unit.card.card_type:

                p.drop.append(old_unit.card)

                for od_c in list(getattr(old_unit, "original_dress", [])):
                    p.drop.append(od_c)
                if hasattr(old_unit, "original_dress"):
                    old_unit.original_dress.clear()

                self.log(f"  [CR 13.3.5 Overload Retire]: '{old_unit.card.name}' on {slot} retired to Drop.")

            else:

                self.log(f"  [CR 13.3.5 Overload Retire]: Token '{old_unit.card.name}' on {slot} ceased to exist.")

            if was_grade_2_on_field:

                retired_g2_card = old_unit.card



        new_unit = UnitState(

            card=card,

            circle=slot,

            rested=False,

            called_this_turn=True,

            called_by_ability=called_by_ability,

            called_by_vg_ability=called_by_vg,

            called_by_altmile_ability=called_by_altmile,

        )

        p.rc[slot] = new_unit

        if called_by_ability:

            p.unit_placed_by_ability_this_turn = True

        self.record_stat(p, card.name, "called_to_rc", 1)

        if source_card:

            self.record_stat(p, source_card, "units_called_by_skill", 1)



        self.log(f"  [{p.name} Call -> {slot}]: '{card.name}'" + (" (by ability)" if called_by_ability else ""))



        # Check Crest: Blue Sky Knight, Altmile [AUTO][1/Turn] Overcall Bounce!

        if (

            p.has_altmile_crest

            and not p.crest_altmile_bounce_used_turn

            and called_by_altmile

            and retired_g2_card is not None

            and retired_g2_card in p.drop

        ):

            p.crest_altmile_bounce_used_turn = True

            p.drop.remove(retired_g2_card)

            p.hand.append(retired_g2_card)

            self.log(

                f"  ✨ [Crest: Blue Sky Knight, Altmile [AUTO][1/Turn]]: Overcalled Grade 2 '{retired_g2_card.name}' "

                f"on {slot} by Altmile ability -> Returned '{retired_g2_card.name}' from Drop to Hand!"

            )



        return new_unit



    # =========================================================================

    # CR SECTION 11.11: CONTINUOUS POWER, CRIT, & SHIELD CALCULATION

    # =========================================================================

    def get_unit_power(self, p: PlayerState, unit: UnitState, is_turn_player: bool) -> int:

        """

        CR 11.11: Calculates exact dynamic power of a unit on VC or RC.

        """

        c = unit.card

        base = c.base_power



        # 1. Crest: Blue Sky Knight, Altmile / Crest: Chronojet Dragon / Chrono Icon -> G3 original power becomes 13000
        if p.has_altmile_crest and c.base_grade == 3 and "Altmile" in c.name:
            base = 13000
        elif (p.has_chronojet_crest or p.has_chrono_icon) and c.base_grade == 3 and ("Chronojet" in c.name or "クロノジェット" in c.name):
            base = 13000

        # 2. Stride Heart Power Inheritance (CR 6.4.1.4.2)
        if unit.circle == "VC" and p.hearts:
            heart = p.hearts[0]
            h_power = heart.base_power
            if p.has_altmile_crest and heart.base_grade == 3 and "Altmile" in heart.name:
                h_power = 13000
            elif (p.has_chronojet_crest or p.has_chrono_icon) and heart.base_grade == 3 and ("Chronojet" in heart.name or "クロノジェット" in heart.name):
                h_power = 13000
            base += h_power

        # 2b. D-Legion Combined Power (CR 9.10 / CR 10.4.1.12.1)
        # Combined power applies ONLY while the Vanguard is attacking (is_turn_player=True)!
        if is_turn_player and unit.circle == "VC" and getattr(p, "is_in_legion", False) and getattr(p, "legion_mate", None) is not None:
            base += p.legion_mate.card.base_power

        total = base + unit.power_turn + unit.power_battle

        # 3. Front Row Continuous Modifiers during Turn Player's turn
        is_front_row = unit.circle in ("FL", "VC", "FR")
        if is_turn_player:
            # Persona Ride (CR 7.15.1.4.2): +10000 to all units in front row
            if p.persona_ride_active and is_front_row:
                total += 10000

            # Crest: Blue Sky Knight, Altmile [CONT]: +5000 per face-up card in G-Zone to front row
            if p.has_altmile_crest and p.vg_grade() >= 3 and p.vg_has_name("Altmile") and is_front_row:
                total += 5000 * p.g_zone_face_up_count

            # Crest: Chronojet Dragon [CONT]: +5000 per face-up card in G-Zone to front row
            if p.has_chronojet_crest and p.vg_grade() >= 3 and (p.vg_has_name("Chronojet") or p.vg_has_name("クロノジェット") or p.vg_has_name("ネクステージ") or p.vg_has_name("フェイトライダー") or p.vg_has_name("ミステリーフレア")) and is_front_row:
                total += 5000 * p.g_zone_face_up_count

            # Chronojet Dragon (DZ-SS16 Chrono Icon) [CONT](VC/Heart):
            # During your turn, 1+ face-up G -> front row +5000; 3+ face-up G -> +10000 instead of +5000
            elif not p.has_chronojet_crest and is_front_row and (
                p.vg_has_name("Chronojet")
                or p.vg_has_name("クロノジェット")
                or p.vg_has_name("ネクステージ")
                or p.vg_has_name("フェイトライダー")
                or p.vg_has_name("ミステリーフレア")
                or (p.hearts and any("クロノジェット" in h.name or "Chronojet" in h.name for h in p.hearts))
            ):
                if p.g_zone_face_up_count >= 3:
                    total += 10000
                elif p.g_zone_face_up_count >= 1:
                    total += 5000



            # G3 Blue Sky Knight, Altmile [CONT](VC) GB2 (only when on VC, not Heart!)

            if p.vc and p.vc.card.name == "G3 Blue Sky Knight, Altmile" and p.gb_count >= 2 and is_front_row:

                total += 5000



            # G4 Aerial Divine Knight, Altmile [CONT](VC) GB2: 2+ G2 rear-guards -> Front Row +5000

            if p.vc and p.vc.card.name == "G4 Aerial Divine Knight, Altmile" and p.gb_count >= 2 and is_front_row:

                g2_rgs = sum(1 for u in p.rc.values() if u is not None and u.card.base_grade == 2)

                if g2_rgs >= 2:

                    total += 5000



            # G4 Miracle of the Moon, Rezael Veritas [CONT](VC): All your units get +5000

            if p.vc and p.vc.card.name == "G4 Miracle of the Moon, Rezael Veritas":

                total += 5000



            # Token: Gate of the Moon [CONT](Order Zone): Phantasm True Beast RGs called by ability this turn get +5000

            if (

                p.has_gate_of_the_moon

                and unit.circle != "VC"

                and "Phantasm True Beast" in c.name

                and unit.called_this_turn

                and unit.called_by_ability

            ):

                total += 5000



            # Erosion Fantôme Cage [CONT](Order Zone): G3 units with "Mirage" on RC with Crimson Moon marker get +5000
            if p.has_erosion_fantome_cage and unit.circle in p.crimson_moon_markers and ("幻影" in c.name or "Mirage" in c.name or "Fantôme" in c.name):
                total += 5000

            # Estacion Kachidoki [AUTO](VC): Offense Mode gives Front Row +5000 during your turn
            if is_front_row and getattr(p, "estacion_mode", None) == "offense" and p.vg_has_name("華馳弩樹"):
                total += 5000

            # Blast Token [CONT](RC): During your turn, if VG is G3+, each 3 Plant Gauges -> Front Row +5000
            if (
                is_front_row
                and p.vg_grade() >= 3
                and any(u is not None and "舞羅主疾" in u.card.name for u in p.rc.values())
            ):
                gauge_cnt = getattr(p, "plant_gauge_count", 0)
                if gauge_cnt >= 3:
                    total += (gauge_cnt // 3) * 5000

            # G3 King of Knights, Alfred (Aichi) [CONT](VC): During your turn, +2000 for each of your Rear-Guards
            if unit.circle == "VC" and c.name == "G3 King of Knights, Alfred (Aichi)":
                total += 2000 * p.rg_count

            # Stravairina [CONT](Front Row RC): During your turn in X-overDress, +10000 self and +10000 to Nirvana VC
            if unit.circle == "VC" and p.vg_has_name("ニルヴァーナ"):
                if any(
                    (u_f := p.rc.get(fs)) is not None
                    and "ストラヴェルリーナ" in u_f.card.name
                    and self.is_x_overdress_active(u_f)
                    for fs in ("FL", "FR")
                ):
                    total += 10000

            if unit.circle in ("FL", "FR") and "ストラヴェルリーナ" in c.name and self.is_x_overdress_active(unit):
                total += 10000

            # Sealed Blaze Sword, Dyaava [AUTO](VC): Grants "[CONT](VC): All of your front row units get [Power]+5000." until end of turn (stacks if armed multiple times)
            dyaava_cnt = getattr(p, "dyaava_front_buff_count", 1 if getattr(p, "dyaava_front_buff_turn", False) else 0)
            if is_front_row and dyaava_cnt > 0:
                total += 5000 * dyaava_cnt

        # Estacion Kachidoki [AUTO](VC): Defense Mode gives Front Row +5000 during opponent's turn
        if not is_turn_player and is_front_row and getattr(p, "estacion_mode", None) == "defense":
            total += 5000

        # 3.5 Unit-specific [CONT](VC/RC) abilities
        # Vortex Dragon [CONT](VC/RC): +10000 during your turn if VG has Kai icon, opp VG is G3+, and (VG attacked 2+ times or opp RG retired)
        if "ボーテックス" in c.name and is_turn_player and p.vg_has_kai_icon():
            opp = self.opponent_of(p)
            if opp.vg_grade() >= 3 and (getattr(p, "vg_attack_count_turn", 0) >= 2 or getattr(p, "opp_rg_retired_this_turn", False)):
                total += 10000

        # 4. Unit-specific [CONT](RC) abilities

        if unit.circle != "VC":

            # G2 Livarot & G2 Twin Sword: +5000 on BOTH turns if G-Zone has 2+ face-up

            if c.name in ("G2 Knight of Absolute Blade, Livarot", "G2 Knight of Twin Sword (10k Shield)"):

                if p.g_zone_face_up_count >= 2:

                    total += 5000



            # G3 Knight of Great Spear [CONT](RC) GB1: +5000 on your turn

            if c.name == "G3 Knight of Great Spear (G2 in Deck/Drop)" and is_turn_player and p.gb_count >= 1:

                total += 5000



            # G3 Solitary Knight, Gancelot [CONT](RC): During your turn, if G-Zone is empty and Blaster Blade in Soul/RC -> +10000 Power

            if (

                c.name == "G3 Solitary Knight, Gancelot"

                and is_turn_player

                and len(p.g_zone) == 0

                and p.has_blaster_blade_in_soul_or_rc()

            ):

                total += 10000



            # G2 Blaster Blade (Aichi) [CONT](RC): During your turn, if VG is G3+ with Aichi Icon -> +5000 Power

            if (

                c.name == "G2 Blaster Blade (Aichi)"

                and is_turn_player

                and p.vg_grade() >= 3

                and p.vg_has_aichi_icon()

            ):

                total += 5000



            # DZ-BT17/002 Ashen Flower Shuura [CONT](RC): +5000 if VG is G3+ Varga (active on both turns)
            if "燼華のドラグリッター シュウラ" in c.name and p.vg_grade() >= 3 and any("ヴァルガ" in n for n in p.vg_names()):
                total += 5000

            # Berserk Dragon [CONT](RC): +5000 during your turn if VG is G3+
            if "バーサーク・ドラゴン" in c.name and is_turn_player and p.vg_grade() >= 3:
                total += 5000

            # Santi [CONT](RC): +5000 if VG is G3+ Lubna (active on both turns)
            if "サンティ" in c.name and p.vg_grade() >= 3 and any("ルブナ" in n for n in p.vg_names()):
                total += 5000

            # Serjean [AUTO](RC): +5000 when attacking if VG is G3+
            if "セルジャーン" in c.name and is_turn_player and p.vg_grade() >= 3:
                total += 5000

            # Liael=Odium [CONT](VC): Front row rear-guards get +5000 per '因果歪曲・断罪' in Regress Gauges during turn
            if is_turn_player and is_front_row and unit.circle != "VC" and any("オディウム" in n or "アニムス" in n or "Odium" in n for n in p.vg_names()):
                distorted_count = sum(1 for gc in getattr(p, "regress_gauges", []) if ("断罪" in gc.name or "Distorted" in gc.name))
                if distorted_count > 0:
                    total += distorted_count * 5000

            # Estacion Ignacio [CONT](RC): +5000 if VG has Estacion and Blast Token is present
            if "夏烈のイグナシオ" in c.name and p.vg_has_name("エスタシオン") and any(u is not None and "舞羅主疾" in u.card.name for u in p.rc.values()):
                total += 5000

            # Liciafell Elberina [CONT](RC): +5000 during your turn if VG is G3+ Liciafell
            if "エルベリーナ" in c.name and is_turn_player and p.vg_grade() >= 3 and any("リシアフェール" in n for n in p.vg_names()):
                total += 5000

            # Liciafell Chernarchka [CONT](RC/GC): +5000 on BOTH turns if VG is G3+ Liciafell
            if "チェルナーチカ" in c.name and p.vg_grade() >= 3 and any("リシアフェール" in n for n in p.vg_names()):
                total += 5000

            # G1 Touen [CONT](RC): +5000 on your turn if VG is G3+ Varga
            if "ブレイズザンバー" in c.name and is_turn_player and p.vg_grade() >= 3 and any("ヴァルガ" in n for n in p.vg_names()):
                total += 5000

            # G1 Wingal (Aichi) [CONT](RC): When boosting 'Blaster Blade' -> +5000 Power

            if c.name == "G1 Wingal (Aichi)" and is_turn_player and unit.circle in ("BL", "BC", "BR"):

                front_u = p.vc if unit.circle == "BC" else p.rc.get("FL" if unit.circle == "BL" else "FR")

                if front_u is not None and "Blaster Blade" in front_u.card.name:

                    total += 5000



            # G1 Felax [CONT](RC): +2000 on your turn with Altmile Crest

            if c.name == "G1 Knight of Thin Moon, Felax" and is_turn_player and p.has_altmile_crest:

                total += 2000



            # G1 Sicilus [CONT](RC) GB1: +2000 on your turn

            if c.name == "G1 Laurel Knight, Sicilus" and is_turn_player and p.gb_count >= 1:

                total += 2000



            # G1 Cerrgaon [CONT](RC): +5000 on your turn if played Order or more RGs than opponent

            if (c.name == "G1 Cerrgaon" or "せるがおん" in c.name or "Cerrgaon" in c.name) and is_turn_player:

                opp = self.opponent_of(p)

                if p.orders_played_this_turn > 0 or p.rg_count > opp.rg_count:

                    total += 5000



            # Sealed Blaze Dragon, Namorkahr Anui [CONT](RC): +2000 on BOTH turns if VG armed with 2+ cards
            if "ナモーカール" in c.name and getattr(p, "armed_count", 0) >= 2:
                total += 2000

            # G1 Dissection Angel [CONT](RC): +2000 on BOTH turns if opponent VG is G3+

            if c.name == "G1 Dissection Angel" or "ディセクション" in c.name:

                opp = self.opponent_of(p)

                if opp.vg_grade() >= 3:

                    total += 2000

            # Knight of the Distant Bow, Almov [AUTO](RC) turn buff: front-row RGs +5000 per activation
            if is_turn_player and unit.circle in ("FL", "FR") and getattr(p, "almov_front_rg_buff_count", 0) > 0:
                total += 5000 * p.almov_front_rg_buff_count

            # Knight of Glistening Blade, Religeal [CONT](RC): +5000 (+10000 if Gabwelius on RC or Bind)
            if is_turn_player and ("レリジアル" in c.name or "Religeal" in c.name):
                if p.vg_grade() >= 3 and (p.vg_has_name("リィエル") or p.vg_has_name("Liael")):
                    has_gab = any(
                        u_rc is not None and ("ガブエリウス" in u_rc.card.name or "Gabwelius" in u_rc.card.name)
                        for u_rc in p.rc.values()
                    ) or any("ガブエリウス" in b.name or "Gabwelius" in b.name for b in p.bind)
                    total += 10000 if has_gab else 5000

            # 銀鍵の魔法 キキィル [CONT](RC): +10000 during your turn if same card name is in bind zone
            if is_turn_player and "キキィル" in c.name:
                if any(b.name == c.name for b in p.bind):
                    total += 10000

            # ぐらがおん [CONT](RC): +5000 if a unit was placed by a VG with [Divine Skill] this turn
            if "ぐらがおん" in c.name and getattr(p, "unit_placed_by_divine_vg_this_turn", False):
                total += 5000

        return total



    def get_unit_crit(self, p: PlayerState, unit: UnitState) -> int:

        crit = 1 + unit.crit_turn + unit.crit_battle

        # G3 King of Knights, Alfred (Aichi) [CONT](VC): 4+ RGs and Persona Rode this turn -> Crit +1

        if (

            unit.circle == "VC"

            and unit.card.name == "G3 King of Knights, Alfred (Aichi)"

            and p.rg_count >= 4

            and p.persona_ride_active

        ):

            crit += 1

        # G3 Solitary Knight, Gancelot [CONT](RC): G-Zone empty & Blaster Blade in Soul/RC -> Crit +1

        if (

            unit.circle != "VC"

            and unit.card.name == "G3 Solitary Knight, Gancelot"

            and len(p.g_zone) == 0

            and p.has_blaster_blade_in_soul_or_rc()

        ):

            crit += 1

        return crit



    def get_unit_drive(self, p: PlayerState, unit: UnitState) -> int:

        if unit.circle != "VC":
            if getattr(p, "amartinoa_ot_active_turn", False):
                return max(1, unit.drive_turn)
            return max(0, unit.drive_turn)

        c = unit.card

        base_drive = 1

        if "Triple Drive" in c.card_type or c.base_grade >= 4 or "セラス・ピュアライト" in c.name:

            base_drive = 3

        elif p.vg_has_name("ニルヴァーナ") and any(
            (u_f := p.rc.get(fs)) is not None
            and "ストラヴェルリーナ" in u_f.card.name
            and self.is_x_overdress_active(u_f)
            for fs in ("FL", "FR")
        ):

            base_drive = 3

        elif c.base_grade >= 3:

            base_drive = 2

        extra_cont_drive = 0

        # G3 King of Knights, Alfred (Aichi) [CONT](VC): 3+ RGs -> Drive +1 (note: modifier, not Triple Drive icon!)

        if c.name == "G3 King of Knights, Alfred (Aichi)" and p.rg_count >= 3:

            extra_cont_drive += 1

        return max(0, base_drive + unit.drive_turn + extra_cont_drive)



    def can_unit_boost(self, p: PlayerState, unit: UnitState) -> bool:

        if unit.card.base_grade in (0, 1):

            return True

        if unit.card.name == "G2 Flower Rain Angel" and p.vg_grade() >= 3 and p.vg_has_name("Rezael"):

            return True

        if p.has_erosion_fantome_cage and unit.card.is_unit and ("幻影" in unit.card.name or "Mirage" in unit.card.name or "Fantôme" in unit.card.name):

            return True

        if ("Exalted Dragon" in unit.card.name or "イグゾールテッド" in unit.card.name) and p.unit_placed_by_ability_this_turn:

            return True

        # G2 Belligeacro gains Boost when VG is G3+
        if "ベリジェアクロ" in unit.card.name and p.vg_grade() >= 3:
            return True

        # G2 Higana gains Boost when VG is G3+ (DZ-LBT03/018)
        if "ヒガナ" in unit.card.name and p.vg_grade() >= 3:
            return True

        # G2 Garna Vairina [CONT](RC): Gains Boost if opp VG is G3+ and in X-overDress state
        if "ガルナヴェルリーナ" in unit.card.name and self.is_x_overdress_active(unit):
            if self.opponent_of(p).vg_grade() >= 3:
                return True

        return False



    def can_unit_intercept(self, p: PlayerState, unit: UnitState) -> bool:

        if getattr(unit, "cannot_intercept", False):
            return False

        if unit.card.base_shield == 0 and ("Ace" in unit.card.card_type or "Ace" in unit.card.name):

            return False

        if unit.card.base_grade == 2:

            return True

        if unit.card.name == "G3 Phantasm True Beast of Twin Skies, Freivulvz" and p.has_gate_of_the_moon:

            return True

        # Under 泡沫結界・幻影侵蝕, all normal units with <Mirage> (other than Zerith Mirazh) gain Intercept

        if p.has_erosion_fantome_cage and unit.card.is_unit and ("幻影" in unit.card.name or "Mirage" in unit.card.name or "Fantôme" in unit.card.name) and not ("幻創" in unit.card.name or "Mirazh" in unit.card.name):

            return True

        # Nexloto gains Intercept if VG has <Mirage>

        if ("ネクスロト" in unit.card.name or "Nexloto" in unit.card.name) and any("幻影" in n or "Mirage" in n or "幻創" in n or "Mirazh" in n for n in p.vg_names()):

            return True

        # Henieytrack gains Intercept if VG has <Fantôme> / Liciafell
        if ("ヘニエイトラック" in unit.card.name or "Henieytrack" in unit.card.name) and any("幻影" in n or "Fantôme" in n or "リシアフェール" in n for n in p.vg_names()):
            return True

        return False



    def get_card_shield_value(self, defender: PlayerState, attacker: PlayerState, card: CardInstance, from_hand: bool = True) -> int:

        """Calculates effective shield of a unit card when placed on GC."""

        shield = card.base_shield

        if card.name == "G2 Knight of Twin Sword (10k Shield)" and defender.has_altmile_crest:

            shield += 5000

        elif card.name == "G3 Phantasm True Beast of Twin Skies, Freivulvz":

            shield += 10000

        elif card.name == "G3 Soul Saver Dragon (Aichi)" and defender.vg_has_aichi_icon():

            shield += 10000

        elif (card.name == "G0 Effect Front Trigger (20k Shield)" or "狂乱の令嬢" in card.name or "アルパック" in card.name or "明導ヒカリ" in card.name) and attacker.vg_grade() >= 3:

            shield += 5000

        elif card.name == "G0 Effect Draw Trigger (Idylon 20k)" and attacker.vg_grade() >= 3 and defender.energy >= 2:

            shield += 15000

        elif "リード・ラビット" in card.name:

            if (attacker.vg_grade() >= 3 or defender.vg_grade() <= attacker.vg_grade()) and (defender.energy >= 2 or len(defender.soul) >= 1):

                shield += 15000

            elif defender.energy >= 2 or len(defender.soul) >= 1:

                shield += 10000

        elif "アシェル" in card.name and (attacker.battles_this_turn >= 2 or attacker.vg_restood_this_battle_phase):

            shield += 10000

        elif "ネクスロト" in card.name and attacker.vg_grade() >= 3 and len(defender.soul) >= 1:

            shield += 5000

        elif "ミスバーフ" in card.name:
            if (attacker.vg_grade() >= 3 or defender.vg_grade() <= attacker.vg_grade()) and (defender.energy >= 2 or len(defender.soul) >= 1):
                shield += 15000
            elif defender.energy >= 2 or len(defender.soul) >= 1:
                shield += 10000
        elif "チェルナーチカ" in card.name and any("リシアフェール" in n for n in defender.vg_names()):
            shield += 5000
        elif "パペティアー" in card.name:
            if (attacker.vg_grade() >= 3 or defender.vg_grade() <= attacker.vg_grade()) and (defender.energy >= 2 or len(defender.soul) >= 1):
                shield += 15000
            elif defender.energy >= 2 or len(defender.soul) >= 1:
                shield += 10000
        elif "バリフ" in card.name and (defender.has_chronojet_crest or defender.has_chrono_icon or defender.vg_has_name("クロノ")):
            shield += 10000
        elif "ノクタルジオ" in card.name and (defender.vg_grade() >= 4 or any(c.base_grade >= 4 for c in defender.hand)):
            shield += 15000
        elif "スモークギア" in card.name and defender.gb_count >= 1:
            shield += 5000
        elif "ボーテックス" in card.name and defender.vg_has_kai_icon():
            shield += 10000
        elif "カレット" in card.name:
            if (attacker.vg_grade() >= 3 or defender.vg_grade() <= attacker.vg_grade()) and (defender.energy >= 2 or len(defender.soul) >= 1):
                shield += 15000
            elif defender.energy >= 2 or len(defender.soul) >= 1:
                shield += 10000
        elif "ヒガナ" in card.name and defender.vc and ("ルブナ" in defender.vc.card.name or any("ルブナ" in n for n in defender.vg_names())):
            shield += 5000
        elif "I Won What I Wanted!" in card.name:
            shield = 15000
            if attacker.persona_ride_active:
                shield += 5000
        elif "祭禮" in card.name or "炎麗剣舞" in card.name:
            shield = 15000
            if attacker.persona_ride_active:
                shield += 5000
        elif "雪舞う夜空に祝いの歌を" in card.name:
            shield = 10000
            att_unit = getattr(self, "current_battle_attacker", None)
            if att_unit and att_unit.circle != "VC":
                shield = 20000
            if getattr(defender, "vg_hit_this_turn", False):
                shield = 30000
        elif "アン・ムーナ" in card.name:
            if len(getattr(defender, "regress_gauges", [])) >= 3:
                shield += 10000
            elif getattr(defender, "has_destined_timepiece", False):
                shield += 5000
        elif "ラエラ" in card.name and getattr(defender, "has_destined_timepiece", False):
            shield += 5000
        elif ("ユーファ" in card.name or "インヴィガレイト" in card.name) and (attacker.battles_this_turn >= 2 or attacker.vg_restood_this_battle_phase):
            shield += 15000
        elif "ヘニエイトラック" in card.name and attacker.vg_grade() >= 3 and len(defender.soul) >= 1:
            shield += 5000
        elif "ルティカ" in card.name and defender.vg_grade() >= 3 and any("月華" in c.name for c in defender.drop):
            shield += 5000
        elif "ミーファ" in card.name and any("月華" in n for n in defender.vg_names()):
            shield += 10000
        elif "リヴェサル" in card.name and not from_hand:
            shield += 10000
        elif "フレアヴェイル" in card.name and attacker.vg_grade() >= 3:
            shield += 5000
        elif "ベリジェアクロ" in card.name and attacker.vg_grade() >= 3:
            shield += 5000
        elif "夏烈のイグナシオ" in card.name and defender.vg_has_name("エスタシオン") and any(u is not None and "舞羅主疾" in u.card.name for u in defender.rc.values()):
            shield += 5000
        elif "蟲の掟" in card.name:
            shield += 15000
            if attacker.persona_ride_active:
                shield += 5000
        elif "バーニングフレイル" in card.name and defender.vg_grade() >= 3:
            shield += 5000
        elif "アマヴィエラ" in card.name:
            shield += 5000
        elif "フロウレス・ライラ" in card.name and defender.vg_grade() >= 3:
            p_cnt = len(getattr(defender, "prison_cards", []))
            if p_cnt >= 3:
                shield += 10000
            elif p_cnt >= 1:
                shield += 5000
        elif "ブルムスタ" in card.name and attacker.vg_grade() >= 3:
            shield += 10000
        elif "パラマ" in card.name and attacker.vg_grade() >= 3:
            shield += 5000
        elif "絶望を超えた絆" in card.name and defender.vg_has_name("封焔"):
            shield += 5000
        elif card.name == "G1 Lustration Dragon" and defender.has_altmile_crest and from_hand:

            # Check if 2 G2 with different names exist in Drop

            g2_names_in_drop = {

                c.name for c in defender.drop if defender.effective_grade_in_zone(c, "drop") == 2

            }

            if len(g2_names_in_drop) >= 2:

                shield += 10000

        # Under 泡沫結界・幻影侵蝕, G3 units with "Mirage" get Shield +10000

        if defender.has_erosion_fantome_cage and card.base_grade == 3 and ("幻影" in card.name or "Mirage" in card.name or "Fantôme" in card.name) and not ("幻創" in card.name or "Mirazh" in card.name):

            shield += 10000

        return shield



    # =========================================================================

    # TRIGGER RESOLUTION (CR SECTION 11.10)

    # =========================================================================

    def resolve_trigger_icon(self, p: PlayerState, card: CardInstance, is_drive_check: bool):

        """

        CR 11.10: Resolves Trigger sub-abilities when a card is placed in Trigger Zone.

        """

        if not card.is_trigger:

            return



        is_turn_player = (p.key == self.turn_player_key)

        def is_restanding_overlord() -> bool:
            return (
                p.vc is not None
                and "ドラゴニック・オーバーロード" in p.vc.card.name
                and (
                    not p.vc.rested
                    or (not getattr(p, "overlord_vc_restand_used", False) and self.can_pay_cb(p, 1))
                )
            )

        # Helper to choose best unit for +10000 Power / +1 Crit

        def pick_power_target(amount: int):

            if is_turn_player:

                # If G4 Rezael Veritas is attacking and has a standing Freivulvz ready to restand VC,

                # putting Power on VC (or Freivulvz) gives VC power for BOTH attacks!

                if (

                    p.vc is not None

                    and p.vc.card.name == "G4 Miracle of the Moon, Rezael Veritas"

                    and not p.vg_restood_this_battle_phase

                    and any(

                        p.rc[s] is not None

                        and not p.rc[s].rested

                        and p.rc[s].card.name == "G3 Phantasm True Beast of Twin Skies, Freivulvz"

                        and p.rc[s].called_this_turn

                        and p.rc[s].called_by_vg_ability

                        for s in ("FL", "FR")

                    )

                ):

                    p.vc.power_turn += amount

                    self.log(f"    -> Trigger +{amount} Power to VC ({p.vc.card.name})")

                    return



                # If VG is Varga and will restand for more attacks, put Power on VC!
                if (
                    p.vc is not None
                    and "ヴァルガ" in p.vc.card.name
                    and getattr(p, "varga_attacks_this_turn", 0) <= 2
                ):
                    p.vc.power_turn += amount
                    self.log(f"    -> Trigger +{amount} Power to VC ({p.vc.card.name}) for subsequent attacks!")
                    return

                # If VG is Lubna and will restand for a 2nd Vanguard attack, put Power on VC!
                if (
                    p.vc is not None
                    and "ルブナ" in p.vc.card.name
                    and not getattr(p, "lubna_restand_used", False)
                    and p.face_up_damage_count >= 1
                ):
                    p.vc.power_turn += amount
                    self.log(f"    -> Trigger +{amount} Power to VC ({p.vc.card.name}) for Lubna restand attack!")
                    return

                # If VG is Dragonic Overlord and will restand for another VC attack, put Power on VC!
                if is_restanding_overlord():
                    p.vc.power_turn += amount
                    self.log(f"    -> Trigger +{amount} Power to VC ({p.vc.card.name}) for Overlord restand attack!")
                    return

                # If VG is Zerith Mirazh and will restand RGs on Crimson Moon markers, put Power on them!
                if p.is_zerith and p.face_up_damage_count >= 1:
                    restand_targets = [
                        p.rc[s] for s in p.crimson_moon_markers
                        if s in ("FL", "FR") and p.rc[s] is not None
                    ]
                    if restand_targets:
                        target = min(restand_targets, key=lambda u: u.power_turn)
                        target.power_turn += amount
                        self.log(f"    -> Trigger +{amount} Power to {target.circle} ({target.card.name}) on Crimson Moon marker!")
                        return

                # Give power to standing Front-Row RG if available (excluding Freivulvz that is about to rest itself), else VC

                standing_rgs = [

                    p.rc[s] for s in ("FL", "FR")

                    if p.rc[s] is not None and not p.rc[s].rested

                ]

                if standing_rgs:

                    target = max(standing_rgs, key=lambda u: self.get_unit_power(p, u, True))

                    target.power_turn += amount

                    self.log(f"    -> Trigger +{amount} Power to {target.circle} ({target.card.name})")

                    return

            if p.vc:

                p.vc.power_turn += amount

                self.log(f"    -> Trigger +{amount} Power to VC ({p.vc.card.name})")



        def pick_crit_target():

            if is_turn_player:

                # If VG is G4 Rezael Veritas and is about to restand via Freivulvz, ALWAYS put Critical on VC!

                if (

                    p.vc is not None

                    and p.vc.card.name == "G4 Miracle of the Moon, Rezael Veritas"

                    and not p.vg_restood_this_battle_phase

                    and any(

                        p.rc[s] is not None

                        and not p.rc[s].rested

                        and p.rc[s].card.name == "G3 Phantasm True Beast of Twin Skies, Freivulvz"

                        and p.rc[s].called_this_turn

                        and p.rc[s].called_by_vg_ability

                        for s in ("FL", "FR")

                    )

                ):

                    p.vc.crit_turn += 1

                    self.log(f"    -> Trigger +1 Critical to VC ({p.vc.card.name})")

                    return



                # If VG is Varga and will restand for more attacks, ALWAYS put Critical on VC!
                if (
                    p.vc is not None
                    and "ヴァルガ" in p.vc.card.name
                    and getattr(p, "varga_attacks_this_turn", 0) <= 2
                ):
                    p.vc.crit_turn += 1
                    self.log(f"    -> Trigger +1 Critical to VC ({p.vc.card.name}) for subsequent attacks!")
                    return

                # If VG is Lubna and will restand for a 2nd Vanguard attack, ALWAYS put Critical on VC!
                if (
                    p.vc is not None
                    and "ルブナ" in p.vc.card.name
                    and not getattr(p, "lubna_restand_used", False)
                    and p.face_up_damage_count >= 1
                ):
                    p.vc.crit_turn += 1
                    self.log(f"    -> Trigger +1 Critical to VC ({p.vc.card.name}) for Lubna restand attack!")
                    return

                # If VG is Dragonic Overlord and will restand for another VC attack, put Critical on VC!
                if is_restanding_overlord():
                    p.vc.crit_turn += 1
                    self.log(f"    -> Trigger +1 Critical to VC ({p.vc.card.name}) for Overlord restand attack!")
                    return

                # If VG is Zerith Mirazh and will restand RGs on Crimson Moon markers, put Critical on them!
                if p.is_zerith and p.face_up_damage_count >= 1:
                    restand_targets = [
                        p.rc[s] for s in p.crimson_moon_markers
                        if s in ("FL", "FR") and p.rc[s] is not None
                    ]
                    if restand_targets:
                        target = min(restand_targets, key=lambda u: u.crit_turn)
                        target.crit_turn += 1
                        self.log(f"    -> Trigger +1 Critical to {target.circle} ({target.card.name}) on Crimson Moon marker!")
                        return

                # Otherwise give Crit to standing Front-Row RG that will actually attack (not a Freivulvz waiting to restand VG!)

                standing_rgs = [

                    p.rc[s] for s in ("FL", "FR")

                    if p.rc[s] is not None

                    and not p.rc[s].rested

                    and not (

                        p.vc is not None

                        and p.vc.card.name == "G4 Miracle of the Moon, Rezael Veritas"

                        and not p.vg_restood_this_battle_phase

                        and p.rc[s].card.name == "G3 Phantasm True Beast of Twin Skies, Freivulvz"

                    )

                ]

                if standing_rgs:

                    target = max(standing_rgs, key=lambda u: self.get_unit_power(p, u, True))

                    target.crit_turn += 1

                    self.log(f"    -> Trigger +1 Critical to {target.circle} ({target.card.name})")

                    return

            if p.vc:

                p.vc.crit_turn += 1

                self.log(f"    -> Trigger +1 Critical to VC ({p.vc.card.name})")



        if "OverTrigger" in card.name or "OverTrigger" in card.card_type or "キャトリーナ" in card.name or "Catrina" in card.name or card.base_shield == 50000:

            # CR 11.10.2.7: Remove from game, Draw 1, +100,000,000 Power, and additional effect if Drive Check

            if card in p.trigger_zone:

                p.trigger_zone.remove(card)

            p.removed_from_fight.append(card)

            self.log(f"  🌟 [OVERTRIGGER REVEALED]: '{card.name}'! Removed from game -> Draw 1 & +100,000,000 Power!")

            self.draw_cards(p, 1, reason="OverTrigger", source_card=card.name)

            pick_power_target(100_000_000)



            if is_drive_check:

                if "キャトリーナ" in card.name or "Catrina" in card.name:
                    # Lyrical Monasterio OverTrigger: Choose 1 rear-guard -> +100M Power, +1 Crit, and +1 Drive until end of turn!
                    front_rgs = [p.rc[s] for s in ("FL", "FR") if p.rc[s] is not None]
                    back_rgs = [p.rc[s] for s in ("BL", "BR", "BC") if p.rc[s] is not None]
                    target_rgs = front_rgs or back_rgs
                    if target_rgs:
                        standing_front = [u for u in front_rgs if not u.rested]
                        chosen_rg = standing_front[0] if standing_front else target_rgs[0]
                        chosen_rg.power_turn += 100_000_000
                        chosen_rg.crit_turn += 1
                        chosen_rg.drive_turn += 1
                        self.log(f"    -> [Catrina OT Drive Effect]: {chosen_rg.circle} ({chosen_rg.card.name}) gets +100M Power, +1 Crit, and +1 Drive!")

                elif "Valnaat" in card.name or "ヴァルナート" in card.name:

                    # Choose 1 standing RG -> gains [AUTO](RC)[1/Turn]: At end of battle it attacked, Stand it!

                    standing_rgs = [

                        p.rc[s] for s in ("FL", "FR")

                        if p.rc[s] is not None and not p.rc[s].rested

                    ]

                    if standing_rgs:

                        t = standing_rgs[0]

                        t.granted_restand_ot = True

                        self.log(f"    -> [Valnaat OT Drive Effect]: Granted auto-restand to {t.circle} ({t.card.name})!")

                elif "ブレスファボール" in card.name or "Blessfavor" in card.name:
                    # Stoicheia OverTrigger: Draw 1! Pick Crit target (+1 Crit)! Front Row +10000! Heal 1 if damage >= opp damage!
                    self.draw_cards(p, 1, reason="Blessfavor OT Drive Effect", source_card=card.name)
                    pick_crit_target()
                    for s in ("FL", "VC", "FR"):
                        u = p.vc if s == "VC" else p.rc[s]
                        if u is not None:
                            u.power_turn += 10000
                    opp = self.opponent_of(p)
                    if len(p.damage) >= len(opp.damage) and p.damage:
                        healed = p.damage.pop()
                        p.drop.append(healed["card"])
                        self.log(f"    -> [Blessfavor OT Drive Effect]: Healed 1 damage ('{healed['card'].name}') to Drop Zone!")
                elif "ドラグヴェーダ" in card.name or "Dragveda" in card.name:
                    # Dragon Empire OverTrigger: Choose 1 Vanguard, Stand it!
                    if p.vc is not None:
                        p.vc.rested = False
                        self.log(f"    -> [Dragveda OT Drive Effect]: [Stand] Vanguard '{p.vc.card.name}'!")
                elif "アマルティノア" in card.name or "Amartinoa" in card.name:
                    # Keter Sanctuary OverTrigger: Rear-guards perform drive checks for the rest of this turn!
                    p.amartinoa_ot_active_turn = True
                    self.log("    -> [Amartinoa OT Drive Effect]: Rear-guards perform Drive Checks this turn!")
                elif "Idosfaro" in card.name or "イドスファロ" in card.name:

                    pick_crit_target()

                    # Recover 1 best card from Drop to Hand (PG or G4 Veritas or Persona Ride)

                    if p.drop:

                        best = sorted(

                            p.drop,

                            key=lambda c: (

                                10 if c.is_sentinel else (8 if c.base_grade >= 3 else 4)

                            ),

                            reverse=True,

                        )[0]

                        p.drop.remove(best)

                        p.hand.append(best)

                        self.log(f"    -> [Idosfaro OT Drive Effect]: Recovered '{best.name}' from Drop to Hand!")

                elif "Meridzanblia" in card.name or "メルゼンブリア" in card.name:
                    opp = self.opponent_of(p)
                    retired_cnt = 0
                    for s in ("FL", "FR", "BL", "BR", "BC"):
                        u = opp.rc[s]
                        if u is not None:
                            opp.rc[s] = None
                            if "Token" not in u.card.card_type:
                                opp.drop.append(u.card)
                            self.flush_original_dress(opp, u)
                            retired_cnt += 1
                    open_circles = sum(1 for s in ("FL", "FR", "BL", "BR", "BC") if opp.rc[s] is None)
                    draw_count = open_circles // 2
                    if draw_count > 0:
                        self.draw_cards(p, draw_count, reason="Meridzanblia OT Draw", source_card=card.name)
                    self.log(f"    -> [Meridzanblia OT Drive Effect]: Retired {retired_cnt} opponent rear-guards & Drew {draw_count} cards!")

                elif "ニクラスゼリア" in card.name or "Nikulaszelia" in card.name:

                    if p.damage:

                        best_dmg_entry = sorted(

                            p.damage,

                            key=lambda d: (

                                10 if d["card"].is_sentinel else (8 if d["card"].base_grade >= 2 else (0 if d["card"].is_trigger else 5))

                            ),

                            reverse=True,

                        )[0]

                        p.damage.remove(best_dmg_entry)

                        p.hand.append(best_dmg_entry["card"])

                        self.log(f"    -> [Nikulaszelia OT Drive Effect]: Returned '{best_dmg_entry['card'].name}' from Damage to Hand!")

                    call_cands = [c for c in p.hand if c.is_unit and not c.is_sentinel and not c.is_trigger]

                    if call_cands:

                        cand = sorted(call_cands, key=lambda c: c.base_grade, reverse=True)[0]

                        open_slots = [s for s in ("FL", "FR", "BL", "BR", "BC") if p.rc[s] is None]

                        target_slot = open_slots[0] if open_slots else "BL"

                        self.place_unit_on_rc(p, cand, target_slot, called_by_ability=True)

                        if p.rc[target_slot]:

                            p.rc[target_slot].power_turn += 10000

                        self.log(f"    -> [Nikulaszelia OT Drive Effect]: Called '{cand.name}' to {target_slot} (+10000 Power)!")



        elif "Critical" in card.name or "Critical" in card.card_type or "ロティエス" in card.name or "ロティス" in card.name:

            self.log(f"  ⚡ [CRITICAL TRIGGER]: '{card.name}'")

            pick_crit_target()

            pick_power_target(10000)



        elif "Front" in card.name or "Front" in card.card_type or "カレット" in card.name:

            self.log(f"  🛡️ [FRONT TRIGGER]: '{card.name}' -> All Front Row units get +10000 Power!")

            for s in ("FL", "VC", "FR"):

                u = p.vc if s == "VC" else p.rc.get(s)

                if u is not None:

                    u.power_turn += 10000



        elif "Draw" in card.name or "Draw" in card.card_type or "パルヴィ" in card.name:

            self.log(f"  🃏 [DRAW TRIGGER]: '{card.name}'")

            self.draw_cards(p, 1, reason="Draw Trigger", source_card=card.name)

            pick_power_target(10000)



        elif "Heal" in card.name or "Heal" in card.card_type or "ベレトア" in card.name:

            self.log(f"  💚 [HEAL TRIGGER]: '{card.name}'")

            opp = self.opponent_of(p)

            if len(p.damage) >= len(opp.damage) and len(p.damage) > 0:

                # Prefer healing a face-down damage card if possible!

                fd = [d for d in p.damage if not d["face_up"]]

                to_heal = fd[0] if fd else p.damage[0]

                p.damage.remove(to_heal)

                p.drop.append(to_heal["card"])

                self.log(f"    -> Healed 1 damage ('{to_heal['card'].name}')! Damage is now {len(p.damage)}.")

            pick_power_target(10000)



        # Check G1 Dissection Angel [AUTO](RC)[1/Turn] on Drive Check Trigger reveal
        if is_drive_check and not p.dissection_cc_used_turn and p.face_down_damage_count > 0 and len(p.soul) >= 2:
            dis_units = sorted(
                [
                    u for u in p.rc.values()
                    if u is not None and (u.card.name == "G1 Dissection Angel" or "ディセクション" in u.card.name)
                ],
                key=lambda u: (u.rested, u.circle),
            )
            for u in dis_units:
                if self.pay_sb(p, 2, exclude_names=["Fated One of Miracles, Rezael"]):
                    p.dissection_cc_used_turn = True
                    u.power_turn += 5000
                    self.record_stat(p, u.card.name, "skill_activations", 1)
                    self.counter_charge(p, 1, source_card=u.card.name)
                    break



    # =========================================================================

    # DRIVE CHECK (CR 10.6.1.2) & DAMAGE CHECK (CR 13.6 & 13.7)

    # =========================================================================

    def perform_drive_check(self, p: PlayerState, drive_count: int):

        for i in range(drive_count):

            if self.check_timing():

                return

            c = p.deck.pop(0)

            p.trigger_zone.append(c)

            self.log(f"  [Drive Check {i+1}/{drive_count}]: '{c.name}'")

            self.resolve_trigger_icon(p, c, is_drive_check=True)

            if c in p.trigger_zone:

                p.trigger_zone.remove(c)

                p.hand.append(c)

                p.drawn_set_this_game.add(c.name)

                self.record_stat(p, c.name, "total_drawn", 1)

            if self.check_timing():

                return



    def inflict_damage(self, defender: PlayerState, damage_count: int):

        """CR 13.6 & 13.7: Damage Application & Resolution Process."""

        defender.vanguard_damage += damage_count

        while defender.vanguard_damage > 0:

            if self.check_timing():

                return

            defender.vanguard_damage -= 1

            c = defender.deck.pop(0)

            defender.trigger_zone.append(c)

            self.log(f"  💥 [{defender.name} Damage Check]: '{c.name}' (Current Damage: {len(defender.damage)+1})")

            self.resolve_trigger_icon(defender, c, is_drive_check=False)



            # CR 13.7.1.4: Move card from Trigger Zone to Damage Zone before Check Timing
            if c in defender.trigger_zone:
                defender.trigger_zone.remove(c)
                defender.damage.append({"card": c, "face_up": True})

            # CR 11.6.1 / 13.2.2: Rule Actions (6+ damage loss, deck-out) resolve BEFORE standby [AUTO] abilities
            if self.check_timing():
                return

            # CR 13.7.1.5: Standby [AUTO] - Rezael Divine Skill Miracle Heal
            # "When a trigger unit other than [Heal] is revealed from your damage check,
            # if your damage zone has 5 or more cards, Heal 1, and lose this ability."
            if (
                defender.rezael_miracle_heal_armed
                and c.is_trigger
                and "Heal" not in c.name
                and "Heal" not in c.card_type
                and len(defender.damage) >= 5
            ):
                defender.rezael_miracle_heal_armed = False
                fd = [d for d in defender.damage if not d["face_up"]]
                to_heal = fd[0] if fd else defender.damage[0]
                defender.damage.remove(to_heal)
                defender.drop.append(to_heal["card"])
                self.log(
                    f"  ✨ [REZAEL DIVINE SKILL MIRACLE HEAL]: Non-Heal Trigger '{c.name}' revealed at 5+ Damage! "
                    f"Healed '{to_heal['card'].name}' from Damage Zone!"
                )

