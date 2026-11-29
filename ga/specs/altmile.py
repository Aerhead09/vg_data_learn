"""
Altmile Deck Spec Adapter (`AltmileDeckSpec`)
=============================================
Plugs Blue Sky Knight, Altmile into the deck-agnostic `GenericGAOptimizer`
while preserving full compatibility with `ga/gene_space.py`, `ga/chromosome.py`,
and `ga/operators.py`.
"""

import json
import random
from typing import Any, Dict, List, Optional, Sequence, Tuple

import config
from ga.base import BaseDeckSpec
from ga.chromosome import (
    AltmileChromosome,
    chromosome_distance,
    load_unique_altmile_seeds,
    population_diversity,
)
from ga.gene_space import (
    DEFAULT_META_OPPONENTS,
    FLEX_CARD_NAMES,
    FULL_META_OPPONENTS,
)
from ga.operators import (
    crossover,
    initialize_population,
    mutate,
    random_chromosome,
)


class AltmileDeckSpec(BaseDeckSpec):
    name = "altmile"
    display_name = "Tuned Altmile"
    archetype = "altmile"
    candidate_profile_key = "altmile_ga_candidate"
    default_profile_key = "altmile_ga_champion"
    default_history_filename = "altmile_ga_evolution_history.json"
    default_opponents = DEFAULT_META_OPPONENTS
    full_meta_opponents = FULL_META_OPPONENTS
    flex_card_names = FLEX_CARD_NAMES

    default_stage1_matches = 80
    default_stage2_matches = 220
    default_patience = 6
    default_max_seed_ratio = 0.40
    default_immigrant_rate = 0.12
    default_rotate_seeds = False
    seed_rotation_step = 1_000_000
    sync_metadata_on_save = False

    def load_warm_start_seeds(
        self, max_copy_overrides: Optional[Dict[str, int]] = None
    ) -> List[AltmileChromosome]:
        altmile_path = config.DECKS_DIR / "altmile.json"
        if not altmile_path.exists():
            return []
        with open(altmile_path, "r", encoding="utf-8") as f:
            profiles = json.load(f)
        return load_unique_altmile_seeds(profiles, max_copy_overrides=max_copy_overrides)

    def initialize_population(
        self,
        pop_size: int,
        seeds: Sequence[AltmileChromosome],
        rng: random.Random,
        max_copy_overrides: Optional[Dict[str, int]] = None,
        max_seed_ratio: float = 0.40,
        min_seed_distance: int = 4,
    ) -> List[AltmileChromosome]:
        return initialize_population(
            pop_size=pop_size,
            seeds=seeds,
            rng=rng,
            max_copy_overrides=max_copy_overrides,
            max_seed_ratio=max_seed_ratio,
            min_seed_distance=min_seed_distance,
        )

    def random_chromosome(
        self,
        rng: random.Random,
        origin_label: str = "random",
        max_copy_overrides: Optional[Dict[str, int]] = None,
        uniform_explore: bool = False,
    ) -> AltmileChromosome:
        return random_chromosome(
            rng=rng,
            origin_label=origin_label,
            max_copy_overrides=max_copy_overrides,
            uniform_explore=uniform_explore,
        )

    def crossover(
        self,
        parent_a: AltmileChromosome,
        parent_b: AltmileChromosome,
        rng: random.Random,
        origin_label: str = "cx",
        max_copy_overrides: Optional[Dict[str, int]] = None,
    ) -> AltmileChromosome:
        return crossover(
            parent_a=parent_a,
            parent_b=parent_b,
            rng=rng,
            origin_label=origin_label,
            max_copy_overrides=max_copy_overrides,
        )

    def mutate(
        self,
        chrom: AltmileChromosome,
        rng: random.Random,
        mutation_rate: float = 0.30,
        origin_label: str = "mut",
        max_copy_overrides: Optional[Dict[str, int]] = None,
    ) -> AltmileChromosome:
        return mutate(
            chrom=chrom,
            rng=rng,
            mutation_rate=mutation_rate,
            origin_label=origin_label,
            max_copy_overrides=max_copy_overrides,
        )

    def distance(self, a: AltmileChromosome, b: AltmileChromosome) -> int:
        return chromosome_distance(a, b)

    def population_diversity(self, population: Sequence[AltmileChromosome]) -> float:
        return float(population_diversity(population))

    def validate_legality(
        self,
        chrom: AltmileChromosome,
        max_copy_overrides: Optional[Dict[str, int]] = None,
    ) -> Tuple[bool, List[str]]:
        return chrom.validate_legality(max_copy_overrides=max_copy_overrides)

    def to_profile_dict(
        self,
        chrom: AltmileChromosome,
        name: str,
        deck_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        return chrom.to_profile_dict(name=name)
