"""
GA Target Spec Registry
=======================
Central registry mapping CLI `--target <name>` keys to `BaseDeckSpec` instances.
Register new `FlexDeckSpec` or custom `BaseDeckSpec` targets here so `run_ga.py`
can optimize them immediately without duplicating any evaluator or optimizer code.
"""

from typing import Dict, List

from ga.base import BaseDeckSpec
from ga.specs.altmile import AltmileDeckSpec
from ga.specs.liael_draconis import DraconisDeckSpec


SPEC_REGISTRY: Dict[str, BaseDeckSpec] = {}


def register_spec(spec: BaseDeckSpec) -> BaseDeckSpec:
    """Registers a `BaseDeckSpec` under `spec.name` (case-insensitive lookup)."""
    SPEC_REGISTRY[spec.name.lower()] = spec
    return spec


def get_spec(name: str) -> BaseDeckSpec:
    """Returns the registered `BaseDeckSpec` for `name` or raises KeyError."""
    key = name.strip().lower()
    if key not in SPEC_REGISTRY:
        available = ", ".join(sorted(SPEC_REGISTRY.keys()))
        raise KeyError(f"Unknown GA target '{name}'. Registered targets: {available}")
    return SPEC_REGISTRY[key]


def list_specs() -> List[str]:
    """Returns sorted list of registered GA target names."""
    return sorted(SPEC_REGISTRY.keys())


# Built-in reference deck specs
register_spec(AltmileDeckSpec())
register_spec(DraconisDeckSpec())
