"""
Parameterized Universal Policy Vector (Phase 2A)
================================================
Extracts universal decision weights from `UniversalGuardSolver` into an immutable,
serializable `PolicyParams` (theta) vector suitable for automated tuning (CMA-ES /
adaptive ES / Optuna) and co-evolution alongside 50-card deck chromosomes.

All default values match Phase 1A constants bit-for-bit so default behavior has
zero regression and full seed determinism.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from typing import Any, Dict, Iterable, Mapping, Sequence, Tuple


PARAM_SPECS: Tuple[Tuple[str, float, float], ...] = (
    ("guard_aggression", 0.0, 1.0),
    ("hit_penalty_lethal", 6.0, 20.0),
    ("hit_penalty_dmg4", 1.5, 6.0),
    ("crit_risk_weight_dmg4", 2.0, 14.0),
    ("hit_penalty_crit2", 2.0, 8.0),
    ("hit_penalty_dmg3", 0.8, 4.0),
    ("hit_penalty_dmg2", 0.4, 2.8),
    ("hit_penalty_dmg1", 0.3, 2.5),
    ("hit_penalty_dmg0_nodrive", 0.1, 1.6),
    ("intercept_rested_cost", 0.2, 1.2),
    ("intercept_standing_cost", 0.3, 1.4),
    ("trigger_15k_cost", 0.5, 1.5),
    ("normal_unit_cost", 0.6, 1.8),
    ("pg_paid_cost", 1.2, 3.8),
    ("ot_small_cost", 2.0, 8.0),
    ("overshield_penalty", 0.0, 0.15),
)

PARAM_NAMES: Tuple[str, ...] = tuple(name for name, _, _ in PARAM_SPECS)
PARAM_BOUNDS: Dict[str, Tuple[float, float]] = {
    name: (lo, hi) for name, lo, hi in PARAM_SPECS
}


@dataclass(frozen=True)
class PolicyParams:
    """Immutable universal policy parameter vector theta."""

    guard_aggression: float = 0.50
    hit_penalty_lethal: float = 12.0
    hit_penalty_dmg4: float = 3.20
    crit_risk_weight_dmg4: float = 7.50
    hit_penalty_crit2: float = 4.60
    hit_penalty_dmg3: float = 2.05
    hit_penalty_dmg2: float = 1.25
    hit_penalty_dmg1: float = 1.05
    hit_penalty_dmg0_nodrive: float = 0.62
    intercept_rested_cost: float = 0.56
    intercept_standing_cost: float = 0.68
    trigger_15k_cost: float = 0.94
    normal_unit_cost: float = 1.06
    pg_paid_cost: float = 2.30
    ot_small_cost: float = 4.60
    overshield_penalty: float = 0.025

    def to_dict(self) -> Dict[str, float]:
        return {k: float(v) for k, v in asdict(self).items()}

    def to_vector(self) -> Tuple[float, ...]:
        return tuple(float(getattr(self, name)) for name in PARAM_NAMES)

    def to_normalized_vector(self) -> Tuple[float, ...]:
        out = []
        for name, lo, hi in PARAM_SPECS:
            val = float(getattr(self, name))
            span = hi - lo
            out.append((val - lo) / span if span > 0 else 0.0)
        return tuple(out)

    @classmethod
    def from_vector(cls, vec: Sequence[float]) -> "PolicyParams":
        if len(vec) != len(PARAM_SPECS):
            raise ValueError(
                f"Expected vector of length {len(PARAM_SPECS)}, got {len(vec)}."
            )
        kwargs: Dict[str, float] = {}
        for (name, lo, hi), raw in zip(PARAM_SPECS, vec):
            kwargs[name] = max(lo, min(hi, float(raw)))
        return cls(**kwargs)

    @classmethod
    def from_normalized_vector(cls, norm_vec: Sequence[float]) -> "PolicyParams":
        if len(norm_vec) != len(PARAM_SPECS):
            raise ValueError(
                f"Expected normalized vector of length {len(PARAM_SPECS)}, got {len(norm_vec)}."
            )
        kwargs: Dict[str, float] = {}
        for (name, lo, hi), u in zip(PARAM_SPECS, norm_vec):
            u_clamped = max(0.0, min(1.0, float(u)))
            kwargs[name] = lo + u_clamped * (hi - lo)
        return cls(**kwargs)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "PolicyParams":
        valid_names = {f.name for f in fields(cls)}
        kwargs: Dict[str, float] = {}
        for k, v in data.items():
            if k in valid_names:
                lo, hi = PARAM_BOUNDS[k]
                kwargs[k] = max(lo, min(hi, float(v)))
        return cls(**kwargs)

    def with_updates(self, **updates: float) -> "PolicyParams":
        base = self.to_dict()
        base.update(updates)
        return PolicyParams.from_dict(base)


DEFAULT_POLICY_PARAMS = PolicyParams()
