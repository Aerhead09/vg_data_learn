"""
Cardfight!! Vanguard Simulation Environment - Monte Carlo Match Runner
======================================================================
Generic, high-performance Monte Carlo match simulation engine.
Executes head-to-head deck matchups with strict 50% Going First / 50% Going Second split,
complete card telemetry aggregation, turn tracking, and statistical confidence intervals.
"""

import time
import copy
import math
from typing import Dict, List, Optional, Tuple, Any, Callable

import config
from core.models import CardTelemetry
from core.engine import VanguardGameEngine
from core.orchestrator import HeuristicPolicyEngine


def init_empty_telemetry(db: Dict[str, Any], prof_key: str) -> Dict[str, CardTelemetry]:
    """Initializes a zeroed-out CardTelemetry mapping for every card in the deck profile."""
    prof = db["deck_profiles"][prof_key]
    tel: Dict[str, CardTelemetry] = {}
    all_cards: Dict[str, int] = {}
    for c_name, cnt in prof.get("main_deck", {}).items():
        all_cards[c_name] = cnt
    for rd_c in prof.get("ride_deck", []):
        all_cards[rd_c] = all_cards.get(rd_c, 0) + 1
    for g_c in prof.get("g_deck", []):
        all_cards[g_c] = all_cards.get(g_c, 0) + 1
    for c_name, cnt in all_cards.items():
        tel[c_name] = CardTelemetry(name=c_name, copies_in_deck=cnt)
    
    # Specific token/ticket additions
    if any("Oriflamme" in c for c in prof.get("main_deck", {})):
        tel["Ticket: Persona Shield"] = CardTelemetry(name="Ticket: Persona Shield", copies_in_deck=0)
    if "estacion" in prof_key.lower():
        tel["舞羅主疾・トークン"] = CardTelemetry(name="舞羅主疾・トークン", copies_in_deck=0)
    if "zerith" in prof_key.lower():
        tel["ア・エ・テクシオ"] = CardTelemetry(name="ア・エ・テクシオ", copies_in_deck=0)
        
    return tel


def merge_telemetries(source: Dict[str, CardTelemetry], target: Dict[str, CardTelemetry]):
    """Aggregates metrics from source telemetry into target telemetry."""
    for name, src_t in source.items():
        if name not in target:
            target[name] = copy.deepcopy(src_t)
        else:
            tgt_t = target[name]
            tgt_t.games_played += src_t.games_played
            tgt_t.games_won_when_drawn += src_t.games_won_when_drawn
            tgt_t.games_drawn += src_t.games_drawn
            tgt_t.total_drawn += src_t.total_drawn
            tgt_t.called_to_rc += src_t.called_to_rc
            tgt_t.ridden_or_stridden += src_t.ridden_or_stridden
            tgt_t.played_as_order += src_t.played_as_order
            tgt_t.guarded_with += src_t.guarded_with
            tgt_t.total_shield_value += src_t.total_shield_value
            tgt_t.discarded_for_cost += src_t.discarded_for_cost
            tgt_t.skill_activations += src_t.skill_activations
            tgt_t.cards_drawn_by_skill += src_t.cards_drawn_by_skill
            tgt_t.units_called_by_skill += src_t.units_called_by_skill
            tgt_t.attacks_made += src_t.attacks_made
            tgt_t.attacks_hit_vg += src_t.attacks_hit_vg
            tgt_t.pg_forced += src_t.pg_forced
            tgt_t.counter_charged += src_t.counter_charged
            tgt_t.stuck_in_hand_at_end += src_t.stuck_in_hand_at_end


def calculate_margin_of_error(wins: int, total: int, z_score: float = 1.96) -> float:
    """Calculates normal distribution confidence interval margin of error at 95% confidence."""
    if total <= 0:
        return 0.0
    p = wins / total
    return z_score * math.sqrt((p * (1.0 - p)) / total)


