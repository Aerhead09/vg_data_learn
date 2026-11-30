"""
Cardfight!! Vanguard Simulation Environment - Turn & Battle Orchestrator (CR ver. 4.45)
======================================================================================
Orchestrates Turn Progression (Section 9), Battle Sub-Steps (Section 10), and
Guard Step execution while delegating all deck-specific decisions to modular
policies in the `heuristics/` package.
"""

from typing import Any, List, Optional, Sequence, Tuple, Dict
from core.models import CardInstance, UnitState, CardTelemetry, PlayerState
from core.engine import VanguardGameEngine
from heuristics import BaseDeckPolicy, create_deck_policy
from heuristics.universal_guard import BlitzOrderCandidate, GuardPlan

class HeuristicPolicyEngine:

    def __init__(self, game: VanguardGameEngine, state_logger: Optional[Any] = None):

        self.game = game

        self.state_logger = state_logger

        self.policies: Dict[str, BaseDeckPolicy] = {

            "p1": create_deck_policy(game, game.p1),

            "p2": create_deck_policy(game, game.p2),

        }

        self._vg_grade_at_turn_start: int = 0
        self._current_battle_slot: Optional[str] = None
        self._current_battle_has_booster: bool = False



    def policy_for(self, p: PlayerState) -> BaseDeckPolicy:

        return self.policies[p.key]



    # =========================================================================

    # 1. PHASE DELEGATION (MULLIGAN, RIDE, MAIN)

    # =========================================================================

    def perform_mulligan(self, p: PlayerState):

        self.policy_for(p).perform_mulligan(p)



    def choose_discard_card(self, p: PlayerState, for_stride: bool = False, is_guard_step: bool = False) -> Optional[CardInstance]:

        return self.policy_for(p).choose_discard_card(p, for_stride=for_stride, is_guard_step=is_guard_step)



    def execute_ride_phase(self, p: PlayerState):

        self.policy_for(p).execute_ride_phase(p, self._vg_grade_at_turn_start)



    def execute_main_phase(self, p: PlayerState):

        self.game.phase = "MAIN"

        self.policy_for(p).execute_main_phase(p)



    # =========================================================================

    # 2. BATTLE PHASE & SUB-STEPS (CR SECTION 10)

    # =========================================================================

    def execute_battle_phase(self, p: PlayerState):

        if self.game.turn == 1:

            # CR 9.1.2.1: Player going first cannot conduct a Battle Phase on Turn 1

            return



        self.game.phase = "BATTLE"

        opp = self.game.opponent_of(p)

        pol = self.policy_for(p)



        use_search = (
            getattr(pol, "use_shallow_battle_search", False)
            and not getattr(p, "_in_shallow_search", False)
        )

        while not self.game.check_timing():

            if use_search:
                from core.state_env import VanguardStepEnv
                from heuristics.shallow_search import ShallowBattleSearch

                best_act = ShallowBattleSearch.choose_best_battle_action(
                    self.game,
                    self,
                    p,
                    rollouts_per_action=getattr(pol, "shallow_search_rollouts", 2),
                    min_iterations=getattr(pol, "shallow_search_min_iterations", 8),
                    max_iterations=getattr(pol, "shallow_search_max_iterations", 16),
                    exploration_c=getattr(pol, "shallow_search_exploration_c", 0.7),
                    lookahead_turns=getattr(pol, "shallow_search_lookahead_turns", 0),
                )
                if best_act is None or best_act.kind == "END_BATTLE":
                    break
                if self.state_logger is not None:
                    self.state_logger.log_decision(
                        self.game,
                        p,
                        "BATTLE_ATTACK",
                        {"slot": best_act.slot, "boost": best_act.boost, "source": "shallow_search"},
                    )
                VanguardStepEnv(self.game, self).step_battle(p, best_act)
                if self.game.check_timing():
                    break
                continue

            attacker_slot = pol.pick_next_attacker_slot(p)

            if attacker_slot is None:

                break

            if self.state_logger is not None:
                self.state_logger.log_decision(self.game, p, "BATTLE_ATTACK", {"slot": attacker_slot})

            self._conduct_single_battle(p, opp, attacker_slot)

            if self.game.check_timing():

                break



    def _conduct_single_battle(self, attacker_p: PlayerState, defender_p: PlayerState, slot: str):

        attacker_unit = attacker_p.vc if slot == "VC" else attacker_p.rc[slot]

        if attacker_unit is None or attacker_unit.rested or getattr(attacker_unit, 'cannot_attack', False) or defender_p.vc is None:

            return



        atk_pol = self.policy_for(attacker_p)

        attacker_p.battles_this_turn += 1

        attacker_p.sentinel_restrict_current_battle = False

        battle_num = attacker_p.battles_this_turn

        self.game.current_battle_defender = defender_p.vc
        self.game.current_battle_attacker = attacker_unit
        self._current_battle_slot = slot
        self._current_battle_has_booster = False



        # ---------------------------------------------------------------------

        # 10.4. ATTACK STEP: Rest Attacker & Choose Booster

        # ---------------------------------------------------------------------

        attacker_unit.rested = True

        self.game.record_stat(attacker_p, attacker_unit.card.name, "attacks_made", 1)



        back_slot = {"FL": "BL", "VC": "BC", "FR": "BR"}[slot]

        booster_unit: Optional[UnitState] = None

        back_cand = attacker_p.rc[back_slot]

        if (

            back_cand is not None

            and not back_cand.rested

            and self.game.can_unit_boost(attacker_p, back_cand)

            and atk_pol.should_boost_attack(attacker_p, slot, attacker_unit, back_cand)

        ):

            booster_unit = back_cand

            booster_unit.rested = True
            self._current_battle_has_booster = True



        def_power_before = self.game.get_unit_power(defender_p, defender_p.vc, is_turn_player=False)

        self.game.log(

            f"\n⚔️ [Battle #{battle_num}] {attacker_p.name}'s {slot} '{attacker_unit.card.name}'"

            + (f" (boosted by '{booster_unit.card.name}')" if booster_unit else "")

            + f" declares attack on {defender_p.name}'s VC '{defender_p.vc.card.name}' [Def Power: {def_power_before}]!"

        )



        # Trigger "When this unit attacks" [AUTO] abilities via attacker's deck policy!

        atk_pol.resolve_on_attack(attacker_p, defender_p, attacker_unit, booster=booster_unit)



        if self.game.check_timing():

            return



        # Calculate total attacking power after on-attack skills (CR 10.4.1.12.1)

        atk_power = self.game.get_unit_power(attacker_p, attacker_unit, is_turn_player=True)

        if booster_unit is not None and attacker_p.rc[back_slot] == booster_unit:

            atk_power += self.game.get_unit_power(attacker_p, booster_unit, is_turn_player=True)

        atk_crit = self.game.get_unit_crit(attacker_p, attacker_unit)

        atk_drive = self.game.get_unit_drive(attacker_p, attacker_unit)

        self.game.log(

            f"  -> [Attack Step Final Stats]: {slot} '{attacker_unit.card.name}' [Power: {atk_power}, Crit: {atk_crit}, Drive: {atk_drive}]"

        )



        # ---------------------------------------------------------------------

        # 10.5. GUARD STEP: Defender's [AUTO] When Attacked & Guard Decisions

        # ---------------------------------------------------------------------

        is_pged = self._execute_guard_step(

            attacker_p, defender_p, attacker_unit, atk_power, atk_crit, atk_drive

        )

        self._finish_battle_after_guard(
            attacker_p, defender_p, attacker_unit, booster_unit, back_slot, is_pged
        )

    def _finish_battle_after_guard(
        self,
        attacker_p: PlayerState,
        defender_p: PlayerState,
        attacker_unit: UnitState,
        booster_unit: Optional[UnitState],
        back_slot: str,
        is_pged: bool,
    ) -> None:
        """Executes Drive Step (10.6), Damage Step (10.7), and Close Step (10.8)."""
        atk_pol = self.policy_for(attacker_p)

        # ---------------------------------------------------------------------

        # 10.6. DRIVE STEP: Drive Checks (if attacking unit has Drive > 0)

        # ---------------------------------------------------------------------

        current_drive = self.game.get_unit_drive(attacker_p, attacker_unit)

        if current_drive > 0:

            if attacker_unit.circle != "VC":
                attacker_p.rg_drive_check_performed_this_turn = True

            self.game.perform_drive_check(attacker_p, current_drive)

            if self.game.check_timing():

                return



        # Recalculate Power & Crit after Drive Checks!

        final_atk_power = self.game.get_unit_power(attacker_p, attacker_unit, is_turn_player=True)

        if booster_unit is not None and attacker_p.rc[back_slot] == booster_unit:

            final_atk_power += self.game.get_unit_power(attacker_p, booster_unit, is_turn_player=True)

        final_atk_crit = self.game.get_unit_crit(attacker_p, attacker_unit)

        final_def_power = self.game.get_unit_power(defender_p, defender_p.vc, is_turn_player=False)



        # ---------------------------------------------------------------------

        # 10.7. DAMAGE STEP: Compare Power & Inflict Vanguard Damage

        # ---------------------------------------------------------------------

        hit = (not is_pged) and (final_atk_power >= final_def_power)

        if hit:

            defender_p.vg_hit_this_turn = True

            self.game.log(

                f"  🎯 [HIT!]: Attack ({final_atk_power}) >= Defense ({final_def_power}) -> Deals {final_atk_crit} Damage!"

            )

            self.game.record_stat(attacker_p, attacker_unit.card.name, "attacks_hit_vg", 1)

            self.game.inflict_damage(defender_p, final_atk_crit)

            if self.game.check_timing():

                return

        else:

            reason_str = "SENTINEL / PG" if is_pged else f"{final_atk_power} < {final_def_power}"

            self.game.log(f"  🛡️ [GUARDED / NO HIT]: ({reason_str})")



        # 10.7.1.10: Clear Guardian Circle to Drop

        for g_card in list(defender_p.gc):

            defender_p.gc.remove(g_card)

            defender_p.drop.append(g_card)



        # ---------------------------------------------------------------------

        # 10.8. CLOSE STEP: End of Battle [AUTO] Triggers & Cleanup

        # ---------------------------------------------------------------------

        atk_pol.resolve_end_of_battle(attacker_p, attacker_unit, booster_unit, back_slot)



        # Reset battle-duration buffs (CR 10.8.1.2)

        for pl in (attacker_p, defender_p):

            if pl.vc:

                pl.vc.power_battle = 0

                pl.vc.crit_battle = 0

            for u in pl.rc.values():

                if u:

                    u.power_battle = 0

                    u.crit_battle = 0

        self.game.current_battle_defender = None
        self.game.current_battle_attacker = None
        self._current_battle_slot = None
        self._current_battle_has_booster = False



    # =========================================================================

    # 3. GUARD STEP EXECUTION (CR SECTION 10.5)

    # =========================================================================

    def _eval_elementaria(self, attacker_p: PlayerState, defender_p: PlayerState, el: CardInstance) -> Tuple[bool, bool]:
        """Returns (can_play_el, is_free_el) for Elementaria Sanctitude variants."""
        other_my_crests = [cr for cr in defender_p.crest_zone if cr != "Energy Generator"]
        opp_other_crests = [cr for cr in attacker_p.crest_zone if cr != "Energy Generator"]
        has_triple_drive = bool(
            attacker_p.vc
            and (
                "Triple Drive" in attacker_p.vc.card.card_type
                or getattr(attacker_p.vc, "_odium_td_used", False)
                or (
                    attacker_p.vg_has_name("ニルヴァーナ")
                    and any(
                        (u_f := attacker_p.rc.get(fs)) is not None
                        and "ストラヴェルリーナ" in u_f.card.name
                        and self.game.is_x_overdress_active(u_f)
                        for fs in ("FL", "FR")
                    )
                )
            )
        )
        if "Crest Ver." in el.name:
            return (len(other_my_crests) == 0), (len(opp_other_crests) > 0)
        if "Elementaria Sanctitude (PG)" in el.name:
            return (defender_p.vg_grade() <= 3), has_triple_drive
        return True, (has_triple_drive or (not other_my_crests and bool(opp_other_crests)))

    def _execute_guard_step(

        self,

        attacker_p: PlayerState,

        defender_p: PlayerState,

        attacker_unit: UnitState,

        atk_power: int,

        atk_crit: int,

        atk_drive: int,

    ) -> bool:

        def_pol = self.policy_for(defender_p)

        cur_def_power = self.game.get_unit_power(defender_p, defender_p.vc, is_turn_player=False)

        cur_dmg = len(defender_p.damage)

        is_lethal = (cur_dmg + atk_crit >= 6)



        # Step A1: Generic G2 Protection Twincast (Regalis Piece) [AUTO](Drop Zone)
        elem_in_hand = [c for c in defender_p.hand if "Elementaria Sanctitude" in c.name or "清浄の盾" in c.name]
        can_play_blitz = (defender_p.orders_played_this_turn < defender_p.order_limit_this_turn)
        can_play_el, is_free_el = self._eval_elementaria(attacker_p, defender_p, elem_in_hand[0]) if elem_in_hand else (False, False)
        elem_will_fire_uncond = (
            bool(elem_in_hand) and can_play_blitz and not defender_p.only_persona_shield_order
            and can_play_el and (is_free_el or len(defender_p.hand) >= 2)
            and (is_lethal or atk_crit >= 2 or cur_dmg >= 4)
        )

        twincast_in_drop = [
            c for c in defender_p.drop if "Twincast" in c.name or "双つに連なる守護の法陣" in c.name
        ]
        if twincast_in_drop and atk_power >= cur_def_power and not elem_will_fire_uncond:
            boost_val = 5000 * defender_p.vg_grade()
            margin_a1 = 10000 if (atk_drive >= 2 and (is_lethal or atk_crit >= 2 or cur_dmg >= 4)) else 0
            needed_after = 0 if (cur_def_power + boost_val > atk_power + margin_a1 or (cur_def_power + boost_val > atk_power and atk_drive == 0)) else ((atk_power + margin_a1 - (cur_def_power + boost_val)) // 5000 + 1) * 5000
            pg_units_a1 = [c for c in defender_p.hand if c.is_sentinel and not c.is_blitz_order]
            pg_restricted_a1 = attacker_p.sentinel_restrict_current_battle or (
                attacker_unit.circle == "VC" and attacker_p.gb_count >= 2
                and ("Chronojet" in attacker_unit.card.name or "クロノジェット" in attacker_unit.card.name)
            )
            pg_will_still_fire = (
                bool(pg_units_a1) and not pg_restricted_a1 and needed_after > 0
                and (attacker_unit.circle == "VC" or atk_drive > 0 or needed_after > 15000)
                and (is_lethal or needed_after >= 30000 or (atk_crit >= 2 and needed_after >= 20000))
            )
            if not pg_will_still_fire and (
                cur_def_power + boost_val > atk_power
                or (atk_power - cur_def_power <= boost_val + 25000)
                or (is_lethal and atk_power - cur_def_power <= boost_val + 45000)
            ):
                tc = twincast_in_drop[0]

                defender_p.drop.remove(tc)

                defender_p.removed_from_fight.append(tc)

                defender_p.vc.power_battle += boost_val

                cur_def_power += boost_val

                self.game.record_stat(defender_p, tc.name, "guarded_with", 1)

                self.game.record_stat(defender_p, tc.name, "total_shield_value", boost_val)

                self.game.log(

                    f"  🛡️ [Protection Twincast [AUTO](Drop)]: Bound from Drop -> VG gets +{boost_val} Power (VG Power: {cur_def_power})!"

                )



        # Step A2: Deck-specific "When VG is attacked" [AUTO] triggers (Whitfred, Gallatin, Prescription Angel)

        cur_def_power = def_pol.on_when_vg_attacked_auto(

            defender_p, attacker_p, attacker_unit, atk_power, cur_def_power

        )



        if cur_def_power > atk_power and atk_drive == 0:

            return False

        if getattr(def_pol, "use_universal_guard_solver", False):
            return self._execute_guard_step_universal(
                attacker_p=attacker_p,
                defender_p=defender_p,
                def_pol=def_pol,
                attacker_unit=attacker_unit,
                atk_power=atk_power,
                cur_def_power=cur_def_power,
                atk_crit=atk_crit,
                atk_drive=atk_drive,
                is_lethal=is_lethal,
                elem_in_hand=elem_in_hand,
                can_play_blitz=can_play_blitz,
                can_play_el=can_play_el,
                is_free_el=is_free_el,
            )

        # Step B: Decide whether to Guard or Take the Attack

        margin = 0

        if atk_drive >= 2 and (is_lethal or atk_crit >= 2 or cur_dmg >= 4):

            margin = 10000

        needed_shield = max(0, ((atk_power + margin - cur_def_power) // 5000 + 1) * 5000)

        if cur_def_power > atk_power and atk_drive == 0:

            needed_shield = 0



        if needed_shield == 0:

            return False



        if not is_lethal and atk_crit == 1 and cur_dmg == 0 and (needed_shield >= 10000 or atk_drive >= 1):

            return False

        if not is_lethal and atk_crit == 1 and cur_dmg <= 2 and needed_shield >= 15000:

            return False

        if not is_lethal and atk_crit == 1 and cur_dmg == 3 and needed_shield >= 25000:

            return False



        # Step C1: Elementaria Sanctitude (Blitz Order Sentinel)

        if (

            elem_in_hand

            and can_play_blitz

            and not defender_p.only_persona_shield_order

            and (is_lethal or needed_shield >= 25000 or atk_crit >= 2 or cur_dmg >= 4)

        ):

            el = elem_in_hand[0]

            if can_play_el:

                if is_free_el:

                    defender_p.hand.remove(el)

                    defender_p.removed_from_fight.append(el)

                    defender_p.orders_played_this_turn += 1

                    self.game.record_stat(defender_p, el.name, "guarded_with", 1)

                    self.game.record_stat(attacker_p, attacker_unit.card.name, "pg_forced", 1)

                    self.game.log(

                        f"  🛡️✨ [{defender_p.name} Blitz Order]: Played '{el.name}' for FREE (0 Discard)! Attack cannot hit!"

                    )

                    return True

                elif len([c for c in defender_p.hand if c != el]) >= 1:

                    defender_p.hand.remove(el)

                    disc = def_pol.choose_discard_card(defender_p, for_stride=False, is_guard_step=True)

                    if disc:

                        self.game.discard_from_hand(defender_p, disc, reason="Elementaria Cost")

                        defender_p.drop.append(el)

                        defender_p.orders_played_this_turn += 1

                        self.game.record_stat(defender_p, el.name, "guarded_with", 1)

                        self.game.record_stat(attacker_p, attacker_unit.card.name, "pg_forced", 1)

                        self.game.log(

                            f"  🛡️ [{defender_p.name} Blitz Order]: Played '{el.name}' (Discarded '{disc.name}')! Attack cannot hit!"

                        )

                        return True



        # Check Guard Restriction (e.g. Chronojet Dragon GB2: opponent cannot call G1+ from hand to GC)
        guard_restrict_g1_plus = False
        if attacker_unit.circle == "VC" and attacker_p.gb_count >= 2 and ("Chronojet" in attacker_unit.card.name or "クロノジェット" in attacker_unit.card.name):
            guard_restrict_g1_plus = True

        # Check if normal shield/intercept can cover a non-VC attack without spending a PG
        normal_cover_available = False
        if attacker_unit.circle != "VC" and atk_drive == 0 and needed_shield <= 15000:
            avail_sh = sum(
                self.game.get_card_shield_value(defender_p, attacker_p, c, from_hand=True)
                for c in defender_p.hand
                if c.is_unit and not c.is_sentinel and not def_pol.should_preserve_in_hand_for_guard(defender_p, c, is_lethal)
                and not (guard_restrict_g1_plus and c.base_grade >= 1)
            ) + sum(
                self.game.get_card_shield_value(defender_p, attacker_p, u.card, from_hand=False)
                for s, u in defender_p.rc.items()
                if u and not getattr(u, "cannot_intercept", False) and self.game.can_unit_intercept(defender_p, u)
                and not def_pol.should_preserve_intercept(defender_p, s, u, 0, is_lethal)
            )
            if avail_sh >= needed_shield:
                normal_cover_available = True

        # Step C2: G1 Sentinel (PG) from Hand
        pg_units = [c for c in defender_p.hand if c.is_sentinel and not c.is_blitz_order]
        if (
            pg_units
            and not guard_restrict_g1_plus
            and not attacker_p.sentinel_restrict_current_battle
            and not normal_cover_available
            and (is_lethal or needed_shield >= 30000 or (atk_crit >= 2 and needed_shield >= 20000))
        ):

            pg = pg_units[0]

            defender_p.hand.remove(pg)

            defender_p.gc.append(pg)

            if len(defender_p.hand) == 0:

                self.game.record_stat(defender_p, pg.name, "guarded_with", 1)

                self.game.record_stat(attacker_p, attacker_unit.card.name, "pg_forced", 1)

                self.game.log(

                    f"  🛡️✨ [{defender_p.name} Sentinel]: Called '{pg.name}' with 0 cards left in hand (FREE PG)! Attack cannot hit!"

                )

                return True

            else:

                disc = def_pol.choose_discard_card(defender_p, for_stride=False, is_guard_step=True)

                if disc:

                    self.game.discard_from_hand(defender_p, disc, reason="Sentinel Cost")

                    self.game.record_stat(defender_p, pg.name, "guarded_with", 1)

                    self.game.record_stat(attacker_p, attacker_unit.card.name, "pg_forced", 1)

                    self.game.log(

                        f"  🛡️ [{defender_p.name} Sentinel]: Called '{pg.name}' (Discarded '{disc.name}')! Attack cannot hit!"

                    )

                    return True

                else:

                    defender_p.gc.remove(pg)

                    defender_p.hand.append(pg)

        # Step C3: Deck-specific non-Sentinel Perfect Guards (e.g. Liael=Amorta [AUTO](GC))
        if not guard_restrict_g1_plus and not normal_cover_available:
            if def_pol.try_deck_special_perfect_guard(
                defender_p, attacker_p, attacker_unit, needed_shield, is_lethal
            ):
                return True

        # Step D: Non-Sentinel Blitz Orders (Twincast from Hand, Oriflamme, Persona Shield)

        if defender_p.orders_played_this_turn < defender_p.order_limit_this_turn and needed_shield > 0:

            # Step D1: Protection: Twincast from Hand (Blitz Order)

            twincast_in_hand = [c for c in defender_p.hand if "Twincast" in c.name or "双つに連なる守護の法陣" in c.name]

            if (

                twincast_in_hand

                and not defender_p.regalis_piece_used_game

                and not defender_p.only_persona_shield_order

                and defender_p.vg_grade() >= 2

                and (needed_shield >= 10000 or is_lethal)

            ):

                tc = twincast_in_hand[0]

                defender_p.hand.remove(tc)

                defender_p.drop.append(tc)  # CR 9.10: Blitz Order placed in drop zone after resolution

                defender_p.orders_played_this_turn += 1

                defender_p.regalis_piece_used_game = True

                tc_boost = 10000

                defender_p.vc.power_battle += tc_boost

                cur_def_power += tc_boost

                needed_shield = max(0, needed_shield - tc_boost)

                self.game.record_stat(defender_p, tc.name, "played_as_order", 1)

                self.game.record_stat(defender_p, tc.name, "guarded_with", 1)

                self.game.record_stat(defender_p, tc.name, "total_shield_value", tc_boost)

                self.game.log(
                    f"  🛡️ [{defender_p.name} Blitz Order]: Played '{tc.name}' from Hand -> VG gets +{tc_boost} Power! (Sent to Drop Zone)"
                )

            # Step D1.5: Wings of Bonds that Lead to the Sky (天へと導く絆の翼)
            wings_in_hand = [c for c in defender_p.hand if "天へと導く絆の翼" in c.name or "Wings of Bond" in c.name]
            if (
                wings_in_hand
                and not defender_p.regalis_piece_used_game
                and not defender_p.only_persona_shield_order
                and defender_p.vg_grade() >= 2
                and (needed_shield >= 15000 or is_lethal)
                and (defender_p.face_up_damage_count >= 1 or defender_p.energy >= 3)
            ):
                wing = wings_in_hand[0]
                paid = False
                if defender_p.energy >= 3:
                    paid = self.game.pay_eb(defender_p, 3)
                elif defender_p.face_up_damage_count >= 1:
                    paid = self.game.pay_cb(defender_p, 1, source_card=wing.name)
                if paid:
                    defender_p.hand.remove(wing)
                    defender_p.bind.append(wing)
                    defender_p.orders_played_this_turn += 1
                    defender_p.regalis_piece_used_game = True
                    self.game.draw_cards(defender_p, 1, reason="Wings of Bond Draw", source_card=wing.name)
                    vg_name_sub = "Chronojet" if defender_p.vg_has_name("Chronojet") else (defender_p.vc.card.name if defender_p.vc else "")
                    bind_target = None
                    if vg_name_sub:
                        for sc in defender_p.soul:
                            if vg_name_sub in sc.name or "クロノジェット" in sc.name:
                                bind_target = ("soul", sc)
                                break
                        if not bind_target:
                            for dc in defender_p.drop:
                                if vg_name_sub in dc.name or "クロノジェット" in dc.name:
                                    bind_target = ("drop", dc)
                                    break
                    wing_boost = 15000
                    if bind_target:
                        loc, card_to_bind = bind_target
                        if loc == "soul":
                            defender_p.soul.remove(card_to_bind)
                        else:
                            defender_p.drop.remove(card_to_bind)
                        defender_p.bind.append(card_to_bind)
                        wing_boost = 25000
                        self.game.log(f"  [Wings of Bond]: Bound '{card_to_bind.name}' from {loc} -> Power +25000!")
                    defender_p.vc.power_battle += wing_boost
                    cur_def_power += wing_boost
                    needed_shield = max(0, needed_shield - wing_boost)
                    self.game.record_stat(defender_p, wing.name, "played_as_order", 1)
                    self.game.record_stat(defender_p, wing.name, "guarded_with", 1)
                    self.game.record_stat(defender_p, wing.name, "total_shield_value", wing_boost)
                    self.game.log(f"  🛡️ [{defender_p.name} Blitz Order]: Played '{wing.name}' -> VG gets +{wing_boost} Power!")

            oriflammes = [c for c in defender_p.hand if c.name == "G2 Forefront Oriflamme (Sworn Battle Flag)" or "蟲の掟" in c.name or "祭禮" in c.name or "炎麗剣舞" in c.name or "Mystery Creepy Artillery" in c.name or "アーティラリー" in c.name or "I Won What I Wanted!" in c.name]

            if (

                oriflammes

                and not defender_p.only_persona_shield_order

                and (defender_p.vg_grade() >= 2 or defender_p.vg_grade() < attacker_p.vg_grade())

            ):

                ori = oriflammes[0]

                defender_p.hand.remove(ori)

                defender_p.removed_from_fight.append(ori)

                defender_p.orders_played_this_turn += 1

                ori_boost = 15000 + (5000 if attacker_p.persona_ride_active else 0)

                defender_p.vc.power_battle += ori_boost

                cur_def_power += ori_boost

                needed_shield = max(0, needed_shield - ori_boost)

                self.game.record_stat(defender_p, ori.name, "guarded_with", 1)

                self.game.record_stat(defender_p, ori.name, "total_shield_value", ori_boost)

                self.game.log(f"  🛡️ [Blitz Order]: Played '{ori.name}' -> VG gets +{ori_boost} Power!")



                if defender_p.going_second and not defender_p.persona_shield_ticket_added_game:

                    defender_p.persona_shield_ticket_added_game = True

                    defender_p.order_limit_this_turn += 1

                    defender_p.only_persona_shield_order = True

                    ticket = CardInstance(

                        uid=99999,

                        name="Ticket: Persona Shield",

                        base_grade=0,

                        base_power=0,

                        base_shield=0,

                        card_type="Blitz Order Ticket",

                        clan_nation="Generic",

                        is_pseudo_ticket=True,

                    )

                    defender_p.hand.append(ticket)
                    defender_p.drawn_set_this_game.add(ticket.name)

                    self.game.record_stat(defender_p, ticket.name, "total_drawn", 1)

                    self.game.record_stat(defender_p, ticket.name, "games_drawn", 1)

                    self.game.log(f"    -> Added 'Ticket: Persona Shield' to Hand & +1 Order Limit this turn!")



            tickets = [c for c in defender_p.hand if c.name == "Ticket: Persona Shield"]

            if tickets and defender_p.orders_played_this_turn < defender_p.order_limit_this_turn and needed_shield > 0:

                tk = tickets[0]

                defender_p.hand.remove(tk)

                defender_p.orders_played_this_turn += 1

                defender_p.order_limit_this_turn = max(defender_p.order_limit_this_turn, 2)

                opp_other_crests = [cr for cr in attacker_p.crest_zone if cr != "Energy Generator"]

                tk_boost = 10000 + (5000 if opp_other_crests else 0)

                defender_p.vc.power_battle += tk_boost

                cur_def_power += tk_boost

                needed_shield = max(0, needed_shield - tk_boost)

                self.game.record_stat(defender_p, tk.name, "played_as_order", 1)

                self.game.record_stat(defender_p, tk.name, "guarded_with", 1)

                self.game.record_stat(defender_p, tk.name, "total_shield_value", tk_boost)

                self.game.log(f"  🛡️ [Blitz Order Ticket]: Played 'Ticket: Persona Shield' -> VG gets +{tk_boost} Power!")

            # Step D3: Stille Nacht (雪舞う夜空に祝いの歌を)
            stille_in_hand = [c for c in defender_p.hand if "雪舞う夜空" in c.name or "Stille Nacht" in c.name]
            if (
                stille_in_hand
                and defender_p.orders_played_this_turn < defender_p.order_limit_this_turn
                and not defender_p.only_persona_shield_order
                and (defender_p.vg_grade() >= 2 or defender_p.vg_grade() < attacker_p.vg_grade())
                and needed_shield > 0
            ):
                stille = stille_in_hand[0]
                defender_p.hand.remove(stille)
                defender_p.drop.append(stille)
                defender_p.orders_played_this_turn += 1
                if getattr(defender_p, "vg_hit_this_turn", False):
                    stille_boost = 30000
                else:
                    stille_boost = 20000 if attacker_unit.circle != "VC" else 10000
                defender_p.vc.power_battle += stille_boost
                cur_def_power += stille_boost
                needed_shield = max(0, needed_shield - stille_boost)
                self.game.record_stat(defender_p, stille.name, "played_as_order", 1)
                self.game.record_stat(defender_p, stille.name, "guarded_with", 1)
                self.game.record_stat(defender_p, stille.name, "total_shield_value", stille_boost)
                self.game.log(f"  🛡️ [Blitz Order]: Played '{stille.name}' -> VG gets +{stille_boost} Power! (Sent to Drop)")



        if needed_shield <= 0:

            return False



        # Step E: Normal Guard from Hand & Intercept from Front and Back Rows (CR 10.5.1.2)

        avail_intercepts: List[Tuple[str, UnitState, int]] = []
        if not getattr(defender_p, 'cannot_intercept_this_turn', False):
            for s, u in defender_p.rc.items():
                if u is not None and not getattr(u, "cannot_intercept", False) and self.game.can_unit_intercept(defender_p, u):
                    if def_pol.should_preserve_intercept(defender_p, s, u, 0, is_lethal):
                        continue
                    is_back_row = s in ("BL", "BC", "BR")
                    can_back_row_int = (
                        defender_p.vg_grade() >= 3 and ("ベリジェアクロ" in u.card.name or "Belligeacro" in u.card.name)
                    ) or (
                        defender_p.has_erosion_fantome_cage and ("幻影" in u.card.name or "Mirage" in u.card.name or "Fantôme" in u.card.name)
                    ) or ("ネクスロト" in u.card.name or "Nexloto" in u.card.name) or ("ヘニエイトラック" in u.card.name or "Henieytrack" in u.card.name)
                    if is_back_row and not can_back_row_int:
                        continue
                    sh = self.game.get_card_shield_value(defender_p, attacker_p, u.card, from_hand=False)
                    if sh > 0:
                        avail_intercepts.append((s, u, sh))



        avail_hand_guards: List[Tuple[CardInstance, int]] = []
        for c in defender_p.hand:
            if c.is_unit and not c.is_sentinel:
                if guard_restrict_g1_plus and c.base_grade >= 1:
                    continue
                if def_pol.should_preserve_in_hand_for_guard(defender_p, c, is_lethal):
                    continue
                sh = self.game.get_card_shield_value(defender_p, attacker_p, c, from_hand=True)
                if sh > 0:
                    avail_hand_guards.append((c, sh))



        total_avail_shield = sum(x[2] for x in avail_intercepts) + sum(x[1] for x in avail_hand_guards)

        if total_avail_shield < needed_shield:

            if not is_lethal:

                return False

            min_to_block = max(0, ((atk_power - cur_def_power) // 5000 + 1) * 5000)

            if total_avail_shield >= min_to_block and min_to_block > 0:

                needed_shield = min_to_block

            else:

                return False



        if not is_lethal and atk_crit == 1 and cur_dmg <= 3 and needed_shield > 25000:

            return False



        acc_shield = 0

        used_int: List[Tuple[str, UnitState, int]] = []

        used_hand: List[Tuple[CardInstance, int]] = []



        for s, u, sh in sorted(avail_intercepts, key=lambda x: x[2], reverse=True):

            if acc_shield >= needed_shield:

                break

            used_int.append((s, u, sh))

            acc_shield += sh



        avail_hand_guards.sort(key=lambda x: x[1], reverse=True)

        for c, sh in avail_hand_guards:

            if acc_shield >= needed_shield:

                break

            used_hand.append((c, sh))

            acc_shield += sh



        if acc_shield < needed_shield:

            return False



        for s, u, sh in used_int:

            defender_p.rc[s] = None

            self.game.flush_original_dress(defender_p, u)

            defender_p.gc.append(u.card)

            defender_p.vc.power_battle += sh

            self.game.record_stat(defender_p, u.card.name, "guarded_with", 1)

            self.game.record_stat(defender_p, u.card.name, "total_shield_value", sh)

            self.game.log(f"  🛡️ [Intercept {s}]: '{u.card.name}' (+{sh} Shield)")



        for c, sh in used_hand:

            defender_p.hand.remove(c)

            defender_p.gc.append(c)

            def_pol.pay_special_gc_cost_on_place(defender_p, c, sh)

            defender_p.vc.power_battle += sh

            self.game.record_stat(defender_p, c.name, "guarded_with", 1)

            self.game.record_stat(defender_p, c.name, "total_shield_value", sh)

            self.game.log(f"  🛡️ [Guard from Hand]: '{c.name}' (+{sh} Shield)")



        return False

    def _collect_normal_guard_candidates(
        self,
        attacker_p: PlayerState,
        defender_p: PlayerState,
        def_pol: BaseDeckPolicy,
        guard_restrict_g1_plus: bool,
        is_lethal: bool,
    ) -> Tuple[List[Tuple[str, UnitState, int]], List[Tuple[CardInstance, int]]]:
        avail_intercepts: List[Tuple[str, UnitState, int]] = []
        if not getattr(defender_p, "cannot_intercept_this_turn", False):
            for s, u in defender_p.rc.items():
                if u is not None and not getattr(u, "cannot_intercept", False) and self.game.can_unit_intercept(defender_p, u):
                    if def_pol.should_preserve_intercept(defender_p, s, u, 0, is_lethal):
                        continue
                    is_back_row = s in ("BL", "BC", "BR")
                    can_back_row_int = (
                        defender_p.vg_grade() >= 3 and ("ベリジェアクロ" in u.card.name or "Belligeacro" in u.card.name)
                    ) or (
                        defender_p.has_erosion_fantome_cage and ("幻影" in u.card.name or "Mirage" in u.card.name or "Fantôme" in u.card.name)
                    ) or ("ネクスロト" in u.card.name or "Nexloto" in u.card.name) or ("ヘニエイトラック" in u.card.name or "Henieytrack" in u.card.name)
                    if is_back_row and not can_back_row_int:
                        continue
                    sh = self.game.get_card_shield_value(defender_p, attacker_p, u.card, from_hand=False)
                    if sh > 0:
                        avail_intercepts.append((s, u, sh))

        avail_hand_guards: List[Tuple[CardInstance, int]] = []
        for c in defender_p.hand:
            if c.is_unit and not c.is_sentinel:
                if guard_restrict_g1_plus and c.base_grade >= 1:
                    continue
                if def_pol.should_preserve_in_hand_for_guard(defender_p, c, is_lethal):
                    continue
                sh = self.game.get_card_shield_value(defender_p, attacker_p, c, from_hand=True)
                if sh > 0:
                    avail_hand_guards.append((c, sh))

        return avail_intercepts, avail_hand_guards

    def _find_wings_of_bond_bind_target(
        self,
        defender_p: PlayerState,
    ) -> Optional[Tuple[str, CardInstance]]:
        """Finds a VG-named card in Soul (preferred) or Drop for Wings of Bond's +25k bonus."""
        vg_name_sub = (
            "Chronojet"
            if defender_p.vg_has_name("Chronojet")
            else (defender_p.vc.card.name if defender_p.vc else "")
        )
        if not vg_name_sub:
            return None
        for sc in defender_p.soul:
            if vg_name_sub in sc.name or "クロノジェット" in sc.name:
                return ("soul", sc)
        for dc in defender_p.drop:
            if vg_name_sub in dc.name or "クロノジェット" in dc.name:
                return ("drop", dc)
        return None

    def _collect_legal_blitz_candidates(
        self,
        attacker_p: PlayerState,
        defender_p: PlayerState,
        attacker_unit: UnitState,
    ) -> List[BlitzOrderCandidate]:
        """Enumerates all CR-legal non-Sentinel Blitz Order candidates in hand for exact DP."""
        if defender_p.orders_played_this_turn >= defender_p.order_limit_this_turn:
            return []

        candidates: List[BlitzOrderCandidate] = []
        opp_other_crests = [cr for cr in attacker_p.crest_zone if cr != "Energy Generator"]
        tk_boost = 10000 + (5000 if opp_other_crests else 0)

        for tk in [c for c in defender_p.hand if c.name == "Ticket: Persona Shield"]:
            candidates.append(
                BlitzOrderCandidate(
                    kind="ticket",
                    card=tk,
                    shield=tk_boost,
                    cost=0.45,
                    uses_regalis=False,
                    raises_order_limit_to_two=True,
                )
            )

        if not defender_p.only_persona_shield_order:
            if defender_p.vg_grade() >= 2 or defender_p.vg_grade() < attacker_p.vg_grade():
                oriflammes = [
                    c for c in defender_p.hand
                    if c.name == "G2 Forefront Oriflamme (Sworn Battle Flag)"
                    or "蟲の掟" in c.name or "祭禮" in c.name or "炎麗剣舞" in c.name
                    or "Mystery Creepy Artillery" in c.name or "アーティラリー" in c.name
                    or "I Won What I Wanted!" in c.name
                ]
                ori_boost = 15000 + (5000 if attacker_p.persona_ride_active else 0)
                spawns_tk = bool(defender_p.going_second and not defender_p.persona_shield_ticket_added_game)
                for ori in oriflammes:
                    candidates.append(
                        BlitzOrderCandidate(
                            kind="oriflamme",
                            card=ori,
                            shield=ori_boost,
                            cost=0.50 if spawns_tk else 0.78,
                            uses_regalis=False,
                            spawns_ticket_shield=tk_boost if spawns_tk else 0,
                            spawns_ticket_cost=0.45,
                            sets_only_persona_shield_order=spawns_tk,
                        )
                    )

                stille_in_hand = [
                    c for c in defender_p.hand
                    if "雪舞う夜空" in c.name or "Stille Nacht" in c.name
                ]
                if getattr(defender_p, "vg_hit_this_turn", False):
                    st_boost = 30000
                else:
                    st_boost = 20000 if attacker_unit.circle != "VC" else 10000
                for st in stille_in_hand:
                    candidates.append(
                        BlitzOrderCandidate(
                            kind="stille_nacht",
                            card=st,
                            shield=st_boost,
                            cost=0.82,
                            uses_regalis=False,
                        )
                    )

            if not defender_p.regalis_piece_used_game and defender_p.vg_grade() >= 2:
                twincast_in_hand = [
                    c for c in defender_p.hand
                    if "Twincast" in c.name or "双つに連なる守護の法陣" in c.name
                ]
                for tc in twincast_in_hand[:1]:
                    candidates.append(
                        BlitzOrderCandidate(
                            kind="twincast",
                            card=tc,
                            shield=10000,
                            cost=0.72,
                            uses_regalis=True,
                        )
                    )

                wings_in_hand = [
                    c for c in defender_p.hand
                    if "天へと導く絆の翼" in c.name or "Wings of Bond" in c.name
                ]
                if wings_in_hand and (defender_p.face_up_damage_count >= 1 or defender_p.energy >= 3):
                    has_bind_target = self._find_wings_of_bond_bind_target(defender_p) is not None
                    wing_sh = 25000 if has_bind_target else 15000
                    # Net sacrifice accounts for EB3/CB1 + Regalis consumption offset by Draw 1
                    wing_cost = 0.62 if defender_p.energy >= 3 else 0.78
                    candidates.append(
                        BlitzOrderCandidate(
                            kind="wings_of_bond",
                            card=wings_in_hand[0],
                            shield=wing_sh,
                            cost=wing_cost,
                            uses_regalis=True,
                        )
                    )

        return candidates

    def _execute_planned_blitz_orders(
        self,
        attacker_p: PlayerState,
        defender_p: PlayerState,
        attacker_unit: UnitState,
        used_blitz: Sequence[BlitzOrderCandidate],
        cur_def_power: int,
    ) -> int:
        """Executes only the exact Blitz Order sequence chosen by the Blitz-in-DP solver."""
        for step in used_blitz:
            if defender_p.orders_played_this_turn >= defender_p.order_limit_this_turn:
                break

            if step.kind == "twincast":
                tc = step.card
                if (
                    tc is None
                    or tc not in defender_p.hand
                    or defender_p.regalis_piece_used_game
                    or defender_p.only_persona_shield_order
                ):
                    continue
                defender_p.hand.remove(tc)
                defender_p.drop.append(tc)
                defender_p.orders_played_this_turn += 1
                defender_p.regalis_piece_used_game = True
                tc_boost = 10000
                defender_p.vc.power_battle += tc_boost
                cur_def_power += tc_boost
                self.game.record_stat(defender_p, tc.name, "played_as_order", 1)
                self.game.record_stat(defender_p, tc.name, "guarded_with", 1)
                self.game.record_stat(defender_p, tc.name, "total_shield_value", tc_boost)
                self.game.log(
                    f"  🛡️ [{defender_p.name} Blitz Order]: Played '{tc.name}' from Hand -> VG gets +{tc_boost} Power! (Sent to Drop Zone)"
                )

            elif step.kind == "wings_of_bond":
                wing = step.card
                if (
                    wing is None
                    or wing not in defender_p.hand
                    or defender_p.regalis_piece_used_game
                    or defender_p.only_persona_shield_order
                ):
                    continue
                paid = False
                if defender_p.energy >= 3:
                    paid = self.game.pay_eb(defender_p, 3)
                elif defender_p.face_up_damage_count >= 1:
                    paid = self.game.pay_cb(defender_p, 1, source_card=wing.name)
                if not paid:
                    continue
                defender_p.hand.remove(wing)
                defender_p.bind.append(wing)
                defender_p.orders_played_this_turn += 1
                defender_p.regalis_piece_used_game = True
                self.game.draw_cards(defender_p, 1, reason="Wings of Bond Draw", source_card=wing.name)
                bind_target = self._find_wings_of_bond_bind_target(defender_p)
                wing_boost = 15000
                if bind_target:
                    loc, card_to_bind = bind_target
                    if loc == "soul":
                        defender_p.soul.remove(card_to_bind)
                    else:
                        defender_p.drop.remove(card_to_bind)
                    defender_p.bind.append(card_to_bind)
                    wing_boost = 25000
                    self.game.log(f"  [Wings of Bond]: Bound '{card_to_bind.name}' from {loc} -> Power +25000!")
                defender_p.vc.power_battle += wing_boost
                cur_def_power += wing_boost
                self.game.record_stat(defender_p, wing.name, "played_as_order", 1)
                self.game.record_stat(defender_p, wing.name, "guarded_with", 1)
                self.game.record_stat(defender_p, wing.name, "total_shield_value", wing_boost)
                self.game.log(f"  🛡️ [{defender_p.name} Blitz Order]: Played '{wing.name}' -> VG gets +{wing_boost} Power!")

            elif step.kind == "oriflamme":
                ori = step.card
                if (
                    ori is None
                    or ori not in defender_p.hand
                    or defender_p.only_persona_shield_order
                ):
                    continue
                defender_p.hand.remove(ori)
                defender_p.removed_from_fight.append(ori)
                defender_p.orders_played_this_turn += 1
                ori_boost = 15000 + (5000 if attacker_p.persona_ride_active else 0)
                defender_p.vc.power_battle += ori_boost
                cur_def_power += ori_boost
                self.game.record_stat(defender_p, ori.name, "guarded_with", 1)
                self.game.record_stat(defender_p, ori.name, "total_shield_value", ori_boost)
                self.game.log(f"  🛡️ [Blitz Order]: Played '{ori.name}' -> VG gets +{ori_boost} Power!")
                if defender_p.going_second and not defender_p.persona_shield_ticket_added_game:
                    defender_p.persona_shield_ticket_added_game = True
                    defender_p.order_limit_this_turn += 1
                    defender_p.only_persona_shield_order = True
                    ticket = CardInstance(
                        uid=99999,
                        name="Ticket: Persona Shield",
                        base_grade=0,
                        base_power=0,
                        base_shield=0,
                        card_type="Blitz Order Ticket",
                        clan_nation="Generic",
                        is_pseudo_ticket=True,
                    )
                    defender_p.hand.append(ticket)
                    defender_p.drawn_set_this_game.add(ticket.name)
                    self.game.record_stat(defender_p, ticket.name, "total_drawn", 1)
                    self.game.record_stat(defender_p, ticket.name, "games_drawn", 1)
                    self.game.log("    -> Added 'Ticket: Persona Shield' to Hand & +1 Order Limit this turn!")

            elif step.kind == "ticket":
                tk = (
                    step.card
                    if (step.card is not None and step.card in defender_p.hand)
                    else next((c for c in defender_p.hand if c.name == "Ticket: Persona Shield"), None)
                )
                if tk is None:
                    continue
                defender_p.hand.remove(tk)
                defender_p.orders_played_this_turn += 1
                defender_p.order_limit_this_turn = max(defender_p.order_limit_this_turn, 2)
                opp_other_crests = [cr for cr in attacker_p.crest_zone if cr != "Energy Generator"]
                tk_boost = 10000 + (5000 if opp_other_crests else 0)
                defender_p.vc.power_battle += tk_boost
                cur_def_power += tk_boost
                self.game.record_stat(defender_p, tk.name, "played_as_order", 1)
                self.game.record_stat(defender_p, tk.name, "guarded_with", 1)
                self.game.record_stat(defender_p, tk.name, "total_shield_value", tk_boost)
                self.game.log(f"  🛡️ [Blitz Order Ticket]: Played 'Ticket: Persona Shield' -> VG gets +{tk_boost} Power!")

            elif step.kind == "stille_nacht":
                stille = step.card
                if (
                    stille is None
                    or stille not in defender_p.hand
                    or defender_p.only_persona_shield_order
                ):
                    continue
                defender_p.hand.remove(stille)
                defender_p.drop.append(stille)
                defender_p.orders_played_this_turn += 1
                if getattr(defender_p, "vg_hit_this_turn", False):
                    stille_boost = 30000
                else:
                    stille_boost = 20000 if attacker_unit.circle != "VC" else 10000
                defender_p.vc.power_battle += stille_boost
                cur_def_power += stille_boost
                self.game.record_stat(defender_p, stille.name, "played_as_order", 1)
                self.game.record_stat(defender_p, stille.name, "guarded_with", 1)
                self.game.record_stat(defender_p, stille.name, "total_shield_value", stille_boost)
                self.game.log(f"  🛡️ [Blitz Order]: Played '{stille.name}' -> VG gets +{stille_boost} Power! (Sent to Drop)")

        return cur_def_power

    def _collect_guard_step_context(
        self,
        attacker_p: PlayerState,
        defender_p: PlayerState,
        def_pol: BaseDeckPolicy,
        attacker_unit: UnitState,
        is_lethal: bool,
        elem_in_hand: List[CardInstance],
        can_play_blitz: bool,
        can_play_el: bool,
        is_free_el: bool,
    ) -> Dict[str, Any]:
        """Collects all legal PG, Intercept, Hand Guard, and Blitz Order options for Guard Step."""
        guard_restrict_g1_plus = (
            attacker_unit.circle == "VC"
            and attacker_p.gb_count >= 2
            and ("Chronojet" in attacker_unit.card.name or "クロノジェット" in attacker_unit.card.name)
        )

        has_free_elem = (
            bool(elem_in_hand)
            and can_play_blitz
            and not defender_p.only_persona_shield_order
            and can_play_el
            and is_free_el
        )
        has_paid_elem = (
            bool(elem_in_hand)
            and can_play_blitz
            and not defender_p.only_persona_shield_order
            and can_play_el
            and not is_free_el
            and len([c for c in defender_p.hand if c != elem_in_hand[0]]) >= 1
        )
        pg_units = [c for c in defender_p.hand if c.is_sentinel and not c.is_blitz_order]
        has_unit_pg = (
            bool(pg_units)
            and not guard_restrict_g1_plus
            and not attacker_p.sentinel_restrict_current_battle
        )

        avail_intercepts, avail_hand_guards = self._collect_normal_guard_candidates(
            attacker_p, defender_p, def_pol, guard_restrict_g1_plus, is_lethal
        )
        avail_blitz_orders = self._collect_legal_blitz_candidates(
            attacker_p, defender_p, attacker_unit
        )

        return {
            "guard_restrict_g1_plus": guard_restrict_g1_plus,
            "elem_in_hand": elem_in_hand,
            "pg_units": pg_units,
            "has_free_elem": has_free_elem,
            "has_paid_elem": has_paid_elem,
            "has_unit_pg": has_unit_pg,
            "avail_intercepts": avail_intercepts,
            "avail_hand_guards": avail_hand_guards,
            "avail_blitz_orders": avail_blitz_orders,
        }

    def _apply_guard_plan(
        self,
        attacker_p: PlayerState,
        defender_p: PlayerState,
        def_pol: BaseDeckPolicy,
        attacker_unit: UnitState,
        atk_power: int,
        cur_def_power: int,
        is_lethal: bool,
        plan: GuardPlan,
        ctx: Dict[str, Any],
    ) -> bool:
        """Executes a selected GuardPlan (including planned Blitz-in-DP orders, intercepts, hand, or PG)."""
        guard_restrict_g1_plus: bool = ctx["guard_restrict_g1_plus"]
        elem_in_hand: List[CardInstance] = ctx["elem_in_hand"]
        pg_units: List[CardInstance] = ctx["pg_units"]
        has_free_elem: bool = ctx["has_free_elem"]
        has_paid_elem: bool = ctx["has_paid_elem"]
        has_unit_pg: bool = ctx["has_unit_pg"]
        avail_intercepts: List[Tuple[str, UnitState, int]] = ctx["avail_intercepts"]
        avail_hand_guards: List[Tuple[CardInstance, int]] = ctx["avail_hand_guards"]
        avail_blitz_orders: List[BlitzOrderCandidate] = ctx["avail_blitz_orders"]

        if plan.mode == "no_guard":
            if is_lethal and not guard_restrict_g1_plus:
                min_block = max(0, ((atk_power - cur_def_power) // 5000 + 1) * 5000)
                if def_pol.try_deck_special_perfect_guard(
                    defender_p, attacker_p, attacker_unit, min_block, is_lethal
                ):
                    return True
            return False

        if plan.mode == "pg":
            if has_free_elem:
                el = elem_in_hand[0]
                defender_p.hand.remove(el)
                defender_p.removed_from_fight.append(el)
                defender_p.orders_played_this_turn += 1
                self.game.record_stat(defender_p, el.name, "guarded_with", 1)
                self.game.record_stat(attacker_p, attacker_unit.card.name, "pg_forced", 1)
                self.game.log(
                    f"  🛡️✨ [{defender_p.name} Blitz Order]: Played '{el.name}' for FREE (0 Discard)! Attack cannot hit!"
                )
                return True
            if has_paid_elem:
                el = elem_in_hand[0]
                defender_p.hand.remove(el)
                disc = def_pol.choose_discard_card(defender_p, for_stride=False, is_guard_step=True)
                if disc:
                    self.game.discard_from_hand(defender_p, disc, reason="Elementaria Cost")
                    defender_p.drop.append(el)
                    defender_p.orders_played_this_turn += 1
                    self.game.record_stat(defender_p, el.name, "guarded_with", 1)
                    self.game.record_stat(attacker_p, attacker_unit.card.name, "pg_forced", 1)
                    self.game.log(
                        f"  🛡️ [{defender_p.name} Blitz Order]: Played '{el.name}' (Discarded '{disc.name}')! Attack cannot hit!"
                    )
                    return True
                defender_p.hand.append(el)

            if has_unit_pg:
                pg = pg_units[0]
                defender_p.hand.remove(pg)
                defender_p.gc.append(pg)
                if len(defender_p.hand) == 0:
                    self.game.record_stat(defender_p, pg.name, "guarded_with", 1)
                    self.game.record_stat(attacker_p, attacker_unit.card.name, "pg_forced", 1)
                    self.game.log(
                        f"  🛡️✨ [{defender_p.name} Sentinel]: Called '{pg.name}' with 0 cards left in hand (FREE PG)! Attack cannot hit!"
                    )
                    return True
                disc = def_pol.choose_discard_card(defender_p, for_stride=False, is_guard_step=True)
                if disc:
                    self.game.discard_from_hand(defender_p, disc, reason="Sentinel Cost")
                    self.game.record_stat(defender_p, pg.name, "guarded_with", 1)
                    self.game.record_stat(attacker_p, attacker_unit.card.name, "pg_forced", 1)
                    self.game.log(
                        f"  🛡️ [{defender_p.name} Sentinel]: Called '{pg.name}' (Discarded '{disc.name}')! Attack cannot hit!"
                    )
                    return True
                defender_p.gc.remove(pg)
                defender_p.hand.append(pg)

            if not guard_restrict_g1_plus:
                if def_pol.try_deck_special_perfect_guard(
                    defender_p, attacker_p, attacker_unit, plan.needed_shield, is_lethal
                ):
                    return True

        needed_shield = plan.needed_shield
        if needed_shield <= 0:
            return False

        if not guard_restrict_g1_plus and (is_lethal or needed_shield >= 25000):
            if def_pol.try_deck_special_perfect_guard(
                defender_p, attacker_p, attacker_unit, needed_shield, is_lethal
            ):
                return True

        cover = plan.cover
        if cover is None:
            cover = def_pol.solve_normal_guard_cover(
                defender_p,
                needed_shield,
                avail_intercepts,
                avail_hand_guards,
                is_lethal,
                avail_blitz_orders=avail_blitz_orders,
            )
        if cover is None and is_lethal:
            min_to_block = max(0, ((atk_power - cur_def_power) // 5000 + 1) * 5000)
            if 0 < min_to_block < needed_shield:
                cover = def_pol.solve_normal_guard_cover(
                    defender_p,
                    min_to_block,
                    avail_intercepts,
                    avail_hand_guards,
                    is_lethal,
                    avail_blitz_orders=avail_blitz_orders,
                )
        if cover is None:
            return False

        if cover.used_blitz:
            cur_def_power = self._execute_planned_blitz_orders(
                attacker_p, defender_p, attacker_unit, cover.used_blitz, cur_def_power
            )

        for s, u, sh in cover.used_intercepts:
            defender_p.rc[s] = None
            self.game.flush_original_dress(defender_p, u)
            defender_p.gc.append(u.card)
            defender_p.vc.power_battle += sh
            self.game.record_stat(defender_p, u.card.name, "guarded_with", 1)
            self.game.record_stat(defender_p, u.card.name, "total_shield_value", sh)
            self.game.log(f"  🛡️ [Intercept {s}]: '{u.card.name}' (+{sh} Shield)")

        for c, sh in cover.used_hand:
            defender_p.hand.remove(c)
            defender_p.gc.append(c)
            def_pol.pay_special_gc_cost_on_place(defender_p, c, sh)
            defender_p.vc.power_battle += sh
            self.game.record_stat(defender_p, c.name, "guarded_with", 1)
            self.game.record_stat(defender_p, c.name, "total_shield_value", sh)
            self.game.log(f"  🛡️ [Guard from Hand]: '{c.name}' (+{sh} Shield)")

        return False

    def _execute_guard_step_universal(
        self,
        attacker_p: PlayerState,
        defender_p: PlayerState,
        def_pol: BaseDeckPolicy,
        attacker_unit: UnitState,
        atk_power: int,
        cur_def_power: int,
        atk_crit: int,
        atk_drive: int,
        is_lethal: bool,
        elem_in_hand: List[CardInstance],
        can_play_blitz: bool,
        can_play_el: bool,
        is_free_el: bool,
    ) -> bool:
        """Executes Guard Step decisions via BaseDeckPolicy's UniversalGuardSolver (with exact Blitz-in-DP)."""
        ctx = self._collect_guard_step_context(
            attacker_p=attacker_p,
            defender_p=defender_p,
            def_pol=def_pol,
            attacker_unit=attacker_unit,
            is_lethal=is_lethal,
            elem_in_hand=elem_in_hand,
            can_play_blitz=can_play_blitz,
            can_play_el=can_play_el,
            is_free_el=is_free_el,
        )

        plan, candidate_plans = def_pol.enumerate_guard_plans(
            defender_p,
            attacker_p,
            attacker_unit,
            atk_power,
            cur_def_power,
            atk_crit,
            atk_drive,
            ctx["avail_intercepts"],
            ctx["avail_hand_guards"],
            has_free_elem=ctx["has_free_elem"],
            has_paid_elem=ctx["has_paid_elem"],
            has_unit_pg=ctx["has_unit_pg"],
            has_special_pg=False,
            avail_blitz_orders=ctx["avail_blitz_orders"],
        )

        use_guard_search = (
            getattr(def_pol, "use_ismcts_guard_search", False)
            and not getattr(defender_p, "_in_shallow_search", False)
            and len(candidate_plans) >= 2
            and (is_lethal or len(defender_p.damage) >= 4 or atk_crit >= 2)
        )
        if use_guard_search:
            from heuristics.shallow_search import ShallowBattleSearch

            plan = ShallowBattleSearch.choose_best_guard_plan(
                self.game,
                self,
                attacker_p=attacker_p,
                defender_p=defender_p,
                attacker_unit=attacker_unit,
                atk_power=atk_power,
                cur_def_power=cur_def_power,
                atk_crit=atk_crit,
                atk_drive=atk_drive,
                candidate_plans=candidate_plans,
                min_iterations=getattr(def_pol, "shallow_search_min_iterations", 8),
                max_iterations=getattr(def_pol, "shallow_search_max_iterations", 16),
                exploration_c=getattr(def_pol, "shallow_search_exploration_c", 0.7),
                lookahead_turns=getattr(def_pol, "shallow_search_lookahead_turns", 0),
            )

        if self.state_logger is not None:
            self.state_logger.log_decision(
                self.game,
                defender_p,
                "GUARD",
                {
                    "mode": plan.mode,
                    "needed_shield": plan.needed_shield,
                    "pass_level": plan.pass_level,
                    "p_ge_1": round(plan.odds.p_ge_1, 4),
                    "p_ge_2": round(plan.odds.p_ge_2, 4),
                    "is_lethal": int(is_lethal),
                },
            )

        return self._apply_guard_plan(
            attacker_p=attacker_p,
            defender_p=defender_p,
            def_pol=def_pol,
            attacker_unit=attacker_unit,
            atk_power=atk_power,
            cur_def_power=cur_def_power,
            is_lethal=is_lethal,
            plan=plan,
            ctx=ctx,
        )



    # =========================================================================

    # 4. END PHASE (CR SECTION 9.11) & FULL MATCH LOOP

    # =========================================================================

    def execute_end_phase(self, p: PlayerState):

        self.game.phase = "END"

        if p.vc and "G Unit" in p.vc.card.card_type and p.hearts:

            g_card = p.vc.card

            g_card.face_up = True

            p.g_zone.append(g_card)

            heart_card = p.hearts.pop(0)

            p.vc = UnitState(card=heart_card, circle="VC", rested=p.vc.rested)

            self.game.log(

                f"  [End Phase CR 9.11.1]: Returned G-Unit '{g_card.name}' to G-Zone face-up (Face-up G: {p.g_zone_face_up_count}). Heart '{heart_card.name}' is now VG!"

            )



        # Ars Vairina [AUTO](RC): Retire at end of turn if +1 Critical was chosen
        for slot_e, u_e in list(p.rc.items()):
            if u_e is not None and getattr(u_e, "ars_retire_at_eot", False):
                p.rc[slot_e] = None
                p.drop.append(u_e.card)
                for od_c in list(getattr(u_e, "original_dress", [])):
                    p.drop.append(od_c)
                if hasattr(u_e, "original_dress"):
                    u_e.original_dress.clear()
                self.game.log(f"  [End Phase - Ars Vairina]: Retired '{u_e.card.name}' and its originalDress from {slot_e} to Drop.")

        # Sealed Blaze Sword, Dyaava [AUTO](VC): If drive +1 was used, put Dyaava into drop at end of turn
        if getattr(p, "dyaava_drop_at_eot", False) and getattr(p, "armed_right", None) is not None and "ディヤーヴァ" in p.armed_right.name:
            dy = p.armed_right
            p.armed_right = None
            p.drop.append(dy)
            self.game.log(f"  [End Phase - Dyaava]: Put armed '{dy.name}' into Drop after Drive +1 battle.")

        # Sealed Blaze Hammer, Suriiya [AUTO](VC): At end of turn, put into drop -> recover a different Right Deity Arms from drop to hand
        if getattr(p, "armed_right", None) is not None and "スーリヤ" in p.armed_right.name:
            diff_right = sorted(
                [c for c in p.drop if ("ディヤーヴァ" in c.name or "トヴァシュトリ" in c.name) and c.name != p.armed_right.name],
                key=lambda c: (0 if "ディヤーヴァ" in c.name else 1, c.name, c.uid),
            )
            if diff_right:
                sur = p.armed_right
                p.armed_right = None
                p.drop.append(sur)
                rec = diff_right[0]
                p.drop.remove(rec)
                p.hand.append(rec)
                self.game.record_stat(p, sur.name, "skill_activations", 1)
                self.game.log(f"  [End Phase - Suriiya]: Put '{sur.name}' into Drop -> Recovered '{rec.name}' to Hand!")

        for pl in (self.game.p1, self.game.p2):

            pl.persona_ride_active = False

            pl.stridden_this_turn = False

            pl.orders_played_this_turn = 0

            pl.order_limit_this_turn = 1

            pl.only_persona_shield_order = False

            if getattr(pl, "estacion_mode", None) == "offense" and pl == p:
                pl.estacion_mode = None
            elif getattr(pl, "estacion_mode", None) == "defense" and pl != p:
                pl.estacion_mode = None

            pl.varga_attacks_this_turn = 0
            pl.varga_cb_reduction_turn = False
            pl.varga_act_used_turn = False
            pl.nabilla_used_turn = False
            pl.opp_rgs_retired_this_turn = 0
            pl.protected_bounce_target = None
            pl.cannot_intercept_this_turn = False

            pl.crest_grade_0_applied_turn = False
            pl.clockwise_used_this_turn = False

            pl.next_heart_altmile_cb_reduction = 0

            pl.crest_altmile_bounce_used_turn = False

            pl.rg_called_by_rg_skill_in_battle_phase = False

            pl.vg_restood_this_battle_phase = False

            pl.battles_this_turn = 0

            pl.ridden_this_turn = False
            pl.vg_attack_count_turn = 0
            pl.lubna_restand_used = False
            pl.lubna_g3_soul_guard_used_turn = False
            pl.lubna_g2_soul_guard_used_turn = False
            pl.petie_used_turn = False
            pl.legioned_this_turn = False
            pl.rg_pre_vg_attacked = False

            pl.whitfred_drop_guard_used_turn = False

            pl.gallatin_drop_guard_used_turn = False

            pl.soul_saver_armed_this_turn = False

            pl.dissection_cc_used_turn = False

            pl.unit_placed_by_ability_this_turn = False

            pl.overlord_vc_restand_used = False
            pl.flames_drop_used_this_turn = False
            pl.elmo_soul_used_turn = False
            pl.vortex_act_used_turn = False
            pl.opp_rg_retired_this_turn = False
            pl.vg_hit_this_turn = False
            pl.dyaava_front_buff_count = 0
            pl.dyaava_drop_at_eot = False
            pl.bowdhanath_guard_used_turn = False
            pl.almov_front_rg_buff_count = 0
            pl.unit_placed_by_divine_vg_this_turn = False
            pl.rg_drive_check_performed_this_turn = False
            pl.amartinoa_ot_active_turn = False

            for u_rc in pl.rc.values():

                if u_rc:

                    u_rc.cannot_attack = False
                    u_rc.yuika_buff_used_turn = False
                    u_rc.rc_restand_used = False
                    u_rc.stood_by_ability_this_turn = False
                    u_rc.ars_retire_at_eot = False
                    if getattr(u_rc, "cannot_be_chosen_until_turn", 0) and self.game.turn >= getattr(u_rc, "cannot_be_chosen_until_turn", 0):
                        u_rc.cannot_be_chosen = False
                        u_rc.cannot_be_chosen_until_turn = 0
                    u_rc.used_1_per_turn.clear()

            if pl.vc:

                pl.vc.power_turn = 0

                pl.vc.power_battle = 0

                pl.vc.crit_turn = 0

                pl.vc.crit_battle = 0

                pl.vc.drive_turn = 0

                pl.vc.used_1_per_turn.clear()

            for u in pl.rc.values():

                if u:

                    u.power_turn = 0

                    u.power_battle = 0

                    u.crit_turn = 0

                    u.crit_battle = 0

                    u.drive_turn = 0

                    u.called_this_turn = False

                    u.called_by_ability = False

                    u.called_by_vg_ability = False

                    u.called_by_altmile_ability = False

                    u.used_1_per_turn.clear()

                    u.granted_restand_ot = False

                    u.restand_ot_used = False

                    if hasattr(u, "cannot_intercept"):
                        u.cannot_intercept = False



    def run_full_game(self, max_turns: int = 30) -> str:

        # 1. Shuffle & Draw 5 Opening Cards (CR 8.2.1.7)

        self.game.rng.shuffle(self.game.p1.deck)

        self.game.rng.shuffle(self.game.p2.deck)

        for _ in range(5):

            self.game.p1.hand.append(self.game.p1.deck.pop(0))

            self.game.p2.hand.append(self.game.p2.deck.pop(0))



        # 2. Mulligan (CR 8.2.1.8)

        self.perform_mulligan(self.game.p1)

        self.perform_mulligan(self.game.p2)



        # 3. Main Turn Loop (CR Section 9)

        while self.game.turn < max_turns and self.game.winner is None:

            self.game.turn += 1

            tp_key = "p1" if (self.game.turn % 2 == 1) else "p2"

            self.game.turn_player_key = tp_key

            tp = self.game.players[tp_key]



            self._vg_grade_at_turn_start = tp.vg_grade()

            if self.state_logger is not None:
                self.state_logger.log_turn_start(self.game, tp)

            self.game.log(

                f"\n========================================================================\n"

                f"TURN {self.game.turn}: {tp.name} (VG: {tp.vc.card.name}, Dmg: {len(tp.damage)}, Hand: {len(tp.hand)}, Deck: {len(tp.deck)})"

            )



            # 9.2. Stand Phase

            self.game.phase = "STAND"

            if tp.vc:

                tp.vc.rested = False

            for u in tp.rc.values():

                if u:

                    if getattr(u, "cannot_stand", False):
                        u.cannot_stand = False
                        self.game.log(f"  ❄️ [{u.circle}]: Paralyzed by opponent ('{u.card.name}') -> Could not Stand this turn!")
                    else:
                        u.rested = False

            if self.game.check_timing():

                break



            # 9.3. Draw Phase

            self.game.phase = "DRAW"

            self.game.draw_cards(tp, 1, reason="Turn Draw")

            if self.game.check_timing():

                break



            # 9.6. Ride Phase (Ride Step + Stride Step)

            self.execute_ride_phase(tp)

            if self.game.check_timing():

                break



            # 9.9. Main Phase

            self.execute_main_phase(tp)

            if self.game.check_timing():

                break



            # 9.10. Battle Phase

            self.execute_battle_phase(tp)

            if self.game.check_timing():

                break

            if self.state_logger is not None and self.game.turn >= 2:
                self.state_logger.log_decision(self.game, tp, "BATTLE_END")



            # 9.11. End Phase

            self.execute_end_phase(tp)

            # 9.12. Check Extra Turn (e.g. Liael=Odium Divine Skill, CR 9.1)
            if getattr(tp, "has_extra_turn", False) and self.game.winner is None:
                tp.has_extra_turn = False
                self.game.log(f"\n========================================================================\n⏳ *** EXTRA TURN (DIVINE SKILL) for {tp.name}! ***")
                # Stand Phase
                if tp.vc:
                    tp.vc.rested = False
                for u in tp.rc.values():
                    if u and not getattr(u, "cannot_stand", False):
                        u.rested = False
                # Draw Phase
                self.game.draw_cards(tp, 1, reason="Extra Turn Draw")
                # Skip Ride Phase & Main Phase
                # Drive -1 for the extra turn
                if tp.vc:
                    tp.vc.drive_turn = -1
                # Battle Phase
                self.execute_battle_phase(tp)
                # End Phase
                self.execute_end_phase(tp)

            if self.game.check_timing():

                break



        # Finalize game telemetry

        if self.game.telemetry:

            for pl in (self.game.p1, self.game.p2):

                p_tel = self.game.telemetry.get(pl.profile_key, {})

                won = (self.game.winner == pl.key)

                for c_name, tel_obj in p_tel.items():

                    tel_obj.games_played += 1

                    if c_name in pl.drawn_set_this_game:

                        tel_obj.games_drawn += 1

                        if won:

                            tel_obj.games_won_when_drawn += 1

                if not won:

                    for hc in pl.hand:

                        if hc.name in p_tel:

                            p_tel[hc.name].stuck_in_hand_at_end += 1



        result_winner = self.game.winner or "draw"
        if self.state_logger is not None:
            self.state_logger.finalize_game(result_winner)
        return result_winner

