"""
Sealed Blaze of Arbitration, Bavsargra Aksayya Modular Policy Facade
====================================================================
Combines 5 phase mixins with BaseDeckPolicy:
- MulliganDiscardMixin: heuristics/bavsargra/mulligan_and_discard.py
- RideStrideMixin: heuristics/bavsargra/ride_and_stride.py
- MainPhaseMixin: heuristics/bavsargra/main_phase.py
- BattlePhaseMixin: heuristics/bavsargra/battle_phase.py
- GuardDefenseMixin: heuristics/bavsargra/guard_and_defense.py
"""

from heuristics.base_policy import BaseDeckPolicy
from heuristics.bavsargra.mulligan_and_discard import MulliganDiscardMixin
from heuristics.bavsargra.ride_and_stride import RideStrideMixin
from heuristics.bavsargra.main_phase import MainPhaseMixin
from heuristics.bavsargra.battle_phase import BattlePhaseMixin
from heuristics.bavsargra.guard_and_defense import GuardDefenseMixin


class BavsargraPolicy(
    MulliganDiscardMixin,
    RideStrideMixin,
    MainPhaseMixin,
    BattlePhaseMixin,
    GuardDefenseMixin,
    BaseDeckPolicy,
):
    """Facade policy for Bavsargra Aksayya (1B1KJY + Bonds Beyond Despair, Trickmoon)."""
    use_universal_guard_solver: bool = True


__all__ = [
    "BavsargraPolicy",
    "MulliganDiscardMixin",
    "RideStrideMixin",
    "MainPhaseMixin",
    "BattlePhaseMixin",
    "GuardDefenseMixin",
]
