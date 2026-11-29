"""
Altmile Genetic Algorithm - Optimizer Wrapper & Reporting
=========================================================
Thin backward-compatible facade delegating all evolution and persistence logic
to the unified deck-agnostic `GenericGAOptimizer` (`ga/optimizer.py`) using
`AltmileDeckSpec`.
"""

from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from ga.evaluator import EvaluationResult
from ga.gene_space import DEFAULT_META_OPPONENTS
from ga.optimizer import GenericGAOptimizer, save_generic_champion_and_history
from ga.specs.altmile import AltmileDeckSpec


class AltmileGAOptimizer(GenericGAOptimizer):
    """
    Backward-compatible Altmile GA optimizer backed by `GenericGAOptimizer`
    and `AltmileDeckSpec`.
    """

    def __init__(
        self,
        pop_size: int = 24,
        generations: int = 25,
        elitism_count: int = 3,
        mutation_rate: float = 0.30,
        crossover_rate: float = 0.75,
        stage1_matches: int = 80,
        stage2_matches: int = 220,
        top_k: int = 6,
        min_wr_weight: float = 0.20,
        opponents: Sequence[str] = DEFAULT_META_OPPONENTS,
        seed: int = 42,
        workers: int = 1,
        rotate_seeds_per_gen: bool = False,
        patience: Optional[int] = 6,
        min_delta: float = 1e-4,
        hypermutation_rate: float = 0.55,
        max_copy_overrides: Optional[Dict[str, int]] = None,
        max_seed_ratio: float = 0.40,
        min_seed_distance: int = 4,
        min_elite_distance: int = 4,
        immigrant_rate: float = 0.12,
        holdout_matches: int = 0,
        holdout_top_k: int = 4,
        holdout_opponents: Optional[Sequence[str]] = None,
    ):
        super().__init__(
            spec=AltmileDeckSpec(),
            pop_size=pop_size,
            generations=generations,
            elitism_count=elitism_count,
            mutation_rate=mutation_rate,
            crossover_rate=crossover_rate,
            stage1_matches=stage1_matches,
            stage2_matches=stage2_matches,
            top_k=top_k,
            min_wr_weight=min_wr_weight,
            opponents=opponents,
            seed=seed,
            workers=workers,
            rotate_seeds_per_gen=rotate_seeds_per_gen,
            patience=patience,
            min_delta=min_delta,
            hypermutation_rate=hypermutation_rate,
            max_copy_overrides=max_copy_overrides,
            max_seed_ratio=max_seed_ratio,
            min_seed_distance=min_seed_distance,
            min_elite_distance=min_elite_distance,
            immigrant_rate=immigrant_rate,
            holdout_matches=holdout_matches,
            holdout_top_k=holdout_top_k,
            holdout_opponents=holdout_opponents,
        )


def save_ga_champion_and_history(
    champion: EvaluationResult,
    history: Sequence[Dict[str, Any]],
    profile_key: str = "altmile_ga_champion",
    profile_name: Optional[str] = None,
    upsert_to_decks: bool = True,
    history_filename: str = "altmile_ga_evolution_history.json",
    max_copy_overrides: Optional[Dict[str, int]] = None,
    holdout_summary: Optional[Dict[str, Any]] = None,
) -> Dict[str, Path]:
    """Saves Altmile GA history JSON and optionally upserts to `data/decks/altmile.json`."""
    return save_generic_champion_and_history(
        spec=AltmileDeckSpec(),
        champion=champion,
        history=history,
        profile_key=profile_key,
        profile_name=profile_name,
        upsert_to_decks=upsert_to_decks,
        history_filename=history_filename,
        max_copy_overrides=max_copy_overrides,
        holdout_summary=holdout_summary,
    )
