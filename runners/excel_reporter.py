"""
Cardfight!! Vanguard Simulation Environment - Excel Report Generator
====================================================================
Standardized OpenPyXL workbook generator for Monte Carlo match simulations.
Produces publication-grade Excel reports with Executive Summaries, deep Card
Telemetry tables, Pace/Duration metrics, and full match logs.
"""

import os
import time
from typing import Dict, List, Optional, Any
from pathlib import Path
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter

import config


# Standardized Palette
NAVY_FILL = PatternFill(start_color="1F497D", end_color="1F497D", fill_type="solid")
STEEL_FILL = PatternFill(start_color="244062", end_color="244062", fill_type="solid")
GOLD_FILL = PatternFill(start_color="B8860B", end_color="B8860B", fill_type="solid")
GREEN_ACCENT = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
RED_ACCENT = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")
LIGHT_GRAY_FILL = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")

TITLE_FONT = Font(name="Segoe UI", size=14, bold=True, color="1F497D")
SUBTITLE_FONT = Font(name="Segoe UI", size=9, italic=True, color="595959")
HEADER_FONT = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
BOLD_FONT = Font(name="Segoe UI", size=10, bold=True)
REGULAR_FONT = Font(name="Segoe UI", size=10)

THIN_BORDER = Border(
    left=Side(style="thin", color="D9D9D9"),
    right=Side(style="thin", color="D9D9D9"),
    top=Side(style="thin", color="D9D9D9"),
    bottom=Side(style="thin", color="D9D9D9"),
)
HEADER_BORDER = Border(
    left=Side(style="thin", color="FFFFFF"),
    right=Side(style="thin", color="FFFFFF"),
    top=Side(style="medium", color="1F497D"),
    bottom=Side(style="medium", color="1F497D"),
)

ALIGN_CENTER = Alignment(horizontal="center", vertical="center")
ALIGN_LEFT = Alignment(horizontal="left", vertical="center")
ALIGN_RIGHT = Alignment(horizontal="right", vertical="center")


def auto_fit_columns(ws, min_width: int = 12, max_width: int = 45):
    """Automatically calculates and applies optimal column widths."""
    for col in ws.columns:
        max_len = 0
        col_letter = get_column_letter(col[0].column)
        for cell in col:
            if cell.value is not None:
                cell_str = str(cell.value)
                max_len = max(max_len, len(cell_str))
        ws.column_dimensions[col_letter].width = max(min(max_len + 3, max_width), min_width)


