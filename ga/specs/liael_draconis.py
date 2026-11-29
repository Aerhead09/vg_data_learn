"""
Liael=Draconis Deck Spec Adapter (`DraconisDeckSpec`)
=====================================================
Plugs Fated One of Sacred Time, Liael=Draconis (full trigger + sentinel + flex
gene evolution) into the deck-agnostic `GenericGAOptimizer`.
"""

import json
import random
from typing import Any, Dict, List, Optional, Sequence, Tuple

import config
from ga.base import BaseDeckSpec
from ga.specs.draconis.chromosome import (
    DraconisChromosome,
    chromosome_distance,
    load_unique_draconis_seeds,
    population_diversity,
    validate_legality,
)
from ga.specs.draconis.gene_space import (
    FLEX_CARD_NAMES,
    FULL_META_OPPONENTS,
    TRAINING_META_OPPONENTS,
)
from ga.specs.draconis.operators import (
    crossover,
    initialize_population,
    mutate,
    random_chromosome,
)


class DraconisDeckSpec(BaseDeckSpec):
    name = "liael_draconis"
    display_name = "Liael=Draconis"
    archetype = "liael_draconis"
    candidate_profile_key = "liael_draconis_ga_candidate"
    default_profile_key = "liael_draconis_ga_champion"
    default_history_filename = "draconis_ga_evolution_history.json"
    default_opponents = TRAINING_META_OPPONENTS
    full_meta_opponents = FULL_META_OPPONENTS
    flex_card_names = FLEX_CARD_NAMES

    default_stage1_matches = 60
    default_stage2_matches = 180
    default_patience = 5
    default_max_seed_ratio = 0.30
    default_immigrant_rate = 0.15
    default_rotate_seeds = True
    seed_rotation_step = 100_000
    sync_metadata_on_save = True

    def load_warm_start_seeds(
        self, max_copy_overrides: Optional[Dict[str, int]] = None
    ) -> List[DraconisChromosome]:
        path = config.DECKS_DIR / "liael_draconis.json"
        if not path.exists():
            return []
        with open(path, "r", encoding="utf-8") as f:
            profiles = json.load(f)
        return load_unique_draconis_seeds(profiles)

    def initialize_population(
        self,
        pop_size: int,
        seeds: Sequence[DraconisChromosome],
        rng: random.Random,
        max_copy_overrides: Optional[Dict[str, int]] = None,
        max_seed_ratio: float = 0.30,
        min_seed_distance: int = 4,
    ) -> List[DraconisChromosome]:
        return initialize_population(
            pop_size=pop_size,
            seeds=seeds,
            rng=rng,
            max_seed_ratio=max_seed_ratio,
            min_seed_distance=min_seed_distance,
        )

    def random_chromosome(
        self,
        rng: random.Random,
        origin_label: str = "random",
        max_copy_overrides: Optional[Dict[str, int]] = None,
        uniform_explore: bool = False,
    ) -> DraconisChromosome:
        return random_chromosome(
            rng=rng,
            origin_label=origin_label,
            uniform_explore=uniform_explore,
        )

    def crossover(
        self,
        parent_a: DraconisChromosome,
        parent_b: DraconisChromosome,
        rng: random.Random,
        origin_label: str = "cx",
        max_copy_overrides: Optional[Dict[str, int]] = None,
    ) -> DraconisChromosome:
        return crossover(
            pa=parent_a,
            pb=parent_b,
            rng=rng,
            origin_label=origin_label,
        )

    def mutate(
        self,
        chrom: DraconisChromosome,
        rng: random.Random,
        mutation_rate: float = 0.30,
        origin_label: str = "mut",
        max_copy_overrides: Optional[Dict[str, int]] = None,
    ) -> DraconisChromosome:
        return mutate(
            parent=chrom,
            rng=rng,
            mutation_rate=mutation_rate,
            origin_label=origin_label,
        )

    def distance(self, a: DraconisChromosome, b: DraconisChromosome) -> int:
        return chromosome_distance(a, b)

    def population_diversity(self, population: Sequence[DraconisChromosome]) -> float:
        _, avg_dist = population_diversity(population)
        return float(avg_dist)

    def validate_legality(
        self,
        chrom: DraconisChromosome,
        max_copy_overrides: Optional[Dict[str, int]] = None,
    ) -> Tuple[bool, List[str]]:
        return validate_legality(chrom)

    def to_profile_dict(
        self,
        chrom: DraconisChromosome,
        name: str,
        deck_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        return chrom.to_deck_profile(name=name, deck_id=deck_id or "GA-DRACONIS")
