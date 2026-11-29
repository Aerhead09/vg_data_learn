"""
Comprehensive 6-Gate Legality, Architecture & CR 4.59 Verification Suite for EstacionPolicy.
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
from heuristics.estacion import (
    BattlePhaseMixin,
    EstacionPolicy,
    GuardDefenseMixin,
    MainPhaseMixin,
    MulliganDiscardMixin,
    RideStrideMixin,
)
from heuristics.estacion.battle_phase import MAX_ATTACKS_PER_TURN
from heuristics.estacion.main_phase import MAX_MAIN_ACTIONS
from heuristics.estacion_policy import EstacionPolicy as LegacyEstacionPolicy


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
    ct = f"{card_type} / Sentinel" if is_sentinel and "Sentinel" not in card_type else card_type
    return CardInstance(
        uid=uid,
        name=name,
        base_grade=grade,
        base_power=power,
        base_shield=shield,
        card_type=ct,
        clan_nation="Stoicheia",
        is_pseudo_ticket=is_pseudo_ticket,
    )


class TestEstacionLegality6Gates(unittest.TestCase):
    """Automated 6-Gate legality and structural test suite for EstacionPolicy."""

    # ------------------------------------------------------------------
    # GATE 1: API Signature, Mixin Size Caps & Stateless Architecture
    # ------------------------------------------------------------------
    def test_gate1_api_and_file_size(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        pkg_dir = os.path.join(base_dir, "heuristics", "estacion")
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

        self.assertIs(LegacyEstacionPolicy, EstacionPolicy)
        for cls in (
            MulliganDiscardMixin,
            RideStrideMixin,
            MainPhaseMixin,
            BattlePhaseMixin,
            GuardDefenseMixin,
            BaseDeckPolicy,
        ):
            self.assertTrue(issubclass(EstacionPolicy, cls))

        game = VanguardGameEngine(
            "estacion", "altmile_tuning_1_preconstruct", seed=1, verbose=False
        )
        policy = EstacionPolicy(game)
        self.assertEqual(set(policy.__dict__.keys()), {"game"})
        self.assertTrue(hasattr(MulliganDiscardMixin, "mulligan_mixin_called_count"))

    # ------------------------------------------------------------------
    # GATE 2: CR 4.59 Legality (Orders, Ticket CR 15.5, Persona Ride, EOB, Guard)
    # ------------------------------------------------------------------
    def test_gate2_cr459_legality(self):
        game = VanguardGameEngine(
            "estacion", "altmile_tuning_1_preconstruct", seed=10, verbose=False
        )
        p = game.p1
        policy = HeuristicPolicyEngine(game).policy_for(p)
        p.vc = UnitState(
            _make_card("vc", "疾駆の伝説・エスタシオン", grade=3, power=13000, shield=0),
            "VC",
        )
        p.soul.append(_make_card("s1", "緑の決意・エスタシオン", grade=2, power=10000))

        # 2a. Order limit & Persona Shield ticket order lock
        ord_card = _make_card(
            "o1", "運命を導く御芽我", grade=1, power=0, shield=0, card_type="Normal Order"
        )
        p.hand = [ord_card]
        p.orders_played_this_turn = 1
        self.assertFalse(policy._main_ord(p))
        self.assertIn(ord_card, p.hand)

        p.orders_played_this_turn = 0
        p.only_persona_shield_order = True
        self.assertFalse(policy._main_ord(p))
        self.assertIn(ord_card, p.hand)

        # 2b. Ticket: Persona Shield never chosen as discard on own turn (CR 15.5)
        game.turn_player_key = p.key
        ticket = _make_card(
            "t1", "Persona Shield", grade=0, power=0, shield=5000, is_pseudo_ticket=True
        )
        fodder = _make_card("f1", "双つに連なる守護の法陣", grade=1, power=8000)
        p.hand = [ticket, fodder]
        chosen = policy.choose_discard_card(p, for_stride=False, is_guard_step=False)
        self.assertEqual(chosen, fodder)

        p.hand = [ticket]
        self.assertIsNone(policy.choose_discard_card(p, for_stride=False, is_guard_step=False))

        # 2c. Kachidoki over G2 Estacion does NOT trigger Persona Ride (CR 6.3.8)
        old_g2 = _make_card("g2", "羅上の伝説・エスタシオン", grade=2, power=10000)
        kachi = _make_card("g3", "主峰の伝説・エスタシオン “華馳弩樹”", grade=3, power=13000, shield=0)
        p.vc = UnitState(kachi, "VC")
        p.turn_number = 3
        p.persona_ride_active = False
        p.hand = []
        p.deck = [_make_card("d1", "Dummy1"), _make_card("d2", "Dummy2")]
        policy.on_ride(p, old_g2, kachi)
        self.assertFalse(p.persona_ride_active)

        # 2d. Forlibas + Luvalgros EOB retires BOTH attacker and booster
        p.vc = UnitState(
            _make_card("vc2", "疾駆の伝説・エスタシオン", grade=3, power=13000, shield=0),
            "VC",
        )
        p.rc = {k: None for k in p.rc}
        p.drop = []
        p.est_for_used = False
        luv_u = UnitState(_make_card("luv", "ルヴァルグロス", grade=2, power=10000), "FL")
        for_u = UnitState(_make_card("for", "フォルリーバス", grade=1, power=8000), "BL")
        p.rc["FL"] = luv_u
        p.rc["BL"] = for_u
        policy.on_end_of_battle_deck(p, luv_u, for_u, "BL")
        self.assertIsNone(p.rc["FL"])
        self.assertIn(luv_u.card, p.drop)
        self.assertIn(for_u.card, p.drop)
        self.assertEqual(p.rc["BL"].card.name, "プラント・トークン")

        # 2e. Lethal guard bypasses intercept preservation
        fl_unit = UnitState(_make_card("fl", "ルヴァルグロス", grade=2, power=10000), "FL")
        fl_unit.rested = True
        self.assertFalse(policy.should_preserve_intercept(p, "FL", fl_unit, 5000, True))

        # 2f. Non-Kachidoki VG does NOT gain +5000 Offense Mode front-row power
        g2_vg = UnitState(_make_card("vg2", "羅上の伝説・エスタシオン", grade=2, power=10000), "VC")
        p.vc = g2_vg
        p.estacion_mode = None
        policy.determine_battle_stance(p)
        self.assertIsNone(p.estacion_mode)
        self.assertEqual(game.get_unit_power(p, g2_vg, is_turn_player=True), 10000)

        # 2g. Normal Order cannot be played above VG grade, and Omega without Blast Token goes to Soul
        p.vc = UnitState(_make_card("vg0", "エスタシオン", grade=0, power=6000), "VC")
        p.rc = {k: None for k in p.rc}
        p.orders_played_this_turn = 0
        p.only_persona_shield_order = False
        p.hand = [ord_card]
        self.assertFalse(policy._main_ord(p))
        p.vc = UnitState(_make_card("vg1", "乱舞の伝説・エスタシオン", grade=1, power=8000), "VC")
        p.soul = []
        p.plant_gauge_count = 0
        self.assertTrue(policy._main_ord(p))
        self.assertEqual(p.plant_gauge_count, 0)
        self.assertIn(ord_card, p.soul)

        # 2h. Kachidoki without Legend of Raging Steed does NOT copy _main_g3
        p.vc = UnitState(kachi, "VC")
        p.soul = []
        p.drop = []
        policy.on_ride(p, _make_card("g3b", "別のエスタシオン", grade=3, power=13000, shield=0), kachi)
        self.assertFalse(p.est_copied)
        p.rc["BC"] = UnitState(_make_card("bt", "舞羅主疾・トークン", grade=0, power=5000, shield=0, card_type="Token Unit"), "BC")
        p.damage = [{"card": _make_card("dm1", "Dmg"), "face_up": True}]
        p.est_g3_used = False
        self.assertFalse(policy._main_g3(p))

        # 2i. Token Unit leaving RC (overload or Forlibas EOB) NEVER enters Drop
        p.drop = []
        tok = _make_card("tk1", "プラント・トークン", grade=0, power=5000, card_type="Token Unit")
        p.rc["FL"] = UnitState(tok, "FL")
        game.place_unit_on_rc(p, _make_card("nu", "ルヴァルグロス", grade=2, power=10000), "FL")
        self.assertNotIn(tok, p.drop)

        # 2j. Ignacio GC +5k Shield requires Blast Token on RC
        ign = _make_card("ign", "夏烈のイグナシオ", grade=2, power=10000, shield=5000)
        p.rc = {k: None for k in p.rc}
        self.assertEqual(game.get_card_shield_value(p, game.p2, ign, from_hand=True), 5000)
        p.rc["BC"] = UnitState(_make_card("bt2", "舞羅主疾・トークン", grade=0, power=5000, shield=0, card_type="Token Unit"), "BC")
        self.assertEqual(game.get_card_shield_value(p, game.p2, ign, from_hand=True), 10000)

    # ------------------------------------------------------------------
    # GATE 3: Sentinel Call Gate
    # ------------------------------------------------------------------
    def test_gate3_sentinel_call_gate(self):
        game = VanguardGameEngine(
            "estacion", "altmile_tuning_1_preconstruct", seed=20, verbose=False
        )
        p = game.p1
        policy = HeuristicPolicyEngine(game).policy_for(p)
        p.vc = UnitState(
            _make_card("vc", "疾駆の伝説・エスタシオン", grade=3, power=13000, shield=0),
            "VC",
        )
        p.rc = {k: None for k in p.rc}
        pg = _make_card("pg", "竜巻のジン", grade=1, power=6000, shield=0, is_sentinel=True)
        p.hand = [pg]
        p.deck = [_make_card("d1", "Filler", grade=3)]
        p.drop = []

        self.assertFalse(policy._main_call(p, ("BL", "BC", "BR"), False))
        self.assertIn(pg, p.hand)
        for slot, u in p.rc.items():
            if u is not None:
                self.assertFalse(u.card.is_sentinel, f"Sentinel called to {slot}")

    # ------------------------------------------------------------------
    # GATE 4: Back-Row Board Symmetry (BL / BC / BR)
    # ------------------------------------------------------------------
    def test_gate4_board_symmetry(self):
        game = VanguardGameEngine(
            "estacion", "altmile_tuning_1_preconstruct", seed=30, verbose=False
        )
        p = game.p1
        policy = HeuristicPolicyEngine(game).policy_for(p)
        p.vc = UnitState(
            _make_card("vc", "疾駆の伝説・エスタシオン", grade=3, power=13000, shield=0),
            "VC",
        )
        p.rc = {k: None for k in p.rc}
        p.rc["BL"] = UnitState(_make_card("bl", "プラント・トークン", grade=0, power=5000), "BL")
        p.rc["BR"] = UnitState(_make_card("br", "プラント・トークン", grade=0, power=5000), "BR")
        g1 = _make_card("g1", "パンセ", grade=1, power=8000)
        p.hand = [g1]

        called = policy._main_call(p, ("BL", "BC", "BR"), False)
        self.assertTrue(called)
        self.assertIsNotNone(p.rc["BC"])
        self.assertEqual(p.rc["BC"].card.uid, "g1")

    # ------------------------------------------------------------------
    # GATE 5: Deck Shuffle After Search & Seed Determinism
    # ------------------------------------------------------------------
    def test_gate5_shuffle_and_determinism(self):
        # 5a. G2 Rideline shuffles deck even when search yields zero matches (CR 7.12)
        game = VanguardGameEngine(
            "estacion", "altmile_tuning_1_preconstruct", seed=55, verbose=False
        )
        p = game.p1
        policy = HeuristicPolicyEngine(game).policy_for(p)
        shuffle_calls = []
        orig_shuffle = game.rng.shuffle

        def _spy_shuffle(seq):
            shuffle_calls.append(len(seq))
            orig_shuffle(seq)

        game.rng.shuffle = _spy_shuffle
        p.deck = [_make_card(f"x{i}", f"Card{i}", grade=1) for i in range(10)]
        old_g2 = _make_card("g2", "羅上の伝説・エスタシオン", grade=2, power=10000)
        new_g3 = _make_card("g3", "疾駆の伝説・エスタシオン", grade=3, power=13000, shield=0)
        p.vc = UnitState(new_g3, "VC")
        policy.on_ride(p, old_g2, new_g3)
        self.assertEqual(len(shuffle_calls), 1)

        # 5b. Identical seed -> identical 2-match results
        res_a = run_matchup(
            "estacion", "altmile_tuning_1_preconstruct", total_matches=2, seed_base=77
        )
        res_b = run_matchup(
            "estacion", "altmile_tuning_1_preconstruct", total_matches=2, seed_base=77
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
            "estacion", "altmile_tuning_1_preconstruct", seed=99, verbose=False
        )
        p = game.p1
        policy = HeuristicPolicyEngine(game).policy_for(p)
        p.rc["FL"] = UnitState(_make_card("fl", "Attacker", grade=2, power=10000), "FL")
        p.battles_this_turn = MAX_ATTACKS_PER_TURN
        self.assertIsNone(policy.pick_next_attacker_slot(p))

        before_mulligan = MulliganDiscardMixin.mulligan_mixin_called_count
        res = run_matchup(
            "estacion", "altmile_tuning_1_preconstruct", total_matches=2, seed_base=42
        )
        self.assertEqual(res["total_matches"], 2)
        self.assertEqual(res["total_d1_wins"] + res["total_d2_wins"], 2)
        self.assertGreater(
            MulliganDiscardMixin.mulligan_mixin_called_count, before_mulligan
        )


if __name__ == "__main__":
    unittest.main()
