"""Liael=Draconis custom trigger+sentinel+flex GA specification package."""

from ga.specs.draconis.chromosome import (
    DraconisChromosome,
    chromosome_distance,
    from_deck_profile,
    load_unique_draconis_seeds,
    population_diversity,
    validate_legality,
)
from ga.specs.draconis.gene_space import (
    FLEX_CARD_NAMES,
    FLEX_GENE_SPECS,
    FULL_META_OPPONENTS,
    OVERTRIGGER_CHOICES,
    REGALIS_PIECE_CHOICES,
    TRAINING_META_OPPONENTS,
    UNSEEN_HOLDOUT_OPPONENTS,
)
from ga.specs.draconis.operators import (
    crossover,
    initialize_population,
    mutate,
    random_chromosome,
    repair_chromosome,
    tournament_select,
)

__all__ = [
    "DraconisChromosome",
    "FLEX_CARD_NAMES",
    "FLEX_GENE_SPECS",
    "FULL_META_OPPONENTS",
    "OVERTRIGGER_CHOICES",
    "REGALIS_PIECE_CHOICES",
    "TRAINING_META_OPPONENTS",
    "UNSEEN_HOLDOUT_OPPONENTS",
    "chromosome_distance",
    "crossover",
    "from_deck_profile",
    "initialize_population",
    "load_unique_draconis_seeds",
    "mutate",
    "population_diversity",
    "random_chromosome",
    "repair_chromosome",
    "tournament_select",
    "validate_legality",
]
