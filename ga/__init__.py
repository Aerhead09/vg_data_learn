"""
Deck-Agnostic Genetic Algorithm (`ga`) Package
==============================================
Unified constrained evolutionary deck optimization framework supporting any
Cardfight!! Vanguard archetype via `BaseDeckSpec` / `FlexDeckSpec`, plus full
backward-compatible exports for the built-in Altmile reference implementation.
"""

from ga.base import BaseDeckSpec, GeneSpec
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
from ga.optimizer import (
    GenericGAOptimizer,
    save_generic_champion_and_history,
    tournament_select_generic,
)
from ga.coevolution import CoEvolvedChromosome, CoEvolvedDeckSpec
from ga.nsga2 import (
    DEFAULT_NSGA2_OBJECTIVES,
    compute_hypervolume_2d,
    extract_pareto_front,
    fast_non_dominated_sort,
    nsga2_tournament_select,
    rank_population_nsga2,
    serialize_pareto_front,
)
from ga.policy_tuner import PolicyThetaTuner, ThetaEvalResult
from ga.surrogate import (
    DeckSurrogateModel,
    extract_deck_static_features,
    load_history_training_samples,
)
from ga.registry import SPEC_REGISTRY, get_spec, list_specs, register_spec
from ga.reporter import AltmileGAOptimizer, save_ga_champion_and_history
from ga.specs import (
    AltmileDeckSpec,
    DraconisDeckSpec,
    FlexChromosome,
    FlexDeckSpec,
)

__all__ = [
    # Deck-agnostic framework
    "BaseDeckSpec",
    "FlexChromosome",
    "FlexDeckSpec",
    "GeneSpec",
    "GenericGAOptimizer",
    "SPEC_REGISTRY",
    "get_spec",
    "list_specs",
    "register_spec",
    "save_generic_champion_and_history",
    "tournament_select_generic",
    # Built-in deck specs
    "AltmileDeckSpec",
    "DraconisDeckSpec",
    # Shared evaluator
    "EvaluationResult",
    "MatchupMetrics",
    "TwoStageGAEvaluator",
    "compute_aggregate_fitness",
    # Phase 2: NSGA-II, Surrogate-Assisted GA, Policy Theta Tuner & Co-Evolution
    "CoEvolvedChromosome",
    "CoEvolvedDeckSpec",
    "DEFAULT_NSGA2_OBJECTIVES",
    "DeckSurrogateModel",
    "PolicyThetaTuner",
    "ThetaEvalResult",
    "compute_hypervolume_2d",
    "extract_deck_static_features",
    "extract_pareto_front",
    "fast_non_dominated_sort",
    "load_history_training_samples",
    "nsga2_tournament_select",
    "rank_population_nsga2",
    "serialize_pareto_front",
    # Backward-compatible Altmile exports
    "AltmileChromosome",
    "AltmileGAOptimizer",
    "DEFAULT_META_OPPONENTS",
    "FIXED_MAIN_DECK_CORE",
    "FLEX_CARD_NAMES",
    "FLEX_GENE_SPECS",
    "FLEX_SPEC_MAP",
    "FULL_META_OPPONENTS",
    "OVERTRIGGER_CHOICES",
    "REGALIS_PIECE_CHOICES",
    "UNSEEN_META_OPPONENTS",
    "chromosome_distance",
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
