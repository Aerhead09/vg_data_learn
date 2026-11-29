# MODULAR DATABASE GOVERNANCE & CARD INSERTION PROTOCOL (Schema v2.0)
**Scope:** `data/cards/<nation>/<category>.json`, `data/decks/<archetype>.json`, `data/deck_tunings/`, `data/metadata.json`, `data/rulings.json`  
**Loader & Resolver:** `config.py` (`CardDatabaseMap`, `load_card_database()`, `upsert_card()`, `classify_card_target_path()`)  
**Enforcement Gate:** `tests/test_database_integrity.py` (Mandatory Pass Before Commit/Completion)

---

## 0. CORE PRINCIPLE: ONE PHYSICAL CARD = ONE CANONICAL ENTRY

To prevent duplicate entries, mismatched schemas, mojibake, and misplaced files, **NO card may be added directly to any JSON file without passing this 4-step protocol**:

1. **Check First** (search by `jp_name`, `en_name`, `code`/`print_codes`, and `aliases`)
2. **Reuse or Create** (if it already exists, enrich aliases/reprint codes on the existing canonical entry instead of creating a second entry)
3. **Standardize** (strictly follow the 19-field v2.0 schema, controlled `type` vocabulary, nation/race separation, and CR stat rules)
4. **Verify** (run `tests/test_database_integrity.py` and the full `tests/` suite)

---

## 1. STEP 1 — MANDATORY EXISTENCE & DUPLICATE CHECK

Before writing ANY new card into `data/cards/`, **MUST** check whether the physical card already exists under an EN key, JP key, `G#` prefix, or reprint code:

```python
import config

db = config.load_card_database()
cards = db["cards"]

# Search by Japanese name, English name, or print code (case-insensitive substring)
print(cards.search("双つに連なる守護の法陣"))
print(cards.search("Protection Twincast"))
print(cards.search("DZ-BT03/043"))

# Exact / alias check
print("双つに連なる守護の法陣" in cards, cards.resolve_key("双つに連なる守護の法陣"))
```

### Decision Rule
- **If the physical card ALREADY EXISTS (even under a different language or reprint code):**
  - **DO NOT** create a new card key!
  - Instead, update the existing canonical entry:
    - Add the new reprint set code to `print_codes` (if not present).
    - Add the alternate name (EN/JP/shorthand) to `aliases` (never duplicate `canonical_key` itself).
    - Fill in `en_name` or `race` if currently `null`.
  - Any deck profile or Python code using the alternate name will resolve transparently through `config.CardDatabaseMap`.
- **If the physical card does NOT exist:** proceed to Step 2.

---

## 2. STEP 2 — STRICT 19-FIELD CANONICAL CARD SCHEMA (v2.0)

Every card entry in `data/cards/<nation>/<category>.json` **MUST** contain **all 19 fields** (no missing keys, no ad-hoc extra keys).

```json
{
  "<canonical_key>": {
    "canonical_key": "<exact same string as JSON object key>",
    "code": "DZ-BT16/001",
    "print_codes": ["DZ-BT16/001"],
    "jp_name": "公式日本語カード名",
    "en_name": "Official English Card Name",
    "aliases": ["Official English Card Name", "公式日本語カード名"],
    "grade": 2,
    "type": "Normal Unit",
    "category": "normal_units",
    "clan_nation": "Keter Sanctuary",
    "nation": ["Keter Sanctuary"],
    "race": "Human",
    "power": 10000,
    "shield": 5000,
    "critical": 1,
    "tags": ["normal_unit", "intercept"],
    "effects_lang": "id",
    "effects": [
      "[AUTO](RC): ..."
    ],
    "ruling_note": null
  }
}
```

### Field Contract Table

