"""
Altmile Genetic Algorithm - Evolutionary Operators & Deterministic Repair
=========================================================================
Implements constraint-preserving initialization, crossover, mutation, tournament
selection, and repair operators for Altmile 50-card chromosomes.
"""

import random
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ga.chromosome import AltmileChromosome, chromosome_distance
from ga.gene_space import (
    FLEX_CARD_NAMES,
    FLEX_GENE_SPECS,
    FLEX_SPEC_MAP,
    OVERTRIGGER_CHOICES,
    REGALIS_PIECE_CHOICES,
)


G1_BOOSTER_CARDS: Tuple[str, ...] = tuple(
    s.card_name for s in FLEX_GENE_SPECS if s.grade == 1
)
G2_UNIT_CARDS: Tuple[str, ...] = tuple(
    s.card_name
    for s in FLEX_GENE_SPECS
    if s.grade == 2 and s.role != "blitz_shield"
)


def _weighted_choice(candidates: List[str], rng: random.Random, inverse: bool = False) -> str:
    """Selects a card name from candidates weighted by GeneSpec.prior_weight."""
    weights: List[float] = []
    for name in candidates:
        w = float(FLEX_SPEC_MAP[name].prior_weight)
        weights.append((1.0 / max(w, 0.5)) if inverse else w)
    total_w = sum(weights)
    r = rng.random() * total_w
    acc = 0.0
    for name, w in zip(candidates, weights):
        acc += w
        if r <= acc:
            return name
    return candidates[-1]


def _eff_max(card_name: str, max_copy_overrides: Optional[Dict[str, int]] = None) -> int:
    """Returns effective max copies for `card_name` after applying optional stock caps."""
    spec = FLEX_SPEC_MAP[card_name]
    if max_copy_overrides and card_name in max_copy_overrides:
        return max(spec.min_copies, min(spec.max_copies, int(max_copy_overrides[card_name])))
    return spec.max_copies


def repair_chromosome(
    chrom: AltmileChromosome,
    rng: random.Random,
    max_copy_overrides: Optional[Dict[str, int]] = None,
) -> AltmileChromosome:
    """
    Repairs any chromosome so that:
    1. Every gene is within [min_copies, eff_max_copies].
    2. OverTrigger and Regalis Piece are valid choices.
    3. Minimum Grade 1 booster density (>= 6) and Grade 2 unit density (>= 6 in flex,
       which is >= 10 total with 4x Twin Sword) are maintained.
    4. Total flex count equals `chrom.target_flex_sum` (exact 50-card main deck).
    """
    repaired = chrom.copy()

    if repaired.overtrigger not in OVERTRIGGER_CHOICES:
        repaired.overtrigger = "G0 OverTrigger: Valnaat"
    if repaired.regalis_piece not in REGALIS_PIECE_CHOICES:
        repaired.regalis_piece = "G2 Protection Twincast (Regalis Piece)"

    # Step 1: Clamp each flex gene to [min_copies, effective max_copies]
    for spec in FLEX_GENE_SPECS:
        val = int(repaired.flex_counts.get(spec.card_name, 0))
        hi = _eff_max(spec.card_name, max_copy_overrides)
        repaired.flex_counts[spec.card_name] = max(spec.min_copies, min(hi, val))

    # Step 2: Enforce minimum Grade 1 booster floor (>= 6 copies)
    g1_sum = sum(repaired.flex_counts[c] for c in G1_BOOSTER_CARDS)
    while g1_sum < 6:
        addable = [
            c for c in G1_BOOSTER_CARDS if repaired.flex_counts[c] < _eff_max(c, max_copy_overrides)
        ]
        if not addable:
            break
        pick = _weighted_choice(addable, rng)
        repaired.flex_counts[pick] += 1
        g1_sum += 1

    # Step 3: Enforce minimum Grade 2 unit floor in flex (>= 6 copies -> >= 10 with Twin Sword)
    g2_sum = sum(repaired.flex_counts[c] for c in G2_UNIT_CARDS)
    while g2_sum < 6:
        addable = [
            c for c in G2_UNIT_CARDS if repaired.flex_counts[c] < _eff_max(c, max_copy_overrides)
        ]
        if not addable:
            break
        pick = _weighted_choice(addable, rng)
        repaired.flex_counts[pick] += 1
        g2_sum += 1

    # Step 4: Balance total flex sum to target_flex_sum (25 with Regalis, 26 without)
    target = repaired.target_flex_sum
    current = sum(repaired.flex_counts.values())

    guard_iter = 0
    while current < target and guard_iter < 100:
        guard_iter += 1
        addable = [
            name
            for name in FLEX_CARD_NAMES
            if repaired.flex_counts[name] < _eff_max(name, max_copy_overrides)
        ]
        if not addable:
            break
        pick = _weighted_choice(addable, rng, inverse=False)
        repaired.flex_counts[pick] += 1
        current += 1

    guard_iter = 0
    while current > target and guard_iter < 100:
        guard_iter += 1
        cur_g1 = sum(repaired.flex_counts[c] for c in G1_BOOSTER_CARDS)
        cur_g2 = sum(repaired.flex_counts[c] for c in G2_UNIT_CARDS)

        removable: List[str] = []
        for name in FLEX_CARD_NAMES:
            spec = FLEX_SPEC_MAP[name]
            if repaired.flex_counts[name] <= spec.min_copies:
                continue
            if name in G1_BOOSTER_CARDS and cur_g1 <= 6:
                continue
            if name in G2_UNIT_CARDS and cur_g2 <= 6:
                continue
            removable.append(name)

        if not removable:
            # Fallback if floors block reduction
            removable = [
                name
                for name in FLEX_CARD_NAMES
                if repaired.flex_counts[name] > FLEX_SPEC_MAP[name].min_copies
            ]
        if not removable:
            break

        pick = _weighted_choice(removable, rng, inverse=True)
        repaired.flex_counts[pick] -= 1
        current -= 1

    return repaired


