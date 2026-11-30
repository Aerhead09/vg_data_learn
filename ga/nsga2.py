"""
Multi-Objective NSGA-II Ranking & Pareto Front Utilities (Phase 2B)
===================================================================
Implements Deb et al. (2002) Fast Non-Dominated Sorting, Crowding Distance
assignment, and Crowded Tournament Selection over `EvaluationResult` objects
maximizing configurable objectives (default: `(mean_wr, min_wr)`).
"""

from __future__ import annotations

import math
import random
from typing import Any, Dict, List, Sequence, Tuple

from ga.evaluator import EvaluationResult

DEFAULT_NSGA2_OBJECTIVES: Tuple[str, ...] = ("mean_wr", "min_wr")


def _objective_tuple(res: EvaluationResult, objectives: Sequence[str]) -> Tuple[float, ...]:
    return tuple(float(getattr(res, obj)) for obj in objectives)


def dominates(
    a_vals: Sequence[float],
    b_vals: Sequence[float],
    eps: float = 1e-12,
) -> bool:
    """Returns True iff `a_vals` Pareto-dominates `b_vals` (all >= and at least one >)."""
    strictly_better = False
    for av, bv in zip(a_vals, b_vals):
        if av < bv - eps:
            return False
        if av > bv + eps:
            strictly_better = True
    return strictly_better


def fast_non_dominated_sort(
    results: Sequence[EvaluationResult],
    objectives: Sequence[str] = DEFAULT_NSGA2_OBJECTIVES,
) -> List[List[int]]:
    """Partitions `results` indices into Pareto fronts [F_0, F_1, ...]."""
    n = len(results)
    if n == 0:
        return []

    obj_vals = [_objective_tuple(r, objectives) for r in results]
    dominated_sets: List[List[int]] = [[] for _ in range(n)]
    domination_counts: List[int] = [0] * n
    fronts: List[List[int]] = [[]]

    for p in range(n):
        for q in range(n):
            if p == q:
                continue
            if dominates(obj_vals[p], obj_vals[q]):
                dominated_sets[p].append(q)
            elif dominates(obj_vals[q], obj_vals[p]):
                domination_counts[p] += 1
        if domination_counts[p] == 0:
            fronts[0].append(p)

    i = 0
    while i < len(fronts) and fronts[i]:
        next_front: List[int] = []
        for p in fronts[i]:
            for q in dominated_sets[p]:
                domination_counts[q] -= 1
                if domination_counts[q] == 0:
                    next_front.append(q)
        if next_front:
            fronts.append(next_front)
        i += 1

    return fronts


def compute_crowding_distances(
    results: Sequence[EvaluationResult],
    front_indices: Sequence[int],
    objectives: Sequence[str] = DEFAULT_NSGA2_OBJECTIVES,
) -> Dict[int, float]:
    """Computes NSGA-II crowding distances for members of a single Pareto front."""
    m = len(front_indices)
    if m == 0:
        return {}
    if m <= 2:
        return {idx: float("inf") for idx in front_indices}

    distances: Dict[int, float] = {idx: 0.0 for idx in front_indices}

    for obj_name in objectives:
        sorted_idx = sorted(
            front_indices,
            key=lambda i: (float(getattr(results[i], obj_name)), i),
        )
        distances[sorted_idx[0]] = float("inf")
        distances[sorted_idx[-1]] = float("inf")

        min_v = float(getattr(results[sorted_idx[0]], obj_name))
        max_v = float(getattr(results[sorted_idx[-1]], obj_name))
        span = max_v - min_v
        if span <= 1e-12:
            continue

        for pos in range(1, m - 1):
            cur = sorted_idx[pos]
            if math.isinf(distances[cur]):
                continue
            prev_v = float(getattr(results[sorted_idx[pos - 1]], obj_name))
            next_v = float(getattr(results[sorted_idx[pos + 1]], obj_name))
            distances[cur] += (next_v - prev_v) / span

    return distances


def rank_population_nsga2(
    results: Sequence[EvaluationResult],
    objectives: Sequence[str] = DEFAULT_NSGA2_OBJECTIVES,
) -> List[EvaluationResult]:
    """
    Assigns `pareto_rank` and `crowding_distance` on each `EvaluationResult` and
    returns them ordered by NSGA-II crowded comparison (best first).
    """
    if not results:
        return []

    fronts = fast_non_dominated_sort(results, objectives=objectives)
    for rank_idx, front in enumerate(fronts):
        dists = compute_crowding_distances(results, front, objectives=objectives)
        for idx in front:
            results[idx].pareto_rank = rank_idx
            results[idx].crowding_distance = dists.get(idx, 0.0)

    return sorted(
        results,
        key=lambda r: (
            r.pareto_rank,
            -r.crowding_distance if not math.isinf(r.crowding_distance) else -1e9,
            -r.fitness,
            -r.mean_wr,
            -r.min_wr,
        ),
    )


