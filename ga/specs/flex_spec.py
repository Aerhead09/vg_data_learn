"""
Generic Flex-Pool Deck Spec (`FlexDeckSpec` & `FlexChromosome`)
===============================================================
Plug-and-play GA specification for ANY Cardfight!! Vanguard deck archetype
with a fixed core (e.g. triggers & sentinels) and an evolvable flex card pool,
plus optional OverTrigger and Regalis Piece categorical genes.

Adding a new deck GA takes ~25 lines: instantiate `FlexDeckSpec(...)` and
register it in `ga/registry.py`.
"""

from dataclasses import dataclass, field
import json
import random
from typing import Any, Dict, List, Optional, Sequence, Tuple

import config
from ga.base import BaseDeckSpec, GeneSpec


@dataclass
class FlexChromosome:
    """Generic 50-card chromosome backed by a declarative `FlexDeckSpec`."""

    spec: "FlexDeckSpec"
    flex_counts: Dict[str, int]
    overtrigger: str
    regalis_piece: Optional[str] = None
    origin_label: str = "random"

    def __post_init__(self):
        normalized: Dict[str, int] = {}
        for name in self.spec.flex_card_names:
            normalized[name] = int(self.flex_counts.get(name, 0))
        self.flex_counts = normalized

    @property
    def target_flex_sum(self) -> int:
        fixed_total = sum(self.spec.fixed_core.values())
        ot_slots = 1 if self.overtrigger else 0
        reg_slots = 1 if self.regalis_piece else 0
        return 50 - fixed_total - ot_slots - reg_slots

    def copy(self, origin_label: Optional[str] = None) -> "FlexChromosome":
        return FlexChromosome(
            spec=self.spec,
            flex_counts=dict(self.flex_counts),
            overtrigger=self.overtrigger,
            regalis_piece=self.regalis_piece,
            origin_label=origin_label if origin_label is not None else self.origin_label,
        )

    def signature(self) -> str:
        payload = {
            "ot": self.overtrigger,
            "regalis": self.regalis_piece,
            "flex": [self.flex_counts[k] for k in self.spec.flex_card_names],
        }
        return json.dumps(payload, separators=(",", ":"), sort_keys=True)

    def to_main_deck(self) -> Dict[str, int]:
        md: Dict[str, int] = {}
        for name in self.spec.flex_card_names:
            cnt = self.flex_counts.get(name, 0)
            if cnt > 0:
                md[name] = cnt
        if self.regalis_piece:
            md[self.regalis_piece] = md.get(self.regalis_piece, 0) + 1
        for name, cnt in self.spec.fixed_core.items():
            if cnt > 0:
                md[name] = md.get(name, 0) + cnt
        if self.overtrigger:
            md[self.overtrigger] = md.get(self.overtrigger, 0) + 1
        return md

    def to_profile_dict(
        self,
        name: Optional[str] = None,
        deck_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        profile: Dict[str, Any] = {
            "name": name or f"{self.spec.display_name} GA Candidate",
            "starter": self.spec.starter,
            "ride_deck": list(self.spec.ride_deck),
            "main_deck": self.to_main_deck(),
        }
        if deck_id:
            profile["deck_id"] = deck_id
        if self.spec.clan_nation:
            profile["clan_nation"] = self.spec.clan_nation
        if self.spec.policy:
            profile["policy"] = self.spec.policy
        if self.spec.g_deck:
            profile["g_deck"] = list(self.spec.g_deck)
        if self.spec.crest:
            profile["crest"] = self.spec.crest
        return profile

    def short_summary(self) -> str:
        parts = [
            f"{self.flex_counts[n]}x {n}"
            for n in self.spec.flex_card_names
            if self.flex_counts.get(n, 0) > 0
        ]
        if self.regalis_piece:
            parts.append(f"1x {self.regalis_piece}")
        if self.overtrigger:
            parts.append(f"OT:{self.overtrigger.split(': ')[-1]}")
        return ", ".join(parts)

    def validate_legality(
        self, max_copy_overrides: Optional[Dict[str, int]] = None
    ) -> Tuple[bool, List[str]]:
        return self.spec.validate_legality(self, max_copy_overrides=max_copy_overrides)


class FlexDeckSpec(BaseDeckSpec):
    """
    Declarative `BaseDeckSpec` implementation for any deck with a fixed core
    (triggers/sentinels/mandatory pieces) and an evolvable flex pool.
    """

    def __init__(
        self,
        name: str,
        display_name: str,
        archetype: str,
        starter: str,
        ride_deck: Sequence[str],
        fixed_core: Dict[str, int],
        overtrigger_choices: Sequence[str],
        regalis_choices: Sequence[Optional[str]],
        flex_genes: Sequence[GeneSpec],
        default_opponents: Sequence[str],
        full_meta_opponents: Optional[Sequence[str]] = None,
        policy: Optional[str] = None,
        clan_nation: Optional[str] = None,
        g_deck: Optional[Sequence[str]] = None,
        crest: Optional[str] = None,
        min_grade_floors: Optional[Dict[int, int]] = None,
        default_stage1_matches: int = 80,
        default_stage2_matches: int = 220,
        default_patience: int = 6,
        sync_metadata_on_save: bool = True,
    ):
        self.name = name
        self.display_name = display_name
        self.archetype = archetype
        prefix = name if archetype.lower() in name.lower() else f"{archetype}_{name}"
        self.candidate_profile_key = f"{prefix}_ga_candidate"
        self.default_profile_key = f"{prefix}_ga_champion"
        self.default_history_filename = f"{name}_ga_evolution_history.json"
        self.starter = starter
        self.ride_deck = tuple(ride_deck)
        self.fixed_core = dict(fixed_core)
        self.overtrigger_choices = tuple(overtrigger_choices)
        self.regalis_choices = tuple(regalis_choices) if regalis_choices else (None,)
        self.flex_genes = tuple(flex_genes)
        self.flex_spec_map: Dict[str, GeneSpec] = {g.card_name: g for g in self.flex_genes}
        self.flex_card_names = tuple(g.card_name for g in self.flex_genes)
        self.default_opponents = tuple(default_opponents)
        self.full_meta_opponents = tuple(full_meta_opponents or default_opponents)
        self.policy = policy
        self.clan_nation = clan_nation
        self.g_deck = tuple(g_deck) if g_deck else ()
        self.crest = crest
        self.min_grade_floors = dict(min_grade_floors or {})
        self.default_stage1_matches = default_stage1_matches
        self.default_stage2_matches = default_stage2_matches
        self.default_patience = default_patience
        self.sync_metadata_on_save = sync_metadata_on_save

    def _eff_max(
        self, card_name: str, max_copy_overrides: Optional[Dict[str, int]] = None
    ) -> int:
        gs = self.flex_spec_map[card_name]
        if max_copy_overrides and card_name in max_copy_overrides:
            return max(gs.min_copies, min(gs.max_copies, int(max_copy_overrides[card_name])))
        return gs.max_copies

    def _weighted_choice(
        self, candidates: Sequence[str], rng: random.Random, inverse: bool = False
    ) -> str:
        weights = [
            (1.0 / max(self.flex_spec_map[n].prior_weight, 0.5))
            if inverse
            else float(max(self.flex_spec_map[n].prior_weight, 0.5))
            for n in candidates
        ]
        return rng.choices(list(candidates), weights=weights, k=1)[0]

    def repair_chromosome(
        self,
        chrom: FlexChromosome,
        rng: random.Random,
        max_copy_overrides: Optional[Dict[str, int]] = None,
    ) -> FlexChromosome:
        rep = chrom.copy()
        if self.overtrigger_choices and rep.overtrigger not in self.overtrigger_choices:
            rep.overtrigger = self.overtrigger_choices[0]
        if rep.regalis_piece not in self.regalis_choices:
            rep.regalis_piece = self.regalis_choices[0]

        for gs in self.flex_genes:
            hi = self._eff_max(gs.card_name, max_copy_overrides)
            val = int(rep.flex_counts.get(gs.card_name, 0))
            rep.flex_counts[gs.card_name] = max(gs.min_copies, min(hi, val))

        # Optional per-grade minimum floors
        for grade, min_floor in self.min_grade_floors.items():
            g_cards = [g.card_name for g in self.flex_genes if g.grade == grade]
            g_sum = sum(rep.flex_counts[c] for c in g_cards)
            while g_sum < min_floor:
                addable = [
                    c for c in g_cards if rep.flex_counts[c] < self._eff_max(c, max_copy_overrides)
                ]
                if not addable:
                    break
                pick = self._weighted_choice(addable, rng)
                rep.flex_counts[pick] += 1
                g_sum += 1

        # Balance to exact 50-card main deck
        target = rep.target_flex_sum
        cur = sum(rep.flex_counts.values())

        for _ in range(120):
            if cur == target:
                break
            if cur < target:
                addable = [
                    n for n in self.flex_card_names
                    if rep.flex_counts[n] < self._eff_max(n, max_copy_overrides)
                ]
                if not addable:
                    break
                pick = self._weighted_choice(addable, rng, inverse=False)
                rep.flex_counts[pick] += 1
                cur += 1
            else:
                removable = []
                for n in self.flex_card_names:
                    gs = self.flex_spec_map[n]
                    if rep.flex_counts[n] <= gs.min_copies:
                        continue
                    floor = self.min_grade_floors.get(gs.grade, 0)
                    if floor > 0:
                        g_sum = sum(
                            rep.flex_counts[c.card_name]
                            for c in self.flex_genes
                            if c.grade == gs.grade
                        )
                        if g_sum <= floor:
                            continue
                    removable.append(n)
                if not removable:
                    removable = [
                        n for n in self.flex_card_names
                        if rep.flex_counts[n] > self.flex_spec_map[n].min_copies
                    ]
                if not removable:
                    break
                pick = self._weighted_choice(removable, rng, inverse=True)
                rep.flex_counts[pick] -= 1
                cur -= 1

        return rep

    def load_warm_start_seeds(
        self, max_copy_overrides: Optional[Dict[str, int]] = None
    ) -> List[FlexChromosome]:
        deck_path = config.DECKS_DIR / f"{self.archetype}.json"
        if not deck_path.exists():
            return []
        with open(deck_path, "r", encoding="utf-8") as f:
            profiles = json.load(f)

        rng = random.Random(0)
        seeds: List[FlexChromosome] = []
        seen = set()
        for key, prof in profiles.items():
            md = prof.get("main_deck", {})
            if not isinstance(md, dict):
                continue
            default_ot = self.overtrigger_choices[0] if self.overtrigger_choices else ""
            ot = next((c for c in self.overtrigger_choices if md.get(c, 0) > 0), default_ot)
            reg = next((c for c in self.regalis_choices if c and md.get(c, 0) > 0), None)
            flex = {n: int(md.get(n, 0)) for n in self.flex_card_names}
            raw = FlexChromosome(
                spec=self,
                flex_counts=flex,
                overtrigger=ot,
                regalis_piece=reg,
                origin_label=f"seed:{key}",
            )
            rep = self.repair_chromosome(raw, rng, max_copy_overrides=max_copy_overrides)
            ok, _ = self.validate_legality(rep, max_copy_overrides=max_copy_overrides)
            if ok:
                sig = rep.signature()
                if sig not in seen:
                    seen.add(sig)
                    seeds.append(rep)
        return seeds

    def random_chromosome(
        self,
        rng: random.Random,
        origin_label: str = "random",
        max_copy_overrides: Optional[Dict[str, int]] = None,
        uniform_explore: bool = False,
    ) -> FlexChromosome:
        ot = rng.choice(self.overtrigger_choices) if self.overtrigger_choices else ""
        reg = rng.choice(self.regalis_choices) if self.regalis_choices else None
        flex: Dict[str, int] = {}
        for gs in self.flex_genes:
            hi = self._eff_max(gs.card_name, max_copy_overrides)
            prob = 0.60 if uniform_explore else min(0.95, 0.25 * gs.prior_weight)
            if rng.random() < prob:
                flex[gs.card_name] = rng.randint(gs.min_copies, hi)
            else:
                flex[gs.card_name] = gs.min_copies
        raw = FlexChromosome(
            spec=self,
            flex_counts=flex,
            overtrigger=ot,
            regalis_piece=reg,
            origin_label=origin_label,
        )
        return self.repair_chromosome(raw, rng, max_copy_overrides=max_copy_overrides)

    def crossover(
        self,
        parent_a: FlexChromosome,
        parent_b: FlexChromosome,
        rng: random.Random,
        origin_label: str = "cx",
        max_copy_overrides: Optional[Dict[str, int]] = None,
    ) -> FlexChromosome:
        use_blend = rng.random() < 0.5
        child_flex: Dict[str, int] = {}
        for name in self.flex_card_names:
            va = parent_a.flex_counts.get(name, 0)
            vb = parent_b.flex_counts.get(name, 0)
            if va == vb:
                child_flex[name] = va
            elif use_blend:
                avg = (va + vb) / 2.0
                base = int(avg)
                child_flex[name] = base + (1 if rng.random() < (avg - base) else 0)
            else:
                child_flex[name] = va if rng.random() < 0.5 else vb
        ot = parent_a.overtrigger if rng.random() < 0.5 else parent_b.overtrigger
        reg = parent_a.regalis_piece if rng.random() < 0.5 else parent_b.regalis_piece
        child = FlexChromosome(
            spec=self,
            flex_counts=child_flex,
            overtrigger=ot,
            regalis_piece=reg,
            origin_label=origin_label,
        )
        return self.repair_chromosome(child, rng, max_copy_overrides=max_copy_overrides)

    def mutate(
        self,
        chrom: FlexChromosome,
        rng: random.Random,
        mutation_rate: float = 0.30,
        origin_label: str = "mut",
        max_copy_overrides: Optional[Dict[str, int]] = None,
    ) -> FlexChromosome:
        mut = chrom.copy(origin_label=origin_label)
        num_swaps = 1 + (1 if rng.random() < mutation_rate else 0) + (
            1 if rng.random() < (mutation_rate * 0.5) else 0
        )
        for _ in range(num_swaps):
            dec_cands = [
                n for n in self.flex_card_names
                if mut.flex_counts[n] > self.flex_spec_map[n].min_copies
            ]
            inc_cands = [
                n for n in self.flex_card_names
                if mut.flex_counts[n] < self._eff_max(n, max_copy_overrides)
            ]
            if not dec_cands or not inc_cands:
                break
            dec_pick = rng.choice(dec_cands)
            inc_filtered = [c for c in inc_cands if c != dec_pick]
            if not inc_filtered:
                break
            inc_pick = self._weighted_choice(inc_filtered, rng, inverse=False)
            mut.flex_counts[dec_pick] -= 1
            mut.flex_counts[inc_pick] += 1

        if len(self.overtrigger_choices) > 1 and rng.random() < (mutation_rate * 0.35):
            others = [ot for ot in self.overtrigger_choices if ot != mut.overtrigger]
            if others:
                mut.overtrigger = rng.choice(others)

        if len(self.regalis_choices) > 1 and rng.random() < (mutation_rate * 0.25):
            others = [r for r in self.regalis_choices if r != mut.regalis_piece]
            if others:
                mut.regalis_piece = rng.choice(others)

        return self.repair_chromosome(mut, rng, max_copy_overrides=max_copy_overrides)

    def distance(self, a: FlexChromosome, b: FlexChromosome) -> int:
        dist = sum(
            abs(a.flex_counts.get(n, 0) - b.flex_counts.get(n, 0))
            for n in self.flex_card_names
        )
        if a.overtrigger != b.overtrigger:
            dist += 2
        if a.regalis_piece != b.regalis_piece:
            dist += 2
        return dist

    def population_diversity(self, population: Sequence[FlexChromosome]) -> float:
        n = len(population)
        if n < 2:
            return 0.0
        total = 0
        pairs = 0
        for i in range(n):
            for j in range(i + 1, n):
                total += self.distance(population[i], population[j])
                pairs += 1
        return total / pairs if pairs > 0 else 0.0

    def initialize_population(
        self,
        pop_size: int,
        seeds: Sequence[FlexChromosome],
        rng: random.Random,
        max_copy_overrides: Optional[Dict[str, int]] = None,
        max_seed_ratio: float = 0.40,
        min_seed_distance: int = 4,
    ) -> List[FlexChromosome]:
        pop: List[FlexChromosome] = []
        seen = set()
        max_seeds = max(1, int(round(pop_size * max_seed_ratio))) if seeds and max_seed_ratio > 0 else 0

        for sd in seeds:
            if len(pop) >= max_seeds:
                break
            rep = self.repair_chromosome(sd, rng, max_copy_overrides=max_copy_overrides)
            sig = rep.signature()
            if sig in seen:
                continue
            if pop and min(self.distance(rep, p) for p in pop) < min_seed_distance:
                continue
            seen.add(sig)
            pop.append(rep)

        attempts = 0
        while len(pop) < pop_size and attempts < pop_size * 25:
            attempts += 1
            cand = self.random_chromosome(
                rng,
                origin_label=f"init_{len(pop)+1}",
                max_copy_overrides=max_copy_overrides,
                uniform_explore=(attempts % 2 == 0),
            )
            sig = cand.signature()
            if sig not in seen and (
                attempts > pop_size * 10
                or all(self.distance(cand, p) >= 4 for p in pop)
            ):
                seen.add(sig)
                pop.append(cand)

        while len(pop) < pop_size:
            pop.append(
                self.random_chromosome(
                    rng,
                    origin_label=f"init_pad_{len(pop)+1}",
                    max_copy_overrides=max_copy_overrides,
                    uniform_explore=True,
                )
            )
        return pop

    def validate_legality(
        self,
        chrom: FlexChromosome,
        max_copy_overrides: Optional[Dict[str, int]] = None,
    ) -> Tuple[bool, List[str]]:
        errors: List[str] = []
        md = chrom.to_main_deck()
        total_main = sum(md.values())
        if total_main != 50:
            errors.append(f"Main deck total is {total_main}, expected 50.")
        if self.overtrigger_choices and chrom.overtrigger not in self.overtrigger_choices:
            errors.append(f"Invalid OverTrigger: {chrom.overtrigger}")
        if chrom.regalis_piece not in self.regalis_choices:
            errors.append(f"Invalid Regalis Piece: {chrom.regalis_piece}")

        for gs in self.flex_genes:
            cnt = chrom.flex_counts.get(gs.card_name, 0)
            hi = self._eff_max(gs.card_name, max_copy_overrides)
            if cnt < gs.min_copies or cnt > hi:
                errors.append(f"{gs.card_name} count {cnt} outside [{gs.min_copies}, {hi}].")
            if cnt + gs.ride_deck_copies > 4:
                errors.append(
                    f"{gs.card_name} exceeds 4 copies including ride deck ({cnt} + {gs.ride_deck_copies})."
                )
        return (len(errors) == 0), errors

    def to_profile_dict(
        self,
        chrom: FlexChromosome,
        name: str,
        deck_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        return chrom.to_profile_dict(name=name, deck_id=deck_id)
