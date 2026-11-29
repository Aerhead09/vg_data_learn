"""
Comprehensive 6-Gate Legality, Architecture & CR 4.59 Verification Suite for NirvanaPolicy
==========================================================================================
Enforces every invariant from strategy/Agent.md, strategy/EngineAPI.md,
strategy/CRCheatsheet.md, and strategy/Harness.md for Nirvana Bagarvan (266KX6).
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
from core.orchestrator import HeuristicPolicyEngine
from runners.match_runner import run_matchup
from heuristics import create_deck_policy
from heuristics.base_policy import BaseDeckPolicy
from heuristics.nirvana import (
    NirvanaPolicy,
    MulliganDiscardMixin,
    RideStrideMixin,
    MainPhaseMixin,
    BattlePhaseMixin,
    GuardDefenseMixin,
)
from heuristics.nirvana.main_phase import MAX_MAIN_ACTIONS
from heuristics.nirvana.battle_phase import MAX_ATTACKS_PER_TURN
from heuristics.nirvana_policy import NirvanaPolicy as LegacyShimNirvanaPolicy

_NIRV = "天輪神竜 ニルヴァーナ・バガヴァーン"
_STRA = "武装焔聖剣 ストラヴェルリーナ"
_GARNA = "武装神撃 ガルナヴェルリーナ"
_PG = "スパークルリジェクター・ドラゴン"
_PARAMA = "焔の巫女 パラマ"
_TS = "トリクスタ＆スエンディ"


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


class TestNirvanaLegality6Gates(unittest.TestCase):

    def setUp(self):
        self.game = VanguardGameEngine(
            p1_profile="nirvana_266kx6",
            p2_profile="altmile_tuning_1",
            seed=42,
            verbose=False,
        )
        self.p = self.game.p1
        self.opp = self.game.p2
        self.pol = NirvanaPolicy(self.game)

    def test_gate1_api_and_file_size(self):
        """Gate 1: [API & Size Gate] Mixins <= 10 KB, __init__.py <= 3 KB, MRO & factory."""
        pkg = ROOT_DIR / "heuristics" / "nirvana"
        for fname in (
            "mulligan_and_discard.py",
            "ride_and_stride.py",
            "main_phase.py",
            "battle_phase.py",
            "guard_and_defense.py",
        ):
            sz = (pkg / fname).stat().st_size
            self.assertLessEqual(sz, 10240, f"{fname} exceeds 10 KB ({sz} bytes)")

        init_sz = (pkg / "__init__.py").stat().st_size
        self.assertLessEqual(init_sz, 3072, f"__init__.py exceeds 3 KB ({init_sz} bytes)")

        self.assertIs(LegacyShimNirvanaPolicy, NirvanaPolicy)
        expected_mro = [
            NirvanaPolicy,
            MulliganDiscardMixin,
            RideStrideMixin,
            MainPhaseMixin,
            BattlePhaseMixin,
            GuardDefenseMixin,
            BaseDeckPolicy,
        ]
        self.assertEqual(list(NirvanaPolicy.__mro__[:7]), expected_mro)
        self.assertIsInstance(create_deck_policy(self.game, self.p), NirvanaPolicy)

    def test_gate2_cr459_legality(self):
        """Gate 2: [CR 4.59 Legality] Persona Shield protected, Parama +5k shield, Stravairina Triple Drive."""
        ticket = _card(9001, "Ticket: Persona Shield", grade=0, power=0, shield=0, ctype="Blitz Order Ticket", is_ticket=True)
        norm = _card(9002, "焔の巫女 ブレシア", grade=1, power=8000, shield=5000)
        pg = _card(9007, _PG, grade=1, power=6000, shield=0, is_sentinel=True)
        ars = _card(9008, "武装裁刃 アルスヴェルリーナ", grade=3, power=13000, shield=0)
        self.game.turn_player_key = self.p.key
        self.p.hand = [ticket, pg, norm, ars]
        chosen = self.pol.choose_discard_card(self.p, for_stride=False)
        self.assertIsNotNone(chosen)
        self.assertEqual(chosen.name, "武装裁刃 アルスヴェルリーナ")
        self.assertNotEqual(chosen.name, "Ticket: Persona Shield")
        self.assertFalse(chosen.is_sentinel)

        # Parama gets +5000 shield vs G3+ attacker VG (total 20,000)
        self.opp.vc = UnitState(_card(9003, "Opp G3 VG", grade=3, power=13000, shield=0), "VC")
        parama = _card(9004, _PARAMA, grade=0, power=4000, shield=15000, ctype="Trigger Unit (Front)")
        self.assertEqual(self.game.get_card_shield_value(self.p, self.opp, parama), 20000)

        # Stravairina front-row X-overDress grants Nirvana VC Triple Drive (3) & +10000 Power
        self.p.vc = UnitState(_card(9005, _NIRV, grade=3, power=13000, shield=0), "VC")
        stra_u = UnitState(_card(9006, _STRA, grade=3, power=13000, shield=0), "FL")
        stra_u.is_x_overdress = True
        self.p.rc["FL"] = stra_u
        self.assertEqual(self.game.get_unit_drive(self.p, self.p.vc), 3)
        self.assertEqual(self.game.get_unit_power(self.p, self.p.vc, is_turn_player=True), 23000)
        self.assertEqual(self.game.get_unit_power(self.p, stra_u, is_turn_player=True), 23000)

    def test_gate3_sentinel_call_gate(self):
        """Gate 3: [Sentinel Gate] Sparkle Rejector Dragon is NEVER called to RC."""
        self.game.turn = 3
        self.p.vc = UnitState(_card(9010, _NIRV, grade=3, power=13000, shield=0), "VC")
        self.p.rc = {s: None for s in ("FL", "FR", "BL", "BC", "BR")}
        pg1 = _card(9011, _PG, grade=1, power=6000, shield=0, is_sentinel=True)
        pg2 = _card(9012, _PG, grade=1, power=6000, shield=0, is_sentinel=True)
        self.p.hand = [pg1, pg2]
        self.p.drop = []
        self.pol.execute_main_phase(self.p)
        for u in self.p.rc.values():
            if u is not None:
                self.assertFalse(u.card.is_sentinel, f"Sentinel '{u.card.name}' illegally called to RC!")

    def test_gate4_board_symmetry(self):
        """Gate 4: [Board Symmetry] Back-row covers ('BL', 'BC', 'BR') and Garna X-overDress gains Boost."""
        self.p.rc = {
            "FL": UnitState(_card(9020, "F1", grade=2, power=10000), "FL"),
            "FR": UnitState(_card(9021, "F2", grade=2, power=10000), "FR"),
            "BL": UnitState(_card(9022, "B1", grade=1, power=8000), "BL"),
            "BC": None,
            "BR": UnitState(_card(9023, "B3", grade=1, power=8000), "BR"),
        }
        self.assertEqual(self.pol._main_slot(self.p, front=False), "BC")

        # Garna Vairina in X-overDress gains Boost vs G3+ opp VG
        self.opp.vc = UnitState(_card(9024, "Opp G3", grade=3, power=13000, shield=0), "VC")
        garna = UnitState(_card(9025, _GARNA, grade=2, power=10000, shield=5000), "BC")
        garna.is_x_overdress = True
        self.p.rc["BC"] = garna
        self.assertTrue(self.game.can_unit_boost(self.p, garna))

    def test_gate5_shuffle_and_determinism(self):
        """Gate 5: [Shuffle & Determinism] Identical seeds produce identical outcomes."""
        g1 = VanguardGameEngine("nirvana_266kx6", "altmile_tuning_1", seed=77, verbose=False)
        w1 = HeuristicPolicyEngine(g1).run_full_game()
        g2 = VanguardGameEngine("nirvana_266kx6", "altmile_tuning_1", seed=77, verbose=False)
        w2 = HeuristicPolicyEngine(g2).run_full_game()
        self.assertEqual(w1, w2)
        self.assertEqual(g1.turn, g2.turn)
        self.assertEqual(len(g1.p1.damage), len(g2.p1.damage))
        self.assertEqual(len(g1.p2.damage), len(g2.p2.damage))

    def test_gate6_integration_and_loop_bounds(self):
        """Gate 6: [Loop Bound & Integration] Bounds enforced & 4-match smoke run completes cleanly."""
        self.assertEqual(MAX_MAIN_ACTIONS, 12)
        self.assertEqual(MAX_ATTACKS_PER_TURN, 6)
        res = run_matchup("nirvana_266kx6", "altmile_tuning_1", total_matches=4, seed_base=42)
        self.assertEqual(res["total_matches"], 4)
        self.assertEqual(res["total_d1_wins"] + res["total_d2_wins"], 4)
        # Ensure Sparkle Rejector Dragon was NEVER called to RC in telemetry
        pg_tel = res["d1_telemetry"].get(_PG)
        if pg_tel is not None:
            self.assertEqual(pg_tel.called_to_rc, 0, "Sentinel called_to_rc must be 0!")


if __name__ == "__main__":
    unittest.main()
