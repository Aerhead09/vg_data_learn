"""
Cardfight!! Vanguard D-Standard: DZ-BT16 Meta Gauntlet
======================================================
Simulates Estacion "Kachidoki" and Lisciafael "Fantôme" against the Tier-1 Big Three:
1. Varga Dragres "Tensei" vs Estacion "Kachidoki" (1,000 matches)
2. Varga Dragres "Tensei" vs Lisciafael "Fantôme" (1,000 matches)
3. Zerith Mirazh vs Estacion "Kachidoki" (1,000 matches)
4. Zerith Mirazh vs Lisciafael "Fantôme" (1,000 matches)
5. Max-Tune Rezael Veritas vs Estacion "Kachidoki" (1,000 matches)
6. Max-Tune Rezael Veritas vs Lisciafael "Fantôme" (1,000 matches)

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
    print("DZ-BT16 TOP META GAUNTLET: ESTACION & LISCIAFAEL vs VARGA, MIRAZH, REZAEL")
    print("CR ver. 4.45 Compliant | 6,000 Total Matches (500 First / 500 Second per Pair)")
    print("=" * 80)

    matchups = [
        ("varga_tensei", "estacion", "Varga vs Estacion"),
        ("varga_tensei", "liciafell", "Varga vs Liciafell"),
        ("zerith_mirazh", "estacion", "Mirazh vs Estacion"),
        ("zerith_mirazh", "liciafell", "Mirazh vs Liciafell"),
        ("rezael_veritas", "estacion", "Rezael vs Estacion"),
        ("rezael_veritas", "liciafell", "Rezael vs Liciafell"),
    ]

    all_results = []
    t0 = time.time()

    for idx, (d1, d2, label) in enumerate(matchups, start=1):
        print(f"\n>>> [{idx}/6] Simulating {label} ({d1} vs {d2}) [1,000 Matches]...")
        t_sub = time.time()
        res = run_matchup(
            deck1_key=d1,
            deck2_key=d2,
            total_matches=1000,
            seed_base=2000 * idx + 42,
            progress_cb=format_progress,
        )
        sub_elapsed = time.time() - t_sub
        wb_path = create_matchup_workbook(res)
        d1_lbl = res["deck1_label"]
        d2_lbl = res["deck2_label"]
        d1_w = res["total_d1_wins"]
        d2_w = res["total_d2_wins"]
        d1_wr = res["d1_overall_wr"] * 100
        d2_wr = res["d2_overall_wr"] * 100
        print(f"  -> Completed in {sub_elapsed:.2f}s!")
        print(f"  -> {d1_lbl}: {d1_w}/1000 ({d1_wr:.2f}%) [1st: {res['d1_first_wr']*100:.1f}%, 2nd: {res['d1_second_wr']*100:.1f}%]")
        print(f"  -> {d2_lbl}: {d2_w}/1000 ({d2_wr:.2f}%) [1st: {res['d2_first_wr']*100:.1f}%, 2nd: {res['d2_second_wr']*100:.1f}%]")
        print(f"  -> Report: {wb_path}")
        all_results.append(res)

    master_path = config.REPORTS_DIR / "DZBT16_Estacion_Liciafell_vs_Tier1_Big3_Master_Report.xlsx"
    create_master_report(all_results, output_path=str(master_path))

    total_time = time.time() - t0
    print("\n" + "=" * 80)
    print(f"ALL 6,000 MATCHES COMPLETED SUCCESSFULLY IN {total_time:.2f}s!")
    print(f"Master Matrix Report: {master_path}")
    print("=" * 80)


if __name__ == "__main__":
    main()
