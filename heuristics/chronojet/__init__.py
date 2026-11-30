"""
Modular Mixin Facade for Chronojet Dragon (`ChronojetPolicy`)
=============================================================
Composes phase-specific Mixins left-to-right before `BaseDeckPolicy`.
"""

from heuristics.base_policy import BaseDeckPolicy
from heuristics.chronojet.mulligan_and_discard import MulliganDiscardMixin
from heuristics.chronojet.ride_and_stride import RideStrideMixin
from heuristics.chronojet.main_phase import MainPhaseMixin
from heuristics.chronojet.battle_phase import BattlePhaseMixin
from heuristics.chronojet.guard_and_defense import GuardDefenseMixin


class ChronojetPolicy(
    MulliganDiscardMixin,
    RideStrideMixin,
    MainPhaseMixin,
    BattlePhaseMixin,
    GuardDefenseMixin,
    BaseDeckPolicy,
):
    """Modularized heuristic policy for Chronojet Dragon (DZ-SS16 Chrono Icon)."""
    use_universal_guard_solver: bool = True


__all__ = [
    "ChronojetPolicy",
    "MulliganDiscardMixin",
    "RideStrideMixin",
    "MainPhaseMixin",
    "BattlePhaseMixin",
    "GuardDefenseMixin",
]
