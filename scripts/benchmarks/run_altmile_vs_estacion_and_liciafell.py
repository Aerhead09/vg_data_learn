"""
Monte Carlo Simulation: Altmile Preconstruct Tuning 1 vs Estacion & Liciafell
=============================================================================
Runs 1,000 matches per matchup (500 First / 500 Second, total 2,000 matches):
- Matchup 1: Altmile Preconstruct Tuning 1 vs Estacion Kachidoki
- Matchup 2: Altmile Preconstruct Tuning 1 vs Liciafell 'Fantôme'
Generates full Excel workbooks and master tournament matrix.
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
    print(f"  [{bar}] {done:>4}/{total:<4} ({pct:>5.1f}%) | {msg}")


def main():
    print(r"""
================================================================================
   MONTE CARLO SIMULATION: ALTMILE PRECONSTRUCT TUNING 1 VS ESTACION & LICIAFELL
   Standard Setting: 1,000 Matches per Matchup (500 Going First / 500 Going Second)
================================================================================
    """)

    deck_subject = "altmile_tuning_1_preconstruct"
    opponents = [
        ("estacion", "Estacion Kachidoki (DZ-BT16 Stoicheia)"),
        ("liciafell", "Liciafell 'Fantome' (DZ-BT16 Dragon Empire)"),
    ]

    results = []

    for opp_key, opp_label in opponents:
        print(f"\n>>> LAUNCHING MATCHUP: Altmile Preconstruct vs {opp_label} (1,000 Matches) <<<")
        t0 = time.time()
        res = run_matchup(
            deck1_key=deck_subject,
            deck2_key=opp_key,
            total_matches=1000,
            seed_base=42,
            progress_cb=progress_tracker,
        )
        t_elapsed = time.time() - t0
        results.append(res)

        print(f"\n[MATCHUP SUMMARY: {res['deck1_label']} vs {res['deck2_label']}]")
        print(f"  Total Matches: {res['total_matches']:,} (Duration: {t_elapsed:.2f}s | {res['total_matches']/t_elapsed:.1f} games/s)")
        print(f"  Deck 1 (Altmile) Going 1st: {res['d1_first_wins']}/{res['half_matches']} ({res['d1_first_wr']*100:.2f}%)")
        print(f"  Deck 1 (Altmile) Going 2nd: {res['d1_second_wins']}/{res['half_matches']} ({res['d1_second_wr']*100:.2f}%)")
        print(f"  Deck 1 Overall Win Rate:    {res['total_d1_wins']}/{res['total_matches']} ({res['d1_overall_wr']*100:.2f}% ± {res['margin_of_error_95']*100:.2f}%)")
        print(f"  Deck 2 Overall Win Rate:    {res['total_d2_wins']}/{res['total_matches']} ({res['d2_overall_wr']*100:.2f}% ± {res['margin_of_error_95']*100:.2f}%)")
        print(f"  Average Turns per Game:     {res['avg_turns']:.2f}")

        # Save individual matchup report
        wb_path = create_matchup_workbook(res)
        print(f"  -> Matchup Excel Report saved: {wb_path}")

    # Generate master matrix
    master_path = os.path.join("reports", "Altmile_Preconstruct_vs_Estacion_and_Liciafell_Master_Report.xlsx")
    saved_master = create_master_report(results, master_path)
    print(f"\n>>> MASTER TOURNAMENT REPORT SAVED: {saved_master} <<<")

    print("\n================================================================================")
    print("                     FINAL HEAD-TO-HEAD COMPARISON TABLE")
    print("================================================================================")
    print(f"{'Opponent Deck':<38} | {'1st WR%':<10} | {'2nd WR%':<10} | {'Overall Altmile WR%':<22} | {'Avg Turns':<10}")
    print("-" * 100)
    for r in results:
        opp_name = r["deck2_label"]
        print(f"{opp_name:<38} | {r['d1_first_wr']*100:>8.2f}% | {r['d1_second_wr']*100:>8.2f}% | {r['d1_overall_wr']*100:>6.2f}% (±{r['margin_of_error_95']*100:.2f}%) | {r['avg_turns']:>9.2f}")
    print("-" * 100)


if __name__ == "__main__":
    main()
