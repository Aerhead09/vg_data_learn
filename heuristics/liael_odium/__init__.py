"""
Liael=Odium (Destined One of Time) Modular Policy Facade
=========================================================
Combines 5 phase mixins with BaseDeckPolicy:
- MulliganDiscardMixin: heuristics/liael_odium/mulligan_and_discard.py
- RideStrideMixin: heuristics/liael_odium/ride_and_stride.py
- MainPhaseMixin: heuristics/liael_odium/main_phase.py
- BattlePhaseMixin: heuristics/liael_odium/battle_phase.py
- GuardDefenseMixin: heuristics/liael_odium/guard_and_defense.py
"""

from heuristics.base_policy import BaseDeckPolicy
from heuristics.liael_odium.mulligan_and_discard import MulliganDiscardMixin
from heuristics.liael_odium.ride_and_stride import RideStrideMixin
from heuristics.liael_odium.main_phase import MainPhaseMixin
from heuristics.liael_odium.battle_phase import BattlePhaseMixin
from heuristics.liael_odium.guard_and_defense import GuardDefenseMixin


class LiaelOdiumPolicy(
    MulliganDiscardMixin,
    RideStrideMixin,
    MainPhaseMixin,
    BattlePhaseMixin,
    GuardDefenseMixin,
    BaseDeckPolicy,
):
    """Facade policy for Destined One of Time, Liael=Odium combining 5 modular phase mixins."""
    use_universal_guard_solver: bool = True


__all__ = [
    "LiaelOdiumPolicy",
    "MulliganDiscardMixin",
    "RideStrideMixin",
    "MainPhaseMixin",
    "BattlePhaseMixin",
    "GuardDefenseMixin",
]
