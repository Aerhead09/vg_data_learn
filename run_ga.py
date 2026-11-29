"""
Cardfight!! Vanguard Simulator - Altmile Genetic Algorithm CLI Runner
=====================================================================
Executes Two-Stage Common Random Numbers (CRN) evolutionary optimization for
Blue Sky Knight, Altmile against the 7-Deck Meta Gauntlet.

Usage examples:
  # Quick smoke run:
  python run_ga.py --pop-size 8 --generations 2 --stage1-matches 20 --stage2-matches 20 --top-k 2 --no-save-deck

  # Standard optimization run (parallel across CPU cores):
  python run_ga.py --pop-size 24 --generations 12 --stage1-matches 80 --stage2-matches 220 --top-k 6 --workers 4
"""

import argparse
import os
import sys
import time
from pathlib import Path
from typing import List

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import config
from ga import (
    AltmileGAOptimizer,
    DEFAULT_META_OPPONENTS,
    EvaluationResult,
    FLEX_CARD_NAMES,
    FULL_META_OPPONENTS,
    save_ga_champion_and_history,
)
from runners import create_master_report, create_matchup_workbook, run_matchup


def _parse_max_copies(items: List[str]) -> dict:
    """Parses KEY=INT constraints against FLEX_CARD_NAMES (exact or unique substring match)."""
    overrides = {}
    for raw in items:
        if "=" not in raw:
            raise ValueError(f"Invalid --max-copies entry '{raw}', expected CARD=INT.")
        key, val_s = raw.split("=", 1)
        key, val = key.strip(), int(val_s.strip())
        if key in FLEX_CARD_NAMES:
            overrides[key] = val
            continue
        matches = [n for n in FLEX_CARD_NAMES if key.lower() in n.lower()]
        if len(matches) != 1:
            raise ValueError(f"Ambiguous or unknown flex card '{key}' in --max-copies (matches={matches}).")
        overrides[matches[0]] = val
    return overrides


def print_generation_summary(gen: int, ranked: List[EvaluationResult], elapsed: float):
    best = ranked[0]
    print(f"\n{'=' * 92}")
    print(
        f"GENERATION {gen:02d} COMPLETE ({elapsed:.1f}s) | "
        f"Best Fitness: {best.fitness*100:.2f}% | "
        f"Mean WR: {best.mean_wr*100:.2f}% | "
        f"Min WR: {best.min_wr*100:.2f}% "
        f"[1st: {best.first_wr*100:.1f}%, 2nd: {best.second_wr*100:.1f}%]"
    )
    print(f"{'-' * 92}")
    top_display = min(5, len(ranked))
    for rank_idx, res in enumerate(ranked[:top_display], start=1):
        stage_tag = f"S{res.stage_reached}"
        print(
            f"  #{rank_idx} [{stage_tag}] Fit={res.fitness*100:5.2f}% | "
            f"Mean={res.mean_wr*100:5.2f}% | Min={res.min_wr*100:5.2f}% | "
            f"Origin={res.chromosome.origin_label:<22} | {res.chromosome.short_summary()}"
        )
    print(f"{'-' * 92}")
    matchup_strs = [
        f"{opp}: {m.overall_wr*100:.1f}% ({m.total_wins}/{m.total_matches})"
        for opp, m in best.matchups.items()
    ]
    print("  Best #1 Matchups -> " + " | ".join(matchup_strs))
    print(f"{'=' * 92}")


