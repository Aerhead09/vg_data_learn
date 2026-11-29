# Cardfight!! Vanguard Simulator & Deck Optimization Framework

A deterministic **Cardfight!! Vanguard (D-Standard)** simulation engine, modular phase-based heuristic AI framework, Monte Carlo matchup evaluator, and constrained **Genetic Algorithm (GA)** decklist optimizer written in Python.

Designed to solve combinatorial deck-building and sequential decision-making problems under hidden information, strict game rules (**CR 4.59**), and noisy simulation fitness—all runnable efficiently on a standard CPU.

---

## Key Features

- **Deterministic State-Machine Engine (`core/`):** Models full turn sequences (Stand, Draw, Ride/Stride, Main, Battle, Guard, End), zones, triggers, orders, and per-card telemetry (`CardTelemetry`).
- **Modular Phase-Based Heuristic Policies (`heuristics/`):** Stateless mixin architecture (`mulligan_and_discard`, `ride_and_stride`, `main_phase`, `battle_phase`, `guard_and_defense`) cleanly isolated per archetype.
- **Variance-Reduced Monte Carlo Harness (`runners/`):** Head-to-head evaluation between any two deck profiles with strict 50/50 Going First/Second splits, confidence intervals, card telemetry aggregation, and automated Excel reporting.
- **Constrained Genetic Algorithm Optimization (`ga/`, `ga_draconis/`):**
  - Enforces strict deck legality and optional physical card stock limits (`--max-copies`).
  - Uses **Common Random Numbers (CRN)** and **Two-Stage Racing** to cut simulation cost while reducing evaluation noise.
  - Built-in anti-overfitting controls: population diversity distance, hypermutation on stagnation, equal-weight Meta Gauntlet, and **Out-of-Gauntlet Holdout Validation**.
  - Ships with working reference GA setups that can be extended to any deck archetype by defining a target gene space and constraints.
- **Automated Validation Gate (`tests/`):** 240 passing unit, mechanics, legality, GA, and database integrity tests.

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

> **Meta Expansion Policy:** The deck pool is actively expandable. Whenever an interesting or competitive archetype emerges in the format, it can be added cleanly as a modular database entry + policy mixin without modifying the core engine.

---

## Project Structure

```text
.
├── core/                 # Deterministic Vanguard game engine, data models & orchestrator
├── heuristics/           # BaseDeckPolicy & modular phase-mixin policies per archetype
├── ga/                   # Constrained Genetic Algorithm optimizer (CRN + Two-Stage Racing)
├── ga_draconis/          # Secondary reference GA implementation for another archetype
├── runners/              # Monte Carlo match runner & Excel workbook reporter
├── data/                 # Modular JSON database (cards/, decks/, deck_tunings/, rulings.json)
├── scripts/benchmarks/   # Ad-hoc matchup and multi-deck benchmark scripts
├── strategy/             # Architecture specs (EngineAPI, DatabaseGuide, Harness, GA notes)
├── tests/                # 240 automated unit, legality, mechanics & DB integrity tests
├── config.py             # Central configuration & modular CardDatabaseMap loader
├── run.py                # Main CLI for arbitrary head-to-head Monte Carlo simulations
├── run_ga.py             # Reference CLI runner for constrained GA deck optimization
└── run_ga_draconis.py    # Secondary reference GA CLI runner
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

### 4. Run Constrained GA Deck Optimization
The GA runners accept custom population size, generation count, match budgets, opponent lists, and card copy limits:
```bash
# Example: constrained GA evolution against a custom meta field
python run_ga.py \
  --pop-size 24 --generations 12 --patience 6 \
  --stage1-matches 80 --stage2-matches 220 --top-k 6 \
  --workers 8 \
  --max-copies "<Card Name>=2"

# See all configurable flags (opponents, mutation/hypermutation rates, holdout validation, etc.)
python run_ga.py --help
```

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

The current architecture uses **Genetic Algorithms** for deck composition and **deterministic heuristics** for in-game actions. Planned engineering & algorithmic upgrades (designed to remain CPU-feasible without heavy GPU deep RL) include:

1. **Deck-Agnostic Generic GA Framework:** Unify the GA package so optimizing any supported archetype only requires a declarative gene-space config rather than a separate package per deck.
2. **Surrogate-Assisted GA (Tabular ML):** Train a lightweight **Random Forest / LightGBM** surrogate model on static deck features to pre-screen GA candidates before running expensive Monte Carlo simulations.
3. **Multi-Objective Evolutionary Optimization (NSGA-II):** Replace fixed scalarized fitness (`mean_wr` + `min_wr` weight) with Pareto-front optimization to expose the trade-off between average win rate and worst-case matchup resilience.
4. **Parameterized Heuristic Tuning:** Expose hardcoded scoring weights and guard/discard thresholds in `heuristics/` as tunable vectors optimized via **Optuna (TPE)**, **CMA-ES**, or **co-evolution** alongside decklists.
5. **Shallow Lookahead Search (ISMCTS / Rollouts):** Add 1–2 turn *Information Set Monte Carlo Tree Search* selectively on high-impact phases (**Battle Phase** attack sequencing & **Guard Step**), paired with a lightweight tabular value function `V(state)` trained on per-turn simulation logs.
6. **Continuous Meta Database Expansion:** Periodically add new competitive archetypes and card sets as the format evolves.

---

## License & Disclaimer

- **Source Code License:** Released under the **MIT License** (see [LICENSE](LICENSE)).
- **IP Disclaimer:** This is an unofficial, non-commercial educational and research simulation project. *Cardfight!! Vanguard*, card names, and official game rules are trademarks and copyrights of **Bushiroad**. No official card artwork or rulebook PDFs are redistributed in this repository.
