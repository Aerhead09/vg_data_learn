"""
Phase 2 Verification Suite: Parameterized Policy (Theta), NSGA-II, and Surrogate GA
===================================================================================
Validates:
1. Phase 2A: PolicyParams roundtrips, bounds clamping, stateless policy.__dict__,
   per-player override wiring, and deterministic PolicyThetaTuner smoke run.
2. Phase 2B: Exact NSGA-II fast non-dominated sorting, crowding distance, Pareto front
   extraction, and GenericGAOptimizer(selection_mode='nsga2') determinism.
3. Phase 2C: Static deck feature extraction, DeckSurrogateModel training/warm-start/
   pre-screening, and end-to-end GenericGAOptimizer(selection_mode='nsga2', use_surrogate=True).
"""

import math
import random
import sys
import unittest
from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import config
from core.engine import VanguardGameEngine
from ga import (
    CoEvolvedChromosome,
    CoEvolvedDeckSpec,
    DeckSurrogateModel,
    EvaluationResult,
    GenericGAOptimizer,
    PolicyThetaTuner,
    compute_hypervolume_2d,
    extract_deck_static_features,
    extract_pareto_front,
    fast_non_dominated_sort,
    get_spec,
    rank_population_nsga2,
    serialize_pareto_front,
)
from heuristics.aichi import AichiPolicy
from heuristics.altmile import AltmilePolicy
from heuristics.base_policy import BaseDeckPolicy
from heuristics.policy_params import DEFAULT_POLICY_PARAMS, PARAM_SPECS, PolicyParams


@dataclass
class _DummyChrom:
    sig: str
    origin_label: str = "dummy"

    def signature(self):
        return self.sig

    def short_summary(self):
        return self.sig

    def to_main_deck(self):
        return {"Card": 50}


