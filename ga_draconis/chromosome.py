"""
Liael=Draconis Genetic Algorithm - Chromosome Representation & CR 4.59 Legality
===============================================================================
Represents a full 50-card Liael=Draconis Main Deck (triggers, sentinels, OT,
Regalis Piece, and 14 flex cards) and strictly validates mandatory CR 4.59 rules.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ga_draconis.gene_space import (
    ALPACC_ALIASES,
    CREST_CARD,
    CRIT_BLADE,
    CRIT_VANILLA,
    DRAW_IDYLON,
    FLEX_CARD_NAMES,
    FLEX_SPEC_MAP,
    FRONT_ALPACC,
    FRONT_VANILLA,
    HEAL_INVIG,
    HEAL_VANILLA,
    OVERTRIGGER_CHOICES,
    PG_UNIT_ALIASES,
    REGALIS_PIECE_CHOICES,
    RIDE_DECK_CARDS,
    SENTINEL_ELEM,
    SENTINEL_PG,
    STARTER_CARD,
    VANILLA_CRIT_ALIASES,
    VANILLA_HEAL_ALIASES,
)


@dataclass
class DraconisChromosome:
    overtrigger: str
    regalis_piece: Optional[str]
    invig_heal: int
    crit_blade: int
    crit_epona: int
    front_alpacc: int
    draw_idylon: int
    front_shargaon: int
    elementaria: int
    pg_unit: int
    flex_counts: Dict[str, int] = field(default_factory=dict)
    origin_label: str = "random"

    @property
    def vanilla_heal(self) -> int:
        return 4 - self.invig_heal

    @property
    def total_sentinels(self) -> int:
        return self.elementaria + self.pg_unit

    @property
    def target_flex_sum(self) -> int:
        reg = 1 if self.regalis_piece is not None else 0
        # 50 Main Deck - 16 Triggers - Sentinels - Regalis Piece
        return 50 - 16 - self.total_sentinels - reg

    def copy(self, origin_label: Optional[str] = None) -> "DraconisChromosome":
        return DraconisChromosome(
            overtrigger=self.overtrigger,
            regalis_piece=self.regalis_piece,
            invig_heal=self.invig_heal,
            crit_blade=self.crit_blade,
            crit_epona=self.crit_epona,
            front_alpacc=self.front_alpacc,
            draw_idylon=self.draw_idylon,
            front_shargaon=self.front_shargaon,
            elementaria=self.elementaria,
            pg_unit=self.pg_unit,
            flex_counts={k: int(self.flex_counts.get(k, 0)) for k in FLEX_CARD_NAMES},
            origin_label=origin_label if origin_label is not None else self.origin_label,
        )

    def signature(self) -> Tuple[Any, ...]:
        return (
            self.overtrigger,
            self.regalis_piece or "",
            self.invig_heal,
            self.crit_blade,
            self.crit_epona,
            self.front_alpacc,
            self.draw_idylon,
            self.front_shargaon,
            self.elementaria,
            self.pg_unit,
            tuple(int(self.flex_counts.get(k, 0)) for k in FLEX_CARD_NAMES),
        )

    def to_main_deck(self) -> Dict[str, int]:
        deck: Dict[str, int] = {}
        for name in FLEX_CARD_NAMES:
            cnt = int(self.flex_counts.get(name, 0))
            if cnt > 0:
                deck[name] = cnt
        if self.regalis_piece is not None:
            deck[self.regalis_piece] = 1
        if self.pg_unit > 0:
            deck[SENTINEL_PG] = self.pg_unit
        if self.elementaria > 0:
            deck[SENTINEL_ELEM] = self.elementaria
        deck[self.overtrigger] = 1
        if self.crit_blade > 0:
            deck[CRIT_BLADE] = self.crit_blade
        if self.crit_epona > 0:
            deck[CRIT_VANILLA] = self.crit_epona
        if self.front_alpacc > 0:
            deck[FRONT_ALPACC] = self.front_alpacc
        if self.draw_idylon > 0:
            deck[DRAW_IDYLON] = self.draw_idylon
        if self.front_shargaon > 0:
            deck[FRONT_VANILLA] = self.front_shargaon
        if self.invig_heal > 0:
            deck[HEAL_INVIG] = self.invig_heal
        if self.vanilla_heal > 0:
            deck[HEAL_VANILLA] = self.vanilla_heal
        return deck

    def to_deck_profile(
        self,
        name: str = "Liael=Draconis GA Candidate",
        deck_id: str = "GA-DRACONIS",
    ) -> Dict[str, Any]:
        return {
            "name": name,
            "deck_id": deck_id,
            "clan_nation": "Keter Sanctuary",
            "policy": "LiaelDraconisPolicy",
            "starter": STARTER_CARD,
            "ride_deck": list(RIDE_DECK_CARDS),
            "crest": CREST_CARD,
            "main_deck": self.to_main_deck(),
        }

    def short_summary(self) -> str:
        ot_map = {
            "栄典の光竜神 アマルティノア": "Amar",
            "光天の精霊王 メルゼンブリア": "Meri",
            "水界の精霊王 イドスファロ": "Idos",
            "焼尽の精霊王 ヴァルナート": "Valn",
        }
        reg_map = {
            "双つに連なる守護の法陣": "Twin",
            "煌結晶": "Fire",
            "恩寵湛えし聖なる杯": "Grail",
            None: "None",
        }
        fc = self.flex_counts
        c_tot = self.crit_blade + self.crit_epona
        f_tot = self.front_alpacc + self.front_shargaon
        return (
            f"OT:{ot_map.get(self.overtrigger, '?')} Reg:{reg_map.get(self.regalis_piece, '?')} "
            f"PG:{self.pg_unit}+{self.elementaria}E "
            f"Trg:{c_tot}C/{f_tot}F/{self.draw_idylon}D/{self.invig_heal}iH | "
            f"Drac:{fc.get('聖なる時の運命者 リィエル゠ドラコニス',0)} "
            f"Amo:{fc.get('時の運命者 リィエル゠アモルタ',0)} "
            f"Gab:{fc.get('聖竜 ガブエリウス',0)} "
            f"Kik:{fc.get('銀鍵の魔法 キキィル',0)} "
            f"Urt:{fc.get('刻天想命 ウルト＆ルエル',0)} "
            f"Rel:{fc.get('明刃の騎士 レリジアル',0)} "
            f"Alm:{fc.get('悠弓の騎士 アルモーヴ',0)} "
            f"Cer:{fc.get('せるがおん',0)} "
            f"Dis:{fc.get('ディセクション・エンジェル',0)} "
            f"Neb:{fc.get('星海より手繰る星霧騎士の道',0)}"
        )


def validate_legality(chrom: DraconisChromosome) -> Tuple[bool, List[str]]:
    """Enforces ALL mandatory CR 4.59 D-Standard deckbuilding rules."""
    errs: List[str] = []
    if chrom.overtrigger not in OVERTRIGGER_CHOICES:
        errs.append(f"Invalid OverTrigger: {chrom.overtrigger}")
    if chrom.regalis_piece not in REGALIS_PIECE_CHOICES:
        errs.append(f"Invalid Regalis Piece: {chrom.regalis_piece}")

    # Mandatory Trigger rules: exact 4 Heals, Crit <= 8, each card 0..4, 11 non-heal/non-OT triggers = 16 total
    if not (0 <= chrom.invig_heal <= 4):
        errs.append(f"Invalid invig_heal: {chrom.invig_heal}")
    for fname, val in (
        ("crit_blade", chrom.crit_blade),
        ("crit_epona", chrom.crit_epona),
        ("front_alpacc", chrom.front_alpacc),
        ("draw_idylon", chrom.draw_idylon),
        ("front_shargaon", chrom.front_shargaon),
    ):
        if not (0 <= val <= 4):
            errs.append(f"Trigger gene {fname}={val} out of [0..4]")
    if chrom.crit_blade + chrom.crit_epona > 8:
        errs.append(f"Critical triggers exceed 8: {chrom.crit_blade + chrom.crit_epona}")
    non_heal_non_ot = (
        chrom.crit_blade + chrom.crit_epona + chrom.front_alpacc + chrom.draw_idylon + chrom.front_shargaon
    )
    if non_heal_non_ot != 11:
        errs.append(f"Non-heal/non-OT triggers must equal 11, got {non_heal_non_ot}")

    # Mandatory Sentinel rules: Elementaria <= 1, total Sentinels <= 4
    if chrom.elementaria not in (0, 1):
        errs.append(f"Elementaria count must be 0 or 1, got {chrom.elementaria}")
    if not (0 <= chrom.pg_unit <= 4):
        errs.append(f"PG unit count out of [0..4]: {chrom.pg_unit}")
    if chrom.total_sentinels > 4:
        errs.append(f"Total Sentinels exceed 4: {chrom.total_sentinels}")

    # Flex card bounds + CR max 4 total (main + ride deck) + Ace <= 1
    for name in FLEX_CARD_NAMES:
        spec = FLEX_SPEC_MAP[name]
        cnt = int(chrom.flex_counts.get(name, 0))
        if cnt < spec.min_copies or cnt > spec.max_copies:
            errs.append(f"'{name}' count {cnt} outside [{spec.min_copies}..{spec.max_copies}]")
        if cnt + spec.ride_deck_copies > 4:
            errs.append(f"'{name}' total copies {cnt + spec.ride_deck_copies} > 4")

    main_deck = chrom.to_main_deck()
    total = sum(main_deck.values())
    if total != 50:
        errs.append(f"Main deck size is {total}, expected 50")

    return (len(errs) == 0), errs


def from_deck_profile(profile: Dict[str, Any], origin_label: str = "seed") -> DraconisChromosome:
    """Converts a saved Liael=Draconis profile dict into a canonical DraconisChromosome."""
    md = profile.get("main_deck", {})
    ot = OVERTRIGGER_CHOICES[0]
    reg: Optional[str] = None
    invig = 0
    c_blade = 0
    c_van = 0
    f_alp = 0
    d_idy = 0
    f_sha = 0
    elem = 0
    pg = 0
    flex = {k: 0 for k in FLEX_CARD_NAMES}

    for cname, cnt in md.items():
        if cname in OVERTRIGGER_CHOICES:
            ot = cname
        elif cname in REGALIS_PIECE_CHOICES:
            reg = cname
        elif cname == HEAL_INVIG:
            invig += cnt
        elif cname in VANILLA_HEAL_ALIASES:
            pass  # Derived as 4 - invig
        elif cname == CRIT_BLADE:
            c_blade += cnt
        elif cname in VANILLA_CRIT_ALIASES:
            c_van += cnt
        elif cname in ALPACC_ALIASES:
            f_alp += cnt
        elif cname == DRAW_IDYLON:
            d_idy += cnt
        elif cname == FRONT_VANILLA:
            f_sha += cnt
        elif cname == SENTINEL_ELEM or "清浄の盾" in cname or "Elementaria" in cname:
            elem += cnt
        elif cname in PG_UNIT_ALIASES:
            pg += cnt
        elif cname in FLEX_SPEC_MAP:
            flex[cname] += cnt

    # If a seed had >4 vanilla crits (e.g. 4 Epona + 4 Flogal = 8), map up to 4 to crit_blade
    if c_van > 4:
        overflow = c_van - 4
        c_van = 4
        c_blade = min(4, c_blade + overflow)

    return DraconisChromosome(
        overtrigger=ot,
        regalis_piece=reg,
        invig_heal=min(4, invig),
        crit_blade=min(4, c_blade),
        crit_epona=min(4, c_van),
        front_alpacc=min(4, f_alp),
        draw_idylon=min(4, d_idy),
        front_shargaon=min(4, f_sha),
        elementaria=min(1, elem),
        pg_unit=min(4, pg),
        flex_counts=flex,
        origin_label=origin_label,
    )


def load_unique_draconis_seeds(profiles: Dict[str, Dict[str, Any]]) -> List[DraconisChromosome]:
    """Extracts deduplicated valid warm-start seeds from data/decks/liael_draconis.json."""
    seeds: List[DraconisChromosome] = []
    seen = set()
    for pkey in sorted(profiles.keys()):
        chrom = from_deck_profile(profiles[pkey], origin_label=f"seed:{pkey}")
        ok, _ = validate_legality(chrom)
        if not ok:
            continue
        sig = chrom.signature()
        if sig not in seen:
            seen.add(sig)
            seeds.append(chrom)
    return seeds


def chromosome_distance(a: DraconisChromosome, b: DraconisChromosome) -> int:
    """L1 card-count distance between two DraconisChromosomes."""
    dist = 0
    if a.overtrigger != b.overtrigger:
        dist += 2
    if a.regalis_piece != b.regalis_piece:
        dist += 2
    for attr in (
        "invig_heal", "crit_blade", "crit_epona",
        "front_alpacc", "draw_idylon", "front_shargaon",
        "elementaria", "pg_unit",
    ):
        dist += abs(getattr(a, attr) - getattr(b, attr))
    for k in FLEX_CARD_NAMES:
        dist += abs(int(a.flex_counts.get(k, 0)) - int(b.flex_counts.get(k, 0)))
    return dist


def population_diversity(pop: Sequence[DraconisChromosome]) -> Tuple[int, float]:
    n = len(pop)
    unique = len({c.signature() for c in pop})
    if n < 2:
        return unique, 0.0
    tot = 0
    pairs = 0
    for i in range(n):
        for j in range(i + 1, n):
            tot += chromosome_distance(pop[i], pop[j])
            pairs += 1
    return unique, (tot / pairs if pairs else 0.0)
