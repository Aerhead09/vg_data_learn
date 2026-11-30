"""
Cardfight!! Vanguard Simulator - Unified Genetic Algorithm CLI Runner
=====================================================================
Deck-agnostic Two-Stage Common Random Numbers (CRN) evolutionary optimizer CLI.
Works with any deck spec registered in `ga/registry.py` (built-in or custom
`FlexDeckSpec` / `BaseDeckSpec` targets).

Usage examples:
  # List all registered GA targets:
  python run_ga.py --list-targets

  # Quick smoke run on any target:
  python run_ga.py --target altmile --pop-size 8 --generations 2 --stage1-matches 20 --stage2-matches 20 --top-k 2 --holdout-matches 0 --no-save-deck

  # Standard parallel evolution on another target:
  python run_ga.py --target liael_draconis --pop-size 24 --generations 12 --workers 8
"""

import argparse
import glob
import json
import os
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import config
from ga import (
    EvaluationResult,
    GenericGAOptimizer,
    PolicyThetaTuner,
    get_spec,
    list_specs,
    save_generic_champion_and_history,
)
from runners import create_master_report, create_matchup_workbook, run_matchup


def _parse_max_copies(items: List[str], flex_card_names: Sequence[str]) -> Dict[str, int]:
    """Parses CARD=INT constraints against the target spec's flex card names (exact or unique substring)."""
    overrides: Dict[str, int] = {}
    for raw in items:
        if "=" not in raw:
            raise ValueError(f"Invalid --max-copies entry '{raw}', expected CARD=INT.")
        key, val_s = raw.split("=", 1)
        key, val = key.strip(), int(val_s.strip())
        if not flex_card_names:
            overrides[key] = val
            continue
        if key in flex_card_names:
            overrides[key] = val
            continue
        matches = [n for n in flex_card_names if key.lower() in n.lower()]
        if len(matches) != 1:
            raise ValueError(
                f"Ambiguous or unknown flex card '{key}' in --max-copies (matches={matches})."
            )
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


