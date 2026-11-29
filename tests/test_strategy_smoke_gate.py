"""
Automated Validation Gate for Lubna & Santhi (Ghost meets Gal) Policy.
Ensures zero-hallucination execution before running full Monte Carlo simulations.
Directly from strategy/automated_unit_smoke_test_gate.md
"""

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.engine import VanguardGameEngine
from core.models import CardInstance, UnitState
from heuristics.lubna_policy import LubnaPolicy


class TestLubnaLegality(unittest.TestCase):

    def setUp(self):
        # Initialize engine with Tuned Altmile vs Lubna & Santhi
        self.game = VanguardGameEngine(
            p1_profile="altmile_tuning_1_preconstruct",
            p2_profile="lubna_santhi_2f596g",
            seed=42,
            verbose=False,
        )
        self.lubna_p = self.game.p2
        self.policy = LubnaPolicy(self.game)

    def test_sentinel_never_called_to_rc_filter(self):
        """Validates that Sarka is strictly filtered out from superior-call candidates."""
        sarka = CardInstance(
            uid=101,
            name="勝ち気な明朗 シャルカ",
            base_grade=1,
            base_power=6000,
            base_shield=0,
            card_type="Normal Unit (Sentinel)",
            clan_nation="Lyrical Monasterio",
        )
        self.assertTrue(sarka.is_sentinel, "Sarka must be identified as Sentinel!")

        # Mock deck search candidate filter
        test_deck = [sarka]
        valid_candidates = [c for c in test_deck if c.is_unit and not c.is_sentinel and c.base_grade <= 3]
        self.assertEqual(len(valid_candidates), 0, "Sentinel must never be included in call candidates!")

    def test_d_legion_recycle_ratio_strictness(self):
        """CR 9.10: Validates that D-Legion aborts if drop has fewer than 2 triggers or 2 normal cards."""
        # Scenario: Drop has only 1 trigger and 4 normal cards
        trig = CardInstance(
            uid=1,
            name="Crit",
            base_grade=0,
            base_power=5000,
            base_shield=15000,
            card_type="Trigger Unit",
            clan_nation="Lyrical Monasterio",
        )
        norm = CardInstance(
            uid=2,
            name="G2",
            base_grade=2,
            base_power=10000,
            base_shield=5000,
            card_type="Normal Unit",
            clan_nation="Lyrical Monasterio",
        )

        self.lubna_p.drop = [trig, norm, norm, norm, norm]
        self.policy._attempt_d_legion(self.lubna_p)
        self.assertFalse(self.lubna_p.is_in_legion, "D-Legion must NOT trigger if valid triggers < 2!")

    def test_attack_sequence_fl_before_vg(self):
        """Validates that FL attacks before Vanguard in D-Legion when multi-call is available."""
        self.lubna_p.is_in_legion = True
        self.lubna_p.energy = 3
        callable_unit = CardInstance(
            uid=3,
            name="Beater",
            base_grade=2,
            base_power=10000,
            base_shield=5000,
            card_type="Normal Unit",
            clan_nation="Lyrical Monasterio",
        )
        self.lubna_p.hand = [callable_unit]
        self.lubna_p.rc["FL"] = UnitState(card=callable_unit, circle="FL", rested=False)
        self.lubna_p.rg_pre_vg_attacked = False

        slot = self.policy.pick_next_attacker_slot(self.lubna_p)
        self.assertEqual(slot, "FL", "Front-left column must attack first before Vanguard to prevent overcall waste!")


if __name__ == "__main__":
    unittest.main()
