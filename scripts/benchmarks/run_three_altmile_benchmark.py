"""
Comprehensive 3-Way Benchmark Comparison:
1. Baseline: altmile_tuning_1_preconstruct (2 Cerrgaon, 3 Livarot, 3 Great Spear, 2 Sicilus, 2 Lien)
2. Variant 1: precon_test_tuning_1 (2 Turnarr, 3 Livarot, 3 Great Spear, 2 Sicilus, 2 Lien)
3. Variant 2 (New): altmile_tuning_3 (1 Bradiark, 1 Oriflamme, 1 Turnarr, 4 Lien, 1 Sicilus, 1 Livarot, 1 Great Spear)
"""

import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from runners.match_runner import run_matchup

decks_to_test = [
    ("altmile_tuning_1_preconstruct", "Baseline Precon (2 Cerrgaon)"),
    ("precon_test_tuning_1", "Test 1 (2 Turnarr)"),
    ("altmile_tuning_3", "Tuning 3 (Bradiark + Oriflamme + 4 Lien)"),
]

opponents = [
    ("rezael_veritas", "Rezael Veritas"),
    ("varga_tensei", "Varga Tensei"),
    ("seraph_snow_wet16", "Seraph Snow (Prison)"),
    ("lubna_santhi_2f596g", "Lubna & Santhi"),
    ("chronojet_1bmmf2", "Chronojet Dragon"),
]

num_matches = 100

print(f"=== COMPREHENSIVE 3-WAY BENCHMARK ({num_matches} Matches per Matchup) ===\n")

results = {deck_key: {"wins": 0, "total": 0, "matchup_wr": {}} for deck_key, _ in decks_to_test}
t_start = time.time()

for opp_key, opp_name in opponents:
    print(f"\n=======================================================")
    print(f">>> Matchup: vs {opp_name} ({opp_key})")
    print(f"=======================================================")
    
    for deck_key, deck_label in decks_to_test:
        t0 = time.time()
        res = run_matchup(deck_key, opp_key, total_matches=num_matches, seed_base=42)
        elapsed = time.time() - t0
        
        wins = res["total_d1_wins"]
        wr = res["d1_overall_wr"] * 100
        avg_turn = res["avg_turns"]
        
        results[deck_key]["wins"] += wins
        results[deck_key]["total"] += num_matches
        results[deck_key]["matchup_wr"][opp_name] = wr
        
        # Telemetry
        tel = res.get("d1_telemetry", {})
        bradiark_tel = tel.get("G1 Brilliant Dragon, Bradiark") or tel.get("Brilliant Dragon, Bradiark")
        bradiark_skills = getattr(bradiark_tel, "skill_activations", 0) if bradiark_tel else 0
        bradiark_drawn = getattr(bradiark_tel, "cards_drawn_by_skill", 0) if bradiark_tel else 0
        
        turnarr_tel = tel.get("G2 Magic of Alteration, Turnarr")
        turnarr_cc = getattr(turnarr_tel, "counter_charged", 0) if turnarr_tel else 0
        
        ori_tel = tel.get("G2 Forefront Oriflamme (Sworn Battle Flag)") or tel.get("Forefront Oriflamme")
        ori_played = getattr(ori_tel, "guarded_with", 0) if ori_tel else 0
        
        extra_info = []
        if bradiark_skills > 0:
            extra_info.append(f"Bradiark={bradiark_skills} (Recovered {bradiark_drawn})")
        if turnarr_cc > 0:
            extra_info.append(f"Turnarr CC={turnarr_cc}")
        if ori_played > 0:
            extra_info.append(f"Oriflamme Guard={ori_played}")
            
        extra_str = f" | Tech: {', '.join(extra_info)}" if extra_info else ""
        print(f"  [{deck_label:45}] : {wins:3d}/{num_matches} ({wr:5.1f}%) | avg turns: {avg_turn:4.2f}{extra_str}")

t_total = time.time() - t_start
print(f"\n=======================================================")
print(f"OVERALL RESULTS SUMMARY ({results[decks_to_test[0][0]]['total']} total matches across 5 decks, elapsed: {t_total:.1f}s):")
print(f"=======================================================")

for deck_key, deck_label in decks_to_test:
    total_w = results[deck_key]["wins"]
    total_m = results[deck_key]["total"]
    ov_wr = (total_w / total_m) * 100
    base_w = results[decks_to_test[0][0]]["wins"]
    diff = ((total_w - base_w) / total_m) * 100
    diff_str = f"[{('+' if diff>=0 else '')}{diff:.2f}% vs Baseline]" if deck_key != decks_to_test[0][0] else "[BASELINE]"
    print(f"  {deck_label:45} : {total_w:4d}/{total_m} ({ov_wr:5.2f}%) {diff_str}")
