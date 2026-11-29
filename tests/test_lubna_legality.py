"""
Automated 6-Gate Legality Validation Gate: Lubna & Santhi (Ghost meets Gal)
==========================================================================
Enforces all 6 quality & determinism gates specified in Harness.md:
1. Gate 1: [API & Size Gate] All 5 Mixins <= 10 KB, __init__.py <= 3 KB, core_policy.py removed, MRO complete.
2. Gate 2: [CR 4.59 Legality] D-Legion recycle ratio, Order limit guard, Persona Shield protection.
3. Gate 3: [Sentinel Gate] Sentinel cards are never superior-called to RC.
4. Gate 4: [Board Symmetry] Back-row logic covers ("BL", "BC", "BR") including "BC".
5. Gate 5: [Shuffle & Determinism] Identical seeds produce identical deck orders & outcomes.
6. Gate 6: [Loop Bound & Integration Gate] Loop bounds enforced & smoke match runs cleanly.
"""

import os
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.engine import VanguardGameEngine
from core.models import CardInstance, UnitState
from heuristics.base_policy import BaseDeckPolicy
from heuristics.lubna import (
    BattlePhaseMixin,
    GuardDefenseMixin,
    LubnaPolicy,
    MainPhaseMixin,
    MulliganDiscardMixin,
    RideStrideMixin,
)
from heuristics.lubna.battle_phase import MAX_ATTACKS_PER_TURN
from heuristics.lubna.main_phase import MAX_MAIN_ACTIONS
from runners.match_runner import run_matchup


