"""
Modular Mixin Facade for Blue Sky Knight, Altmile (`AltmilePolicy`)
===================================================================
Composes phase-specific Mixins left-to-right before `BaseDeckPolicy`.
"""

from heuristics.base_policy import BaseDeckPolicy
from heuristics.altmile.mulligan_and_discard import MulliganDiscardMixin
from heuristics.altmile.ride_and_stride import RideStrideMixin
from heuristics.altmile.main_phase import MainPhaseMixin
from heuristics.altmile.battle_phase import BattlePhaseMixin
from heuristics.altmile.guard_and_defense import GuardDefenseMixin


class AltmilePolicy(
    MulliganDiscardMixin,
    RideStrideMixin,
    MainPhaseMixin,
    BattlePhaseMixin,
    GuardDefenseMixin,
    BaseDeckPolicy,
):
    """Modularized heuristic policy for Blue Sky Knight, Altmile (DZ-SS20)."""
    use_universal_guard_solver: bool = True


__all__ = [
    "AltmilePolicy",
    "MulliganDiscardMixin",
    "RideStrideMixin",
    "MainPhaseMixin",
    "BattlePhaseMixin",
    "GuardDefenseMixin",
]
