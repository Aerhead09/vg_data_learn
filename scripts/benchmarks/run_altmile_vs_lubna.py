"""
Monte Carlo Simulation: Altmile Preconstruct Tuning 1 vs Ghost Meets Gal (Lubna & Santhi 2F596G)
================================================================================================
Runs 1,000 matches (500 First / 500 Second):
- Deck 1: Tuned Altmile (Tuning 1 Pre-Construct)
- Deck 2: Ghost meets Gal (Lubna & Santhi / DZ-SS19 2F596G D-Legion)
Generates full Excel workbook and terminal analytics.
"""

import sys
import os
import time

from runners.match_runner import run_matchup
from runners.excel_reporter import create_matchup_workbook


def progress_tracker(done: int, total: int, msg: str):
    pct = (done / total) * 100
    bar_len = 25
    filled = int(bar_len * done // total)
    bar = "=" * filled + "-" * (bar_len - filled)
    print(f"  [{bar}] {done:>4}/{total:<4} ({pct:>5.1f}%) | {msg}", flush=True)


def main():
    print(r"""
================================================================================
   MONTE CARLO SIMULATION: ALTMILE TUNING 1 VS GHOST MEETS GAL (LUBNA & SANTHI)
   Standard Setting: 1,000 Matches (500 Going First / 500 Going Second)
================================================================================
    """)

    deck_d1 = "altmile_tuning_1_preconstruct"
    deck_d2 = "lubna_santhi_2f596g"

    print(f"\n>>> LAUNCHING 1,000 MATCHES SIMULATION <<<")
    t0 = time.time()
    res = run_matchup(
        deck1_key=deck_d1,
        deck2_key=deck_d2,
        total_matches=1000,
        seed_base=42,
        progress_cb=progress_tracker,
    )
    t_elapsed = time.time() - t0

    print(f"\n" + "=" * 80)
    print(f"[MATCHUP SUMMARY: {res['deck1_label']} vs {res['deck2_label']}]")
    print(f"=" * 80)
    print(f"  Total Matches:                {res['total_matches']:,} (Duration: {t_elapsed:.2f}s | {res['total_matches']/t_elapsed:.1f} games/s)")
    print(f"  Deck 1 (Altmile) Going 1st:   {res['d1_first_wins']}/{res['half_matches']} ({res['d1_first_wr']*100:.2f}%)")
    print(f"  Deck 1 (Altmile) Going 2nd:   {res['d1_second_wins']}/{res['half_matches']} ({res['d1_second_wr']*100:.2f}%)")
    print(f"  Deck 1 Overall Win Rate:      {res['total_d1_wins']}/{res['total_matches']} ({res['d1_overall_wr']*100:.2f}% ± {res['margin_of_error_95']*100:.2f}%)")
    print(f"  Deck 2 (Lubna) Going 1st:     {res['d2_first_wins']}/{res['half_matches']} ({res['d2_first_wr']*100:.2f}%)")
    print(f"  Deck 2 (Lubna) Going 2nd:     {res['d2_second_wins']}/{res['half_matches']} ({res['d2_second_wr']*100:.2f}%)")
    print(f"  Deck 2 Overall Win Rate:      {res['total_d2_wins']}/{res['total_matches']} ({res['d2_overall_wr']*100:.2f}% ± {res['margin_of_error_95']*100:.2f}%)")
    print(f"  Average Turns per Game:       {res['avg_turns']:.2f}")

    # Key Card Telemetries
    print(f"\n" + "-" * 80)
    print(f"  [KEY CARD TELEMETRY: GHOST MEETS GAL (LUBNA & SANTHI)]")
    print(f"-" * 80)
    tel_d2 = res.get("d2_telemetry", {})
    for card_name, tel in tel_d2.items():
        if any(k in card_name for k in ["ルブナ", "サンティ", "セルジャーン", "ヒガナ", "フランセット", "ペチー", "ユイカ"]):
            print(f"  * {card_name:<30} | Drawn: {tel.total_drawn:>4} | Calls: {tel.called_to_rc:>4} | Attacks: {tel.attacks_made:>4} | Skill Acts: {tel.skill_activations:>4}")

    # Key Card Telemetries for Altmile
    print(f"\n" + "-" * 80)
    print(f"  [KEY CARD TELEMETRY: ALTMILE TUNING 1 PRE-CONSTRUCT]")
    print(f"-" * 80)
    tel_d1 = res.get("d1_telemetry", {})
    for card_name, tel in tel_d1.items():
        if any(k in card_name for k in ["Altmile", "Whitfred", "Livarot", "Cerrgaon", "Lien", "Sicilus", "Yscudyyd"]):
            print(f"  * {card_name:<35} | Drawn: {tel.total_drawn:>4} | Calls: {tel.called_to_rc:>4} | Attacks: {tel.attacks_made:>4} | Skill Acts: {tel.skill_activations:>4}")

    # Save individual matchup report
    wb_path = create_matchup_workbook(res)
    print(f"\n  -> Matchup Excel Report saved: {wb_path}")


if __name__ == "__main__":
    main()
