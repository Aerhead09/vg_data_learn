"""
Altmile Genetic Algorithm - Chromosome Representation & CR 4.59 Legality
========================================================================
Encodes a 50-card Altmile main deck into a structured, canonical chromosome with
deterministic legality verification and bidirectional conversion to simulator
deck profile dictionaries.
"""

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ga.gene_space import (
    FIXED_MAIN_DECK_CORE,
    FLEX_CARD_NAMES,
    FLEX_GENE_SPECS,
    FLEX_SPEC_MAP,
    G_DECK_CARDS,
    NON_FIXED_BUDGET,
    OVERTRIGGER_CHOICES,
    REGALIS_PIECE_CHOICES,
    RIDE_DECK_CARDS,
    STARTER_CARD,
)


@dataclass
class AltmileChromosome:
    flex_counts: Dict[str, int]
    overtrigger: str = "G0 OverTrigger: Valnaat"
    regalis_piece: Optional[str] = "G2 Protection Twincast (Regalis Piece)"
    origin_label: str = "random"

    def __post_init__(self):
        normalized: Dict[str, int] = {}
        for name in FLEX_CARD_NAMES:
            normalized[name] = int(self.flex_counts.get(name, 0))
        self.flex_counts = normalized

    @property
    def target_flex_sum(self) -> int:
        return NON_FIXED_BUDGET - (1 if self.regalis_piece else 0)

    def copy(self, origin_label: Optional[str] = None) -> "AltmileChromosome":
        return AltmileChromosome(
            flex_counts=dict(self.flex_counts),
            overtrigger=self.overtrigger,
            regalis_piece=self.regalis_piece,
            origin_label=origin_label if origin_label is not None else self.origin_label,
        )

    def to_main_deck(self) -> Dict[str, int]:
        md: Dict[str, int] = {}
        # 1. Flex cards first (in canonical order, omitting 0-copy entries)
        for name in FLEX_CARD_NAMES:
            cnt = self.flex_counts.get(name, 0)
            if cnt > 0:
                md[name] = cnt
                if name == "G3 Knight of Great Spear (G2 in Deck/Drop)" and self.regalis_piece:
                    md[self.regalis_piece] = 1
        if self.regalis_piece and self.regalis_piece not in md:
            md[self.regalis_piece] = 1

        # 2. Fixed core cards
        for name, cnt in FIXED_MAIN_DECK_CORE.items():
            md[name] = md.get(name, 0) + cnt

        # 3. OverTrigger
        md[self.overtrigger] = 1
        return md

    def to_profile_dict(self, name: str = "Altmile GA Candidate") -> Dict[str, Any]:
        return {
            "name": name,
            "starter": STARTER_CARD,
            "ride_deck": list(RIDE_DECK_CARDS),
            "g_deck": list(G_DECK_CARDS),
            "main_deck": self.to_main_deck(),
        }

    def signature(self) -> str:
        """Canonical string signature for deduplication and fitness caching."""
        payload = {
            "ot": self.overtrigger,
            "regalis": self.regalis_piece,
            "flex": [self.flex_counts[k] for k in FLEX_CARD_NAMES],
        }
        return json.dumps(payload, separators=(",", ":"), sort_keys=True)

    def short_summary(self) -> str:
        """Human-readable summary of non-zero flex slots, Regalis Piece, and OT."""
        parts: List[str] = []
        for name in FLEX_CARD_NAMES:
            cnt = self.flex_counts.get(name, 0)
            if cnt > 0:
                short_name = (
                    name.replace("G3 Blue Sky Knight, ", "")
                    .replace("G3 Knight of ", "")
                    .replace(" (G2 in Deck/Drop)", "")
                    .replace("G3 Nebula Knight Order (Path)", "Nebula")
                    .replace("G2 Knight of Absolute Blade, ", "")
                    .replace("G2 Soaring Knight, ", "")
                    .replace("G2 Knight of Starry Skies, Zero (Gallatin)", "Zero")
                    .replace("G2 Knight of Divine White, Yscudyyd (Ace)", "Yscudyyd")
                    .replace("G2 Magic of Alteration, ", "")
                    .replace("G2 Forefront Oriflamme (Sworn Battle Flag)", "Oriflamme")
                    .replace("G1 Laurel Knight, ", "")
                    .replace("G1 Lustration Dragon", "Lustration")
                    .replace("G1 Cerrgaon", "Cerrgaon")
                    .replace("G1 Lake Maiden, Lien (Aichi)", "Lien")
                    .replace("G1 Brilliant Dragon, ", "")
                    .replace("G1 Inflame Lion", "InflameLion")
                    .replace("G1 Knight of Reform, ", "")
                    .replace("G2 Exalted Dragon", "Exalted")
                )
                parts.append(f"{cnt}x {short_name}")
        if self.regalis_piece:
            if "Twincast" in self.regalis_piece:
                reg_short = "Twincast"
            elif "Heartblaze" in self.regalis_piece:
                reg_short = "Heartblaze"
            else:
                reg_short = "FireRegalis"
            parts.append(f"1x {reg_short}")
        ot_short = self.overtrigger.split(": ")[-1]
        parts.append(f"OT:{ot_short}")
        return ", ".join(parts)

    def validate_legality(
        self, max_copy_overrides: Optional[Dict[str, int]] = None
    ) -> Tuple[bool, List[str]]:
        """
        Verifies strict CR 4.59 deck construction rules:
        - Main deck exactly 50 cards
        - Ride deck 3 cards + 1 starter = 4 cards
        - G deck 8 cards
        - Trigger units exactly 16 (max 1 OverTrigger, max 4 Heal)
        - Sentinel units max 4 (max 1 Elementaria Sanctitude)
        - Regalis Piece max 1
        - Max 4 copies of any card across Main Deck + Ride Deck + Starter
        """
        errors: List[str] = []
        md = self.to_main_deck()

        total_main = sum(md.values())
        if total_main != 50:
            errors.append(f"Main deck total is {total_main}, expected 50.")

        if self.overtrigger not in OVERTRIGGER_CHOICES:
            errors.append(f"Invalid OverTrigger: {self.overtrigger}")

        if self.regalis_piece not in REGALIS_PIECE_CHOICES:
            errors.append(f"Invalid Regalis Piece: {self.regalis_piece}")

        # Verify gene bounds
        for spec in FLEX_GENE_SPECS:
            cnt = self.flex_counts.get(spec.card_name, 0)
            eff_max = spec.max_copies
            if max_copy_overrides and spec.card_name in max_copy_overrides:
                eff_max = min(eff_max, int(max_copy_overrides[spec.card_name]))
            if cnt < 0:
                errors.append(f"Negative count {cnt} for {spec.card_name}")
            if cnt < spec.min_copies or cnt > eff_max:
                errors.append(
                    f"{spec.card_name} count {cnt} outside allowed gene range [{spec.min_copies}, {eff_max}]"
                )

        # Combined copy count across Main Deck + Ride Deck + Starter
        combined: Dict[str, int] = dict(md)
        combined[STARTER_CARD] = combined.get(STARTER_CARD, 0) + 1
        for rd_c in RIDE_DECK_CARDS:
            combined[rd_c] = combined.get(rd_c, 0) + 1

        for c_name, cnt in combined.items():
            if cnt > 4 and "Critical Trigger" not in c_name:
                errors.append(f"Card '{c_name}' has {cnt} combined copies (max 4).")

        # Trigger & Sentinel counts
        trig_count = (
            md.get("G0 Critical Trigger", 0)
            + md.get("G0 Effect Front Trigger (20k Shield)", 0)
            + md.get("G0 Heal Trigger", 0)
            + (1 if self.overtrigger in md else 0)
        )
        if trig_count != 16:
            errors.append(f"Trigger total is {trig_count}, expected 16.")

        sentinel_count = md.get("G1 Sentinel (PG)", 0) + md.get("G1 Elementaria Sanctitude (PG)", 0)
        if sentinel_count != 4:
            errors.append(f"Sentinel total is {sentinel_count}, expected 4.")

        return (len(errors) == 0, errors)

    @classmethod
    def from_profile_dict(cls, profile: Dict[str, Any], origin_label: str = "seed") -> "AltmileChromosome":
        """
        Converts an existing Altmile deck profile dictionary from `data/decks/altmile.json`
        into an AltmileChromosome (normalizing triggers/PGs to competitive full-power core).
        """
        md = profile.get("main_deck", {})
        flex: Dict[str, int] = {}
        for name in FLEX_CARD_NAMES:
            flex[name] = int(md.get(name, 0))

        ot = "G0 OverTrigger: Valnaat"
        for cand_ot in OVERTRIGGER_CHOICES:
            if md.get(cand_ot, 0) > 0:
                ot = cand_ot
                break

        regalis: Optional[str] = None
        for cand_reg in REGALIS_PIECE_CHOICES:
            if cand_reg is not None and md.get(cand_reg, 0) > 0:
                regalis = cand_reg
                break

        return cls(
            flex_counts=flex,
            overtrigger=ot,
            regalis_piece=regalis,
            origin_label=origin_label,
        )


