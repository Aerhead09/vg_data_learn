"""
Lightweight CPU State Value Function V(state) (Phase 3C)
========================================================
Estimates win probability `V(state) in [0.0, 1.0]` from any live `VanguardGameEngine`
snapshot using universal Phase 0 features (`extract_state_features`).

Supports both:
- Calibrated hand-tuned linear-logistic prior weights (`DEFAULT_VALUE_WEIGHTS`), and
- Exact L2-regularized logistic regression (Newton-Raphson / IRLS) trained on
  Phase 0 `StateActionLogger` datasets (`fit_from_records` / `fit_from_jsonl`),
  with JSON persistence (`save_weights` / `load_weights`) and auto-loading from
  `data/models/state_value_weights.json`.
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
    "damage_diff",          # (opp_dmg - self_dmg) / 6
    "damage_opp",           # opp_dmg / 6 (lethal proximity)
    "damage_self",          # self_dmg / 6 (danger proximity)
    "hand_diff",            # (hand_self - hand_opp) / 10
    "hand_shield_diff",     # (shield_self - shield_opp) / 100000
    "pg_diff",              # (pg_self - pg_opp) / 4
    "board_rg_diff",        # (rg_self - rg_opp) / 5
    "board_power_diff",     # (board_pwr_self - board_pwr_opp) / 100000
    "cb_avail",             # cb_self / 5
    "energy",               # energy_self / 10
    "deck_safety",          # min(1, deck_left / 15) - min(1, opp_deck_left / 15)
    "trigger_density_diff", # rem_trig_rate_self - rem_trig_rate_opp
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

DEFAULT_TRAINED_WEIGHTS_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "models" / "state_value_weights.json"
)


def record_to_value_vector(rec: Dict[str, Any]) -> np.ndarray:
    """
    Canonical feature vector builder shared by BOTH live inference
    (`extract_value_vector`) and offline training (`fit_from_records`) to guarantee
    100% train-serving parity.
    """
    dmg_self = float(rec.get("damage_self", 0))
    dmg_opp = float(rec.get("damage_opp", 0))
    hand_c = float(rec.get("hand_count", 0))
    opp_hand_c = float(rec.get("opp_hand_count", 5.0))
    hand_sh = float(rec.get("hand_shield", 0))
    opp_hand_sh = float(rec.get("opp_hand_shield", 30000.0))
    pg_c = float(rec.get("pg_count", 0))
    opp_pg_c = float(rec.get("opp_pg_count", 1.0))
    rg_c = float(rec.get("board_rg_count", 0))
    opp_rg_c = float(rec.get("opp_board_rg_count", 3.0))
    b_pwr = float(rec.get("board_power", 0))
    opp_b_pwr = float(rec.get("opp_board_power", 45000.0))
    cb = float(rec.get("cb_avail", 0))
    en = float(rec.get("energy", 0))
    dk_s = float(rec.get("deck_left", 20))
    dk_o = float(rec.get("opp_deck_left", 20))
    tr_s = float(rec.get("triggers_left_self", 8)) / max(1.0, dk_s + hand_c)
    tr_o = float(rec.get("triggers_left_opp_est", 8)) / max(1.0, dk_o + opp_hand_c)

    # Cap extreme OverTrigger (+100M) power spikes so linear weights aren't distorted
    b_pwr_capped = min(b_pwr, 250000.0)
    opp_b_pwr_capped = min(opp_b_pwr, 250000.0)
    hand_sh_capped = min(hand_sh, 200000.0)
    opp_hand_sh_capped = min(opp_hand_sh, 200000.0)

    return np.asarray(
        [
            (dmg_opp - dmg_self) / 6.0,
            dmg_opp / 6.0,
            dmg_self / 6.0,
            (hand_c - opp_hand_c) / 10.0,
            (hand_sh_capped - opp_hand_sh_capped) / 100000.0,
            (pg_c - opp_pg_c) / 4.0,
            (rg_c - opp_rg_c) / 5.0,
            (b_pwr_capped - opp_b_pwr_capped) / 100000.0,
            cb / 5.0,
            en / 10.0,
            min(1.0, dk_s / 15.0) - min(1.0, dk_o / 15.0),
            tr_s - tr_o,
        ],
        dtype=np.float64,
    )


# Backward-compatible alias
_record_to_value_vector = record_to_value_vector


def extract_value_vector(game: Any, p: PlayerState) -> np.ndarray:
    """Computes symmetric normalized feature vector for `V(state)` from `p`'s perspective."""
    return record_to_value_vector(extract_state_features(game, p))


def _sigmoid(z: float) -> float:
    z_c = max(-30.0, min(30.0, float(z)))
    return 1.0 / (1.0 + math.exp(-z_c))


