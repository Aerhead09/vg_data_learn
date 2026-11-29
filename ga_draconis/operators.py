"""
Liael=Draconis Genetic Algorithm - Repair, Initialization, Crossover & Mutation
=============================================================================
Guarantees 100% CR 4.59 legality after every crossover and mutation while
exploring triggers, sentinels, OverTriggers, Regalis Pieces, and all 14 flex cards.
"""

import random
from typing import List, Optional, Sequence, Tuple

from ga_draconis.chromosome import DraconisChromosome, chromosome_distance
from ga_draconis.gene_space import (
    FLEX_CARD_NAMES,
    FLEX_SPEC_MAP,
    OVERTRIGGER_CHOICES,
    REGALIS_PIECE_CHOICES,
)


def _weighted_flex_choice(names: Sequence[str], rng: random.Random, inverse: bool = False) -> str:
    weights = [
        (1.0 / max(1, FLEX_SPEC_MAP[n].prior_weight)) if inverse else float(max(1, FLEX_SPEC_MAP[n].prior_weight))
        for n in names
    ]
    return rng.choices(list(names), weights=weights, k=1)[0]


def repair_chromosome(chrom: DraconisChromosome, rng: random.Random) -> DraconisChromosome:
    """Repairs any DraconisChromosome into a 100% CR 4.59-legal 50-card Main Deck."""
    c = chrom.copy()
    if c.overtrigger not in OVERTRIGGER_CHOICES:
        c.overtrigger = rng.choice(OVERTRIGGER_CHOICES)
    if c.regalis_piece not in REGALIS_PIECE_CHOICES:
        c.regalis_piece = rng.choice(REGALIS_PIECE_CHOICES)

    # 1. Clamp Heal & Sentinels (CR: max 4 Sentinels total, Elementaria <= 1)
    c.invig_heal = max(0, min(4, int(c.invig_heal)))
    c.elementaria = 1 if int(c.elementaria) >= 1 else 0
    c.pg_unit = max(0, min(4, int(c.pg_unit)))
    if c.elementaria + c.pg_unit > 4:
        c.pg_unit = 4 - c.elementaria

    # 2. Repair 11 non-heal, non-OT triggers with Crit <= 8 and each card in [0..4]
    c.crit_blade = max(0, min(4, int(c.crit_blade)))
    c.crit_epona = max(0, min(4, int(c.crit_epona)))
    c.front_alpacc = max(0, min(4, int(c.front_alpacc)))
    c.draw_idylon = max(0, min(4, int(c.draw_idylon)))
    c.front_shargaon = max(0, min(4, int(c.front_shargaon)))

    # Enforce Crit <= 8 (already <= 8 since each <= 4, guard explicitly anyway)
    while c.crit_blade + c.crit_epona > 8:
        if c.crit_epona > 0:
            c.crit_epona -= 1
        else:
            c.crit_blade -= 1

    trg_fields = ["crit_blade", "crit_epona", "front_alpacc", "draw_idylon", "front_shargaon"]
    for _ in range(40):
        tot = sum(getattr(c, f) for f in trg_fields)
        if tot == 11:
            break
        if tot < 11:
            addable = [
                f for f in trg_fields
                if getattr(c, f) < 4
                and not (f in ("crit_blade", "crit_epona") and (c.crit_blade + c.crit_epona) >= 8)
            ]
            if not addable:
                break
            pick = rng.choice(addable)
            setattr(c, pick, getattr(c, pick) + 1)
        else:
            removable = [f for f in trg_fields if getattr(c, f) > 0]
            if not removable:
                break
            pick = rng.choice(removable)
            setattr(c, pick, getattr(c, pick) - 1)

    # 3. Clamp flex card counts to [min_copies..max_copies]
    for name in FLEX_CARD_NAMES:
        spec = FLEX_SPEC_MAP[name]
        c.flex_counts[name] = max(spec.min_copies, min(spec.max_copies, int(c.flex_counts.get(name, 0))))

    # 4. Balance flex counts to exact target_flex_sum (so Main Deck == 50)
    target = c.target_flex_sum
    cur = sum(c.flex_counts.values())
    for _ in range(120):
        if cur == target:
            break
        if cur < target:
            addable = [n for n in FLEX_CARD_NAMES if c.flex_counts[n] < FLEX_SPEC_MAP[n].max_copies]
            if not addable:
                break
            pick = _weighted_flex_choice(addable, rng, inverse=False)
            c.flex_counts[pick] += 1
            cur += 1
        else:
            removable = [n for n in FLEX_CARD_NAMES if c.flex_counts[n] > FLEX_SPEC_MAP[n].min_copies]
            if not removable:
                break
            pick = _weighted_flex_choice(removable, rng, inverse=True)
            c.flex_counts[pick] -= 1
            cur -= 1

    return c


