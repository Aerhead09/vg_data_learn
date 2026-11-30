"""
Lightweight CPU State Value Function V(state) (Phase 3C)
========================================================
Estimates win probability `V(state) in [0.0, 1.0]` from any live `VanguardGameEngine`
snapshot using universal Phase 0 features (`extract_state_features`).

Supports both:
- Calibrated hand-tuned linear-logistic prior weights (instant zero-training use), and
- Supervised fitting (`fit_from_jsonl` / `fit_from_records`) from Phase 0
  `StateActionLogger` datasets using pure-NumPy L2 logistic/ridge regression.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from core.models import PlayerState
from core.telemetry_logger import extract_state_features


VALUE_FEATURE_NAMES: Tuple[str, ...] = (
    "damage_diff",         # opp_dmg - self_dmg (scaled / 6)
    "damage_opp",          # opp_dmg / 6 (lethal proximity)
    "damage_self",         # self_dmg / 6 (danger proximity)
    "hand_diff",           # (hand_self - hand_opp) / 10
    "hand_shield_diff",    # (shield_self - shield_opp) / 100000
    "pg_diff",             # (pg_self - pg_opp) / 4
    "board_rg_diff",       # (rg_self - rg_opp) / 5
    "board_power_diff",    # (board_pwr_self - board_pwr_opp) / 100000
    "cb_avail",            # cb_self / 5
    "energy",              # energy_self / 10
    "deck_safety",         # min(1, deck_left / 15) - min(1, opp_deck_left / 15)
    "trigger_density_diff",# rem_trig_rate_self - rem_trig_rate_opp
)

# Calibrated domain prior weights for sigmoid(w . x + b) -> P(win)
DEFAULT_VALUE_WEIGHTS = np.asarray(
    [
        1.45,   # damage_diff
        0.55,   # damage_opp
        -0.55,  # damage_self
        1.15,   # hand_diff
        0.75,   # hand_shield_diff
        0.40,   # pg_diff
        0.45,   # board_rg_diff
        0.35,   # board_power_diff
        0.20,   # cb_avail
        0.10,   # energy
        0.45,   # deck_safety
        0.35,   # trigger_density_diff
    ],
    dtype=np.float64,
)


def extract_value_vector(game: Any, p: PlayerState) -> np.ndarray:
    """Computes symmetric normalized feature vector for `V(state)` from `p`'s perspective."""
    opp = game.opponent_of(p)
    f_self = extract_state_features(game, p)
    f_opp = extract_state_features(game, opp)

    trig_rate_self = f_self["triggers_left_self"] / max(1.0, float(f_self["deck_left"] + f_self["hand_count"]))
    trig_rate_opp = f_opp["triggers_left_self"] / max(1.0, float(f_opp["deck_left"] + f_opp["hand_count"]))

    return np.asarray(
        [
            (f_self["damage_opp"] - f_self["damage_self"]) / 6.0,
            f_self["damage_opp"] / 6.0,
            f_self["damage_self"] / 6.0,
            (f_self["hand_count"] - f_opp["hand_count"]) / 10.0,
            (f_self["hand_shield"] - f_opp["hand_shield"]) / 100000.0,
            (f_self["pg_count"] - f_opp["pg_count"]) / 4.0,
            (f_self["board_rg_count"] - f_opp["board_rg_count"]) / 5.0,
            (f_self["board_power"] - f_opp["board_power"]) / 100000.0,
            f_self["cb_avail"] / 5.0,
            f_self["energy"] / 10.0,
            min(1.0, f_self["deck_left"] / 15.0) - min(1.0, f_opp["deck_left"] / 15.0),
            trig_rate_self - trig_rate_opp,
        ],
        dtype=np.float64,
    )


