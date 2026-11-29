"""
Unit Test Suite: Ghost meets Gal (Lubna & Santhi - DZ-SS19 2F596G)
===================================================================
Tests full compliance with agent.md guidelines (CR 4.45):
- Zero API Hallucination
- Policy factory mapping
- Mulligan contract
- Ride line (Starter, Santi retire/draw, Lubna draw)
- D-Legion mechanic (CR 9.10: 4 drop recycle, Mate search, 23000 combined power)
- Lubna VC Restand (CB1, Drive becomes 1)
- Santi VC Skill (Front row +5000, 2nd battle EB3 multi-call +10000 & Stand column)
- Lubna G3 & G2 Soul Defense AUTO (+20000 / +10000 Power to VG)
- Days of Lesson Santi Superior Ride from Soul/Drop
- Higana On-Place CB1 draw 2 & GC 10k shield
- Serjean On-Place EB2 search & +5000 buff
- Petie Boost & EC2 / CC1
- Guard values (Carret 20k shield on GC)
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
from heuristics.lubna_policy import LubnaPolicy


class TestLubnaPolicy(unittest.TestCase):
    def setUp(self):
        self.game = VanguardGameEngine("lubna_santhi_2f596g", "altmile_tuning_1_preconstruct", verbose=False)
        self.orchestrator = HeuristicPolicyEngine(self.game)
        self.policy = self.orchestrator.policy_for(self.game.p1)

    def test_01_policy_instantiation(self):
        """Verifies policy factory maps correctly to LubnaPolicy."""
        self.assertIsInstance(self.policy, LubnaPolicy)
        self.assertEqual(self.game.p1.profile_key, "lubna_santhi_2f596g")
        self.assertEqual(self.game.p1.vc.card.name, "アイドル目指して！ ルブナ＆サンティ")

    def test_02_mulligan_contract(self):
        """Verifies select_mulligan_keeps keeps key cards and filters all triggers."""
        p = self.game.p1
        p.hand.clear()
        c_trig = CardInstance(1, "Shout Out Loud ロティエス", 0, 5000, 15000, "Trigger Unit", "Lyrical Monasterio")
        c_lubna = CardInstance(2, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical Monasterio")
        c_santi = CardInstance(3, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) サンティ", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio")
        c_pg = CardInstance(4, "勝ち気な明朗 シャルカ", 1, 6000, 0, "Normal Unit", "Lyrical Monasterio")
        c_extra = CardInstance(5, "ラヴィング・ピンク フランセット", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio")

        p.hand = [c_trig, c_lubna, c_santi, c_pg, c_extra]
        keep, put_back = self.policy.select_mulligan_keeps(p)

        self.assertNotIn(c_trig, keep)
        self.assertIn(c_trig, put_back)
        self.assertIn(c_lubna, keep)
        self.assertIn(c_santi, keep)
        self.assertIn(c_pg, keep)

    def test_03_rideline_santi_and_lubna(self):
        """Verifies G2 Lubna riding over G1 Santi triggers Santi retire/draw and Lubna draw."""
        p = self.game.p1
        opp = self.game.p2

        # Opponent has 1 rear-guard
        opp.rc["FL"] = UnitState(CardInstance(10, "OppUnit", 2, 10000, 5000, "Normal Unit", "Keter"), circle="FL")

        old_vg = CardInstance(11, "レッスンの日々 サンティ", 1, 8000, 5000, "Normal Unit", "Lyrical Monasterio")
        new_vg = CardInstance(12, "ライブへの道 ルブナ", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio")
        p.vc = UnitState(new_vg, circle="VC")

        init_hand = len(p.hand)
        self.policy.on_ride(p, old_vg, new_vg)

        # Opponent FL was retired by Santi!
        self.assertIsNone(opp.rc.get("FL"))
        # Lubna drew 1 card
        self.assertEqual(len(p.hand), init_hand + 1)

    def test_04_d_legion_mechanics(self):
        """Verifies D-Legion: recycles 4 cards from Drop, places Mate on VC, combines to 23000 base power."""
        p = self.game.p1
        opp = self.game.p2
        opp.vc = UnitState(CardInstance(20, "OppG3", 3, 13000, 0, "Normal Unit", "Keter"), circle="VC")

        c_lubna = CardInstance(21, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical Monasterio")
        p.vc = UnitState(c_lubna, circle="VC")

        # Drop has 4 cards (2 crit triggers, 2 normal units)
        t1 = CardInstance(22, "Shout Out Loud ロティエス", 0, 5000, 15000, "Trigger Unit", "Lyrical Monasterio")
        t2 = CardInstance(23, "Shout Out Loud ロティエス", 0, 5000, 15000, "Trigger Unit", "Lyrical Monasterio")
        n1 = CardInstance(24, "彼岸の使徒 ヒガナ", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio")
        n2 = CardInstance(25, "生存舞踏訓練 セルジャーン軍曹", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio")
        p.drop = [t1, t2, n1, n2]

        # Ensure deck has Mate Santi
        c_santi = CardInstance(26, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) サンティ", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio")
        p.deck.append(c_santi)

        # Execute Main Phase
        self.policy.execute_main_phase(p)

        # Verified in Legion!
        self.assertTrue(p.is_in_legion)
        self.assertIsNotNone(p.legion_mate)
        self.assertEqual(p.legion_mate.card.name, c_santi.name)
        # Drop cards recycled (drop should be empty)
        self.assertEqual(len(p.drop), 0)
        # Vanguard Base Power combined when attacking (13000 + 10000 = 23000)
        self.assertEqual(self.game.get_unit_power(p, p.vc, is_turn_player=True), 23000)
        # Vanguard Base Power when defending is ONLY Leader 13000 (CR 10.4.1.12.1)
        self.assertEqual(self.game.get_unit_power(p, p.vc, is_turn_player=False), 13000)

    def test_04b_d_legion_invalid_ratio_rejected(self):
        """Verifies D-Legion is rejected if drop does not have at least 2 triggers and 2 normal cards (CR 9.10)."""
        p = self.game.p1
        opp = self.game.p2
        opp.vc = UnitState(CardInstance(20, "OppG3", 3, 13000, 0, "Normal Unit", "Keter"), circle="VC")
        p.vc = UnitState(CardInstance(21, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical Monasterio"), circle="VC")
        # Drop only has 1 trigger and 3 normal units (invalid ratio!)
        t1 = CardInstance(22, "Shout Out Loud ロティエス", 0, 5000, 15000, "Trigger Unit", "Lyrical Monasterio")
        n1 = CardInstance(24, "彼岸の使徒 ヒガナ", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio")
        n2 = CardInstance(25, "生存舞踏訓練 セルジャーン軍曹", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio")
        n3 = CardInstance(26, "ラヴィング・ピンク フランセット", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio")
        p.drop = [t1, n1, n2, n3]
        p.deck.append(CardInstance(27, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) サンティ", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio"))

        self.policy.execute_main_phase(p)

        # D-Legion must NOT execute
        self.assertFalse(p.is_in_legion)
        self.assertIsNone(p.legion_mate)

    def test_05_lubna_vc_restand(self):
        """Verifies Lubna on VC attacks, pays CB1 to stand with Drive 1."""
        p = self.game.p1
        c_lubna = CardInstance(30, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical Monasterio")
        u_vc = UnitState(c_lubna, circle="VC")
        p.vc = u_vc
        p.damage = [{"card": CardInstance(31, "D1", 1, 8000, 5000, "Normal Unit", "Lyrical Monasterio"), "face_up": True}]

        # Lubna attacks
        u_vc.rested = True
        self.policy.on_end_of_battle_deck(p, u_vc, None, "BC")

        # Stood!
        self.assertFalse(u_vc.rested)
        # Drive became 1 (base 2 - 1 = 1)
        self.assertEqual(self.game.get_unit_drive(p, u_vc), 1)

    def test_06_santi_vc_multi_attack_skill(self):
        """Verifies Santi in Legion buffs front row +5000 and on 2nd attack pays EB3 to call unit +10k and stand column."""
        p = self.game.p1
        opp = self.game.p2
        p.energy = 3

        # In D-Legion
        c_lubna = CardInstance(40, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical Monasterio")
        c_santi = CardInstance(41, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) サンティ", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio")
        p.vc = UnitState(c_lubna, circle="VC")
        p.is_in_legion = True
        p.legion_mate = UnitState(c_santi, circle="VC")
        p.legioned_this_turn = True

        # Existing column at FL and BL (both rested)
        u_fl = self.game.place_unit_on_rc(p, CardInstance(42, "OldFL", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio"), "FL")
        u_fl.rested = True
        u_bl = self.game.place_unit_on_rc(p, CardInstance(43, "OldBL", 1, 8000, 5000, "Normal Unit", "Lyrical Monasterio"), "BL")
        u_bl.rested = True

        # Hand has a beater to call
        c_hand = CardInstance(44, "彼岸の使徒 ヒガナ", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio")
        p.hand = [c_hand]

        # 1st VG attack
        self.policy.on_attack_deck(p, opp, p.vc)
        self.assertEqual(u_fl.power_turn, 5000)

        # 2nd VG attack
        self.policy.on_attack_deck(p, opp, p.vc)
        # EB3 was paid
        self.assertEqual(p.energy, 0)
        # Fresh unit was called to FL with +10000 power
        new_fl = p.rc.get("FL")
        self.assertIsNotNone(new_fl)
        self.assertEqual(new_fl.card.name, c_hand.name)
        self.assertEqual(new_fl.power_turn, 10000)  # +10000 from Santi call (placed after front-row buff resolved)
        # Booster at BL was stood!
        self.assertFalse(u_bl.rested)

    def test_07_lubna_g3_soul_defense(self):
        """Verifies G3 Lubna in Soul puts itself to deck bottom to give Vanguard +20,000 Power when attacked."""
        p = self.game.p1
        opp = self.game.p2
        c_lubna_vc = CardInstance(50, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical Monasterio")
        p.vc = UnitState(c_lubna_vc, circle="VC")

        c_lubna_soul = CardInstance(51, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical Monasterio")
        p.soul = [c_lubna_soul]

        atk_unit = UnitState(CardInstance(52, "Attacker", 3, 13000, 0, "Normal Unit", "Keter"), circle="VC")

        # Opponent attacks with 28,000 power against our 13,000 defense
        updated_def = self.policy.on_when_vg_attacked_auto(p, opp, atk_unit, 28000, 13000)

        # Lubna in soul moved to bottom of deck and granted +20,000 Power!
        self.assertEqual(updated_def, 33000)
        self.assertNotIn(c_lubna_soul, p.soul)
        self.assertEqual(p.deck[-1], c_lubna_soul)

    def test_08_days_of_lesson_santi_superior_ride(self):
        """Verifies Days of Lesson Santi in Drop pays CB1 & binds itself to superior ride G3 Lubna during Main Phase (CR 6.4)."""
        p = self.game.p1
        p.damage = [{"card": CardInstance(60, "D1", 1, 8000, 5000, "Normal Unit", "Lyrical Monasterio"), "face_up": True}]
        c_cur_vg = CardInstance(61, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical Monasterio")
        p.vc = UnitState(c_cur_vg, circle="VC")

        c_santi_drop = CardInstance(62, "レッスンの日々 サンティ", 1, 8000, 5000, "Normal Unit", "Lyrical Monasterio")
        p.drop = [c_santi_drop]

        c_new_lubna = CardInstance(63, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical Monasterio")
        p.deck = [c_new_lubna]

        self.policy.execute_main_phase(p)

        self.assertIn(c_santi_drop, p.bind)
        self.assertEqual(p.vc.card, c_new_lubna)
        self.assertIn(c_cur_vg, p.soul)

    def test_08b_normal_ride_g3(self):
        """Verifies Turn 4+ normal ride from hand triggers Persona Ride and fuels soul."""
        p = self.game.p1
        c_old = CardInstance(65, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical Monasterio")
        p.vc = UnitState(c_old, circle="VC")
        c_new = CardInstance(66, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical Monasterio")
        p.hand = [c_new]
        p.deck = [CardInstance(67, "DeckCard", 1, 8000, 5000, "Normal Unit", "Lyrical Monasterio")]

        self.policy.execute_g3_plus_normal_ride(p)

        self.assertTrue(p.persona_ride_active)
        self.assertEqual(p.vc.card, c_new)
        self.assertIn(c_old, p.soul)

    def test_09_higana_on_place_and_shield(self):
        """Verifies Higana draws 2 via CB1 & hand to soul; and has 10000 shield on GC when VG is Ghost."""
        p = self.game.p1
        opp = self.game.p2
        p.damage = [{"card": CardInstance(70, "D1", 1, 8000, 5000, "Normal Unit", "Lyrical Monasterio"), "face_up": True}]
        c_lubna = CardInstance(71, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical Monasterio")
        p.vc = UnitState(c_lubna, circle="VC")

        c_higana = CardInstance(72, "彼岸の使徒 ヒガナ", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio")
        c_fodder = CardInstance(73, "Fodder", 1, 8000, 5000, "Normal Unit", "Lyrical Monasterio")
        p.hand = [c_higana, c_fodder]

        # Call Higana
        self.policy.execute_main_phase(p)

        # Fodder went to soul, hand drew 2 cards
        self.assertIn(c_fodder, p.soul)
        self.assertEqual(len(p.hand), 2)

        # Shield value on GC (5000 base + 5000 CONT = 10000)
        sh = self.game.get_card_shield_value(p, opp, c_higana)
        self.assertEqual(sh, 10000)

    def test_10_serjean_eb2_search(self):
        """Verifies Serjean on-place pays EB2 to search Lubna/Santi and gain +5000 Power."""
        p = self.game.p1
        p.energy = 2
        p.vc = UnitState(CardInstance(80, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical Monasterio"), circle="VC")

        c_ser = CardInstance(81, "生存舞踏訓練 セルジャーン軍曹", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio")
        c_target = CardInstance(82, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) サンティ", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio")
        p.hand = [c_ser]
        p.deck = [c_target]

        self.policy.execute_main_phase(p)

        self.assertEqual(p.energy, 0)
        self.assertIn(c_target, p.hand)
        u_ser = p.rc.get("FL") or p.rc.get("FR")
        self.assertIsNotNone(u_ser)
        self.assertEqual(p.vc.power_turn, 5000)

    def test_11_petie_boost_resource(self):
        """Verifies Petie boosts with +5000 Power and charges Energy at end of battle."""
        p = self.game.p1
        opp = self.game.p2
        p.energy = 0
        p.vc = UnitState(CardInstance(90, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical Monasterio"), circle="VC")

        c_petie = CardInstance(91, "小さな名物教師 ペチー先生", 1, 8000, 5000, "Normal Unit", "Lyrical Monasterio")
        u_petie = self.game.place_unit_on_rc(p, c_petie, "BC")

        self.policy.on_attack_deck(p, opp, p.vc, booster=u_petie)
        self.assertEqual(u_petie.power_battle, 5000)

        self.policy.on_end_of_battle_deck(p, p.vc, u_petie, "BC")
        self.assertEqual(p.energy, 2)

    def test_12_carret_gc_shield(self):
        """Verifies Cerise-Chu♡LiP Carret gets 20000 shield on GC when EB2 is paid."""
        defender = self.game.p1
        attacker = self.game.p2
        defender.energy = 2
        attacker.vc = UnitState(CardInstance(100, "AttackerG3", 3, 13000, 0, "Normal Unit", "Keter"), circle="VC")

        c_carret = CardInstance(101, "Cerise-Chu♡LiP カレット", 0, 5000, 5000, "Trigger Unit", "Lyrical Monasterio")
        sh = self.game.get_card_shield_value(defender, attacker, c_carret)
        self.assertEqual(sh, 20000)

    def test_13_higana_soul_g3_lubna_when_on_g3_vg(self):
        """Fix 1: Higana puts single G3 Lubna into soul when Vanguard is already G3 Lubna to enable +20k defense."""
        p = self.game.p1
        p.damage = [{"card": CardInstance(110, "D1", 1, 8000, 5000, "Normal Unit", "Lyrical Monasterio"), "face_up": True}]
        c_lubna_vg = CardInstance(111, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical Monasterio")
        p.vc = UnitState(c_lubna_vg, circle="VC")

        c_higana = CardInstance(112, "彼岸の使徒 ヒガナ", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio")
        c_lubna_hand = CardInstance(113, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical Monasterio")
        p.hand = [c_higana, c_lubna_hand]
        p.deck = [CardInstance(114, "Draw1", 1, 8000, 5000, "Normal Unit", "Lyrical Monasterio"),
                  CardInstance(115, "Draw2", 1, 8000, 5000, "Normal Unit", "Lyrical Monasterio")]

        self.policy.execute_main_phase(p)

        # G3 Lubna was put into soul to fuel +20,000 defensive shield!
        self.assertIn(c_lubna_hand, p.soul)

    def test_14_attack_sequencing_in_legion_post_turn(self):
        """Fix 2: On turns after initial Legion, FL rear-guard attacks first before Vanguard so it does not get overwritten."""
        p = self.game.p1
        p.is_in_legion = True
        p.legioned_this_turn = False  # Turn after initial D-Legion!
        p.energy = 3

        c_lubna = CardInstance(120, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical Monasterio")
        c_santi = CardInstance(121, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) サンティ", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio")
        p.vc = UnitState(c_lubna, circle="VC")
        p.legion_mate = UnitState(c_santi, circle="VC")

        u_fl = self.game.place_unit_on_rc(p, CardInstance(122, "FLUnit", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio"), "FL")
        u_fr = self.game.place_unit_on_rc(p, CardInstance(123, "FRUnit", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio"), "FR")
        p.hand = [CardInstance(124, "CallCandidate", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio")]

        # First attacker MUST be FL (to attack before being overwritten by Santi EB3)
        next_slot = self.policy.pick_next_attacker_slot(p)
        self.assertEqual(next_slot, "FL")

    def test_15_d_legion_with_heal_and_overtrigger(self):
        """Fix 3: D-Legion accepts Heal Triggers and Overtrigger from drop according to CR 9.10."""
        p = self.game.p1
        opp = self.game.p2
        opp.vc = UnitState(CardInstance(130, "OppG3", 3, 13000, 0, "Normal Unit", "Keter"), circle="VC")

        c_lubna = CardInstance(131, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical Monasterio")
        p.vc = UnitState(c_lubna, circle="VC")

        # Drop has 1 Heal Trigger, 1 Overtrigger, and 2 normal units
        t_heal = CardInstance(132, "澄み渡る雪夜 ベレトア", 0, 5000, 15000, "Trigger Unit (Heal)", "Lyrical Monasterio")
        t_over = CardInstance(133, "ファンタスティックフィニャーレ キャトリーナ", 0, 5000, 50000, "Trigger Unit (Over)", "Lyrical Monasterio")
        n1 = CardInstance(134, "彼岸の使徒 ヒガナ", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio")
        n2 = CardInstance(135, "生存舞踏訓練 セルジャーン軍曹", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio")
        p.drop = [t_heal, t_over, n1, n2]

        c_santi = CardInstance(136, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) サンティ", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio")
        p.deck.append(c_santi)

        self.policy.execute_main_phase(p)

        self.assertTrue(p.is_in_legion)
        self.assertIsNotNone(p.legion_mate)
        self.assertEqual(len(p.drop), 0)

    def test_16_santi_called_to_rc_when_hand_has_other_units(self):
        """Fix 4: Santi is called to open front-row RC when hand contains other callable units."""
        p = self.game.p1
        p.vc = UnitState(CardInstance(140, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical Monasterio"), circle="VC")

        c_santi = CardInstance(141, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) サンティ", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio")
        c_francette = CardInstance(142, "ラヴィング・ピンク フランセット", 2, 10000, 5000, "Normal Unit", "Lyrical Monasterio")
        p.hand = [c_santi, c_francette]

        self.policy.execute_main_phase(p)

        # Santi was called to front row (not hoarded)!
        front_units = [p.rc.get("FL"), p.rc.get("FR")]
        santi_called = any(u and u.card.name == c_santi.name for u in front_units)
        self.assertTrue(santi_called)


if __name__ == "__main__":
    unittest.main()
