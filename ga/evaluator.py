"""
Deck-Agnostic Genetic Algorithm - Two-Stage CRN Monte Carlo Evaluator
=====================================================================
Evaluates any deck chromosome (Altmile, Liael=Draconis, FlexDeckSpec, or custom
BaseDeckSpec targets) against a configurable meta gauntlet using:
1. Worker-level cached card database (`VanguardGameEngine(..., db=_WORKER_DB)`)
   for zero disk I/O overhead during evolution.
2. Common Random Numbers (CRN): identical seed sequences and 50/50 First/Second
   splits across all individuals in the same generation.
3. Two-Stage Racing: Stage 1 screens the full population; Stage 2 adds deep
   validation matches to the Top-K candidates and combines total wins/matches.
"""

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import config
from core.engine import VanguardGameEngine
from core.orchestrator import HeuristicPolicyEngine
from ga.gene_space import DEFAULT_META_OPPONENTS


_WORKER_DB: Optional[Dict[str, Any]] = None
CANDIDATE_PROFILE_KEY: str = "altmile_ga_candidate"


def _get_worker_db() -> Dict[str, Any]:
    global _WORKER_DB
    if _WORKER_DB is None:
        _WORKER_DB = config.load_card_database()
    return _WORKER_DB


def _chrom_to_profile_dict(chrom: Any, label: str) -> Dict[str, Any]:
    """Extracts a simulator deck profile dictionary from any chromosome type."""
    if hasattr(chrom, "to_profile_dict"):
        return chrom.to_profile_dict(name=label)
    if hasattr(chrom, "to_deck_profile"):
        return chrom.to_deck_profile(name=label)
    raise TypeError(
        f"Chromosome of type {type(chrom).__name__} must implement to_profile_dict() or to_deck_profile()."
    )


@dataclass
class MatchupMetrics:
    opponent_key: str
    wins_first: int = 0
    matches_first: int = 0
    wins_second: int = 0
    matches_second: int = 0
    total_turns: int = 0

    @property
    def total_wins(self) -> int:
        return self.wins_first + self.wins_second

    @property
    def total_matches(self) -> int:
        return self.matches_first + self.matches_second

    @property
    def overall_wr(self) -> float:
        return self.total_wins / self.total_matches if self.total_matches > 0 else 0.0

    @property
    def first_wr(self) -> float:
        return self.wins_first / self.matches_first if self.matches_first > 0 else 0.0

    @property
    def second_wr(self) -> float:
        return self.wins_second / self.matches_second if self.matches_second > 0 else 0.0

    @property
    def avg_turns(self) -> float:
        return self.total_turns / self.total_matches if self.total_matches > 0 else 0.0

    def merge(self, other: "MatchupMetrics") -> "MatchupMetrics":
        return MatchupMetrics(
            opponent_key=self.opponent_key,
            wins_first=self.wins_first + other.wins_first,
            matches_first=self.matches_first + other.matches_first,
            wins_second=self.wins_second + other.wins_second,
            matches_second=self.matches_second + other.matches_second,
            total_turns=self.total_turns + other.total_turns,
        )


@dataclass
class EvaluationResult:
    chromosome: Any
    matchups: Dict[str, MatchupMetrics] = field(default_factory=dict)
    mean_wr: float = 0.0
    min_wr: float = 0.0
    first_wr: float = 0.0
    second_wr: float = 0.0
    fitness: float = 0.0
    total_matches: int = 0
    stage_reached: int = 1
    pareto_rank: int = 0
    crowding_distance: float = 0.0


