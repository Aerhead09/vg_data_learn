"""
Zerith Mirazh Modular Policy Facade
===================================
Combines 5 phase mixins with BaseDeckPolicy:
- MulliganDiscardMixin: heuristics/zerith/mulligan_and_discard.py
- RideStrideMixin: heuristics/zerith/ride_and_stride.py
- MainPhaseMixin: heuristics/zerith/main_phase.py
- BattlePhaseMixin: heuristics/zerith/battle_phase.py
- GuardDefenseMixin: heuristics/zerith/guard_and_defense.py
"""

from heuristics.base_policy import BaseDeckPolicy
from heuristics.zerith.mulligan_and_discard import MulliganDiscardMixin
from heuristics.zerith.ride_and_stride import RideStrideMixin
from heuristics.zerith.main_phase import MainPhaseMixin
from heuristics.zerith.battle_phase import BattlePhaseMixin
from heuristics.zerith.guard_and_defense import GuardDefenseMixin


class ZerithPolicy(
    MulliganDiscardMixin,
    RideStrideMixin,
    MainPhaseMixin,
    BattlePhaseMixin,
    GuardDefenseMixin,
    BaseDeckPolicy,
):
    """Facade policy for Arch-Mage of Crimson Moon, Zerith 'Mirazh' combining 5 phase mixins."""
    use_universal_guard_solver: bool = True


__all__ = [
    "ZerithPolicy",
    "MulliganDiscardMixin",
    "RideStrideMixin",
    "MainPhaseMixin",
    "BattlePhaseMixin",
    "GuardDefenseMixin",
]