def random_chromosome(
    rng: random.Random,
    origin_label: str = "random",
    uniform_explore: bool = False,
) -> DraconisChromosome:
    """Samples a diverse, CR-legal DraconisChromosome across the full gene space."""
    ot = rng.choice(OVERTRIGGER_CHOICES)
    reg = rng.choice(REGALIS_PIECE_CHOICES)
    invig = rng.randint(0, 4)

    # Sample trigger split freely (Crit 4..8, rest Front/Draw)
    crit_tot = rng.randint(4, 8) if not uniform_explore else rng.randint(0, 8)
    c_blade = rng.randint(max(0, crit_tot - 4), min(4, crit_tot))
    c_epona = crit_tot - c_blade
    rem_t = 11 - crit_tot
    f_alp = rng.randint(0, min(4, rem_t))
    rem_t -= f_alp
    d_idy = rng.randint(0, min(4, rem_t))
    rem_t -= d_idy
    f_sha = min(4, rem_t)

    # Sample sentinels (mostly 3-4, occasionally 2 for open exploration)
    sent_tot = rng.choices([2, 3, 4], weights=[1, 4, 6], k=1)[0] if not uniform_explore else rng.randint(0, 4)
    elem = rng.randint(0, min(1, sent_tot))
    pg = sent_tot - elem

    flex = {}
    for name in FLEX_CARD_NAMES:
        spec = FLEX_SPEC_MAP[name]
        if uniform_explore:
            flex[name] = rng.randint(spec.min_copies, spec.max_copies)
        else:
            # Slightly bias core pieces toward healthy ranges while keeping full 0..4 exploration
            hi = spec.max_copies
            lo = spec.min_copies
            flex[name] = rng.randint(lo, hi)

    raw = DraconisChromosome(
        overtrigger=ot,
        regalis_piece=reg,
        invig_heal=invig,
        crit_blade=c_blade,
        crit_epona=c_epona,
        front_alpacc=f_alp,
        draw_idylon=d_idy,
        front_shargaon=f_sha,
        elementaria=elem,
        pg_unit=pg,
        flex_counts=flex,
        origin_label=origin_label,
    )
    return repair_chromosome(raw, rng)


def crossover(
    pa: DraconisChromosome,
    pb: DraconisChromosome,
    rng: random.Random,
    origin_label: str = "cx",
) -> DraconisChromosome:
    """Uniform crossover across categorical, trigger, sentinel, and flex genes + CR repair."""
    child = DraconisChromosome(
        overtrigger=pa.overtrigger if rng.random() < 0.5 else pb.overtrigger,
        regalis_piece=pa.regalis_piece if rng.random() < 0.5 else pb.regalis_piece,
        invig_heal=pa.invig_heal if rng.random() < 0.5 else pb.invig_heal,
        crit_blade=pa.crit_blade if rng.random() < 0.5 else pb.crit_blade,
        crit_epona=pa.crit_epona if rng.random() < 0.5 else pb.crit_epona,
        front_alpacc=pa.front_alpacc if rng.random() < 0.5 else pb.front_alpacc,
        draw_idylon=pa.draw_idylon if rng.random() < 0.5 else pb.draw_idylon,
        front_shargaon=pa.front_shargaon if rng.random() < 0.5 else pb.front_shargaon,
        elementaria=pa.elementaria if rng.random() < 0.5 else pb.elementaria,
        pg_unit=pa.pg_unit if rng.random() < 0.5 else pb.pg_unit,
        flex_counts={
            k: (pa.flex_counts[k] if rng.random() < 0.5 else pb.flex_counts[k])
            for k in FLEX_CARD_NAMES
        },
        origin_label=origin_label,
    )
    return repair_chromosome(child, rng)


