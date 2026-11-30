"""
Train Tabular State Value Model V(state) from Cross-Archetype Simulations
=========================================================================
Collects state-action snapshots across all 15 deck archetypes using Phase 0's
`StateActionLogger` (in parallel via ProcessPoolExecutor), performs a leak-free
80/20 match-level train/validation split, selects optimal L2 regularization for
exact Newton-Raphson logistic regression, compares trained weights vs. manual
domain priors, and saves the trained weights to `data/models/state_value_weights.json`.

Usage:
  python scripts/train_state_value.py --matches-per-pair 20 --workers 10 --seed 42
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import config
from core.engine import VanguardGameEngine
from core.orchestrator import HeuristicPolicyEngine
from core.telemetry_logger import StateActionLogger
from heuristics.state_value import (
    DEFAULT_TRAINED_WEIGHTS_PATH,
    DEFAULT_VALUE_WEIGHTS,
    VALUE_FEATURE_NAMES,
    StateValueModel,
)


REPRESENTATIVE_15_ARCHETYPES: Tuple[str, ...] = (
    "altmile_tuning_1",
    "bavsargra_1b1kjy",
    "chronojet_1bmmf2",
    "estacion",
    "liael_draconis_4gd9x",
    "liael_odium_utlsu",
    "liciafell_1zqj8c",
    "lubna_santhi_2f596g",
    "maxtune_aichi",
    "nirvana_266kx6",
    "overlord_172rec",
    "rezael_veritas",
    "seraph_snow_wet16",
    "varga_tensei",
    "zerith_mirazh",
)

_WORKER_DB: Dict[str, Any] | None = None


def _get_worker_db() -> Dict[str, Any]:
    global _WORKER_DB
    if _WORKER_DB is None:
        _WORKER_DB = config.load_card_database()
    return _WORKER_DB


def _simulate_pair_worker(
    args: Tuple[int, str, str, int, int]
) -> List[Dict[str, Any]]:
    """Runs `matches_per_pair` (50/50 1st/2nd) for one pair and returns TURN_START + BATTLE_END records."""
    pair_idx, d1, d2, matches_per_pair, seed_base = args
    db = _get_worker_db()
    half = max(1, matches_per_pair // 2)
    out: List[Dict[str, Any]] = []

    for m_idx in range(half * 2):
        game_id = pair_idx * 10000 + m_idx
        seed = seed_base + game_id
        p1_key, p2_key = (d1, d2) if m_idx < half else (d2, d1)

        logger = StateActionLogger(output_path=None, record_decisions=True)
        game = VanguardGameEngine(p1_key, p2_key, seed=seed, verbose=False, telemetry=None, db=db)
        HeuristicPolicyEngine(game, state_logger=logger).run_full_game()

        for rec in logger.records:
            ev = rec.get("event")
            if ev not in ("TURN_START", "BATTLE_END"):
                continue
            if rec.get("winner") not in ("p1", "p2"):
                continue
            # Keep only compact fields needed for training & analysis
            rec["game_id"] = game_id
            out.append(rec)

    return out


def collect_cross_archetype_dataset(
    profiles: Sequence[str],
    matches_per_pair: int = 20,
    seed: int = 42,
    workers: int = 8,
) -> Tuple[List[Dict[str, Any]], int]:
    pairs = list(combinations(profiles, 2))
    tasks = [
        (idx, d1, d2, matches_per_pair, seed)
        for idx, (d1, d2) in enumerate(pairs)
    ]
    total_matches = len(pairs) * (max(1, matches_per_pair // 2) * 2)

    all_records: List[Dict[str, Any]] = []
    if workers > 1 and len(tasks) > 1:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for chunk in pool.map(_simulate_pair_worker, tasks):
                all_records.extend(chunk)
    else:
        for t in tasks:
            all_records.extend(_simulate_pair_worker(t))

    return all_records, total_matches


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Train Tabular StateValueModel V(state) from cross-archetype Monte Carlo logs"
    )
    parser.add_argument(
        "--matches-per-pair",
        type=int,
        default=20,
        help="Matches per archetype pair (50/50 1st/2nd; 105 pairs x 20 = 2,100 matches, default: 20)",
    )
    parser.add_argument("--seed", type=int, default=42, help="Base deterministic RNG seed (default: 42)")
    parser.add_argument(
        "--workers",
        type=int,
        default=max(1, (os.cpu_count() or 2) - 2),
        help="Parallel worker processes (default: CPU cores - 2)",
    )
    parser.add_argument(
        "--val-ratio",
        type=float,
        default=0.20,
        help="Fraction of games reserved for leak-free holdout validation (default: 0.20)",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=str(DEFAULT_TRAINED_WEIGHTS_PATH),
        help=f"Output JSON weights path (default: {DEFAULT_TRAINED_WEIGHTS_PATH})",
    )
    args = parser.parse_args(argv)

    db = config.load_card_database()
    profiles = [p for p in REPRESENTATIVE_15_ARCHETYPES if p in db["deck_profiles"]]

    print("=" * 88)
    print(f"TRAINING V(state) ACROSS {len(profiles)} ARCHETYPES ({len(list(combinations(profiles, 2)))} pairs)")
    print(f"Matches/Pair: {args.matches_per_pair} | Workers: {args.workers} | Seed: {args.seed}")
    print("=" * 88)

    t0 = time.time()
    records, total_matches = collect_cross_archetype_dataset(
        profiles=profiles,
        matches_per_pair=args.matches_per_pair,
        seed=args.seed,
        workers=args.workers,
    )
    t_collect = time.time() - t0
    print(
        f"Collected {len(records):,} state snapshots from {total_matches:,} matches in {t_collect:.2f}s"
    )

    # Leak-free match-level 80/20 split using deterministic hash of game_id
    val_mod = max(2, int(round(1.0 / max(0.05, min(0.5, args.val_ratio)))))
    train_recs = [r for r in records if (r["game_id"] % val_mod) != 0]
    val_recs = [r for r in records if (r["game_id"] % val_mod) == 0]
    val_turn_start = [r for r in val_recs if r.get("event") == "TURN_START"]
    val_battle_end = [r for r in val_recs if r.get("event") == "BATTLE_END"]

    print(
        f"Split (by game_id): Train={len(train_recs):,} rows | "
        f"Val={len(val_recs):,} rows (TURN_START={len(val_turn_start):,}, BATTLE_END={len(val_battle_end):,})"
    )

    # Evaluate manual prior baseline on validation set
    prior_model = StateValueModel(weights=DEFAULT_VALUE_WEIGHTS, bias=0.0)
    prior_val = prior_model.evaluate_metrics(val_recs)
    prior_ts = prior_model.evaluate_metrics(val_turn_start)
    prior_be = prior_model.evaluate_metrics(val_battle_end)

    # Select best L2 regularization on validation log-loss
    best_l2 = 2.0
    best_model: StateValueModel | None = None
    best_val_metrics: Dict[str, Any] | None = None

    for l2 in (0.5, 2.0, 10.0, 50.0, 200.0):
        cand = StateValueModel()
        cand.fit_from_records(train_recs, l2_reg=l2)
        m = cand.evaluate_metrics(val_recs)
        print(
            f"  [L2={l2:>5.1f}] Val LogLoss={m['log_loss']:.5f} | "
            f"Brier={m['brier_score']:.5f} | Acc={m['accuracy']*100:.2f}%"
        )
        if best_val_metrics is None or m["log_loss"] < best_val_metrics["log_loss"]:
            best_l2 = l2
            best_model = cand
            best_val_metrics = m

    assert best_model is not None and best_val_metrics is not None
    trained_ts = best_model.evaluate_metrics(val_turn_start)
    trained_be = best_model.evaluate_metrics(val_battle_end)
    train_metrics = best_model.evaluate_metrics(train_recs)

    print("\n" + "-" * 88)
    print("HOLDOUT VALIDATION COMPARISON (Manual Prior vs. Trained V(state))")
    print("-" * 88)
    print(
        f"  ALL VAL     : Prior LogLoss={prior_val['log_loss']:.5f} Brier={prior_val['brier_score']:.5f} Acc={prior_val['accuracy']*100:.2f}% "
        f"-> Trained LogLoss={best_val_metrics['log_loss']:.5f} Brier={best_val_metrics['brier_score']:.5f} Acc={best_val_metrics['accuracy']*100:.2f}%"
    )
    print(
        f"  TURN_START  : Prior LogLoss={prior_ts['log_loss']:.5f} Acc={prior_ts['accuracy']*100:.2f}% "
        f"-> Trained LogLoss={trained_ts['log_loss']:.5f} Acc={trained_ts['accuracy']*100:.2f}%"
    )
    print(
        f"  BATTLE_END  : Prior LogLoss={prior_be['log_loss']:.5f} Acc={prior_be['accuracy']*100:.2f}% "
        f"-> Trained LogLoss={trained_be['log_loss']:.5f} Acc={trained_be['accuracy']*100:.2f}%"
    )
    print(
        f"  BY TURN     : Early(T1-4)={best_val_metrics.get('early_acc_t1_4', 0)*100:.2f}% | "
        f"Mid(T5-8)={best_val_metrics.get('mid_acc_t5_8', 0)*100:.2f}% | "
        f"Late(T9+)={best_val_metrics.get('late_acc_t9_plus', 0)*100:.2f}%"
    )
    print("-" * 88)
    print("Learned Feature Weights (Prior -> Trained):")
    for name, w_old, w_new in zip(VALUE_FEATURE_NAMES, DEFAULT_VALUE_WEIGHTS, best_model.weights):
        print(f"  {name:<22}: {w_old:+.4f} -> {w_new:+.4f}")
    print(f"  {'bias':<22}: +0.0000 -> {best_model.bias:+.4f}")

    # Refit on 100% of collected data using selected best_l2 for final production weights
    final_model = StateValueModel()
    final_model.fit_from_records(records, l2_reg=best_l2)
    saved_path = final_model.save_weights(
        args.output,
        metadata={
            "archetypes": list(profiles),
            "total_matches": total_matches,
            "total_snapshots": len(records),
            "seed": args.seed,
            "best_l2_reg": best_l2,
            "train_metrics": train_metrics,
            "prior_val_metrics": prior_val,
            "trained_val_metrics": best_val_metrics,
            "trained_val_battle_end": trained_be,
        },
    )
    print(f"\nSaved trained V(state) weights to: {saved_path}")


if __name__ == "__main__":
    main()
