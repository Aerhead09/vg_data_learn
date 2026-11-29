"""
Liael=Draconis Genetic Algorithm - Optimizer Loop & Persistence
===============================================================
Coordinates multi-generation evolution with diversity-preserving elitism,
fresh immigrants, hypermutation, seed rotation, and JSON/metadata persistence.
"""

import json
import random
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

import config
from ga_draconis.chromosome import (
    DraconisChromosome,
    chromosome_distance,
    load_unique_draconis_seeds,
    population_diversity,
)
from ga_draconis.evaluator import EvaluationResult, TwoStageDraconisEvaluator
from ga_draconis.gene_space import TRAINING_META_OPPONENTS
from ga_draconis.operators import (
    crossover,
    initialize_population,
    mutate,
    random_chromosome,
    tournament_select,
)


class DraconisGAOptimizer:
    """End-to-end GA optimizer for Liael=Draconis with anti-overfitting safeguards."""

    def __init__(
        self,
        pop_size: int = 24,
        generations: int = 12,
        elitism_count: int = 3,
        mutation_rate: float = 0.30,
        hypermutation_rate: float = 0.55,
        crossover_rate: float = 0.75,
        stage1_matches: int = 60,
        stage2_matches: int = 180,
        top_k: int = 6,
        min_wr_weight: float = 0.20,
        opponents: Sequence[str] = TRAINING_META_OPPONENTS,
        seed: int = 42,
        workers: int = 1,
        rotate_seeds_per_gen: bool = True,
        patience: Optional[int] = 5,
        min_delta: float = 1e-4,
        max_seed_ratio: float = 0.30,
        min_seed_distance: int = 4,
        min_elite_distance: int = 4,
        immigrant_rate: float = 0.15,
    ):
        self.pop_size = max(4, pop_size)
        self.generations = max(1, generations)
        self.elitism_count = max(1, min(elitism_count, self.pop_size // 2))
        self.mutation_rate = mutation_rate
        self.hypermutation_rate = max(mutation_rate, hypermutation_rate)
        self.crossover_rate = crossover_rate
        self.seed = seed
        self.rng = random.Random(seed)
        self.rotate_seeds_per_gen = rotate_seeds_per_gen
        self.patience = patience if (patience is not None and patience > 0) else None
        self.min_delta = max(0.0, min_delta)
        self.max_seed_ratio = max(0.0, min(1.0, max_seed_ratio))
        self.min_seed_distance = max(0, int(min_seed_distance))
        self.min_elite_distance = max(0, int(min_elite_distance))
        self.immigrant_rate = max(0.0, min(0.50, immigrant_rate))

        self.stagnant_generations = 0
        self.stopped_early = False
        self.stop_reason = "max_generations_reached"
        self.history: List[Dict[str, Any]] = []

        self.evaluator = TwoStageDraconisEvaluator(
            opponents=opponents,
            stage1_matches=stage1_matches,
            stage2_matches=stage2_matches,
            top_k=top_k,
            min_wr_weight=min_wr_weight,
            workers=workers,
        )

    def load_warm_start_seeds(self) -> List[DraconisChromosome]:
        p = config.DECKS_DIR / "liael_draconis.json"
        if not p.exists():
            return []
        with open(p, "r", encoding="utf-8") as f:
            profiles = json.load(f)
        return load_unique_draconis_seeds(profiles)

    def _breed(
        self,
        ranked: Sequence[EvaluationResult],
        gen_idx: int,
        eff_mut: float,
        extra_immigrants: int = 0,
    ) -> List[DraconisChromosome]:
        next_pop: List[DraconisChromosome] = []
        seen = set()

        # 1. Diversity-preserving Elitism
        elites: List[DraconisChromosome] = []
        for min_d in (self.min_elite_distance, 0):
            for res in ranked:
                if len(elites) >= self.elitism_count:
                    break
                sig = res.chromosome.signature()
                if sig in seen:
                    continue
                if min_d > 0 and elites and min(chromosome_distance(res.chromosome, e) for e in elites) < min_d:
                    continue
                seen.add(sig)
                ec = res.chromosome.copy(origin_label=f"elite_g{gen_idx}")
                elites.append(ec)
                next_pop.append(ec)

        # 2. Fresh diverse immigrants
        base_imm = int(round(self.pop_size * self.immigrant_rate))
        imm_target = max(0, min(max(base_imm, extra_immigrants), self.pop_size - len(next_pop) - 1))
        added, tries = 0, 0
        while added < imm_target and tries < imm_target * 15 + 10:
            tries += 1
            imm = random_chromosome(self.rng, origin_label=f"imm_g{gen_idx}_{added+1}", uniform_explore=True)
            sig = imm.signature()
            if sig not in seen and (tries > imm_target * 8 or all(chromosome_distance(imm, x) >= 4 for x in next_pop)):
                seen.add(sig)
                next_pop.append(imm)
                added += 1

        # 3. Tournament Selection (k=3) + Crossover + Mutation
        scored = [(r.chromosome, r.fitness) for r in ranked]
        attempts = 0
        while len(next_pop) < self.pop_size and attempts < self.pop_size * 20:
            attempts += 1
            if self.rng.random() < self.crossover_rate and len(scored) >= 2:
                pa = tournament_select(scored, self.rng, k=3)
                pb = tournament_select(scored, self.rng, k=3)
                child = crossover(pa, pb, self.rng, origin_label=f"cx_g{gen_idx}")
                if self.rng.random() < eff_mut:
                    child = mutate(child, self.rng, mutation_rate=eff_mut, origin_label=f"cx_mut_g{gen_idx}")
            else:
                par = tournament_select(scored, self.rng, k=3)
                child = mutate(par, self.rng, mutation_rate=max(0.35, eff_mut), origin_label=f"mut_g{gen_idx}")
            sig = child.signature()
            if sig not in seen or attempts > self.pop_size * 12:
                seen.add(sig)
                next_pop.append(child)

        while len(next_pop) < self.pop_size:
            next_pop.append(random_chromosome(self.rng, origin_label=f"pad_g{gen_idx}", uniform_explore=True))
        return next_pop

    def run(
        self,
        gen_cb: Optional[Callable[[int, List[EvaluationResult], float], None]] = None,
    ) -> EvaluationResult:
        seeds = self.load_warm_start_seeds()
        pop = initialize_population(
            self.pop_size,
            seeds,
            self.rng,
            max_seed_ratio=self.max_seed_ratio,
            min_seed_distance=self.min_seed_distance,
        )
        best_overall: Optional[EvaluationResult] = None
        self.stagnant_generations = 0
        self.stopped_early = False
        half_pat = max(1, self.patience // 2) if self.patience else None

        for gen in range(1, self.generations + 1):
            t0 = time.time()
            gen_seed = self.seed + (gen - 1) * 100000 if self.rotate_seeds_per_gen else self.seed
            ranked = self.evaluator.evaluate_population(pop, seed_base=gen_seed)
            elapsed = time.time() - t0

            best_gen = ranked[0]
            uniq, avg_dist = population_diversity([r.chromosome for r in ranked])

            improved = best_overall is None or (best_gen.fitness > best_overall.fitness + self.min_delta)
            if improved:
                best_overall = best_gen
                self.stagnant_generations = 0
            else:
                self.stagnant_generations += 1

            self.history.append({
                "generation": gen,
                "gen_seed": gen_seed,
                "elapsed_sec": round(elapsed, 2),
                "unique_decks": uniq,
                "avg_distance": round(avg_dist, 2),
                "best_fitness": round(best_gen.fitness, 5),
                "best_mean_wr": round(best_gen.mean_wr, 5),
                "best_min_wr": round(best_gen.min_wr, 5),
                "best_first_wr": round(best_gen.first_wr, 5),
                "best_second_wr": round(best_gen.second_wr, 5),
                "best_origin": best_gen.chromosome.origin_label,
                "best_summary": best_gen.chromosome.short_summary(),
                "best_main_deck": best_gen.chromosome.to_main_deck(),
                "best_matchups": {
                    opp: {
                        "overall_wr": round(m.overall_wr, 4),
                        "first_wr": round(m.first_wr, 4),
                        "second_wr": round(m.second_wr, 4),
                        "wins": m.total_wins,
                        "matches": m.total_matches,
                        "avg_turns": round(m.avg_turns, 2),
                    }
                    for opp, m in best_gen.matchups.items()
                },
            })

            if gen_cb:
                gen_cb(gen, ranked, elapsed)

            if self.patience and self.stagnant_generations >= self.patience:
                self.stopped_early = True
                self.stop_reason = f"early_stop_stagnant_{self.stagnant_generations}"
                break

            if gen < self.generations:
                hyper = half_pat is not None and self.stagnant_generations >= half_pat
                eff_mut = self.hypermutation_rate if hyper else self.mutation_rate
                extra_imm = max(2, self.pop_size // 5) if hyper else 0
                pop = self._breed(ranked, gen, eff_mut, extra_immigrants=extra_imm)

        assert best_overall is not None
        return best_overall


def save_draconis_champion_and_history(
    best: EvaluationResult,
    history: List[Dict[str, Any]],
    profile_key: str,
    profile_name: str,
    history_filename: str,
    meta_info: Optional[Dict[str, Any]] = None,
) -> Tuple[Path, Path]:
    """Saves champion profile into data/decks/liael_draconis.json, syncs metadata.json, and writes history JSON."""
    prof = best.chromosome.to_deck_profile(name=profile_name, deck_id=profile_key.upper())
    deck_path = config.upsert_deck_profile(profile_key, prof, archetype="liael_draconis")

    # Sync data/metadata.json counts so test_database_integrity.py stays 100% green
    db = config.load_card_database()
    meta = db["metadata"]
    meta["canonical_card_count"] = len(db["cards"])
    meta["deck_profile_count"] = len(db["deck_profiles"])
    meta["last_updated"] = "2026-11-29"
    with open(config.METADATA_PATH, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    hist_path = config.REPORTS_DIR / history_filename
    payload = {
        "profile_key": profile_key,
        "profile_name": profile_name,
        "meta": meta_info or {},
        "champion": {
            "fitness": round(best.fitness, 5),
            "mean_wr": round(best.mean_wr, 5),
            "min_wr": round(best.min_wr, 5),
            "first_wr": round(best.first_wr, 5),
            "second_wr": round(best.second_wr, 5),
            "summary": best.chromosome.short_summary(),
            "main_deck": best.chromosome.to_main_deck(),
            "matchups": {
                opp: {
                    "overall_wr": round(m.overall_wr, 4),
                    "first_wr": round(m.first_wr, 4),
                    "second_wr": round(m.second_wr, 4),
                    "wins": m.total_wins,
                    "matches": m.total_matches,
                    "avg_turns": round(m.avg_turns, 2),
                }
                for opp, m in best.matchups.items()
            },
        },
        "generations": history,
    }
    with open(hist_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    return deck_path, hist_path
