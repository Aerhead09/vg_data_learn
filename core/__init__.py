"""
Cardfight!! Vanguard Core Engine Package (CR ver. 4.45)
======================================================
Exports:
- Models: CardInstance, UnitState, CardTelemetry, PlayerState
- Engine: VanguardGameEngine, load_card_db
- Orchestrator: HeuristicPolicyEngine (lazy loaded to prevent import cycles)
"""

from core.models import (
    CardInstance,
    UnitState,
    CardTelemetry,
    PlayerState,
)
from core.engine import (
    VanguardGameEngine,
    load_card_db,
)


def __getattr__(name: str):
    if name == "HeuristicPolicyEngine":
        from core.orchestrator import HeuristicPolicyEngine
        return HeuristicPolicyEngine
    raise AttributeError(f"module 'core' has no attribute '{name}'")


__all__ = [
    "CardInstance",
    "UnitState",
    "CardTelemetry",
    "PlayerState",
    "VanguardGameEngine",
    "load_card_db",
    "HeuristicPolicyEngine",
]
