"""
Cardfight!! Vanguard Simulation Environment - Central Configuration
=====================================================================
Centralized path management, modular database loader, and deterministic
card/deck classification helpers for the simulator.
"""

import copy
import os
import json
import re
from pathlib import Path
from typing import Dict, Any, List, Optional, Iterable

# Root Project Directory (auto-resolved relative to config.py)
ROOT_DIR = Path(__file__).resolve().parent

# Specialized Subdirectories
CORE_DIR = ROOT_DIR / "core"
HEURISTICS_DIR = ROOT_DIR / "heuristics"
RUNNERS_DIR = ROOT_DIR / "runners"
GA_DIR = ROOT_DIR / "ga"
REPORTS_DIR = ROOT_DIR / "reports"
DATA_DIR = ROOT_DIR / "data"
CARDS_DIR = DATA_DIR / "cards"
DECKS_DIR = DATA_DIR / "decks"
ARCHIVE_DIR = ROOT_DIR / "archive"

METADATA_PATH = DATA_DIR / "metadata.json"
RULINGS_PATH = DATA_DIR / "rulings.json"
CARD_DB_PATH = DATA_DIR / "card_database.json"

# Ensure all essential directories exist
for directory in (CORE_DIR, HEURISTICS_DIR, RUNNERS_DIR, GA_DIR, REPORTS_DIR, DATA_DIR, CARDS_DIR, DECKS_DIR, ARCHIVE_DIR):
    directory.mkdir(parents=True, exist_ok=True)

NATION_FOLDERS = (
    "keter_sanctuary",
    "dragon_empire",
    "dark_states",
    "brandt_gate",
    "stoicheia",
    "lyrical_monasterio",
)

DECK_ARCHETYPES = (
    "altmile",
    "aichi",
    "bavsargra",
    "rezael",
    "zerith",
    "varga",
    "estacion",
    "liciafell",
    "liael_draconis",
    "liael_odium",
    "seraph",
    "chronojet",
    "overlord",
    "lubna",
    "nirvana",
)


def get_nation_folder(clan_nation: Optional[str]) -> str:
    """Deterministically maps a card's clan_nation string to its nation folder name."""
    cn = (clan_nation or "generic").lower()
    for nation in NATION_FOLDERS:
        if nation.replace("_", " ") in cn:
            return nation
    return "generic"


def get_card_category(card_data: Dict[str, Any]) -> str:
    """Deterministically maps a card dictionary to its category JSON filename stem."""
    t = (card_data.get("type") or "").lower()
    if "sentinel" in t:
        return "sentinels"
    if "trigger" in t:
        return "triggers"
    if "set order" in t:
        return "set_orders"
    if "blitz order" in t:
        return "blitz_orders"
    if "normal order" in t or "order" in t:
        return "normal_orders"
    if "g unit" in t or "crest" in t or "token" in t:
        return "specials"
    return "normal_units"


def classify_card_target_path(card_data: Dict[str, Any]) -> Path:
    """Returns the exact modular JSON file path where card_data belongs."""
    nation = get_nation_folder(card_data.get("clan_nation"))
    category = get_card_category(card_data)
    return CARDS_DIR / nation / f"{category}.json"


def get_deck_archetype(profile_key: str) -> str:
    """Deterministically maps a deck profile key to its archetype JSON filename stem."""
    pk = profile_key.lower()
    for arch in DECK_ARCHETYPES:
        if arch in pk:
            return "seraph_snow" if arch == "seraph" else arch
    if "precon_test_tuning_1" in pk:
        return "altmile"
    return "misc"


def normalize_card_lookup_key(key: str) -> str:
    """Case- and whitespace-normalized lookup string for forgiving alias matching."""
    return re.sub(r"\s+", " ", (key or "").strip()).casefold()


