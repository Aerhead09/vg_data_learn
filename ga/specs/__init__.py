"""Declarative and custom GA deck specifications."""

from ga.specs.altmile import AltmileDeckSpec
from ga.specs.flex_spec import FlexChromosome, FlexDeckSpec
from ga.specs.liael_draconis import DraconisDeckSpec

__all__ = [
    "AltmileDeckSpec",
    "DraconisDeckSpec",
    "FlexChromosome",
    "FlexDeckSpec",
]
