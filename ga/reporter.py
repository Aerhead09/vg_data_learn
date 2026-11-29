"""
Altmile Genetic Algorithm - Optimizer Loop & Reporting
======================================================
Coordinates multi-generation evolution, elitism, convergence history logging,
champion persistence to `data/decks/altmile.json`, and full Excel benchmark reporting.
"""

import json
import random
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

import config
from ga.chromosome import (
    AltmileChromosome,
    chromosome_distance,
    load_unique_altmile_seeds,
    population_diversity,
)
from ga.evaluator import EvaluationResult, TwoStageGAEvaluator
from ga.gene_space import DEFAULT_META_OPPONENTS
from ga.operators import (
    crossover,
    initialize_population,
    mutate,
    random_chromosome,
    tournament_select,
)


class AltmileGAOptimizer:
    """
    End-to-end Genetic Algorithm optimizer for Blue Sky Knight, Altmile
    with diversity preservation and anti-overfitting controls.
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
        self.pop_size = max(4, pop_size)
        self.generations = max(1, generations)
        self.elitism_count = max(1, min(elitism_count, self.pop_size // 2))
        self.mutation_rate = mutation_rate
        self.crossover_rate = crossover_rate
        self.seed = seed
        self.rng = random.Random(seed)
        self.rotate_seeds_per_gen = rotate_seeds_per_gen
        self.patience = patience if (patience is not None and patience > 0) else None
        self.min_delta = max(0.0, min_delta)
        self.hypermutation_rate = max(self.mutation_rate, hypermutation_rate)
        self.max_copy_overrides: Dict[str, int] = dict(max_copy_overrides or {})
        self.max_seed_ratio = max(0.0, min(1.0, max_seed_ratio))
        self.min_seed_distance = max(0, int(min_seed_distance))
        self.min_elite_distance = max(0, int(min_elite_distance))
        self.immigrant_rate = max(0.0, min(0.50, immigrant_rate))
        self.holdout_matches = max(0, int(holdout_matches))
        self.holdout_top_k = max(1, int(holdout_top_k))
        self.holdout_opponents = tuple(holdout_opponents) if holdout_opponents is not None else tuple(opponents)

        self.stagnant_generations: int = 0
        self.stopped_early: bool = False
        self.stop_reason: str = "max_generations_reached"
        self.holdout_results: List[EvaluationResult] = []
        self.holdout_summary: Optional[Dict[str, Any]] = None

        self.evaluator = TwoStageGAEvaluator(
            opponents=opponents,
            stage1_matches=stage1_matches,
            stage2_matches=stage2_matches,
            top_k=top_k,
            min_wr_weight=min_wr_weight,
            workers=workers,
        )
        self.history: List[Dict[str, Any]] = []

    def load_warm_start_seeds(self) -> List[AltmileChromosome]:
        altmile_path = config.DECKS_DIR / "altmile.json"
        if not altmile_path.exists():
            return []
        with open(altmile_path, "r", encoding="utf-8") as f:
            profiles = json.load(f)
        return load_unique_altmile_seeds(profiles, max_copy_overrides=self.max_copy_overrides)

    def _breed_next_generation(
        self,
        ranked_results: Sequence[EvaluationResult],
        gen_idx: int,
        effective_mutation_rate: Optional[float] = None,
        inject_immigrants: int = 0,
    ) -> List[AltmileChromosome]:
        mut_rate = (
            effective_mutation_rate
            if effective_mutation_rate is not None
            else self.mutation_rate
        )
        next_pop: List[AltmileChromosome] = []
        seen_sigs = set()

        # 1. Diversity-preserving Elitism: carry #1 always, then prefer elites spaced >= min_elite_distance
        elites: List[AltmileChromosome] = []
        for pass_min_dist in (self.min_elite_distance, 0):
            for res in ranked_results:
                if len(elites) >= self.elitism_count:
                    break
                sig = res.chromosome.signature()
                if sig in seen_sigs:
                    continue
                if pass_min_dist > 0 and elites:
                    if min(chromosome_distance(res.chromosome, e) for e in elites) < pass_min_dist:
                        continue
                seen_sigs.add(sig)
                elite_copy = res.chromosome.copy(origin_label=f"elite_g{gen_idx}")
                elites.append(elite_copy)
                next_pop.append(elite_copy)

        # 2. Fresh diverse immigrants (steady baseline every generation, boosted on hypermutation)
        base_immig = int(round(self.pop_size * self.immigrant_rate)) if self.immigrant_rate > 0 else 0
        desired_immig = max(base_immig, inject_immigrants)
        immig_target = max(0, min(desired_immig, self.pop_size - len(next_pop) - 1))
        immig_added = 0
        immig_attempts = 0
        while immig_added < immig_target and immig_attempts < (immig_target * 15 + 10):
            immig_attempts += 1
            imm = random_chromosome(
                self.rng,
                origin_label=f"immig_g{gen_idx}_{immig_added+1}",
                max_copy_overrides=self.max_copy_overrides,
                uniform_explore=True,
            )
            sig = imm.signature()
            if sig not in seen_sigs and (
                immig_attempts > immig_target * 8
                or all(chromosome_distance(imm, p) >= 4 for p in next_pop)
            ):
                seen_sigs.add(sig)
                next_pop.append(imm)
                immig_added += 1

        scored_pool = [(r.chromosome, r.fitness) for r in ranked_results]

        # 3. Breed offspring via Tournament Selection + Crossover + Mutation
        attempts = 0
        while len(next_pop) < self.pop_size and attempts < (self.pop_size * 20):
            attempts += 1
            if self.rng.random() < self.crossover_rate and len(scored_pool) >= 2:
                pa = tournament_select(scored_pool, self.rng, k=3)
                pb = tournament_select(scored_pool, self.rng, k=3)
                child = crossover(
                    pa,
                    pb,
                    self.rng,
                    origin_label=f"cx_g{gen_idx}",
                    max_copy_overrides=self.max_copy_overrides,
                )
                if self.rng.random() < mut_rate:
                    child = mutate(
                        child,
                        self.rng,
                        mutation_rate=mut_rate,
                        origin_label=f"cx_mut_g{gen_idx}",
                        max_copy_overrides=self.max_copy_overrides,
                    )
            else:
                parent = tournament_select(scored_pool, self.rng, k=3)
                child = mutate(
                    parent,
                    self.rng,
                    mutation_rate=max(0.35, mut_rate),
                    origin_label=f"mut_g{gen_idx}",
                    max_copy_overrides=self.max_copy_overrides,
                )

            sig = child.signature()
            if sig not in seen_sigs or attempts > (self.pop_size * 12):
                seen_sigs.add(sig)
                next_pop.append(child)

        # Fallback if still short
        while len(next_pop) < self.pop_size:
            next_pop.append(
                random_chromosome(
                    self.rng,
                    origin_label=f"immig_g{gen_idx}",
                    max_copy_overrides=self.max_copy_overrides,
                )
            )

        return next_pop

    def run(
        self,
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
        gen_cb: Optional[Callable[[int, List[EvaluationResult], float], None]] = None,
    ) -> EvaluationResult:
        seeds = self.load_warm_start_seeds()
        population = initialize_population(
            self.pop_size,
            seeds,
            self.rng,
            max_copy_overrides=self.max_copy_overrides,
            max_seed_ratio=self.max_seed_ratio,
            min_seed_distance=self.min_seed_distance,
        )

        best_overall: Optional[EvaluationResult] = None
        hall_of_fame: Dict[str, EvaluationResult] = {}
        self.stagnant_generations = 0
        self.stopped_early = False
        self.stop_reason = "max_generations_reached"
        self.holdout_results = []
        self.holdout_summary = None

        half_patience = max(1, (self.patience // 2)) if self.patience is not None else None

        for gen in range(1, self.generations + 1):
            t0 = time.time()
            gen_seed = self.seed + ((gen - 1) * 1000000 if self.rotate_seeds_per_gen else 0)
            pop_div = population_diversity(population)

            ranked = self.evaluator.evaluate_population(
                population=population,
                seed_base=gen_seed,
                progress_cb=progress_cb,
            )
            elapsed = time.time() - t0

            for res in ranked:
                if res.stage_reached == 2 or self.evaluator.stage2_matches == 0:
                    sig = res.chromosome.signature()
                    prev = hall_of_fame.get(sig)
                    if prev is None or res.fitness > prev.fitness:
                        hall_of_fame[sig] = res

            gen_best = ranked[0]
            if best_overall is None:
                best_overall = gen_best
                self.stagnant_generations = 0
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

        # Out-of-Sample Holdout Validation on unseen seed to eliminate Winner's Curse / seed overfitting
        if self.holdout_matches > 0 and hall_of_fame:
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
                        if min(chromosome_distance(res.chromosome, f.chromosome) for f in finalists) < pass_min_dist:
                            continue
                    finalists.append(res)

            in_sample_by_sig = {f.chromosome.signature(): f for f in finalists}
            holdout_seed = self.seed + 50000000
            holdout_eval = TwoStageGAEvaluator(
                opponents=self.holdout_opponents,
                stage1_matches=self.holdout_matches,
                stage2_matches=0,
                top_k=len(finalists),
                min_wr_weight=self.evaluator.min_wr_weight,
                workers=self.evaluator.workers,
            )
            self.holdout_results = holdout_eval.evaluate_population(
                population=[f.chromosome for f in finalists],
                seed_base=holdout_seed,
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
                "finalists": [
                    {
                        "summary": hr.chromosome.short_summary(),
                        "in_sample_fitness": round(in_sample_by_sig[hr.chromosome.signature()].fitness, 4),
                        "holdout_fitness": round(hr.fitness, 4),
                        "holdout_mean_wr": round(hr.mean_wr, 4),
                        "holdout_min_wr": round(hr.min_wr, 4),
                    }
                    for hr in self.holdout_results
                ],
            }
            return holdout_champ

        return best_overall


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
    """
    Saves the GA evolution history JSON to `reports/` and optionally upserts the
    winning Altmile profile into `data/decks/altmile.json`.
    """
    label = profile_name or (
        f"Tuned Altmile (GA Champion - WR {champion.mean_wr*100:.1f}%, Min {champion.min_wr*100:.1f}%)"
    )
    prof_dict = champion.chromosome.to_profile_dict(name=label)

    saved_paths: Dict[str, Path] = {}
    history_path = config.REPORTS_DIR / history_filename
    payload = {
        "champion_profile_key": profile_key,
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
        "holdout_validation": holdout_summary,
        "generations": list(history),
    }
    with open(history_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    saved_paths["history_json"] = history_path

    if upsert_to_decks:
        deck_path = config.upsert_deck_profile(profile_key, prof_dict, archetype="altmile")
        saved_paths["deck_json"] = deck_path

    return saved_paths
