"""
Unit Test Suite: Universal Anti-Prison Counterplay Heuristics (CR 9.9.4 & CR 6.2)
=================================================================================
Verifies 100% compliance with official Bushiroad rules:
1. Opponent prison detection in Order Zone
2. SB1 bail-out: Strictly calls 1 unit to RC (never to hand)
3. CB1 bail-out: Strictly calls 1 unit to RC (never to hand)
4. CR 6.2: Orders cannot be called to RC and remain locked in prison
5. Emergency 10+ prison reduction to extinguish Purelight Critical +1
6. Board conservation logic against G4 Purelight
"""

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.engine import VanguardGameEngine
from core.models import UnitState, CardInstance
from heuristics.base_policy import BaseDeckPolicy
from heuristics.prison_counter_policy import PrisonCounterPolicyMixin


class DummyPlayerPolicy(BaseDeckPolicy, PrisonCounterPolicyMixin):
    pass


class TestPrisonCounterPolicy(unittest.TestCase):
    def setUp(self):
        self.game = VanguardGameEngine("altmile_tuning_1_preconstruct", "seraph_snow_wet16", verbose=False)
        self.policy = DummyPlayerPolicy(self.game)
        self.p = self.game.p1
        self.opp = self.game.p2

        # Setup opponent prison
        self.opp.has_prison = True
        self.opp.prison_cards = []

    def test_01_detect_opponent_prison(self):
        """Verifies detection of opponent's prison."""
        has_prison, prison_cards = self.policy.detect_opponent_prison(self.p)
        self.assertTrue(has_prison)
        self.assertEqual(len(prison_cards), 0)

    def test_02_sb1_bailout_to_rc(self):
        """Verifies SB1 bail-out calls 1 unit to RC (prioritizing G2 beater on front row), never to hand."""
        g2_card = next(c for c in self.p.deck if c.base_grade == 2 and not c.is_trigger)
        trig_card = next(c for c in self.p.deck if c.is_trigger)

        self.opp.prison_cards.extend([trig_card, g2_card])

        # Give player 2 soul
        self.p.soul = [self.p.deck.pop(0), self.p.deck.pop(0)]
        self.p.hand.clear()
        self.p.rc["FL"] = None
        self.p.rc["FR"] = None

        initial_hand = len(self.p.hand)
        bailed = self.policy.execute_prison_bailout(self.p)

        # In 1 SB1 iteration, exactly 1 unit called to RC
        self.assertEqual(bailed, 1)
        # HAND SIZE MUST NOT CHANGE (CR Invariant: No bail-out to hand!)
        self.assertEqual(len(self.p.hand), initial_hand)
        # Unit placed on front row RC
        self.assertIsNotNone(self.p.rc["FL"])
        self.assertEqual(self.p.rc["FL"].card, g2_card)
        # G2 removed from prison, trigger remains
        self.assertEqual(len(self.opp.prison_cards), 1)
        self.assertIn(trig_card, self.opp.prison_cards)
        # Soul reduced by 1
        self.assertEqual(len(self.p.soul), 1)

    def test_03_cb1_bailout_to_rc(self):
        """Verifies CB1 bail-out calls 1 unit to open RC circle."""
        g2_beater = next(c for c in self.p.deck if c.base_grade == 2 and not c.is_trigger)
        self.opp.prison_cards.append(g2_beater)

        # Soul at reserve (1), face-up damage abundant (3)
        self.p.soul = [self.p.deck.pop(0)]
        self.p.damage = [{"card": self.p.deck.pop(0), "face_up": True} for _ in range(3)]
        self.p.rc["FL"] = None
        self.p.rc["FR"] = None

        bailed = self.policy.execute_prison_bailout(self.p)

        self.assertEqual(bailed, 1)
        self.assertEqual(len(self.opp.prison_cards), 0)
        # Unit placed on FL
        self.assertIsNotNone(self.p.rc["FL"])
        self.assertEqual(self.p.rc["FL"].card, g2_beater)
        # 1 CB paid (2 face-up remaining)
        self.assertEqual(self.p.face_up_damage_count, 2)

    def test_04_orders_cannot_be_called_to_rc(self):
        """Verifies CR 6.2: Orders trapped in prison CANNOT be called to RC and stay in prison."""
        order_card = next(c for c in self.p.deck if c.is_order)
        self.opp.prison_cards.append(order_card)

        self.p.soul = [self.p.deck.pop(0) for _ in range(3)]
        self.p.damage = [{"card": self.p.deck.pop(0), "face_up": True} for _ in range(3)]
        self.p.rc["FL"] = None

        bailed = self.policy.execute_prison_bailout(self.p)

        # 0 cards bailed out because Order cannot be called to RC!
        self.assertEqual(bailed, 0)
        self.assertEqual(len(self.opp.prison_cards), 1)
        self.assertIn(order_card, self.opp.prison_cards)

    def test_05_emergency_threshold_reduction(self):
        """Verifies emergency call of units to RC when prison >= 10 to extinguish Purelight Crit +1."""
        # Put 10 unit cards in prison
        unit_cards = [c for c in self.p.deck if c.is_unit][:10]
        self.opp.prison_cards.extend(unit_cards)

        # Player has 3 soul, 3 CB, and multiple open RC slots
        self.p.soul = [self.p.deck.pop(0) for _ in range(3)]
        self.p.damage = [{"card": self.p.deck.pop(0), "face_up": True} for _ in range(3)]
        self.p.rc["FL"] = None
        self.p.rc["FR"] = None
        self.p.rc["BL"] = None
        self.p.rc["BR"] = None

        bailed = self.policy.execute_prison_bailout(self.p)

        # Multiple units bailed out to fill RC circles
        self.assertGreaterEqual(bailed, 2)
        self.assertLess(len(self.opp.prison_cards), 10)

    def test_06_board_conservation_against_purelight(self):
        """Verifies should_conserve_rear_guards_against_prison triggers when front row is full vs G3+."""
        self.opp.vc = UnitState(card=self.opp.ride_deck[2], circle="VC")
        self.opp.vc.card.base_grade = 3

        # Front row not full -> False
        self.p.rc["FL"] = UnitState(card=self.p.deck[0], circle="FL")
        self.p.rc["FR"] = None
        self.assertFalse(self.policy.should_conserve_rear_guards_against_prison(self.p))

        # Both FL and FR full -> True (conserve backrow units!)
        self.p.rc["FR"] = UnitState(card=self.p.deck[1], circle="FR")
        self.assertTrue(self.policy.should_conserve_rear_guards_against_prison(self.p))

    def test_07_order_zone_string_fallback(self):
        """Verifies detect_opponent_prison succeeds when Set Order is stored in order_zone as a string."""
        self.opp.has_prison = False
        self.opp.order_area = []
        self.opp.order_zone = ["銀河永久監獄 ギャラクトラズ"]

        has_prison, _ = self.policy.detect_opponent_prison(self.p)
        self.assertTrue(has_prison)
        self.assertTrue(getattr(self.opp, "has_prison", False))

    def test_08_dynamic_emergency_deactivation(self):
        """Verifies is_emergency dynamically switches to False once prison drops below 10, preserving min_soul."""
        # Put exactly 10 unit cards in prison
        self.opp.prison_cards = [c for c in self.p.deck if c.is_unit][:10]

        # Player has 2 soul (min_soul = 1), backrow has open slots, front row is ALREADY FULL
        self.p.soul = [self.p.deck.pop(0), self.p.deck.pop(0)]
        self.p.damage.clear()  # No CB available
        self.p.rc["FL"] = UnitState(card=self.p.deck.pop(0), circle="FL")
        self.p.rc["FR"] = UnitState(card=self.p.deck.pop(0), circle="FR")
        self.p.rc["BL"] = None
        self.p.rc["BR"] = None

        # Execute bail-out
        bailed = self.policy.execute_prison_bailout(self.p)

        # Iteration 1: Prison was 10 (emergency) -> Bails out 1 unit to RC, prison becomes 9.
        # Iteration 2: Prison is now 9 (< 10, emergency FALSE!). Front row is not open, soul is 1 (not > min_soul 1).
        # Therefore, iteration 2 does NOT fire, preserving the remaining 1 soul!
        self.assertEqual(bailed, 1)
        self.assertEqual(len(self.opp.prison_cards), 9)
        self.assertEqual(len(self.p.soul), 1, "Must preserve min_soul once emergency (>=10) is resolved!")


if __name__ == "__main__":
    unittest.main()