def mutate(
    parent: DraconisChromosome,
    rng: random.Random,
    mutation_rate: float = 0.30,
    origin_label: str = "mut",
) -> DraconisChromosome:
    """Targeted multi-operator mutation across flex slots, triggers, sentinels, OT, and Regalis."""
    c = parent.copy(origin_label=origin_label)
    mutated = False

    # 1. Swap 1-2 copies between two flex cards
    n_swaps = 2 if rng.random() < mutation_rate else 1
    for _ in range(n_swaps):
        inc = [n for n in FLEX_CARD_NAMES if c.flex_counts[n] < FLEX_SPEC_MAP[n].max_copies]
        dec = [n for n in FLEX_CARD_NAMES if c.flex_counts[n] > FLEX_SPEC_MAP[n].min_copies]
        if inc and dec:
            a, b = rng.choice(inc), rng.choice(dec)
            if a != b:
                c.flex_counts[a] += 1
                c.flex_counts[b] -= 1
                mutated = True

    # 2. Mutate trigger split
    if rng.random() < mutation_rate:
        trg_fields = ["crit_blade", "crit_epona", "front_alpacc", "draw_idylon", "front_shargaon"]
        a, b = rng.sample(trg_fields, 2)
        if getattr(c, a) < 4 and getattr(c, b) > 0:
            setattr(c, a, getattr(c, a) + 1)
            setattr(c, b, getattr(c, b) - 1)
            mutated = True
    if rng.random() < (mutation_rate * 0.6):
        c.invig_heal = max(0, min(4, c.invig_heal + rng.choice((-1, 1))))
        mutated = True

    # 3. Mutate Sentinels (Elementaria toggle or 3 <-> 4 PG)
    if rng.random() < (mutation_rate * 0.5):
        if rng.random() < 0.5:
            c.elementaria = 1 - c.elementaria
        else:
            c.pg_unit = max(0, min(4, c.pg_unit + rng.choice((-1, 1))))
        mutated = True

    # 4. Mutate OverTrigger or Regalis Piece
    if rng.random() < (mutation_rate * 0.45):
        c.overtrigger = rng.choice(OVERTRIGGER_CHOICES)
        mutated = True
    if rng.random() < (mutation_rate * 0.45):
        c.regalis_piece = rng.choice(REGALIS_PIECE_CHOICES)
        mutated = True

    if not mutated:
        c.overtrigger = rng.choice(OVERTRIGGER_CHOICES)

    return repair_chromosome(c, rng)


def tournament_select(
    scored_pool: Sequence[Tuple[DraconisChromosome, float]],
    rng: random.Random,
    k: int = 3,
) -> DraconisChromosome:
    k_eff = min(k, len(scored_pool))
    contenders = rng.sample(list(scored_pool), k_eff)
    return max(contenders, key=lambda x: x[1])[0]


def initialize_population(
    pop_size: int,
    seeds: Sequence[DraconisChromosome],
    rng: random.Random,
    max_seed_ratio: float = 0.30,
    min_seed_distance: int = 4,
) -> List[DraconisChromosome]:
    """Builds Gen 1: capped diverse warm-start seeds + ~70-80% fresh random exploration."""
    pop: List[DraconisChromosome] = []
    seen = set()
    max_seeds = max(1, int(round(pop_size * max_seed_ratio))) if seeds else 0

    for sd in seeds:
        if len(pop) >= max_seeds:
            break
        rep = repair_chromosome(sd, rng)
        sig = rep.signature()
        if sig in seen:
            continue
        if pop and min(chromosome_distance(rep, p) for p in pop) < min_seed_distance:
            continue
        seen.add(sig)
        pop.append(rep)

    attempts = 0
    while len(pop) < pop_size and attempts < pop_size * 25:
        attempts += 1
        cand = random_chromosome(rng, origin_label=f"init_{len(pop)+1}", uniform_explore=(attempts % 3 == 0))
        sig = cand.signature()
        if sig not in seen and (attempts > pop_size * 10 or all(chromosome_distance(cand, p) >= 4 for p in pop)):
            seen.add(sig)
            pop.append(cand)

    while len(pop) < pop_size:
        pop.append(random_chromosome(rng, origin_label=f"init_pad_{len(pop)+1}", uniform_explore=True))

    return pop
