"""
Backward-compatible re-export shim for LiaelOdiumPolicy.
Delegates to modular facade at heuristics.liael_odium.
"""
from heuristics.liael_odium import LiaelOdiumPolicy

__all__ = ["LiaelOdiumPolicy"]