def main():
    parser = argparse.ArgumentParser(
        description="Genetic Algorithm Deck Optimizer for Blue Sky Knight, Altmile"
    )
    parser.add_argument("--pop-size", type=int, default=24, help="Population size per generation (default: 24)")
    parser.add_argument("--generations", type=int, default=25, help="Maximum number of generations to evolve (default: 25)")
    parser.add_argument("--elitism", type=int, default=3, help="Number of top elites preserved each generation (default: 3)")
    parser.add_argument("--mutation-rate", type=float, default=0.30, help="Base mutation probability (default: 0.30)")
    parser.add_argument(
        "--hypermutation-rate",
        type=float,
        default=0.55,
        help="Elevated mutation probability during stagnation shake-up (default: 0.55)",
    )
    parser.add_argument(
        "--patience",
        type=int,
        default=6,
        help="Early-stop after N consecutive stagnant generations (0 to disable, default: 6)",
    )
    parser.add_argument("--crossover-rate", type=float, default=0.75, help="Crossover probability (default: 0.75)")
    parser.add_argument(
        "--stage1-matches",
        type=int,
        default=80,
        help="Stage 1 screening matches per opponent (default: 80)",
    )
    parser.add_argument(
        "--stage2-matches",
        type=int,
        default=220,
        help="Stage 2 additional validation matches per opponent for Top-K (default: 220)",
    )
    parser.add_argument("--top-k", type=int, default=6, help="Number of top candidates promoted to Stage 2 (default: 6)")
    parser.add_argument(
        "--min-wr-weight",
        type=float,
        default=0.20,
        help="Weight given to worst-matchup winrate in fitness [0.0..1.0] (default: 0.20)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=max(1, (os.cpu_count() or 2) - 1),
        help="Number of parallel worker processes (default: CPU cores - 1)",
    )
    parser.add_argument("--seed", type=int, default=42, help="Base deterministic RNG seed (default: 42)")
    parser.add_argument(
        "--opponents",
        nargs="+",
        default=list(DEFAULT_META_OPPONENTS),
        help="List of opponent profile keys for the gauntlet",
    )
    parser.add_argument(
        "--full-meta",
        action="store_true",
        help="Use all 11 meta opponents (7 default + estacion, overlord_172rec, liael_odium_utlsu, maxtune_aichi)",
    )
    parser.add_argument(
        "--rotate-seeds",
        dest="rotate_seeds",
        action="store_true",
        default=True,
        help="Rotate CRN seed each generation to prevent seed overfitting (default: enabled)",
    )
    parser.add_argument(
        "--no-rotate-seeds",
        dest="rotate_seeds",
        action="store_false",
        help="Keep identical CRN seed across all generations (legacy behavior)",
    )
    parser.add_argument(
        "--max-seed-ratio",
        type=float,
        default=0.40,
        help="Maximum fraction of Generation 0 occupied by warm-start seeds (default: 0.40)",
    )
    parser.add_argument(
        "--min-seed-distance",
        type=int,
        default=4,
        help="Minimum L1 card distance between selected warm-start seeds (default: 4)",
    )
    parser.add_argument(
        "--min-elite-distance",
        type=int,
        default=4,
        help="Minimum L1 card distance between preserved elites (default: 4)",
    )
    parser.add_argument(
        "--immigrant-rate",
        type=float,
        default=0.12,
        help="Fraction of fresh uniform-explore immigrants injected every generation (default: 0.12)",
    )
    parser.add_argument(
        "--holdout-matches",
        type=int,
        default=400,
        help="Out-of-sample holdout matches/opp on unseen seed for Top-K finalists (0 to disable, default: 400)",
    )
    parser.add_argument(
        "--holdout-top-k",
        type=int,
        default=4,
        help="Number of structurally distinct finalists validated on holdout seed (default: 4)",
    )
    parser.add_argument(
        "--holdout-full-meta",
        action="store_true",
        help="Evaluate final holdout validation across all 11 meta decks (including 4 unseen archetypes)",
    )
    parser.add_argument(
        "--profile-key",
        type=str,
        default="altmile_ga_champion",
        help="Profile key when saving the winning deck to data/decks/altmile.json",
    )
    parser.add_argument(
        "--no-save-deck",
        action="store_true",
        help="Do not upsert the champion profile into data/decks/altmile.json",
    )
    parser.add_argument(
        "--final-benchmark",
        type=int,
        default=0,
        help="If > 0, run a full N-match/opponent Excel benchmark report for the Champion at the end",
    )
    parser.add_argument(
        "--max-copies",
        nargs="*",
        default=[],
        help="Optional per-card max copy caps in CARD=INT form (exact name or unique substring)",
    )
    parser.add_argument(
        "--history-filename",
        type=str,
        default="altmile_ga_evolution_history.json",
        help="Output JSON filename under reports/ for evolution history",
    )

    args = parser.parse_args()
    max_copy_overrides = _parse_max_copies(args.max_copies)
    opponents = list(FULL_META_OPPONENTS) if args.full_meta else list(args.opponents)
    holdout_opponents = list(FULL_META_OPPONENTS) if (args.holdout_full_meta or args.full_meta) else opponents

    print("=" * 92)
    print("   ALTMILE GENETIC ALGORITHM DECK OPTIMIZER (CR ver. 4.59 | Two-Stage CRN Racing)")
    print("=" * 92)
    print(
        f"Population: {args.pop_size} | Max Generations: {args.generations} | "
        f"Patience: {args.patience if args.patience > 0 else 'Disabled'} | "
        f"Elitism: {args.elitism} (minL1={args.min_elite_distance}) | Top-K: {args.top_k} | Workers: {args.workers}"
    )
    print(
        f"Stage 1: {args.stage1_matches} matches/opp | Stage 2: +{args.stage2_matches} matches/opp | "
        f"Mutation: {args.mutation_rate*100:.0f}% (Hyper: {args.hypermutation_rate*100:.0f}%) | "
        f"Fitness: {(1.0-args.min_wr_weight)*100:.0f}% Mean WR + {args.min_wr_weight*100:.0f}% Min WR"
    )
    print(
        f"Anti-Overfit     : RotateSeeds={args.rotate_seeds} | SeedCap={args.max_seed_ratio*100:.0f}% (minL1={args.min_seed_distance}) | "
        f"Immig/Gen={args.immigrant_rate*100:.0f}% | Holdout={args.holdout_matches} matches x {len(holdout_opponents)} opps"
    )
    if max_copy_overrides:
        caps_str = ", ".join(f"{k} <= {v}" for k, v in max_copy_overrides.items())
        print(f"Stock Locks      : {caps_str}")
    print(f"Opponents ({len(opponents)} equal-weight): {', '.join(opponents)}")
    print("=" * 92)

    t_total = time.time()
    optimizer = AltmileGAOptimizer(
        pop_size=args.pop_size,
        generations=args.generations,
        elitism_count=args.elitism,
        mutation_rate=args.mutation_rate,
        crossover_rate=args.crossover_rate,
        stage1_matches=args.stage1_matches,
        stage2_matches=args.stage2_matches,
        top_k=args.top_k,
        min_wr_weight=args.min_wr_weight,
        opponents=opponents,
        seed=args.seed,
        workers=args.workers,
        rotate_seeds_per_gen=args.rotate_seeds,
        patience=args.patience,
        hypermutation_rate=args.hypermutation_rate,
        max_copy_overrides=max_copy_overrides,
        max_seed_ratio=args.max_seed_ratio,
        min_seed_distance=args.min_seed_distance,
        min_elite_distance=args.min_elite_distance,
        immigrant_rate=args.immigrant_rate,
        holdout_matches=args.holdout_matches,
        holdout_top_k=args.holdout_top_k,
        holdout_opponents=holdout_opponents,
    )

    def _gen_callback(gen: int, ranked: List[EvaluationResult], elapsed: float):
        print_generation_summary(gen, ranked, elapsed)
        last_hist = optimizer.history[-1]
        stag = last_hist.get("stagnant_gens", 0)
        hyper = last_hist.get("hypermutation_active", False)
        eff_mut = last_hist.get("effective_mutation_rate", args.mutation_rate)
        div = last_hist.get("pop_diversity", 0.0)
        gseed = last_hist.get("gen_seed", args.seed)
        if optimizer.patience is not None:
            status_tag = (
                f"🔥 HYPERMUTATION ACTIVE (mut={eff_mut*100:.0f}% + fresh immigrants)"
                if hyper
                else f"Normal (mut={eff_mut*100:.0f}%)"
            )
            print(
                f"  [Monitor] Diversity(L1)={div:.2f} | Seed={gseed} | "
                f"Stagnant: {stag}/{optimizer.patience} | Mode: {status_tag}"
            )

    champion = optimizer.run(gen_cb=_gen_callback)
    total_elapsed = time.time() - t_total

    if optimizer.holdout_summary:
        hs = optimizer.holdout_summary
        print("\n" + "-" * 92)
        print(
            f"OUT-OF-SAMPLE HOLDOUT VALIDATION (Seed={hs['holdout_seed']}, "
            f"{hs['holdout_matches_per_opp']} matches/opp x {len(hs['holdout_opponents'])} opps)"
        )
        print(
            f"  Champion Holdout Fit: {hs['champion_holdout_fitness']*100:.2f}% | "
            f"In-Sample Fit: {hs['champion_in_sample_fitness']*100:.2f}% | "
            f"Generalization Gap: {hs['generalization_gap']*100:+.2f}%"
        )
        for idx, fin in enumerate(hs["finalists"], start=1):
            print(
                f"  Holdout #{idx}: Fit={fin['holdout_fitness']*100:5.2f}% "
                f"(InSample={fin['in_sample_fitness']*100:5.2f}%) | "
                f"Mean={fin['holdout_mean_wr']*100:5.2f}% | Min={fin['holdout_min_wr']*100:5.2f}% | "
                f"{fin['summary']}"
            )
        print("-" * 92)

    print("\n" + "#" * 92)
    print(
        f"GA OPTIMIZATION FINISHED IN {total_elapsed:.1f}s "
        f"({len(optimizer.history)}/{args.generations} gens | Stop Reason: {optimizer.stop_reason})"
    )
    print(
        f"CHAMPION FITNESS: {champion.fitness*100:.2f}% | "
        f"MEAN WR: {champion.mean_wr*100:.2f}% | "
        f"MIN WR: {champion.min_wr*100:.2f}% "
        f"(1st: {champion.first_wr*100:.1f}%, 2nd: {champion.second_wr*100:.1f}%)"
    )
    print("#" * 92)
    print("\nChampion 50-Card Main Deck List:")
    for card_name, count in champion.chromosome.to_main_deck().items():
        print(f"  {count}x {card_name}")

    saved = save_ga_champion_and_history(
        champion=champion,
        history=optimizer.history,
        profile_key=args.profile_key,
        upsert_to_decks=not args.no_save_deck,
        history_filename=args.history_filename,
        max_copy_overrides=max_copy_overrides,
        holdout_summary=optimizer.holdout_summary,
    )
    print(f"\nSaved Evolution History JSON : {saved['history_json']}")
    if "deck_json" in saved:
        print(f"Upserted Champion Profile    : {saved['deck_json']} (key='{args.profile_key}')")

    if args.final_benchmark > 0 and not args.no_save_deck:
        print(
            f"\nRunning Final Precision Gauntlet ({args.final_benchmark} matches/opponent) for '{args.profile_key}'..."
        )
        all_res = []
        for idx, opp in enumerate(opponents, start=1):
            res = run_matchup(
                deck1_key=args.profile_key,
                deck2_key=opp,
                total_matches=args.final_benchmark,
                seed_base=args.seed + 900000 + idx * 10000,
            )
            create_matchup_workbook(res)
            all_res.append(res)
        master_path = config.get_report_path(f"Altmile_GA_Champion_{args.final_benchmark}_Matches_Master_Report.xlsx")
        create_master_report(all_res, output_path=str(master_path))
        print(f"Final Master Excel Report    : {master_path}")


if __name__ == "__main__":
    main()
