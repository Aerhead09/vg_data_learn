"""
Cardfight!! Vanguard D-Standard: Meta Triangle Benchmark
=========================================================
Executes 3,000 matches across the Tier-1 Triangle:
1. Varga Dragres "Tensei" vs Zerith Mirazh (1,000 matches)
2. Zerith Mirazh vs Max-Tune Rezael Veritas (1,000 matches)
3. Varga Dragres "Tensei" vs Max-Tune Rezael Veritas (1,000 matches)

Strict 50/50 First/Second split. Generates detailed Excel reports.
"""

import sys
import time
from pathlib import Path

# Add project root to path
ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import config
from runners import run_matchup, create_matchup_workbook, create_master_report


def format_progress(done: int, total: int, msg: str):
    pct = (done / total) * 100
    bar_len = 25
    filled = int(bar_len * done // total)
    bar = "=" * filled + "-" * (bar_len - filled)
    print(f"[{bar}] {done:>5}/{total:<5} ({pct:>5.1f}%) | {msg}")


def main():
    print("=" * 80)
    print("TIER-1 META TRIANGLE BENCHMARK: VARGA vs ZERITH vs REZAEL (3,000 MATCHES)")
    print("CR ver. 4.45 Compliant | 1,000 Matches per Matchup (500 First / 500 Second)")
    print("=" * 80)

    matchups = [
        ("varga_tensei", "zerith_mirazh", "Varga vs Mirazh"),
        ("zerith_mirazh", "rezael_veritas", "Mirazh vs Rezael"),
        ("varga_tensei", "rezael_veritas", "Varga vs Rezael"),
    ]

    all_results = []
    t0 = time.time()

    for idx, (d1, d2, label) in enumerate(matchups, start=1):
        print(f"\n>>> [{idx}/3] Simulating {label} ({d1} vs {d2}) [1,000 Matches]...")
        t_sub = time.time()
        res = run_matchup(
            deck1_key=d1,
            deck2_key=d2,
            total_matches=1000,
            seed_base=1000 * idx + 42,
            progress_cb=format_progress,
        )
        sub_elapsed = time.time() - t_sub
        wb_path = create_matchup_workbook(res)
        print(f"  -> Completed in {sub_elapsed:.2f}s!")
        print(f"  -> {res['deck1_label']}: {res['total_d1_wins']}/1000 ({res['d1_overall_wr']*100:.2f}%) [1st: {res['d1_first_wr']*100:.1f}%, 2nd: {res['d1_second_wr']*100:.1f}%]")
        print(f"  -> {res['deck2_label']}: {res['total_d2_wins']}/1000 ({res['d2_overall_wr']*100:.2f}%) [1st: {res['d2_first_wr']*100:.1f}%, 2nd: {res['d2_second_wr']*100:.1f}%]")
        print(f"  -> Report: {wb_path}")
        all_results.append(res)

    master_path = config.REPORTS_DIR / "Meta_Triangle_Varga_Zerith_Rezael_Master_Report.xlsx"
    create_master_report(all_results, output_path=str(master_path))

    total_time = time.time() - t0
    print("\n" + "=" * 80)
    print(f"ALL 3,000 MATCHES COMPLETED SUCCESSFULLY IN {total_time:.2f}s!")
    print(f"Master Matrix Report: {master_path}")
    print("=" * 80)


if __name__ == "__main__":
    main()
