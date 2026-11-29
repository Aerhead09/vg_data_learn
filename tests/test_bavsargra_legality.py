"""
Comprehensive 6-Gate Legality, Architecture & CR 4.59 Verification Suite for BavsargraPolicy
============================================================================================
Enforces every invariant from strategy/Agent.md, strategy/EngineAPI.md,
strategy/CRCheatsheet.md, and strategy/Harness.md for Bavsargra Aksayya (1B1KJY + New Trickmoon).
"""

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.engine import VanguardGameEngine
from core.models import CardInstance, UnitState
from core.orchestrator import HeuristicPolicyEngine
from runners.match_runner import run_matchup
from heuristics import create_deck_policy
from heuristics.base_policy import BaseDeckPolicy
from heuristics.bavsargra import (
    BavsargraPolicy,
    MulliganDiscardMixin,
    RideStrideMixin,
    MainPhaseMixin,
    BattlePhaseMixin,
    GuardDefenseMixin,
)
from heuristics.bavsargra.main_phase import MAX_MAIN_ACTIONS
from heuristics.bavsargra.battle_phase import MAX_ATTACKS_PER_TURN
from heuristics.bavsargra_policy import BavsargraPolicy as LegacyShimBavsargraPolicy

_BAV = "調停の封焔 バヴサーガラ・アークシャイア"
_NEW_TM = "絶望を超えた絆 トリクムーン"
_PG = "ツインバックラー・ドラゴン"
_DYAAVA = "封焔の剣 ディヤーヴァ"
_BOW = "封焔の盾 ボウダナート"
_NAMO = "封焔竜 ナモーカール・アヌイ"


def _card(uid, name, grade=1, power=8000, shield=5000, ctype="Normal Unit", is_sentinel=False, is_ticket=False):
    ct = f"{ctype} (Sentinel)" if is_sentinel and "Sentinel" not in ctype else ctype
    return CardInstance(
        uid=uid,
        name=name,
        base_grade=grade,
        base_power=power,
        base_shield=shield,
        card_type=ct,
        clan_nation="Dragon Empire",
        is_pseudo_ticket=is_ticket,
    )


