"""
Altmile Genetic Algorithm - Gene Space & Seed Extraction
========================================================
Defines the fixed competitive core, categorical genes (OverTrigger, Regalis Piece),
and the 16-card flex pool for Blue Sky Knight, Altmile. Also extracts and deduplicates
the 8 unique historical tuning profiles from `data/decks/altmile.json` as warm-start seeds.
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


STARTER_CARD: str = "G0 Flash Knight, Millius"

RIDE_DECK_CARDS: Tuple[str, ...] = (
    "G1 Knight of Thin Moon, Felax",
    "G2 Knight of Absolute Blade, Livarot",
    "G3 Blue Sky Knight, Altmile",
)

G_DECK_CARDS: Tuple[str, ...] = (
    "G4 Shrouded Divine Knight, Gablade",
    "G4 Shrouded Divine Knight, Gablade",
    "G4 Shrouded Divine Knight, Gablade",
    "G4 Shrouded Divine Knight, Gablade",
    "G4 Aerial Divine Knight, Altmile",
    "G4 Aerial Divine Knight, Altmile",
    "G4 Aerial Divine Knight, Altmile",
    "G4 Aerial Divine Knight, Altmile",
)

# 23 Locked Main-Deck Cards: 15 Fixed Triggers + 4 Sentinels + 4 Core Twin Sword
FIXED_MAIN_DECK_CORE: Dict[str, int] = {
    "G0 Critical Trigger": 8,
    "G0 Effect Front Trigger (20k Shield)": 3,
    "G0 Heal Trigger": 4,
    "G1 Sentinel (PG)": 3,
    "G1 Elementaria Sanctitude (PG)": 1,
    "G2 Knight of Twin Sword (10k Shield)": 4,
}

OVERTRIGGER_CHOICES: Tuple[str, ...] = (
    "G0 OverTrigger: Valnaat",
    "G0 OverTrigger: Idosfaro",
    "G0 OverTrigger: Meridzanblia",
)

REGALIS_PIECE_CHOICES: Tuple[Optional[str], ...] = (
    "G2 Protection Twincast (Regalis Piece)",
    "G3 Fire Regalis (Piece)",
    "G3 Primordial Heartblaze (Regalis Piece)",
    None,
)

# Default 7-Deck Meta Gauntlet (Equal 1/7 weights for generalist blind-meta readiness)
DEFAULT_META_OPPONENTS: Tuple[str, ...] = (
    "rezael_veritas",
    "varga_tensei",
    "zerith_mirazh",
    "liciafell_1zqj8c",
    "seraph_snow_wet16",
    "chronojet_1bmmf2",
    "lubna_santhi_2f596g",
)

# 4 Additional Meta Archetypes (for Out-of-Gauntlet validation or Full 11-Deck Evolution)
UNSEEN_META_OPPONENTS: Tuple[str, ...] = (
    "estacion",
    "overlord_172rec",
    "liael_odium_utlsu",
    "maxtune_aichi",
)

FULL_META_OPPONENTS: Tuple[str, ...] = DEFAULT_META_OPPONENTS + UNSEEN_META_OPPONENTS


@dataclass(frozen=True)
class GeneSpec:
    card_name: str
    min_copies: int
    max_copies: int
    grade: int
    role: str
    ride_deck_copies: int = 0
    prior_weight: int = 2


FLEX_GENE_SPECS: Tuple[GeneSpec, ...] = (
    GeneSpec(
        card_name="G3 Blue Sky Knight, Altmile",
        min_copies=1,
        max_copies=3,
        grade=3,
        role="persona_vg",
        ride_deck_copies=1,
        prior_weight=4,
    ),
    GeneSpec(
        card_name="G3 Knight of Great Spear (G2 in Deck/Drop)",
        min_copies=0,
        max_copies=4,
        grade=3,
        role="attacker_g2",
        prior_weight=4,
    ),
    GeneSpec(
        card_name="G3 Nebula Knight Order (Path)",
        min_copies=0,
        max_copies=4,
        grade=3,
        role="order_engine",
        prior_weight=3,
    ),
    GeneSpec(
        card_name="G2 Knight of Absolute Blade, Livarot",
        min_copies=0,
        max_copies=3,
        grade=2,
        role="core_g2_caller",
        ride_deck_copies=1,
        prior_weight=4,
    ),
    GeneSpec(
        card_name="G2 Soaring Knight, Whitfred",
        min_copies=1,
        max_copies=4,
        grade=2,
        role="core_g2_caller",
        prior_weight=4,
    ),
    GeneSpec(
        card_name="G2 Knight of Starry Skies, Zero (Gallatin)",
        min_copies=0,
        max_copies=4,
        grade=2,
        role="draw_attacker",
        prior_weight=4,
    ),
    GeneSpec(
        card_name="G2 Knight of Divine White, Yscudyyd (Ace)",
        min_copies=0,
        max_copies=2,
        grade=2,
        role="ace_caller",
        prior_weight=2,
    ),
    GeneSpec(
        card_name="G2 Exalted Dragon",
        min_copies=0,
        max_copies=4,
        grade=2,
        role="beatdown_g2",
        prior_weight=2,
    ),
    GeneSpec(
        card_name="G2 Magic of Alteration, Turnarr",
        min_copies=0,
        max_copies=3,
        grade=2,
        role="cc_scry_g2",
        prior_weight=2,
    ),
    GeneSpec(
        card_name="G2 Forefront Oriflamme (Sworn Battle Flag)",
        min_copies=0,
        max_copies=2,
        grade=2,
        role="blitz_shield",
        prior_weight=2,
    ),
    GeneSpec(
        card_name="G1 Laurel Knight, Sicilus",
        min_copies=0,
        max_copies=4,
        grade=1,
        role="stride_fodder_g1",
        prior_weight=3,
    ),
    GeneSpec(
        card_name="G1 Lustration Dragon",
        min_copies=1,
        max_copies=4,
        grade=1,
        role="booster_cc_g1",
        prior_weight=4,
    ),
    GeneSpec(
        card_name="G1 Cerrgaon",
        min_copies=0,
        max_copies=4,
        grade=1,
        role="draw_booster_g1",
        prior_weight=3,
    ),
    GeneSpec(
        card_name="G1 Lake Maiden, Lien (Aichi)",
        min_copies=0,
        max_copies=4,
        grade=1,
        role="loot_booster_g1",
        prior_weight=3,
    ),
    GeneSpec(
        card_name="G1 Brilliant Dragon, Bradiark",
        min_copies=0,
        max_copies=2,
        grade=1,
        role="discard_recovery_g1",
        prior_weight=2,
    ),
    GeneSpec(
        card_name="G1 Inflame Lion",
        min_copies=0,
        max_copies=4,
        grade=1,
        role="restand_booster_g1",
        prior_weight=3,
    ),
    GeneSpec(
        card_name="G1 Knight of Reform, Pir",
        min_copies=0,
        max_copies=4,
        grade=1,
        role="crest_recycle_g1",
        prior_weight=1,
    ),
)

FLEX_SPEC_MAP: Dict[str, GeneSpec] = {spec.card_name: spec for spec in FLEX_GENE_SPECS}
FLEX_CARD_NAMES: Tuple[str, ...] = tuple(spec.card_name for spec in FLEX_GENE_SPECS)

# Target count of cards outside FIXED_MAIN_DECK_CORE (23) and OverTrigger (1) = 26 slots
# (If a Regalis Piece is present, flex_counts sum to 25; otherwise 26)
NON_FIXED_BUDGET: int = 50 - sum(FIXED_MAIN_DECK_CORE.values()) - 1  # 26
