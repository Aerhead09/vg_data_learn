"""

Base Deck Policy (CR ver. 4.45 Generic Mechanics & Shared Cards)

================================================================

Provides the base class `BaseDeckPolicy` for all deck-specific heuristic state machines.

Handles:

- Generic Ride Deck progression (G0 -> G1 -> G2 -> G3) & Energy Generator acquisition

- Generic Keter Sanctuary / Standard Staples:

  * G3 Fire Regalis (Piece) & G3 Nebula Knight Order (Path)

  * G2 Knight of Divine White, Yscudyyd (Ace)

  * G2 Knight of Starry Skies, Zero (Gallatin)

  * G1 Cerrgaon

  * G0 OverTrigger: Valnaat auto-restand on RC

- Generic Guard Step evaluation (Elementaria Sanctitude, Sentinel PG, Oriflamme, Persona Shield, Protection Twincast, Intercepts, Hand Guards)

"""



from typing import Any, List, Optional, Sequence, Tuple, Dict
from core.models import (
    PlayerState,
    CardInstance,
    UnitState,
)
from core.effect_primitives import EffectPrimitiveRegistry, GLOBAL_EFFECT_REGISTRY
from heuristics.prison_counter_policy import PrisonCounterPolicyMixin
from heuristics.policy_params import DEFAULT_POLICY_PARAMS, PolicyParams
from heuristics.universal_guard import (
    BlitzOrderCandidate,
    GuardCoverSolution,
    GuardPlan,
    UniversalGuardSolver,
    solve_minimal_sacrifice_cover,
)
from heuristics.universal_battle import UniversalBattlePlanner
from heuristics.universal_mulligan import UniversalMulliganHelper


