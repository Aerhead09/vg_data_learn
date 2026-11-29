"""
Liael=Draconis Genetic Algorithm - Gene Space & Meta Gauntlet Specification
===========================================================================
Defines the full D-Standard legal evolutionary gene space for
Fated One of Sacred Time, Liael=Draconis with ONLY mandatory CR 4.59 rules:
- Exact 50 Main Deck cards, exact 4 Ride Deck cards
- Exact 16 Triggers: 1 OverTrigger, 4 Heal Triggers, Crit <= 8, remaining Front/Draw
- Sentinels <= 4 (Elementaria Sanctitude <= 1 + PG units)
- Regalis Piece <= 1, Ace Unit <= 1, max 4 copies per card name (including Ride Deck)
"""

from dataclasses import dataclass
from typing import Dict, Optional, Tuple

STARTER_CARD: str = "号笛の奏者 ビルニスタ"

RIDE_DECK_CARDS: Tuple[str, ...] = (
    "号笛の奏者 ビルニスタ",
    "愛琴の奏者 アドルファス",
    "麗弦の奏者 エルジェニア",
    "聖なる時の運命者 リィエル゠ドラコニス",
)

CREST_CARD: str = "エネルギージェネレーター"

# Canonical Trigger & Sentinel names in the GA gene space
HEAL_INVIG: str = "インヴィガレイト・セージ"
HEAL_VANILLA: str = "悠音の運び手 アラウヌス"
CRIT_BLADE: str = "ブレードフェザー・ドラゴン"
CRIT_VANILLA: str = "幸運の運び手 エポナ"
FRONT_ALPACC: str = "天音の楽士 アルパック"
FRONT_VANILLA: str = "しゃるがおん"
DRAW_IDYLON: str = "G0 Effect Draw Trigger (Idylon 20k)"

SENTINEL_ELEM: str = "四精織り成す清浄の盾"
SENTINEL_PG: str = "パラディウムジール・ドラゴン"

OVERTRIGGER_CHOICES: Tuple[str, ...] = (
    "栄典の光竜神 アマルティノア",
    "光天の精霊王 メルゼンブリア",
    "水界の精霊王 イドスファロ",
    "焼尽の精霊王 ヴァルナート",
)

REGALIS_PIECE_CHOICES: Tuple[Optional[str], ...] = (
    "双つに連なる守護の法陣",
    "煌結晶",
    "恩寵湛えし聖なる杯",
    None,
)

# 7-Deck Training Meta Gauntlet (strictly separated from Unseen Holdout!)
TRAINING_META_OPPONENTS: Tuple[str, ...] = (
    "altmile_ga_nebula2_zero2",
    "rezael_veritas",
    "varga_tensei",
    "zerith_mirazh",
    "liciafell_1zqj8c",
    "seraph_snow_wet16",
    "lubna_santhi_2f596g",
)

# 6-Deck Unseen Holdout Opponents (never seen during GA training!)
UNSEEN_HOLDOUT_OPPONENTS: Tuple[str, ...] = (
    "bavsargra_1b1kjy",
    "nirvana_266kx6",
    "chronojet_1bmmf2",
    "overlord_172rec",
    "estacion",
    "liael_odium_utlsu",
)

FULL_META_OPPONENTS: Tuple[str, ...] = TRAINING_META_OPPONENTS + UNSEEN_HOLDOUT_OPPONENTS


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
    GeneSpec("聖なる時の運命者 リィエル゠ドラコニス", 1, 3, 3, "persona_vg", ride_deck_copies=1, prior_weight=5),
    GeneSpec("時の運命者 リィエル゠アモルタ", 0, 4, 3, "amorta_pg_divine", prior_weight=4),
    GeneSpec("聖竜 ガブエリウス", 0, 4, 3, "gabwelius_drive", prior_weight=5),
    GeneSpec("銀鍵の魔法 キキィル", 0, 4, 2, "kikil_bind_draw", prior_weight=4),
    GeneSpec("刻天想命 ウルト＆ルエル", 0, 4, 2, "urte_bind_search", prior_weight=4),
    GeneSpec("明刃の騎士 レリジアル", 0, 4, 2, "religeal_search", prior_weight=3),
    GeneSpec("悠弓の騎士 アルモーヴ", 0, 4, 1, "almov_ec_buff", prior_weight=4),
    GeneSpec("せるがおん", 0, 4, 1, "cerrgaon_scry", prior_weight=3),
    GeneSpec("ディセクション・エンジェル", 0, 4, 1, "dissection_cc", prior_weight=3),
    GeneSpec("昂薬の魔法 ユユリア", 0, 4, 1, "euphyuria_recycle", prior_weight=2),
    GeneSpec("ぐらがおん", 0, 4, 1, "guragaon_cc", prior_weight=2),
    GeneSpec("星海より手繰る星霧騎士の道", 0, 4, 3, "nebula_order", prior_weight=3),
    GeneSpec("G2 Forefront Oriflamme (Sworn Battle Flag)", 0, 2, 2, "oriflamme_blitz", prior_weight=1),
    GeneSpec("G2 Knight of Divine White, Yscudyyd (Ace)", 0, 1, 2, "ace_unit", prior_weight=1),
)

FLEX_SPEC_MAP: Dict[str, GeneSpec] = {s.card_name: s for s in FLEX_GENE_SPECS}
FLEX_CARD_NAMES: Tuple[str, ...] = tuple(s.card_name for s in FLEX_GENE_SPECS)

# Equivalent alias mappings when importing historical deck profiles into canonical GA genes
VANILLA_CRIT_ALIASES = frozenset({
    "白牙の魔女 ディスマ", "しゔぁるみゃー", "整弓の騎士 サヴァルフ", "幸運の運び手 エポナ", "ふろうがる",
})
VANILLA_HEAL_ALIASES = frozenset({
    "悠音の運び手 アラウヌス", "世界樹の巫女 エレイン",
})
ALPACC_ALIASES = frozenset({
    "天音の楽士 アルパック", "Divinez 明導ヒカリ(未来)",
})
PG_UNIT_ALIASES = frozenset({
    "アイジスメア・ドラゴン", "パラディウムジール・ドラゴン",
})