class StateValueModel:
    """Fast CPU tabular value estimator `V(state) -> [0.0, 1.0]`."""

    def __init__(
        self,
        weights: Optional[Sequence[float]] = None,
        bias: float = 0.0,
        metadata: Optional[Dict[str, Any]] = None,
    ):
        self.weights = (
            np.asarray(weights, dtype=np.float64)
            if weights is not None
            else DEFAULT_VALUE_WEIGHTS.copy()
        )
        self.bias = float(bias)
        self.metadata: Dict[str, Any] = dict(metadata or {})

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

    def predict_records(self, records: Sequence[Dict[str, Any]]) -> np.ndarray:
        if not records:
            return np.zeros(0, dtype=np.float64)
        X = np.vstack([record_to_value_vector(r) for r in records])
        logits = np.clip(X @ self.weights + self.bias, -30.0, 30.0)
        return 1.0 / (1.0 + np.exp(-logits))

    def evaluate_metrics(self, records: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        """Computes Log-Loss, Brier Score, overall Accuracy, and phase-bucket Accuracy."""
        valid = [r for r in records if "won" in r]
        if not valid:
            return {"count": 0, "log_loss": 0.0, "brier_score": 0.0, "accuracy": 0.0}

        y = np.asarray([float(r["won"]) for r in valid], dtype=np.float64)
        p = np.clip(self.predict_records(valid), 1e-9, 1.0 - 1e-9)
        log_loss = -float(np.mean(y * np.log(p) + (1.0 - y) * np.log(1.0 - p)))
        brier = float(np.mean((p - y) ** 2))
        acc = float(np.mean((p >= 0.5) == (y >= 0.5)))

        turns = np.asarray([int(r.get("turn", 0)) for r in valid], dtype=np.int64)
        buckets: Dict[str, float] = {}
        for label, mask in (
            ("early_acc_t1_4", (turns >= 1) & (turns <= 4)),
            ("mid_acc_t5_8", (turns >= 5) & (turns <= 8)),
            ("late_acc_t9_plus", turns >= 9),
        ):
            if np.any(mask):
                buckets[label] = float(np.mean((p[mask] >= 0.5) == (y[mask] >= 0.5)))

        return {
            "count": len(valid),
            "log_loss": round(log_loss, 5),
            "brier_score": round(brier, 5),
            "accuracy": round(acc, 5),
            **{k: round(v, 5) for k, v in buckets.items()},
        }

    def fit_from_records(
        self,
        records: Sequence[Dict[str, Any]],
        l2_reg: float = 2.0,
        max_iter: int = 30,
        tol: float = 1e-6,
        lr: float = 0.25,
        steps: int = 200,
    ) -> float:
        """
        Fits L2-regularized logistic regression `(weights, bias)` via exact
        damped Newton-Raphson (IRLS) on Phase 0 `StateActionLogger` records
        containing `won` in {0, 1}. Returns final binary cross-entropy loss.
        """
        valid = [r for r in records if "won" in r]
        if not valid:
            return 0.0

        X = np.vstack([record_to_value_vector(r) for r in valid])
        y = np.asarray([float(r["won"]) for r in valid], dtype=np.float64)
        n, d = X.shape

        # Augmented design matrix [X, 1] where bias is unregularized
        Xa = np.hstack([X, np.ones((n, 1), dtype=np.float64)])
        theta = np.zeros(d + 1, dtype=np.float64)
        reg = np.diag([float(l2_reg)] * d + [1e-6])

        for _ in range(max(1, max_iter)):
            logits = np.clip(Xa @ theta, -30.0, 30.0)
            p = 1.0 / (1.0 + np.exp(-logits))
            w_diag = np.maximum(p * (1.0 - p), 1e-6)
            grad = Xa.T @ (p - y) + reg @ theta
            hess = (Xa.T * w_diag) @ Xa + reg
            try:
                step = np.linalg.solve(hess, grad)
            except np.linalg.LinAlgError:
                step = np.linalg.lstsq(hess, grad, rcond=None)[0]
            theta -= step
            if float(np.max(np.abs(step))) < tol:
                break

        self.weights = theta[:d].copy()
        self.bias = float(theta[d])

        logits = np.clip(X @ self.weights + self.bias, -30.0, 30.0)
        preds = np.clip(1.0 / (1.0 + np.exp(-logits)), 1e-9, 1.0 - 1e-9)
        return -float(np.mean(y * np.log(preds) + (1.0 - y) * np.log(1.0 - preds)))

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

    def save_weights(
        self,
        path: str | Path = DEFAULT_TRAINED_WEIGHTS_PATH,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Path:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        meta = dict(self.metadata)
        if metadata:
            meta.update(metadata)
        payload = {
            "feature_names": list(VALUE_FEATURE_NAMES),
            "weights": [round(float(w), 6) for w in self.weights],
            "weights_by_feature": {
                name: round(float(w), 6) for name, w in zip(VALUE_FEATURE_NAMES, self.weights)
            },
            "bias": round(float(self.bias), 6),
            "metadata": meta,
        }
        out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return out

    @classmethod
    def load_weights(cls, path: str | Path = DEFAULT_TRAINED_WEIGHTS_PATH) -> "StateValueModel":
        p = Path(path)
        data = json.loads(p.read_text(encoding="utf-8"))
        feat_names = tuple(data.get("feature_names", ()))
        if feat_names != VALUE_FEATURE_NAMES:
            raise ValueError(
                f"Feature mismatch in {p}: expected {VALUE_FEATURE_NAMES}, got {feat_names}"
            )
        return cls(
            weights=data["weights"],
            bias=float(data.get("bias", 0.0)),
            metadata=data.get("metadata") or {},
        )


def load_default_state_value_model() -> StateValueModel:
    """Loads trained `V(state)` weights if present, otherwise falls back to domain priors."""
    if DEFAULT_TRAINED_WEIGHTS_PATH.is_file():
        try:
            return StateValueModel.load_weights(DEFAULT_TRAINED_WEIGHTS_PATH)
        except Exception:
            pass
    return StateValueModel()


DEFAULT_STATE_VALUE_MODEL = load_default_state_value_model()
