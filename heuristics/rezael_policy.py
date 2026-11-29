"""
Backward-compatible re-export shim for RezaelPolicy.
Delegates to modular facade at heuristics.rezael.
"""
from heuristics.rezael import RezaelPolicy

__all__ = ["RezaelPolicy"]
