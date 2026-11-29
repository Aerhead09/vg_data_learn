"""
Altmile Genetic Algorithm (`ga`) Package
========================================
Constrained evolutionary deck optimizer for Blue Sky Knight, Altmile.
"""

from ga.chromosome import (
    AltmileChromosome,
    chromosome_distance,
    load_unique_altmile_seeds,
    population_diversity,
)
from ga.evaluator import (
    EvaluationResult,
    MatchupMetrics,
    TwoStageGAEvaluator,
    compute_aggregate_fitness,
)
from ga.gene_space import (
    DEFAULT_META_OPPONENTS,
    FIXED_MAIN_DECK_CORE,
    FLEX_CARD_NAMES,
    FLEX_GENE_SPECS,
    FLEX_SPEC_MAP,
    FULL_META_OPPONENTS,
    OVERTRIGGER_CHOICES,
    REGALIS_PIECE_CHOICES,
    UNSEEN_META_OPPONENTS,
)
from ga.operators import (
    crossover,
    initialize_population,
    mutate,
    random_chromosome,
    repair_chromosome,
    select_diverse_seeds,
    tournament_select,
)
from ga.reporter import AltmileGAOptimizer, save_ga_champion_and_history

__all__ = [
    "AltmileChromosome",
    "AltmileGAOptimizer",
    "DEFAULT_META_OPPONENTS",
    "EvaluationResult",
    "FIXED_MAIN_DECK_CORE",
    "FLEX_CARD_NAMES",
    "FLEX_GENE_SPECS",
    "FLEX_SPEC_MAP",
    "FULL_META_OPPONENTS",
    "MatchupMetrics",
    "OVERTRIGGER_CHOICES",
    "REGALIS_PIECE_CHOICES",
    "TwoStageGAEvaluator",
    "UNSEEN_META_OPPONENTS",
    "chromosome_distance",
    "compute_aggregate_fitness",
    "crossover",
    "initialize_population",
    "load_unique_altmile_seeds",
    "mutate",
    "population_diversity",
    "random_chromosome",
    "repair_chromosome",
    "save_ga_champion_and_history",
    "select_diverse_seeds",
    "tournament_select",
]
