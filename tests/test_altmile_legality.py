"""
Automated 6-Gate Legality Validation Gate: Blue Sky Knight, Altmile
===================================================================
Enforces all 6 quality & determinism gates specified in Harness.md Section 3:
1. Gate 1: [API & Size Gate] Mixin files <= 10 KB, Facade <= 3 KB, MRO valid.
2. Gate 2: [CR 4.59 Legality] Pir Crest guard, Bradiark Drop guard, Persona Shield discard protection.
3. Gate 3: [Sentinel Gate] Sentinel cards are never called to RC.
4. Gate 4: [Board Symmetry] Back-row deployment covers ("BL", "BC", "BR") including "BC".
5. Gate 5: [Shuffle & Determinism] RNG seeding produces identical deck order and matchup results.
6. Gate 6: [Loop Bound & Integration Gate] Loop bounds enforced & smoke matchup runs cleanly.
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
from heuristics.altmile import (
    AltmilePolicy,
    MulliganDiscardMixin,
    RideStrideMixin,
    MainPhaseMixin,
    BattlePhaseMixin,
    GuardDefenseMixin,
)
from heuristics.altmile.main_phase import MAX_MAIN_ACTIONS
from heuristics.altmile.battle_phase import MAX_ATTACKS_PER_TURN
from runners.match_runner import run_matchup


class TestAltmileLegality(unittest.TestCase):

    def setUp(self):
        self.game = VanguardGameEngine(
            p1_profile="altmile_tuning_1_preconstruct",
            p2_profile="lubna_santhi_2f596g",
            seed=42,
            verbose=False,
        )
        self.p = self.game.p1
        self.opp = self.game.p2
        self.policy = AltmilePolicy(self.game)
        self._uid = 9000

    def _mock_card(
        self,
        name: str,
        grade: int = 2,
        power: int = 10000,
        shield: int = 5000,
        card_type: str = "Normal Unit",
        is_pseudo_ticket: bool = False,
    ) -> CardInstance:
        self._uid += 1
        return CardInstance(
            uid=self._uid,
            name=name,
            base_grade=grade,
            base_power=power,
            base_shield=shield,
            card_type=card_type,
            clan_nation="Keter Sanctuary",
            is_pseudo_ticket=is_pseudo_ticket,
        )

    def test_gate1_api_and_file_size(self):
        """Gate 1: [API & Size Gate] Verify Mixin sizes <= 10 KB, __init__.py <= 3 KB, and MRO."""
        altmile_dir = os.path.join(ROOT_DIR, "heuristics", "altmile")
        mixin_files = [
            "mulligan_and_discard.py",
            "ride_and_stride.py",
            "main_phase.py",
            "battle_phase.py",
            "guard_and_defense.py",
        ]
        for fname in mixin_files:
            fpath = os.path.join(altmile_dir, fname)
            size = os.path.getsize(fpath)
            print(f"\n[Gate 1 Size] {fname}: {size} bytes ({size/1024:.2f} KB)")
            self.assertLessEqual(size, 10240, f"{fname} exceeds 10 KB limit!")

        init_path = os.path.join(altmile_dir, "__init__.py")
        init_size = os.path.getsize(init_path)
        print(f"[Gate 1 Size] __init__.py: {init_size} bytes ({init_size/1024:.2f} KB)")
        self.assertLessEqual(init_size, 3072, "__init__.py exceeds 3 KB limit!")

        for cls in (
            MulliganDiscardMixin,
            RideStrideMixin,
            MainPhaseMixin,
            BattlePhaseMixin,
            GuardDefenseMixin,
            BaseDeckPolicy,
        ):
            self.assertTrue(issubclass(AltmilePolicy, cls), f"AltmilePolicy must inherit {cls.__name__}!")

    def test_gate2_cr459_legality(self):
        """Gate 2: [CR 4.59 Legality] Pir Crest guard, Bradiark Drop guard, Persona Shield protection."""
        # 1. Pir [ACT](RC) requires Crest: Blue Sky Knight, Altmile
        pir = self._mock_card("G1 Knight of Reform, Pir", grade=1, power=8000)
        g2_drop = self._mock_card("G2 Knight of Twin Sword (10k Shield)", grade=2)
        self.p.rc["BL"] = UnitState(card=pir, circle="BL", rested=False)
        self.p.drop = [g2_drop]
        self.p.crest_zone = ["Energy Generator"]
        self.assertFalse(self.policy._main_activate_pir(self.p), "Pir must NOT activate without Altmile Crest!")

        self.p.crest_zone.append("Crest: Blue Sky Knight, Altmile")
        self.assertTrue(self.policy._main_activate_pir(self.p), "Pir should activate with Altmile Crest!")

        # 2. Bradiark aborts if discarded_card is no longer in p.drop (e.g. Exalted Dragon called to RC)
        self.p.energy = 6
        bradiark = self._mock_card("G1 Brilliant Dragon, Bradiark", grade=1, power=8000)
        exalted = self._mock_card("G2 Exalted Dragon", grade=2, power=10000)
        twincast = self._mock_card("G2 Protection Twincast (Regalis Piece)", grade=2, power=0, shield=0, card_type="Blitz Order (Regalis Piece)")
        normal_g2 = self._mock_card("G2 Knight of Starry Skies, Zero (Gallatin)", grade=2)
        self.p.drop = [bradiark, twincast]
        self.assertFalse(
            self.policy._ride_check_bradiark_recovery(self.p, exalted),
            "Bradiark must abort if discarded card is not in Drop!",
        )
        self.assertFalse(
            self.policy._ride_check_bradiark_recovery(self.p, twincast),
            "Bradiark must NOT recover Protection Twincast from Drop!",
        )
        self.p.drop.append(normal_g2)
        self.assertTrue(
            self.policy._ride_check_bradiark_recovery(self.p, normal_g2),
            "Bradiark should recover valid discarded card in Drop!",
        )
        self.assertIn(normal_g2, self.p.hand)

        # 3. Persona Shield ticket never selected for discard on own turn
        self.game.turn_player_key = self.p.key
        ticket = self._mock_card(
            "Ticket: Persona Shield", grade=0, power=0, shield=0, card_type="Blitz Order Ticket", is_pseudo_ticket=True
        )
        fodder = self._mock_card("G2 Knight of Absolute Blade, Livarot", grade=2)
        self.p.hand = [ticket, fodder]
        chosen = self.policy.choose_discard_card(self.p, for_stride=False, is_guard_step=False)
        self.assertEqual(chosen, fodder, "Persona Shield ticket must NEVER be discarded on own turn!")

    def test_gate3_sentinel_call_gate(self):
        """Gate 3: [Sentinel Gate] Sentinel units must NEVER be called to RC."""
        self.p.vc = UnitState(card=self._mock_card("G3 Blue Sky Knight, Altmile", grade=3, power=13000, shield=0), circle="VC")
        pg = self._mock_card("G1 Sentinel (PG)", grade=1, power=6000, shield=0, card_type="Normal Unit (Sentinel)")
        self.assertTrue(pg.is_sentinel)
        self.p.hand = [pg]
        self.p.rc = {s: None for s in ("FL", "FR", "BL", "BC", "BR")}
        self.policy.execute_main_phase(self.p)
        called = [u for u in self.p.rc.values() if u is not None and u.card.is_sentinel]
        self.assertEqual(len(called), 0, "Sentinel unit must NEVER be called to RC!")

    def test_gate4_board_symmetry(self):
        """Gate 4: [Board Symmetry] Back-row logic covers ('BL', 'BC', 'BR') including 'BC'."""
        self.p.vc = UnitState(card=self._mock_card("G3 Blue Sky Knight, Altmile", grade=3, power=13000, shield=0), circle="VC")
        self.opp.vc = UnitState(card=self._mock_card("Opp VG", grade=3, power=13000, shield=0), circle="VC")
        self.p.rc["BL"] = UnitState(card=self._mock_card("G1 Cerrgaon", grade=1, power=8000), circle="BL")
        self.p.rc["BR"] = UnitState(card=self._mock_card("G1 Cerrgaon", grade=1, power=8000), circle="BR")
        self.p.rc["BC"] = None
        g1_booster = self._mock_card("G1 Lustration Dragon", grade=1, power=8000)
        self.p.hand = [g1_booster]
        deployed = self.policy._main_deploy_back_row(self.p)
        self.assertTrue(deployed, "Back-row deploy should fill empty 'BC' slot when BL/BR are full!")
        self.assertIsNotNone(self.p.rc["BC"], "Center-back ('BC') slot must be utilized!")

    def test_gate5_shuffle_and_determinism(self):
        """Gate 5: [Shuffle & Determinism] Identical seeds produce identical deck orders and outcomes."""
        g1 = VanguardGameEngine("altmile_tuning_1_preconstruct", "lubna_santhi_2f596g", seed=100)
        g2 = VanguardGameEngine("altmile_tuning_1_preconstruct", "lubna_santhi_2f596g", seed=100)
        d1 = [g1.p1.deck[i].name for i in range(10)]
        d2 = [g2.p1.deck[i].name for i in range(10)]
        self.assertEqual(d1, d2, "Identical seed must produce identical deck order!")

        r1 = run_matchup("altmile_tuning_1_preconstruct", "lubna_santhi_2f596g", total_matches=2, seed_base=100)
        r2 = run_matchup("altmile_tuning_1_preconstruct", "lubna_santhi_2f596g", total_matches=2, seed_base=100)
        self.assertEqual(r1["total_d1_wins"], r2["total_d1_wins"])
        self.assertEqual(r1["avg_turns"], r2["avg_turns"])

    def test_gate6_integration_and_loop_bounds(self):
        """Gate 6: [Loop Bound & Integration] Loop bounds enforced & smoke match runs cleanly."""
        self.assertEqual(MAX_MAIN_ACTIONS, 12)
        self.assertEqual(MAX_ATTACKS_PER_TURN, 6)

        self.p.vc = UnitState(card=self._mock_card("G3 Blue Sky Knight, Altmile", grade=3, power=13000, shield=0), circle="VC")
        self.p.battles_this_turn = MAX_ATTACKS_PER_TURN
        self.assertIsNone(
            self.policy.pick_next_attacker_slot(self.p),
            "pick_next_attacker_slot must stop at MAX_ATTACKS_PER_TURN!",
        )

        res = run_matchup("altmile_tuning_1_preconstruct", "lubna_santhi_2f596g", total_matches=2, seed_base=42)
        print(f"[Gate 6] Integration Matchup: {res['deck1_label']} vs {res['deck2_label']}")
        print(f"[Gate 6] Total: {res['total_matches']} matches | D1 Wins: {res['total_d1_wins']}, D2 Wins: {res['total_d2_wins']}")
        self.assertEqual(res["total_matches"], 2)
        self.assertEqual(res["total_d1_wins"] + res["total_d2_wins"], 2)


if __name__ == "__main__":
    unittest.main()
