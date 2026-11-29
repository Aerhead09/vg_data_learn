"""
Backward-compatible re-export shim for AichiPolicy.
Delegates to modular facade at heuristics.aichi.
"""
from heuristics.aichi import AichiPolicy

__all__ = ["AichiPolicy"]
