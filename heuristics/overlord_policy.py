"""
Backward-compatible re-export shim for OverlordPolicy.
Delegates to modular facade at heuristics.overlord.
"""
from heuristics.overlord import OverlordPolicy

__all__ = ["OverlordPolicy"]
