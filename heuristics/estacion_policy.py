"""
Backward-compatible re-export shim for EstacionPolicy.
Delegates to modular facade at heuristics.estacion.
"""
from heuristics.estacion import EstacionPolicy

__all__ = ["EstacionPolicy"]