| Field | Type | Rules & Constraints |
| :--- | :--- | :--- |
| `canonical_key` | `str` | **MUST** equal the exact dictionary key in JSON. For newly added cards, prefer official `jp_name` (for JP decklog imports) or clean `en_name`; never include arbitrary parenthetical stat notes unless matching an established legacy key. |
| `code` | `str` | Primary set/card print code (e.g., `"DZ-BT16/034"`). |
| `print_codes` | `list[str]` | All known print/reprint codes for this card (always include `code`). |
| `jp_name` | `str` | Official Japanese card name in valid UTF-8. **MUST NOT** be empty or contain `???` / `\ufffd`. Must be unique across all canonical entries. |
| `en_name` | `str \| null` | Verified English card name if known; otherwise `null` (never hallucinate fake translations). |
| `aliases` | `list[str]` | Sorted unique alternate lookup keys (legacy keys, EN/JP variants, common nicknames). **MUST NOT** include `canonical_key` itself. |
| `grade` | `int` | Integer grade (`0`–`4`). |
| `type` | `str` | **MUST** be one of the 21 controlled values in Section 3.A. |
| `category` | `str` | **MUST** match `config.get_card_category(card_data)` (`normal_units`, `triggers`, `sentinels`, `normal_orders`, `blitz_orders`, `set_orders`, `specials`). |
| `clan_nation` | `str` | Official Nation (plus official Clan or Collab only, see Section 3.B). **NEVER** put `race` here. |
| `nation` | `list[str]` | List of official Nation names (e.g. `["Keter Sanctuary"]`, `["Dark States", "Keter Sanctuary"]`, `["Stoicheia", "BanG Dream!"]`, or `["Generic"]`). Must have ≥ 1 item. |
| `race` | `str \| null` | Official card race (e.g., `"Angel"`, `"Human"`, `"High Beast"`, `"Cosmo Dragon"`), or `null` if unknown / Order / Crest. |
| `power` | `int` | Base printed Power (`0` for Orders, Crests, Tickets). |
| `shield` | `int` | Base printed Shield (`0` for G3+, Sentinels, Orders, Crests, Tickets). |
| `critical` | `int` | Printed Critical (`1` for Units/G-Units/Triggers/Tokens; `0` for Orders/Crests/Tickets). |
| `tags` | `list[str]` | Sorted lowercase `snake_case` capability tags (e.g., `starter`, `rideline_g1`, `rideline_g2`, `persona_ride`, `triple_drive`, `sentinel`, `regalis_piece`, `aichi_icon`, `phantom`, `crimson_moon`). |
| `effects_lang` | `str` | Language summary of `effects`: `"id"`, `"en"`, `"jp"`, `"mixed(id+en)"`, `"short"`, or `"none"`. |
| `effects` | `list[str]` | List of verified card ability strings. Never invent or guess unverified effects. |
| `ruling_note` | `str \| null` | Optional official CR/errata note; otherwise `null`. |

---

## 3. STEP 3 — CONTROLLED VOCABULARIES & CLASSIFICATION RULES

### A. Allowed `type` Values (21 Controlled Strings)
Engine and heuristic checks rely on specific substrings inside `card_type` (`Unit`, `Order`, `Trigger`, `Sentinel`, `Regalis Piece`, `G Unit`, `Triple Drive`, `Ace Unit`, `High Beast`, `OverTrigger`, `Token`, `Crest`, `Ticket`). **ONLY** use values from this exact set:

- **Normal Units:** `"Normal Unit"`, `"Normal Unit (Sentinel)"`, `"Normal Unit (Ace Unit)"`, `"Normal Unit (Triple Drive)"`, `"Normal Unit (High Beast)"`
- **Trigger Units:** `"Trigger Unit (Critical)"`, `"Trigger Unit (Front)"`, `"Trigger Unit (Draw)"`, `"Trigger Unit (Heal)"`, `"Trigger Unit (OverTrigger)"` *(no space in `OverTrigger`!)*
- **G Units:** `"G Unit (Triple Drive)"`
- **Orders:** `"Normal Order"`, `"Normal Order (Regalis Piece)"`, `"Blitz Order"`, `"Blitz Order (Sentinel)"`, `"Blitz Order (Regalis Piece)"`, `"Blitz Order Ticket"`, `"Set Order"`
- **Specials / Tokens / Crests:** `"Token Unit"`, `"Token Set Order"`, `"Crest"`

> Put extra qualifiers (`starter`, `rideline_g1`, `rideline_g2`, `persona_ride`, `boost`, `intercept`, `aichi_icon`, `crimson_moon`, `unique_skill`) into **`tags`**, NOT into `type`.

