"""
Deck-Agnostic Genetic Algorithm Framework Validation Suite
==========================================================
Verifies:
1. Built-in target registry (`altmile`, `liael_draconis`) via `get_spec` / `list_specs`.
2. Creating a brand-new declarative `FlexDeckSpec` from scratch (no custom chromosome
   or operator code required) preserves strict 50-card CR 4.59 legality across random
   init, crossover, mutation, and `--max-copies` caps.
3. End-to-end 2-generation smoke run of `GenericGAOptimizer` using a custom `FlexDeckSpec`.
"""

import random
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ga import (
    DEFAULT_META_OPPONENTS,
    FIXED_MAIN_DECK_CORE,
    FLEX_GENE_SPECS,
    FlexDeckSpec,
    GeneSpec,
    GenericGAOptimizer,
    OVERTRIGGER_CHOICES,
    REGALIS_PIECE_CHOICES,
    get_spec,
    list_specs,
)
from ga.gene_space import G_DECK_CARDS, RIDE_DECK_CARDS, STARTER_CARD


def _build_sample_flex_spec() -> FlexDeckSpec:
    """Builds a declarative FlexDeckSpec using existing Altmile cards to prove zero-boilerplate GA setup."""
    genes = tuple(
        GeneSpec(
            card_name=g.card_name,
            min_copies=g.min_copies,
            max_copies=g.max_copies,
            grade=g.grade,
            role=g.role,
            ride_deck_copies=g.ride_deck_copies,
            prior_weight=g.prior_weight,
        )
        for g in FLEX_GENE_SPECS
    )
    return FlexDeckSpec(
        name="custom_flex_demo",
        display_name="Custom Flex Demo",
        archetype="altmile",
        starter=STARTER_CARD,
        ride_deck=RIDE_DECK_CARDS,
        g_deck=G_DECK_CARDS,
        fixed_core=FIXED_MAIN_DECK_CORE,
        overtrigger_choices=OVERTRIGGER_CHOICES,
        regalis_choices=REGALIS_PIECE_CHOICES,
        flex_genes=genes,
        default_opponents=("varga_tensei", "liciafell_1zqj8c"),
        full_meta_opponents=DEFAULT_META_OPPONENTS,
        min_grade_floors={1: 6, 2: 6},
    )


class TestGenericGAFramework(unittest.TestCase):

    def test_01_registry_exposes_builtin_specs(self):
        targets = list_specs()
        self.assertIn("altmile", targets)
        self.assertIn("liael_draconis", targets)
        self.assertEqual(get_spec("altmile").archetype, "altmile")
        self.assertEqual(get_spec("liael_draconis").archetype, "liael_draconis")
        with self.assertRaises(KeyError):
            get_spec("non_existent_deck_spec")

    def test_02_custom_flex_spec_operators_and_caps(self):
        spec = _build_sample_flex_spec()
        rng = random.Random(2026)
        caps = {"G3 Nebula Knight Order (Path)": 2}

        seeds = spec.load_warm_start_seeds(max_copy_overrides=caps)
        self.assertGreaterEqual(len(seeds), 1)

        pop = spec.initialize_population(
            pop_size=10, seeds=seeds, rng=rng, max_copy_overrides=caps
        )
        self.assertEqual(len(pop), 10)
        for chrom in pop:
            ok, errs = spec.validate_legality(chrom, max_copy_overrides=caps)
            self.assertTrue(ok, f"Init candidate invalid: {errs}")
            self.assertLessEqual(chrom.flex_counts["G3 Nebula Knight Order (Path)"], 2)

        for _ in range(30):
            pa, pb = rng.sample(pop, 2)
            child = spec.crossover(pa, pb, rng, max_copy_overrides=caps)
            mut = spec.mutate(child, rng, mutation_rate=0.50, max_copy_overrides=caps)
            for c in (child, mut):
                ok, errs = spec.validate_legality(c, max_copy_overrides=caps)
                self.assertTrue(ok, f"Offspring invalid: {errs}")
                self.assertLessEqual(c.flex_counts["G3 Nebula Knight Order (Path)"], 2)

    def test_03_generic_optimizer_smoke_with_custom_flex_spec(self):
        spec = _build_sample_flex_spec()
        opt = GenericGAOptimizer(
            spec=spec,
            pop_size=4,
            generations=2,
            elitism_count=1,
            stage1_matches=2,
            stage2_matches=2,
            top_k=2,
            opponents=("varga_tensei",),
            seed=42,
            workers=1,
            rotate_seeds_per_gen=True,
        )
        champ = opt.run()
        ok, errs = spec.validate_legality(champ.chromosome)
        self.assertTrue(ok, f"Champion invalid: {errs}")
        self.assertEqual(len(opt.history), 2)
        self.assertEqual(champ.stage_reached, 2)


if __name__ == "__main__":
    unittest.main()
