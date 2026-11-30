"""
Universal Policy Parameter (Theta) Tuner (Phase 2A)
===================================================
Optimizes `PolicyParams` (theta) for any deck profile against a meta gauntlet
using a deterministic Separable CMA-ES / Adaptive Evolutionary Strategy powered
by `numpy` and Common Random Numbers (CRN) 50/50 Going 1st/2nd evaluation.

Because theta is injected via `profile_dict["policy_params"]`, evaluation is
100% process-safe (`ProcessPoolExecutor`), preserves `policy.__dict__ == {'game'}`,
and supports co-evolution alongside 50-card deck chromosomes.
"""

from __future__ import annotations

import copy
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

import config
from ga.evaluator import MatchupMetrics, _evaluate_candidate_worker
from heuristics.policy_params import DEFAULT_POLICY_PARAMS, PARAM_SPECS, PolicyParams


@dataclass
class ThetaEvalResult:
    params: PolicyParams
    matchups: Dict[str, MatchupMetrics] = field(default_factory=dict)
    mean_wr: float = 0.0
    min_wr: float = 0.0
    first_wr: float = 0.0
    second_wr: float = 0.0
    fitness: float = 0.0
    total_matches: int = 0


def _score_matchups(
    params: PolicyParams,
    matchups: Dict[str, MatchupMetrics],
    min_wr_weight: float = 0.20,
) -> ThetaEvalResult:
    if not matchups:
        return ThetaEvalResult(params=params)
    wrs = [m.overall_wr for m in matchups.values()]
    first_wrs = [m.first_wr for m in matchups.values()]
    second_wrs = [m.second_wr for m in matchups.values()]
    mean_wr = sum(wrs) / len(wrs)
    min_wr = min(wrs)
    w_min = max(0.0, min(1.0, min_wr_weight))
    fitness = (1.0 - w_min) * mean_wr + w_min * min_wr
    return ThetaEvalResult(
        params=params,
        matchups=matchups,
        mean_wr=mean_wr,
        min_wr=min_wr,
        first_wr=sum(first_wrs) / len(first_wrs),
        second_wr=sum(second_wrs) / len(second_wrs),
        fitness=fitness,
        total_matches=sum(m.total_matches for m in matchups.values()),
    )


