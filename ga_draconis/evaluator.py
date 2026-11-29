"""
Liael=Draconis Genetic Algorithm - Two-Stage CRN Monte Carlo Evaluator
======================================================================
Worker-cached parallel evaluator using Common Random Numbers (CRN) and 50/50
First/Second splits across the meta gauntlet.
"""

from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import config
from core.engine import VanguardGameEngine
from core.orchestrator import HeuristicPolicyEngine
from ga_draconis.chromosome import DraconisChromosome
from ga_draconis.gene_space import TRAINING_META_OPPONENTS

_WORKER_DB: Optional[Dict[str, Any]] = None
CANDIDATE_PROFILE_KEY: str = "liael_draconis_ga_candidate"


def _get_worker_db() -> Dict[str, Any]:
    global _WORKER_DB
    if _WORKER_DB is None:
        _WORKER_DB = config.load_card_database()
    return _WORKER_DB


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
    chromosome: DraconisChromosome
    matchups: Dict[str, MatchupMetrics] = field(default_factory=dict)
    mean_wr: float = 0.0
    min_wr: float = 0.0
    first_wr: float = 0.0
    second_wr: float = 0.0
    fitness: float = 0.0
    total_matches: int = 0
    stage_reached: int = 1


def _sim_batch_worker(args: Tuple[Dict[str, Any], str, int, int]) -> Tuple[str, MatchupMetrics]:
    profile_dict, opp_key, num_matches, seed_start = args
    db = _get_worker_db()
    db["deck_profiles"][CANDIDATE_PROFILE_KEY] = profile_dict

    half = max(1, num_matches // 2)
    wins_first = 0
    wins_second = 0
    total_turns = 0

    for g_idx in range(1, half + 1):
        eng = VanguardGameEngine(CANDIDATE_PROFILE_KEY, opp_key, seed=seed_start + g_idx, verbose=False, db=db)
        if HeuristicPolicyEngine(eng).run_full_game() == "p1":
            wins_first += 1
        total_turns += eng.turn

    for g_idx in range(1, half + 1):
        eng = VanguardGameEngine(opp_key, CANDIDATE_PROFILE_KEY, seed=seed_start + half + g_idx, verbose=False, db=db)
        if HeuristicPolicyEngine(eng).run_full_game() == "p2":
            wins_second += 1
        total_turns += eng.turn

    return opp_key, MatchupMetrics(
        opponent_key=opp_key,
        wins_first=wins_first,
        matches_first=half,
        wins_second=wins_second,
        matches_second=half,
        total_turns=total_turns,
    )


def _finalize_eval(res: EvaluationResult, min_wr_weight: float) -> EvaluationResult:
    ms = list(res.matchups.values())
    if not ms:
        return res
    wrs = [m.overall_wr for m in ms]
    res.mean_wr = sum(wrs) / len(wrs)
    res.min_wr = min(wrs)
    tot_f = sum(m.matches_first for m in ms)
    tot_s = sum(m.matches_second for m in ms)
    res.first_wr = sum(m.wins_first for m in ms) / tot_f if tot_f else 0.0
    res.second_wr = sum(m.wins_second for m in ms) / tot_s if tot_s else 0.0
    res.total_matches = sum(m.total_matches for m in ms)
    res.fitness = (1.0 - min_wr_weight) * res.mean_wr + min_wr_weight * res.min_wr
    return res


class TwoStageDraconisEvaluator:
    """Two-Stage CRN evaluator across the Liael=Draconis meta gauntlet."""

    def __init__(
        self,
        opponents: Sequence[str] = TRAINING_META_OPPONENTS,
        stage1_matches: int = 60,
        stage2_matches: int = 180,
        top_k: int = 6,
        min_wr_weight: float = 0.20,
        workers: int = 1,
    ):
        self.opponents = tuple(opponents)
        self.stage1_matches = max(2, stage1_matches)
        self.stage2_matches = max(0, stage2_matches)
        self.top_k = max(1, top_k)
        self.min_wr_weight = min_wr_weight
        self.workers = max(1, workers)

    def _run_stage(
        self,
        candidates: Sequence[DraconisChromosome],
        matches_per_opp: int,
        seed_base: int,
    ) -> List[Dict[str, MatchupMetrics]]:
        tasks = []
        for idx, ch in enumerate(candidates):
            prof = ch.to_deck_profile(name=f"GA Cand #{idx+1}")
            for o_idx, opp in enumerate(self.opponents):
                tasks.append((idx, (prof, opp, matches_per_opp, seed_base + o_idx * 10000)))

        results_by_idx: List[Dict[str, MatchupMetrics]] = [{} for _ in candidates]
        if self.workers > 1 and len(tasks) > 1:
            with ProcessPoolExecutor(max_workers=self.workers) as pool:
                mapped = pool.map(_sim_batch_worker, [t[1] for t in tasks])
                for (c_idx, _), (opp, metrics) in zip(tasks, mapped):
                    results_by_idx[c_idx][opp] = metrics
        else:
            for c_idx, payload in tasks:
                opp, metrics = _sim_batch_worker(payload)
                results_by_idx[c_idx][opp] = metrics
        return results_by_idx

    def evaluate_population(
        self,
        population: Sequence[DraconisChromosome],
        seed_base: int = 42,
    ) -> List[EvaluationResult]:
        # Stage 1: Screen entire population with CRN
        s1_maps = self._run_stage(population, self.stage1_matches, seed_base=seed_base)
        s1_results = [
            _finalize_eval(EvaluationResult(chromosome=ch, matchups=m_map, stage_reached=1), self.min_wr_weight)
            for ch, m_map in zip(population, s1_maps)
        ]
        s1_results.sort(key=lambda r: (-r.fitness, -r.mean_wr, -r.min_wr, r.chromosome.signature()))

        # Stage 2: Deep validation for Top-K candidates
        if self.stage2_matches > 0:
            k_eff = min(self.top_k, len(s1_results))
            promoted = s1_results[:k_eff]
            s2_maps = self._run_stage(
                [r.chromosome for r in promoted],
                self.stage2_matches,
                seed_base=seed_base + 5000,
            )
            for res, s2_m in zip(promoted, s2_maps):
                for opp, m2 in s2_m.items():
                    res.matchups[opp] = res.matchups[opp].merge(m2)
                res.stage_reached = 2
                _finalize_eval(res, self.min_wr_weight)
            promoted.sort(key=lambda r: (-r.fitness, -r.mean_wr, -r.min_wr, r.chromosome.signature()))
            return promoted + s1_results[k_eff:]

        return s1_results
