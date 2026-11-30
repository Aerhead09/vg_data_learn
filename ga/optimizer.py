"""
Deck-Agnostic Genetic Algorithm - Unified Optimizer Loop & Persistence
======================================================================
Drives multi-generation constrained evolutionary optimization for ANY deck
implementing `BaseDeckSpec`, with diversity-preserving elitism, fresh
immigrants, half-patience hypermutation, early stopping, rotating CRN seeds,
and optional out-of-sample holdout validation.
"""

from datetime import date
import json
import random
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import config
from ga.base import BaseDeckSpec
from ga.coevolution import CoEvolvedDeckSpec
from ga.evaluator import EvaluationResult, TwoStageGAEvaluator
from ga.nsga2 import (
    DEFAULT_NSGA2_OBJECTIVES,
    compute_hypervolume_2d,
    extract_pareto_front,
    nsga2_tournament_select,
    rank_population_nsga2,
    serialize_pareto_front,
)
from ga.surrogate import DeckSurrogateModel


def tournament_select_generic(
    scored_population: Sequence[Tuple[Any, float]],
    rng: random.Random,
    k: int = 3,
) -> Any:
    """Selects the highest-fitness individual from a random tournament of size k."""
    pool_size = len(scored_population)
    k_eff = min(k, pool_size)
    contenders = rng.sample(list(scored_population), k_eff)
    contenders.sort(key=lambda item: item[1], reverse=True)
    return contenders[0][0]