def _simulate_single_matchup_batch(
    profile_dict: Dict[str, Any],
    opponent_key: str,
    num_matches: int,
    seed_start: int,
    candidate_profile_key: str = CANDIDATE_PROFILE_KEY,
) -> MatchupMetrics:
    """
    Executes `num_matches` between `profile_dict` (registered in-memory under
    `candidate_profile_key`) and `opponent_key` with a strict 50% Going First /
    50% Going Second split.
    """
    db = _get_worker_db()
    db["deck_profiles"][candidate_profile_key] = profile_dict

    half = max(1, num_matches // 2)
    total = half * 2

    wins_first = 0
    wins_second = 0
    total_turns = 0

    # First half: Candidate goes FIRST (P1)
    for g_idx in range(1, half + 1):
        seed = seed_start + g_idx
        engine = VanguardGameEngine(
            candidate_profile_key,
            opponent_key,
            seed=seed,
            verbose=False,
            telemetry=None,
            db=db,
        )
        orch = HeuristicPolicyEngine(engine)
        winner = orch.run_full_game()
        if winner == "p1":
            wins_first += 1
        total_turns += engine.turn

    # Second half: Opponent goes FIRST (P1), Candidate goes SECOND (P2)
    for g_idx in range(half + 1, total + 1):
        seed = seed_start + g_idx
        engine = VanguardGameEngine(
            opponent_key,
            candidate_profile_key,
            seed=seed,
            verbose=False,
            telemetry=None,
            db=db,
        )
        orch = HeuristicPolicyEngine(engine)
        winner = orch.run_full_game()
        if winner == "p2":
            wins_second += 1
        total_turns += engine.turn

    return MatchupMetrics(
        opponent_key=opponent_key,
        wins_first=wins_first,
        matches_first=half,
        wins_second=wins_second,
        matches_second=half,
        total_turns=total_turns,
    )


def _evaluate_candidate_worker(
    args: Tuple[Dict[str, Any], Sequence[str], int, int, str]
) -> Dict[str, MatchupMetrics]:
    """Worker entrypoint for evaluating one chromosome across all opponents."""
    profile_dict, opponents, matches_per_opp, seed_base, candidate_profile_key = args
    metrics_by_opp: Dict[str, MatchupMetrics] = {}
    for idx, opp_key in enumerate(opponents):
        opp_seed = seed_base + (idx + 1) * 100000
        metrics_by_opp[opp_key] = _simulate_single_matchup_batch(
            profile_dict=profile_dict,
            opponent_key=opp_key,
            num_matches=matches_per_opp,
            seed_start=opp_seed,
            candidate_profile_key=candidate_profile_key,
        )
    return metrics_by_opp


def compute_aggregate_fitness(
    chrom: Any,
    matchups: Dict[str, MatchupMetrics],
    min_wr_weight: float = 0.20,
    stage_reached: int = 1,
) -> EvaluationResult:
    """
    Computes equal-weight generalist fitness across all opponents:
      fitness = (1 - min_wr_weight) * mean_wr + min_wr_weight * min_matchup_wr
    """
    if not matchups:
        return EvaluationResult(chromosome=chrom, stage_reached=stage_reached)

    wrs = [m.overall_wr for m in matchups.values()]
    first_wrs = [m.first_wr for m in matchups.values()]
    second_wrs = [m.second_wr for m in matchups.values()]
    total_matches = sum(m.total_matches for m in matchups.values())

    mean_wr = sum(wrs) / len(wrs)
    min_wr = min(wrs)
    first_wr = sum(first_wrs) / len(first_wrs)
    second_wr = sum(second_wrs) / len(second_wrs)

    w_min = max(0.0, min(1.0, min_wr_weight))
    fitness = (1.0 - w_min) * mean_wr + w_min * min_wr

    return EvaluationResult(
        chromosome=chrom,
        matchups=matchups,
        mean_wr=mean_wr,
        min_wr=min_wr,
        first_wr=first_wr,
        second_wr=second_wr,
        fitness=fitness,
        total_matches=total_matches,
        stage_reached=stage_reached,
    )


class TwoStageGAEvaluator:
    """
    Deck-agnostic Stage 1 (Screening) + Stage 2 (Top-K Deep Validation) Monte Carlo
    evaluator with signature-based caching and optional multiprocessing.
    """

    def __init__(
        self,
        opponents: Sequence[str] = DEFAULT_META_OPPONENTS,
        stage1_matches: int = 80,
        stage2_matches: int = 220,
        top_k: int = 6,
        min_wr_weight: float = 0.20,
        workers: int = 1,
        candidate_profile_key: str = CANDIDATE_PROFILE_KEY,
    ):
        self.opponents = tuple(opponents)
        self.stage1_matches = max(2, (stage1_matches // 2) * 2)
        self.stage2_matches = max(0, (stage2_matches // 2) * 2)
        self.top_k = max(1, top_k)
        self.min_wr_weight = min_wr_weight
        self.workers = max(1, workers)
        self.candidate_profile_key = candidate_profile_key
        self._stage_cache: Dict[Tuple[Any, int, int], Dict[str, MatchupMetrics]] = {}

    def _run_batch(
        self,
        chromosomes: Sequence[Any],
        matches_per_opp: int,
        seed_base: int,
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
        stage_label: str = "Stage 1",
    ) -> List[Dict[str, MatchupMetrics]]:
        results: List[Optional[Dict[str, MatchupMetrics]]] = [None] * len(chromosomes)
        to_compute_indices: List[int] = []
        to_compute_tasks: List[Tuple[Dict[str, Any], Sequence[str], int, int, str]] = []

        for idx, chrom in enumerate(chromosomes):
            cache_key = (chrom.signature(), matches_per_opp, seed_base)
            if cache_key in self._stage_cache:
                results[idx] = self._stage_cache[cache_key]
            else:
                to_compute_indices.append(idx)
                to_compute_tasks.append(
                    (
                        _chrom_to_profile_dict(chrom, f"GA Candidate #{idx+1}"),
                        self.opponents,
                        matches_per_opp,
                        seed_base,
                        self.candidate_profile_key,
                    )
                )

        if to_compute_tasks:
            if self.workers > 1 and len(to_compute_tasks) > 1:
                with ProcessPoolExecutor(max_workers=self.workers) as pool:
                    for done_count, (orig_idx, metrics) in enumerate(
                        zip(to_compute_indices, pool.map(_evaluate_candidate_worker, to_compute_tasks)),
                        start=1,
                    ):
                        chrom = chromosomes[orig_idx]
                        cache_key = (chrom.signature(), matches_per_opp, seed_base)
                        self._stage_cache[cache_key] = metrics
                        results[orig_idx] = metrics
                        if progress_cb:
                            progress_cb(
                                done_count,
                                len(to_compute_tasks),
                                f"{stage_label}: evaluated candidate {done_count}/{len(to_compute_tasks)}",
                            )
            else:
                for done_count, (orig_idx, task) in enumerate(
                    zip(to_compute_indices, to_compute_tasks), start=1
                ):
                    metrics = _evaluate_candidate_worker(task)
                    chrom = chromosomes[orig_idx]
                    cache_key = (chrom.signature(), matches_per_opp, seed_base)
                    self._stage_cache[cache_key] = metrics
                    results[orig_idx] = metrics
                    if progress_cb:
                        progress_cb(
                            done_count,
                            len(to_compute_tasks),
                            f"{stage_label}: evaluated candidate {done_count}/{len(to_compute_tasks)}",
                        )

        return [r for r in results if r is not None]

    def evaluate_population(
        self,
        population: Sequence[Any],
        seed_base: int = 42,
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
    ) -> List[EvaluationResult]:
        """
        Executes Two-Stage Racing Evaluation on `population` and returns a list of
        `EvaluationResult` sorted descending by final fitness.
        """
        # Stage 1: Screen entire population
        s1_metrics_list = self._run_batch(
            chromosomes=population,
            matches_per_opp=self.stage1_matches,
            seed_base=seed_base,
            progress_cb=progress_cb,
            stage_label="Stage 1 (Screening)",
        )

        s1_results: List[EvaluationResult] = [
            compute_aggregate_fitness(
                chrom=chrom,
                matchups=m,
                min_wr_weight=self.min_wr_weight,
                stage_reached=1,
            )
            for chrom, m in zip(population, s1_metrics_list)
        ]
        s1_results.sort(key=lambda r: (r.fitness, r.mean_wr, r.min_wr), reverse=True)

        # Stage 2: Deep validation on Top-K unique candidates
        if self.stage2_matches > 0 and len(s1_results) > 0:
            k_count = min(self.top_k, len(s1_results))
            top_candidates = [res.chromosome for res in s1_results[:k_count]]
            s2_seed_base = seed_base + 50000

            s2_metrics_list = self._run_batch(
                chromosomes=top_candidates,
                matches_per_opp=self.stage2_matches,
                seed_base=s2_seed_base,
                progress_cb=progress_cb,
                stage_label="Stage 2 (Top-K Deep Validation)",
            )

            for idx in range(k_count):
                s1_res = s1_results[idx]
                s2_m = s2_metrics_list[idx]
                combined_matchups: Dict[str, MatchupMetrics] = {}
                for opp_key in self.opponents:
                    combined_matchups[opp_key] = s1_res.matchups[opp_key].merge(s2_m[opp_key])
                s1_results[idx] = compute_aggregate_fitness(
                    chrom=s1_res.chromosome,
                    matchups=combined_matchups,
                    min_wr_weight=self.min_wr_weight,
                    stage_reached=2,
                )

            # Re-sort Top-K by Stage 2 combined fitness, keeping Stage 2 above Stage 1
            promoted = s1_results[:k_count]
            rest = s1_results[k_count:]
            promoted.sort(key=lambda r: (r.fitness, r.mean_wr, r.min_wr), reverse=True)
            s1_results = promoted + rest

        return s1_results
