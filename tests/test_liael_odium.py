"""
Unit & Integration Test Suite: Liael=Odium Policy (DZ-BT05/DZ-BT17)
===================================================================
Verifies CR ver. 4.45 and `agent.md` compliance for:
1. Ride line sequence (Tiglat -> Severed Lifeline -> Liael=Odium)
2. Normal Ride (Liael=Animus Persona Ride)
3. Regress Gauge mechanics & Front Row Power Buff (+5,000 per Distorted Bane)
4. Normal Order '因果歪曲・断罪' (SC1, Gauge, Draw 1, VG +10,000)
5. Anachronos Dragon battle phase superior call from Gauge
6. Divine Skill (5+ Gauges -> Discard 2 -> Additional Turn)
7. Multi-match simulation stability (20 matches vs Rezael Veritas)
"""

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.engine import VanguardGameEngine
from core.orchestrator import HeuristicPolicyEngine
from heuristics.liael_odium_policy import LiaelOdiumPolicy
from runners import run_matchup


class TestLiaelOdiumPolicy(unittest.TestCase):
    def setUp(self):
        self.game = VanguardGameEngine("liael_odium", "rezael_veritas", verbose=False)
        self.orchestrator = HeuristicPolicyEngine(self.game)
        self.policy = self.orchestrator.policy_for(self.game.p1)

    def test_01_policy_instantiation(self):
        """Verifies policy factory maps correctly to LiaelOdiumPolicy."""
        self.assertIsInstance(self.policy, LiaelOdiumPolicy)
        self.assertEqual(self.game.p1.profile_key, "liael_odium")

    def test_02_mulligan_contract(self):
        """Verifies select_mulligan_keeps returns valid (keep, put_back) without triggers."""
        # Setup simulated hand
        for _ in range(5):
            if self.game.p1.deck:
                self.game.p1.hand.append(self.game.p1.deck.pop(0))

        keep, put_back = self.policy.select_mulligan_keeps(self.game.p1)
        self.assertEqual(len(keep) + len(put_back), len(self.game.p1.hand))
        # Ensure no trigger in keep
        for c in keep:
            self.assertFalse(c.is_trigger, "Triggers must not be kept in mulligan!")

    def test_03_ride_line_sequence(self):
        """Verifies Tiglat places Destined Timepiece and Colossus charges gauge."""
        p = self.game.p1
        # G1 Ride
        g1_card = [c for c in p.ride_deck if "ティグラット" in c.name][0]
        g0_card = p.vc.card
        self.policy.on_ride(p, g0_card, g1_card)
        self.assertTrue(getattr(p, "has_destined_timepiece", False))

        # G2 Ride
        # Put dummy card in hand
        test_c = [c for c in p.deck if "断罪" in c.name][0]
        p.hand.append(test_c)
        g2_card = [c for c in p.ride_deck if "時空巨兵" in c.name][0]
        initial_hand_len = len(p.hand)
        self.policy.on_ride(p, g1_card, g2_card)

        # Gauge should have increased
        self.assertGreaterEqual(len(getattr(p, "regress_gauges", [])), 1)

    def test_04_divine_skill_extra_turn_flow(self):
        """Verifies Divine Skill sets has_extra_turn flag and checks requirements."""
        p = self.game.p1
        p.regress_gauges = [p.deck[i] for i in range(5)]  # 5 gauges
        p.divine_skill_used_game = False
        p.divine_skill_available = True
        p.hand = [p.deck[5], p.deck[6]]  # 2 discard fodder

        odium_c = [c for c in p.ride_deck if "オディウム" in c.name][0]
        p.vc.card = odium_c
        p.vc.circle = "VC"

        # End of battle hook
        self.policy.on_end_of_battle_deck(p, p.vc, None, "BC")

        self.assertTrue(p.divine_skill_used_game)
        self.assertTrue(getattr(p, "has_extra_turn", False))
        self.assertEqual(len(p.hand), 0)

    def test_05_multi_game_stability(self):
        """Runs 20 full simulated games without crashes."""
        res = run_matchup("liael_odium", "rezael_veritas", total_matches=20, seed_base=42)
        self.assertEqual(res["total_matches"], 20)
        self.assertIn("d1_overall_wr", res)
        print(f"\n[Smoke Test Complete] Liael=Odium WR: {res['d1_overall_wr']*100:.1f}% vs Rezael ({res['d2_overall_wr']*100:.1f}%) in {res['duration_seconds']:.2f}s")

    def test_06_starter_going_second_contract(self):
        """Verifies starter draw triggers only when going second (p.going_second == True)."""
        p = self.game.p1
        g1_card = [c for c in p.ride_deck if "ティグラット" in c.name][0]
        g0_card = p.vc.card

        # Case A: Going First (going_second = False) -> No draw
        p.going_second = False
        initial_hand = len(p.hand)
        self.policy.on_ride(p, g0_card, g1_card)
        self.assertEqual(len(p.hand), initial_hand)

        # Case B: Going Second (going_second = True) -> Draw 1
        p.going_second = True
        self.policy.on_ride(p, g0_card, g1_card)
        self.assertEqual(len(p.hand), initial_hand + 1)

    def test_07_anachronos_start_of_battle_timing(self):
        """Verifies Anachronos Dragon is called at the start of the battle phase before picking attacker."""
        p = self.game.p1
        p.regress_gauges = []
        p.damage = [{"card": p.deck[0], "face_up": True}]  # CB1 available
        p.drop = [p.deck[1]]

        # Find Anachronos Dragon from deck and put to gauge
        anachronos_cards = [c for c in p.deck if "アナクロノス" in c.name or "Anachronos" in c.name]
        self.assertTrue(len(anachronos_cards) > 0)
        dragon = anachronos_cards[0]
        p.regress_gauges.append(dragon)

        p.rc["FL"] = None
        p.rc["FR"] = None
        setattr(p, "_battle_phase_started_this_turn", False)

        # Call pick_next_attacker_slot
        next_slot = self.policy.pick_next_attacker_slot(p)

        # Anachronos should have been called to FL and chosen as first attacker
        self.assertEqual(next_slot, "FL")
        self.assertIsNotNone(p.rc.get("FL"))
        self.assertIn("アナクロノス", p.rc["FL"].card.name)
        # Verify no phantom power_turn on call (+5000 is On-Attack [AUTO](RC) battle buff)
        self.assertEqual(p.rc["FL"].power_turn, 0)
        odium_c = [c for c in p.ride_deck if "オディウム" in c.name][0]
        p.vc.card = odium_c
        self.policy.on_attack_deck(p, self.game.p2, p.rc["FL"], None)
        self.assertEqual(p.rc["FL"].power_battle, 5000)

    def test_08_avaris_main_phase_ordering(self):
        """Verifies Avaris Rester is called before playing orders, mills Distorted Bane, and plays it that turn."""
        p = self.game.p1
        p.hand = []
        p.drop = []
        p.orders_played_this_turn = 0
        p.regress_gauges = []

        # Setup G3 Liael=Odium on VC
        odium_c = [c for c in p.ride_deck if "オディウム" in c.name][0]
        p.vc.card = odium_c
        p.vc.circle = "VC"

        # Hand has Avaris Rester and 1 discard fodder
        avaris_cards = [c for c in p.deck if "アヴァリス" in c.name or "Avaris" in c.name]
        self.assertTrue(len(avaris_cards) > 0)
        avaris = avaris_cards[0]
        p.deck.remove(avaris)
        p.hand.append(avaris)
        fodder = p.deck.pop(0)
        p.hand.append(fodder)

        # Clear orders from hand and drop to test dynamic fetch
        self.policy.execute_main_phase(p)

        # Avaris should have been called to RC, milled Distorted Bane, and order was played to Regress Gauge
        self.assertEqual(p.orders_played_this_turn, 1)
        self.assertTrue(any("断罪" in c.name for c in p.regress_gauges))

    def test_09_divine_skill_preserves_sentinel_and_ot(self):
        """Verifies Divine Skill cost discards fodder and strictly preserves Sentinels and Overtriggers."""
        p = self.game.p1
        p.regress_gauges = [p.deck[i] for i in range(5)]
        p.divine_skill_used_game = False

        # Setup hand with: 1 Sentinel, 1 OverTrigger, 2 normal units
        sentinel_c = [c for c in p.deck if c.is_sentinel][0]
        ot_c = [c for c in p.deck if "Over" in c.card_type][0]
        normal_units = [c for c in p.deck if c.is_unit and not c.is_sentinel and not c.is_trigger][:2]

        p.hand = [sentinel_c, ot_c, normal_units[0], normal_units[1]]

        odium_c = [c for c in p.ride_deck if "オディウム" in c.name][0]
        p.vc.card = odium_c
        p.vc.circle = "VC"

        self.policy.on_end_of_battle_deck(p, p.vc, None, "BC")

        self.assertTrue(p.divine_skill_used_game)
        self.assertEqual(len(p.hand), 2)
        self.assertIn(sentinel_c, p.hand, "Sentinel MUST be preserved!")
        self.assertIn(ot_c, p.hand, "OverTrigger MUST be preserved!")

    def test_10_persona_ride_no_double_buff(self):
        """Verifies Persona Ride sets persona_ride_active without manually mutating power_turn."""
        p = self.game.p1
        animus_c = [c for c in p.deck if "アニムス" in c.name][0]
        p.hand = [animus_c]

        odium_c = [c for c in p.ride_deck if "オディウム" in c.name][0]
        p.vc.card = odium_c

        self.policy.execute_g3_plus_normal_ride(p)

        self.assertTrue(p.persona_ride_active)
        # power_turn on VC must be 0 (no manual addition)
        self.assertEqual(p.vc.power_turn, 0)
        # Total power via engine CR 11.11 must be base 13000 + 10000 persona ride = 23000
        total_p = self.game.get_unit_power(p, p.vc, is_turn_player=True)
        self.assertEqual(total_p, 23000)


if __name__ == "__main__":
    unittest.main()