class GenericGAOptimizer:
    """
    Unified deck-agnostic GA optimizer powered by any `BaseDeckSpec` and the
    shared `TwoStageGAEvaluator`.
    """

    def __init__(
        self,
        spec: BaseDeckSpec,
        pop_size: int = 24,
        generations: int = 25,
        elitism_count: int = 3,
        mutation_rate: float = 0.30,
        crossover_rate: float = 0.75,
        stage1_matches: Optional[int] = None,
        stage2_matches: Optional[int] = None,
        top_k: int = 6,
        min_wr_weight: float = 0.20,
        opponents: Optional[Sequence[str]] = None,
        seed: int = 42,
        workers: int = 1,
        rotate_seeds_per_gen: Optional[bool] = None,
        patience: Optional[int] = None,
        min_delta: float = 1e-4,
        hypermutation_rate: float = 0.55,
        max_copy_overrides: Optional[Dict[str, int]] = None,
        max_seed_ratio: Optional[float] = None,
        min_seed_distance: int = 4,
        min_elite_distance: int = 4,
        immigrant_rate: Optional[float] = None,
        holdout_matches: int = 0,
        holdout_top_k: int = 4,
        holdout_opponents: Optional[Sequence[str]] = None,
        selection_mode: str = "scalar",
        nsga2_objectives: Sequence[str] = DEFAULT_NSGA2_OBJECTIVES,
        use_surrogate: bool = False,
        surrogate_pool_factor: int = 3,
        surrogate_explore_ratio: float = 0.25,
        surrogate_history_paths: Optional[Sequence[str]] = None,
        co_evolve_policy: bool = False,
        theta_sigma: float = 0.12,
    ):
        self.co_evolve_policy = bool(co_evolve_policy) or isinstance(spec, CoEvolvedDeckSpec)
        if self.co_evolve_policy and not isinstance(spec, CoEvolvedDeckSpec):
            spec = CoEvolvedDeckSpec(spec, theta_sigma=theta_sigma)
        self.spec = spec
        self.pop_size = max(4, pop_size)
        self.generations = max(1, generations)
        self.elitism_count = max(1, min(elitism_count, self.pop_size // 2))
        self.mutation_rate = mutation_rate
        self.crossover_rate = crossover_rate
        self.seed = seed
        self.rng = random.Random(seed)

        eff_rotate = (
            spec.default_rotate_seeds
            if rotate_seeds_per_gen is None
            else bool(rotate_seeds_per_gen)
        )
        eff_patience = spec.default_patience if patience is None else patience
        eff_stage1 = spec.default_stage1_matches if stage1_matches is None else stage1_matches
        eff_stage2 = spec.default_stage2_matches if stage2_matches is None else stage2_matches
        eff_opponents = tuple(spec.default_opponents) if opponents is None else tuple(opponents)
        eff_seed_ratio = (
            spec.default_max_seed_ratio if max_seed_ratio is None else max_seed_ratio
        )
        eff_immig = spec.default_immigrant_rate if immigrant_rate is None else immigrant_rate

        self.rotate_seeds_per_gen = eff_rotate
        self.patience = eff_patience if (eff_patience is not None and eff_patience > 0) else None
        self.min_delta = max(0.0, min_delta)
        self.hypermutation_rate = max(self.mutation_rate, hypermutation_rate)
        self.max_copy_overrides: Dict[str, int] = dict(max_copy_overrides or {})
        self.max_seed_ratio = max(0.0, min(1.0, eff_seed_ratio))
        self.min_seed_distance = max(0, int(min_seed_distance))
        self.min_elite_distance = max(0, int(min_elite_distance))
        self.immigrant_rate = max(0.0, min(0.50, eff_immig))
        self.holdout_matches = max(0, int(holdout_matches))
        self.holdout_top_k = max(1, int(holdout_top_k))
        self.holdout_opponents = (
            tuple(holdout_opponents) if holdout_opponents is not None else eff_opponents
        )

        self.stagnant_generations: int = 0
        self.stopped_early: bool = False
        self.stop_reason: str = "max_generations_reached"
        self.holdout_results: List[EvaluationResult] = []
        self.holdout_summary: Optional[Dict[str, Any]] = None
        self.pareto_front: List[EvaluationResult] = []
        self.holdout_pareto_front: List[EvaluationResult] = []
        self.best_hypervolume: float = 0.0

        if selection_mode not in ("scalar", "nsga2"):
            raise ValueError(f"Unsupported selection_mode '{selection_mode}'. Expected 'scalar' or 'nsga2'.")
        self.selection_mode = selection_mode
        self.nsga2_objectives = tuple(nsga2_objectives)
        self.use_surrogate = bool(use_surrogate)
        self.surrogate_pool_factor = max(2, int(surrogate_pool_factor))
        self.surrogate_explore_ratio = max(0.0, min(0.9, float(surrogate_explore_ratio)))
        self.surrogate: Optional[DeckSurrogateModel] = None
        if self.use_surrogate:
            self.surrogate = DeckSurrogateModel(
                flex_card_names=self.spec.flex_card_names,
                seed=seed,
                include_policy_params=self.co_evolve_policy,
            )
            if surrogate_history_paths:
                self.surrogate.warm_start_from_history(surrogate_history_paths)

        self.evaluator = TwoStageGAEvaluator(
            opponents=eff_opponents,
            stage1_matches=eff_stage1,
            stage2_matches=eff_stage2,
            top_k=top_k,
            min_wr_weight=min_wr_weight,
            workers=workers,
            candidate_profile_key=spec.candidate_profile_key,
        )
        self.history: List[Dict[str, Any]] = []

    def load_warm_start_seeds(self) -> List[Any]:
        return self.spec.load_warm_start_seeds(max_copy_overrides=self.max_copy_overrides)

    def _breed_next_generation(
        self,
        ranked_results: Sequence[EvaluationResult],
        gen_idx: int,
        effective_mutation_rate: Optional[float] = None,
        inject_immigrants: int = 0,
    ) -> List[Any]:
        mut_rate = (
            effective_mutation_rate
            if effective_mutation_rate is not None
            else self.mutation_rate
        )
        next_pop: List[Any] = []
        seen_sigs = set()

        # 1. Diversity-preserving Elitism
        elites: List[Any] = []
        for pass_min_dist in (self.min_elite_distance, 0):
            for res in ranked_results:
                if len(elites) >= self.elitism_count:
                    break
                sig = res.chromosome.signature()
                if sig in seen_sigs:
                    continue
                if pass_min_dist > 0 and elites:
                    if min(self.spec.distance(res.chromosome, e) for e in elites) < pass_min_dist:
                        continue
                seen_sigs.add(sig)
                elite_copy = res.chromosome.copy(origin_label=f"elite_g{gen_idx}")
                elites.append(elite_copy)
                next_pop.append(elite_copy)

        # 2. Fresh diverse immigrants
        base_immig = int(round(self.pop_size * self.immigrant_rate)) if self.immigrant_rate > 0 else 0
        desired_immig = max(base_immig, inject_immigrants)
        immig_target = max(0, min(desired_immig, self.pop_size - len(next_pop) - 1))
        immig_added = 0
        immig_attempts = 0
        while immig_added < immig_target and immig_attempts < (immig_target * 15 + 10):
            immig_attempts += 1
            imm = self.spec.random_chromosome(
                self.rng,
                origin_label=f"immig_g{gen_idx}_{immig_added+1}",
                max_copy_overrides=self.max_copy_overrides,
                uniform_explore=True,
            )
            sig = imm.signature()
            if sig not in seen_sigs and (
                immig_attempts > immig_target * 8
                or all(self.spec.distance(imm, p) >= 4 for p in next_pop)
            ):
                seen_sigs.add(sig)
                next_pop.append(imm)
                immig_added += 1

        scored_pool = [(r.chromosome, r.fitness) for r in ranked_results]

        def _pick_parent() -> Any:
            if self.selection_mode == "nsga2":
                return nsga2_tournament_select(ranked_results, self.rng, k=2)
            return tournament_select_generic(scored_pool, self.rng, k=3)

        # 3. Breed offspring via Tournament Selection + Crossover + Mutation
        #    If surrogate pre-screening is active and ready, oversample and filter.
        remaining_slots = max(0, self.pop_size - len(next_pop))
        surrogate_active = (
            self.use_surrogate
            and self.surrogate is not None
            and self.surrogate.is_ready
            and remaining_slots > 0
        )
        breed_target = (
            remaining_slots * self.surrogate_pool_factor if surrogate_active else remaining_slots
        )

        offspring_pool: List[Any] = []
        offspring_sigs = set(seen_sigs)
        attempts = 0
        max_attempts = max(20, breed_target * 12)
        while len(offspring_pool) < breed_target and attempts < max_attempts:
            attempts += 1
            if self.rng.random() < self.crossover_rate and len(scored_pool) >= 2:
                pa = _pick_parent()
                pb = _pick_parent()
                child = self.spec.crossover(
                    pa,
                    pb,
                    self.rng,
                    origin_label=f"cx_g{gen_idx}",
                    max_copy_overrides=self.max_copy_overrides,
                )
                if self.rng.random() < mut_rate:
                    child = self.spec.mutate(
                        child,
                        self.rng,
                        mutation_rate=mut_rate,
                        origin_label=f"cx_mut_g{gen_idx}",
                        max_copy_overrides=self.max_copy_overrides,
                    )
            else:
                parent = _pick_parent()
                child = self.spec.mutate(
                    parent,
                    self.rng,
                    mutation_rate=max(0.35, mut_rate),
                    origin_label=f"mut_g{gen_idx}",
                    max_copy_overrides=self.max_copy_overrides,
                )

            sig = child.signature()
            if sig not in offspring_sigs or attempts > (breed_target * 8):
                offspring_sigs.add(sig)
                offspring_pool.append(child)

        if surrogate_active and self.surrogate is not None:
            chosen_offspring = self.surrogate.prescreen_candidates(
                offspring_pool,
                target_count=remaining_slots,
                rng=self.rng,
                explore_ratio=self.surrogate_explore_ratio,
            )
            next_pop.extend(chosen_offspring)
        else:
            next_pop.extend(offspring_pool[:remaining_slots])

        # Fallback if still short
        while len(next_pop) < self.pop_size:
            next_pop.append(
                self.spec.random_chromosome(
                    self.rng,
                    origin_label=f"immig_g{gen_idx}",
                    max_copy_overrides=self.max_copy_overrides,
                    uniform_explore=True,
                )
            )

        return next_pop

    def run(
        self,
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
        gen_cb: Optional[Callable[[int, List[EvaluationResult], float], None]] = None,
    ) -> EvaluationResult:
        seeds = self.load_warm_start_seeds()
        population = self.spec.initialize_population(
            self.pop_size,
            seeds,
            self.rng,
            max_copy_overrides=self.max_copy_overrides,
            max_seed_ratio=self.max_seed_ratio,
            min_seed_distance=self.min_seed_distance,
        )

        best_overall: Optional[EvaluationResult] = None
        hall_of_fame: Dict[Any, EvaluationResult] = {}
        self.stagnant_generations = 0
        self.stopped_early = False
        self.stop_reason = "max_generations_reached"
        self.holdout_results = []
        self.holdout_summary = None
        self.holdout_pareto_front = []
        self.best_hypervolume = 0.0

        half_patience = max(1, (self.patience // 2)) if self.patience is not None else None

        for gen in range(1, self.generations + 1):
            t0 = time.time()
            gen_seed = self.seed + (
                (gen - 1) * self.spec.seed_rotation_step if self.rotate_seeds_per_gen else 0
            )
            pop_div = self.spec.population_diversity(population)

            ranked = self.evaluator.evaluate_population(
                population=population,
                seed_base=gen_seed,
                progress_cb=progress_cb,
            )
            if self.selection_mode == "nsga2":
                ranked = rank_population_nsga2(ranked, objectives=self.nsga2_objectives)
            if self.surrogate is not None:
                self.surrogate.update_from_results(ranked)
            elapsed = time.time() - t0

            for res in ranked:
                if res.stage_reached == 2 or self.evaluator.stage2_matches == 0:
                    sig = res.chromosome.signature()
                    prev = hall_of_fame.get(sig)
                    if prev is None or res.fitness > prev.fitness:
                        hall_of_fame[sig] = res

            gen_best = ranked[0]
            gen_hv = (
                compute_hypervolume_2d(ranked, objectives=self.nsga2_objectives)
                if self.selection_mode == "nsga2"
                else 0.0
            )
            if best_overall is None:
                best_overall = gen_best
                self.best_hypervolume = gen_hv
                self.stagnant_generations = 0
            elif self.selection_mode == "nsga2":
                # Track overall scalar reference too, while driving stagnation via Pareto Hypervolume
                best_scalar_gen = max(ranked, key=lambda r: (r.fitness, r.mean_wr, r.min_wr))
                if (best_scalar_gen.fitness, best_scalar_gen.mean_wr) > (
                    best_overall.fitness,
                    best_overall.mean_wr,
                ):
                    best_overall = best_scalar_gen
                if gen_hv > (self.best_hypervolume + self.min_delta):
                    self.best_hypervolume = gen_hv
                    self.stagnant_generations = 0
                else:
                    self.stagnant_generations += 1
            elif gen_best.fitness > (best_overall.fitness + self.min_delta) or (
                abs(gen_best.fitness - best_overall.fitness) <= self.min_delta
                and gen_best.mean_wr > (best_overall.mean_wr + self.min_delta)
            ):
                best_overall = gen_best
                self.stagnant_generations = 0
            else:
                self.stagnant_generations += 1

            is_hypermutating = (
                half_patience is not None and self.stagnant_generations >= half_patience
            )
            eff_mut_rate = (
                self.hypermutation_rate if is_hypermutating else self.mutation_rate
            )

            self.history.append(
                {
                    "generation": gen,
                    "gen_seed": gen_seed,
                    "elapsed_sec": round(elapsed, 2),
                    "pop_diversity": round(pop_div, 2),
                    "best_fitness": round(gen_best.fitness, 4),
                    "best_mean_wr": round(gen_best.mean_wr, 4),
                    "best_min_wr": round(gen_best.min_wr, 4),
                    "best_first_wr": round(gen_best.first_wr, 4),
                    "best_second_wr": round(gen_best.second_wr, 4),
                    "stagnant_gens": self.stagnant_generations,
                    "hypermutation_active": is_hypermutating,
                    "effective_mutation_rate": round(eff_mut_rate, 3),
                    "best_origin": gen_best.chromosome.origin_label,
                    "best_summary": gen_best.chromosome.short_summary(),
                    "best_matchups": {
                        k: round(m.overall_wr, 4) for k, m in gen_best.matchups.items()
                    },
                    "best_main_deck": gen_best.chromosome.to_main_deck(),
                    "pareto_front_size": sum(1 for r in ranked if r.pareto_rank == 0) if self.selection_mode == "nsga2" else 0,
                    "pareto_hypervolume": round(gen_hv, 5) if self.selection_mode == "nsga2" else 0.0,
                    "surrogate_samples": self.surrogate.sample_count if self.surrogate is not None else 0,
                }
            )

            if gen_cb:
                gen_cb(gen, ranked, elapsed)

            if self.patience is not None and self.stagnant_generations >= self.patience:
                self.stopped_early = True
                self.stop_reason = (
                    f"early_stopping_patience_reached ({self.stagnant_generations} stagnant generations)"
                )
                break

            if gen < self.generations:
                immig_count = max(2, int(round(self.pop_size * 0.25))) if is_hypermutating else 0
                population = self._breed_next_generation(
                    ranked,
                    gen_idx=gen,
                    effective_mutation_rate=eff_mut_rate,
                    inject_immigrants=immig_count,
                )

        assert best_overall is not None
        self.pareto_front = extract_pareto_front(
            list(hall_of_fame.values()) if hall_of_fame else [best_overall],
            objectives=self.nsga2_objectives,
        )

        # Out-of-Sample Holdout Validation on unseen seed
        if self.holdout_matches > 0 and hall_of_fame:
            if self.selection_mode == "nsga2":
                hof_sorted = rank_population_nsga2(
                    list(hall_of_fame.values()),
                    objectives=self.nsga2_objectives,
                )
            else:
                hof_sorted = sorted(
                    hall_of_fame.values(),
                    key=lambda r: (r.fitness, r.mean_wr, r.min_wr),
                    reverse=True,
                )
            finalists: List[EvaluationResult] = []
            for pass_min_dist in (self.min_elite_distance, 0):
                for res in hof_sorted:
                    if len(finalists) >= self.holdout_top_k:
                        break
                    if any(res.chromosome.signature() == f.chromosome.signature() for f in finalists):
                        continue
                    if pass_min_dist > 0 and finalists:
                        if min(self.spec.distance(res.chromosome, f.chromosome) for f in finalists) < pass_min_dist:
                            continue
                    finalists.append(res)

            in_sample_by_sig = {f.chromosome.signature(): f for f in finalists}
            holdout_seed = self.seed + 50_000_000
            holdout_eval = TwoStageGAEvaluator(
                opponents=self.holdout_opponents,
                stage1_matches=self.holdout_matches,
                stage2_matches=0,
                top_k=len(finalists),
                min_wr_weight=self.evaluator.min_wr_weight,
                workers=self.evaluator.workers,
                candidate_profile_key=self.spec.candidate_profile_key,
            )
            self.holdout_results = holdout_eval.evaluate_population(
                population=[f.chromosome for f in finalists],
                seed_base=holdout_seed,
            )
            if self.selection_mode == "nsga2":
                self.holdout_results = rank_population_nsga2(
                    self.holdout_results,
                    objectives=self.nsga2_objectives,
                )
                self.holdout_pareto_front = extract_pareto_front(
                    self.holdout_results,
                    objectives=self.nsga2_objectives,
                )
                holdout_hv = compute_hypervolume_2d(
                    self.holdout_pareto_front,
                    objectives=self.nsga2_objectives,
                )
                holdout_champ = max(
                    self.holdout_pareto_front,
                    key=lambda r: (r.fitness, r.mean_wr, r.min_wr),
                )
            else:
                self.holdout_pareto_front = extract_pareto_front(
                    self.holdout_results,
                    objectives=self.nsga2_objectives,
                )
                holdout_hv = compute_hypervolume_2d(
                    self.holdout_pareto_front,
                    objectives=self.nsga2_objectives,
                )
                holdout_champ = self.holdout_results[0]

            in_sample_ref = in_sample_by_sig.get(holdout_champ.chromosome.signature(), best_overall)
            self.holdout_summary = {
                "holdout_seed": holdout_seed,
                "holdout_matches_per_opp": self.holdout_matches,
                "holdout_opponents": list(self.holdout_opponents),
                "in_sample_best_fitness": round(best_overall.fitness, 4),
                "champion_in_sample_fitness": round(in_sample_ref.fitness, 4),
                "champion_holdout_fitness": round(holdout_champ.fitness, 4),
                "generalization_gap": round(in_sample_ref.fitness - holdout_champ.fitness, 4),
                "holdout_hypervolume": round(holdout_hv, 5),
                "holdout_pareto_front": serialize_pareto_front(self.holdout_pareto_front),
                "finalists": [
                    {
                        "summary": hr.chromosome.short_summary(),
                        "in_sample_fitness": round(in_sample_by_sig[hr.chromosome.signature()].fitness, 4),
                        "holdout_fitness": round(hr.fitness, 4),
                        "holdout_mean_wr": round(hr.mean_wr, 4),
                        "holdout_min_wr": round(hr.min_wr, 4),
                        "pareto_rank": int(hr.pareto_rank),
                    }
                    for hr in self.holdout_results
                ],
            }
            return holdout_champ

        return best_overall


def save_generic_champion_and_history(
    spec: BaseDeckSpec,
    champion: EvaluationResult,
    history: Sequence[Dict[str, Any]],
    profile_key: Optional[str] = None,
    profile_name: Optional[str] = None,
    upsert_to_decks: bool = True,
    history_filename: Optional[str] = None,
    max_copy_overrides: Optional[Dict[str, int]] = None,
    holdout_summary: Optional[Dict[str, Any]] = None,
    sync_metadata: Optional[bool] = None,
    pareto_front: Optional[Sequence[EvaluationResult]] = None,
    selection_mode: str = "scalar",
) -> Dict[str, Path]:
    """
    Saves GA evolution history JSON to `reports/` and optionally upserts the
    winning profile into `data/decks/<spec.archetype>.json`.
    """
    eff_profile_key = profile_key or spec.default_profile_key
    eff_history = history_filename or spec.default_history_filename
    label = profile_name or spec.format_champion_label(champion.mean_wr, champion.min_wr)
    prof_dict = spec.to_profile_dict(
        champion.chromosome, name=label, deck_id=eff_profile_key.upper()
    )

    saved_paths: Dict[str, Path] = {}
    history_path = config.REPORTS_DIR / eff_history
    payload = {
        "target_spec": spec.name,
        "champion_profile_key": eff_profile_key,
        "champion_name": label,
        "max_copy_overrides": dict(max_copy_overrides or {}),
        "champion_fitness": round(champion.fitness, 4),
        "champion_mean_wr": round(champion.mean_wr, 4),
        "champion_min_wr": round(champion.min_wr, 4),
        "champion_first_wr": round(champion.first_wr, 4),
        "champion_second_wr": round(champion.second_wr, 4),
        "champion_matchups": {
            opp: {
                "overall_wr": round(m.overall_wr, 4),
                "first_wr": round(m.first_wr, 4),
                "second_wr": round(m.second_wr, 4),
                "matches": m.total_matches,
                "avg_turns": round(m.avg_turns, 2),
            }
            for opp, m in champion.matchups.items()
        },
        "champion_profile": prof_dict,
        "selection_mode": selection_mode,
        "pareto_front": serialize_pareto_front(pareto_front) if pareto_front else [],
        "holdout_validation": holdout_summary,
        "generations": list(history),
    }
    with open(history_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    saved_paths["history_json"] = history_path

    if upsert_to_decks:
        deck_path = config.upsert_deck_profile(
            eff_profile_key, prof_dict, archetype=spec.archetype
        )
        saved_paths["deck_json"] = deck_path

        do_sync = spec.sync_metadata_on_save if sync_metadata is None else sync_metadata
        if do_sync:
            db = config.load_card_database()
            meta = db["metadata"]
            meta["canonical_card_count"] = len(db["cards"])
            meta["deck_profile_count"] = len(db["deck_profiles"])
            meta["last_updated"] = str(date.today())
            with open(config.METADATA_PATH, "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False, indent=2)

    return saved_paths