def create_matchup_workbook(data: Dict[str, Any], output_path: Optional[str] = None) -> str:
    """Generates an individual matchup Excel workbook and saves it to reports/."""
    wb = openpyxl.Workbook()

    d1_label = data["deck1_label"]
    d2_label = data["deck2_label"]
    total = data["total_matches"]
    half = data["half_matches"]

    # =========================================================================
    # Sheet 1: Executive Summary
    # =========================================================================
    ws_exec = wb.active
    ws_exec.title = "Executive Summary"
    ws_exec.views.sheetView[0].showGridLines = True

    ws_exec["A1"] = f"MONTE CARLO MATCH REPORT: {d1_label.upper()} VS {d2_label.upper()} ({total:,} MATCHES)"
    ws_exec["A1"].font = TITLE_FONT
    ws_exec["A2"] = (
        f"CR ver. 4.45 Rule-Compliant Engine | Strict 50/50 Initiative Split | "
        f"Simulated: {time.strftime('%Y-%m-%d %H:%M:%S')} | Duration: {data.get('duration_seconds', 0):.2f}s"
    )
    ws_exec["A2"].font = SUBTITLE_FONT

    # Section 1: Win Rate Matrix
    ws_exec["A4"] = "1. OVERALL HEAD-TO-HEAD WIN RATE MATRIX"
    ws_exec["A4"].font = BOLD_FONT

    headers_summary = [
        "Deck Profile",
        "Going First Wins",
        "Going First WR%",
        "Going Second Wins",
        "Going Second WR%",
        f"Total Wins ({total})",
        "Overall Win Rate%",
        "95% Conf. Margin",
    ]
    for col_idx, h in enumerate(headers_summary, start=1):
        cell = ws_exec.cell(row=5, column=col_idx, value=h)
        cell.font = HEADER_FONT
        cell.fill = NAVY_FILL
        cell.alignment = ALIGN_CENTER
        cell.border = HEADER_BORDER

    margin = data.get("margin_of_error_95", 0.0)
    matrix_rows = [
        [
            d1_label,
            data["d1_first_wins"],
            data["d1_first_wr"],
            data["d1_second_wins"],
            data["d1_second_wr"],
            data["total_d1_wins"],
            data["d1_overall_wr"],
            f"+/- {margin*100:.2f}%",
        ],
        [
            d2_label,
            data["d2_first_wins"],
            data["d2_first_wr"],
            data["d2_second_wins"],
            data["d2_second_wr"],
            data["total_d2_wins"],
            data["d2_overall_wr"],
            f"+/- {margin*100:.2f}%",
        ],
    ]

    for row_idx, r_vals in enumerate(matrix_rows, start=6):
        for col_idx, val in enumerate(r_vals, start=1):
            cell = ws_exec.cell(row=row_idx, column=col_idx, value=val)
            cell.font = REGULAR_FONT
            cell.border = THIN_BORDER
            if col_idx == 1:
                cell.alignment = ALIGN_LEFT
                cell.font = BOLD_FONT
            elif col_idx in (2, 4, 6):
                cell.alignment = ALIGN_RIGHT
                cell.number_format = "#,##0"
            elif col_idx in (3, 5, 7):
                cell.alignment = ALIGN_RIGHT
                cell.number_format = "0.0%"
                if col_idx == 7:
                    cell.fill = GREEN_ACCENT if val >= 0.50 else RED_ACCENT
            elif col_idx == 8:
                cell.alignment = ALIGN_CENTER

    # Section 2: Turn Duration Analysis
    ws_exec["A9"] = "2. MATCH DURATION & PACE ANALYSIS"
    ws_exec["A9"].font = BOLD_FONT

    headers_turns = ["Setup Context", "Games Sample", "Avg Turn Duration", "Min Turns", "Max Turns", "Initiative Advantage"]
    for col_idx, h in enumerate(headers_turns, start=1):
        cell = ws_exec.cell(row=10, column=col_idx, value=h)
        cell.font = HEADER_FONT
        cell.fill = STEEL_FILL
        cell.alignment = ALIGN_CENTER
        cell.border = HEADER_BORDER

    first_turns = data.get("first_half_turns", [0])
    second_turns = data.get("second_half_turns", [0])
    all_turns = data.get("all_turns", [0])

    avg_first = sum(first_turns) / len(first_turns) if first_turns else 0.0
    avg_second = sum(second_turns) / len(second_turns) if second_turns else 0.0
    avg_all = sum(all_turns) / len(all_turns) if all_turns else 0.0

    d1_first_diff = (data["d1_first_wr"] - data["d1_second_wr"]) * 100
    d2_first_diff = (data["d2_first_wr"] - data["d2_second_wr"]) * 100

    turn_rows = [
        [f"{d1_label} Going First", half, avg_first, min(first_turns), max(first_turns), f"{d1_first_diff:+.1f}% WR when 1st"],
        [f"{d2_label} Going First", half, avg_second, min(second_turns), max(second_turns), f"{d2_first_diff:+.1f}% WR when 1st"],
        ["Overall Cumulative", total, avg_all, min(all_turns), max(all_turns), "Even Initiative Distribution"],
    ]

    for row_idx, r_vals in enumerate(turn_rows, start=11):
        for col_idx, val in enumerate(r_vals, start=1):
            cell = ws_exec.cell(row=row_idx, column=col_idx, value=val)
            cell.font = REGULAR_FONT
            cell.border = THIN_BORDER
            if col_idx == 1:
                cell.alignment = ALIGN_LEFT
            elif col_idx == 2:
                cell.alignment = ALIGN_RIGHT
                cell.number_format = "#,##0"
            elif col_idx == 3:
                cell.alignment = ALIGN_RIGHT
                cell.number_format = "0.00"
            elif col_idx in (4, 5):
                cell.alignment = ALIGN_RIGHT
                cell.number_format = "0"
            elif col_idx == 6:
                cell.alignment = ALIGN_LEFT

    # Section 3: Strategic Observations
    ws_exec["A15"] = "3. STRATEGIC SYNTHESIS & MATCHUP OBSERVATIONS"
    ws_exec["A15"].font = BOLD_FONT

    d1_wr = data["d1_overall_wr"]
    verdict = (
        f"{d1_label} holds a commanding advantage over {d2_label} ({d1_wr*100:.1f}%)."
        if d1_wr >= 0.55
        else (
            f"Close matchup with slight edge for {d1_label} ({d1_wr*100:.1f}%)."
            if d1_wr >= 0.50
            else f"{d2_label} dominates this matchup ({data['d2_overall_wr']*100:.1f}%)."
        )
    )

    obs_lines = [
        f"- Tournament Result: {verdict}",
        f"- Initiative Dynamic: {d1_label} achieves {data['d1_first_wr']*100:.1f}% going first vs {data['d1_second_wr']*100:.1f}% going second.",
        f"- Pace: Average match ends on Turn {avg_all:.2f} (Fastest: Turn {min(all_turns)}, Longest: Turn {max(all_turns)}).",
        f"- Statistically sound at 95% confidence level with margin of error +/- {margin*100:.2f}%.",
    ]

    for idx, obs in enumerate(obs_lines, start=16):
        cell = ws_exec.cell(row=idx, column=1, value=obs)
        cell.font = REGULAR_FONT

    auto_fit_columns(ws_exec)

    # =========================================================================
    # Helper to add Telemetry Sheet
    # =========================================================================
    def populate_telemetry_sheet(ws_name: str, deck_label: str, tel_dict: Dict[str, Any]):
        ws = wb.create_sheet(title=ws_name[:31])
        ws.views.sheetView[0].showGridLines = True

        ws["A1"] = f"INDIVIDUAL CARD TELEMETRY: {deck_label.upper()}"
        ws["A1"].font = TITLE_FONT
        ws["A2"] = f"Aggregated across {total:,} matches | Quantitative performance and win correlation"
        ws["A2"].font = SUBTITLE_FONT

        tel_headers = [
            "Card Name",
            "Copies",
            "Games Played",
            "Games Drawn",
            "Draw Rate%",
            "Won When Drawn",
            "Win Rate Drawn%",
            "Called to RC",
            "Attacks Made",
            "Ridden / Stridden",
            "Played as Order",
            "Guarded With",
            "Total Shield",
            "Discarded Cost",
            "Skill Activations",
            "Cards Drawn Skill",
            "Units Called Skill",
            "Stuck in Hand End",
        ]

        for c_idx, h in enumerate(tel_headers, start=1):
            cell = ws.cell(row=4, column=c_idx, value=h)
            cell.font = HEADER_FONT
            cell.fill = NAVY_FILL
            cell.alignment = ALIGN_CENTER
            cell.border = HEADER_BORDER

        sorted_cards = sorted(
            tel_dict.values(),
            key=lambda x: (x.games_won_when_drawn / x.games_drawn) if x.games_drawn > 0 else 0.0,
            reverse=True,
        )

        for r_idx, c_tel in enumerate(sorted_cards, start=5):
            draw_rate = (c_tel.games_drawn / c_tel.games_played) if c_tel.games_played > 0 else 0.0
            win_drawn_rate = (c_tel.games_won_when_drawn / c_tel.games_drawn) if c_tel.games_drawn > 0 else 0.0

            row_data = [
                c_tel.name,
                c_tel.copies_in_deck,
                c_tel.games_played,
                c_tel.games_drawn,
                draw_rate,
                c_tel.games_won_when_drawn,
                win_drawn_rate,
                c_tel.called_to_rc,
                c_tel.attacks_made,
                c_tel.ridden_or_stridden,
                c_tel.played_as_order,
                c_tel.guarded_with,
                c_tel.total_shield_value,
                c_tel.discarded_for_cost,
                c_tel.skill_activations,
                c_tel.cards_drawn_by_skill,
                c_tel.units_called_by_skill,
                c_tel.stuck_in_hand_at_end,
            ]

            for c_idx, val in enumerate(row_data, start=1):
                cell = ws.cell(row=r_idx, column=c_idx, value=val)
                cell.font = REGULAR_FONT
                cell.border = THIN_BORDER
                if c_idx == 1:
                    cell.alignment = ALIGN_LEFT
                    cell.font = BOLD_FONT
                elif c_idx in (2, 3, 4, 6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18):
                    cell.alignment = ALIGN_RIGHT
                    cell.number_format = "#,##0"
                elif c_idx in (5, 7):
                    cell.alignment = ALIGN_RIGHT
                    cell.number_format = "0.0%"
                    if c_idx == 7 and c_tel.games_drawn > 0:
                        cell.fill = GREEN_ACCENT if val >= 0.50 else RED_ACCENT

        auto_fit_columns(ws)

    # Sheet 2: Deck 1 Telemetry
    populate_telemetry_sheet(f"Telemetry - {d1_label}", d1_label, data["d1_telemetry"])

    # Sheet 3: Deck 2 Telemetry
    populate_telemetry_sheet(f"Telemetry - {d2_label}", d2_label, data["d2_telemetry"])

    # =========================================================================
    # Sheet 4: Raw Match Logs
    # =========================================================================
    ws_logs = wb.create_sheet(title="Raw Match Logs")
    ws_logs.views.sheetView[0].showGridLines = True

    log_headers = [
        "Game ID",
        "Setup Condition",
        "Player 1 (First)",
        "Player 2 (Second)",
        "Winner",
        f"{d1_label} Win?",
        f"{d2_label} Win?",
        "Turns",
        f"{d1_label} Dmg",
        f"{d2_label} Dmg",
        "Win Reason",
    ]
    for c_idx, h in enumerate(log_headers, start=1):
        cell = ws_logs.cell(row=1, column=c_idx, value=h)
        cell.font = HEADER_FONT
        cell.fill = STEEL_FILL
        cell.alignment = ALIGN_CENTER
        cell.border = HEADER_BORDER

    for r_idx, m in enumerate(data.get("match_logs", []), start=2):
        r_vals = [
            m["game_id"],
            m["setup"],
            m["p1_deck"],
            m["p2_deck"],
            m["winner"],
            m["d1_win"],
            m["d2_win"],
            m["turns"],
            m["d1_final_dmg"],
            m["d2_final_dmg"],
            m["win_reason"],
        ]
        for c_idx, val in enumerate(r_vals, start=1):
            cell = ws_logs.cell(row=r_idx, column=c_idx, value=val)
            cell.font = REGULAR_FONT
            cell.border = THIN_BORDER
            if c_idx in (1, 6, 7, 8, 9, 10):
                cell.alignment = ALIGN_RIGHT
            else:
                cell.alignment = ALIGN_LEFT

    auto_fit_columns(ws_logs)

    # Resolve output path
    if not output_path:
        clean_d1 = "".join(c for c in d1_label if c.isalnum() or c in (" ", "_", "-")).strip()
        clean_d2 = "".join(c for c in d2_label if c.isalnum() or c in (" ", "_", "-")).strip()
        filename = f"{clean_d1}_vs_{clean_d2}_{total}_Matches_Report.xlsx"
        output_path = str(config.get_report_path(filename))

    wb.save(output_path)
    return output_path


