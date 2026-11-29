"""
Backward-compatible re-export shim for LiaelDraconisPolicy.
Delegates to modular facade at heuristics.liael_draconis.
"""
from heuristics.liael_draconis import LiaelDraconisPolicy

__all__ = ["LiaelDraconisPolicy"]