def run_matchup(
    deck1_key: str,
    deck2_key: str,
    total_matches: int = 1000,
    seed_base: Optional[int] = 42,
    deck1_label: Optional[str] = None,
    deck2_label: Optional[str] = None,
    progress_cb: Optional[Callable[[int, int, str], None]] = None,
) -> Dict[str, Any]:
    """
    Executes a head-to-head simulation between two deck profiles.
    Splits exactly half of the matches with Deck 1 going first, and half with Deck 2 going first.
    Returns comprehensive metrics and game logs.
    """
    db = config.load_card_database()
    if deck1_key not in db["deck_profiles"]:
        raise ValueError(f"Deck profile '{deck1_key}' not found in database.")
    if deck2_key not in db["deck_profiles"]:
        raise ValueError(f"Deck profile '{deck2_key}' not found in database.")

    d1_label = deck1_label or db["deck_profiles"][deck1_key].get("name", deck1_key)
    d2_label = deck2_label or db["deck_profiles"][deck2_key].get("name", deck2_key)

    half_matches = total_matches // 2
    if total_matches % 2 != 0:
        total_matches = half_matches * 2

    # Telemetries for each condition
    d1_first_tel = init_empty_telemetry(db, deck1_key)
    d2_second_tel = init_empty_telemetry(db, deck2_key)

    d2_first_tel = init_empty_telemetry(db, deck2_key)
    d1_second_tel = init_empty_telemetry(db, deck1_key)

    d1_overall_tel = init_empty_telemetry(db, deck1_key)
    d2_overall_tel = init_empty_telemetry(db, deck2_key)

    match_logs: List[Dict[str, Any]] = []
    d1_first_wins = 0
    d2_second_wins = 0
    d1_second_wins = 0
    d2_first_wins = 0

    first_half_turns: List[int] = []
    second_half_turns: List[int] = []

    t0 = time.time()

    # Stage 1: Deck 1 First (P1) vs Deck 2 Second (P2)
    for g_idx in range(1, half_matches + 1):
        seed = (seed_base + g_idx) if seed_base is not None else None
        batch_tel = {
            deck1_key: d1_first_tel,
            deck2_key: d2_second_tel,
        }
        engine = VanguardGameEngine(deck1_key, deck2_key, seed=seed, verbose=False, telemetry=batch_tel)
        orchestrator = HeuristicPolicyEngine(engine)
        winner = orchestrator.run_full_game()

        d1_won = (winner == "p1")
        if d1_won:
            d1_first_wins += 1
        else:
            d2_second_wins += 1

        first_half_turns.append(engine.turn)
        match_logs.append({
            "game_id": g_idx,
            "setup": f"{d1_label} First",
            "p1_deck": d1_label,
            "p2_deck": d2_label,
            "first_player": d1_label,
            "winner": d1_label if d1_won else d2_label,
            "d1_win": 1 if d1_won else 0,
            "d2_win": 0 if d1_won else 1,
            "turns": engine.turn,
            "d1_final_dmg": len(engine.p1.damage),
            "d2_final_dmg": len(engine.p2.damage),
            "win_reason": engine.win_reason,
        })

        if progress_cb and (g_idx % max(1, (half_matches // 5)) == 0 or g_idx == half_matches):
            progress_cb(g_idx, total_matches, f"Stage 1: {d1_label} 1st - {d1_first_wins}/{g_idx} ({(d1_first_wins/g_idx)*100:.1f}%)")

    # Stage 2: Deck 2 First (P1) vs Deck 1 Second (P2)
    for g_idx in range(half_matches + 1, total_matches + 1):
        seed = (seed_base + g_idx) if seed_base is not None else None
        batch_tel = {
            deck2_key: d2_first_tel,
            deck1_key: d1_second_tel,
        }
        engine = VanguardGameEngine(deck2_key, deck1_key, seed=seed, verbose=False, telemetry=batch_tel)
        orchestrator = HeuristicPolicyEngine(engine)
        winner = orchestrator.run_full_game()

        d2_won = (winner == "p1")
        d1_won = not d2_won
        if d1_won:
            d1_second_wins += 1
        else:
            d2_first_wins += 1

        second_half_turns.append(engine.turn)
        match_logs.append({
            "game_id": g_idx,
            "setup": f"{d2_label} First",
            "p1_deck": d2_label,
            "p2_deck": d1_label,
            "first_player": d2_label,
            "winner": d1_label if d1_won else d2_label,
            "d1_win": 1 if d1_won else 0,
            "d2_win": 0 if d1_won else 1,
            "turns": engine.turn,
            "d1_final_dmg": len(engine.p2.damage),
            "d2_final_dmg": len(engine.p1.damage),
            "win_reason": engine.win_reason,
        })

        completed_s2 = g_idx - half_matches
        if progress_cb and (completed_s2 % max(1, (half_matches // 5)) == 0 or g_idx == total_matches):
            progress_cb(g_idx, total_matches, f"Stage 2: {d1_label} 2nd - {d1_second_wins}/{completed_s2} ({(d1_second_wins/completed_s2)*100:.1f}%)")

    duration = time.time() - t0

    # Merge overall telemetries
    merge_telemetries(d1_first_tel, d1_overall_tel)
    merge_telemetries(d1_second_tel, d1_overall_tel)
    merge_telemetries(d2_first_tel, d2_overall_tel)
    merge_telemetries(d2_second_tel, d2_overall_tel)

    total_d1_wins = d1_first_wins + d1_second_wins
    total_d2_wins = d2_first_wins + d2_second_wins

    d1_first_wr = d1_first_wins / half_matches if half_matches > 0 else 0.0
    d1_second_wr = d1_second_wins / half_matches if half_matches > 0 else 0.0
    d1_overall_wr = total_d1_wins / total_matches if total_matches > 0 else 0.0

    d2_first_wr = d2_first_wins / half_matches if half_matches > 0 else 0.0
    d2_second_wr = d2_second_wins / half_matches if half_matches > 0 else 0.0
    d2_overall_wr = total_d2_wins / total_matches if total_matches > 0 else 0.0

    margin_of_error_d1 = calculate_margin_of_error(total_d1_wins, total_matches)

    all_turns = first_half_turns + second_half_turns
    avg_turns = sum(all_turns) / len(all_turns) if all_turns else 0.0

    return {
        "deck1_key": deck1_key,
        "deck1_label": d1_label,
        "deck2_key": deck2_key,
        "deck2_label": d2_label,
        "total_matches": total_matches,
        "half_matches": half_matches,
        "duration_seconds": duration,
        # Wins
        "d1_first_wins": d1_first_wins,
        "d1_second_wins": d1_second_wins,
        "total_d1_wins": total_d1_wins,
        "d2_first_wins": d2_first_wins,
        "d2_second_wins": d2_second_wins,
        "total_d2_wins": total_d2_wins,
        # Rates
        "d1_first_wr": d1_first_wr,
        "d1_second_wr": d1_second_wr,
        "d1_overall_wr": d1_overall_wr,
        "d2_first_wr": d2_first_wr,
        "d2_second_wr": d2_second_wr,
        "d2_overall_wr": d2_overall_wr,
        "margin_of_error_95": margin_of_error_d1,
        # Turns
        "avg_turns": avg_turns,
        "first_half_turns": first_half_turns,
        "second_half_turns": second_half_turns,
        "all_turns": all_turns,
        # Telemetry
        "d1_telemetry": d1_overall_tel,
        "d2_telemetry": d2_overall_tel,
        "match_logs": match_logs,
    }