class TestPhase2GAAndParams(unittest.TestCase):
    def test_01_policy_params_roundtrip_clamping_and_stateless(self):
        p = DEFAULT_POLICY_PARAMS
        vec = p.to_vector()
        self.assertEqual(len(vec), len(PARAM_SPECS))
        self.assertEqual(PolicyParams.from_vector(vec), p)

        nvec = p.to_normalized_vector()
        reconstructed = PolicyParams.from_normalized_vector(nvec)
        for a, b in zip(p.to_vector(), reconstructed.to_vector()):
            self.assertAlmostEqual(a, b, places=6)

        clamped = PolicyParams.from_dict({"guard_aggression": 99.0, "pg_paid_cost": -5.0})
        self.assertEqual(clamped.guard_aggression, 1.0)
        self.assertEqual(clamped.pg_paid_cost, 1.2)

        game = VanguardGameEngine("maxtune_aichi", "altmile_tuning_1", seed=42, verbose=False)
        for cls in (BaseDeckPolicy, AichiPolicy, AltmilePolicy):
            pol = cls(game)
            self.assertEqual(set(pol.__dict__.keys()), {"game"})
            self.assertEqual(pol.get_policy_params(game.p1), DEFAULT_POLICY_PARAMS)

        # Per-player override takes precedence without mutating policy.__dict__
        game.p1.policy_params = {"guard_aggression": 0.90, "pg_paid_cost": 1.60}
        pol = AichiPolicy(game)
        eff = pol.get_policy_params(game.p1)
        self.assertAlmostEqual(eff.guard_aggression, 0.90)
        self.assertAlmostEqual(eff.pg_paid_cost, 1.60)
        self.assertEqual(set(pol.__dict__.keys()), {"game"})

    def test_02_policy_theta_tuner_deterministic_smoke(self):
        tuner_a = PolicyThetaTuner(
            deck_profile_key="altmile_tuning_1",
            opponents=("varga_tensei",),
            matches_per_opp=4,
            iterations=2,
            pop_size=4,
            seed=101,
            workers=1,
        )
        base_a, best_a = tuner_a.optimize()

        tuner_b = PolicyThetaTuner(
            deck_profile_key="altmile_tuning_1",
            opponents=("varga_tensei",),
            matches_per_opp=4,
            iterations=2,
            pop_size=4,
            seed=101,
            workers=1,
        )
        base_b, best_b = tuner_b.optimize()

        self.assertEqual(base_a.fitness, base_b.fitness)
        self.assertEqual(best_a.fitness, best_b.fitness)
        self.assertEqual(best_a.params, best_b.params)
        self.assertEqual(len(tuner_a.history), 2)

    def test_03_nsga2_sorting_crowding_and_pareto_front(self):
        # Front 0: A(0.70, 0.40), B(0.60, 0.50), C(0.50, 0.60)
        # Front 1: D(0.55, 0.45) dominated by B(0.60, 0.50)
        # Front 2: E(0.45, 0.35) dominated by all above
        res = [
            EvaluationResult(chromosome=_DummyChrom("A"), mean_wr=0.70, min_wr=0.40, fitness=0.64),
            EvaluationResult(chromosome=_DummyChrom("B"), mean_wr=0.60, min_wr=0.50, fitness=0.58),
            EvaluationResult(chromosome=_DummyChrom("C"), mean_wr=0.50, min_wr=0.60, fitness=0.52),
            EvaluationResult(chromosome=_DummyChrom("D"), mean_wr=0.55, min_wr=0.45, fitness=0.53),
            EvaluationResult(chromosome=_DummyChrom("E"), mean_wr=0.45, min_wr=0.35, fitness=0.43),
        ]
        fronts = fast_non_dominated_sort(res)
        self.assertEqual(set(fronts[0]), {0, 1, 2})
        self.assertEqual(set(fronts[1]), {3})
        self.assertEqual(set(fronts[2]), {4})

        ranked = rank_population_nsga2(res)
        by_sig = {r.chromosome.sig: r for r in ranked}
        self.assertEqual(by_sig["A"].pareto_rank, 0)
        self.assertEqual(by_sig["B"].pareto_rank, 0)
        self.assertEqual(by_sig["C"].pareto_rank, 0)
        self.assertEqual(by_sig["D"].pareto_rank, 1)
        self.assertEqual(by_sig["E"].pareto_rank, 2)
        self.assertTrue(math.isinf(by_sig["A"].crowding_distance))
        self.assertTrue(math.isinf(by_sig["C"].crowding_distance))
        self.assertGreater(by_sig["B"].crowding_distance, 0.0)

        pf = extract_pareto_front(res)
        self.assertEqual([r.chromosome.sig for r in pf], ["A", "B", "C"])
        ser = serialize_pareto_front(pf)
        self.assertEqual(len(ser), 3)
        self.assertIsNone(ser[0]["crowding_distance"])

    def test_04_surrogate_model_features_warm_start_and_prescreen(self):
        spec = get_spec("altmile")
        db = config.load_card_database()
        rng = random.Random(77)

        seeds = spec.load_warm_start_seeds()
        pop = spec.initialize_population(pop_size=16, seeds=seeds, rng=rng)

        feat = extract_deck_static_features(pop[0].to_main_deck(), db["cards"], spec.flex_card_names)
        self.assertEqual(len(feat), 16 + len(spec.flex_card_names))

        surrogate = DeckSurrogateModel(
            cards_db=db["cards"],
            flex_card_names=spec.flex_card_names,
            min_samples=8,
            seed=77,
        )

        # Warm-start from existing report archive if available
        hist_file = config.REPORTS_DIR / "altmile_ga_diverse_v3_history.json"
        if hist_file.is_file():
            loaded = surrogate.warm_start_from_history([hist_file])
            self.assertGreater(loaded, 0)

        # Also add synthetic samples so model is guaranteed ready even without archives
        for i, c in enumerate(pop[:10]):
            surrogate.add_main_deck_sample(c.to_main_deck(), 0.40 + 0.02 * i)
        self.assertTrue(surrogate.fit())
        self.assertTrue(surrogate.is_ready)

        preds = surrogate.predict_chromosomes(pop)
        self.assertEqual(len(preds), len(pop))
        self.assertTrue(all(math.isfinite(v) for v in preds))

        screened_a = surrogate.prescreen_candidates(pop, target_count=6, rng=random.Random(99), explore_ratio=0.25)
        screened_b = surrogate.prescreen_candidates(pop, target_count=6, rng=random.Random(99), explore_ratio=0.25)
        self.assertEqual(len(screened_a), 6)
        self.assertEqual([c.signature() for c in screened_a], [c.signature() for c in screened_b])

    def test_05_generic_ga_nsga2_and_surrogate_end_to_end_deterministic(self):
        spec = get_spec("altmile")
        kwargs = dict(
            spec=spec,
            pop_size=6,
            generations=2,
            elitism_count=2,
            stage1_matches=2,
            stage2_matches=2,
            top_k=2,
            opponents=("varga_tensei", "rezael_veritas"),
            seed=2026,
            workers=1,
            rotate_seeds_per_gen=True,
            selection_mode="nsga2",
            use_surrogate=True,
            surrogate_pool_factor=2,
            surrogate_explore_ratio=0.30,
        )
        opt_a = GenericGAOptimizer(**kwargs)
        champ_a = opt_a.run()

        opt_b = GenericGAOptimizer(**kwargs)
        champ_b = opt_b.run()

        self.assertEqual(champ_a.chromosome.signature(), champ_b.chromosome.signature())
        self.assertEqual(champ_a.fitness, champ_b.fitness)
        self.assertGreaterEqual(len(opt_a.pareto_front), 1)
        self.assertEqual(
            [r.chromosome.signature() for r in opt_a.pareto_front],
            [r.chromosome.signature() for r in opt_b.pareto_front],
        )
        ok, errs = spec.validate_legality(champ_a.chromosome)
        self.assertTrue(ok, f"Champion invalid: {errs}")

    def test_06_nsga2_hypervolume_and_holdout_pareto_front(self):
        # Exact 2D hypervolume: 0.70*0.40 + 0.60*0.10 + 0.50*0.10 = 0.28 + 0.06 + 0.05 = 0.39
        front_pts = [
            EvaluationResult(chromosome=_DummyChrom("A"), mean_wr=0.70, min_wr=0.40, fitness=0.64),
            EvaluationResult(chromosome=_DummyChrom("B"), mean_wr=0.60, min_wr=0.50, fitness=0.58),
            EvaluationResult(chromosome=_DummyChrom("C"), mean_wr=0.50, min_wr=0.60, fitness=0.52),
        ]
        hv_clean = compute_hypervolume_2d(front_pts)
        self.assertAlmostEqual(hv_clean, 0.39, places=6)

        # Adding dominated point D(0.55, 0.45) must not change hypervolume
        with_dom = front_pts + [
            EvaluationResult(chromosome=_DummyChrom("D"), mean_wr=0.55, min_wr=0.45, fitness=0.53)
        ]
        self.assertAlmostEqual(compute_hypervolume_2d(with_dom), 0.39, places=6)

        # Holdout Pareto front & hypervolume recorded during NSGA-II run
        spec = get_spec("altmile")
        opt = GenericGAOptimizer(
            spec=spec,
            pop_size=6,
            generations=2,
            elitism_count=2,
            stage1_matches=2,
            stage2_matches=2,
            top_k=3,
            opponents=("varga_tensei", "rezael_veritas"),
            seed=303,
            workers=1,
            selection_mode="nsga2",
            holdout_matches=4,
            holdout_top_k=3,
        )
        champ = opt.run()
        self.assertIsNotNone(opt.holdout_summary)
        self.assertIn("pareto_hypervolume", opt.history[-1])
        self.assertGreaterEqual(opt.history[-1]["pareto_hypervolume"], 0.0)
        self.assertGreaterEqual(len(opt.holdout_pareto_front), 1)
        self.assertIn("holdout_hypervolume", opt.holdout_summary)
        self.assertIn("holdout_pareto_front", opt.holdout_summary)
        self.assertIsNotNone(champ)

    def test_07_joint_coevolution_nsga2_surrogate_deterministic(self):
        spec = get_spec("altmile")
        hist_file = config.REPORTS_DIR / "altmile_ga_diverse_v3_history.json"
        hist_paths = [str(hist_file)] if hist_file.is_file() else None

        kwargs = dict(
            spec=spec,
            pop_size=6,
            generations=2,
            elitism_count=2,
            stage1_matches=2,
            stage2_matches=2,
            top_k=2,
            opponents=("varga_tensei", "rezael_veritas"),
            seed=404,
            workers=1,
            selection_mode="nsga2",
            use_surrogate=True,
            surrogate_pool_factor=2,
            surrogate_history_paths=hist_paths,
            co_evolve_policy=True,
            theta_sigma=0.14,
            holdout_matches=4,
            holdout_top_k=2,
        )
        opt_a = GenericGAOptimizer(**kwargs)
        champ_a = opt_a.run()

        opt_b = GenericGAOptimizer(**kwargs)
        champ_b = opt_b.run()

        self.assertIsInstance(champ_a.chromosome, CoEvolvedChromosome)
        self.assertIsInstance(opt_a.spec, CoEvolvedDeckSpec)
        self.assertEqual(champ_a.chromosome.signature(), champ_b.chromosome.signature())
        self.assertEqual(champ_a.fitness, champ_b.fitness)

        prof = opt_a.spec.to_profile_dict(champ_a.chromosome, name="CoEv Test")
        self.assertIn("policy_params", prof)
        self.assertEqual(len(prof["policy_params"]), len(PARAM_SPECS))

        ok, errs = opt_a.spec.validate_legality(champ_a.chromosome)
        self.assertTrue(ok, f"Co-evolved champion invalid: {errs}")


if __name__ == "__main__":
    unittest.main()
