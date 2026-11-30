"""
Liael=Draconis (Fated One of Sacred Time) Modular Policy Facade
===============================================================
Combines 5 phase mixins with BaseDeckPolicy:
- MulliganDiscardMixin: heuristics/liael_draconis/mulligan_and_discard.py
- RideStrideMixin: heuristics/liael_draconis/ride_and_stride.py
- MainPhaseMixin: heuristics/liael_draconis/main_phase.py
- BattlePhaseMixin: heuristics/liael_draconis/battle_phase.py
- GuardDefenseMixin: heuristics/liael_draconis/guard_and_defense.py
"""

from heuristics.base_policy import BaseDeckPolicy
from heuristics.liael_draconis.mulligan_and_discard import MulliganDiscardMixin
from heuristics.liael_draconis.ride_and_stride import RideStrideMixin
from heuristics.liael_draconis.main_phase import MainPhaseMixin
from heuristics.liael_draconis.battle_phase import BattlePhaseMixin
from heuristics.liael_draconis.guard_and_defense import GuardDefenseMixin


class LiaelDraconisPolicy(
    MulliganDiscardMixin,
    RideStrideMixin,
    MainPhaseMixin,
    BattlePhaseMixin,
    GuardDefenseMixin,
    BaseDeckPolicy,
):
    """Facade policy for Fated One of Sacred Time, Liael=Draconis combining 5 modular phase mixins."""
    use_universal_guard_solver: bool = True


__all__ = [
    "LiaelDraconisPolicy",
    "MulliganDiscardMixin",
    "RideStrideMixin",
    "MainPhaseMixin",
    "BattlePhaseMixin",
    "GuardDefenseMixin",
]