def create_master_report(results: List[Dict[str, Any]], output_path: Optional[str] = None) -> str:
    """Generates a master tournament matrix report summarizing multiple matchups."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Master Tournament Matrix"
    ws.views.sheetView[0].showGridLines = True

    total_all_games = sum(r["total_matches"] for r in results)
    ws["A1"] = f"MONTE CARLO MASTER TOURNAMENT MATRIX ({total_all_games:,} TOTAL MATCHES)"
    ws["A1"].font = TITLE_FONT
    ws["A2"] = f"CR ver. 4.45 Compliant | Standardized Head-to-Head Comparison | Generated: {time.strftime('%Y-%m-%d %H:%M:%S')}"
    ws["A2"].font = SUBTITLE_FONT

    headers = [
        "Matchup",
        "Deck 1 (Subject)",
        "Deck 2 (Opponent)",
        "Deck 1 1st WR%",
        "Deck 1 2nd WR%",
        "Deck 1 Overall WR%",
        "Deck 2 Overall WR%",
        "Avg Turns",
        "Total Matches",
        "Statistical Margin",
    ]

    for c_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=4, column=c_idx, value=h)
        cell.font = HEADER_FONT
        cell.fill = NAVY_FILL
        cell.alignment = ALIGN_CENTER
        cell.border = HEADER_BORDER

    for r_idx, r in enumerate(results, start=5):
        margin = r.get("margin_of_error_95", 0.0)
        row_vals = [
            f"{r['deck1_label']} vs {r['deck2_label']}",
            r["deck1_label"],
            r["deck2_label"],
            r["d1_first_wr"],
            r["d1_second_wr"],
            r["d1_overall_wr"],
            r["d2_overall_wr"],
            r["avg_turns"],
            r["total_matches"],
            f"+/- {margin*100:.2f}%",
        ]
        for c_idx, val in enumerate(row_vals, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=val)
            cell.font = REGULAR_FONT
            cell.border = THIN_BORDER
            if c_idx in (1, 2, 3):
                cell.alignment = ALIGN_LEFT
                if c_idx == 1:
                    cell.font = BOLD_FONT
            elif c_idx in (4, 5, 6, 7):
                cell.alignment = ALIGN_RIGHT
                cell.number_format = "0.0%"
                if c_idx == 6:
                    cell.fill = GREEN_ACCENT if val >= 0.50 else RED_ACCENT
            elif c_idx == 8:
                cell.alignment = ALIGN_RIGHT
                cell.number_format = "0.00"
            elif c_idx == 9:
                cell.alignment = ALIGN_RIGHT
                cell.number_format = "#,##0"
            elif c_idx == 10:
                cell.alignment = ALIGN_CENTER

    auto_fit_columns(ws)

    if not output_path:
        filename = f"Master_Tournament_Matrix_{total_all_games}_Matches_Report.xlsx"
        output_path = str(config.get_report_path(filename))

    wb.save(output_path)
    return output_path
