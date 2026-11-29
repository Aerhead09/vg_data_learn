"""
Backward-compatible re-export shim for SeraphSnowPolicy.
Delegates to modular facade at heuristics.seraph_snow.
"""
from heuristics.seraph_snow import SeraphSnowPolicy

__all__ = ["SeraphSnowPolicy"]
