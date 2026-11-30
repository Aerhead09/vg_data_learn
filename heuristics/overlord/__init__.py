"""
Dragonic Overlord (172REC) Modular Policy Facade
================================================
Combines 5 phase mixins with BaseDeckPolicy:
- MulliganDiscardMixin: heuristics/overlord/mulligan_and_discard.py
- RideStrideMixin: heuristics/overlord/ride_and_stride.py
- MainPhaseMixin: heuristics/overlord/main_phase.py
- BattlePhaseMixin: heuristics/overlord/battle_phase.py
- GuardDefenseMixin: heuristics/overlord/guard_and_defense.py
"""

from heuristics.base_policy import BaseDeckPolicy
from heuristics.overlord.mulligan_and_discard import MulliganDiscardMixin
from heuristics.overlord.ride_and_stride import RideStrideMixin
from heuristics.overlord.main_phase import MainPhaseMixin
from heuristics.overlord.battle_phase import BattlePhaseMixin
from heuristics.overlord.guard_and_defense import GuardDefenseMixin


class OverlordPolicy(
    MulliganDiscardMixin,
    RideStrideMixin,
    MainPhaseMixin,
    BattlePhaseMixin,
    GuardDefenseMixin,
    BaseDeckPolicy,
):
    """Facade policy for Dragonic Overlord / Vortex Dragon combining 5 modular phase mixins."""
    use_universal_guard_solver: bool = True


__all__ = [
    "OverlordPolicy",
    "MulliganDiscardMixin",
    "RideStrideMixin",
    "MainPhaseMixin",
    "BattlePhaseMixin",
    "GuardDefenseMixin",
]