class CardDatabaseMap(dict):
    """
    Alias-aware card dictionary backed by canonical card entries.

    - Iterating (`keys`, `values`, `items`, `len`) exposes ONLY canonical card entries
      with zero duplicate cards.
    - Membership (`key in cards`) and lookups (`cards[key]`, `cards.get(key)`)
      transparently resolve canonical keys, explicit aliases, unambiguous `jp_name` /
      `en_name` fields, and whitespace/case-normalized variants.
    """

    def __init__(self, initial: Optional[Dict[str, Any]] = None):
        super().__init__()
        self.aliases: Dict[str, str] = {}
        self._norm_index: Dict[str, str] = {}
        self._ambiguous_auto: set = set()
        self._auto_claims: Dict[str, str] = {}
        if initial:
            self.load_entries(initial)

    def _register_explicit_alias(self, alias: str, canonical_key: str) -> None:
        alias = (alias or "").strip()
        if not alias or alias == canonical_key:
            return
        if dict.__contains__(self, alias):
            return
        self.aliases[alias] = canonical_key
        nk = normalize_card_lookup_key(alias)
        if nk and nk not in self._norm_index:
            self._norm_index[nk] = canonical_key

    def _register_auto_alias(self, alias: str, canonical_key: str) -> None:
        alias = (alias or "").strip()
        if not alias or alias == canonical_key:
            return
        if dict.__contains__(self, alias) or alias in self.aliases:
            return
        if alias in self._ambiguous_auto:
            return
        prev = self._auto_claims.get(alias)
        if prev is None:
            self._auto_claims[alias] = canonical_key
        elif prev != canonical_key:
            self._ambiguous_auto.add(alias)
            self._auto_claims.pop(alias, None)

    def _finalize_auto_aliases(self) -> None:
        for alias, canonical_key in self._auto_claims.items():
            if dict.__contains__(self, alias) or alias in self.aliases:
                continue
            self.aliases[alias] = canonical_key
            nk = normalize_card_lookup_key(alias)
            if nk and nk not in self._norm_index:
                self._norm_index[nk] = canonical_key

    def load_entries(self, raw_cards: Dict[str, Any]) -> None:
        """Populates canonical entries first, then builds explicit and unambiguous auto-aliases."""
        for key, card_data in raw_cards.items():
            dict.__setitem__(self, key, card_data)
            nk = normalize_card_lookup_key(key)
            if nk:
                self._norm_index[nk] = key

        for key, card_data in raw_cards.items():
            if not isinstance(card_data, dict):
                continue
            for alias in card_data.get("aliases") or []:
                self._register_explicit_alias(alias, key)
            jp_name = card_data.get("jp_name")
            if isinstance(jp_name, str) and jp_name.strip():
                self._register_auto_alias(jp_name, key)
            en_name = card_data.get("en_name")
            if isinstance(en_name, str) and en_name.strip():
                self._register_auto_alias(en_name, key)

        self._finalize_auto_aliases()

    def register_card(self, canonical_key: str, card_data: Dict[str, Any]) -> None:
        """Inserts or updates a single canonical card and updates alias indexes."""
        dict.__setitem__(self, canonical_key, card_data)
        nk = normalize_card_lookup_key(canonical_key)
        if nk:
            self._norm_index[nk] = canonical_key
        if isinstance(card_data, dict):
            for alias in card_data.get("aliases") or []:
                self._register_explicit_alias(alias, canonical_key)
            for field in ("jp_name", "en_name"):
                val = card_data.get(field)
                if isinstance(val, str) and val.strip():
                    self._register_auto_alias(val, canonical_key)
            self._finalize_auto_aliases()

    def resolve_key(self, key: Any) -> Any:
        """Resolves a canonical key or alias to its canonical key string."""
        if not isinstance(key, str):
            return key
        if dict.__contains__(self, key):
            return key
        if key in self.aliases:
            return self.aliases[key]
        nk = normalize_card_lookup_key(key)
        if nk in self._norm_index:
            return self._norm_index[nk]
        return key

    def __contains__(self, key: object) -> bool:
        if dict.__contains__(self, key):
            return True
        if isinstance(key, str):
            resolved = self.resolve_key(key)
            return dict.__contains__(self, resolved)
        return False

    def __getitem__(self, key: str) -> Any:
        if dict.__contains__(self, key):
            return dict.__getitem__(self, key)
        resolved = self.resolve_key(key)
        return dict.__getitem__(self, resolved)

    def get(self, key: str, default: Any = None) -> Any:
        if dict.__contains__(self, key):
            return dict.__getitem__(self, key)
        resolved = self.resolve_key(key)
        if dict.__contains__(self, resolved):
            return dict.__getitem__(self, resolved)
        return default

    def canonical_keys(self) -> List[str]:
        return list(dict.keys(self))

    def aliases_for(self, key: str) -> List[str]:
        canonical = self.resolve_key(key)
        return sorted(a for a, target in self.aliases.items() if target == canonical)

    def search(self, query: str) -> List[str]:
        """Case-insensitive substring search across canonical_key, jp_name, en_name, code, and aliases."""
        q = normalize_card_lookup_key(query)
        if not q:
            return []
        hits: List[str] = []
        for canonical_key, card in dict.items(self):
            haystack = [
                canonical_key,
                card.get("jp_name") or "",
                card.get("en_name") or "",
                card.get("code") or "",
                *(card.get("print_codes") or []),
                *(card.get("aliases") or []),
            ]
            if any(q in normalize_card_lookup_key(str(item)) for item in haystack):
                hits.append(canonical_key)
        return hits

    def copy(self) -> "CardDatabaseMap":
        return CardDatabaseMap(dict(self))

    def __copy__(self) -> "CardDatabaseMap":
        return self.copy()

    def __deepcopy__(self, memo: Dict[int, Any]) -> "CardDatabaseMap":
        cloned_items = {k: copy.deepcopy(v, memo) for k, v in dict.items(self)}
        result = CardDatabaseMap(cloned_items)
        memo[id(self)] = result
        return result

    def __reduce__(self):
        return (CardDatabaseMap, (dict(self),))


def build_card_database_map(raw_cards: Dict[str, Any]) -> CardDatabaseMap:
    """Wraps a raw card dictionary into a transparent alias-aware CardDatabaseMap."""
    if isinstance(raw_cards, CardDatabaseMap):
        return raw_cards
    return CardDatabaseMap(raw_cards)


