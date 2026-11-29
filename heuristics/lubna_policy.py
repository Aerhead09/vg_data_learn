"""
Backward-compatible re-export shim for LubnaPolicy.
Delegates to modular facade at heuristics.lubna.
"""
from heuristics.lubna import LubnaPolicy

__all__ = ["LubnaPolicy"]
