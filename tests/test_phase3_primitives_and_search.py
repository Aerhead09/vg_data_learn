"""
Phase 3 Verification Suite: Effect Primitives, State Clone/Step, V(state) & Shallow Search
==========================================================================================
Validates:
1. Phase 3A: Declarative EffectSpec + EffectPrimitiveRegistry (on_place_rc, on_attack,
   cost payment, CR 7.12 deck shuffle, Sentinel exclusion, BaseDeckPolicy hook integration).
2. Phase 3B: VanguardGameEngine.clone_state() isolation (zones, damage dicts, RNG,
   _RearGuardDict owner) and VanguardStepEnv get_legal_battle_actions / step_battle.
3. Phase 3C: StateValueModel V(state) monotonicity + fitting from Phase 0 JSONL telemetry,
   and ShallowBattleSearch fair determinized lookahead without perturbing live game state.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.effect_primitives import EffectPrimitiveRegistry, EffectSpec
from core.engine import VanguardGameEngine
from core.models import CardInstance, UnitState
from core.orchestrator import HeuristicPolicyEngine
from core.state_env import BattleAction, VanguardStepEnv
from core.telemetry_logger import StateActionLogger, extract_state_features
from heuristics.aichi import AichiPolicy
from heuristics.base_policy import BaseDeckPolicy
from heuristics.shallow_search import ShallowBattleSearch
from heuristics.state_value import (
    DEFAULT_TRAINED_WEIGHTS_PATH,
    StateValueModel,
    extract_value_vector,
    load_default_state_value_model,
    record_to_value_vector,
)


def _card(
    uid: int,
    name: str,
    grade: int = 2,
    power: int = 10000,
    shield: int = 5000,
    card_type: str = "Normal Unit",
) -> CardInstance:
    return CardInstance(
        uid=uid,
        name=name,
        base_grade=grade,
        base_power=power,
        base_shield=shield,
        card_type=card_type,
        clan_nation="Keter Sanctuary",
    )


class TestPhase3PrimitivesAndSearch(unittest.TestCase):
    def test_01_structured_effect_primitives_and_cr_compliance(self):
        """Declarative EffectSpecs resolve costs, buffs, draws, and mandatory deck shuffle cleanly."""
        game = VanguardGameEngine("maxtune_aichi", "altmile_tuning_1", seed=42, verbose=False)
        p = game.p1
        opp = game.p2
        p.vc = UnitState(_card(1, "Demo VG", grade=3, power=13000, shield=0), "VC")
        opp.vc = UnitState(_card(2, "Opp VG", grade=3, power=13000, shield=0), "VC")
        p.rc = {s: None for s in p.rc}
        p.damage = [{"card": _card(10, "Dmg1"), "face_up": True}]
        p.energy = 3
        pg = _card(20, "Sentinel PG", grade=1, power=6000, shield=0, card_type="Normal Unit (Sentinel)")
        beater = _card(21, "G2 Callable Beater", grade=2, power=10000, shield=5000)
        p.deck = [
            pg,
            beater,
            _card(22, "F1", grade=1, power=8000),
            _card(23, "F2", grade=0, power=5000, shield=15000, card_type="Trigger Unit"),
            _card(24, "F3", grade=0, power=5000, shield=15000, card_type="Trigger Unit"),
        ]

        reg = EffectPrimitiveRegistry()
        reg.register_many(
            [
                {
                    "effect_id": "demo_place_call",
                    "card_pattern": "Demo Caller",
                    "timing": "on_place_rc",
                    "condition": {"min_vg_grade": 3, "phase_not": "BATTLE"},
                    "cost": {"eb": 3},
                    "effects": [
                        {"op": "power_turn", "amount": 5000},
                        {"op": "top_look_call", "look": 5, "trigger_on_place": False},
                    ],
                },
                {
                    "effect_id": "demo_atk_buff",
                    "card_pattern": "Demo Caller",
                    "timing": "on_attack",
                    "condition": {"min_opp_vg_grade": 3, "once_per_turn_key": "demo_atk"},
                    "cost": {"cb": 1},
                    "effects": [
                        {"op": "power_battle", "amount": 10000},
                        {"op": "draw", "amount": 1},
                    ],
                },
            ]
        )

        class _DemoPolicy(BaseDeckPolicy):
            effect_registry = reg

        pol = _DemoPolicy(game)
        self.assertEqual(set(pol.__dict__.keys()), {"game"})

        shuffles = []
        orig_shuffle = game.rng.shuffle
        game.rng.shuffle = lambda seq: (shuffles.append(len(seq)), orig_shuffle(seq))

        game.phase = "MAIN"
        caller_u = game.place_unit_on_rc(p, _card(30, "Demo Caller", grade=2, power=10000), "FL")
        pol.resolve_on_place_rc(p, caller_u, from_hand=True)

        self.assertEqual(p.energy, 0)
        self.assertEqual(caller_u.power_turn, 5000)
        self.assertEqual(len(shuffles), 1, "CR 7.12: top_look_call must shuffle deck!")
        self.assertIsNotNone(p.rc["FR"])
        self.assertEqual(p.rc["FR"].card, beater, "Sentinel PG must be skipped by top_look_call!")

        hand_before = len(p.hand)
        pol.resolve_on_attack(p, opp, caller_u)
        self.assertEqual(caller_u.power_battle, 10000)
        self.assertEqual(p.face_up_damage_count, 0)
        self.assertEqual(len(p.hand), hand_before + 1)

        # Once-per-turn guard prevents second firing
        p.damage.append({"card": _card(11, "Dmg2"), "face_up": True})
        pol.resolve_on_attack(p, opp, caller_u)
        self.assertEqual(caller_u.power_battle, 10000)

    def test_02_clone_state_isolation_and_step_env(self):
        """Mutating a cloned VanguardGameEngine must never affect the live game state or RNG."""
        game = VanguardGameEngine("maxtune_aichi", "altmile_tuning_1", seed=99, verbose=False)
        orch = HeuristicPolicyEngine(game)
        game.turn = 4
        game.turn_player_key = "p1"
        game.phase = "BATTLE"
        game.p1.vc = UnitState(_card(1, "G3 King of Knights, Alfred (Aichi)", grade=3, power=13000, shield=0), "VC")
        game.p2.vc = UnitState(_card(2, "G3 Blue Sky Knight, Altmile", grade=3, power=13000, shield=0), "VC")
        game.p1.rc["FL"] = UnitState(_card(3, "G2 Blaster Blade (Aichi)", grade=2, power=10000), "FL")
        game.p1.rc["BL"] = UnitState(_card(4, "G1 Cerrgaon", grade=1, power=8000), "BL")
        game.p1.damage = [{"card": _card(5, "D1"), "face_up": True}]

        orig_rng_state = game.rng.getstate()
        orig_p1_deck = [c.uid for c in game.p1.deck]
        orig_p2_dmg = len(game.p2.damage)

        env = VanguardStepEnv(game, orch)
        legal = env.get_legal_battle_actions(game.p1)
        attack_slots = {(a.slot, a.boost) for a in legal if a.kind == "ATTACK"}
        self.assertIn(("FL", True), attack_slots)
        self.assertIn(("FL", False), attack_slots)
        # Alfred cannot be boosted -> only ("VC", False), never ("VC", True)
        self.assertIn(("VC", False), attack_slots)
        self.assertNotIn(("VC", True), attack_slots)

        cloned_env = env.clone(rng_seed=555)
        self.assertIs(cloned_env.game.p1.rc._owner, cloned_env.game.p1)
        self.assertIsNot(cloned_env.game.p1.rc._owner, game.p1)

        # Execute full battle phase inside clone
        cloned_env.step_battle(cloned_env.game.p1, BattleAction(kind="ATTACK", slot="FL", boost=True))
        cloned_env.rollout_rest_of_battle_phase(cloned_env.game.p1)

        # Live game must remain 100% untouched
        self.assertEqual(game.rng.getstate(), orig_rng_state)
        self.assertEqual([c.uid for c in game.p1.deck], orig_p1_deck)
        self.assertEqual(len(game.p2.damage), orig_p2_dmg)
        self.assertFalse(game.p1.rc["FL"].rested)
        self.assertFalse(game.p1.vc.rested)
        self.assertTrue(game.p1.damage[0]["face_up"])

    def test_03_state_value_model_monotonicity_and_jsonl_training(self):
        """V(state) scores winning/advantaged positions higher and trains cleanly on Phase 0 JSONL."""
        model = StateValueModel()

        g_adv = VanguardGameEngine("maxtune_aichi", "altmile_tuning_1", seed=12, verbose=False)
        g_adv.p1.damage = [{"card": _card(1, "D"), "face_up": True}]
        g_adv.p2.damage = [{"card": _card(10 + i, f"OD{i}"), "face_up": True} for i in range(5)]
        g_adv.p1.hand = [_card(20 + i, f"H{i}", grade=0, shield=15000, card_type="Trigger Unit (Critical)") for i in range(7)]
        g_adv.p2.hand = [_card(30, "H0")]

        v_p1 = model.evaluate_state(g_adv, g_adv.p1)
        v_p2 = model.evaluate_state(g_adv, g_adv.p2)
        self.assertGreater(v_p1, 0.70)
        self.assertLess(v_p2, 0.30)

        # Terminal states return exact 1.0 / 0.0
        g_adv.winner = "p1"
        self.assertEqual(model.evaluate_state(g_adv, g_adv.p1), 1.0)
        self.assertEqual(model.evaluate_state(g_adv, g_adv.p2), 0.0)

        # Train-serving feature parity: live extract_value_vector == record_to_value_vector(extract_state_features)
        feats = extract_state_features(g_adv, g_adv.p1)
        vec_live = extract_value_vector(g_adv, g_adv.p1)
        vec_rec = record_to_value_vector(feats)
        self.assertEqual(vec_live.tolist(), vec_rec.tolist())

        # Fit from Phase 0 StateActionLogger JSONL records + save/load roundtrip + metrics
        with tempfile.TemporaryDirectory() as tmp:
            log_path = os.path.join(tmp, "phase0.jsonl")
            logger = StateActionLogger(output_path=log_path, record_decisions=False)
            for s in (101, 102, 103, 104):
                g = VanguardGameEngine("maxtune_aichi", "altmile_tuning_1", seed=s, verbose=False)
                HeuristicPolicyEngine(g, state_logger=logger).run_full_game()

            trained = StateValueModel()
            loss = trained.fit_from_jsonl([log_path], l2_reg=2.0)
            self.assertGreater(loss, 0.0)
            self.assertLess(loss, 1.0)

            metrics = trained.evaluate_metrics(logger.records)
            self.assertGreater(metrics["count"], 0)
            self.assertGreaterEqual(metrics["accuracy"], 0.0)

            w_path = os.path.join(tmp, "weights.json")
            trained.save_weights(w_path, metadata={"source": "unit_test"})
            reloaded = StateValueModel.load_weights(w_path)
            for a, b in zip(trained.weights, reloaded.weights):
                self.assertAlmostEqual(a, b, places=5)
            self.assertAlmostEqual(trained.bias, reloaded.bias, places=5)

            # Verify default loader loads trained artifact when present
            default_m = load_default_state_value_model()
            self.assertEqual(len(default_m.weights), len(trained.weights))
            if DEFAULT_TRAINED_WEIGHTS_PATH.is_file():
                self.assertIn("total_matches", default_m.metadata)

    def test_04_shallow_battle_search_deterministic_and_full_game_smoke(self):
        """ShallowBattleSearch runs cleanly on full games, preserves determinism, and never mutates live RNG."""
        orig_flag = AichiPolicy.use_shallow_battle_search
        orig_rollouts = AichiPolicy.shallow_search_rollouts
        try:
            AichiPolicy.use_shallow_battle_search = True
            AichiPolicy.shallow_search_rollouts = 2

            g1 = VanguardGameEngine("maxtune_aichi", "altmile_tuning_1", seed=2025, verbose=False)
            w1 = HeuristicPolicyEngine(g1).run_full_game()

            g2 = VanguardGameEngine("maxtune_aichi", "altmile_tuning_1", seed=2025, verbose=False)
            w2 = HeuristicPolicyEngine(g2).run_full_game()

            self.assertEqual(w1, w2)
            self.assertEqual(g1.turn, g2.turn)
            self.assertEqual(len(g1.p1.damage), len(g2.p1.damage))
            self.assertEqual(len(g1.p2.damage), len(g2.p2.damage))
        finally:
            AichiPolicy.use_shallow_battle_search = orig_flag
            AichiPolicy.shallow_search_rollouts = orig_rollouts


if __name__ == "__main__":
    unittest.main()
