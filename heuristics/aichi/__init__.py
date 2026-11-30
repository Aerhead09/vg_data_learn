"""
Aichi Icon ("maxtune_aichi") Modular Policy Facade
================================================
Combines 5 phase mixins with BaseDeckPolicy:
- MulliganDiscardMixin: heuristics/aichi/mulligan_and_discard.py
- RideStrideMixin: heuristics/aichi/ride_and_stride.py
- MainPhaseMixin: heuristics/aichi/main_phase.py
- BattlePhaseMixin: heuristics/aichi/battle_phase.py
- GuardDefenseMixin: heuristics/aichi/guard_and_defense.py
"""

from heuristics.base_policy import BaseDeckPolicy
from heuristics.aichi.mulligan_and_discard import MulliganDiscardMixin
from heuristics.aichi.ride_and_stride import RideStrideMixin
from heuristics.aichi.main_phase import MainPhaseMixin
from heuristics.aichi.battle_phase import BattlePhaseMixin
from heuristics.aichi.guard_and_defense import GuardDefenseMixin


class AichiPolicy(
    MulliganDiscardMixin,
    RideStrideMixin,
    MainPhaseMixin,
    BattlePhaseMixin,
    GuardDefenseMixin,
    BaseDeckPolicy,
):
    """Facade policy for Aichi Icon (maxtune_aichi) combining 5 modular phase mixins."""
    use_universal_guard_solver: bool = True


__all__ = [
    "AichiPolicy",
    "MulliganDiscardMixin",
    "RideStrideMixin",
    "MainPhaseMixin",
    "BattlePhaseMixin",
    "GuardDefenseMixin",
]
