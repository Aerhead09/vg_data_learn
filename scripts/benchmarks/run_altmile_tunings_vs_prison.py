"""
Monte Carlo Simulation: Altmile Preconstruct Tuning 1 vs Prison & Altmile Tuning 5 (Turnarr) vs Prison
======================================================================================================
Runs 1,000 matches per matchup (500 First / 500 Second, total 2,000 matches):
- Matchup 1: Altmile Preconstruct Tuning 1 vs Aurora Battle Princess, Seraph Purelight (WET16)
- Matchup 2: Altmile Tuning 5 (Turnarr + Idosfaro) vs Aurora Battle Princess, Seraph Purelight (WET16)
Generates full Excel workbooks and master tournament comparison matrix.
"""

import sys
import os
import time

from runners.match_runner import run_matchup
from runners.excel_reporter import create_matchup_workbook, create_master_report


def progress_tracker(done: int, total: int, msg: str):
    pct = (done / total) * 100
    bar_len = 25
    filled = int(bar_len * done // total)
    bar = "=" * filled + "-" * (bar_len - filled)
    print(f"  [{bar}] {done:>4}/{total:<4} ({pct:>5.1f}%) | {msg}", flush=True)


def main():
    print(r"""
================================================================================
   MONTE CARLO SIMULATION: ALTMILE VARIANTS VS BRANDT GATE PRISON (WET16)
   Comparing: Tuning 1 Pre-Construct vs Tuning 5 (Turnarr) (1,000 Matches Each)
================================================================================
    """)

    opp_key = "seraph_snow_wet16"
    opp_label = "Aurora Battle Princess, Seraph Purelight (DZ-BT11 WET16)"

    subjects = [
        ("altmile_tuning_1_preconstruct", "Tuned Altmile (Tuning 1 Pre-Construct)"),
        ("altmile_tuning_5", "Tuned Altmile (Tuning 5 - Turnarr & Idosfaro)"),
    ]

    results = []

    for subj_key, subj_label in subjects:
        print(f"\n>>> LAUNCHING MATCHUP: {subj_label} vs {opp_label} (1,000 Matches) <<<")
        t0 = time.time()
        res = run_matchup(
            deck1_key=subj_key,
            deck2_key=opp_key,
            total_matches=1000,
            seed_base=42,
            progress_cb=progress_tracker,
        )
        t_elapsed = time.time() - t0
        results.append(res)

        print(f"\n" + "=" * 80)
        print(f"[MATCHUP SUMMARY: {res['deck1_label']} vs {res['deck2_label']}]")
        print(f"=" * 80)
        print(f"  Total Matches:              {res['total_matches']:,} (Duration: {t_elapsed:.2f}s | {res['total_matches']/t_elapsed:.1f} games/s)")
        print(f"  Deck 1 (Altmile) Going 1st: {res['d1_first_wins']}/{res['half_matches']} ({res['d1_first_wr']*100:.2f}%)")
        print(f"  Deck 1 (Altmile) Going 2nd: {res['d1_second_wins']}/{res['half_matches']} ({res['d1_second_wr']*100:.2f}%)")
        print(f"  Deck 1 Overall Win Rate:    {res['total_d1_wins']}/{res['total_matches']} ({res['d1_overall_wr']*100:.2f}% ± {res['margin_of_error_95']*100:.2f}%)")
        print(f"  Deck 2 (Seraph)  Going 1st: {res['d2_first_wins']}/{res['half_matches']} ({res['d2_first_wr']*100:.2f}%)")
        print(f"  Deck 2 (Seraph)  Going 2nd: {res['d2_second_wins']}/{res['half_matches']} ({res['d2_second_wr']*100:.2f}%)")
        print(f"  Deck 2 Overall Win Rate:    {res['total_d2_wins']}/{res['total_matches']} ({res['d2_overall_wr']*100:.2f}% ± {res['margin_of_error_95']*100:.2f}%)")
        print(f"  Average Turns per Game:     {res['avg_turns']:.2f}")

        # Save individual matchup report
        wb_path = create_matchup_workbook(res)
        print(f"  -> Matchup Excel Report saved: {wb_path}")

    # Generate master matrix
    master_path = os.path.join("reports", "Altmile_Tunings_vs_Seraph_Snow_Master_Report.xlsx")
    saved_master = create_master_report(results, master_path)
    print(f"\n>>> MASTER COMPARISON REPORT SAVED: {saved_master} <<<")

    print("\n================================================================================")
    print("                     FINAL HEAD-TO-HEAD COMPARISON TABLE")
    print("================================================================================")
    print(f"{'Altmile Deck Variant':<42} | {'1st WR%':<10} | {'2nd WR%':<10} | {'Overall Altmile WR%':<22} | {'Avg Turns':<10}")
    print("-" * 105)
    for r in results:
        name = r["deck1_label"]
        print(f"{name:<42} | {r['d1_first_wr']*100:>8.2f}% | {r['d1_second_wr']*100:>8.2f}% | {r['d1_overall_wr']*100:>6.2f}% (±{r['margin_of_error_95']*100:.2f}%) | {r['avg_turns']:>9.2f}")
    print("-" * 105)


if __name__ == "__main__":
    main()