def extract_pareto_front(
    results: Sequence[EvaluationResult],
    objectives: Sequence[str] = DEFAULT_NSGA2_OBJECTIVES,
) -> List[EvaluationResult]:
    """
    Returns deduplicated Rank-0 non-dominated solutions sorted by descending
    primary objective (`mean_wr` -> `min_wr` -> `fitness`).
    """
    if not results:
        return []

    # Deduplicate by chromosome signature, keeping highest-stage / highest-fitness record
    by_sig: Dict[Any, EvaluationResult] = {}
    for res in results:
        sig = res.chromosome.signature()
        prev = by_sig.get(sig)
        if prev is None or (res.stage_reached, res.fitness, res.mean_wr) > (
            prev.stage_reached,
            prev.fitness,
            prev.mean_wr,
        ):
            by_sig[sig] = res

    unique_list = list(by_sig.values())
    fronts = fast_non_dominated_sort(unique_list, objectives=objectives)
    if not fronts:
        return []

    front0 = [unique_list[i] for i in fronts[0]]
    dists = compute_crowding_distances(unique_list, fronts[0], objectives=objectives)
    for idx in fronts[0]:
        unique_list[idx].pareto_rank = 0
        unique_list[idx].crowding_distance = dists.get(idx, 0.0)

    front0.sort(key=lambda r: (r.mean_wr, r.min_wr, r.fitness), reverse=True)
    return front0


def nsga2_tournament_select(
    ranked_results: Sequence[EvaluationResult],
    rng: random.Random,
    k: int = 2,
) -> Any:
    """Selects one chromosome using NSGA-II crowded comparison tournament."""
    pool_size = len(ranked_results)
    k_eff = min(k, pool_size)
    contenders = rng.sample(list(ranked_results), k_eff)
    contenders.sort(
        key=lambda r: (
            r.pareto_rank,
            -r.crowding_distance if not math.isinf(r.crowding_distance) else -1e9,
            -r.fitness,
            -r.mean_wr,
        )
    )
    return contenders[0].chromosome


def compute_hypervolume_2d(
    results: Sequence[EvaluationResult],
    objectives: Sequence[str] = DEFAULT_NSGA2_OBJECTIVES,
    ref_point: Tuple[float, float] = (0.0, 0.0),
) -> float:
    """
    Computes exact 2D Pareto hypervolume dominated by `results` above `ref_point`
    on the first two objectives (default: `(mean_wr, min_wr)`).
    Invariant to dominated points and duplicate solutions.
    """
    if not results or len(objectives) < 2:
        return 0.0

    obj_x, obj_y = objectives[0], objectives[1]
    rx, ry = float(ref_point[0]), float(ref_point[1])

    pts: List[Tuple[float, float]] = []
    for r in results:
        x = float(getattr(r, obj_x))
        y = float(getattr(r, obj_y))
        if x > rx and y > ry:
            pts.append((x, y))
    if not pts:
        return 0.0

    # Sort descending by x (tie-break descending by y); sweep frontier
    pts.sort(key=lambda p: (p[0], p[1]), reverse=True)
    hv = 0.0
    max_y_so_far = ry
    for x, y in pts:
        if y > max_y_so_far:
            hv += (x - rx) * (y - max_y_so_far)
            max_y_so_far = y
    return float(hv)


def serialize_pareto_front(front: Sequence[EvaluationResult]) -> List[Dict[str, Any]]:
    """Serializes Pareto front solutions into JSON-ready dictionaries."""
    out: List[Dict[str, Any]] = []
    for res in front:
        cd = None if math.isinf(res.crowding_distance) else round(res.crowding_distance, 4)
        entry: Dict[str, Any] = {
            "pareto_rank": int(res.pareto_rank),
            "crowding_distance": cd,
            "fitness": round(res.fitness, 4),
            "mean_wr": round(res.mean_wr, 4),
            "min_wr": round(res.min_wr, 4),
            "first_wr": round(res.first_wr, 4),
            "second_wr": round(res.second_wr, 4),
            "stage_reached": int(res.stage_reached),
            "origin": res.chromosome.origin_label,
            "summary": res.chromosome.short_summary(),
            "matchups": {k: round(m.overall_wr, 4) for k, m in res.matchups.items()},
            "main_deck": res.chromosome.to_main_deck(),
        }
        pp = getattr(res.chromosome, "policy_params", None)
        if pp is not None and hasattr(pp, "to_dict"):
            entry["policy_params"] = pp.to_dict()
        out.append(entry)
    return out
