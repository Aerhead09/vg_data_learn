"""
Monte Carlo Simulation: Altmile Preconstruct Tuning 1 vs Liael=Odium (1,000 Matches)
"""
import time
import os
from runners.match_runner import run_matchup
from runners.excel_reporter import create_matchup_workbook

def progress_tracker(done: int, total: int, msg: str):
    if done % 200 == 0 or done == total:
        pct = (done / total) * 100
        print(f"  [{done:>4}/{total:<4}] ({pct:>5.1f}%) | {msg}")

def main():
    print(">>> Running 1,000 matches: Altmile Preconstruct Tuning 1 vs Liael=Odium <<<")
    t0 = time.time()
    res = run_matchup(
        deck1_key="altmile_tuning_1_preconstruct",
        deck2_key="liael_odium",
        total_matches=1000,
        seed_base=42,
        progress_cb=progress_tracker,
    )
    t_elapsed = time.time() - t0
    print(f"\n[MATCHUP SUMMARY: {res['deck1_label']} vs {res['deck2_label']}]")
    print(f"  Total Matches: {res['total_matches']:,} (Duration: {t_elapsed:.2f}s | {res['total_matches']/t_elapsed:.1f} games/s)")
    print(f"  Deck 1 (Altmile) Going 1st: {res['d1_first_wins']}/{res['half_matches']} ({res['d1_first_wr']*100:.2f}%)")
    print(f"  Deck 1 (Altmile) Going 2nd: {res['d1_second_wins']}/{res['half_matches']} ({res['d1_second_wr']*100:.2f}%)")
    print(f"  Deck 1 Overall Win Rate:    {res['total_d1_wins']}/{res['total_matches']} ({res['d1_overall_wr']*100:.2f}% +- {res['margin_of_error_95']*100:.2f}%)")
    print(f"  Deck 2 Overall Win Rate:    {res['total_d2_wins']}/{res['total_matches']} ({res['d2_overall_wr']*100:.2f}% +- {res['margin_of_error_95']*100:.2f}%)")
    print(f"  Average Turns per Game:     {res['avg_turns']:.2f}")

    wb_path = create_matchup_workbook(res)
    print(f"  -> Matchup Excel Report saved: {wb_path}")

if __name__ == "__main__":
    main()