class PolicyThetaTuner:
    """
    Deterministic Separable CMA-ES optimizer for `PolicyParams` (theta) in
    normalized [0, 1]^d space with CRN Monte Carlo evaluation.
    """

    def __init__(
        self,
        deck_profile_key: str,
        opponents: Sequence[str],
        matches_per_opp: int = 40,
        iterations: int = 10,
        pop_size: int = 8,
        min_wr_weight: float = 0.20,
        sigma_init: float = 0.18,
        seed: int = 42,
        workers: int = 1,
        rotate_seeds: bool = True,
        initial_params: Optional[PolicyParams] = None,
    ):
        self.deck_profile_key = deck_profile_key
        self.opponents = tuple(opponents)
        self.matches_per_opp = max(2, (matches_per_opp // 2) * 2)
        self.iterations = max(1, iterations)
        self.pop_size = max(4, pop_size)
        self.min_wr_weight = min_wr_weight
        self.sigma_init = max(0.02, min(0.5, sigma_init))
        self.seed = seed
        self.workers = max(1, workers)
        self.rotate_seeds = rotate_seeds
        self.initial_params = initial_params or DEFAULT_POLICY_PARAMS
        self.history: List[Dict[str, Any]] = []

        db = config.load_card_database()
        if deck_profile_key not in db["deck_profiles"]:
            raise ValueError(f"Deck profile '{deck_profile_key}' not found in database.")
        self._base_profile = copy.deepcopy(db["deck_profiles"][deck_profile_key])

    def _build_profile(self, params: PolicyParams) -> Dict[str, Any]:
        prof = copy.deepcopy(self._base_profile)
        prof["policy_params"] = params.to_dict()
        return prof

    def evaluate_batch(
        self,
        params_list: Sequence[PolicyParams],
        seed_base: int,
    ) -> List[ThetaEvalResult]:
        tasks = [
            (
                self._build_profile(p),
                self.opponents,
                self.matches_per_opp,
                seed_base,
                self.deck_profile_key,
            )
            for p in params_list
        ]
        if self.workers > 1 and len(tasks) > 1:
            with ProcessPoolExecutor(max_workers=self.workers) as pool:
                metrics_list = list(pool.map(_evaluate_candidate_worker, tasks))
        else:
            metrics_list = [_evaluate_candidate_worker(t) for t in tasks]

        return [
            _score_matchups(p, m, min_wr_weight=self.min_wr_weight)
            for p, m in zip(params_list, metrics_list)
        ]

    def optimize(
        self,
        iter_cb: Optional[Callable[[int, ThetaEvalResult, float], None]] = None,
    ) -> Tuple[ThetaEvalResult, ThetaEvalResult]:
        """
        Runs Separable CMA-ES optimization over normalized PolicyParams space.
        Returns `(baseline_result, best_result)`.
        """
        rng = np.random.default_rng(self.seed)
        dim = len(PARAM_SPECS)

        mean = np.array(self.initial_params.to_normalized_vector(), dtype=np.float64)
        diag_std = np.full(dim, self.sigma_init, dtype=np.float64)

        mu = max(2, self.pop_size // 2)
        raw_w = np.log(mu + 0.5) - np.log(np.arange(1, mu + 1, dtype=np.float64))
        weights = raw_w / np.sum(raw_w)

        # Evaluate initial baseline on seed 0
        baseline_res = self.evaluate_batch([self.initial_params], seed_base=self.seed)[0]
        best_overall = baseline_res
        self.history = []

        for it in range(1, self.iterations + 1):
            it_seed = self.seed + ((it - 1) * 10000 if self.rotate_seeds else 0)

            # Always include current mean (index 0) alongside sampled perturbations
            cand_vecs = [np.clip(mean, 0.0, 1.0)]
            for _ in range(self.pop_size - 1):
                z = rng.standard_normal(dim)
                v = np.clip(mean + diag_std * z, 0.0, 1.0)
                cand_vecs.append(v)

            cand_params = [PolicyParams.from_normalized_vector(v.tolist()) for v in cand_vecs]
            results = self.evaluate_batch(cand_params, seed_base=it_seed)

            order = sorted(
                range(len(results)),
                key=lambda i: (results[i].fitness, results[i].mean_wr, results[i].min_wr),
                reverse=True,
            )
            top_indices = order[:mu]
            top_vecs = np.array([cand_vecs[i] for i in top_indices], dtype=np.float64)

            old_mean = mean.copy()
            mean = np.sum(weights[:, None] * top_vecs, axis=0)
            mean = np.clip(mean, 0.0, 1.0)

            # Separable covariance & step-size adaptation with floor/ceiling bounds
            diffs = top_vecs - old_mean[None, :]
            emp_var = np.sum(weights[:, None] * (diffs ** 2), axis=0)
            c_cov = 0.35
            diag_std = np.sqrt((1.0 - c_cov) * (diag_std ** 2) + c_cov * np.maximum(emp_var, 1e-4))
            diag_std = np.clip(diag_std, 0.02, 0.35)

            iter_best = results[order[0]]
            if (iter_best.fitness, iter_best.mean_wr, iter_best.min_wr) > (
                best_overall.fitness,
                best_overall.mean_wr,
                best_overall.min_wr,
            ):
                best_overall = iter_best

            mean_sigma = float(np.mean(diag_std))
            self.history.append(
                {
                    "iteration": it,
                    "iter_seed": it_seed,
                    "iter_best_fitness": round(iter_best.fitness, 4),
                    "iter_best_mean_wr": round(iter_best.mean_wr, 4),
                    "iter_best_min_wr": round(iter_best.min_wr, 4),
                    "overall_best_fitness": round(best_overall.fitness, 4),
                    "mean_sigma": round(mean_sigma, 4),
                    "best_params": iter_best.params.to_dict(),
                }
            )
            if iter_cb:
                iter_cb(it, iter_best, mean_sigma)

        return baseline_res, best_overall
