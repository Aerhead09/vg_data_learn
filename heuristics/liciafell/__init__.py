"""
Liciafell Modular Policy Facade (DZ-BT16 Dragon Empire)
=======================================================
Combines 5 phase mixins with BaseDeckPolicy:
- MulliganDiscardMixin: heuristics/liciafell/mulligan_and_discard.py
- RideStrideMixin: heuristics/liciafell/ride_and_stride.py
- MainPhaseMixin: heuristics/liciafell/main_phase.py
- BattlePhaseMixin: heuristics/liciafell/battle_phase.py
- GuardDefenseMixin: heuristics/liciafell/guard_and_defense.py
"""

from heuristics.base_policy import BaseDeckPolicy
from heuristics.liciafell.mulligan_and_discard import MulliganDiscardMixin
from heuristics.liciafell.ride_and_stride import RideStrideMixin
from heuristics.liciafell.main_phase import MainPhaseMixin
from heuristics.liciafell.battle_phase import BattlePhaseMixin
from heuristics.liciafell.guard_and_defense import GuardDefenseMixin


class LiciafellPolicy(
    MulliganDiscardMixin,
    RideStrideMixin,
    MainPhaseMixin,
    BattlePhaseMixin,
    GuardDefenseMixin,
    BaseDeckPolicy,
):
    """Facade policy for Moonflower Stealth Princess, Lisciafael 'Fantome'."""
    use_universal_guard_solver: bool = True


__all__ = [
    "LiciafellPolicy",
    "MulliganDiscardMixin",
    "RideStrideMixin",
    "MainPhaseMixin",
    "BattlePhaseMixin",
    "GuardDefenseMixin",
]