def main(argv: Optional[Sequence[str]] = None):
    parser = argparse.ArgumentParser(
        description="Unified Deck-Agnostic Genetic Algorithm Deck Optimizer (CR 4.59)"
    )
    parser.add_argument(
        "--target",
        type=str,
        default="altmile",
        help=f"Registered GA target spec (available: {', '.join(list_specs())}; default: altmile)",
    )
    parser.add_argument(
        "--list-targets",
        action="store_true",
        help="List all registered GA deck specs and exit",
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
        default=None,
        help="Early-stop after N consecutive stagnant generations (0 to disable, default: spec default)",
    )
    parser.add_argument("--crossover-rate", type=float, default=0.75, help="Crossover probability (default: 0.75)")
    parser.add_argument(
        "--stage1-matches",
        type=int,
        default=None,
        help="Stage 1 screening matches per opponent (default: spec default)",
    )
    parser.add_argument(
        "--stage2-matches",
        type=int,
        default=None,
        help="Stage 2 additional validation matches per opponent for Top-K (default: spec default)",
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
        default=None,
        help="List of opponent profile keys for the gauntlet (default: spec's default gauntlet)",
    )
    parser.add_argument(
        "--full-meta",
        action="store_true",
        help="Use the target spec's full meta opponent pool (training + holdout archetypes)",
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
        help="Keep identical CRN seed across all generations",
    )
    parser.add_argument(
        "--max-seed-ratio",
        type=float,
        default=None,
        help="Maximum fraction of Generation 0 occupied by warm-start seeds (default: spec default)",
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
        default=None,
        help="Fraction of fresh uniform-explore immigrants injected every generation (default: spec default)",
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
        help="Evaluate final holdout validation across the target spec's full meta pool",
    )
    parser.add_argument(
        "--profile-key",
        type=str,
        default=None,
        help="Profile key when saving the winning deck to data/decks/<archetype>.json",
    )
    parser.add_argument(
        "--profile-name",
        type=str,
        default=None,
        help="Custom display name for the saved champion deck profile",
    )
    parser.add_argument(
        "--no-save-deck",
        action="store_true",
        help="Do not upsert the champion profile into data/decks/<archetype>.json",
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
        default=None,
        help="Output JSON filename under reports/ for evolution history",
    )
    parser.add_argument(
        "--selection-mode",
        type=str,
        choices=["scalar", "nsga2"],
        default="scalar",
        help="Selection strategy: 'scalar' (weighted Mean+Min WR) or 'nsga2' (Pareto front) (default: scalar)",
    )
    parser.add_argument(
        "--surrogate",
        action="store_true",
        help="Enable Surrogate-Assisted GA pre-screening before Stage 1 Monte Carlo",
    )
    parser.add_argument(
        "--surrogate-pool-factor",
        type=int,
        default=3,
        help="Oversampling multiplier for surrogate pre-screening pool (default: 3)",
    )
    parser.add_argument(
        "--surrogate-explore-ratio",
        type=float,
        default=0.25,
        help="Random exploration fraction kept during surrogate pre-screening (default: 0.25)",
    )
    parser.add_argument(
        "--surrogate-history",
        nargs="*",
        default=[],
        help="Optional history JSON file(s) or glob patterns under reports/ to warm-start surrogate model",
    )
    parser.add_argument(
        "--tune-policy",
        type=str,
        default=None,
        help="Run PolicyThetaTuner (Phase 2A) for the given deck profile key instead of decklist GA",
    )
    parser.add_argument(
        "--co-evolve-policy",
        action="store_true",
        help="Jointly co-evolve 50-card deck composition AND universal PolicyParams (theta) together",
    )
    parser.add_argument(
        "--theta-sigma",
        type=float,
        default=0.12,
        help="Mutation step size (normalized [0,1]) for PolicyParams during co-evolution (default: 0.12)",
    )

    args = parser.parse_args(argv)

    if args.tune_policy:
        spec = get_spec(args.target)
        opponents = (
            list(spec.full_meta_opponents)
            if args.full_meta
            else (list(args.opponents) if args.opponents else list(spec.default_opponents))
        )
        m_per_opp = spec.default_stage1_matches if args.stage1_matches is None else args.stage1_matches
        print("=" * 92)
        print(f"   UNIVERSAL POLICY THETA TUNER (Phase 2A) | PROFILE: {args.tune_policy}")
        print(f"   Iterations: {args.generations} | Pop: {args.pop_size} | Matches/Opp: {m_per_opp} | Workers: {args.workers}")
        print(f"   Opponents: {', '.join(opponents)}")
        print("=" * 92)
        tuner = PolicyThetaTuner(
            deck_profile_key=args.tune_policy,
            opponents=opponents,
            matches_per_opp=m_per_opp,
            iterations=args.generations,
            pop_size=args.pop_size,
            min_wr_weight=args.min_wr_weight,
            seed=args.seed,
            workers=args.workers,
            rotate_seeds=args.rotate_seeds,
        )
        base_res, best_res = tuner.optimize(
            iter_cb=lambda it, r, sig: print(
                f"  [Iter {it:02d}] Fit={r.fitness*100:.2f}% | Mean={r.mean_wr*100:.2f}% | "
                f"Min={r.min_wr*100:.2f}% | sigma={sig:.3f}"
            )
        )
        print("-" * 92)
        print(f"Baseline Theta Fit: {base_res.fitness*100:.2f}% (Mean={base_res.mean_wr*100:.2f}%, Min={base_res.min_wr*100:.2f}%)")
        print(f"Best     Theta Fit: {best_res.fitness*100:.2f}% (Mean={best_res.mean_wr*100:.2f}%, Min={best_res.min_wr*100:.2f}%)")
        out_name = args.history_filename or f"theta_tuning_{args.tune_policy}.json"
        out_path = config.REPORTS_DIR / out_name
        out_path.write_text(
            json.dumps(
                {
                    "deck_profile_key": args.tune_policy,
                    "opponents": opponents,
                    "baseline_fitness": round(base_res.fitness, 4),
                    "best_fitness": round(best_res.fitness, 4),
                    "best_params": best_res.params.to_dict(),
                    "iterations": tuner.history,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        print(f"Saved Theta Tuning Report: {out_path}")
        return

    if args.list_targets:
        print("Registered GA Targets:")
        print("-" * 72)
        for key in list_specs():
            sp = get_spec(key)
            print(
                f"  {sp.name:<18} | {sp.display_name:<24} | "
                f"Archetype: {sp.archetype:<15} | Flex genes: {len(sp.flex_card_names)}"
            )
        print("-" * 72)
        return

    spec = get_spec(args.target)
    max_copy_overrides = _parse_max_copies(args.max_copies, spec.flex_card_names)
    opponents = (
        list(spec.full_meta_opponents)
        if args.full_meta
        else (list(args.opponents) if args.opponents else list(spec.default_opponents))
    )
    holdout_opponents = (
        list(spec.full_meta_opponents)
        if (args.holdout_full_meta or args.full_meta)
        else opponents
    )
    stage1_matches = spec.default_stage1_matches if args.stage1_matches is None else args.stage1_matches
    stage2_matches = spec.default_stage2_matches if args.stage2_matches is None else args.stage2_matches
    patience = spec.default_patience if args.patience is None else args.patience
    max_seed_ratio = spec.default_max_seed_ratio if args.max_seed_ratio is None else args.max_seed_ratio
    immigrant_rate = spec.default_immigrant_rate if args.immigrant_rate is None else args.immigrant_rate
    profile_key = args.profile_key or spec.default_profile_key
    history_filename = args.history_filename or spec.default_history_filename

    surrogate_paths: List[str] = []
    for pat in args.surrogate_history:
        expanded = sorted(glob.glob(pat))
        surrogate_paths.extend(expanded if expanded else [pat])

    print("=" * 92)
    print(f"   GENETIC ALGORITHM DECK OPTIMIZER | TARGET: {spec.display_name.upper()} ({spec.name})")
    print("=" * 92)
    print(
        f"Population: {args.pop_size} | Max Generations: {args.generations} | "
        f"Patience: {patience if patience > 0 else 'Disabled'} | "
        f"Elitism: {args.elitism} (minL1={args.min_elite_distance}) | Top-K: {args.top_k} | Workers: {args.workers}"
    )
    print(
        f"Stage 1: {stage1_matches} matches/opp | Stage 2: +{stage2_matches} matches/opp | "
        f"Mutation: {args.mutation_rate*100:.0f}% (Hyper: {args.hypermutation_rate*100:.0f}%) | "
        f"Selection: {args.selection_mode.upper()} | Surrogate: {'ON' if args.surrogate else 'OFF'} | "
        f"CoEv-Theta: {'ON' if args.co_evolve_policy else 'OFF'}"
    )
    print(
        f"Anti-Overfit     : RotateSeeds={args.rotate_seeds} | SeedCap={max_seed_ratio*100:.0f}% (minL1={args.min_seed_distance}) | "
        f"Immig/Gen={immigrant_rate*100:.0f}% | Holdout={args.holdout_matches} matches x {len(holdout_opponents)} opps"
    )
    if max_copy_overrides:
        caps_str = ", ".join(f"{k} <= {v}" for k, v in max_copy_overrides.items())
        print(f"Stock Locks      : {caps_str}")
    print(f"Opponents ({len(opponents)} equal-weight): {', '.join(opponents)}")
    print("=" * 92)

    t_total = time.time()
    optimizer = GenericGAOptimizer(
        spec=spec,
        pop_size=args.pop_size,
        generations=args.generations,
        elitism_count=args.elitism,
        mutation_rate=args.mutation_rate,
        crossover_rate=args.crossover_rate,
        stage1_matches=stage1_matches,
        stage2_matches=stage2_matches,
        top_k=args.top_k,
        min_wr_weight=args.min_wr_weight,
        opponents=opponents,
        seed=args.seed,
        workers=args.workers,
        rotate_seeds_per_gen=args.rotate_seeds,
        patience=patience,
        hypermutation_rate=args.hypermutation_rate,
        max_copy_overrides=max_copy_overrides,
        max_seed_ratio=max_seed_ratio,
        min_seed_distance=args.min_seed_distance,
        min_elite_distance=args.min_elite_distance,
        immigrant_rate=immigrant_rate,
        holdout_matches=args.holdout_matches,
        holdout_top_k=args.holdout_top_k,
        holdout_opponents=holdout_opponents,
        selection_mode=args.selection_mode,
        use_surrogate=args.surrogate,
        surrogate_pool_factor=args.surrogate_pool_factor,
        surrogate_explore_ratio=args.surrogate_explore_ratio,
        surrogate_history_paths=surrogate_paths or None,
        co_evolve_policy=args.co_evolve_policy,
        theta_sigma=args.theta_sigma,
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
                f"HYPERMUTATION ACTIVE (mut={eff_mut*100:.0f}% + fresh immigrants)"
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
            f"Generalization Gap: {hs['generalization_gap']*100:+.2f}% | "
            f"Holdout HV: {hs.get('holdout_hypervolume', 0.0):.4f}"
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

    if optimizer.pareto_front and args.selection_mode == "nsga2":
        print("\n" + "-" * 92)
        print(f"PARETO FRONT (NSGA-II: {len(optimizer.pareto_front)} non-dominated builds)")
        for idx, pf in enumerate(optimizer.pareto_front, start=1):
            print(
                f"  Pareto #{idx}: Mean={pf.mean_wr*100:5.2f}% | Min={pf.min_wr*100:5.2f}% | "
                f"Fit={pf.fitness*100:5.2f}% | {pf.chromosome.short_summary()}"
            )
        print("-" * 92)

    saved = save_generic_champion_and_history(
        spec=optimizer.spec,
        champion=champion,
        history=optimizer.history,
        profile_key=profile_key,
        profile_name=args.profile_name,
        upsert_to_decks=not args.no_save_deck,
        history_filename=history_filename,
        max_copy_overrides=max_copy_overrides,
        holdout_summary=optimizer.holdout_summary,
        pareto_front=optimizer.holdout_pareto_front if optimizer.holdout_pareto_front else optimizer.pareto_front,
        selection_mode=args.selection_mode,
    )
    print(f"\nSaved Evolution History JSON : {saved['history_json']}")
    if "deck_json" in saved:
        print(f"Upserted Champion Profile    : {saved['deck_json']} (key='{profile_key}')")

    if args.final_benchmark > 0 and not args.no_save_deck:
        print(
            f"\nRunning Final Precision Gauntlet ({args.final_benchmark} matches/opponent) for '{profile_key}'..."
        )
        all_res = []
        for idx, opp in enumerate(opponents, start=1):
            res = run_matchup(
                deck1_key=profile_key,
                deck2_key=opp,
                total_matches=args.final_benchmark,
                seed_base=args.seed + 900000 + idx * 10000,
            )
            create_matchup_workbook(res)
            all_res.append(res)
        master_path = config.get_report_path(
            f"{spec.name}_GA_Champion_{args.final_benchmark}_Matches_Master_Report.xlsx"
        )
        create_master_report(all_res, output_path=str(master_path))
        print(f"Final Master Excel Report    : {master_path}")


if __name__ == "__main__":
    main()