_UNSET = object()

TECH_SPOTLIGHT_CARDS: Tuple[str, ...] = (
    "G1 Inflame Lion",
    "G1 Brilliant Dragon, Bradiark",
    "G2 Knight of Divine White, Yscudyyd (Ace)",
    "G2 Exalted Dragon",
    "G2 Magic of Alteration, Turnarr",
    "G2 Forefront Oriflamme (Sworn Battle Flag)",
    "G1 Cerrgaon",
    "G1 Lake Maiden, Lien (Aichi)",
    "G1 Knight of Reform, Pir",
)


def random_chromosome(
    rng: random.Random,
    origin_label: str = "random",
    max_copy_overrides: Optional[Dict[str, int]] = None,
    uniform_explore: bool = False,
    forced_ot: Optional[str] = None,
    forced_regalis: Any = _UNSET,
    spotlight_card: Optional[str] = None,
) -> AltmileChromosome:
    """
    Generates a random, valid 50-card AltmileChromosome.
    When `uniform_explore=True`, samples OverTrigger, Regalis Piece, and flex cards
    uniformly (flat priors) to maximize structural diversity and prevent prior bias.
    """
    if forced_ot is not None and forced_ot in OVERTRIGGER_CHOICES:
        ot = forced_ot
    elif uniform_explore:
        ot = rng.choice(OVERTRIGGER_CHOICES)
    else:
        ot_roll = rng.random()
        if ot_roll < 0.40:
            ot = "G0 OverTrigger: Valnaat"
        elif ot_roll < 0.70:
            ot = "G0 OverTrigger: Idosfaro"
        else:
            ot = "G0 OverTrigger: Meridzanblia"

    if forced_regalis is not _UNSET and forced_regalis in REGALIS_PIECE_CHOICES:
        regalis = forced_regalis
    elif uniform_explore:
        regalis = rng.choice(REGALIS_PIECE_CHOICES)
    else:
        reg_roll = rng.random()
        if reg_roll < 0.48:
            regalis = "G2 Protection Twincast (Regalis Piece)"
        elif reg_roll < 0.70:
            regalis = "G3 Primordial Heartblaze (Regalis Piece)"
        elif reg_roll < 0.88:
            regalis = "G3 Fire Regalis (Piece)"
        else:
            regalis = None

    flex: Dict[str, int] = {spec.card_name: spec.min_copies for spec in FLEX_GENE_SPECS}
    for spec in FLEX_GENE_SPECS:
        prob = 0.55 if uniform_explore else (0.25 * spec.prior_weight)
        if rng.random() < prob:
            hi = _eff_max(spec.card_name, max_copy_overrides)
            flex[spec.card_name] = rng.randint(spec.min_copies, hi)

    if spotlight_card and spotlight_card in FLEX_SPEC_MAP:
        spec = FLEX_SPEC_MAP[spotlight_card]
        hi = _eff_max(spotlight_card, max_copy_overrides)
        if hi >= 1:
            flex[spotlight_card] = rng.randint(max(1, spec.min_copies), min(hi, 3))

    chrom = AltmileChromosome(
        flex_counts=flex,
        overtrigger=ot,
        regalis_piece=regalis,
        origin_label=origin_label,
    )
    return repair_chromosome(chrom, rng, max_copy_overrides=max_copy_overrides)


