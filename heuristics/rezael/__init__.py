"""
Rezael Veritas Modular Policy Facade (`rezael_veritas`)
=======================================================
Combines 5 phase mixins with BaseDeckPolicy:
- MulliganDiscardMixin: heuristics/rezael/mulligan_and_discard.py
- RideStrideMixin: heuristics/rezael/ride_and_stride.py
- MainPhaseMixin: heuristics/rezael/main_phase.py
- BattlePhaseMixin: heuristics/rezael/battle_phase.py
- GuardDefenseMixin: heuristics/rezael/guard_and_defense.py
"""

from heuristics.base_policy import BaseDeckPolicy
from heuristics.rezael.mulligan_and_discard import MulliganDiscardMixin
from heuristics.rezael.ride_and_stride import RideStrideMixin
from heuristics.rezael.main_phase import MainPhaseMixin
from heuristics.rezael.battle_phase import BattlePhaseMixin
from heuristics.rezael.guard_and_defense import GuardDefenseMixin


class RezaelPolicy(
    MulliganDiscardMixin,
    RideStrideMixin,
    MainPhaseMixin,
    BattlePhaseMixin,
    GuardDefenseMixin,
    BaseDeckPolicy,
):
    """Facade policy for Miracle of the Moon, Rezael Veritas combining 5 modular phase mixins."""
    use_universal_guard_solver: bool = True


__all__ = [
    "RezaelPolicy",
    "MulliganDiscardMixin",
    "RideStrideMixin",
    "MainPhaseMixin",
    "BattlePhaseMixin",
    "GuardDefenseMixin",
]