def resolve_card_key(card_key: str, cards_db: Optional[Dict[str, Any]] = None) -> str:
    """Resolves any card key or legacy alias to its canonical database key."""
    db_cards = cards_db if cards_db is not None else load_card_database()["cards"]
    if isinstance(db_cards, CardDatabaseMap):
        return db_cards.resolve_key(card_key)
    if card_key in db_cards:
        return card_key
    wrapped = build_card_database_map(db_cards)
    return wrapped.resolve_key(card_key)


def get_card_info(card_key: str, cards_db: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Retrieves canonical card metadata for any canonical key or alias."""
    db_cards = cards_db if cards_db is not None else load_card_database()["cards"]
    if isinstance(db_cards, CardDatabaseMap):
        return db_cards[card_key]
    resolved = resolve_card_key(card_key, db_cards)
    return db_cards[resolved]


def upsert_card(card_key: str, card_data: Dict[str, Any]) -> Path:
    """
    Inserts or updates a single card into its classified modular JSON file
    under data/cards/<nation>/<category>.json.
    Resolves existing aliases to avoid re-introducing duplicate entries.
    """
    try:
        loaded = load_card_database()
        cards_map = loaded.get("cards")
        if isinstance(cards_map, CardDatabaseMap):
            resolved = cards_map.resolve_key(card_key)
            if resolved in cards_map:
                card_key = resolved
    except Exception:
        pass

    target_path = classify_card_target_path(card_data)
    target_path.parent.mkdir(parents=True, exist_ok=True)
    existing: Dict[str, Any] = {}
    if target_path.exists():
        with open(target_path, "r", encoding="utf-8") as f:
            existing = json.load(f)
    existing[card_key] = card_data
    with open(target_path, "w", encoding="utf-8") as f:
        json.dump(existing, f, ensure_ascii=False, indent=2)
    return target_path


def upsert_deck_profile(profile_key: str, profile_data: Dict[str, Any], archetype: Optional[str] = None) -> Path:
    """
    Inserts or updates a deck profile into data/decks/<archetype>.json.
    """
    arch = archetype or get_deck_archetype(profile_key)
    target_path = DECKS_DIR / f"{arch}.json"
    target_path.parent.mkdir(parents=True, exist_ok=True)
    existing: Dict[str, Any] = {}
    if target_path.exists():
        with open(target_path, "r", encoding="utf-8") as f:
            existing = json.load(f)
    existing[profile_key] = profile_data
    with open(target_path, "w", encoding="utf-8") as f:
        json.dump(existing, f, ensure_ascii=False, indent=2)
    return target_path


def get_card_database_path() -> Path:
    """Returns the primary data directory or fallback legacy database path."""
    if METADATA_PATH.exists():
        return DATA_DIR
    if CARD_DB_PATH.exists():
        return CARD_DB_PATH
    fallback = ROOT_DIR / "card_database.json"
    if fallback.exists():
        return fallback
    return DATA_DIR


def load_card_database() -> Dict[str, Any]:
    """
    Loads and merges the modular card database from:
      - data/metadata.json
      - data/cards/<nation>/<category>.json
      - data/decks/<archetype>.json
      - data/rulings.json
    Returns an alias-aware CardDatabaseMap under `db["cards"]` and an explicit
    `db["aliases"]` mapping (`alias -> canonical_key`).
    Falls back to legacy monolithic card_database.json only if modular files are absent.
    """
    if METADATA_PATH.exists() and CARDS_DIR.exists() and DECKS_DIR.exists():
        with open(METADATA_PATH, "r", encoding="utf-8") as f:
            metadata = json.load(f)

        rulings: Dict[str, Any] = {}
        if RULINGS_PATH.exists():
            with open(RULINGS_PATH, "r", encoding="utf-8") as f:
                rulings = json.load(f)

        raw_cards: Dict[str, Any] = {}
        for card_file in sorted(CARDS_DIR.rglob("*.json")):
            with open(card_file, "r", encoding="utf-8") as f:
                raw_cards.update(json.load(f))

        cards_map = build_card_database_map(raw_cards)

        deck_profiles: Dict[str, Any] = {}
        for deck_file in sorted(DECKS_DIR.glob("*.json")):
            with open(deck_file, "r", encoding="utf-8") as f:
                deck_profiles.update(json.load(f))

        return {
            "metadata": metadata,
            "cards": cards_map,
            "aliases": dict(cards_map.aliases),
            "deck_profiles": deck_profiles,
            "rulings": rulings,
        }

    # Legacy fallback
    path = CARD_DB_PATH if CARD_DB_PATH.exists() else (ROOT_DIR / "card_database.json")
    with open(path, "r", encoding="utf-8") as f:
        legacy = json.load(f)
    if "cards" in legacy and isinstance(legacy["cards"], dict):
        cards_map = build_card_database_map(legacy["cards"])
        legacy["cards"] = cards_map
        legacy["aliases"] = dict(cards_map.aliases)
    return legacy


def get_report_path(filename: str) -> Path:
    """Returns a full path for a report file inside the reports/ directory."""
    if not filename.endswith(".xlsx"):
        filename += ".xlsx"
    return REPORTS_DIR / filename