class BaseDeckPolicy(PrisonCounterPolicyMixin):
    """Abstract/base policy class for a single deck archetype."""

    # Class-level universal policy knobs (kept off self.__dict__ to preserve stateless invariant)
    MAX_ATTACKS_PER_TURN: int = 6
    use_universal_guard_solver: bool = True
    guard_aggression: float = 0.5
    policy_params: PolicyParams = DEFAULT_POLICY_PARAMS
    effect_registry: EffectPrimitiveRegistry = GLOBAL_EFFECT_REGISTRY
    use_shallow_battle_search: bool = False
    shallow_search_rollouts: int = 2
    shallow_search_min_iterations: int = 8
    shallow_search_max_iterations: int = 16
    shallow_search_exploration_c: float = 0.7
    shallow_search_lookahead_turns: int = 0
    use_ismcts_guard_search: bool = False

    def __init__(self, game: "VanguardGameEngine"):

        self.game = game



    # =========================================================================

    # 1. MULLIGAN (CR 8.2.1.8)

    # =========================================================================

    def get_mulligan_spec(self, p: PlayerState) -> Optional[Dict[str, Any]]:
        """Override in subclass to provide a declarative spec for UniversalMulliganHelper."""
        return None

    def select_mulligan_keeps(self, p: PlayerState) -> Tuple[List[CardInstance], List[CardInstance]]:

        """Uses UniversalMulliganHelper (with optional subclass `get_mulligan_spec`)."""

        return UniversalMulliganHelper.select_mulligan_keeps(self, p)



    def perform_mulligan(self, p: PlayerState):

        keep, put_back = self.select_mulligan_keeps(p)

        if put_back:

            for c in put_back:

                p.hand.remove(c)

                p.deck.append(c)

            for _ in range(len(put_back)):

                drawn = p.deck.pop(0)

                p.hand.append(drawn)

            self.game.rng.shuffle(p.deck)

            self.game.log(

                f"[{p.name} Mulligan]: Returned {[c.name for c in put_back]} -> New Hand: {[c.name for c in p.hand]}"

            )

        else:

            self.game.log(f"[{p.name} Mulligan]: Kept all 5 -> {[c.name for c in p.hand]}")



        for c in p.hand:

            p.drawn_set_this_game.add(c.name)

            self.game.record_stat(p, c.name, "total_drawn", 1)



    # =========================================================================

    # 2. DISCARD PRIORITY HEURISTIC

    # =========================================================================

    def deck_specific_discard_score(self, p: PlayerState, c: CardInstance, for_stride: bool = False) -> Optional[int]:

        """Override in subclass to return a custom discard priority score for deck-specific cards."""

        return None



    def choose_discard_card(self, p: PlayerState, for_stride: bool = False, is_guard_step: bool = False) -> Optional[CardInstance]:

        """Selects the best card from hand to discard for Ride Deck or ability costs.

        Official Ruling: Ticket: Persona Shield has CONT: 'During your turn, you cannot choose/discard this card'.

        During the opponent's turn (e.g. Guard Step for Sentinel/Elementaria), this restriction is inactive,

        allowing the ticket to be sacrificed as discard cost!

        """

        is_opponent_turn = (self.game is not None and self.game.turn_player_key != p.key)

        if is_guard_step and is_opponent_turn:

            candidates = list(p.hand)

        else:

            candidates = [
                c for c in p.hand
                if not c.is_pseudo_ticket and "Persona Shield" not in c.name
            ]



        if not candidates:

            return None



        def discard_score(c: CardInstance) -> int:

            if c.is_pseudo_ticket or "Persona Shield" in c.name:

                return 98  # Top priority discard fodder during opponent turn to preserve real cards & shields!

            custom = self.deck_specific_discard_score(p, c, for_stride=for_stride)

            if custom is not None:

                return custom

            if c.name == "G3 Nebula Knight Order (Path)":

                return 95  # Playable from Drop Zone

            if c.name == "G3 Fire Regalis (Piece)" and not p.regalis_piece_used_game:

                return 92  # Playable from Drop Zone

            if "Primordial Heartblaze" in c.name and not p.regalis_piece_used_game:

                return 94  # Removes from Drop to pay generic Stride cost + unflip 1 damage

            if c.name == "G2 Protection Twincast (Regalis Piece)":

                return 90  # Activates from Drop Zone when VG is attacked

            if c.is_sentinel:

                return -80

            if c.is_trigger:

                if "OverTrigger" in c.name or c.base_shield >= 50000:

                    return -90

                if "Heal" in c.name or "Front" in c.name or "Idylon" in c.name:

                    return 30

                return 40

            return 50



        return min(
            candidates,
            key=lambda c: (-discard_score(c), -c.base_power, -c.base_grade, c.name, str(c.uid)),
        )



    # =========================================================================

    # 3. RIDE PHASE & STRIDE STEP (CR 9.6 - 9.8)

    # =========================================================================

    def execute_ride_phase(self, p: PlayerState, vg_grade_at_turn_start: int):

        self.game.phase = "RIDE"



        # CR 9.7.1: Beginning of Ride Phase -> Energy Generator EC(3)

        if "Energy Generator" in p.crest_zone:

            old_e = p.energy

            p.energy = min(10, p.energy + 3)

            self.game.log(f"  [Energy Generator]: Energy +{p.energy - old_e} (Total Energy: {p.energy})")



        cur_grade = p.vg_grade()

        if cur_grade < 3:

            next_rd = [c for c in p.ride_deck if not c.face_up and c.base_grade == cur_grade + 1]

            if next_rd and len([c for c in p.hand if not c.is_pseudo_ticket]) >= 1:

                disc = self.choose_discard_card(p, for_stride=False)

                if disc:

                    self.game.discard_from_hand(p, disc, reason="Ride Deck Cost")

                    ride_card = next_rd[0]

                    p.ride_deck.remove(ride_card)

                    old_vg = p.vc.card

                    p.soul.append(old_vg)

                    p.vc = UnitState(card=ride_card, circle="VC", rested=False)

                    p.ridden_this_turn = True

                    self.game.record_stat(p, ride_card.name, "ridden_or_stridden", 1)

                    self.game.log(f"  [{p.name} Ride Deck -> VC]: Rode '{ride_card.name}' over '{old_vg.name}'!")



                    self._resolve_base_starter_on_ride(p, old_vg, ride_card)

                    self.on_ride(p, old_vg, ride_card)

                    self.on_ride_deck_discard(p, disc)

        else:

            self.execute_g3_plus_normal_ride(p)



        if self.game.check_timing():

            return



        # Stride Step (CR 9.8 & 6.6.2)

        opp = self.game.opponent_of(p)

        can_stride_rule = (

            p.vg_grade() >= 3

            and len([c for c in p.g_zone if not c.face_up]) > 0

            and (opp.vg_grade() >= 3 or vg_grade_at_turn_start >= 3)

        )

        if can_stride_rule:

            self.execute_stride_step(p)



    def _resolve_base_starter_on_ride(self, p: PlayerState, old_vg: CardInstance, new_vg: CardInstance):

        if old_vg.base_grade == 0 and new_vg.base_grade == 1:

            if "Energy Generator" not in p.crest_zone:

                p.crest_zone.append("Energy Generator")

                self.game.log(f"  [{p.name} Crest]: Acquired 'Energy Generator'!")

                if p.going_second:

                    p.energy = min(10, p.energy + 3)

                    self.game.log(f"  [Energy Generator (Going Second)]: Immediately gained 3 Energy (Energy: {p.energy})!")

            if p.going_second:

                self.game.draw_cards(p, 1, reason=f"{old_vg.name} Going Second Starter [AUTO]")



    def on_ride(self, p: PlayerState, old_vg: CardInstance, new_vg: CardInstance):

        """Override in subclass for deck-specific On-Ride triggers."""

        pass



    def on_ride_deck_discard(self, p: PlayerState, disc: CardInstance):

        """Override in subclass if discarding a specific card during Ride Phase triggers an ability (e.g. Lien)."""

        pass



    def execute_g3_plus_normal_ride(self, p: PlayerState):

        """Override in subclass for Persona Ride or Grade 4 Normal Ride from Hand."""

        pass



    def execute_stride_step(self, p: PlayerState):

        """Override in subclass for Stride decks (e.g. Altmile)."""

        pass



    # =========================================================================

    # 4. GENERIC RC PLACEMENT & ORDER HELPERS

    # =========================================================================

    def pick_best_rc_slot_for_call(

        self,

        p: PlayerState,

        card: CardInstance,

        called_by_altmile: bool = False,

        avoid_slots: Optional[List[str]] = None,

    ) -> Optional[str]:

        avoid_slots = avoid_slots or []

        is_booster = card.base_grade == 1 or (

            card.name == "G2 Flower Rain Angel" and p.vg_has_name("Rezael")

        )



        # During Battle Phase (Gablade / Aerial Altmile calling from Deck), prioritize overcalling a rested Grade 2 RG

        # to trigger Crest: Blue Sky Knight, Altmile [AUTO][1/Turn] bounce to hand!

        def _front_battle_order() -> Tuple[str, ...]:

            if self.game.phase == "BATTLE" and p.energy >= 2:

                fl_lion = p.rc.get("BL") is not None and "Inflame Lion" in p.rc["BL"].card.name and p.rc["BL"].rested

                fr_lion = p.rc.get("BR") is not None and "Inflame Lion" in p.rc["BR"].card.name and p.rc["BR"].rested

                if fr_lion and not fl_lion:

                    return ("FR", "FL")

            return ("FL", "FR")



        if (

            self.game.phase == "BATTLE"

            and called_by_altmile

            and p.has_altmile_crest

            and not p.crest_altmile_bounce_used_turn

        ):

            front_ord = _front_battle_order()

            for s in (front_ord[0], front_ord[1], "BL", "BC", "BR"):

                if s in avoid_slots:

                    continue

                u = p.rc[s]

                if u is not None and u.card.base_grade == 2 and u.rested:

                    return s



        if is_booster and card.base_grade == 1:

            for s in ("BL", "BR", "BC"):

                if s not in avoid_slots and p.rc[s] is None:

                    return s

            for s in ("BL", "BR", "BC"):

                if s not in avoid_slots and p.rc[s] is not None and p.rc[s].rested:

                    return s

            return None

        else:

            front_ord = _front_battle_order()

            for s in front_ord:

                if s not in avoid_slots and p.rc[s] is None:

                    return s

            for s in front_ord:

                if s not in avoid_slots and p.rc[s] is not None and p.rc[s].rested:

                    return s

            for s in front_ord:

                if s not in avoid_slots:

                    return s

            return None



    _SINGLE_CLAN_NAMES: Tuple[str, ...] = (

        "Royal Paladin", "Gold Paladin", "Shadow Paladin", "Oracle Think Tank", "Angel Feather",

        "Genesis", "Kagero", "Narukami", "Tachikaze", "Murakumo", "Nubatama",

        "Gear Chronicle", "Pale Moon", "Dark Irregulars", "Spike Brothers",

        "Link Joker", "Dimension Police", "Nova Grappler",

        "Aqua Force", "Granblue", "Great Nature", "Megacolony", "Neo Nectar", "Bermuda Triangle",

    )



    def _vg_has_only_one_clan(self, p: PlayerState) -> bool:

        """CR 4.59: True iff player's Vanguard (including Hearts while stridden) has exactly one clan."""

        if p.vc is None:

            return False

        clans = set()

        for card in [p.vc.card] + list(p.hearts):

            cn = card.clan_nation or ""

            for clan in self._SINGLE_CLAN_NAMES:

                if clan in cn:

                    clans.add(clan)

        return len(clans) == 1



    def _vg_has_clan_icon(self, p: PlayerState) -> bool:

        """CR 4.59: True iff player's Vanguard (or Hearts) has at least one clan icon."""

        if p.vc is None:

            return False

        for card in [p.vc.card] + list(p.hearts):

            cn = card.clan_nation or ""

            if any(clan in cn for clan in self._SINGLE_CLAN_NAMES):

                return True

        return False



    def _try_pay_primordial_heartblaze_stride(self, p: PlayerState) -> bool:

        """
        CR 4.59 & Official Errata for G3 Primordial Heartblaze (Regalis Piece) [CONT](Hand/Drop):
        Pays an UNNAMED Stride discard cost (e.g. Gablade; NOT Aerial Altmile) when VG has a clan icon
        by removing Primordial Heartblaze from Drop (preferred) or Hand and turning up to 1 face-down
        card in the Damage Zone face-up (cost substitution, not Counter-Charge).
        """

        if p.regalis_piece_used_game or not self._vg_has_clan_icon(p):

            return False

        hb_drop = [c for c in p.drop if "Primordial Heartblaze" in c.name]

        hb_hand = [c for c in p.hand if "Primordial Heartblaze" in c.name]

        if hb_drop:

            hb, loc = hb_drop[0], "Drop"

            p.drop.remove(hb)

        elif hb_hand:

            hb, loc = hb_hand[0], "Hand"

            p.hand.remove(hb)

        else:

            return False



        p.removed_from_fight.append(hb)

        p.regalis_piece_used_game = True

        flipped = 0

        for d in p.damage:

            if not d["face_up"]:

                d["face_up"] = True

                flipped = 1

                break

        self.game.record_stat(p, hb.name, "skill_activations", 1)

        self.game.record_stat(p, hb.name, "played_as_order", 1)

        self.game.log(

            f"  🔥 [Primordial Heartblaze ({loc})]: Removed to pay Stride cost & turned {flipped} damage face-up (Open CB: {p.face_up_damage_count})!"

        )

        return True



    def _resolve_same_column_back_row_triggers(self, p: PlayerState, unit: UnitState):

        """Resolves back-row RC [AUTO] abilities triggered when a unit is placed in the same column during Battle Phase."""

        if self.game.phase != "BATTLE" or self.game.turn_player_key != p.key:

            return

        if unit.circle not in ("FL", "FR"):

            return

        back_slot = "BL" if unit.circle == "FL" else "BR"

        back_u = p.rc.get(back_slot)

        if (

            back_u is not None

            and "Inflame Lion" in back_u.card.name

            and back_u.rested

            and self._vg_has_only_one_clan(p)

            and p.energy >= 2

            and self.game.pay_eb(p, 2)

        ):

            back_u.rested = False

            self.game.record_stat(p, back_u.card.name, "skill_activations", 1)

            self.game.log(

                f"  🦁 [Inflame Lion ({back_slot})]: Unit placed on {unit.circle} in Battle Phase -> COST [EB2] -> [Stand]!"

            )



    def resolve_on_place_rc(self, p: PlayerState, unit: UnitState, from_hand: bool):

        """Resolves generic staple On-Place RC abilities first, then delegates to `on_place_rc_deck`."""

        c = unit.card



        # Generic 1: G2 Knight of Divine White, Yscudyyd (Ace):

        # [Unique Skill] [AUTO](RC): When placed on (RC) other than during battle phase -> +5000 Power until end of turn.

        # COST [Energy-Blast (3)] -> look top 7 cards of deck, call up to 1 normal unit with Grade <= VG to RC,

        # choose that unit or this unit to gain resist (cannot be chosen or retired by opp ability until end of opp next turn), shuffle deck!

        if c.name == "G2 Knight of Divine White, Yscudyyd (Ace)":

            if self.game.phase != "BATTLE":

                unit.power_turn += 5000

                if not p.unique_skill_used_game and p.energy >= 3:

                    if self.game.pay_eb(p, 3):

                        p.unique_skill_used_game = True

                        self.game.record_stat(p, c.name, "skill_activations", 1)

                        top7 = p.deck[:7]

                        vg_g = p.vg_grade()

                        valid = [

                            x for x in top7

                            if x.is_unit and not x.is_trigger and not x.is_sentinel and x.base_grade <= vg_g

                        ]

                        called_unit = None

                        if valid:

                            def yscudyyd_call_score(x: CardInstance) -> int:

                                if "Twin Sword" in x.name: return 95

                                if "Blaster Blade" in x.name: return 94

                                if "レリジアル" in x.name or "Religeal" in x.name: return 94

                                if "Akane" in x.name: return 93

                                if "キキィル" in x.name and not any(
                                    u_rc is not None and "キキィル" in u_rc.card.name for u_rc in p.rc.values()
                                ): return 92

                                if "アルモーヴ" in x.name or "Almov" in x.name: return 91

                                if "Livarot" in x.name: return 90

                                if "ウルト" in x.name or "Urte" in x.name: return 86

                                if "Zero" in x.name: return 85

                                if "ユユリア" in x.name or "Euphyuria" in x.name: return 84

                                if "Great Spear" in x.name: return 82

                                if "Inflame Lion" in x.name: return 81

                                if "Cerrgaon" in x.name or "せるがおん" in x.name: return 80

                                if "ガブエリウス" in x.name or "Gabwelius" in x.name: return 78

                                if "ディセクション" in x.name or "Dissection" in x.name: return 76

                                if "Whitfred" in x.name: return 75

                                if "リィエル" in x.name or "Liael" in x.name: return 10

                                return 50

                            chosen = max(valid, key=yscudyyd_call_score)

                            slot = self.pick_best_rc_slot_for_call(p, chosen)

                            if slot:

                                p.deck.remove(chosen)

                                self.game.rng.shuffle(p.deck)

                                u = self.game.place_unit_on_rc(

                                    p, chosen, slot, called_by_ability=True, source_card=c.name

                                )

                                u.cannot_be_chosen = True
                                u.cannot_be_chosen_until_turn = self.game.turn + 2

                                self.game.record_stat(p, c.name, "units_called_by_skill", 1)

                                self.game.log(

                                    f"  ✨ [Yscudyyd Unique Skill (EB3)]: Looked top 7 -> Called '{chosen.name}' to {slot}!"

                                )

                                called_unit = u

                                self.resolve_on_place_rc(p, u, from_hand=False)

                        if called_unit is None:

                            unit.cannot_be_chosen = True
                            unit.cannot_be_chosen_until_turn = self.game.turn + 2
                            self.game.rng.shuffle(p.deck)

        # Generic 2: G2 Knight of Starry Skies, Zero (Gallatin): Placed on RC -> COST [EB3 or CB1] -> Draw 1

        elif c.name == "G2 Knight of Starry Skies, Zero (Gallatin)":

            other_same = [

                u for s, u in p.rc.items()

                if u is not None and u != unit and ("Zero" in u.card.name or "Gallatin" in u.card.name)

            ]

            if not other_same:

                if p.energy >= 3 and self.game.pay_eb(p, 3):

                    self.game.record_stat(p, c.name, "skill_activations", 1)

                    self.game.draw_cards(p, 1, reason="Zero [AUTO] (EB3)", source_card=c.name)

                elif p.face_up_damage_count >= 3 and self.game.pay_cb(p, 1):

                    self.game.record_stat(p, c.name, "skill_activations", 1)

                    self.game.draw_cards(p, 1, reason="Zero [AUTO] (CB1)", source_card=c.name)

        else:

            self.on_place_rc_deck(p, unit, from_hand=from_hand)

        if self.effect_registry._by_timing.get("on_place_rc"):
            self.effect_registry.resolve_for_card(
                self.game, self, p, self.game.opponent_of(p), "on_place_rc",
                unit=unit, from_hand=from_hand,
            )

        self._resolve_same_column_back_row_triggers(p, unit)



    def on_place_rc_deck(self, p: PlayerState, unit: UnitState, from_hand: bool):

        """Override in subclass for deck-specific On-Place RC abilities."""

        pass



    def play_keter_top_deck_orders(self, p: PlayerState):

        """Plays G3 Fire Regalis (Piece) or G3 Nebula Knight Order (Path) from Drop or Hand."""

        if p.vg_grade() < 3 or p.orders_played_this_turn >= p.order_limit_this_turn:

            return



        drop_nebula = [c for c in p.drop if c.name == "G3 Nebula Knight Order (Path)"]

        drop_regalis = [c for c in p.drop if c.name == "G3 Fire Regalis (Piece)"]

        hand_regalis = [c for c in p.hand if c.name == "G3 Fire Regalis (Piece)"]

        hand_nebula = [c for c in p.hand if c.name == "G3 Nebula Knight Order (Path)"]



        if drop_regalis and not p.regalis_piece_used_game:

            ord_c = drop_regalis[0]

            p.drop.remove(ord_c)

            p.bind.append(ord_c)

            p.orders_played_this_turn += 1

            p.regalis_piece_used_game = True

            self.game.record_stat(p, ord_c.name, "played_as_order", 1)

            self.game.record_stat(p, ord_c.name, "skill_activations", 1)

            self._resolve_top_deck_call_order(p, ord_c, look_count=5)

        elif drop_nebula:

            ord_c = drop_nebula[0]

            p.drop.remove(ord_c)

            p.bind.append(ord_c)

            p.orders_played_this_turn += 1

            self.game.record_stat(p, ord_c.name, "played_as_order", 1)

            self.game.record_stat(p, ord_c.name, "skill_activations", 1)

            self._resolve_top_deck_call_order(p, ord_c, look_count=7)

        elif hand_regalis and not p.regalis_piece_used_game:

            ord_c = hand_regalis[0]

            p.hand.remove(ord_c)

            p.bind.append(ord_c)

            p.orders_played_this_turn += 1

            p.regalis_piece_used_game = True

            self.game.record_stat(p, ord_c.name, "played_as_order", 1)

            self.game.record_stat(p, ord_c.name, "skill_activations", 1)

            self._resolve_top_deck_call_order(p, ord_c, look_count=5)

        elif hand_nebula:

            ord_c = hand_nebula[0]

            p.hand.remove(ord_c)

            p.drop.append(ord_c)

            p.orders_played_this_turn += 1

            self.game.record_stat(p, ord_c.name, "played_as_order", 1)

            self.game.record_stat(p, ord_c.name, "skill_activations", 1)

            self._resolve_top_deck_call_order(p, ord_c, look_count=7)



    def _resolve_top_deck_call_order(self, p: PlayerState, order_card: CardInstance, look_count: int):

        top_n = p.deck[:look_count]

        vg_g = p.vg_grade()

        valid = [c for c in top_n if c.is_unit and not c.is_trigger and not c.is_sentinel and c.base_grade <= vg_g]

        if valid:

            valid.sort(

                key=lambda c: (

                    95 if "Twin Sword" in c.name else

                    93 if "Blaster Blade" in c.name else

                    92 if "Akane" in c.name else

                    90 if "Livarot" in c.name else

                    88 if "Whitfred" in c.name else

                    85 if "Zero" in c.name else

                    82 if "Great Spear" in c.name else

                    81 if "Inflame Lion" in c.name else

                    80 if "Cerrgaon" in c.name else 70

                ),

                reverse=True,

            )

            chosen = valid[0]

            slot = self.pick_best_rc_slot_for_call(p, chosen, called_by_altmile=False)

            if slot:

                p.deck.remove(chosen)

                self.game.rng.shuffle(p.deck)

                u = self.game.place_unit_on_rc(

                    p, chosen, slot, called_by_ability=True, source_card=order_card.name

                )

                self.resolve_on_place_rc(p, u, from_hand=False)

                return

        self.game.rng.shuffle(p.deck)



    # =========================================================================

    # 5. MAIN PHASE (CR 9.9)

    # =========================================================================

    def execute_main_phase(self, p: PlayerState):

        """Override in subclass to implement deck-specific Main Phase actions."""

        pass



    # =========================================================================

    # 6. BATTLE PHASE HOOKS (CR 10)

    # =========================================================================

    def should_attack_vc_first(self, p: PlayerState) -> bool:
        """Override in subclass if VC must attack before standing front-row RGs."""
        return False

    def get_attack_slot_priority(self, p: PlayerState, slot: str, unit: UnitState) -> Optional[float]:
        """Override in subclass to assign explicit attack ordering priority between FL and FR (higher attacks first)."""
        return None

    def pick_next_attacker_slot(self, p: PlayerState) -> Optional[str]:

        """Universal attack sequencing via UniversalBattlePlanner (supports per-deck hooks)."""

        return UniversalBattlePlanner.pick_next_attacker_slot(self, p)



    def get_boost_override(
        self, p: PlayerState, slot: str, attacker_unit: UnitState, back_cand: UnitState
    ) -> Optional[bool]:
        """Override in subclass to force True/False boost for deck-specific card rules."""
        return None

    def should_save_booster_for_vc_call(
        self, p: PlayerState, slot: str, attacker_unit: UnitState, back_cand: UnitState
    ) -> bool:
        """Override in subclass if booster should be saved for a post-VC battle-phase call."""
        return False

    def should_boost_attack(

        self, p: PlayerState, slot: str, attacker_unit: UnitState, back_cand: UnitState

    ) -> bool:

        """Universal boost evaluation via UniversalBattlePlanner (supports per-deck overrides)."""

        return UniversalBattlePlanner.should_boost_attack(self, p, slot, attacker_unit, back_cand)



    def resolve_on_attack(

        self,

        p: PlayerState,

        opp: PlayerState,

        attacker: UnitState,

        booster: Optional[UnitState] = None,

    ):

        """Resolves generic staple On-Attack skills, then calls `on_attack_deck`."""

        c = attacker.card

        if c.name == "G2 Knight of Starry Skies, Zero (Gallatin)" and attacker.circle != "VC":

            if opp.vg_grade() >= 3:

                total_units = (1 if p.vc else 0) + p.rg_count

                attacker.power_battle += (10000 if total_units >= 4 else 5000)

            return



        if c.name == "G2 Knight of Divine White, Yscudyyd (Ace)" and attacker.circle != "VC":

            if opp.vg_grade() >= 3:

                attacker.power_battle += 5000

                if p.rg_count >= 4:

                    attacker.power_battle += 5000

                self.game.record_stat(p, c.name, "skill_activations", 1)

            return



        self.on_attack_deck(p, opp, attacker, booster=booster)

        if self.effect_registry._by_timing.get("on_attack"):
            self.effect_registry.resolve_for_card(
                self.game, self, p, opp, "on_attack",
                unit=attacker, booster=booster,
            )



    def on_attack_deck(

        self,

        p: PlayerState,

        opp: PlayerState,

        attacker: UnitState,

        booster: Optional[UnitState] = None,

    ):

        """Override in subclass for deck-specific On-Attack skills."""

        pass



    def resolve_end_of_battle(

        self,

        p: PlayerState,

        attacker: UnitState,

        booster: Optional[UnitState],

        back_slot: str,

    ):

        """Resolves Valnaat OT restand, deck-specific end-of-battle triggers, and generic Cerrgaon."""

        # 1. Valnaat OverTrigger granted auto-restand on RC

        if attacker.circle != "VC" and attacker.granted_restand_ot and not attacker.restand_ot_used:

            attacker.restand_ot_used = True

            attacker.rested = False

            attacker.stood_by_ability_this_turn = True

            self.game.log(f"  🔥 [Valnaat OT [AUTO](RC)]: Restood '{attacker.card.name}' on {attacker.circle}!")



        # 2. Deck-specific end of battle triggers

        self.on_end_of_battle_deck(p, attacker, booster, back_slot)

        if self.effect_registry._by_timing.get("on_end_of_battle"):
            self.effect_registry.resolve_for_card(
                self.game, self, p, self.game.opponent_of(p), "on_end_of_battle",
                unit=attacker, booster=booster,
            )



        # 3. Generic G1 Cerrgaon End-of-Battle trigger

        if booster is not None and p.rc.get(back_slot) == booster and (
            booster.card.name == "G1 Cerrgaon" or "せるがおん" in booster.card.name or "Cerrgaon" in booster.card.name
        ):

            opp = self.game.opponent_of(p)

            if (p.orders_played_this_turn > 0 or p.rg_count > opp.rg_count) and len(p.deck) >= 2:

                p.rc[back_slot] = None

                p.drop.append(booster.card)

                self.game.record_stat(p, booster.card.name, "skill_activations", 1)

                top2 = [p.deck.pop(0), p.deck.pop(0)]

                best_c = max(

                    top2,

                    key=lambda x: (

                        100 if x.is_sentinel else

                        90 if ("Altmile" in x.name or "Alfred" in x.name or "Soul Saver" in x.name or "リィエル" in x.name or "ガブエリウス" in x.name) else

                        85 if x.is_trigger else 70

                    ),

                )

                other_c = top2[1] if best_c == top2[0] else top2[0]

                p.hand.append(best_c)

                p.drawn_set_this_game.add(best_c.name)

                self.game.record_stat(p, best_c.name, "total_drawn", 1)

                self.game.record_stat(p, booster.card.name, "cards_drawn_by_skill", 1)

                self.game.move_card_to_deck_bottom(p, other_c)

                self.game.log(

                    f"  [Cerrgaon End-of-Battle [AUTO]]: Retired Cerrgaon -> Looked top 2, added '{best_c.name}' to Hand, put '{other_c.name}' on bottom!"

                )



    def on_end_of_battle_deck(

        self,

        p: PlayerState,

        attacker: UnitState,

        booster: Optional[UnitState],

        back_slot: str,

    ):

        """Override in subclass for deck-specific End-of-Battle skills."""

        pass



    # =========================================================================

    # 7. GUARD STEP HOOKS (CR 10.5)

    # =========================================================================

    def get_policy_params(self, p: PlayerState) -> PolicyParams:
        """Resolves effective PolicyParams (theta): per-player override > class attribute."""
        override = getattr(p, "policy_params", None)
        if isinstance(override, PolicyParams):
            return override
        if isinstance(override, dict):
            return PolicyParams.from_dict(override)
        base = self.policy_params
        if self.guard_aggression != base.guard_aggression:
            return base.with_updates(guard_aggression=self.guard_aggression)
        return base

    def plan_guard_decision(
        self,
        defender_p: PlayerState,
        attacker_p: PlayerState,
        attacker_unit: UnitState,
        atk_power: int,
        cur_def_power: int,
        atk_crit: int,
        atk_drive: int,
        avail_intercepts: List[Tuple[str, UnitState, int]],
        avail_hand_guards: List[Tuple[CardInstance, int]],
        *,
        has_free_elem: bool,
        has_paid_elem: bool,
        has_unit_pg: bool,
        has_special_pg: bool = False,
        blitz_shield_avail: int = 0,
        blitz_cost_est: float = 0.85,
        avail_blitz_orders: Optional[Sequence[BlitzOrderCandidate]] = None,
    ) -> GuardPlan:
        """Computes the optimal guard plan via UniversalGuardSolver."""
        params = self.get_policy_params(defender_p)
        return UniversalGuardSolver.plan_guard(
            self.game,
            defender_p,
            attacker_p,
            attacker_unit,
            atk_power,
            cur_def_power,
            atk_crit,
            atk_drive,
            avail_intercepts,
            avail_hand_guards,
            has_free_elem=has_free_elem,
            has_paid_elem=has_paid_elem,
            has_unit_pg=has_unit_pg,
            has_special_pg=has_special_pg,
            blitz_shield_avail=blitz_shield_avail,
            blitz_cost_est=blitz_cost_est,
            avail_blitz_orders=avail_blitz_orders,
            guard_aggression=params.guard_aggression,
            params=params,
        )

    def enumerate_guard_plans(
        self,
        defender_p: PlayerState,
        attacker_p: PlayerState,
        attacker_unit: UnitState,
        atk_power: int,
        cur_def_power: int,
        atk_crit: int,
        atk_drive: int,
        avail_intercepts: List[Tuple[str, UnitState, int]],
        avail_hand_guards: List[Tuple[CardInstance, int]],
        *,
        has_free_elem: bool,
        has_paid_elem: bool,
        has_unit_pg: bool,
        has_special_pg: bool = False,
        avail_blitz_orders: Optional[Sequence[BlitzOrderCandidate]] = None,
    ) -> Tuple[GuardPlan, List[GuardPlan]]:
        """Enumerates all legal macro guard plans ranked by UniversalGuardSolver."""
        params = self.get_policy_params(defender_p)
        return UniversalGuardSolver.enumerate_candidate_plans(
            self.game,
            defender_p,
            attacker_p,
            attacker_unit,
            atk_power,
            cur_def_power,
            atk_crit,
            atk_drive,
            avail_intercepts,
            avail_hand_guards,
            has_free_elem=has_free_elem,
            has_paid_elem=has_paid_elem,
            has_unit_pg=has_unit_pg,
            has_special_pg=has_special_pg,
            avail_blitz_orders=avail_blitz_orders,
            guard_aggression=params.guard_aggression,
            params=params,
        )

    def solve_normal_guard_cover(
        self,
        defender_p: PlayerState,
        needed_shield: int,
        avail_intercepts: List[Tuple[str, UnitState, int]],
        avail_hand_guards: List[Tuple[CardInstance, int]],
        is_lethal: bool,
        avail_blitz_orders: Optional[Sequence[BlitzOrderCandidate]] = None,
    ) -> Optional[GuardCoverSolution]:
        """Selects the minimum-sacrifice Blitz + intercept + hand guard subset achieving `needed_shield`."""
        params = self.get_policy_params(defender_p)
        return solve_minimal_sacrifice_cover(
            defender_p,
            needed_shield,
            avail_intercepts,
            avail_hand_guards,
            is_lethal,
            params=params,
            avail_blitz_orders=avail_blitz_orders,
        )

    def on_when_vg_attacked_auto(

        self,

        defender_p: PlayerState,

        attacker_p: PlayerState,

        attacker_unit: UnitState,

        atk_power: int,

        cur_def_power: int,

    ) -> int:

        """

        Override in subclass to resolve deck-specific "When VG is attacked" [AUTO] skills (Whitfred, Gallatin, Prescription Angel).

        Returns the updated `cur_def_power`.

        """

        return cur_def_power

    def try_deck_special_perfect_guard(
        self,
        defender_p: PlayerState,
        attacker_p: PlayerState,
        attacker_unit: UnitState,
        needed_shield: int,
        is_lethal: bool,
    ) -> bool:
        """Override in subclass for non-Sentinel Perfect Guards (e.g. Liael=Amorta [AUTO](GC))."""
        return False



    def should_preserve_in_hand_for_guard(

        self, defender_p: PlayerState, card: CardInstance, is_lethal: bool

    ) -> bool:

        """Override in subclass if a card in hand should not be used for non-lethal normal guarding."""

        return False



    def should_preserve_intercept(

        self, defender_p: PlayerState, slot: str, unit: UnitState, sh: int, is_lethal: bool

    ) -> bool:

        """Override in subclass if a front-row unit should not intercept a non-lethal attack."""

        return False



    def pay_special_gc_cost_on_place(self, defender_p: PlayerState, card: CardInstance, sh: int):

        """Pays special on-GC costs (e.g. Idylon EB2, Lustration Dragon 2 G2s from Drop, Lead Rabbit, Nexloto)."""

        if card.name == "G0 Effect Draw Trigger (Idylon 20k)" and sh == 20000 and defender_p.energy >= 2:

            self.game.pay_eb(defender_p, 2)

        elif "リード・ラビット" in card.name and sh >= 15000:

            if defender_p.energy >= 2:

                self.game.pay_eb(defender_p, 2)

            elif len(defender_p.soul) >= 1:

                if not defender_p.divine_skill_used_game:

                    self.game.pay_sb(defender_p, 1, exclude_names=["ゼーリス “幻創”"])

                else:

                    self.game.pay_sb(defender_p, 1)

        elif "ミスバーフ" in card.name and sh >= 15000:

            if defender_p.energy >= 2:

                self.game.pay_eb(defender_p, 2)

            elif len(defender_p.soul) >= 1:

                self.game.pay_sb(defender_p, 1)

        elif "ネクスロト" in card.name and sh == 10000 and len(defender_p.soul) >= 1:

            if not defender_p.divine_skill_used_game:

                self.game.pay_sb(defender_p, 1, exclude_names=["ゼーリス “幻創”"])

            else:

                self.game.pay_sb(defender_p, 1)