def _record_to_value_vector(rec: Dict[str, Any]) -> np.ndarray:
    """Builds an approximate value feature vector directly from a Phase 0 JSONL record."""
    dmg_self = float(rec.get("damage_self", 0))
    dmg_opp = float(rec.get("damage_opp", 0))
    hand_c = float(rec.get("hand_count", 0))
    hand_sh = float(rec.get("hand_shield", 0))
    pg_c = float(rec.get("pg_count", 0))
    rg_c = float(rec.get("board_rg_count", 0))
    b_pwr = float(rec.get("board_power", 0))
    cb = float(rec.get("cb_avail", 0))
    en = float(rec.get("energy", 0))
    dk_s = float(rec.get("deck_left", 20))
    dk_o = float(rec.get("opp_deck_left", 20))
    tr_s = float(rec.get("triggers_left_self", 8)) / max(1.0, dk_s + hand_c)
    tr_o = float(rec.get("triggers_left_opp_est", 8)) / max(1.0, dk_o + 5.0)

    return np.asarray(
        [
            (dmg_opp - dmg_self) / 6.0,
            dmg_opp / 6.0,
            dmg_self / 6.0,
            (hand_c - 5.0) / 10.0,
            (hand_sh - 30000.0) / 100000.0,
            (pg_c - 1.0) / 4.0,
            (rg_c - 3.0) / 5.0,
            (b_pwr - 45000.0) / 100000.0,
            cb / 5.0,
            en / 10.0,
            min(1.0, dk_s / 15.0) - min(1.0, dk_o / 15.0),
            tr_s - tr_o,
        ],
        dtype=np.float64,
    )


def _sigmoid(z: float) -> float:
    z_c = max(-30.0, min(30.0, float(z)))
    return 1.0 / (1.0 + math.exp(-z_c))


class StateValueModel:
    """Fast CPU tabular value estimator `V(state) -> [0.0, 1.0]`."""

    def __init__(
        self,
        weights: Optional[Sequence[float]] = None,
        bias: float = 0.0,
    ):
        self.weights = (
            np.asarray(weights, dtype=np.float64)
            if weights is not None
            else DEFAULT_VALUE_WEIGHTS.copy()
        )
        self.bias = float(bias)

    def evaluate_state(self, game: Any, p: PlayerState) -> float:
        """Returns estimated win probability for `p` in `[0.0, 1.0]`."""
        if game.winner is not None:
            if game.winner == p.key:
                return 1.0
            if game.winner == "draw":
                return 0.5
            return 0.0
        x = extract_value_vector(game, p)
        return _sigmoid(float(np.dot(self.weights, x)) + self.bias)

    def fit_from_records(
        self,
        records: Sequence[Dict[str, Any]],
        l2_reg: float = 1.0,
        lr: float = 0.25,
        steps: int = 200,
    ) -> float:
        """
        Fits logistic weights `(weights, bias)` via deterministic batch gradient
        descent on Phase 0 `StateActionLogger` records containing `won` in {0, 1}.
        Returns final binary cross-entropy loss.
        """
        valid = [r for r in records if "won" in r]
        if not valid:
            return 0.0

        X = np.vstack([_record_to_value_vector(r) for r in valid])
        y = np.asarray([float(r["won"]) for r in valid], dtype=np.float64)
        n, d = X.shape

        w = DEFAULT_VALUE_WEIGHTS.copy()
        b = 0.0
        reg_scale = l2_reg / max(1, n)

        for _ in range(steps):
            logits = np.clip(X @ w + b, -30.0, 30.0)
            preds = 1.0 / (1.0 + np.exp(-logits))
            err = preds - y
            grad_w = (X.T @ err) / n + reg_scale * w
            grad_b = float(np.mean(err))
            w -= lr * grad_w
            b -= lr * grad_b

        self.weights = w
        self.bias = b

        logits = np.clip(X @ w + b, -30.0, 30.0)
        preds = np.clip(1.0 / (1.0 + np.exp(-logits)), 1e-9, 1.0 - 1e-9)
        loss = -float(np.mean(y * np.log(preds) + (1.0 - y) * np.log(1.0 - preds)))
        return loss

    def fit_from_jsonl(self, paths: Sequence[str | Path], **kwargs: Any) -> float:
        records: List[Dict[str, Any]] = []
        for raw in paths:
            p = Path(raw)
            if not p.is_file():
                continue
            with p.open("r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if line:
                        records.append(json.loads(line))
        return self.fit_from_records(records, **kwargs)


DEFAULT_STATE_VALUE_MODEL = StateValueModel()
