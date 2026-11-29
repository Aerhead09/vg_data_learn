"""
Automated 6-Gate Legality Validation Gate: Destined One of Time, Liael=Odium
===========================================================================
Enforces all 6 quality & determinism gates specified in strategy/Harness.md
and verifies CR 4.59 fixes from the Liael=Odium policy audit.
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
from heuristics.liael_odium import (
    BattlePhaseMixin,
    GuardDefenseMixin,
    LiaelOdiumPolicy,
    MainPhaseMixin,
    MulliganDiscardMixin,
    RideStrideMixin,
)
from heuristics.liael_odium.battle_phase import MAX_ATTACKS_PER_TURN
from heuristics.liael_odium.main_phase import MAX_MAIN_ACTIONS
from runners.match_runner import run_matchup


class TestLiaelOdiumLegality(unittest.TestCase):

    def setUp(self):
        self.game = VanguardGameEngine(
            p1_profile="liael_odium",
            p2_profile="altmile_tuning_1_preconstruct",
            seed=42,
            verbose=False,
        )
        self.p = self.game.p1
        self.opp = self.game.p2
        self.policy = LiaelOdiumPolicy(self.game)

    def test_gate1_api_and_file_size(self):
        """Gate 1: [API & Size Gate] All 5 Mixins <= 10 KB, __init__.py <= 3 KB, MRO complete."""
        pkg_dir = os.path.join(ROOT_DIR, "heuristics", "liael_odium")
        mixins = (
            "mulligan_and_discard.py",
            "ride_and_stride.py",
            "main_phase.py",
            "battle_phase.py",
            "guard_and_defense.py",
        )
        for fname in mixins:
            size = os.path.getsize(os.path.join(pkg_dir, fname))
            self.assertLessEqual(size, 10240, f"{fname} exceeds 10 KB ({size} bytes)!")

        init_size = os.path.getsize(os.path.join(pkg_dir, "__init__.py"))
        self.assertLessEqual(init_size, 3072, f"__init__.py exceeds 3 KB ({init_size} bytes)!")

        for cls in (
            MulliganDiscardMixin,
            RideStrideMixin,
            MainPhaseMixin,
            BattlePhaseMixin,
            GuardDefenseMixin,
            BaseDeckPolicy,
        ):
            self.assertTrue(issubclass(LiaelOdiumPolicy, cls), f"Missing {cls.__name__} in MRO!")

    def test_gate2_cr459_legality(self):
        """Gate 2: [CR 4.59 Legality] Persona Shield, Laela no-clone, Anne Moona order limit, Urte VG-only, Anachronos no phantom +5k."""
        # 1. Persona Shield ticket protected on own turn
        self.game.turn_player_key = self.p.key
        ticket = CardInstance(9001, "Ticket: Persona Shield", 0, 0, 0, "Blitz Order Ticket", "Generic", is_pseudo_ticket=True)
        norm = CardInstance(9002, "Normal G2", 2, 10000, 5000, "Normal Unit", "Dark States")
        self.p.hand = [ticket, norm]
        self.assertEqual(self.policy.choose_discard_card(self.p), norm)

        # 2. Laela discard does not clone card in drop and RC
        g1 = [c for c in self.p.ride_deck if "ティグラット" in c.name][0]
        self.policy.on_ride(self.p, self.p.vc.card, g1)
        laela = [c for c in self.p.deck if "ラエラ" in c.name][0]
        self.p.deck.remove(laela)
        self.p.soul = [self.p.vc.card]
        self.p.drop.append(laela)
        self.policy.on_ride_deck_discard(self.p, laela)
        self.assertNotIn(laela, self.p.drop, "Laela must be removed from Drop when called to RC!")
        self.assertIsNotNone(self.p.rc["BL"])

        # 3. Urte & Ruelle must NOT trigger when put to gauge by G2 Severed Lifeline
        self.p.rc["BL"] = None
        urte = [c for c in self.p.deck if "ウルト" in c.name][0]
        self.p.deck.remove(urte)
        self.p.hand = [urte]
        g2 = [c for c in self.p.ride_deck if "時空巨兵" in c.name][0]
        self.p.vc = UnitState(card=g1, circle="VC")
        self.policy.on_ride(self.p, g1, g2)
        # Drew exactly 2 from G2 ride (no extra G3 search from Urte!)
        self.assertEqual(len(self.p.hand), 2)

        # 4. Anne Moona Drop ACT does not consume Order Limit (can still play Distorted Bane!)
        odium = [c for c in self.p.ride_deck if "オディウム" in c.name][0]
        self.p.vc = UnitState(card=odium, circle="VC")
        moona = [c for c in self.p.deck if "アン・ムーナ" in c.name][0]
        bane = [c for c in self.p.deck if "断罪" in c.name][0]
        fodder_u = [c for c in self.p.deck if c.is_unit and c != moona][0]
        self.p.deck.remove(moona)
        self.p.deck.remove(bane)
        self.p.deck.remove(fodder_u)
        self.p.drop = [moona, fodder_u]
        self.p.hand = [bane]
        self.p.damage = [{"card": self.p.deck[0], "face_up": True}]
        self.p.orders_played_this_turn = 0
        self.p.regress_gauges = []
        self.policy.execute_main_phase(self.p)
        self.assertIn(moona, self.p.bind)
        self.assertEqual(self.p.orders_played_this_turn, 1)
        self.assertIn(bane, self.p.regress_gauges)

    def test_gate3_sentinel_and_grade_call_gate(self):
        """Gate 3: [Sentinel Gate] Naama & Samael EB3 must never call Sentinels or G > VG to RC."""
        g2 = [c for c in self.p.ride_deck if "時空巨兵" in c.name][0]
        self.p.vc = UnitState(card=g2, circle="VC")
        self.p.energy = 3
        self.p.damage = []
        naama = [c for c in self.p.deck if "ナアマ" in c.name][0]
        sentinel = [c for c in self.p.deck if c.is_sentinel][0]
        g3_animus = [c for c in self.p.deck if "アニムス" in c.name][0]
        self.p.deck.remove(sentinel)
        self.p.deck.remove(g3_animus)
        # Put Sentinel & G3 on top of deck when VG is Grade 2
        self.p.deck = [sentinel, g3_animus] + self.p.deck
        self.p.rc = {s: None for s in ("FL", "FR", "BL", "BC", "BR")}
        self.game.phase = "MAIN"
        u = UnitState(card=naama, circle="FR")
        self.p.rc["FR"] = u
        self.policy.on_place_rc_deck(self.p, u, from_hand=True)
        for s, rc_u in self.p.rc.items():
            if rc_u is not None:
                self.assertFalse(rc_u.card.is_sentinel, f"Sentinel called to {s}!")
                self.assertLessEqual(rc_u.card.base_grade, 2, f"G3 called while VG is G2 at {s}!")

    def test_gate4_board_symmetry_and_extra_turn(self):
        """Gate 4: [Board Symmetry & Extra Turn] Back-row uses ('BL','BC','BR') and Divine Skill does not re-trigger Start-of-Battle mid-turn."""
        odium = [c for c in self.p.ride_deck if "オディウム" in c.name][0]
        self.p.vc = UnitState(card=odium, circle="VC")
        anach = [c for c in self.p.deck if "アナクロノス" in c.name][0]
        self.p.deck.remove(anach)
        self.p.regress_gauges = [self.p.deck[i] for i in range(5)] + [anach]
        self.p.damage = [{"card": self.p.deck[10], "face_up": True}]
        self.p.drop = [self.p.deck[11]]
        self.p.hand = [self.p.deck[12], self.p.deck[13]]
        self.p.divine_skill_used_game = False
        self.p.battles_this_turn = 1
        self.p._battle_phase_started_this_turn = True

        # Trigger Divine Skill on VC end of battle
        self.policy.on_end_of_battle_deck(self.p, self.p.vc, None, "BC")
        self.assertTrue(self.p.divine_skill_used_game)
        self.assertTrue(self.p._extra_turn_pending)

        # Next attacker on SAME turn (battles_this_turn >= 1): must NOT call Anachronos mid-battle!
        self.p.vc.rested = True
        self.p.rc["FL"] = None
        self.p.rc["FR"] = UnitState(card=self.p.deck[14], circle="FR")
        next_s = self.policy.pick_next_attacker_slot(self.p)
        self.assertEqual(next_s, "FR")
        self.assertIsNone(self.p.rc["FL"], "Anachronos must NOT trigger mid-Battle Phase on the same turn!")

        # On Extra Turn (battles_this_turn == 0 after End Phase): Start-of-Battle fires once!
        self.p.battles_this_turn = 0
        self.policy.pick_next_attacker_slot(self.p)
        self.assertIsNotNone(self.p.rc["FL"])
        self.assertIn("アナクロノス", self.p.rc["FL"].card.name)
        self.assertEqual(self.p.rc["FL"].power_turn, 0, "Anachronos must NOT get phantom +5k power_turn on call!")

    def test_gate5_shuffle_and_determinism(self):
        """Gate 5: [Shuffle & Determinism] Identical seeds produce identical deck orders and outcomes."""
        g1 = VanguardGameEngine("liael_odium", "altmile_tuning_1_preconstruct", seed=100)
        g2 = VanguardGameEngine("liael_odium", "altmile_tuning_1_preconstruct", seed=100)
        self.assertEqual([c.name for c in g1.p1.deck[:5]], [c.name for c in g2.p1.deck[:5]])

        res1 = run_matchup("liael_odium", "altmile_tuning_1_preconstruct", total_matches=2, seed_base=77)
        res2 = run_matchup("liael_odium", "altmile_tuning_1_preconstruct", total_matches=2, seed_base=77)
        self.assertEqual(res1["total_d1_wins"], res2["total_d1_wins"])
        self.assertEqual(res1["total_d2_wins"], res2["total_d2_wins"])

    def test_gate6_integration_and_loop_bounds(self):
        """Gate 6: [Loop Bound & Integration] Loop bounds enforced & smoke match invokes Mixin."""
        self.assertEqual(MAX_MAIN_ACTIONS, 12)
        self.assertEqual(MAX_ATTACKS_PER_TURN, 6)
        self.p.battles_this_turn = MAX_ATTACKS_PER_TURN
        self.assertIsNone(self.policy.pick_next_attacker_slot(self.p))

        MulliganDiscardMixin.mulligan_mixin_called_count = 0
        res = run_matchup("liael_odium", "altmile_tuning_1_preconstruct", total_matches=2, seed_base=42)
        self.assertEqual(res["total_matches"], 2)
        self.assertGreaterEqual(MulliganDiscardMixin.mulligan_mixin_called_count, 2)


if __name__ == "__main__":
    unittest.main()
