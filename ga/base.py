"""
Deck-Agnostic Genetic Algorithm - Base Spec & Shared Data Structures
====================================================================
Defines the abstract `BaseDeckSpec` interface and shared `GeneSpec` dataclass
that allow any Cardfight!! Vanguard deck archetype to plug into the unified
`TwoStageGAEvaluator`, `GenericGAOptimizer`, and `run_ga.py` CLI.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
import random
from typing import Any, Dict, List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class GeneSpec:
    """Declarative bounds and metadata for a single evolvable card slot."""

    card_name: str
    min_copies: int
    max_copies: int
    grade: int = 0
    role: str = "flex"
    ride_deck_copies: int = 0
    prior_weight: int = 2


class BaseDeckSpec(ABC):
    """
    Interface bridging a deck archetype's representation & CR 4.59 legality rules
    to the deck-agnostic `GenericGAOptimizer` and `TwoStageGAEvaluator`.

    To add a new GA target:
    - For standard flex-pool optimization (fixed triggers/sentinels), instantiate
      `ga.specs.FlexDeckSpec` directly in ~30 lines.
    - For custom chromosome layouts (e.g., evolving trigger ratios & sentinels),
      subclass `BaseDeckSpec` and register an instance in `ga/registry.py`.
    """

    name: str
    display_name: str
    archetype: str
    candidate_profile_key: str
    default_profile_key: str
    default_history_filename: str
    default_opponents: Tuple[str, ...]
    full_meta_opponents: Tuple[str, ...]
    flex_card_names: Tuple[str, ...] = ()

    # Recommended per-spec GA defaults (can all be overridden via CLI flags)
    default_stage1_matches: int = 80
    default_stage2_matches: int = 220
    default_patience: int = 6
    default_max_seed_ratio: float = 0.40
    default_immigrant_rate: float = 0.12
    default_rotate_seeds: bool = True
    seed_rotation_step: int = 1_000_000
    sync_metadata_on_save: bool = False

    @abstractmethod
    def load_warm_start_seeds(
        self, max_copy_overrides: Optional[Dict[str, int]] = None
    ) -> List[Any]:
        """Loads deduplicated legal warm-start chromosomes from `data/decks/`."""

    @abstractmethod
    def initialize_population(
        self,
        pop_size: int,
        seeds: Sequence[Any],
        rng: random.Random,
        max_copy_overrides: Optional[Dict[str, int]] = None,
        max_seed_ratio: float = 0.40,
        min_seed_distance: int = 4,
    ) -> List[Any]:
        """Constructs a diverse, legal Generation 0 population."""

    @abstractmethod
    def random_chromosome(
        self,
        rng: random.Random,
        origin_label: str = "random",
        max_copy_overrides: Optional[Dict[str, int]] = None,
        uniform_explore: bool = False,
    ) -> Any:
        """Generates a single legal random chromosome."""

    @abstractmethod
    def crossover(
        self,
        parent_a: Any,
        parent_b: Any,
        rng: random.Random,
        origin_label: str = "cx",
        max_copy_overrides: Optional[Dict[str, int]] = None,
    ) -> Any:
        """Combines two parent chromosomes into a legal offspring."""

    @abstractmethod
    def mutate(
        self,
        chrom: Any,
        rng: random.Random,
        mutation_rate: float = 0.30,
        origin_label: str = "mut",
        max_copy_overrides: Optional[Dict[str, int]] = None,
    ) -> Any:
        """Mutates a chromosome and repairs it to strict CR 4.59 legality."""

    @abstractmethod
    def distance(self, a: Any, b: Any) -> int:
        """Computes structural L1 card-count distance between two chromosomes."""

    @abstractmethod
    def population_diversity(self, population: Sequence[Any]) -> float:
        """Computes mean pairwise L1 distance across a population."""

    @abstractmethod
    def validate_legality(
        self,
        chrom: Any,
        max_copy_overrides: Optional[Dict[str, int]] = None,
    ) -> Tuple[bool, List[str]]:
        """Verifies CR 4.59 legality and optional copy caps."""

    @abstractmethod
    def to_profile_dict(
        self,
        chrom: Any,
        name: str,
        deck_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Converts a chromosome into a simulator deck profile dictionary."""

    def format_champion_label(self, mean_wr: float, min_wr: float) -> str:
        return (
            f"{self.display_name} (GA Champion - WR {mean_wr*100:.1f}%, Min {min_wr*100:.1f}%)"
        )
