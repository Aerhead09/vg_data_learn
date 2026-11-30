"""
Chakrabarthi Deity Dragon, Nirvana Bagarvan Modular Policy Facade
=================================================================
Combines 5 phase mixins with BaseDeckPolicy:
- MulliganDiscardMixin: heuristics/nirvana/mulligan_and_discard.py
- RideStrideMixin: heuristics/nirvana/ride_and_stride.py
- MainPhaseMixin: heuristics/nirvana/main_phase.py
- BattlePhaseMixin: heuristics/nirvana/battle_phase.py
- GuardDefenseMixin: heuristics/nirvana/guard_and_defense.py
"""

from heuristics.base_policy import BaseDeckPolicy
from heuristics.nirvana.mulligan_and_discard import MulliganDiscardMixin
from heuristics.nirvana.ride_and_stride import RideStrideMixin
from heuristics.nirvana.main_phase import MainPhaseMixin
from heuristics.nirvana.battle_phase import BattlePhaseMixin
from heuristics.nirvana.guard_and_defense import GuardDefenseMixin


class NirvanaPolicy(
    MulliganDiscardMixin,
    RideStrideMixin,
    MainPhaseMixin,
    BattlePhaseMixin,
    GuardDefenseMixin,
    BaseDeckPolicy,
):
    """Facade policy for Chakrabarthi Deity Dragon, Nirvana Bagarvan (266KX6)."""
    use_universal_guard_solver: bool = True


__all__ = [
    "NirvanaPolicy",
    "MulliganDiscardMixin",
    "RideStrideMixin",
    "MainPhaseMixin",
    "BattlePhaseMixin",
    "GuardDefenseMixin",
]
