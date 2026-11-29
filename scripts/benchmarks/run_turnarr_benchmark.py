"""
Benchmark Comparison: altmile_tuning_1_preconstruct (2 Cerrgaon) vs precon_test_tuning_1 (2 Turnarr)
"""

import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from runners.match_runner import run_matchup

opponents = [
    ("rezael_veritas", "Rezael Veritas"),
    ("varga_tensei", "Varga Tensei"),
    ("seraph_snow_wet16", "Seraph Snow (Prison)"),
    ("lubna_santhi_2f596g", "Lubna & Santhi"),
    ("chronojet_1bmmf2", "Chronojet Dragon"),
]

num_matches = 100

print(f"=== HEAD-TO-HEAD BENCHMARK: Baseline (2 Cerrgaon) vs Test (2 Turnarr) [{num_matches} Matches Each] ===\n")

total_base_wins = 0
total_test_wins = 0
total_matches_played = 0

for opp_key, opp_name in opponents:
    print(f">>> Matchup vs {opp_name} ({opp_key}):")

    # Baseline: altmile_tuning_1_preconstruct
    t0 = time.time()
    res_base = run_matchup("altmile_tuning_1_preconstruct", opp_key, total_matches=num_matches, seed_base=42)
    t_base = time.time() - t0
    wr_base = res_base["d1_overall_wr"] * 100

    # Test: precon_test_tuning_1
    t0 = time.time()
    res_test = run_matchup("precon_test_tuning_1", opp_key, total_matches=num_matches, seed_base=42)
    t_test = time.time() - t0
    wr_test = res_test["d1_overall_wr"] * 100

    diff = wr_test - wr_base
    sign = "+" if diff >= 0 else ""

    total_base_wins += res_base["total_d1_wins"]
    total_test_wins += res_test["total_d1_wins"]
    total_matches_played += num_matches

    # Check Turnarr telemetry in test
    tel = res_test.get("d1_telemetry", {})
    turnarr_tel = tel.get("G2 Magic of Alteration, Turnarr")
    cc_count = getattr(turnarr_tel, "counter_charged", 0) if turnarr_tel else 0
    skills = getattr(turnarr_tel, "skill_activations", 0) if turnarr_tel else 0
    drawn = getattr(turnarr_tel, "total_drawn", 0) if turnarr_tel else 0
    called = getattr(turnarr_tel, "called_to_rc", 0) if turnarr_tel else 0

    print(f"   Baseline (2 Cerrgaon): {res_base['total_d1_wins']}/{num_matches} ({wr_base:.1f}%) | avg turns: {res_base['avg_turns']:.2f}")
    print(f"   Test (2 Turnarr)    : {res_test['total_d1_wins']}/{num_matches} ({wr_test:.1f}%) [{sign}{diff:.1f}%] | avg turns: {res_test['avg_turns']:.2f}")
    print(f"   [Turnarr Stats in {num_matches} games]: Drawn={drawn}, Called={called}, Skills={skills}, CC={cc_count}")
    print()

print("=" * 70)
print(f"OVERALL SUMMARY ({total_matches_played} total matches across 5 meta matchups):")
print(f"Baseline (2 Cerrgaon): {total_base_wins}/{total_matches_played} ({total_base_wins/total_matches_played*100:.2f}%)")
print(f"Test (2 Turnarr)    : {total_test_wins}/{total_matches_played} ({total_test_wins/total_matches_played*100:.2f}%) [{('+' if total_test_wins>=total_base_wins else '')}{(total_test_wins-total_base_wins)/total_matches_played*100:.2f}%]")
print("=" * 70)