class TestBavsargraLegality6Gates(unittest.TestCase):

    def setUp(self):
        self.game = VanguardGameEngine(
            p1_profile="bavsargra_1b1kjy",
            p2_profile="altmile_tuning_1",
            seed=42,
            verbose=False,
        )
        self.p = self.game.p1
        self.opp = self.game.p2
        self.pol = BavsargraPolicy(self.game)

    def test_gate1_api_and_file_size(self):
        """Gate 1: [API & Size Gate] All module files <= 10 KB, __init__.py <= 3 KB, MRO & factory."""
        pkg = ROOT_DIR / "heuristics" / "bavsargra"
        for pyf in sorted(pkg.glob("*.py")):
            if pyf.name == "__init__.py":
                continue
            sz = pyf.stat().st_size
            self.assertLessEqual(sz, 10240, f"{pyf.name} exceeds 10 KB ({sz} bytes)")

        init_sz = (pkg / "__init__.py").stat().st_size
        self.assertLessEqual(init_sz, 3072, f"__init__.py exceeds 3 KB ({init_sz} bytes)")

        self.assertIs(LegacyShimBavsargraPolicy, BavsargraPolicy)
        expected_mro = [
            BavsargraPolicy,
            MulliganDiscardMixin,
            RideStrideMixin,
            MainPhaseMixin,
            BattlePhaseMixin,
            GuardDefenseMixin,
            BaseDeckPolicy,
        ]
        self.assertEqual(list(BavsargraPolicy.__mro__[:7]), expected_mro)
        self.assertIsInstance(create_deck_policy(self.game, self.p), BavsargraPolicy)

    def test_gate2_cr459_legality(self):
        """Gate 2: [CR 4.59 Legality] Persona Shield protected, New Trickmoon +5k GC shield, Order Limit <= 1."""
        ticket = _card(9001, "Ticket: Persona Shield", grade=0, power=0, shield=0, ctype="Blitz Order Ticket", is_ticket=True)
        pg = _card(9002, _PG, grade=1, power=6000, shield=0, is_sentinel=True)
        new_tm = _card(9003, _NEW_TM, grade=0, power=5000, shield=5000)
        self.game.turn_player_key = self.p.key
        self.p.hand = [ticket, pg, new_tm]
        chosen = self.pol.choose_discard_card(self.p, for_stride=False)
        self.assertIsNotNone(chosen)
        self.assertEqual(chosen.name, _NEW_TM)
        self.assertFalse(chosen.is_pseudo_ticket)
        self.assertFalse(chosen.is_sentinel)

        # Bonds Beyond Despair, Trickmoon gets +5000 shield (total 10,000) with Sealed Blaze VG
        self.p.vc = UnitState(_card(9004, _BAV, grade=3, power=13000, shield=0), "VC")
        self.assertEqual(self.game.get_card_shield_value(self.p, self.opp, new_tm), 10000)

        # Order Limit enforcement: playing 2 Normal Orders from hand in 1 turn is blocked
        self.p.hand = [
            _card(9005, _DYAAVA, grade=3, power=0, shield=0, ctype="Normal Order"),
            _card(9006, _BOW, grade=3, power=0, shield=0, ctype="Normal Order"),
        ]
        self.p.damage = [
            {"card": _card(9007, "D1"), "face_up": True},
            {"card": _card(9008, "D2"), "face_up": True},
        ]
        self.p.drop = []
        self.pol.execute_main_phase(self.p)
        self.assertLessEqual(self.p.orders_played_this_turn, self.p.order_limit_this_turn)

    def test_gate3_sentinel_call_gate(self):
        """Gate 3: [Sentinel Gate] Twin Buckler Dragon is NEVER called to RC."""
        self.game.turn = 3
        self.p.vc = UnitState(_card(9010, _BAV, grade=3, power=13000, shield=0), "VC")
        self.p.rc = {s: None for s in ("FL", "FR", "BL", "BC", "BR")}
        self.p.hand = [
            _card(9011, _PG, grade=1, power=6000, shield=0, is_sentinel=True),
            _card(9012, _PG, grade=1, power=6000, shield=0, is_sentinel=True),
        ]
        self.p.drop = []
        self.pol.execute_main_phase(self.p)
        for u in self.p.rc.values():
            if u is not None:
                self.assertFalse(u.card.is_sentinel, f"Sentinel '{u.card.name}' illegally called to RC!")

    def test_gate4_board_symmetry(self):
        """Gate 4: [Board Symmetry] Back-row includes ('BL', 'BC', 'BR') and Namorkahr gets +2k on both turns with 2 Arms."""
        self.p.rc = {
            "FL": UnitState(_card(9020, "F1", grade=2, power=10000), "FL"),
            "FR": UnitState(_card(9021, "F2", grade=2, power=10000), "FR"),
            "BL": UnitState(_card(9022, "B1", grade=1, power=8000), "BL"),
            "BC": None,
            "BR": UnitState(_card(9023, "B3", grade=1, power=8000), "BR"),
        }
        self.assertEqual(self.pol._main_open_slot(self.p, ("BL", "BC", "BR")), "BC")

        namo = UnitState(_card(9024, _NAMO, grade=1, power=8000), "BC")
        self.p.rc["BC"] = namo
        self.p.armed_left = _card(9025, _BOW, grade=3, power=0, shield=0, ctype="Normal Order")
        self.p.armed_right = _card(9026, _DYAAVA, grade=3, power=0, shield=0, ctype="Normal Order")
        self.assertEqual(self.game.get_unit_power(self.p, namo, is_turn_player=True), 10000)
        self.assertEqual(self.game.get_unit_power(self.p, namo, is_turn_player=False), 10000)

    def test_gate5_shuffle_and_determinism(self):
        """Gate 5: [Shuffle & Determinism] Identical seeds produce identical outcomes."""
        r1 = run_matchup("bavsargra_1b1kjy", "altmile_tuning_1", total_matches=4, seed_base=42)
        r2 = run_matchup("bavsargra_1b1kjy", "altmile_tuning_1", total_matches=4, seed_base=42)
        self.assertEqual(r1["total_d1_wins"], r2["total_d1_wins"])
        self.assertEqual(r1["avg_turns"], r2["avg_turns"])

    def test_gate6_loop_bounds_and_smoke(self):
        """Gate 6: [Loop Bound Gate] Full matches terminate cleanly with zero Sentinel RC calls."""
        self.assertEqual(MAX_MAIN_ACTIONS, 12)
        self.assertEqual(MAX_ATTACKS_PER_TURN, 6)
        res = run_matchup("bavsargra_1b1kjy", "altmile_tuning_1", total_matches=6, seed_base=100)
        self.assertEqual(res["total_matches"], 6)
        pg_tel = res["d1_telemetry"].get(_PG)
        if pg_tel is not None:
            self.assertEqual(pg_tel.called_to_rc, 0, "Twin Buckler Dragon must never be called to RC!")


if __name__ == "__main__":
    unittest.main()
