# Cardfight!! Vanguard Simulator & Deck Optimization Framework

A deterministic **Cardfight!! Vanguard (D-Standard)** simulation engine, modular phase-based heuristic AI framework, Monte Carlo matchup evaluator, and **deck-agnostic constrained Genetic Algorithm (GA)** optimizer written in Python.

Designed to solve combinatorial deck-building and sequential decision-making problems under hidden information, strict game rules (**CR 4.59**), and noisy simulation fitness—all runnable efficiently on a standard CPU.

---

## Key Features

- **Deterministic State-Machine Engine (`core/`):** Models full turn sequences (Stand, Draw, Ride/Stride, Main, Battle, Guard, End), zones, triggers, orders, and per-card telemetry (`CardTelemetry`).
- **Modular Phase-Based Heuristic Policies (`heuristics/`):** Stateless mixin architecture (`mulligan_and_discard`, `ride_and_stride`, `main_phase`, `battle_phase`, `guard_and_defense`) cleanly isolated per archetype.
- **Variance-Reduced Monte Carlo Harness (`runners/`):** Head-to-head evaluation between any two deck profiles with strict 50/50 Going First/Second splits, confidence intervals, card telemetry aggregation, and automated Excel reporting.
- **Deck-Agnostic Constrained Genetic Algorithm (`ga/`):**
  - Single shared `TwoStageGAEvaluator` (Common Random Numbers + Two-Stage Racing + multiprocessing) and `GenericGAOptimizer` for **any** deck archetype.
  - Plug-and-play **`FlexDeckSpec`** lets you configure a new deck GA in ~25 lines without duplicating optimizer/evaluator boilerplate (or subclass **`BaseDeckSpec`** for custom trigger/sentinel evolution).
  - Enforces strict CR 4.59 deck legality and optional physical card stock caps (`--max-copies`).
  - Built-in anti-overfitting controls: population diversity distance, hypermutation on stagnation, equal-weight Meta Gauntlet, rotating CRN seeds, and **Out-of-Gauntlet Holdout Validation**.
- **Automated Validation Gate (`tests/`):** 240+ automated unit, mechanics, legality, GA framework, and database integrity tests.

---

## Supported Decks & Meta Field

The simulator currently supports **15 deck archetypes (55 deck profiles)** across all 6 nations, all usable as either subject or opponent in head-to-head and gauntlet evaluations:

| Nation | Supported Archetypes |
|---|---|
| **Keter Sanctuary** | Blue Sky Knight, Altmile; Liael=Draconis; Rezael Veritas; Aichi Icon |
| **Dragon Empire** | Varga Dragres "Tensei"; Dragonic Overlord; Bavsargra Aksayya; Nirvana Bagarvan; Lisciafael 'Fantome' |
| **Dark States** | Chronojet Dragon; Liael=Odium |
| **Brandt Gate** | Seraph Purelight (Prison) |
| **Stoicheia** | Estacion "Kachidoki"; Zerith Mirazh |
| **Lyrical Monasterio** | Ghost meets Gal (Lubna & Santhi) |

> **Meta Expansion Policy:** The deck pool is actively expandable. Whenever an interesting or competitive archetype emerges in the format, it can be added cleanly as a modular database entry + policy mixin + GA spec without modifying the core engine.

---

## Project Structure

