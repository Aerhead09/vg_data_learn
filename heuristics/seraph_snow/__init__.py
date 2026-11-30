"""
Seraph Snow / Aurora Battle Princess Modular Policy Facade
=========================================================
Combines 5 phase mixins with BaseDeckPolicy:
- MulliganDiscardMixin: heuristics/seraph_snow/mulligan_and_discard.py
- RideStrideMixin: heuristics/seraph_snow/ride_and_stride.py
- MainPhaseMixin: heuristics/seraph_snow/main_phase.py
- BattlePhaseMixin: heuristics/seraph_snow/battle_phase.py
- GuardDefenseMixin: heuristics/seraph_snow/guard_and_defense.py
"""

from heuristics.base_policy import BaseDeckPolicy
from heuristics.seraph_snow.mulligan_and_discard import MulliganDiscardMixin
from heuristics.seraph_snow.ride_and_stride import RideStrideMixin
from heuristics.seraph_snow.main_phase import MainPhaseMixin
from heuristics.seraph_snow.battle_phase import BattlePhaseMixin
from heuristics.seraph_snow.guard_and_defense import GuardDefenseMixin


class SeraphSnowPolicy(
    MulliganDiscardMixin,
    RideStrideMixin,
    MainPhaseMixin,
    BattlePhaseMixin,
    GuardDefenseMixin,
    BaseDeckPolicy,
):
    """Facade policy for Aurora Battle Princess (Seraph Purelight) combining 5 phase mixins."""
    use_universal_guard_solver: bool = True


__all__ = [
    "SeraphSnowPolicy",
    "MulliganDiscardMixin",
    "RideStrideMixin",
    "MainPhaseMixin",
    "BattlePhaseMixin",
    "GuardDefenseMixin",
]
