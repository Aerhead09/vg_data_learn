"""
Liael=Draconis Genetic Algorithm - Shared Optimizer Wrapper & Persistence
=========================================================================
Thin backward-compatible facade delegating evolution to the unified
`ga.optimizer.GenericGAOptimizer` using `DraconisDeckSpec`.
"""

from datetime import date
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import config
from ga.evaluator import EvaluationResult
from ga.optimizer import GenericGAOptimizer
from ga_draconis.gene_space import TRAINING_META_OPPONENTS


class DraconisGAOptimizer(GenericGAOptimizer):
    """End-to-end GA optimizer for Liael=Draconis backed by `GenericGAOptimizer`."""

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
        holdout_matches: int = 0,
        holdout_top_k: int = 4,
        holdout_opponents: Optional[Sequence[str]] = None,
    ):
        from ga.specs.liael_draconis import DraconisDeckSpec

        super().__init__(
            spec=DraconisDeckSpec(),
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
            max_seed_ratio=max_seed_ratio,
            min_seed_distance=min_seed_distance,
            min_elite_distance=min_elite_distance,
            immigrant_rate=immigrant_rate,
            holdout_matches=holdout_matches,
            holdout_top_k=holdout_top_k,
            holdout_opponents=holdout_opponents,
        )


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

    db = config.load_card_database()
    meta = db["metadata"]
    meta["canonical_card_count"] = len(db["cards"])
    meta["deck_profile_count"] = len(db["deck_profiles"])
    meta["last_updated"] = str(date.today())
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