```text
.
├── core/                 # Deterministic Vanguard game engine, data models & orchestrator
├── heuristics/           # BaseDeckPolicy & modular phase-mixin policies per archetype
├── ga/                   # Unified deck-agnostic Genetic Algorithm framework
│   ├── base.py           # BaseDeckSpec interface & GeneSpec dataclass
│   ├── evaluator.py      # Shared TwoStageGAEvaluator (CRN + Two-Stage Racing)
│   ├── optimizer.py      # Shared GenericGAOptimizer & history/profile persistence
│   ├── registry.py       # Central target registry for `--target <name>`
│   └── specs/            # Plug-and-play FlexDeckSpec & built-in deck adapters
├── ga_draconis/          # Trigger+Sentinel+Flex chromosome & operators (used via DraconisDeckSpec)
├── runners/              # Monte Carlo match runner & Excel workbook reporter
├── data/                 # Modular JSON database (cards/, decks/, deck_tunings/, rulings.json)
├── scripts/benchmarks/   # Ad-hoc matchup and multi-deck benchmark scripts
├── strategy/             # Architecture specs (EngineAPI, DatabaseGuide, Harness, GA notes)
├── tests/                # Automated unit, legality, mechanics, GA & DB integrity tests
├── config.py             # Central configuration & modular CardDatabaseMap loader
├── run.py                # Main CLI for arbitrary head-to-head Monte Carlo simulations
└── run_ga.py             # Unified CLI runner for any registered GA target (`--target`)
```

---

## Quick Start

### 1. Installation
Python **3.10+** is recommended. External dependencies are minimal:
```bash
pip install -r requirements.txt
```

### 2. Verify Installation (Run Tests)
```bash
python -m unittest discover -s tests -p "test_*.py"
```

### 3. Run Head-to-Head Simulations (`run.py`)
```bash
# List all available deck profiles
python run.py --list-decks

# Simulate any two deck profiles head-to-head (50% Going 1st / 50% Going 2nd)
python run.py --deck1 <deck_profile_1> --deck2 <deck_profile_2> --matches 1000 --seed 42
```

### 4. Run Genetic Algorithm Deck Optimization (`run_ga.py`)
```bash
# List all registered GA target specs
python run_ga.py --list-targets

# Run constrained GA evolution on any registered target
python run_ga.py \
  --target <target_name> \
  --pop-size 24 --generations 12 --patience 6 \
  --stage1-matches 80 --stage2-matches 220 --top-k 6 \
  --workers 8 \
  --max-copies "<Card Name>=2"

# See all configurable flags (opponents, mutation/hypermutation, holdout validation, etc.)
python run_ga.py --help
```

---

## Creating a GA for Any New Deck

Because the evaluator (`TwoStageGAEvaluator`) and evolutionary loop (`GenericGAOptimizer`) are completely deck-agnostic, adding GA optimization for another archetype requires **zero duplicated engine code**.

### Option A: Quick Setup via `FlexDeckSpec` (~25 lines)
For decks where triggers/sentinels are fixed and you want to evolve flex slots, OverTrigger, and Regalis Piece:

1. Create a spec file under `ga/specs/<your_deck>.py`:
   ```python
   from ga import FlexDeckSpec, GeneSpec

   def build_varga_spec() -> FlexDeckSpec:
       return FlexDeckSpec(
           name="varga",
           display_name='Varga Dragres "Tensei"',
           archetype="varga",  # Matches data/decks/varga.json & VargaPolicy
           starter="<Starter Card Name>",
           ride_deck=("<G1 Ride>", "<G2 Ride>", "<G3 Ride>"),
           fixed_core={
               "<Critical Trigger>": 8,
               "<Front/Draw Trigger>": 3,
               "<Heal Trigger>": 4,
               "<Sentinel PG>": 3,
               "<Elementaria Sanctitude>": 1,
           },
           overtrigger_choices=("<OT Choice 1>", "<OT Choice 2>"),
           regalis_choices=("<Regalis 1>", "<Regalis 2>", None),
           flex_genes=(
               GeneSpec("<Core Persona VG>", min_copies=2, max_copies=3, grade=3, ride_deck_copies=1, prior_weight=5),
               GeneSpec("<Flex Attacker>", min_copies=0, max_copies=4, grade=2, prior_weight=4),
               GeneSpec("<Flex Booster>", min_copies=0, max_copies=4, grade=1, prior_weight=3),
               # ... add remaining candidate cards in the flex pool
           ),
           default_opponents=("rezael_veritas", "zerith_mirazh", "liciafell_1zqj8c", "seraph_snow_wet16"),
           min_grade_floors={1: 6, 2: 6},  # Optional minimum curve guards
       )
   ```
