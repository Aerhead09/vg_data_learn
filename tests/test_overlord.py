"""
Unit Test Suite: Dragonic Overlord (172REC - DZ-SS15 Kai Start Deck Tuning)
===========================================================================
Tests full compliance with agent.md guidelines (CR 4.45):
- Zero API Hallucination
- Policy factory mapping
- Mulligan contract
- Rideline (Conroe, Bahr G1 search, Nehalem top 7 search)
- Nehalem drop superior call / CB reduction
- Persona ride across different-named Kai G3s (Overlord & Vortex)
- Overlord VC restand (with Twin Drive and front row buff on Persona Ride)
- Overlord RC restand (EB3)
- Vortex Dragon front-row wipe & column restand
- Promised Fire Elmo boost draw & soul 18k base power upgrade
- Flames of the Apocalypse Order hand & drop ACT
- Shield values (Vortex 10k shield on GC, Misbah 20k shield)
"""

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.engine import VanguardGameEngine
from core.orchestrator import HeuristicPolicyEngine
from core.models import UnitState, CardInstance
from heuristics.overlord_policy import OverlordPolicy


class TestOverlordPolicy(unittest.TestCase):
    def setUp(self):
        self.game = VanguardGameEngine("overlord_172rec", "altmile_tuning_1_preconstruct", verbose=False)
        self.orchestrator = HeuristicPolicyEngine(self.game)
        self.policy = self.orchestrator.policy_for(self.game.p1)

    def test_01_policy_instantiation(self):
        """Verifies policy factory maps correctly to OverlordPolicy."""
        self.assertIsInstance(self.policy, OverlordPolicy)
        self.assertEqual(self.game.p1.profile_key, "overlord_172rec")
        self.assertEqual(self.game.p1.vc.card.name, "リザードソルジャー コンロー")

    def test_02_mulligan_contract(self):
        """Verifies select_mulligan_keeps keeps key cards and filters all triggers."""
        p = self.game.p1
        p.hand.clear()
        c_overlord = CardInstance(1, "ドラゴニック・オーバーロード", 3, 13000, 0, "Normal Unit", "Dragon Empire")
        c_vortex = CardInstance(2, "ボーテックス・ドラゴン", 3, 13000, 0, "Normal Unit", "Dragon Empire")
        c_nehalem = CardInstance(3, "ドラゴンナイト ネハーレン", 2, 10000, 5000, "Normal Unit", "Dragon Empire")
        c_crit = CardInstance(4, "魔竜導師 ラクシャ", 0, 5000, 15000, "Trigger Unit (Critical)", "Dragon Empire")
        c_heal = CardInstance(5, "ドラゴンモンク ゲンジョウ", 0, 5000, 15000, "Trigger Unit (Heal)", "Dragon Empire")

        p.hand = [c_overlord, c_vortex, c_nehalem, c_crit, c_heal]
        keep, put_back = self.policy.select_mulligan_keeps(p)

        self.assertIn(c_overlord, keep)
        self.assertIn(c_nehalem, keep)
        self.assertIn(c_crit, put_back)
        self.assertIn(c_heal, put_back)
        self.assertEqual(len(keep) + len(put_back), 5)

    def test_03_gojo_ride_discard(self):
        """Verifies Gojo discarded in Ride Phase calls itself to RC, draws 1 and discards 1."""
        p = self.game.p1
        p.soul = [CardInstance(10, "S1", 0, 5000, 10000, "Normal Unit", "Dragon Empire"), CardInstance(11, "S2", 0, 5000, 10000, "Normal Unit", "Dragon Empire")]
        c_gojo = CardInstance(12, "ドラゴンモンク ゴジョー", 1, 8000, 5000, "Normal Unit", "Dragon Empire")
        p.drop.append(c_gojo)
        p.hand = [CardInstance(13, "H1", 2, 10000, 5000, "Normal Unit", "Dragon Empire")]

        init_hand_len = len(p.hand)
        self.policy.on_ride_deck_discard(p, c_gojo)

        # Gojo was called to RC (e.g. BC)
        gojo_on_rc = any(u is not None and "ゴジョー" in u.card.name for u in p.rc.values())
        self.assertTrue(gojo_on_rc)
        # Net hand length preserved (drew 1, discarded 1)
        self.assertEqual(len(p.hand), init_hand_len)

    def test_04_rideline_bahr_and_nehalem(self):
        """Verifies riding Nehalem over Bahr triggers Bahr G1 search and Nehalem top 7 search."""
        p = self.game.p1
        p.damage = [{"card": CardInstance(20, "D1", 1, 8000, 5000, "Normal Unit", "Dragon Empire"), "face_up": True}]

        old_vg = CardInstance(21, "鎧の化身 バー", 1, 8000, 5000, "Normal Unit", "Dragon Empire")
        new_vg = CardInstance(22, "ドラゴンナイト ネハーレン", 2, 10000, 5000, "Normal Unit", "Dragon Empire")
        p.vc = UnitState(new_vg, circle="VC")

        init_hand = len(p.hand)
        self.policy.on_ride(p, old_vg, new_vg)

        # Bahr searched G1 (+1) and Nehalem searched top 7 (+1) -> Hand +2!
        self.assertEqual(len(p.hand), init_hand + 2)

    def test_05_nehalem_drop_superior_call(self):
        """Verifies G3 Kai placed on VC superior-calls Nehalem from Drop with +5000 Power."""
        p = self.game.p1
        c_neh = CardInstance(30, "ドラゴンナイト ネハーレン", 2, 10000, 5000, "Normal Unit", "Dragon Empire")
        p.drop.append(c_neh)

        old_vg = CardInstance(31, "ドラゴンナイト ネハーレン", 2, 10000, 5000, "Normal Unit", "Dragon Empire")
        new_vg = CardInstance(32, "ドラゴニック・オーバーロード", 3, 13000, 0, "Normal Unit", "Dragon Empire")
        p.vc = UnitState(new_vg, circle="VC")

        self.policy.on_ride(p, old_vg, new_vg)

        # Nehalem should be on FL or FR
        neh_u = p.rc.get("FL") or p.rc.get("FR")
        self.assertIsNotNone(neh_u)
        self.assertEqual(neh_u.card.name, c_neh.name)
        self.assertEqual(neh_u.power_turn, 5000)
        self.assertEqual(p.vc.power_turn, 5000)

    def test_06_persona_ride_different_names(self):
        """Verifies riding Overlord over Vortex Dragon triggers Persona Ride (+10k to front row, draw 1)."""
        p = self.game.p1
        old_vg = CardInstance(40, "ボーテックス・ドラゴン", 3, 13000, 0, "Normal Unit", "Dragon Empire")
        p.vc = UnitState(old_vg, circle="VC")
        c_overlord = CardInstance(41, "ドラゴニック・オーバーロード", 3, 13000, 0, "Normal Unit", "Dragon Empire")
        p.hand.append(c_overlord)

        init_hand = len(p.hand)
        self.policy.execute_g3_plus_normal_ride(p)

        self.assertTrue(p.persona_ride_active)
        self.assertEqual(p.vc.card.name, "ドラゴニック・オーバーロード")
        # Persona ride drew 1 card (net hand change is 0: rode 1 card, drew 1)
        self.assertEqual(len(p.hand), init_hand)

    def test_07_overlord_vc_restand(self):
        """Verifies Overlord on VC attacks, pays CB1 to stand with Drive -1 (and Twin Drive on Persona Ride)."""
        p = self.game.p1
        c_overlord = CardInstance(50, "ドラゴニック・オーバーロード", 3, 13000, 0, "Normal Unit", "Dragon Empire")
        u_overlord = UnitState(c_overlord, circle="VC")
        p.vc = u_overlord
        p.damage = [{"card": CardInstance(51, "D1", 1, 8000, 5000, "Normal Unit", "Dragon Empire"), "face_up": True}]
        p.persona_ride_active = True
        p.hand = [CardInstance(52, "Fodder", 1, 8000, 5000, "Normal Unit", "Dragon Empire")]

        # Attack
        u_overlord.rested = True
        self.policy.on_end_of_battle_deck(p, u_overlord, None, "BC")

        # Stood!
        self.assertFalse(u_overlord.rested)
        # Drive should be Twin Drive (base 2 - 1 + 1 = 2)
        self.assertEqual(self.game.get_unit_drive(p, u_overlord), 2)
        # Front row got +5000 power
        self.assertEqual(u_overlord.power_turn, 5000)

    def test_08_overlord_rc_restand(self):
        """Verifies Overlord on RC pays EB3 to stand only when attacking a rear-guard (CR 10.8)."""
        p = self.game.p1
        opp = self.game.p2
        p.energy = 3
        c_overlord = CardInstance(60, "ドラゴニック・オーバーロード", 3, 13000, 0, "Normal Unit", "Dragon Empire")
        u_rc = self.game.place_unit_on_rc(p, c_overlord, "FR")
        u_rc.rested = True

        # Case A: Attacked opponent Vanguard -> MUST NOT restand!
        self.game.current_battle_defender = opp.vc
        self.policy.on_end_of_battle_deck(p, u_rc, None, "BR")
        self.assertTrue(u_rc.rested)
        self.assertEqual(p.energy, 3)

        # Case B: Attacked opponent Rear-Guard -> Pays EB3 and Stands!
        opp_rg = UnitState(CardInstance(65, "OppRG", 2, 10000, 5000, "Normal Unit", "Keter"), circle="FL")
        self.game.current_battle_defender = opp_rg
        self.policy.on_end_of_battle_deck(p, u_rc, None, "BR")
        self.assertFalse(u_rc.rested)
        self.assertEqual(p.energy, 0)
        self.game.current_battle_defender = None

    def test_09_vortex_dragon_wipe_and_column_stand(self):
        """Verifies Vortex Dragon ACT wipes opponent front row, and upon attack stands rear-guard columns."""
        p = self.game.p1
        opp = self.game.p2
        c_vortex = CardInstance(70, "ボーテックス・ドラゴン", 3, 13000, 0, "Normal Unit", "Dragon Empire")
        u_vortex = UnitState(c_vortex, circle="VC")
        p.vc = u_vortex
        p.damage = [{"card": CardInstance(71, "D1", 1, 8000, 5000, "Normal Unit", "Dragon Empire"), "face_up": True}]
        p.soul = [CardInstance(72, "ドラゴニック・オーバーロード", 3, 13000, 0, "Normal Unit", "Dragon Empire")]

        # Opponent front row
        opp.rc["FL"] = UnitState(CardInstance(73, "OppUnit", 2, 10000, 5000, "Normal Unit", "Keter"), circle="FL")

        # Our rear-guard column (FL and BL)
        u_fl = self.game.place_unit_on_rc(p, CardInstance(74, "OurFL", 2, 10000, 5000, "Normal Unit", "Dragon Empire"), "FL")
        u_fl.rested = True

        # Main phase ACT
        self.policy.execute_main_phase(p)

        # Opponent FL was retired!
        self.assertIsNone(opp.rc.get("FL"))

        # Vortex attacks -> column restands with +5000
        self.policy.on_attack_deck(p, opp, u_vortex)
        self.assertFalse(u_fl.rested)
        self.assertEqual(u_fl.power_turn, 5000)

    def test_10_elmo_boost_and_soul_act(self):
        """Verifies Elmo boosts -> soul charges and draws 1; and from soul upgrades VG base power to 18k."""
        p = self.game.p1
        opp = self.game.p2
        p.vc = UnitState(CardInstance(79, "ドラゴニック・オーバーロード", 3, 13000, 0, "Normal Unit", "Dragon Empire"), circle="VC")
        opp.vc = UnitState(CardInstance(80, "OppG3", 3, 13000, 0, "Normal Unit", "Keter"), circle="VC")
        c_elmo = CardInstance(81, "約束の火 エルモ", 1, 8000, 5000, "Normal Unit", "Dragon Empire")
        u_elmo = self.game.place_unit_on_rc(p, c_elmo, "BC")

        init_hand = len(p.hand)
        # End of battle boosted
        self.policy.on_end_of_battle_deck(p, p.vc, u_elmo, "BC")

        # Elmo is in soul, hand drew 1
        self.assertIsNone(p.rc.get("BC"))
        self.assertIn(c_elmo, p.soul)
        self.assertEqual(len(p.hand), init_hand + 1)

        # Next Main Phase: Elmo ACT from soul
        self.policy.execute_main_phase(p)
        self.assertIn(c_elmo, p.bind)
        # VG base power upgrade to 18000 (+5000)
        self.assertEqual(p.vc.power_turn, 5000)

    def test_11_flames_of_apocalypse_order(self):
        """Verifies Flames of Apocalypse Order in drop pays EB3 to activate Persona Ride."""
        p = self.game.p1
        p.vc = UnitState(CardInstance(89, "ドラゴニック・オーバーロード", 3, 13000, 0, "Normal Unit", "Dragon Empire"), circle="VC")
        p.energy = 3
        c_order = CardInstance(90, "紅蓮に染まりし、黙示録の炎", 1, 0, 0, "Normal Order", "Dragon Empire")
        p.drop.append(c_order)
        p.hand = [CardInstance(91, "Fodder", 1, 8000, 5000, "Normal Unit", "Dragon Empire")]

        self.policy.execute_main_phase(p)

        self.assertTrue(p.persona_ride_active)
        self.assertIn(c_order, p.bind)
        self.assertEqual(p.energy, 0)

    def test_12_vortex_gc_shield(self):
        """Verifies Vortex Dragon on GC gets 10000 shield when VG has Kai icon."""
        defender = self.game.p1
        attacker = self.game.p2
        c_vortex = CardInstance(100, "ボーテックス・ドラゴン", 3, 13000, 0, "Normal Unit", "Dragon Empire")

        sh = self.game.get_card_shield_value(defender, attacker, c_vortex)
        self.assertEqual(sh, 10000)

    def test_13_discard_max_priority(self):
        """Verifies max discard priority preserves Sentinels and discards combo pieces (Gojo/Nehalem)."""
        p = self.game.p1
        c_sentinel = CardInstance(110, "ワイバーンガード バリィ", 1, 6000, 0, "Normal Unit", "Dragon Empire")
        c_sentinel.card_type = "Normal Unit"
        c_gojo = CardInstance(111, "ドラゴンモンク ゴジョー", 1, 8000, 5000, "Normal Unit", "Dragon Empire")
        p.hand = [c_sentinel, c_gojo]

        # Gojo on-place cycle discard
        p.drop.append(c_gojo)
        self.policy.on_ride_deck_discard(p, c_gojo)

        # Sentinel MUST still be in hand; Gojo discarded (or called)
        self.assertIn(c_sentinel, p.hand)

    def test_14_order_limit_cr63(self):
        """Verifies playing Flames of Apocalypse prevents playing Primordial Bonfire in same turn (CR 6.3)."""
        p = self.game.p1
        p.vc = UnitState(CardInstance(120, "ドラゴニック・オーバーロード", 3, 13000, 0, "Normal Unit", "Dragon Empire"), circle="VC")
        c_flames = CardInstance(121, "紅蓮に染まりし、黙示録の炎", 1, 0, 0, "Normal Order", "Dragon Empire")
        c_bonfire = CardInstance(122, "心に熾るは原初の篝火", 3, 0, 0, "Normal Order", "Dragon Empire")
        p.hand = [c_flames, c_bonfire, CardInstance(123, "Fodder", 1, 8000, 5000, "Normal Unit", "Dragon Empire")]

        self.policy.execute_main_phase(p)

        # Flames was played
        self.assertEqual(p.orders_played_this_turn, 1)
        # Bonfire could NOT be played because order limit (1/turn) reached!
        self.assertIn(c_bonfire, p.hand)

    def test_15_flames_drop_requires_overlord_vg(self):
        """Verifies Flames of Apocalypse Drop ACT cannot activate if Vanguard is Vortex Dragon."""
        p = self.game.p1
        # Vanguard is Vortex Dragon, NOT Overlord!
        p.vc = UnitState(CardInstance(130, "ボーテックス・ドラゴン", 3, 13000, 0, "Normal Unit", "Dragon Empire"), circle="VC")
        p.energy = 3
        c_order = CardInstance(131, "紅蓮に染まりし、黙示録の炎", 1, 0, 0, "Normal Order", "Dragon Empire")
        p.drop.append(c_order)
        p.hand = [CardInstance(132, "Fodder", 1, 8000, 5000, "Normal Unit", "Dragon Empire")]

        self.policy.execute_main_phase(p)

        # Persona Ride must NOT activate because VG is not Overlord!
        self.assertFalse(p.persona_ride_active)
        self.assertIn(c_order, p.drop)
        self.assertEqual(p.energy, 3)

    def test_16_vortex_column_buff_standing_units(self):
        """Verifies Vortex Dragon grants +5000 Power to all units in chosen column, including standing units."""
        p = self.game.p1
        opp = self.game.p2
        c_vortex = CardInstance(140, "ボーテックス・ドラゴン", 3, 13000, 0, "Normal Unit", "Dragon Empire")
        u_vortex = UnitState(c_vortex, circle="VC")
        p.vc = u_vortex
        p.vortex_restand_columns_granted = 1

        # Front is rested, back is already standing
        u_fl = self.game.place_unit_on_rc(p, CardInstance(141, "FLUnit", 2, 10000, 5000, "Normal Unit", "Dragon Empire"), "FL")
        u_fl.rested = True
        u_bl = self.game.place_unit_on_rc(p, CardInstance(142, "BLUnit", 1, 8000, 5000, "Normal Unit", "Dragon Empire"), "BL")
        u_bl.rested = False

        self.policy.on_attack_deck(p, opp, u_vortex)

        # Both units in the column must receive +5000 Power!
        self.assertEqual(u_fl.power_turn, 5000)
        self.assertEqual(u_bl.power_turn, 5000)
        self.assertFalse(u_fl.rested)

    def test_17_berserk_dragon_sb2_fallback(self):
        """Verifies Berserk Dragon pays SB2 when CB is 0."""
        p = self.game.p1
        opp = self.game.p2
        p.vc = UnitState(CardInstance(154, "ドラゴニック・オーバーロード", 3, 13000, 0, "Normal Unit", "Dragon Empire"), circle="VC")
        p.damage = []  # 0 CB
        p.soul = [CardInstance(150, "S1", 1, 8000, 5000, "Normal Unit", "Dragon Empire"),
                  CardInstance(151, "S2", 1, 8000, 5000, "Normal Unit", "Dragon Empire")]
        c_ber = CardInstance(152, "バーサーク・ドラゴン", 2, 10000, 5000, "Normal Unit", "Dragon Empire")
        p.hand = [c_ber]

        # Opponent has 1 RG
        opp.rc["FL"] = UnitState(CardInstance(153, "OppRG", 2, 10000, 5000, "Normal Unit", "Keter"), circle="FL")

        self.policy.execute_main_phase(p)

        # Berserk paid SB2 (soul reduced by 2) and retired opponent's RG!
        self.assertEqual(len(p.soul), 0)
        self.assertIsNone(opp.rc.get("FL"))

    def test_18_overlord_vc_restand_multi_turn(self):
        """Verifies Overlord on VC can restand across multiple turns (verifying turn reset)."""
        p = self.game.p1
        c_overlord = CardInstance(160, "ドラゴニック・オーバーロード", 3, 13000, 0, "Normal Unit", "Dragon Empire")
        u_overlord = UnitState(c_overlord, circle="VC")
        p.vc = u_overlord

        # TURN A
        p.damage = [{"card": CardInstance(161, "D1", 1, 8000, 5000, "Normal Unit", "Dragon Empire"), "face_up": True}]
        u_overlord.rested = True
        self.policy.on_end_of_battle_deck(p, u_overlord, None, "BC")
        self.assertFalse(u_overlord.rested)  # Restood on Turn A!
        self.assertTrue(p.overlord_vc_restand_used)

        # End phase reset
        self.orchestrator.execute_end_phase(p)
        self.assertFalse(p.overlord_vc_restand_used)  # Flag reset!

        # TURN B
        p.damage = [{"card": CardInstance(162, "D2", 1, 8000, 5000, "Normal Unit", "Dragon Empire"), "face_up": True}]
        u_overlord.rested = True
        self.policy.on_end_of_battle_deck(p, u_overlord, None, "BC")
        self.assertFalse(u_overlord.rested)  # Restood on Turn B as well!
        self.assertTrue(p.overlord_vc_restand_used)

    def test_19_flames_drop_blocked_after_g2_ride(self):
        """Verifies Flames of Apocalypse Drop ACT cannot activate on the turn you rode from G2."""
        p = self.game.p1
        self.game.turn = 5
        old_vg = CardInstance(170, "ドラゴンナイト ネハーレン", 2, 10000, 5000, "Normal Unit", "Dragon Empire")
        new_vg = CardInstance(171, "ドラゴニック・オーバーロード", 3, 13000, 0, "Normal Unit", "Dragon Empire")
        p.vc = UnitState(new_vg, circle="VC")
        p.energy = 3
        c_order = CardInstance(172, "紅蓮に染まりし、黙示録の炎", 1, 0, 0, "Normal Order", "Dragon Empire")
        p.drop.append(c_order)
        p.hand = [CardInstance(173, "Fodder", 1, 8000, 5000, "Normal Unit", "Dragon Empire")]

        self.policy.on_ride(p, old_vg, new_vg)
        self.policy.execute_main_phase(p)

        self.assertFalse(p.persona_ride_active)
        self.assertIn(c_order, p.drop)
        self.assertEqual(p.energy, 3)

    def test_20_bonfire_ride_guard_and_removed_from_fight(self):
        """Verifies Primordial Bonfire requires not having ridden this turn and moves to removed_from_fight."""
        p = self.game.p1
        p.vc = UnitState(CardInstance(180, "ドラゴニック・オーバーロード", 3, 13000, 0, "Normal Unit", "Dragon Empire"), circle="VC")
        c_bonfire = CardInstance(181, "心に熾るは原初の篝火", 3, 0, 0, "Normal Order (Regalis Piece)", "Dragon Empire")
        p.hand = [c_bonfire]
        p.ridden_this_turn = True

        self.policy.execute_main_phase(p)
        self.assertFalse(p.persona_ride_active)
        self.assertIn(c_bonfire, p.hand)

        p.ridden_this_turn = False
        self.policy.execute_main_phase(p)
        self.assertTrue(p.persona_ride_active)
        self.assertIn(c_bonfire, p.removed_from_fight)

    def test_21_persona_shield_ticket_protected_on_own_turn(self):
        """Verifies Ticket: Persona Shield cannot be discarded or put to soul on own turn (CR 15.5)."""
        p = self.game.p1
        c_overlord = CardInstance(190, "ドラゴニック・オーバーロード", 3, 13000, 0, "Normal Unit", "Dragon Empire")
        u_overlord = UnitState(c_overlord, circle="VC")
        p.vc = u_overlord
        p.damage = [{"card": CardInstance(191, "D1", 1, 8000, 5000, "Normal Unit", "Dragon Empire"), "face_up": True}]
        p.persona_ride_active = True

        ticket = CardInstance(192, "Ticket: Persona Shield", 0, 0, 0, "Blitz Order Ticket", "Generic", is_pseudo_ticket=True)
        c_trig = CardInstance(193, "魔竜導師 ラクシャ", 0, 5000, 15000, "Trigger Unit (Critical)", "Dragon Empire")
        p.hand = [ticket, c_trig]

        u_overlord.rested = True
        self.policy.on_end_of_battle_deck(p, u_overlord, None, "BC")

        self.assertIn(ticket, p.hand)
        self.assertIn(c_trig, p.soul)

    def test_22_flames_hand_mandatory_discard_and_no_sentinel_call(self):
        """Verifies Flames from hand never calls Sentinels to RC and discards 1 when no valid unit can be called."""
        p = self.game.p1
        p.vc = UnitState(CardInstance(200, "鎧の化身 バー", 1, 8000, 5000, "Normal Unit", "Dragon Empire"), circle="VC")
        c_flames = CardInstance(201, "紅蓮に染まりし、黙示録の炎", 1, 0, 0, "Normal Order", "Dragon Empire")
        c_sentinel = CardInstance(202, "ワイバーンガード バリィ", 1, 6000, 0, "Normal Unit (Sentinel)", "Dragon Empire")
        c_g3_a = CardInstance(203, "ドラゴニック・オーバーロード", 3, 13000, 0, "Normal Unit", "Dragon Empire")
        c_g3_b = CardInstance(204, "ボーテックス・ドラゴン", 3, 13000, 0, "Normal Unit", "Dragon Empire")
        p.hand = [c_flames, c_sentinel, c_g3_a]
        p.deck.insert(0, c_g3_b)

        self.policy.execute_main_phase(p)

        self.assertFalse(any(u is not None and u.card.is_sentinel for u in p.rc.values()))
        self.assertIn(c_sentinel, p.hand)
        # Drew 1 (c_g3_b), discarded 1 G3 -> hand has [c_sentinel, one G3]
        self.assertEqual(len(p.hand), 2)

    def test_23_migdald_uses_unique_skill_flag(self):
        """Verifies Dragritter Migdald enforces global p.unique_skill_used_game (1/fight)."""
        p = self.game.p1
        opp = self.game.p2
        p.vc = UnitState(CardInstance(210, "ドラゴニック・オーバーロード", 3, 13000, 0, "Normal Unit", "Dragon Empire"), circle="VC")
        p.energy = 6
        p.unique_skill_used_game = True
        c_mig = CardInstance(211, "ドラグリッター ミグダルド", 2, 10000, 0, "Normal Unit", "Dragon Empire")
        opp.rc["FL"] = UnitState(CardInstance(212, "OppRG", 2, 10000, 5000, "Normal Unit", "Keter"), circle="FL")

        p.hand = [c_mig]
        self.policy.execute_main_phase(p)
        self.assertEqual(p.energy, 6)
        self.assertIsNotNone(opp.rc.get("FL"))

        p.unique_skill_used_game = False
        u_mig = self.game.place_unit_on_rc(p, c_mig, "FR")
        self.policy.on_place_rc_deck(p, u_mig, from_hand=True)
        self.assertTrue(p.unique_skill_used_game)
        self.assertEqual(p.energy, 3)
        self.assertIsNone(opp.rc.get("FL"))

    def test_24_jarran_on_place_search_and_cc1_fallback(self):
        """Verifies Jarran on-place pays CB1 to add Kai non-Sentinel from top 5, or CC1 if none picked."""
        p = self.game.p1
        p.damage = [
            {"card": CardInstance(220, "D1", 1, 8000, 5000, "Normal Unit", "Dragon Empire"), "face_up": True},
            {"card": CardInstance(221, "D2", 1, 8000, 5000, "Normal Unit", "Dragon Empire"), "face_up": True},
        ]
        p.deck = [CardInstance(222 + i, "心の篝火", 3, 0, 0, "Normal Order", "Dragon Empire") for i in range(6)]
        c_jarran = CardInstance(230, "ワイバーンストライク ジャラン", 1, 8000, 5000, "Normal Unit", "Dragon Empire")
        u_jarran = self.game.place_unit_on_rc(p, c_jarran, "BL")

        self.policy.on_place_rc_deck(p, u_jarran, from_hand=True)
        # Paid CB1, found no Kai unit in top 5 -> Counter Charged 1 (still 2 face-up)
        self.assertEqual(p.face_up_damage_count, 2)

        c_kai = CardInstance(231, "バーサーク・ドラゴン", 2, 10000, 5000, "Normal Unit", "Dragon Empire")
        p.deck[0] = c_kai
        init_hand = len(p.hand)
        self.policy.on_place_rc_deck(p, u_jarran, from_hand=True)
        self.assertEqual(len(p.hand), init_hand + 1)
        self.assertIn(c_kai, p.hand)
        self.assertEqual(p.face_up_damage_count, 1)

    def test_25_mulligan_ignores_g3_order_as_ride_piece(self):
        """Verifies G3 Normal Order Regalis Piece does not block keeping Overlord in opening hand."""
        p = self.game.p1
        c_bonfire = CardInstance(240, "心に熾るは原初の篝火", 3, 0, 0, "Normal Order (Regalis Piece)", "Dragon Empire")
        c_overlord = CardInstance(241, "ドラゴニック・オーバーロード", 3, 13000, 0, "Normal Unit", "Dragon Empire")
        c_nehalem = CardInstance(242, "ドラゴンナイト ネハーレン", 2, 10000, 5000, "Normal Unit", "Dragon Empire")
        c_crit = CardInstance(243, "魔竜導師 ラクシャ", 0, 5000, 15000, "Trigger Unit (Critical)", "Dragon Empire")
        c_heal = CardInstance(244, "ドラゴンモンク ゲンジョウ", 0, 5000, 15000, "Trigger Unit (Heal)", "Dragon Empire")
        p.hand = [c_bonfire, c_overlord, c_nehalem, c_crit, c_heal]

        keep, put_back = self.policy.select_mulligan_keeps(p)
        self.assertIn(c_overlord, keep)
        self.assertIn(c_bonfire, put_back)

    def test_26_overlord_vc_restand_flags_and_already_standing(self):
        """Verifies Overlord VC sets vg_restood_this_battle_phase and skips CB if already stood by Dragveda."""
        p = self.game.p1
        c_overlord = CardInstance(250, "ドラゴニック・オーバーロード", 3, 13000, 0, "Normal Unit", "Dragon Empire")
        u_overlord = UnitState(c_overlord, circle="VC")
        p.vc = u_overlord
        p.damage = [{"card": CardInstance(251, "D1", 1, 8000, 5000, "Normal Unit", "Dragon Empire"), "face_up": True}]

        # Already standing (e.g. Dragveda OT stood VC during Drive Check)
        u_overlord.rested = False
        self.policy.on_end_of_battle_deck(p, u_overlord, None, "BC")
        self.assertEqual(p.face_up_damage_count, 1)
        self.assertFalse(getattr(p, "overlord_vc_restand_used", False))

        # Normal rested end-of-battle
        u_overlord.rested = True
        self.policy.on_end_of_battle_deck(p, u_overlord, None, "BC")
        self.assertFalse(u_overlord.rested)
        self.assertTrue(p.vg_restood_this_battle_phase)
        self.assertTrue(p.overlord_vc_restand_used)

    def test_27_vortex_cont_vc_and_rc(self):
        """Verifies Vortex Dragon [CONT](VC/RC) gives +10000 Power on both VC and RC when active."""
        p, opp = self.game.p1, self.game.p2
        self.game.turn_player_key = "p1"
        opp.vc = UnitState(CardInstance(260, "OppG3", 3, 13000, 0, "Normal Unit", "Keter"), circle="VC")
        u_vc = UnitState(CardInstance(261, "ボーテックス・ドラゴン", 3, 13000, 0, "Normal Unit", "Dragon Empire"), circle="VC")
        u_rc = UnitState(CardInstance(262, "ボーテックス・ドラゴン", 3, 13000, 0, "Normal Unit", "Dragon Empire"), circle="FL")
        p.vc = u_vc
        p.rc["FL"] = u_rc

        # Before opp RG retired or 2+ VG attacks: base 13000 on both VC and RC
        self.assertEqual(self.game.get_unit_power(p, u_vc, True), 13000)
        self.assertEqual(self.game.get_unit_power(p, u_rc, True), 13000)

        # Condition met via opp RG retired -> BOTH VC and RC get +10000 on your turn
        p.opp_rg_retired_this_turn = True
        self.assertEqual(self.game.get_unit_power(p, u_vc, True), 23000)
        self.assertEqual(self.game.get_unit_power(p, u_rc, True), 23000)
        # During opponent's turn -> [CONT](VC/RC) does NOT apply (stays 13000)
        self.assertEqual(self.game.get_unit_power(p, u_vc, False), 13000)
        self.assertEqual(self.game.get_unit_power(p, u_rc, False), 13000)

        # Or via 2+ VG attacks
        p.opp_rg_retired_this_turn = False
        p.vg_attack_count_turn = 2
        self.assertEqual(self.game.get_unit_power(p, u_vc, True), 23000)
        self.assertEqual(self.game.get_unit_power(p, u_rc, True), 23000)

    def test_28_overlord_vc_trigger_allocation_priority(self):
        """Verifies Critical Trigger Power+10000 and +1 Crit prioritize Dragonic Overlord (VC) before restand."""
        p = self.game.p1
        self.game.turn_player_key = "p1"
        u_vc = UnitState(CardInstance(270, "ドラゴニック・オーバーロード", 3, 13000, 0, "Normal Unit", "Dragon Empire"), circle="VC")
        u_vc.rested = True
        u_rg = UnitState(CardInstance(271, "ドラゴンナイト ネハーレン", 2, 10000, 5000, "Normal Unit", "Dragon Empire"), circle="FR")
        p.vc = u_vc
        p.rc["FR"] = u_rg
        p.damage = [{"card": CardInstance(272, "D1", 1, 8000, 5000, "Normal Unit", "Dragon Empire"), "face_up": True}]
        c_crit = CardInstance(273, "魔竜導師 ラクシャ", 0, 5000, 15000, "Trigger Unit (Critical)", "Dragon Empire")

        # 1st VG attack (can restand with CB1): trigger goes to Overlord VC even with standing FR RG
        p.overlord_vc_restand_used = False
        self.game.resolve_trigger_icon(p, c_crit, is_drive_check=True)
        self.assertEqual(u_vc.power_turn, 10000)
        self.assertEqual(u_vc.crit_turn, 1)
        self.assertEqual(u_rg.power_turn, 0)
        self.assertEqual(u_rg.crit_turn, 0)

        # 2nd VG attack (already used [1/Turn] restand and rested): trigger goes to standing FR RG
        p.overlord_vc_restand_used = True
        self.game.resolve_trigger_icon(p, c_crit, is_drive_check=True)
        self.assertEqual(u_rg.power_turn, 10000)
        self.assertEqual(u_rg.crit_turn, 1)


if __name__ == "__main__":
    unittest.main()
