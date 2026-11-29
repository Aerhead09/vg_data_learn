"""
Liael=Draconis Genetic Algorithm Verification Suite
===================================================
Verifies CR 4.59 legality (exact 50 main deck, 16 triggers, 4 heals, Crit <= 8,
1 OT, Sentinels <= 4, Regalis <= 1, Ace <= 1, max 4 per card including Ride Deck),
warm-start seed extraction, crossover/mutation/repair, and 2-gen smoke evolution.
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
from core.engine import VanguardGameEngine
from ga import DraconisDeckSpec, GenericGAOptimizer
from ga.specs.draconis import (
    crossover,
    initialize_population,
    load_unique_draconis_seeds,
    mutate,
    random_chromosome,
    validate_legality,
)


class TestDraconisGA(unittest.TestCase):

    def test_01_warm_start_seeds_load_cleanly(self):
        with open(config.DECKS_DIR / "liael_draconis.json", "r", encoding="utf-8") as f:
            profiles = json.load(f)
        seeds = load_unique_draconis_seeds(profiles)
        self.assertGreaterEqual(len(seeds), 3)
        for sd in seeds:
            ok, errs = validate_legality(sd)
            self.assertTrue(ok, f"Seed '{sd.origin_label}' failed legality: {errs}")
            self.assertEqual(sum(sd.to_main_deck().values()), 50)

    def test_02_random_crossover_mutation_legality_stress(self):
        rng = random.Random(42)
        db = config.load_card_database()
        pop = [random_chromosome(rng, uniform_explore=(i % 2 == 0)) for i in range(40)]
        for ch in pop:
            ok, errs = validate_legality(ch)
            self.assertTrue(ok, f"Random chrom invalid: {errs}")
            self.assertLessEqual(ch.crit_blade + ch.crit_epona, 8)
            self.assertEqual(ch.invig_heal + ch.vanilla_heal, 4)
            self.assertLessEqual(ch.total_sentinels, 4)
            for cname in ch.to_main_deck():
                self.assertIn(cname, db["cards"], f"Missing card ref: {cname}")

        for _ in range(40):
            pa, pb = rng.sample(pop, 2)
            child = mutate(crossover(pa, pb, rng), rng, mutation_rate=0.60)
            ok, errs = validate_legality(child)
            self.assertTrue(ok, f"Offspring invalid: {errs}")

        # Engine instantiation check on a random candidate
        db["deck_profiles"]["liael_draconis_ga_candidate"] = pop[0].to_deck_profile()
        eng = VanguardGameEngine("liael_draconis_ga_candidate", "rezael_veritas", seed=7, db=db)
        self.assertEqual(len(eng.p1.deck), 50)
        self.assertEqual(len(eng.p1.ride_deck), 3)

    def test_03_max_seed_ratio_enforced(self):
        rng = random.Random(101)
        with open(config.DECKS_DIR / "liael_draconis.json", "r", encoding="utf-8") as f:
            profiles = json.load(f)
        seeds = load_unique_draconis_seeds(profiles)
        pop = initialize_population(20, seeds, rng, max_seed_ratio=0.30, min_seed_distance=4)
        self.assertEqual(len(pop), 20)
        seed_cnt = sum(1 for c in pop if c.origin_label.startswith("seed:"))
        self.assertLessEqual(seed_cnt, 6)

    def test_04_two_gen_smoke_evolution(self):
        opt = GenericGAOptimizer(
            spec=DraconisDeckSpec(),
            pop_size=6,
            generations=2,
            elitism_count=2,
            stage1_matches=4,
            stage2_matches=4,
            top_k=2,
            opponents=("altmile_tuning_1", "rezael_veritas"),
            seed=42,
            workers=1,
            rotate_seeds_per_gen=True,
        )
        best = opt.run()
        ok, errs = validate_legality(best.chromosome)
        self.assertTrue(ok, f"Smoke champion invalid: {errs}")
        self.assertEqual(len(opt.history), 2)
        self.assertGreaterEqual(best.total_matches, 16)


if __name__ == "__main__":
    unittest.main()