2. Register it in `ga/registry.py`:
   ```python
   from ga.specs.varga import build_varga_spec
   register_spec(build_varga_spec())
   ```
3. Run it immediately from the unified CLI:
   ```bash
   python run_ga.py --target varga --pop-size 24 --generations 15 --workers 8
   ```

### Option B: Custom Chromosome via `BaseDeckSpec`
If you want to evolve non-standard dimensions (such as trigger ratios, sentinel counts, or custom legality constraints—similar to `ga/specs/liael_draconis.py`), subclass `ga.BaseDeckSpec`, implement its chromosome/operator hooks, and call `register_spec(YourDeckSpec())` in `ga/registry.py`.

---

## Adding New Cards & Meta Decks to the Database

The database follows a strict **One Physical Card = One Canonical Entry** governance protocol (see [DatabaseGuide.md](strategy/DatabaseGuide.md) for the full 19-field v2.0 schema):

1. **Check for Existing Entries First** (avoid duplicates across EN/JP names or reprints):
   ```python
   import config
   db = config.load_card_database()
   print(db["cards"].search("Card Name or Set Code"))
   ```
   - If the card already exists under another language or reprint set code, enrich its `aliases` / `print_codes` instead of creating a duplicate.
2. **Insert Standardized Card Data:**
   - Add new cards into `data/cards/<nation>/<category>.json` (`normal_units`, `triggers`, `sentinels`, `normal_orders`, `blitz_orders`, `set_orders`, `specials`) using `config.upsert_card(...)` or the 19-field schema.
3. **Register Deck Profile & Policy (for a new meta archetype):**
   - Add the deck profile to `data/decks/<archetype>.json`.
   - Implement its modular phase mixins under `heuristics/<archetype>/` following [EngineAPI.md](strategy/EngineAPI.md).
   - Add a legality & mechanics test suite under `tests/test_<archetype>_legality.py`.
4. **Run the Enforcement Gate:**
   ```bash
   python -m unittest tests/test_database_integrity.py -v
   python -m unittest discover -s tests -p "test_*.py"
   ```

---

## Future Roadmap

The current architecture uses a **deck-agnostic Genetic Algorithm** for deck composition and **deterministic heuristics** for in-game actions. Planned algorithmic upgrades (designed to remain CPU-feasible without heavy GPU deep RL) include:

1. **Surrogate-Assisted GA (Tabular ML):** Train a lightweight **Random Forest / LightGBM** surrogate model on static deck features to pre-screen GA candidates before running expensive Monte Carlo simulations.
2. **Multi-Objective Evolutionary Optimization (NSGA-II):** Replace fixed scalarized fitness (`mean_wr` + `min_wr` weight) with Pareto-front optimization to expose the trade-off between average win rate and worst-case matchup resilience.
3. **Parameterized Heuristic Tuning:** Expose hardcoded scoring weights and guard/discard thresholds in `heuristics/` as tunable vectors optimized via **Optuna (TPE)**, **CMA-ES**, or **co-evolution** alongside decklists.
4. **Shallow Lookahead Search (ISMCTS / Rollouts):** Add 1–2 turn *Information Set Monte Carlo Tree Search* selectively on high-impact phases (**Battle Phase** attack sequencing & **Guard Step**), paired with a lightweight tabular value function `V(state)` trained on per-turn simulation logs.
5. **Continuous Meta Database Expansion:** Periodically add new competitive archetypes, GA specs, and card sets as the format evolves.

---

## License & Disclaimer

- **Source Code License:** Released under the **MIT License** (see [LICENSE](LICENSE)).
- **IP Disclaimer:** This is an unofficial, non-commercial educational and research simulation project. *Cardfight!! Vanguard*, card names, and official game rules are trademarks and copyrights of **Bushiroad**. No official card artwork or rulebook PDFs are redistributed in this repository.
