"""
Optional Zero-Cost State-Action Telemetry Logger (Phase 0)
==========================================================
Records compact, deck-agnostic game state snapshots and decision summaries
when explicitly attached to `HeuristicPolicyEngine(game, state_logger=...)`.
When `state_logger` is None (default), zero logging overhead is incurred and
RNG / match outcomes remain bit-for-bit identical.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from core.models import CardInstance, PlayerState


_OT_NAME_HINTS = (
    "OverTrigger",
    "イドスファロ",
    "Idosfaro",
    "ヴァルナート",
    "Valnaat",
    "オルバリア",
    "Olbarya",
    "メルゼンブリア",
    "ニクラスゼリア",
    "アマルティノア",
    "Amartinoa",
    "エルドブレアス",
    "ドラグヴェーダ",
    "Dragveda",
    "イドス",
)


def is_overtrigger_card(card: CardInstance) -> bool:
    """Returns True if `card` is an OverTrigger (by type, shield, or known name)."""
    if card.base_shield >= 50000:
        return True
    ct = card.card_type or ""
    if "OverTrigger" in ct or "Over Trigger" in ct:
        return True
    nm = card.name or ""
    return any(h in nm for h in _OT_NAME_HINTS)


def count_public_seen_triggers(p: PlayerState) -> Dict[str, int]:
    """
    Counts triggers belonging to `p` that are visible in public zones
    (without peeking into `p.deck` or `p.hand`).
    """
    seen_uids = set()
    total_triggers = 0
    crit_triggers = 0
    overtriggers = 0

    def _visit(card: Optional[CardInstance]):
        nonlocal total_triggers, crit_triggers, overtriggers
        if card is None or card.uid in seen_uids:
            return
        seen_uids.add(card.uid)
        if card.is_trigger:
            total_triggers += 1
            if is_overtrigger_card(card):
                overtriggers += 1
            else:
                ct = card.card_type or ""
                nm = card.name or ""
                if (
                    "Critical" in ct
                    or "Crit" in nm
                    or "クリティカル" in nm
                    or "★" in nm
                ):
                    crit_triggers += 1

    for d in p.damage:
        _visit(d.get("card"))
    for c in p.drop:
        _visit(c)
    for c in p.bind:
        _visit(c)
    for c in p.gc:
        _visit(c)
    for c in p.removed_from_fight:
        _visit(c)
    for c in p.trigger_zone:
        _visit(c)
    for c in getattr(p, "prison_cards", []):
        _visit(c)
    if p.vc is not None:
        _visit(p.vc.card)
    for c in p.hearts:
        _visit(c)
    for u in p.rc.values():
        if u is not None:
            _visit(u.card)

    return {
        "seen_triggers": total_triggers,
        "seen_crits": crit_triggers,
        "seen_ot": overtriggers,
    }


def extract_state_features(game: Any, p: PlayerState) -> Dict[str, Any]:
    """Extracts a universal numeric feature dictionary for `p` at the current state."""
    opp = game.opponent_of(p)
    is_tp = (game.turn_player_key == p.key)

    hand_shield = 0
    pg_count = 0
    for c in p.hand:
        if c.is_sentinel:
            pg_count += 1
        elif c.is_unit:
            hand_shield += game.get_card_shield_value(p, opp, c, from_hand=True)

    opp_hand_shield = 0
    opp_pg_count = 0
    for c in opp.hand:
        if c.is_sentinel:
            opp_pg_count += 1
        elif c.is_unit:
            opp_hand_shield += game.get_card_shield_value(opp, p, c, from_hand=True)

    board_power = 0
    if p.vc is not None:
        board_power += game.get_unit_power(p, p.vc, is_turn_player=is_tp)
    for u in p.rc.values():
        if u is not None:
            board_power += game.get_unit_power(p, u, is_turn_player=is_tp)

    opp_board_power = 0
    if opp.vc is not None:
        opp_board_power += game.get_unit_power(opp, opp.vc, is_turn_player=not is_tp)
    for u in opp.rc.values():
        if u is not None:
            opp_board_power += game.get_unit_power(opp, u, is_turn_player=not is_tp)

    self_seen = count_public_seen_triggers(p)
    opp_seen = count_public_seen_triggers(opp)

    dmg_self = len(p.damage)
    dmg_opp = len(opp.damage)

    return {
        "turn": game.turn,
        "phase": game.phase,
        "player_key": p.key,
        "profile_key": p.profile_key,
        "going_second": int(bool(p.going_second)),
        "vg_grade": p.vg_grade(),
        "opp_vg_grade": opp.vg_grade(),
        "damage_self": dmg_self,
        "damage_opp": dmg_opp,
        "damage_diff": dmg_opp - dmg_self,
        "hand_count": len(p.hand),
        "hand_shield": hand_shield,
        "pg_count": pg_count,
        "board_rg_count": p.rg_count,
        "board_power": board_power,
        "opp_hand_count": len(opp.hand),
        "opp_hand_shield": opp_hand_shield,
        "opp_pg_count": opp_pg_count,
        "opp_board_rg_count": opp.rg_count,
        "opp_board_power": opp_board_power,
        "cb_avail": p.face_up_damage_count,
        "opp_cb_avail": opp.face_up_damage_count,
        "sb_avail": len(p.soul),
        "energy": p.energy,
        "deck_left": len(p.deck),
        "opp_deck_left": len(opp.deck),
        "triggers_left_self": max(0, 16 - self_seen["seen_triggers"]),
        "triggers_left_opp_est": max(0, 16 - opp_seen["seen_triggers"]),
    }


class StateActionLogger:
    """
    Lightweight episode buffer + optional JSONL sink for Phase 0 state-action data.
    Never mutates game state or RNG.
    """

    def __init__(
        self,
        output_path: Optional[str] = None,
        record_decisions: bool = True,
    ):
        self.output_path = Path(output_path) if output_path else None
        self.record_decisions = record_decisions
        self._episode_records: List[Dict[str, Any]] = []
        self.records: List[Dict[str, Any]] = []

    def log_turn_start(self, game: Any, p: PlayerState) -> None:
        rec = extract_state_features(game, p)
        rec["event"] = "TURN_START"
        self._episode_records.append(rec)

    def log_decision(
        self,
        game: Any,
        p: PlayerState,
        decision_type: str,
        action_summary: Optional[Dict[str, Any]] = None,
    ) -> None:
        if not self.record_decisions:
            return
        rec = extract_state_features(game, p)
        rec["event"] = decision_type
        if action_summary:
            rec["action"] = dict(action_summary)
        self._episode_records.append(rec)

    def finalize_game(self, winner: str) -> None:
        for rec in self._episode_records:
            rec["winner"] = winner
            rec["won"] = int(rec["player_key"] == winner)
        self.records.extend(self._episode_records)

        if self.output_path is not None and self._episode_records:
            self.output_path.parent.mkdir(parents=True, exist_ok=True)
            with self.output_path.open("a", encoding="utf-8") as fh:
                for rec in self._episode_records:
                    fh.write(json.dumps(rec, ensure_ascii=False) + "\n")

        self._episode_records.clear()
