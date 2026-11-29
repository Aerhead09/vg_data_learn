"""
Verification Test for MulliganDiscardMixin & EngineAPI.md Sync
==============================================================
Validates:
1. Static Gate: File size <= 10 KB, valid imports, adherence to EngineAPI.md.
2. Mulligan Logic: Opening hand selection, trigger rejection, sentinel retention.
3. Discard Scorer: Priority scores strictly following specs.
4. Smoke Simulation: Runs 2-match simulation against Tuned Altmile.
"""

import sys
import os
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.engine import VanguardGameEngine
from core.models import CardInstance, PlayerState
from heuristics.base_policy import BaseDeckPolicy
from heuristics.lubna.mulligan_and_discard import MulliganDiscardMixin
from runners.match_runner import run_matchup


class TestLubnaWithMixin(MulliganDiscardMixin, BaseDeckPolicy):
    """Facade combining the new Mixin with BaseDeckPolicy for standalone testing."""
    pass


class TestMulliganMixinSmoke(unittest.TestCase):

    def test_gate1_file_size_and_contract(self):
        """Gate 1: File size must be <= 10 KB."""
        file_path = os.path.join(ROOT_DIR, "heuristics", "lubna", "mulligan_and_discard.py")
        size = os.path.getsize(file_path)
        print(f"\n[Gate 1] heuristics/lubna/mulligan_and_discard.py size: {size} bytes ({size / 1024:.2f} KB)")
        self.assertLessEqual(size, 10240, "File exceeds 10 KB limit!")

    def test_gate2_mulligan_logic(self):
        """Gate 2: Verifies opening hand keep/discard decisions."""
        policy = TestLubnaWithMixin(None)

        # Mock PlayerState with hand
        game = VanguardGameEngine("altmile_tuning_1_preconstruct", "lubna_santhi_2f596g", seed=42)
        p = game.p2

        # Create hand: 1 Trigger, 1 Sentinel, 1 G3 Lubna, 1 G2 Santi, 1 Duplicate G3 Lubna
        c_trig = CardInstance(1, "Crit Trigger", 0, 5000, 15000, "Trigger Unit", "Lyrical")
        c_sent = CardInstance(2, "勝ち気な明朗 シャルカ", 1, 6000, 0, "Normal Unit (Sentinel)", "Lyrical")
        c_lub1 = CardInstance(3, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical")
        c_lub2 = CardInstance(4, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical")
        c_santi = CardInstance(5, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) サンティ", 2, 10000, 5000, "Normal Unit", "Lyrical")

        p.hand = [c_trig, c_sent, c_lub1, c_lub2, c_santi]

        keeps, put_backs = policy.select_mulligan_keeps(p)

        self.assertIn(c_sent, keeps, "Sentinel must be kept!")
        self.assertIn(c_lub1, keeps, "First G3 Lubna must be kept!")
        self.assertIn(c_santi, keeps, "G2 Santi must be kept!")
        self.assertIn(c_trig, put_backs, "Triggers must ALWAYS be put back!")
        self.assertIn(c_lub2, put_backs, "Duplicate G3 Lubna must be put back!")

    def test_gate3_discard_scorer(self):
        """Gate 3: Discard priority scores match EngineAPI.md specs."""
        policy = TestLubnaWithMixin(None)
        game = VanguardGameEngine("altmile_tuning_1_preconstruct", "lubna_santhi_2f596g", seed=42)
        p = game.p2

        c_sent = CardInstance(1, "Sarka", 1, 6000, 0, "Normal Unit (Sentinel)", "Lyrical")
        c_ot = CardInstance(2, "Catrina OT", 0, 5000, 50000, "Trigger Unit", "Lyrical")
        c_order = CardInstance(3, "Some Normal Order", 2, 0, 0, "Normal Order", "Lyrical")

        # Sentinel score 5
        self.assertEqual(policy.deck_specific_discard_score(p, c_sent), 5)
        # OT score -90
        self.assertEqual(policy.deck_specific_discard_score(p, c_ot), -90)
        # Normal Order score 85
        self.assertEqual(policy.deck_specific_discard_score(p, c_order), 85)

    def test_gate4_smoke_match_simulation(self):
        """Gate 4: Runs real match simulation to prove end-to-end viability."""
        res = run_matchup(
            "altmile_tuning_1_preconstruct",
            "lubna_santhi_2f596g",
            total_matches=2,
            seed_base=42,
        )
        print(f"\n[Gate 4] Smoke Simulation Result: {res['deck1_label']} vs {res['deck2_label']}")
        print(f"         Total: {res['total_matches']} matches | D1 Wins: {res['total_d1_wins']}, D2 Wins: {res['total_d2_wins']}")
        self.assertEqual(res["total_matches"], 2)


if __name__ == "__main__":
    unittest.main()
