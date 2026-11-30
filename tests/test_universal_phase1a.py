"""
Phase 0 & Phase 1A Verification Suite
=====================================
Tests:
1. Phase 0: Zero-cost StateActionLogger (no RNG/outcome perturbation, valid features + JSONL).
2. Phase 1A: Exact public-zone remaining trigger counting & hypergeometric drive odds.
3. Phase 1A: Minimal-sacrifice shield cover DP (OT protection, intercept preference, GC cost awareness).
4. Phase 1A: UniversalGuardSolver dynamic 1-to-pass / 2-to-pass / PG / no-guard selection.
5. Phase 1A: UniversalBattlePlanner & UniversalMulliganHelper + stateless policy.__dict__ invariant.
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.engine import VanguardGameEngine
from core.models import CardInstance, UnitState
from core.orchestrator import HeuristicPolicyEngine
from core.telemetry_logger import StateActionLogger, count_public_seen_triggers
from heuristics.aichi import AichiPolicy
from heuristics.altmile import AltmilePolicy
from heuristics.base_policy import BaseDeckPolicy
from heuristics.universal_guard import (
    UniversalGuardSolver,
    compute_drive_trigger_odds,
    solve_minimal_sacrifice_cover,
)


def _card(
    uid: int,
    name: str,
    grade: int = 2,
    power: int = 10000,
    shield: int = 5000,
    card_type: str = "Normal Unit",
    is_pseudo_ticket: bool = False,
) -> CardInstance:
    return CardInstance(
        uid=uid,
        name=name,
        base_grade=grade,
        base_power=power,
        base_shield=shield,
        card_type=card_type,
        clan_nation="Keter Sanctuary",
        is_pseudo_ticket=is_pseudo_ticket,
    )


class TestPhase0And1AUniversal(unittest.TestCase):
    def setUp(self):
        self.game = VanguardGameEngine("maxtune_aichi", "altmile_tuning_1", seed=123, verbose=False)
        self.p1 = self.game.p1
        self.p2 = self.game.p2

    def test_01_stateless_policy_invariant(self):
        """Policies using universal solvers must remain stateless (policy.__dict__ == {'game'})."""
        for cls in (BaseDeckPolicy, AichiPolicy, AltmilePolicy):
            pol = cls(self.game)
            self.assertEqual(set(pol.__dict__.keys()), {"game"})

    def test_02_public_zone_trigger_counting_and_hypergeometric_odds(self):
        """Remaining trigger odds must rely only on public zones and drop as public triggers accumulate."""
        opp = self.p2
        opp.damage = []
        opp.drop = []
        opp.bind = []
        opp.gc = []
        opp.removed_from_fight = []
        opp.trigger_zone = []
        opp.rc = {s: None for s in opp.rc}
        opp.hand = [_card(i, f"H{i}", grade=1) for i in range(5)]
        opp.deck = [_card(100 + i, f"D{i}", grade=1) for i in range(15)]

        # 0 triggers seen publicly -> 16 triggers remaining in 20 unknown cards -> high twin-drive odds
        odds_high = compute_drive_trigger_odds(opp, atk_drive=2)
        self.assertEqual(odds_high.rem_triggers, 16)
        self.assertEqual(odds_high.rem_ot, 1)
        self.assertGreater(odds_high.p_ge_1, 0.90)
        self.assertGreater(odds_high.p_ge_2, 0.50)

        # Put 14 triggers (including OT) into opponent's public Drop/Removed zones
        for i in range(13):
            opp.drop.append(_card(200 + i, f"Crit {i}", grade=0, power=5000, shield=15000, card_type="Trigger Unit (Critical)"))
        opp.removed_from_fight.append(
            _card(299, "G0 OverTrigger (Valnaat)", grade=0, power=5000, shield=50000, card_type="Trigger Unit (OverTrigger)")
        )
        seen = count_public_seen_triggers(opp)
        self.assertEqual(seen["seen_triggers"], 14)
        self.assertEqual(seen["seen_ot"], 1)

        odds_low = compute_drive_trigger_odds(opp, atk_drive=2)
        self.assertEqual(odds_low.rem_triggers, 2)
        self.assertEqual(odds_low.rem_ot, 0)
        self.assertLess(odds_low.p_ge_1, 0.25)
        self.assertLess(odds_low.p_ge_2, 0.02)

    def test_03_minimal_sacrifice_cover_protects_overtrigger_and_prefers_intercept(self):
        """DP shield cover must never burn 50k OverTrigger on a 10k attack when cheaper guards exist."""
        def_p = self.p1
        ot = _card(1, "G0 OverTrigger (Idosfaro)", grade=0, power=5000, shield=50000, card_type="Trigger Unit (OverTrigger)")
        crit = _card(2, "G0 Crit Trigger", grade=0, power=5000, shield=15000, card_type="Trigger Unit (Critical)")
        g1 = _card(3, "G1 Booster", grade=1, power=8000, shield=5000)
        rc_u = UnitState(_card(4, "G2 Rested Beater", grade=2, power=10000, shield=5000), "FL", rested=True)
        def_p.hand = [ot, crit, g1]

        # Need 10k shield: Crit (15k, 1 card cost 0.94) beats OT (50k, cost 4.60) and beats 2-card (rc_u + g1 = 1.62)
        sol = solve_minimal_sacrifice_cover(
            def_p,
            needed_shield=10000,
            avail_intercepts=[("FL", rc_u, 5000)],
            avail_hand_guards=[(ot, 50000), (crit, 15000), (g1, 5000)],
            is_lethal=False,
        )
        self.assertIsNotNone(sol)
        used_hand_cards = [c for c, _ in sol.used_hand]
        self.assertNotIn(ot, used_hand_cards, "OT 50k must NOT be burned for a 10k non-lethal guard!")
        self.assertIn(crit, used_hand_cards)

        # Need 5k shield: rested intercept (0.56) beats spending any hand card (>= 0.90)
        sol_5k = solve_minimal_sacrifice_cover(
            def_p,
            needed_shield=5000,
            avail_intercepts=[("FL", rc_u, 5000)],
            avail_hand_guards=[(ot, 50000), (crit, 15000), (g1, 5000)],
            is_lethal=False,
        )
        self.assertIsNotNone(sol_5k)
        self.assertEqual(len(sol_5k.used_intercepts), 1)
        self.assertEqual(len(sol_5k.used_hand), 0)

    def test_04_universal_guard_solver_adapts_to_remaining_triggers(self):
        """At 5 damage vs twin-drive VC, solver upgrades to 2-to-pass when triggers are dense and saves hand with 1-to-pass when triggers are depleted."""
        def_p = self.p1
        atk_p = self.p2
        def_p.vc = UnitState(_card(10, "Def VG", grade=3, power=13000, shield=0), "VC")
        atk_p.vc = UnitState(_card(11, "Atk VG", grade=3, power=13000, shield=0), "VC")
        def_p.damage = [{"card": _card(20 + i, f"Dmg{i}"), "face_up": True} for i in range(5)]

        c1 = _card(31, "Crit 1", grade=0, power=5000, shield=15000, card_type="Trigger Unit (Critical)")
        c2 = _card(32, "Crit 2", grade=0, power=5000, shield=15000, card_type="Trigger Unit (Critical)")
        def_p.hand = [c1, c2]
        hand_guards = [(c1, 15000), (c2, 15000)]

        # Case A: Opponent has 14/18 triggers left (very high trigger density) -> 2-to-pass (25k) needed vs 23k attack!
        atk_p.damage = []
        atk_p.drop = []
        atk_p.bind = []
        atk_p.removed_from_fight = []
        atk_p.hand = [_card(40 + i, f"OH{i}") for i in range(4)]
        atk_p.deck = [_card(50 + i, f"OD{i}") for i in range(14)]
        plan_dense = UniversalGuardSolver.plan_guard(
            self.game, def_p, atk_p, atk_p.vc,
            atk_power=23000, cur_def_power=13000, atk_crit=1, atk_drive=2,
            avail_intercepts=[], avail_hand_guards=hand_guards,
            has_free_elem=False, has_paid_elem=False, has_unit_pg=False,
        )
        self.assertEqual(plan_dense.mode, "normal")
        self.assertEqual(plan_dense.pass_level, 2)
        self.assertEqual(plan_dense.needed_shield, 25000)

        # Case B: All 16 opponent triggers already seen publicly -> 0% chance to trigger -> 1-to-pass (15k) saves a card!
        for i in range(15):
            atk_p.drop.append(_card(200 + i, f"SeenT{i}", grade=0, power=5000, shield=15000, card_type="Trigger Unit (Critical)"))
        atk_p.removed_from_fight.append(
            _card(299, "OverTrigger", grade=0, power=5000, shield=50000, card_type="Trigger Unit (OverTrigger)")
        )
        plan_empty = UniversalGuardSolver.plan_guard(
            self.game, def_p, atk_p, atk_p.vc,
            atk_power=23000, cur_def_power=13000, atk_crit=1, atk_drive=2,
            avail_intercepts=[], avail_hand_guards=hand_guards,
            has_free_elem=False, has_paid_elem=False, has_unit_pg=False,
        )
        self.assertEqual(plan_empty.mode, "normal")
        self.assertEqual(plan_empty.pass_level, 1)
        self.assertEqual(plan_empty.needed_shield, 15000)

    def test_05_generic_mulligan_helper_rejects_triggers_and_duplicate_pgs(self):
        """BaseDeckPolicy generic mulligan fallback keeps curve + max 1 PG and rejects triggers/dupes."""
        pol = BaseDeckPolicy(self.game)
        p = self.p1
        t1 = _card(1, "Crit", grade=0, power=5000, shield=15000, card_type="Trigger Unit (Critical)")
        pg1 = _card(2, "PG 1", grade=1, power=6000, shield=0, card_type="Normal Unit (Sentinel)")
        pg2 = _card(3, "PG 2", grade=1, power=6000, shield=0, card_type="Normal Unit (Sentinel)")
        g2 = _card(4, "G2 Unit", grade=2, power=10000, shield=5000)
        g3a = _card(5, "G3 Ace", grade=3, power=13000, shield=0)
        p.hand = [t1, pg1, pg2, g2, g3a]

        keep, put_back = pol.select_mulligan_keeps(p)
        self.assertIn(pg1, keep)
        self.assertIn(g2, keep)
        self.assertIn(g3a, keep)
        self.assertIn(t1, put_back)
        self.assertIn(pg2, put_back)

    def test_06_state_action_logger_zero_perturbation_and_jsonl_output(self):
        """Enabling StateActionLogger must produce identical game outcomes and valid JSONL records."""
        g_off = VanguardGameEngine("maxtune_aichi", "altmile_tuning_1", seed=777, verbose=False)
        w_off = HeuristicPolicyEngine(g_off, state_logger=None).run_full_game()

        with tempfile.TemporaryDirectory() as tmp:
            out_path = os.path.join(tmp, "telemetry.jsonl")
            logger = StateActionLogger(output_path=out_path, record_decisions=True)
            g_on = VanguardGameEngine("maxtune_aichi", "altmile_tuning_1", seed=777, verbose=False)
            w_on = HeuristicPolicyEngine(g_on, state_logger=logger).run_full_game()

            self.assertEqual(w_off, w_on)
            self.assertEqual(g_off.turn, g_on.turn)
            self.assertEqual(len(g_off.p1.damage), len(g_on.p1.damage))
            self.assertEqual(len(g_off.p2.damage), len(g_on.p2.damage))
            self.assertGreater(len(logger.records), 0)

            with open(out_path, "r", encoding="utf-8") as fh:
                lines = [json.loads(line) for line in fh if line.strip()]
            self.assertEqual(len(lines), len(logger.records))
            sample = lines[0]
            for key in (
                "turn", "damage_diff", "hand_count", "hand_shield",
                "board_power", "cb_avail", "sb_avail", "energy",
                "triggers_left_opp_est", "winner", "won",
            ):
                self.assertIn(key, sample)


if __name__ == "__main__":
    unittest.main()
