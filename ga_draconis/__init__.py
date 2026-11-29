"""Liael=Draconis Genetic Algorithm Package."""

from ga_draconis.gene_space import (
    FLEX_CARD_NAMES,
    FLEX_GENE_SPECS,
    FULL_META_OPPONENTS,
    OVERTRIGGER_CHOICES,
    REGALIS_PIECE_CHOICES,
    TRAINING_META_OPPONENTS,
    UNSEEN_HOLDOUT_OPPONENTS,
)
from ga_draconis.chromosome import (
    DraconisChromosome,
    chromosome_distance,
    from_deck_profile,
    load_unique_draconis_seeds,
    population_diversity,
    validate_legality,
)
from ga_draconis.evaluator import EvaluationResult, MatchupMetrics, TwoStageDraconisEvaluator
from ga_draconis.reporter import DraconisGAOptimizer, save_draconis_champion_and_history

__all__ = [
    "DraconisChromosome",
    "DraconisGAOptimizer",
    "EvaluationResult",
    "FLEX_CARD_NAMES",
    "FLEX_GENE_SPECS",
    "FULL_META_OPPONENTS",
    "MatchupMetrics",
    "OVERTRIGGER_CHOICES",
    "REGALIS_PIECE_CHOICES",
    "TRAINING_META_OPPONENTS",
    "TwoStageDraconisEvaluator",
    "UNSEEN_HOLDOUT_OPPONENTS",
    "chromosome_distance",
    "from_deck_profile",
    "load_unique_draconis_seeds",
    "population_diversity",
    "save_draconis_champion_and_history",
    "validate_legality",
]