def crossover(
    parent_a: AltmileChromosome,
    parent_b: AltmileChromosome,
    rng: random.Random,
    origin_label: str = "crossover",
    max_copy_overrides: Optional[Dict[str, int]] = None,
) -> AltmileChromosome:
    """
    Combines two parent chromosomes via blend/uniform gene inheritance and repairs
    the offspring to exact 50-card legality.
    """
    child_flex: Dict[str, int] = {}
    use_blend = rng.random() < 0.5

    for name in FLEX_CARD_NAMES:
        va = parent_a.flex_counts.get(name, 0)
        vb = parent_b.flex_counts.get(name, 0)
        if va == vb:
            child_flex[name] = va
        elif use_blend:
            avg = (va + vb) / 2.0
            base = int(avg)
            frac = avg - base
            child_flex[name] = base + (1 if rng.random() < frac else 0)
        else:
            child_flex[name] = va if rng.random() < 0.5 else vb

    ot = parent_a.overtrigger if rng.random() < 0.5 else parent_b.overtrigger
    regalis = parent_a.regalis_piece if rng.random() < 0.5 else parent_b.regalis_piece

    child = AltmileChromosome(
        flex_counts=child_flex,
        overtrigger=ot,
        regalis_piece=regalis,
        origin_label=origin_label,
    )
    return repair_chromosome(child, rng, max_copy_overrides=max_copy_overrides)


def mutate(
    chrom: AltmileChromosome,
    rng: random.Random,
    mutation_rate: float = 0.30,
    origin_label: str = "mutated",
    max_copy_overrides: Optional[Dict[str, int]] = None,
) -> AltmileChromosome:
    """
    Applies copy-swap mutations (+1/-1 between flex cards) and occasional categorical
    gene toggles (OverTrigger / Regalis Piece), followed by deterministic repair.
    """
    mut = chrom.copy(origin_label=origin_label)

    # Number of copy swaps (1 to 3 swaps depending on mutation_rate)
    num_swaps = 1
    if rng.random() < mutation_rate:
        num_swaps += 1
    if rng.random() < (mutation_rate * 0.5):
        num_swaps += 1

    for _ in range(num_swaps):
        # Pick a card to decrement and a different card to increment
        dec_cands = [
            name
            for name in FLEX_CARD_NAMES
            if mut.flex_counts[name] > FLEX_SPEC_MAP[name].min_copies
        ]
        inc_cands = [
            name
            for name in FLEX_CARD_NAMES
            if mut.flex_counts[name] < _eff_max(name, max_copy_overrides)
        ]
        if not dec_cands or not inc_cands:
            break
        dec_pick = rng.choice(dec_cands)
        inc_filtered = [c for c in inc_cands if c != dec_pick]
        if not inc_filtered:
            break
        inc_pick = _weighted_choice(inc_filtered, rng, inverse=False)
        mut.flex_counts[dec_pick] -= 1
        mut.flex_counts[inc_pick] += 1

    # Small chance to mutate OverTrigger
    if rng.random() < (mutation_rate * 0.35):
        other_ots = [ot for ot in OVERTRIGGER_CHOICES if ot != mut.overtrigger]
        if other_ots:
            mut.overtrigger = rng.choice(other_ots)

    # Small chance to mutate Regalis Piece
    if rng.random() < (mutation_rate * 0.25):
        other_regs = [r for r in REGALIS_PIECE_CHOICES if r != mut.regalis_piece]
        if other_regs:
            mut.regalis_piece = rng.choice(other_regs)

    return repair_chromosome(mut, rng, max_copy_overrides=max_copy_overrides)


def tournament_select(
    scored_population: Sequence[Tuple[AltmileChromosome, float]],
    rng: random.Random,
    k: int = 3,
) -> AltmileChromosome:
    """Selects the highest-fitness individual from a random tournament of size k."""
    pool_size = len(scored_population)
    k_eff = min(k, pool_size)
    contenders = rng.sample(list(scored_population), k_eff)
    contenders.sort(key=lambda item: item[1], reverse=True)
    return contenders[0][0]


def select_diverse_seeds(
    seeds: Sequence[AltmileChromosome],
    max_count: int,
    min_distance: int = 4,
) -> List[AltmileChromosome]:
    """
    Deterministic greedy farthest-point (max-min L1) seed selection.
    Prevents near-clone historical GA champions in `altmile.json` from dominating
    Generation 0 and collapsing population diversity.
    """
    if max_count <= 0 or not seeds:
        return []
    # Deduplicate by signature preserving order
    unique: List[AltmileChromosome] = []
    seen = set()
    for s in seeds:
        sig = s.signature()
        if sig not in seen:
            seen.add(sig)
            unique.append(s)

    if len(unique) <= 1:
        return unique[:max_count]

    # Start with the most recent seed (typically latest champion or newly added sample)
    # and greedily maximize minimum L1 distance to already-selected seeds.
    selected: List[AltmileChromosome] = [unique[-1]]
    remaining: List[AltmileChromosome] = list(unique[:-1])

    while len(selected) < max_count and remaining:
        best_idx = -1
        best_min_dist = -1
        for idx, cand in enumerate(remaining):
            d_min = min(chromosome_distance(cand, s) for s in selected)
            if d_min > best_min_dist:
                best_min_dist = d_min
                best_idx = idx
        if best_idx < 0 or best_min_dist < min_distance:
            break
        selected.append(remaining.pop(best_idx))

    return selected


