"""
Lubna & Santhi Modular Policy Facade
====================================
Combines 5 phase mixins with BaseDeckPolicy:
- MulliganDiscardMixin: heuristics/lubna/mulligan_and_discard.py
- RideStrideMixin: heuristics/lubna/ride_and_stride.py
- MainPhaseMixin: heuristics/lubna/main_phase.py
- BattlePhaseMixin: heuristics/lubna/battle_phase.py
- GuardDefenseMixin: heuristics/lubna/guard_and_defense.py
"""

from heuristics.lubna.mulligan_and_discard import MulliganDiscardMixin
from heuristics.lubna.ride_and_stride import RideStrideMixin
from heuristics.lubna.main_phase import MainPhaseMixin
from heuristics.lubna.battle_phase import BattlePhaseMixin
from heuristics.lubna.guard_and_defense import GuardDefenseMixin
from heuristics.base_policy import BaseDeckPolicy


class LubnaPolicy(
    MulliganDiscardMixin,
    RideStrideMixin,
    MainPhaseMixin,
    BattlePhaseMixin,
    GuardDefenseMixin,
    BaseDeckPolicy,
):
    """Facade policy for Lubna & Santhi combining 5 modular phase mixins."""
    use_universal_guard_solver: bool = True


__all__ = [
    "LubnaPolicy",
    "MulliganDiscardMixin",
    "RideStrideMixin",
    "MainPhaseMixin",
    "BattlePhaseMixin",
    "GuardDefenseMixin",
]
