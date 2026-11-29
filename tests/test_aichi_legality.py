"""
Comprehensive 6-Gate Legality, Architecture & CR 4.59 Verification Suite for AichiPolicy.
Enforces every invariant from strategy/Agent.md, strategy/EngineAPI.md, strategy/CRCheatsheet.md,
and strategy/Harness.md without running full Monte Carlo simulations.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.engine import VanguardGameEngine
from core.models import CardInstance, UnitState
from core.orchestrator import HeuristicPolicyEngine
from runners.match_runner import run_matchup
from heuristics.base_policy import BaseDeckPolicy
from heuristics.aichi import (
    AichiPolicy,
    BattlePhaseMixin,
    GuardDefenseMixin,
    MainPhaseMixin,
    MulliganDiscardMixin,
    RideStrideMixin,
)
from heuristics.aichi.battle_phase import MAX_ATTACKS_PER_TURN
from heuristics.aichi.main_phase import MAX_MAIN_ACTIONS
from heuristics.aichi_policy import AichiPolicy as LegacyAichiPolicy


def _make_card(
    uid: str,
    name: str,
    grade: int = 1,
    power: int = 8000,
    shield: int = 5000,
    card_type: str = "Normal Unit",
    is_sentinel: bool = False,
    is_pseudo_ticket: bool = False,
) -> CardInstance:
    ct = (
        f"{card_type} (Sentinel)"
        if is_sentinel and "Sentinel" not in card_type
        else card_type
    )
    return CardInstance(
        uid=uid,
        name=name,
        base_grade=grade,
        base_power=power,
        base_shield=shield,
        card_type=ct,
        clan_nation="Keter Sanctuary / Royal Paladin",
        is_pseudo_ticket=is_pseudo_ticket,
    )


class TestAichiLegality6Gates(unittest.TestCase):
    """Automated 6-Gate legality and structural test suite for AichiPolicy."""

    # ------------------------------------------------------------------
    # GATE 1: API Signature, Mixin Size Caps & Stateless Architecture
    # ------------------------------------------------------------------
    def test_gate1_api_and_file_size(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        pkg_dir = os.path.join(base_dir, "heuristics", "aichi")
        mixin_files = [
            "mulligan_and_discard.py",
            "ride_and_stride.py",
            "main_phase.py",
            "battle_phase.py",
            "guard_and_defense.py",
        ]
        for fname in mixin_files:
            fpath = os.path.join(pkg_dir, fname)
            self.assertTrue(os.path.isfile(fpath), f"Missing mixin file: {fname}")
            size = os.path.getsize(fpath)
            self.assertLessEqual(
                size, 10240, f"{fname} is {size} bytes (> 10 KB limit)"
            )
            self.assertLessEqual(
                size, 10000, f"{fname} is {size} bytes (> 10000 B decimal limit)"
            )

        init_path = os.path.join(pkg_dir, "__init__.py")
        self.assertTrue(os.path.isfile(init_path))
        self.assertLessEqual(os.path.getsize(init_path), 3072)

        shim_path = os.path.join(base_dir, "heuristics", "aichi_policy.py")
        self.assertLessEqual(os.path.getsize(shim_path), 1024)

        self.assertIs(LegacyAichiPolicy, AichiPolicy)
        for cls in (
            MulliganDiscardMixin,
            RideStrideMixin,
            MainPhaseMixin,
            BattlePhaseMixin,
            GuardDefenseMixin,
            BaseDeckPolicy,
        ):
            self.assertTrue(issubclass(AichiPolicy, cls))

        game = VanguardGameEngine(
            "maxtune_aichi", "altmile_tuning_1_preconstruct", seed=1, verbose=False
        )
        policy = AichiPolicy(game)
        self.assertEqual(set(policy.__dict__.keys()), {"game"})
        self.assertTrue(hasattr(MulliganDiscardMixin, "mulligan_mixin_called_count"))

    # ------------------------------------------------------------------
    # GATE 2: CR 4.59 Legality (Orders, Ticket CR 15.5, Persona Ride, Intercept, Elementaria)
    # ------------------------------------------------------------------
    def test_gate2_cr459_legality(self):
        game = VanguardGameEngine(
            "maxtune_aichi", "altmile_tuning_1_preconstruct", seed=10, verbose=False
        )
        orch = HeuristicPolicyEngine(game)
        p = game.p1
        opp = game.p2
        policy = orch.policy_for(p)
        p.vc = UnitState(
            _make_card("vc", "G3 King of Knights, Alfred (Aichi)", grade=3, power=13000, shield=0),
            "VC",
        )

        # 2a. Order limit & Persona Shield order lock
        ord_card = _make_card(
            "o1", "G3 Nebula Knight Order (Path)", grade=3, power=0, shield=0, card_type="Normal Order"
        )
        p.hand = [ord_card]
        p.orders_played_this_turn = 1
        self.assertFalse(policy._main_play_orders(p))
        self.assertIn(ord_card, p.hand)

        p.orders_played_this_turn = 0
        p.only_persona_shield_order = True
        self.assertFalse(policy._main_play_orders(p))
        self.assertIn(ord_card, p.hand)

        # 2b. Ticket: Persona Shield never discarded on own turn (CR 15.5)
        game.turn_player_key = p.key
        ticket = _make_card(
            "t1", "Ticket: Persona Shield", grade=0, power=0, shield=0,
            card_type="Blitz Order Ticket", is_pseudo_ticket=True
        )
        fodder = _make_card("f1", "G2 Knight of Silence, Gallatin (Aichi)", grade=2, power=10000)
        p.hand = [ticket, fodder]
        chosen = policy.choose_discard_card(p, for_stride=False, is_guard_step=False)
        self.assertEqual(chosen, fodder)

        p.hand = [ticket]
        self.assertIsNone(policy.choose_discard_card(p, for_stride=False, is_guard_step=False))

        # 2c. Alfred over G2 Blaster Blade does NOT trigger Persona Ride (CR 6.3.8)
        p.vc = UnitState(
            _make_card("g2", "G2 Blaster Blade (Aichi)", grade=2, power=10000),
            "VC",
        )
        p.hand = [_make_card("g3", "G3 King of Knights, Alfred (Aichi)", grade=3, power=13000, shield=0)]
        p.persona_ride_active = False
        p.ridden_this_turn = False
        policy.execute_g3_plus_normal_ride(p)
        self.assertFalse(p.persona_ride_active)

        # 2d. Alfred Drive +1 (3+ RGs) is NOT keyword Triple Drive -> opponent Elementaria pays 1 discard
        p.vc = UnitState(
            _make_card("alf_d", "G3 King of Knights, Alfred (Aichi)", grade=3, power=13000, shield=0),
            "VC",
        )
        p.rc = {k: None for k in p.rc}
        for s in ("FL", "FR", "BL"):
            p.rc[s] = UnitState(_make_card(f"u_{s}", "G2 Knight of Silence, Gallatin (Aichi)", grade=2, power=10000), s)
        self.assertEqual(game.get_unit_drive(p, p.vc), 3)
        opp.vc = UnitState(_make_card("ovc", "Opp G3", grade=3, power=13000, shield=0), "VC")
        opp.damage = [{"card": _make_card(f"dm{i}", f"Dmg{i}"), "face_up": True} for i in range(5)]
        elem = _make_card("el", "G1 Elementaria Sanctitude (PG)", grade=1, power=0, shield=0, card_type="Blitz Order (Sentinel)", is_sentinel=True)
        opp_disc = _make_card("od", "Opp Discard Fodder", grade=1, power=8000)
        opp.hand = [elem, opp_disc]
        is_pged = orch._execute_guard_step(p, opp, p.vc, 30000, 1, 3)
        self.assertTrue(is_pged)
        self.assertIn(opp_disc, opp.drop)  # Paid discard cost!

        # 2e. Intercept from Rest state is legal (CR 14.4.2)
        fl_u = UnitState(_make_card("fl", "G2 Blaster Blade (Aichi)", grade=2, power=10000), "FL", rested=True)
        self.assertTrue(game.can_unit_intercept(p, fl_u))
        self.assertFalse(policy.should_preserve_intercept(p, "FL", fl_u, 5000, False))

    # ------------------------------------------------------------------
    # GATE 3: Sentinel Call Gate
    # ------------------------------------------------------------------
    def test_gate3_sentinel_call_gate(self):
        game = VanguardGameEngine(
            "maxtune_aichi", "altmile_tuning_1_preconstruct", seed=20, verbose=False
        )
        p = game.p1
        opp = game.p2
        policy = HeuristicPolicyEngine(game).policy_for(p)
        p.vc = UnitState(
            _make_card("vc", "G3 King of Knights, Alfred (Aichi)", grade=3, power=13000, shield=0),
            "VC",
        )
        p.rc = {k: None for k in p.rc}
        pg = _make_card("pg", "G1 Sentinel (PG)", grade=1, power=6000, shield=0, is_sentinel=True)
        pg_aichi = _make_card("pga", "G1 Sentinel (Aichi)", grade=1, power=6000, shield=0, is_sentinel=True)
        p.hand = [pg]
        p.deck = [pg_aichi]
        p.damage = [{"card": _make_card("dm", "Dmg", grade=0), "face_up": True}]

        self.assertFalse(policy._main_call_back(p))
        self.assertIn(pg, p.hand)

        policy.on_attack_deck(p, opp, p.vc)
        for slot, u in p.rc.items():
            if u is not None:
                self.assertFalse(u.card.is_sentinel, f"Sentinel called to {slot}")

    # ------------------------------------------------------------------
    # GATE 4: Back-Row Board Symmetry (BL / BC / BR)
    # ------------------------------------------------------------------
    def test_gate4_board_symmetry(self):
        game = VanguardGameEngine(
            "maxtune_aichi", "altmile_tuning_1_preconstruct", seed=30, verbose=False
        )
        p = game.p1
        policy = HeuristicPolicyEngine(game).policy_for(p)
        p.vc = UnitState(
            _make_card("vc", "G3 King of Knights, Alfred (Aichi)", grade=3, power=13000, shield=0),
            "VC",
        )
        p.rc = {k: None for k in p.rc}
        p.rc["FL"] = UnitState(_make_card("fl", "G2 Blaster Blade (Aichi)", grade=2, power=10000), "FL")
        p.rc["FR"] = UnitState(_make_card("fr", "G2 Knight of Silence, Gallatin (Aichi)", grade=2, power=10000), "FR")
        p.rc["BL"] = UnitState(_make_card("bl", "G1 Cerrgaon", grade=1, power=8000), "BL")
        p.rc["BR"] = UnitState(_make_card("br", "G1 Cerrgaon", grade=1, power=8000), "BR")
        g1 = _make_card("g1", "G1 Lake Maiden, Lien (Aichi)", grade=1, power=8000)
        p.hand = [g1]

        self.assertTrue(policy._main_call_back(p))
        self.assertIsNotNone(p.rc["BC"])
        self.assertEqual(p.rc["BC"].card.uid, "g1")

    # ------------------------------------------------------------------
    # GATE 5: Deck Shuffle After Search & Seed Determinism
    # ------------------------------------------------------------------
    def test_gate5_shuffle_and_determinism(self):
        game = VanguardGameEngine(
            "maxtune_aichi", "altmile_tuning_1_preconstruct", seed=55, verbose=False
        )
        p = game.p1
        policy = HeuristicPolicyEngine(game).policy_for(p)
        shuffle_calls = []
        orig_shuffle = game.rng.shuffle

        def _spy_shuffle(seq):
            shuffle_calls.append(len(seq))
            orig_shuffle(seq)

        game.rng.shuffle = _spy_shuffle
        p.vc = UnitState(
            _make_card("vc", "G3 King of Knights, Alfred (Aichi)", grade=3, power=13000, shield=0),
            "VC",
        )
        p.rc = {k: None for k in p.rc}
        p.deck = [_make_card(f"x{i}", f"Card{i}", grade=1) for i in range(10)]
        pong = UnitState(_make_card("pg1", "G1 Pongal (Aichi)", grade=1, power=8000), "BL", rested=True)
        atk = UnitState(_make_card("bb1", "G2 Blaster Blade (Aichi)", grade=2, power=10000), "FL", rested=True)
        p.rc["BL"] = pong
        p.rc["FL"] = atk
        policy.on_end_of_battle_deck(p, atk, pong, "BL")
        self.assertEqual(len(shuffle_calls), 1)

        res_a = run_matchup(
            "maxtune_aichi", "altmile_tuning_1_preconstruct", total_matches=2, seed_base=77
        )
        res_b = run_matchup(
            "maxtune_aichi", "altmile_tuning_1_preconstruct", total_matches=2, seed_base=77
        )
        self.assertEqual(res_a["total_d1_wins"], res_b["total_d1_wins"])
        self.assertEqual(res_a["total_d2_wins"], res_b["total_d2_wins"])

    # ------------------------------------------------------------------
    # GATE 6: Loop Bounds & Live 2-Match Smoke Integration
    # ------------------------------------------------------------------
    def test_gate6_integration_and_loop_bounds(self):
        self.assertEqual(MAX_MAIN_ACTIONS, 12)
        self.assertEqual(MAX_ATTACKS_PER_TURN, 6)

        game = VanguardGameEngine(
            "maxtune_aichi", "altmile_tuning_1_preconstruct", seed=99, verbose=False
        )
        p = game.p1
        policy = HeuristicPolicyEngine(game).policy_for(p)
        p.rc["FL"] = UnitState(_make_card("fl", "Attacker", grade=2, power=10000), "FL")
        p.battles_this_turn = MAX_ATTACKS_PER_TURN
        self.assertIsNone(policy.pick_next_attacker_slot(p))

        # Main Phase terminates cleanly with empty hand/actions (zero-mutation break)
        p.hand = []
        p.drop = []
        p.soul = []
        policy.execute_main_phase(p)

        before_mulligan = MulliganDiscardMixin.mulligan_mixin_called_count
        res = run_matchup(
            "maxtune_aichi", "altmile_tuning_1_preconstruct", total_matches=2, seed_base=42
        )
        self.assertEqual(res["total_matches"], 2)
        self.assertEqual(res["total_d1_wins"] + res["total_d2_wins"], 2)
        self.assertGreater(
            MulliganDiscardMixin.mulligan_mixin_called_count, before_mulligan
        )


if __name__ == "__main__":
    unittest.main()
