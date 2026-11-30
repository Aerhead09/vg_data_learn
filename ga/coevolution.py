"""
Joint Deck + Policy Parameter (Theta) Co-Evolution Wrapper (Phase 2)
====================================================================
Wraps ANY `BaseDeckSpec` (`altmile`, `liael_draconis`, `FlexDeckSpec`, etc.) so
`GenericGAOptimizer` simultaneously evolves 50-card deck composition AND the
16-dimensional `PolicyParams` (theta) vector inside one unified evolutionary loop.

Zero changes required to `core/`, `heuristics/`, or `TwoStageGAEvaluator`:
`CoEvolvedChromosome.to_profile_dict()` injects `"policy_params"` directly into
the candidate profile dict consumed by `PlayerState` across worker processes.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ga.base import BaseDeckSpec
from heuristics.policy_params import DEFAULT_POLICY_PARAMS, PARAM_SPECS, PolicyParams


@dataclass
class CoEvolvedChromosome:
    """Joint genome pairing a 50-card deck chromosome with a `PolicyParams` vector."""

    deck_chrom: Any
    policy_params: PolicyParams = DEFAULT_POLICY_PARAMS
    origin_label: str = "coev"

    def to_main_deck(self) -> Dict[str, int]:
        return self.deck_chrom.to_main_deck()

    def to_profile_dict(self, name: str = "GA Co-Evolved Candidate", deck_id: Optional[str] = None) -> Dict[str, Any]:
        if hasattr(self.deck_chrom, "to_profile_dict"):
            try:
                prof = dict(self.deck_chrom.to_profile_dict(name=name, deck_id=deck_id)) if deck_id is not None else dict(self.deck_chrom.to_profile_dict(name=name))
            except TypeError:
                prof = dict(self.deck_chrom.to_profile_dict(name=name))
        else:
            prof = dict(self.deck_chrom.to_deck_profile(name=name))
        prof["policy_params"] = self.policy_params.to_dict()
        return prof

    def to_deck_profile(self, name: str = "GA Co-Evolved Candidate", deck_id: Optional[str] = None) -> Dict[str, Any]:
        return self.to_profile_dict(name=name, deck_id=deck_id)

    def signature(self) -> Tuple[Any, Tuple[float, ...]]:
        theta_key = tuple(round(v, 3) for v in self.policy_params.to_vector())
        return (self.deck_chrom.signature(), theta_key)

    def copy(self, origin_label: Optional[str] = None) -> "CoEvolvedChromosome":
        lbl = origin_label if origin_label is not None else self.origin_label
        return CoEvolvedChromosome(
            deck_chrom=self.deck_chrom.copy(origin_label=lbl),
            policy_params=self.policy_params,
            origin_label=lbl,
        )

    def short_summary(self) -> str:
        aggr = self.policy_params.guard_aggression
        pg_c = self.policy_params.pg_paid_cost
        return f"{self.deck_chrom.short_summary()} | th(aggr={aggr:.2f},pg={pg_c:.2f})"


def _mutate_theta(
    params: PolicyParams,
    rng: random.Random,
    sigma: float = 0.12,
    per_gene_prob: float = 0.35,
) -> PolicyParams:
    norm = list(params.to_normalized_vector())
    mutated = False
    for i in range(len(norm)):
        if rng.random() < per_gene_prob:
            norm[i] = max(0.0, min(1.0, norm[i] + rng.gauss(0.0, sigma)))
            mutated = True
    if not mutated and norm:
        idx = rng.randrange(len(norm))
        norm[idx] = max(0.0, min(1.0, norm[idx] + rng.gauss(0.0, sigma)))
    return PolicyParams.from_normalized_vector(norm)


def _crossover_theta(
    pa: PolicyParams,
    pb: PolicyParams,
    rng: random.Random,
    alpha: float = 0.25,
) -> PolicyParams:
    va = pa.to_normalized_vector()
    vb = pb.to_normalized_vector()
    out: List[float] = []
    for a, b in zip(va, vb):
        lo = min(a, b)
        hi = max(a, b)
        span = hi - lo
        val = rng.uniform(lo - alpha * span, hi + alpha * span)
        out.append(max(0.0, min(1.0, val)))
    return PolicyParams.from_normalized_vector(out)


class CoEvolvedDeckSpec(BaseDeckSpec):
    """
    Transparent decorator around any `BaseDeckSpec` enabling joint co-evolution
    of 50-card deck composition and universal `PolicyParams` (theta).
    """

    def __init__(
        self,
        base_spec: BaseDeckSpec,
        theta_sigma: float = 0.12,
        theta_mutation_prob: float = 0.60,
        initial_params: PolicyParams = DEFAULT_POLICY_PARAMS,
    ):
        self.base_spec = base_spec
        self.theta_sigma = max(0.02, min(0.45, float(theta_sigma)))
        self.theta_mutation_prob = max(0.05, min(1.0, float(theta_mutation_prob)))
        self.initial_params = initial_params

        # Mirror metadata attributes from base_spec
        self.name = base_spec.name
        self.display_name = f"{base_spec.display_name} (Co-Evolved)"
        self.archetype = base_spec.archetype
        self.candidate_profile_key = base_spec.candidate_profile_key
        self.default_profile_key = base_spec.default_profile_key
        self.default_history_filename = base_spec.default_history_filename
        self.default_opponents = base_spec.default_opponents
        self.full_meta_opponents = base_spec.full_meta_opponents
        self.default_stage1_matches = base_spec.default_stage1_matches
        self.default_stage2_matches = base_spec.default_stage2_matches
        self.default_patience = base_spec.default_patience
        self.default_max_seed_ratio = base_spec.default_max_seed_ratio
        self.default_immigrant_rate = base_spec.default_immigrant_rate
        self.default_rotate_seeds = base_spec.default_rotate_seeds
        self.seed_rotation_step = base_spec.seed_rotation_step
        self.sync_metadata_on_save = base_spec.sync_metadata_on_save

    @property
    def flex_card_names(self) -> Tuple[str, ...]:
        return self.base_spec.flex_card_names

    def load_warm_start_seeds(
        self, max_copy_overrides: Optional[Dict[str, int]] = None
    ) -> List[CoEvolvedChromosome]:
        raw_seeds = self.base_spec.load_warm_start_seeds(max_copy_overrides=max_copy_overrides)
        return [
            CoEvolvedChromosome(
                deck_chrom=s,
                policy_params=self.initial_params,
                origin_label=getattr(s, "origin_label", "seed"),
            )
            for s in raw_seeds
        ]

    def random_chromosome(
        self,
        rng: random.Random,
        origin_label: str = "random",
        max_copy_overrides: Optional[Dict[str, int]] = None,
        uniform_explore: bool = False,
    ) -> CoEvolvedChromosome:
        deck_c = self.base_spec.random_chromosome(
            rng,
            origin_label=origin_label,
            max_copy_overrides=max_copy_overrides,
            uniform_explore=uniform_explore,
        )
        # Explore theta around default prior (or wider when uniform_explore=True)
        sigma = min(0.30, self.theta_sigma * 1.8) if uniform_explore else self.theta_sigma
        theta = _mutate_theta(self.initial_params, rng, sigma=sigma, per_gene_prob=0.50)
        return CoEvolvedChromosome(deck_chrom=deck_c, policy_params=theta, origin_label=origin_label)

    def initialize_population(
        self,
        pop_size: int,
        seeds: Sequence[CoEvolvedChromosome],
        rng: random.Random,
        max_copy_overrides: Optional[Dict[str, int]] = None,
        max_seed_ratio: float = 0.40,
        min_seed_distance: int = 4,
    ) -> List[CoEvolvedChromosome]:
        deck_seeds = [s.deck_chrom if isinstance(s, CoEvolvedChromosome) else s for s in seeds]
        deck_pop = self.base_spec.initialize_population(
            pop_size=pop_size,
            seeds=deck_seeds,
            rng=rng,
            max_copy_overrides=max_copy_overrides,
            max_seed_ratio=max_seed_ratio,
            min_seed_distance=min_seed_distance,
        )
        out: List[CoEvolvedChromosome] = []
        for idx, dc in enumerate(deck_pop):
            # Keep first seed at exact default theta as clean anchor; perturb others
            if idx == 0:
                theta = self.initial_params
            else:
                theta = _mutate_theta(
                    self.initial_params,
                    rng,
                    sigma=self.theta_sigma * (1.25 if idx > pop_size // 2 else 0.85),
                    per_gene_prob=0.45,
                )
            out.append(
                CoEvolvedChromosome(
                    deck_chrom=dc,
                    policy_params=theta,
                    origin_label=getattr(dc, "origin_label", f"init_{idx}"),
                )
            )
        return out

    def crossover(
        self,
        parent_a: CoEvolvedChromosome,
        parent_b: CoEvolvedChromosome,
        rng: random.Random,
        origin_label: str = "crossover",
        max_copy_overrides: Optional[Dict[str, int]] = None,
    ) -> CoEvolvedChromosome:
        deck_child = self.base_spec.crossover(
            parent_a.deck_chrom,
            parent_b.deck_chrom,
            rng,
            origin_label=origin_label,
            max_copy_overrides=max_copy_overrides,
        )
        theta_child = _crossover_theta(parent_a.policy_params, parent_b.policy_params, rng)
        return CoEvolvedChromosome(
            deck_chrom=deck_child,
            policy_params=theta_child,
            origin_label=origin_label,
        )

    def mutate(
        self,
        chrom: CoEvolvedChromosome,
        rng: random.Random,
        mutation_rate: float = 0.30,
        origin_label: str = "mutated",
        max_copy_overrides: Optional[Dict[str, int]] = None,
    ) -> CoEvolvedChromosome:
        deck_mut = self.base_spec.mutate(
            chrom.deck_chrom,
            rng,
            mutation_rate=mutation_rate,
            origin_label=origin_label,
            max_copy_overrides=max_copy_overrides,
        )
        theta = chrom.policy_params
        if rng.random() < max(mutation_rate, self.theta_mutation_prob):
            eff_sigma = self.theta_sigma * (1.35 if mutation_rate >= 0.50 else 1.0)
            theta = _mutate_theta(theta, rng, sigma=eff_sigma, per_gene_prob=0.35)
        return CoEvolvedChromosome(
            deck_chrom=deck_mut,
            policy_params=theta,
            origin_label=origin_label,
        )

    def validate_legality(
        self,
        chrom: CoEvolvedChromosome,
        max_copy_overrides: Optional[Dict[str, int]] = None,
    ) -> Tuple[bool, List[str]]:
        deck_c = chrom.deck_chrom if isinstance(chrom, CoEvolvedChromosome) else chrom
        return self.base_spec.validate_legality(deck_c, max_copy_overrides=max_copy_overrides)

    def distance(self, a: CoEvolvedChromosome, b: CoEvolvedChromosome) -> int:
        # Deck L1 distance + scaled theta L1 distance so distinct policy styles also maintain diversity
        d_deck = self.base_spec.distance(a.deck_chrom, b.deck_chrom)
        va = a.policy_params.to_normalized_vector()
        vb = b.policy_params.to_normalized_vector()
        d_theta = int(round(sum(abs(x - y) for x, y in zip(va, vb)) * 1.5))
        return d_deck + d_theta

    def population_diversity(self, population: Sequence[CoEvolvedChromosome]) -> float:
        n = len(population)
        if n < 2:
            return 0.0
        total = 0.0
        pairs = 0
        for i in range(n):
            for j in range(i + 1, n):
                total += self.distance(population[i], population[j])
                pairs += 1
        return total / pairs if pairs > 0 else 0.0

    def to_profile_dict(
        self,
        chrom: CoEvolvedChromosome,
        name: str,
        deck_id: str = "GA_COEV",
    ) -> Dict[str, Any]:
        prof = dict(self.base_spec.to_profile_dict(chrom.deck_chrom, name=name, deck_id=deck_id))
        prof["policy_params"] = chrom.policy_params.to_dict()
        return prof

    def format_champion_label(self, mean_wr: float, min_wr: float) -> str:
        return f"{self.base_spec.format_champion_label(mean_wr, min_wr)} [CoEv]"