class TestLubnaLegality(unittest.TestCase):

    def setUp(self):
        self.game = VanguardGameEngine(
            p1_profile="altmile_tuning_1_preconstruct",
            p2_profile="lubna_santhi_2f596g",
            seed=42,
            verbose=False,
        )
        self.p = self.game.p2
        self.policy = LubnaPolicy(self.game)

    def test_gate1_api_and_file_size(self):
        """Gate 1: [API & Size Gate] Verify 5 Mixin sizes <= 10 KB, __init__.py <= 3 KB, and MRO."""
        lubna_dir = os.path.join(ROOT_DIR, "heuristics", "lubna")
        self.assertFalse(
            os.path.exists(os.path.join(lubna_dir, "core_policy.py")),
            "Legacy monolithic core_policy.py must be removed!",
        )

        mixins = (
            "mulligan_and_discard.py",
            "ride_and_stride.py",
            "main_phase.py",
            "battle_phase.py",
            "guard_and_defense.py",
        )
        for fname in mixins:
            size = os.path.getsize(os.path.join(lubna_dir, fname))
            print(f"\n[Gate 1 Size] {fname}: {size} bytes ({size / 1024:.2f} KB)")
            self.assertLessEqual(size, 10240, f"{fname} exceeds 10 KB limit!")

        init_size = os.path.getsize(os.path.join(lubna_dir, "__init__.py"))
        print(f"[Gate 1 Size] __init__.py: {init_size} bytes ({init_size / 1024:.2f} KB)")
        self.assertLessEqual(init_size, 3072, "__init__.py exceeds 3 KB limit!")

        for cls in (
            MulliganDiscardMixin,
            RideStrideMixin,
            MainPhaseMixin,
            BattlePhaseMixin,
            GuardDefenseMixin,
            BaseDeckPolicy,
        ):
            self.assertTrue(issubclass(LubnaPolicy, cls), f"LubnaPolicy missing {cls.__name__} in MRO!")

    def test_gate2_cr459_legality(self):
        """Gate 2: [CR 4.59 Legality] D-Legion ratio, Fire Regalis order limit, Persona Shield protection."""
        trig = CardInstance(1, "Crit", 0, 5000, 15000, "Trigger Unit", "Lyrical")
        norm = CardInstance(2, "G2 Normal", 2, 10000, 5000, "Normal Unit", "Lyrical")
        self.p.drop = [trig, norm, norm, norm, norm]
        self.assertFalse(self.policy._attempt_d_legion(self.p))
        self.assertFalse(self.p.is_in_legion, "D-Legion must abort when drop has < 2 triggers!")

        # Fire Regalis respects order_limit_this_turn
        self.p.vc = UnitState(CardInstance(3, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical"), circle="VC")
        self.p.orders_played_this_turn = 1
        self.p.order_limit_this_turn = 1
        self.p.hand = [CardInstance(4, "煌結晶", 3, 0, 0, "Normal Order / Regalis Piece", "Generic")]
        self.assertFalse(self.policy._main_play_fire_regalis(self.p), "Fire Regalis must respect 1/turn order limit!")

        # Persona Shield ticket protected on own turn
        self.game.turn_player_key = self.p.key
        ticket = CardInstance(99, "Ticket: Persona Shield", 0, 0, 0, "Blitz Order Ticket", "Generic", is_pseudo_ticket=True)
        self.p.hand = [ticket, norm]
        chosen = self.policy.choose_discard_card(self.p)
        self.assertEqual(chosen, norm, "Persona Shield ticket must NEVER be chosen as own-turn discard cost!")

    def test_gate3_sentinel_call_gate(self):
        """Gate 3: [Sentinel Gate] Sentinel cards must NEVER be called to RC."""
        self.p.vc = UnitState(CardInstance(100, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical"), circle="VC")
        sarka = CardInstance(101, "勝ち気な明朗 シャルカ", 1, 6000, 0, "Normal Unit (Sentinel)", "Lyrical")
        self.p.hand = [sarka]
        self.p.rc["BL"] = self.p.rc["BC"] = self.p.rc["BR"] = None
        self.assertFalse(self.policy._main_call_back_row(self.p))
        self.assertIsNone(self.p.rc["BC"])

    def test_gate4_board_symmetry(self):
        """Gate 4: [Board Symmetry] Back-row deployment covers ('BL', 'BC', 'BR') including 'BC'."""
        self.p.vc = UnitState(CardInstance(110, "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ", 3, 13000, 0, "Normal Unit", "Lyrical"), circle="VC")
        self.p.rc["BL"] = UnitState(CardInstance(111, "OccBL", 1, 8000, 5000, "Normal Unit", "Lyrical"), circle="BL")
        self.p.rc["BR"] = UnitState(CardInstance(112, "OccBR", 1, 8000, 5000, "Normal Unit", "Lyrical"), circle="BR")
        self.p.rc["BC"] = None
        yuika = CardInstance(113, "クーリング・ハート ユイカ", 1, 8000, 5000, "Normal Unit", "Lyrical")
        self.p.hand = [yuika]
        self.assertTrue(self.policy._main_call_back_row(self.p))
        self.assertIsNotNone(self.p.rc["BC"])
        self.assertEqual(self.p.rc["BC"].card, yuika)

    def test_gate5_shuffle_and_determinism(self):
        """Gate 5: [Shuffle & Determinism] RNG seeding produces identical deck states and outcomes."""
        g1 = VanguardGameEngine("altmile_tuning_1_preconstruct", "lubna_santhi_2f596g", seed=100)
        g2 = VanguardGameEngine("altmile_tuning_1_preconstruct", "lubna_santhi_2f596g", seed=100)
        self.assertEqual([c.name for c in g1.p2.deck[:5]], [c.name for c in g2.p2.deck[:5]])

        res1 = run_matchup("lubna_santhi_2f596g", "altmile_tuning_1_preconstruct", total_matches=2, seed_base=77)
        res2 = run_matchup("lubna_santhi_2f596g", "altmile_tuning_1_preconstruct", total_matches=2, seed_base=77)
        self.assertEqual(res1["total_d1_wins"], res2["total_d1_wins"])
        self.assertEqual(res1["total_d2_wins"], res2["total_d2_wins"])

    def test_gate6_integration_and_loop_bounds(self):
        """Gate 6: [Loop Bound & Integration] Loop bounds enforced & smoke match invokes Mixin."""
        self.assertEqual(MAX_MAIN_ACTIONS, 12)
        self.assertEqual(MAX_ATTACKS_PER_TURN, 6)
        self.p.battles_this_turn = MAX_ATTACKS_PER_TURN
        self.assertIsNone(self.policy.pick_next_attacker_slot(self.p))

        MulliganDiscardMixin.mulligan_mixin_called_count = 0
        res = run_matchup("lubna_santhi_2f596g", "altmile_tuning_1_preconstruct", total_matches=2, seed_base=42)
        print(f"[Gate 6] Integration Matchup: {res['deck1_label']} vs {res['deck2_label']}")
        print(f"[Gate 6] Total: {res['total_matches']} matches | D1 Wins: {res['total_d1_wins']}, D2 Wins: {res['total_d2_wins']}")
        print(f"[Gate 6] MulliganDiscardMixin invocation count: {MulliganDiscardMixin.mulligan_mixin_called_count}")
        self.assertGreaterEqual(MulliganDiscardMixin.mulligan_mixin_called_count, 2)


if __name__ == "__main__":
    unittest.main()
