"""
Automated Validation Suite for the Altmile Genetic Algorithm (`ga/`) Package
============================================================================
Verifies:
1. Extraction and deduplication of the 8 unique Altmile seeds from `data/decks/altmile.json`.
2. Strict CR 4.59 deck legality across 200 random chromosomes, 200 crossovers, and 200 mutations.
3. In-memory database caching and deterministic CRN evaluation in `VanguardGameEngine` / `TwoStageGAEvaluator`.
4. End-to-end multi-generation smoke execution of `AltmileGAOptimizer` without modifying `altmile.json`.
"""

import json
import random
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import config
from ga import (
    AltmileChromosome,
    AltmileGAOptimizer,
    DEFAULT_META_OPPONENTS,
    FULL_META_OPPONENTS,
    TwoStageGAEvaluator,
    chromosome_distance,
    crossover,
    initialize_population,
    load_unique_altmile_seeds,
    mutate,
    population_diversity,
    random_chromosome,
    repair_chromosome,
    select_diverse_seeds,
)


class TestGAAltmile(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.db = config.load_card_database()
        with open(config.DECKS_DIR / "altmile.json", "r", encoding="utf-8") as f:
            cls.raw_altmile_profiles = json.load(f)

    def test_gate1_seed_extraction_and_deduplication(self):
        """Gate 1: All profiles in altmile.json deduplicate cleanly into legal chromosomes."""
        seeds = load_unique_altmile_seeds(self.raw_altmile_profiles)
        self.assertGreaterEqual(
            len(seeds), 8, f"Expected at least 8 unique seeds from altmile.json, got {len(seeds)}"
        )

        cards_db = self.db["cards"]
        for seed_chrom in seeds:
            ok, errors = seed_chrom.validate_legality()
            self.assertTrue(ok, f"Seed {seed_chrom.origin_label} failed legality: {errors}")
            for card_name in seed_chrom.to_main_deck():
                self.assertIn(card_name, cards_db, f"Card '{card_name}' missing from card database")

    def test_gate2_operators_preserve_cr459_legality(self):
        """Gate 2: 200 random, 200 crossover, and 200 mutated chromosomes all pass CR 4.59 legality."""
        rng = random.Random(2026)
        random_pool = []

        for i in range(200):
            c = random_chromosome(rng, origin_label=f"rand_{i}")
            ok, errors = c.validate_legality()
            self.assertTrue(ok, f"Random chromosome #{i} illegal: {errors}")
            random_pool.append(c)

        for i in range(200):
            pa, pb = rng.sample(random_pool, 2)
            child = crossover(pa, pb, rng)
            ok, errors = child.validate_legality()
            self.assertTrue(ok, f"Crossover child #{i} illegal: {errors}")

            mut = mutate(child, rng, mutation_rate=0.50)
            ok_m, errors_m = mut.validate_legality()
            self.assertTrue(ok_m, f"Mutated chromosome #{i} illegal: {errors_m}")

    def test_gate3_default_meta_opponents_exist(self):
        """Gate 3: All 7 default meta opponents exist in the modular deck database."""
        expected = {
            "rezael_veritas",
            "varga_tensei",
            "zerith_mirazh",
            "liciafell_1zqj8c",
            "seraph_snow_wet16",
            "chronojet_1bmmf2",
            "lubna_santhi_2f596g",
        }
        self.assertEqual(set(DEFAULT_META_OPPONENTS), expected)
        for opp_key in DEFAULT_META_OPPONENTS:
            self.assertIn(opp_key, self.db["deck_profiles"], f"Opponent '{opp_key}' missing from DB")

    def test_gate4_in_memory_crn_determinism_and_caching(self):
        """Gate 4: TwoStageGAEvaluator produces identical results across runs with identical seeds."""
        rng = random.Random(99)
        seeds = load_unique_altmile_seeds(self.raw_altmile_profiles)
        pop = initialize_population(pop_size=4, seeds=seeds[:2], rng=rng)

        eval1 = TwoStageGAEvaluator(
            opponents=("rezael_veritas", "zerith_mirazh"),
            stage1_matches=4,
            stage2_matches=4,
            top_k=2,
            min_wr_weight=0.20,
            workers=1,
        )
        res1 = eval1.evaluate_population(pop, seed_base=100)

        eval2 = TwoStageGAEvaluator(
            opponents=("rezael_veritas", "zerith_mirazh"),
            stage1_matches=4,
            stage2_matches=4,
            top_k=2,
            min_wr_weight=0.20,
            workers=1,
        )
        res2 = eval2.evaluate_population(pop, seed_base=100)

        self.assertEqual(len(res1), 4)
        for r1, r2 in zip(res1, res2):
            self.assertEqual(r1.chromosome.signature(), r2.chromosome.signature())
            self.assertAlmostEqual(r1.fitness, r2.fitness, places=6)
            self.assertEqual(r1.total_matches, r2.total_matches)

        # Top-2 must have reached Stage 2 (total_matches = (4+4)*2 = 16)
        self.assertEqual(res1[0].stage_reached, 2)
        self.assertEqual(res1[0].total_matches, 16)
        # Bottom-2 stayed in Stage 1 (total_matches = 4*2 = 8)
        self.assertEqual(res1[2].stage_reached, 1)
        self.assertEqual(res1[2].total_matches, 8)

    def test_gate5_mini_optimizer_smoke_run(self):
        """Gate 5: End-to-end 2-generation smoke run completes and leaves altmile.json untouched."""
        before_text = (config.DECKS_DIR / "altmile.json").read_text(encoding="utf-8")

        optimizer = AltmileGAOptimizer(
            pop_size=4,
            generations=2,
            elitism_count=1,
            stage1_matches=2,
            stage2_matches=2,
            top_k=2,
            opponents=("varga_tensei", "liciafell_1zqj8c"),
            seed=42,
            workers=1,
        )
        champion = optimizer.run()
        ok, errors = champion.chromosome.validate_legality()
        self.assertTrue(ok, f"Champion failed legality: {errors}")
        self.assertEqual(len(optimizer.history), 2)

        after_text = (config.DECKS_DIR / "altmile.json").read_text(encoding="utf-8")
        self.assertEqual(before_text, after_text, "In-memory GA run must not mutate altmile.json!")

    def test_gate6_patience_early_stopping_and_hypermutation(self):
        """Gate 6: Optimizer triggers hypermutation at half-patience and stops early at patience limit."""
        optimizer = AltmileGAOptimizer(
            pop_size=4,
            generations=10,
            elitism_count=2,
            stage1_matches=2,
            stage2_matches=0,
            top_k=1,
            opponents=("varga_tensei",),
            seed=42,
            workers=1,
            patience=2,
            min_delta=1.0,  # Impossible delta (>100% WR) guarantees stagnation after Gen 1
            mutation_rate=0.30,
            hypermutation_rate=0.60,
        )
        champion = optimizer.run()
        self.assertIsNotNone(champion)
        self.assertTrue(optimizer.stopped_early)
        # Gen 1 sets baseline (stagnant=0), Gen 2 stagnates (stagnant=1 -> hypermutation), Gen 3 stagnates (stagnant=2 -> early stop)
        self.assertEqual(len(optimizer.history), 3)
        self.assertEqual(optimizer.history[0]["stagnant_gens"], 0)
        self.assertFalse(optimizer.history[0]["hypermutation_active"])
        self.assertEqual(optimizer.history[1]["stagnant_gens"], 1)
        self.assertTrue(optimizer.history[1]["hypermutation_active"])
        self.assertAlmostEqual(optimizer.history[1]["effective_mutation_rate"], 0.60)
        self.assertEqual(optimizer.history[2]["stagnant_gens"], 2)

    def test_gate7_max_copy_overrides_enforced(self):
        """Gate 7: Custom stock caps (Nebula <= 2, Zero <= 2) hold across seeds and evolution."""
        caps = {
            "G3 Nebula Knight Order (Path)": 2,
            "G2 Knight of Starry Skies, Zero (Gallatin)": 2,
        }
        rng = random.Random(77)
        seeds = load_unique_altmile_seeds(self.raw_altmile_profiles, max_copy_overrides=caps)
        pop = initialize_population(pop_size=12, seeds=seeds, rng=rng, max_copy_overrides=caps)
        for idx, chrom in enumerate(pop):
            ok, errs = chrom.validate_legality(max_copy_overrides=caps)
            self.assertTrue(ok, f"Init #{idx} illegal under caps: {errs}")
            for k, cap in caps.items():
                self.assertLessEqual(chrom.flex_counts[k], cap)

        for i in range(50):
            pa, pb = rng.sample(pop, 2)
            child = crossover(pa, pb, rng, max_copy_overrides=caps)
            mut = mutate(child, rng, mutation_rate=0.50, max_copy_overrides=caps)
            for tag, c in (("child", child), ("mut", mut)):
                ok, errs = c.validate_legality(max_copy_overrides=caps)
                self.assertTrue(ok, f"{tag} #{i} illegal under caps: {errs}")
                for k, cap in caps.items():
                    self.assertLessEqual(c.flex_counts[k], cap)

    def test_gate8_heterogeneity_and_anti_overfit(self):
        """Gate 8: Diverse seed selection, stratified Gen-0 heterogeneity, rotating seeds & holdout validation."""
        # 1. All 11 FULL_META_OPPONENTS exist in DB
        self.assertEqual(len(FULL_META_OPPONENTS), 11)
        for opp_key in FULL_META_OPPONENTS:
            self.assertIn(opp_key, self.db["deck_profiles"], f"Full-meta opp '{opp_key}' missing from DB")

        # 2. select_diverse_seeds enforces minimum L1 spacing and max_count
        seeds = load_unique_altmile_seeds(self.raw_altmile_profiles)
        diverse = select_diverse_seeds(seeds, max_count=6, min_distance=4)
        self.assertLessEqual(len(diverse), 6)
        self.assertGreaterEqual(len(diverse), 2)
        for i in range(len(diverse)):
            for j in range(i + 1, len(diverse)):
                self.assertGreaterEqual(chromosome_distance(diverse[i], diverse[j]), 4)

        # 3. Heterogeneous Gen-0 covers all 3 OverTriggers, >= 2 Regalis options, and strong mean L1 diversity
        rng = random.Random(123)
        pop = initialize_population(
            pop_size=24, seeds=seeds, rng=rng, max_seed_ratio=0.40, min_seed_distance=4
        )
        self.assertEqual(len(pop), 24)
        for c in pop:
            ok, errs = c.validate_legality()
            self.assertTrue(ok, f"Heterogeneous Gen-0 candidate illegal: {errs}")
        ots = {c.overtrigger for c in pop}
        regs = {c.regalis_piece for c in pop}
        div = population_diversity(pop)
        self.assertEqual(len(ots), 3, f"Expected all 3 OverTriggers in Gen 0, got {ots}")
        self.assertGreaterEqual(len(regs), 2, f"Expected >=2 Regalis choices in Gen 0, got {regs}")
        self.assertGreaterEqual(div, 10.0, f"Expected high Gen-0 mean L1 diversity >= 10, got {div:.2f}")

        # 4. Rotating seeds + out-of-sample holdout validation end-to-end smoke
        optimizer = AltmileGAOptimizer(
            pop_size=6,
            generations=2,
            elitism_count=2,
            stage1_matches=2,
            stage2_matches=2,
            top_k=2,
            opponents=("varga_tensei", "liciafell_1zqj8c"),
            seed=42,
            workers=1,
            rotate_seeds_per_gen=True,
            min_elite_distance=4,
            immigrant_rate=0.17,
            holdout_matches=2,
            holdout_top_k=2,
        )
        champ = optimizer.run()
        ok, errs = champ.chromosome.validate_legality()
        self.assertTrue(ok, f"Holdout champion illegal: {errs}")
        self.assertIsNotNone(optimizer.holdout_summary)
        self.assertEqual(len(optimizer.holdout_results), 2)
        self.assertNotEqual(optimizer.history[0]["gen_seed"], optimizer.history[1]["gen_seed"])
        self.assertIn("pop_diversity", optimizer.history[0])


if __name__ == "__main__":
    unittest.main()