def initialize_population(
    pop_size: int,
    seeds: Sequence[AltmileChromosome],
    rng: random.Random,
    max_copy_overrides: Optional[Dict[str, int]] = None,
    max_seed_ratio: float = 0.40,
    min_seed_distance: int = 4,
) -> List[AltmileChromosome]:
    """
    Constructs a heterogeneous Generation 0 population:
    1. Selects a structurally diverse subset of warm-start seeds (capped at `max_seed_ratio`
       via farthest-point L1 selection with `min_seed_distance`) so near-clone seeds
       cannot flood the initial gene pool.
    2. Fills ~1/3 of remaining slots with mutated neighbors of those diverse seeds.
    3. Fills ~1/3 of remaining slots with stratified archetype explorers covering all
       (OverTrigger, Regalis Piece) combinations and spotlighting tech cards uniformly.
    4. Fills the rest with fresh uniform/weighted random chromosomes enforcing spacing.
    """
    population: List[AltmileChromosome] = []
    seen_sigs = set()

    repaired_seeds: List[AltmileChromosome] = []
    for seed_chrom in seeds:
        rep = repair_chromosome(seed_chrom, rng, max_copy_overrides=max_copy_overrides)
        repaired_seeds.append(rep)

    seed_cap = max(1, min(pop_size, int(round(pop_size * max_seed_ratio)))) if repaired_seeds else 0
    chosen_seeds = select_diverse_seeds(repaired_seeds, max_count=seed_cap, min_distance=min_seed_distance)

    for s in chosen_seeds:
        sig = s.signature()
        if sig not in seen_sigs and len(population) < pop_size:
            seen_sigs.add(sig)
            population.append(s)

    remaining = max(0, pop_size - len(population))
    neighbor_quota = remaining // 3 if chosen_seeds else 0
    stratified_quota = remaining // 3

    # 2. Mutated neighbors around diverse seeds
    target_after_neighbors = len(population) + neighbor_quota
    attempts = 0
    while len(population) < target_after_neighbors and attempts < 250:
        attempts += 1
        base = rng.choice(chosen_seeds)
        cand = mutate(
            base,
            rng,
            mutation_rate=0.50,
            origin_label=f"neighbor({base.origin_label})",
            max_copy_overrides=max_copy_overrides,
        )
        sig = cand.signature()
        if sig not in seen_sigs and all(chromosome_distance(cand, p) >= 2 for p in population):
            seen_sigs.add(sig)
            population.append(cand)

    # 3. Stratified archetype explorers: cycle (OT, Regalis) & spotlight tech cards uniformly
    combos = [(ot, reg) for ot in OVERTRIGGER_CHOICES for reg in REGALIS_PIECE_CHOICES]
    rng.shuffle(combos)
    techs = list(TECH_SPOTLIGHT_CARDS)
    rng.shuffle(techs)

    target_after_strat = min(pop_size, len(population) + stratified_quota)
    strat_idx = 0
    attempts = 0
    while len(population) < target_after_strat and attempts < 300:
        attempts += 1
        ot, reg = combos[strat_idx % len(combos)]
        tech = techs[strat_idx % len(techs)]
        strat_idx += 1
        cand = random_chromosome(
            rng,
            origin_label=f"strat_explore",
            max_copy_overrides=max_copy_overrides,
            uniform_explore=True,
            forced_ot=ot,
            forced_regalis=reg,
            spotlight_card=tech,
        )
        sig = cand.signature()
        min_d = 4 if attempts < 180 else 2
        if sig not in seen_sigs and all(chromosome_distance(cand, p) >= min_d for p in population):
            seen_sigs.add(sig)
            population.append(cand)

    # 4. Fresh random chromosomes (mix of uniform_explore and prior-weighted)
    attempts = 0
    while len(population) < pop_size and attempts < 600:
        attempts += 1
        use_uniform = (attempts % 2 == 0)
        cand = random_chromosome(
            rng,
            origin_label="uniform_init" if use_uniform else "random_init",
            max_copy_overrides=max_copy_overrides,
            uniform_explore=use_uniform,
        )
        sig = cand.signature()
        min_d = 4 if attempts < 250 else (2 if attempts < 450 else 0)
        if sig not in seen_sigs and (min_d == 0 or all(chromosome_distance(cand, p) >= min_d for p in population)):
            seen_sigs.add(sig)
            population.append(cand)
        elif attempts > 500:
            seen_sigs.add(sig)
            population.append(cand)

    return population
