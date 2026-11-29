"""
Comprehensive Gauntlet Simulation: altmile_tuning_1_preconstruct vs ALL Available Decks
========================================================================================
Measures:
- Overall Win Rate
- Going First Win Rate (P1)
- Going Second Win Rate (P2)
- Average Turns
"""

import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from runners.match_runner import run_matchup

deck_under_test = "altmile_tuning_1_preconstruct"

opponents = [
    ("rezael_veritas", "Rezael Veritas", "Keter Sanctuary (DivineZ Miracle)"),
    ("varga_tensei", "Varga Tensei", "Dragon Empire (Restand & Mass Retire)"),
    ("seraph_snow_wet16", "Seraph Snow (Prison)", "Brandt Gate (Imprisonment & Attrition)"),
    ("lubna_santhi_2f596g", "Lubna & Santhi", "Lyrical Monasterio (D-Legion 23k + Dual Restand)"),
    ("chronojet_1bmmf2", "Chronojet Dragon", "Dark States (Stride & GB2 Guard Restrict)"),
    ("overlord_172rec", "Dragonic Overlord", "Dragon Empire (Drive-Restand Beatdown)"),
    ("liael_odium_utlsu", "Liael=Odium", "Keter Sanctuary (Extra Turn Divine Skill)"),
    ("liciafell_1zqj8c", "Lisciafael Fantôme", "Dragon Empire (Phantom Token & Multi-Attack)"),
    ("estacion", "Estacion", "Stoicheia (Kachidoki Stand & Intercept)"),
    ("zerith_mirazh", "Zerith Mirazh", "Dark States (Crimson Moon Multi-Restand)"),
    ("maxtune_aichi", "Aichi Icon (Royal Paladin)", "Keter Sanctuary (Blaster Blade & Soul Saver)"),
]

num_matches = 100

print(f"=== FULL META GAUNTLET: Altmile Precon Tuning 1 vs 11 Decks [{num_matches} Matches Each] ===\n")

results = []
t_start = time.time()

for opp_key, opp_name, opp_desc in opponents:
    t0 = time.time()
    res = run_matchup(deck_under_test, opp_key, total_matches=num_matches, seed_base=42)
    elapsed = time.time() - t0

    w_total = res["total_d1_wins"]
    wr_total = res["d1_overall_wr"] * 100
    
    w_first = res["d1_first_wins"]
    wr_first = res["d1_first_wr"] * 100
    
    w_second = res["d1_second_wins"]
    wr_second = res["d1_second_wr"] * 100
    
    avg_turn = res["avg_turns"]
    
    better_turn = "FIRST 🥇" if wr_first > wr_second else ("SECOND 🥈" if wr_second > wr_first else "EQUAL ⚖️")
    diff_first_second = wr_first - wr_second
    
    results.append({
        "opp_key": opp_key,
        "opp_name": opp_name,
        "opp_desc": opp_desc,
        "total_wins": w_total,
        "overall_wr": wr_total,
        "first_wins": w_first,
        "first_wr": wr_first,
        "second_wins": w_second,
        "second_wr": wr_second,
        "avg_turn": avg_turn,
        "better_turn": better_turn,
        "diff_fs": diff_first_second,
    })
    
    print(f"[{opp_name:25}] Overall: {w_total:3d}/100 ({wr_total:5.1f}%) | First: {wr_first:5.1f}% | Second: {wr_second:5.1f}% | Best: {better_turn} ({diff_first_second:+5.1f}%) | Turns: {avg_turn:.2f}")

t_total = time.time() - t_start
print(f"\nCompleted 11 matchups ({len(opponents) * num_matches} matches) in {t_total:.1f}s.")
