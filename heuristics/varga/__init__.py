"""
Varga Dragres "Tensei" Modular Policy Facade
===============================================
Combines 5 phase mixins with BaseDeckPolicy:
- MulliganDiscardMixin: heuristics/varga/mulligan_and_discard.py
- RideStrideMixin: heuristics/varga/ride_and_stride.py
- MainPhaseMixin: heuristics/varga/main_phase.py
- BattlePhaseMixin: heuristics/varga/battle_phase.py
- GuardDefenseMixin: heuristics/varga/guard_and_defense.py
"""

from heuristics.base_policy import BaseDeckPolicy
from heuristics.varga.mulligan_and_discard import MulliganDiscardMixin
from heuristics.varga.ride_and_stride import RideStrideMixin
from heuristics.varga.main_phase import MainPhaseMixin
from heuristics.varga.battle_phase import BattlePhaseMixin
from heuristics.varga.guard_and_defense import GuardDefenseMixin


class VargaPolicy(
    MulliganDiscardMixin,
    RideStrideMixin,
    MainPhaseMixin,
    BattlePhaseMixin,
    GuardDefenseMixin,
    BaseDeckPolicy,
):
    """Facade policy for Varga Dragres \"Tensei\" combining 5 modular phase mixins."""
    use_universal_guard_solver: bool = True


__all__ = [
    "VargaPolicy",
    "MulliganDiscardMixin",
    "RideStrideMixin",
    "MainPhaseMixin",
    "BattlePhaseMixin",
    "GuardDefenseMixin",
]