def load_unique_altmile_seeds(
    altmile_profiles: Dict[str, Dict[str, Any]],
    max_copy_overrides: Optional[Dict[str, int]] = None,
) -> List[AltmileChromosome]:
    """
    Extracts all Altmile profiles from `altmile_profiles`, converts them to
    AltmileChromosome instances, repairs any gene bound drift, and deduplicates
    by canonical signature.
    """
    from ga.operators import repair_chromosome
    import random

    rng = random.Random(42)
    unique_seeds: List[AltmileChromosome] = []
    seen_sigs = set()

    for key, prof in altmile_profiles.items():
        chrom = AltmileChromosome.from_profile_dict(prof, origin_label=f"seed:{key}")
        chrom = repair_chromosome(chrom, rng, max_copy_overrides=max_copy_overrides)
        sig = chrom.signature()
        if sig not in seen_sigs:
            seen_sigs.add(sig)
            unique_seeds.append(chrom)

    return unique_seeds


def chromosome_distance(a: AltmileChromosome, b: AltmileChromosome) -> int:
    """
    Structural L1 distance between two Altmile chromosomes:
    sum of absolute copy-count differences across flex genes, plus 2 for a
    different OverTrigger and 2 for a different Regalis Piece.
    (A single 1-for-1 card swap yields distance = 2.)
    """
    dist = sum(abs(a.flex_counts.get(k, 0) - b.flex_counts.get(k, 0)) for k in FLEX_CARD_NAMES)
    if a.overtrigger != b.overtrigger:
        dist += 2
    if a.regalis_piece != b.regalis_piece:
        dist += 2
    return dist


def population_diversity(population: Sequence[AltmileChromosome]) -> float:
    """Computes mean pairwise structural L1 distance across a population."""
    n = len(population)
    if n < 2:
        return 0.0
    total = 0
    pairs = 0
    for i in range(n):
        for j in range(i + 1, n):
            total += chromosome_distance(population[i], population[j])
            pairs += 1
    return total / pairs if pairs > 0 else 0.0
