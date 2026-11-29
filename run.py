"""
Cardfight!! Vanguard Simulation Environment - Master CLI Runner
===============================================================
Command-line interface to execute head-to-head simulations, tournament gauntlets,
and generate publication-grade Excel reports.

Usage examples:
  python run.py --list-decks
  python run.py --deck1 altmile_tuning_1 --deck2 rezael_veritas --matches 1000
  python run.py --deck1 estacion --deck2 rezael_veritas --matches 1000
  python run.py --preset altmile_vs_meta --matches 1000
  python run.py --preset estacion_vs_meta --matches 500
"""

import sys
import argparse
import time
from typing import List, Dict, Any

import config
from runners import run_matchup, create_matchup_workbook, create_master_report


PRESETS = {
    "altmile_vs_meta": {
        "description": "Altmile Tuning 1 vs Tier 1 Field (Rezael, Varga, Aichi, Zerith)",
        "subject": "altmile_tuning_1",
        "opponents": ["rezael_veritas", "varga_tensei", "maxtune_aichi", "zerith_mirazh"],
    },
    "estacion_vs_meta": {
        "description": "Estacion Kachidoki vs Tier 1 Field (Rezael, Varga, Aichi, Zerith)",
        "subject": "estacion",
        "opponents": ["rezael_veritas", "varga_tensei", "maxtune_aichi", "zerith_mirazh"],
    },
    "precon_vs_meta": {
        "description": "Preconstruct Altmile vs Tier 1 Field (Rezael, Varga, Aichi, Zerith)",
        "subject": "altmile_tuning_1_preconstruct",
        "opponents": ["rezael_veritas", "varga_tensei", "maxtune_aichi", "zerith_mirazh"],
    },
}


def print_banner():
    print(r"""
================================================================================
   CARDFIGHT!! VANGUARD D-STANDARD MONTE CARLO SIMULATOR (CR ver. 4.45)
================================================================================
    """)


def list_decks():
    db = config.load_card_database()
    profiles = db.get("deck_profiles", {})
    print(f"\nAvailable Deck Profiles ({len(profiles)} total):")
    print("-" * 80)
    print(f"{'Profile Key':<30} | {'Deck Name':<45}")
    print("-" * 80)
    for key, p in sorted(profiles.items()):
        name = p.get("name", "Unknown")
        print(f"{key:<30} | {name:<45}")
    print("-" * 80)


def format_progress(done: int, total: int, msg: str):
    pct = (done / total) * 100
    bar_len = 25
    filled = int(bar_len * done // total)
    bar = "=" * filled + "-" * (bar_len - filled)
    print(f"[{bar}] {done:>5}/{total:<5} ({pct:>5.1f}%) | {msg}")


def main():
    parser = argparse.ArgumentParser(
        description="Cardfight!! Vanguard D-Standard Monte Carlo Simulator CLI"
    )
    parser.add_argument("--deck1", type=str, help="Subject deck profile key")
    parser.add_argument("--deck2", type=str, help="Opponent deck profile key")
    parser.add_argument("--matches", type=int, default=1000, help="Total matches to simulate (default: 1000)")
    parser.add_argument("--seed", type=int, default=42, help="Base random seed (default: 42)")
    parser.add_argument("--preset", type=str, choices=list(PRESETS.keys()), help="Run a predefined tournament preset")
    parser.add_argument("--list-decks", action="store_true", help="List all available deck profiles and exit")
    parser.add_argument("--report", type=str, default=None, help="Custom report output filename")

    args = parser.parse_args()

    print_banner()

    if args.list_decks:
        list_decks()
        return

    # Preset Gauntlet
    if args.preset:
        preset_info = PRESETS[args.preset]
        subject = preset_info["subject"]
        opponents = preset_info["opponents"]
        total_pairs = len(opponents)
        matches_per = args.matches

        print(f"Running Preset Gauntlet: {preset_info['description']}")
        print(f"Total Matchups: {total_pairs} | Matches per Matchup: {matches_per:,} | Total: {total_pairs * matches_per:,} matches\n")

        all_results: List[Dict[str, Any]] = []
        t_start = time.time()

        for idx, opp in enumerate(opponents, start=1):
            print(f"\n>>> [{idx}/{total_pairs}] Simulating {subject} vs {opp} ({matches_per} matches)...")
            res = run_matchup(
                deck1_key=subject,
                deck2_key=opp,
                total_matches=matches_per,
                seed_base=args.seed + (idx * 10000),
                progress_cb=format_progress,
            )
            indiv_path = create_matchup_workbook(res)
            print(f"  -> Matchup complete! {res['deck1_label']} WR: {res['d1_overall_wr']*100:.2f}% (1st: {res['d1_first_wr']*100:.1f}%, 2nd: {res['d1_second_wr']*100:.1f}%)")
            print(f"  -> Report saved: {indiv_path}")
            all_results.append(res)

        # Generate Master Matrix
        master_path = create_master_report(all_results)
        t_total = time.time() - t_start
        print(f"\n" + "=" * 80)
        print(f"GAUNTLET COMPLETE in {t_total:.2f}s!")
        print(f"Master Matrix Report: {master_path}")
        print("=" * 80)
        return

    # Head-to-Head Single Matchup
    if not args.deck1 or not args.deck2:
        parser.print_help()
        print("\n[ERROR] Both --deck1 and --deck2 must be specified (or use --preset / --list-decks).")
        sys.exit(1)

    print(f"Simulating Head-to-Head: {args.deck1} vs {args.deck2}")
    print(f"Matches: {args.matches:,} (Split: {args.matches//2:,} 1st / {args.matches//2:,} 2nd) | Seed: {args.seed}\n")

    result = run_matchup(
        deck1_key=args.deck1,
        deck2_key=args.deck2,
        total_matches=args.matches,
        seed_base=args.seed,
        progress_cb=format_progress,
    )

    out_file = config.get_report_path(args.report) if args.report else None
    report_path = create_matchup_workbook(result, output_path=str(out_file) if out_file else None)

    margin = result.get("margin_of_error_95", 0.0)
    print("\n" + "=" * 80)
    print("SIMULATION SUMMARY")
    print("=" * 80)
    print(f"Deck 1 ({result['deck1_label']}):")
    print(f"  - Going First WR : {result['d1_first_wins']}/{result['half_matches']} ({result['d1_first_wr']*100:.2f}%)")
    print(f"  - Going Second WR: {result['d1_second_wins']}/{result['half_matches']} ({result['d1_second_wr']*100:.2f}%)")
    print(f"  - Overall WR     : {result['total_d1_wins']}/{result['total_matches']} ({result['d1_overall_wr']*100:.2f}%) [+/- {margin*100:.2f}%]")
    print(f"\nDeck 2 ({result['deck2_label']}):")
    print(f"  - Going First WR : {result['d2_first_wins']}/{result['half_matches']} ({result['d2_first_wr']*100:.2f}%)")
    print(f"  - Going Second WR: {result['d2_second_wins']}/{result['half_matches']} ({result['d2_second_wr']*100:.2f}%)")
    print(f"  - Overall WR     : {result['total_d2_wins']}/{result['total_matches']} ({result['d2_overall_wr']*100:.2f}%) [+/- {margin*100:.2f}%]")
    print(f"\nAverage Turns: {result['avg_turns']:.2f}")
    print(f"Excel Report Generated: {report_path}")
    print("=" * 80)


if __name__ == "__main__":
    main()
