"""
Estacion "Kachidoki" Modular Policy Facade
=========================================
Combines 5 phase mixins with BaseDeckPolicy:
- MulliganDiscardMixin: heuristics/estacion/mulligan_and_discard.py
- RideStrideMixin: heuristics/estacion/ride_and_stride.py
- MainPhaseMixin: heuristics/estacion/main_phase.py
- BattlePhaseMixin: heuristics/estacion/battle_phase.py
- GuardDefenseMixin: heuristics/estacion/guard_and_defense.py
"""

from heuristics.base_policy import BaseDeckPolicy
from heuristics.estacion.mulligan_and_discard import MulliganDiscardMixin
from heuristics.estacion.ride_and_stride import RideStrideMixin
from heuristics.estacion.main_phase import MainPhaseMixin
from heuristics.estacion.battle_phase import BattlePhaseMixin
from heuristics.estacion.guard_and_defense import GuardDefenseMixin


class EstacionPolicy(
    MulliganDiscardMixin,
    RideStrideMixin,
    MainPhaseMixin,
    BattlePhaseMixin,
    GuardDefenseMixin,
    BaseDeckPolicy,
):
    """Facade policy for Estacion "Kachidoki" combining 5 modular phase mixins."""
    use_universal_guard_solver: bool = True


__all__ = [
    "EstacionPolicy",
    "MulliganDiscardMixin",
    "RideStrideMixin",
    "MainPhaseMixin",
    "BattlePhaseMixin",
    "GuardDefenseMixin",
]