### B. `clan_nation`, `nation`, `race`, & Folder Routing Rules
1. **Generic / All-Nations Staples MUST go to `data/cards/generic/`:**
   - **Cray Elemental** cards (e.g., `Elementaria Sanctitude`, Cray Elemental OverTriggers like `Valnaat`, `Idosfaro`, `Meridzanblia`, `Nyxlaszelia`): `clan_nation: "Cray Elemental"`, `nation: ["Generic"]`.
   - **Universal Orders / Regalis Pieces / Crests / Tickets** (e.g., `Energy Generator`, `Protection Twincast`, `Fire Regalis`, `Primordial Heartblaze`, `Wings of Bonds Guiding to Heaven`, `Ticket: Persona Shield`): `clan_nation: "Generic / All Nations"`, `nation: ["Generic"]`.
   - **NEVER** file a Generic/All-Nations card inside a specific nation folder just because it was imported from a decklist of that nation!
2. **Never Mix `race` into `clan_nation`:**
   - Wrong: `"clan_nation": "Keter Sanctuary / Angel"`
   - Right: `"clan_nation": "Keter Sanctuary"`, `"nation": ["Keter Sanctuary"]`, `"race": "Angel"`
3. **Preserve Official Clans Inside `clan_nation`:**
   - Encounter/Stride cards with official clan icons (e.g., `"Keter Sanctuary / Royal Paladin"`) **MUST** keep the clan in `clan_nation` because `core/models.py` (`is_royal_paladin_in_deck`) and `heuristics/base_policy.py` (`_SINGLE_CLAN_NAMES`) inspect it.
4. **Dual-Nation & Collab Ordering:**
   - Always place the Vanguard Nation first for collabs: `"Stoicheia / BanG Dream!"`, `"Brandt Gate / BanG Dream!"` (never `"BanG Dream! / Stoicheia"`).
5. **Exact Target File Path:**
   - Always save to `config.classify_card_target_path(card_data)` via `config.upsert_card(canonical_key, card_data)`.

### C. Strict Base Stat Rules
- **All Orders** (`Normal Order`, `Blitz Order`, `Set Order`, `Token Set Order`, `Blitz Order Ticket`) **MUST** have `"power": 0`, `"shield": 0`, `"critical": 0` — even if the Blitz Order grants +10,000/+15,000/+30,000 Power/Shield via its effect text.
- **No Mojibake:** Always read and write JSON files with `encoding="utf-8"` and `ensure_ascii=False`.

### D. Deck Profile & Metadata Rules (`data/decks/` & `data/metadata.json`)
1. Every profile in `data/decks/<archetype>.json` **MUST** have:
   - `"ride_deck"` with **exactly 4 cards**: `[starter, G1, G2, G3]` where `ride_deck[0] == starter`.
   - `"main_deck"` totaling **exactly 50 cards**.
   - Every referenced card (`starter`, `ride_deck`, `g_deck`, `main_deck`) existing in `db["cards"]` (either canonical key or registered alias).
2. If updating `altmile_tuning_1`..`altmile_tuning_5` in `data/decks/altmile.json`, keep the mirror files in `data/deck_tunings/altmile_tuning_1..5.json` 100% synced.
3. After adding new canonical cards or deck profiles, update `data/metadata.json` (`canonical_card_count`, `deck_profile_count`, `archetypes`, `last_updated`).

---

## 4. STEP 4 — MANDATORY VERIFICATION GATE

After adding or editing ANY card, deck profile, or alias, you **MUST** run and pass:

```bash
python -m unittest tests/test_database_integrity.py -v
```

And if any card type, nation, or deck profile used by policies changed, run the full regression gate:

```bash
python -m unittest discover -s tests -p "test_*.py"
```

---

## 5. FORBIDDEN ANTI-PATTERNS ("NEVER DO THIS")

- **NEVER** add a JP entry for a card that already exists under an EN key (or vice versa) — add it to `aliases` on the existing canonical entry.
- **NEVER** put Generic staples (Energy Generator, Regalis Pieces, Cray Elemental OverTriggers, Elementaria Sanctitude) inside nation folders like `stoicheia/`, `dragon_empire/`, or `dark_states/`.
- **NEVER** invent new free-form `type` strings (e.g., `"Trigger Unit (Over Trigger)"`, `"Normal Unit (Rideline G1)"`, `"Normal Unit (Triple Drive!!!)"`).
- **NEVER** put card `race` inside `clan_nation`.
- **NEVER** set non-zero `shield` or `power` on an Order card.
- **NEVER** write JSON with Windows default CP1252/Shift-JIS encoding (always `encoding="utf-8"`).
- **NEVER** leave `data/metadata.json` counts or `data/deck_tunings/` out of sync after modifying `data/cards/` or `data/decks/`.
