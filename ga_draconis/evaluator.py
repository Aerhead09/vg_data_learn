"""
Liael=Draconis Genetic Algorithm - Shared Two-Stage CRN Evaluator Wrapper
=========================================================================
Delegates all Monte Carlo simulation, worker caching, CRN seeding, and
Two-Stage Racing directly to the unified `ga.evaluator.TwoStageGAEvaluator`.
"""

from typing import Sequence

from ga.evaluator import (
    EvaluationResult,
    MatchupMetrics,
    TwoStageGAEvaluator,
    compute_aggregate_fitness,
)
from ga_draconis.gene_space import TRAINING_META_OPPONENTS

CANDIDATE_PROFILE_KEY: str = "liael_draconis_ga_candidate"


class TwoStageDraconisEvaluator(TwoStageGAEvaluator):
    """Thin specialization of `TwoStageGAEvaluator` for Liael=Draconis."""

    def __init__(
        self,
        opponents: Sequence[str] = TRAINING_META_OPPONENTS,
        stage1_matches: int = 60,
        stage2_matches: int = 180,
        top_k: int = 6,
        min_wr_weight: float = 0.20,
        workers: int = 1,
    ):
        super().__init__(
            opponents=opponents,
            stage1_matches=stage1_matches,
            stage2_matches=stage2_matches,
            top_k=top_k,
            min_wr_weight=min_wr_weight,
            workers=workers,
            candidate_profile_key=CANDIDATE_PROFILE_KEY,
        )


__all__ = [
    "CANDIDATE_PROFILE_KEY",
    "EvaluationResult",
    "MatchupMetrics",
    "TwoStageDraconisEvaluator",
    "compute_aggregate_fitness",
]
