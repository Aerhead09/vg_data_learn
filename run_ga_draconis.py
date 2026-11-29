"""
Cardfight!! Vanguard Simulator - Liael=Draconis Genetic Algorithm CLI Runner
============================================================================
Executes Two-Stage CRN evolutionary optimization for Liael=Draconis against
the Training Meta Gauntlet, with iterative warm-start and anti-overfit guards.
"""

import argparse
import sys
import time
from pathlib import Path
from typing import List

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ga_draconis import (
    DraconisGAOptimizer,
    EvaluationResult,
    TRAINING_META_OPPONENTS,
    save_draconis_champion_and_history,
)


def print_gen_summary(gen: int, ranked: List[EvaluationResult], elapsed: float):
    best = ranked[0]
    print(f"\n{'=' * 96}", flush=True)
    print(
        f"GEN {gen:02d} ({elapsed:.1f}s) | Best Fit: {best.fitness*100:.2f}% | "
        f"Mean WR: {best.mean_wr*100:.2f}% | Min WR: {best.min_wr*100:.2f}% "
        f"[1st: {best.first_wr*100:.1f}%, 2nd: {best.second_wr*100:.1f}%]",
        flush=True,
    )
    for idx, r in enumerate(ranked[:5], start=1):
        print(
            f"  #{idx} [S{r.stage_reached}] Fit={r.fitness*100:5.2f}% Mean={r.mean_wr*100:5.2f}% "
            f"Min={r.min_wr*100:5.2f}% | {r.chromosome.origin_label:<18} | {r.chromosome.short_summary()}",
            flush=True,
        )
    m_str = " | ".join(f"{o}: {m.overall_wr*100:.1f}%" for o, m in best.matchups.items())
    print("  #1 Matchups -> " + m_str, flush=True)
    print(f"{'=' * 96}", flush=True)


def main():
    ap = argparse.ArgumentParser(description="Genetic Algorithm Optimizer for Liael=Draconis")
    ap.add_argument("--pop-size", type=int, default=24)
    ap.add_argument("--generations", type=int, default=12)
    ap.add_argument("--elitism", type=int, default=3)
    ap.add_argument("--mutation-rate", type=float, default=0.30)
    ap.add_argument("--hypermutation-rate", type=float, default=0.55)
    ap.add_argument("--crossover-rate", type=float, default=0.75)
    ap.add_argument("--patience", type=int, default=5)
    ap.add_argument("--stage1-matches", type=int, default=60)
    ap.add_argument("--stage2-matches", type=int, default=180)
    ap.add_argument("--top-k", type=int, default=6)
    ap.add_argument("--min-wr-weight", type=float, default=0.20)
    ap.add_argument("--max-seed-ratio", type=float, default=0.30)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--no-rotate-seeds", action="store_true")
    ap.add_argument("--profile-key", type=str, default="liael_draconis_ga_r1")
    ap.add_argument("--profile-name", type=str, default="Liael=Draconis GA Champion")
    ap.add_argument("--history-filename", type=str, default="draconis_ga_r1_history.json")
    ap.add_argument("--no-save-deck", action="store_true")
    args = ap.parse_args()

    t0 = time.time()
    opt = DraconisGAOptimizer(
        pop_size=args.pop_size,
        generations=args.generations,
        elitism_count=args.elitism,
        mutation_rate=args.mutation_rate,
        hypermutation_rate=args.hypermutation_rate,
        crossover_rate=args.crossover_rate,
        stage1_matches=args.stage1_matches,
        stage2_matches=args.stage2_matches,
        top_k=args.top_k,
        min_wr_weight=args.min_wr_weight,
        opponents=TRAINING_META_OPPONENTS,
        seed=args.seed,
        workers=args.workers,
        rotate_seeds_per_gen=not args.no_rotate_seeds,
        patience=args.patience,
        max_seed_ratio=args.max_seed_ratio,
    )
    print(
        f"[GA Draconis] Starting {args.profile_key} | seed={args.seed} rotate={not args.no_rotate_seeds} "
        f"pop={args.pop_size} gen={args.generations} S1={args.stage1_matches} S2={args.stage2_matches} "
        f"workers={args.workers} warm_seeds={len(opt.load_warm_start_seeds())}",
        flush=True,
    )
    best = opt.run(gen_cb=print_gen_summary)
    total_s = time.time() - t0
    print(
        f"\n[DONE] {args.profile_key} in {total_s:.1f}s ({opt.stop_reason}) | "
        f"Fit={best.fitness*100:.2f}% Mean={best.mean_wr*100:.2f}% Min={best.min_wr*100:.2f}%",
        flush=True,
    )
    print(f"Champion Deck: {best.chromosome.short_summary()}", flush=True)

    if not args.no_save_deck:
        dp, hp = save_draconis_champion_and_history(
            best=best,
            history=opt.history,
            profile_key=args.profile_key,
            profile_name=args.profile_name,
            history_filename=args.history_filename,
            meta_info={
                "seed": args.seed,
                "rotate_seeds_per_gen": not args.no_rotate_seeds,
                "pop_size": args.pop_size,
                "generations_run": len(opt.history),
                "stop_reason": opt.stop_reason,
                "stage1_matches": args.stage1_matches,
                "stage2_matches": args.stage2_matches,
                "top_k": args.top_k,
                "opponents": list(TRAINING_META_OPPONENTS),
                "duration_sec": round(total_s, 1),
            },
        )
        print(f"Saved champion -> {dp} ({args.profile_key}), history -> {hp}", flush=True)


if __name__ == "__main__":
    main()
