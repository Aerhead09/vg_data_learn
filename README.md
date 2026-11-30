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
│   └── specs/            # Plug-and-play FlexDeckSpec & built-in deck specs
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

## How the Genetic Algorithm Works

The optimizer in `ga/` solves constrained 50-card deck optimization under noisy Monte Carlo simulation fitness using a **deck-agnostic evolutionary pipeline** (`GenericGAOptimizer` + `TwoStageGAEvaluator`):

```mermaid
flowchart LR
    Init["Gen 0 Init<br/>(Diverse Warm-Start + Random)"] --> S1["Stage 1 Screening<br/>(Full Pop, CRN, 50/50 1st/2nd)"]
    S1 --> S2["Stage 2 Deep Validation<br/>(Top-K Candidates, +Matches)"]
    S2 --> Fit["Fitness Ranking<br/>(0.80 Mean WR + 0.20 Min WR)"]
    Fit --> Check{"Patience / Max Gens<br/>Reached?"}
    Check -- "No" --> Breed["Elitism (L1 >= 4) +<br/>Tournament + CX/Mut + Immigrants"]
    Breed --> Repair["Deterministic CR 4.59 Repair<br/>(+ Stock Caps & Grade Floors)"]
    Repair --> S1
    Check -- "Yes" --> Holdout["Out-of-Sample Holdout<br/>(Top-K Hall of Fame, Unseen Seed)"]
```

1. **Chromosome Representation & Deterministic Repair (`ga/base.py`, `ga/specs/`):**
   - Each individual encodes integer copy counts for evolvable `flex_genes` plus categorical slots (`OverTrigger`, `Regalis Piece`, and—when using a custom `BaseDeckSpec`—trigger ratios or sentinel splits).
   - Every candidate created by initialization, crossover, or mutation passes through `repair_chromosome()` so it strictly obeys **CR 4.59** legality (exact 50-card main deck, max 4 copies including Ride Deck, 1x OverTrigger, max 1x Regalis Piece, optional `--max-copies` physical stock caps, and per-grade curve floors).
2. **Heterogeneous Generation 0 Initialization:**
   - Existing profiles from `data/decks/<archetype>.json` are repaired and filtered by L1 card-count distance (`min_seed_distance=4`, capped by `max_seed_ratio`, default `0.40` unless overridden per spec) so near-clone lists cannot dominate the initial pool.
   - Remaining slots are filled with mutated seed neighbors, stratified `(OverTrigger, Regalis)` combinations (when enabled by a spec), and fresh uniform/prior-weighted random lists.
3. **Two-Stage Racing with Common Random Numbers (`ga/evaluator.py`):**
   - **Stage 1 (Screening):** Every individual in the population plays all opponents in the equal-weight Meta Gauntlet (`stage1_matches`, default `80` matches/opponent, configurable per spec or CLI) split strictly **50% Going First / 50% Going Second**. All candidates in a generation share identical CRN seed sequences, with signature-based caching (`_stage_cache`) and multiprocessing (`ProcessPoolExecutor`).
   - **Stage 2 (Deep Validation):** Only the **Top-K** Stage 1 candidates (`--top-k`, default `6`) receive extra simulation matches (`stage2_matches`, default `+220` matches/opponent) on a separate seed offset (`seed_base + 50000`), and Stage 1 + Stage 2 matchup statistics are merged before final ranking.
4. **Evolutionary Operators & Anti-Overfitting (`ga/optimizer.py`):**
   - **Diversity-Preserving Elitism:** Carries over the top `elitism_count` (`3`) individuals that remain at least `min_elite_distance=4` apart in L1 card distance.
   - **Selection, Crossover & Mutation:** Parents are chosen via tournament selection ($k=3$), combined with `crossover_rate=0.75` (50/50 blend or uniform gene inheritance + OT/Regalis inheritance), and perturbed via copy-swap mutations (`+1/-1` between flex slots + occasional OT/Regalis flips at `mutation_rate=0.30`).
   - **Immigrants, Seed Rotation & Hypermutation:** Each generation injects `immigrant_rate` (default `12%`, configurable per spec) uniform-explore random decks. Rotating CRN seeds (`--rotate-seeds`, enabled by default in `run_ga.py`) prevent seed memorization. If fitness plateaus for `patience // 2` generations, **hypermutation** activates (`0.55` mutation rate + `25%` fresh immigrants), followed by early stopping at `patience` stagnant generations.
   - **Out-of-Sample Holdout Validation:** At the end of evolution, the top structurally distinct Hall-of-Fame finalists (`--holdout-top-k 4`) are re-evaluated on an unseen holdout seed (`seed + 50_000_000`, default `400` matches/opponent) to log the `generalization_gap` and select the final champion.

---

## Fitness Function & Benchmark Summary

### Fitness Formula
`compute_aggregate_fitness` (`ga/evaluator.py`) evaluates each candidate against an equal-weight Meta Gauntlet using a risk-aware scalarized score:

$$\text{Fitness} = (1 - w_{\min}) \cdot \overline{\text{WR}} + w_{\min} \cdot \min_{i}(\text{WR}_i)$$

- $\overline{\text{WR}}$ (`mean_wr`): unweighted mean win rate across all gauntlet opponents.
- $\min_i(\text{WR}_i)$ (`min_wr`): worst-case win rate among all gauntlet opponents.
- $w_{\min}$ (`--min-wr-weight`, default `0.20`): penalizes fragile builds that farm favorable matchups while collapsing against top meta threats (`0.80 * Mean WR + 0.20 * Min WR`).

### Representative Optimization Results (`reports/`)

Across the reference GA runs stored in `reports/`, fitness scales consistently across both **flex-pool** and **full-chromosome** search spaces:

| Optimization Mode | Evaluation Setup | Baseline Fitness | Post-GA Fitness | Mean WR | Min WR |
|---|---|---:|---:|---:|---:|
| **Flex-Pool GA** *(unconstrained & stock-capped)* | 7-deck gauntlet (`300`–`400` matches/opp) | — | **56.31% – 56.92%** | 59.82% – 61.90% | 37.00% – 42.25% |
| **Flex-Pool GA** *(Out-of-Sample Holdout)* | 11-deck full field (`7` train + `4` unseen, `1,000` matches/opp) | — | **57.62% – 58.06%** | 62.75% | 37.10% – 39.30% |
| **Full-Chromosome GA** *(Triggers + Sentinels + Flex)* | 13-deck post-audit holdout (`7` train + `6` unseen, `200` matches/opp) | **18.23%** *(21.04% mean WR)* | **43.16% – 44.95%** | 48.08% – 50.31% | 23.50% |

> Detailed per-generation logs and matchup breakdowns are archived in [`reports/`](reports/).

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
If you want to evolve non-standard dimensions (such as trigger ratios, sentinel counts, or custom legality constraints), subclass `ga.BaseDeckSpec`, implement its chromosome/operator hooks, and call `register_spec(YourDeckSpec())` in `ga/registry.py`.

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

The current architecture uses a **deck-agnostic Two-Stage CRN Genetic Algorithm** for 50-card composition and **deterministic heuristics** for in-game actions. Planned algorithmic upgrades—targeted directly at current simulation-cost, scalarization, and fixed-policy bottlenecks while remaining CPU-feasible without heavy GPU deep RL—include:

1. **Surrogate-Assisted GA (Tabular ML):** Train a lightweight **Random Forest / LightGBM** surrogate model on static deck features (grade curves, trigger ratios, role counts) and historical `reports/*_history.json` runs to pre-screen weak candidates before spending Stage 1/Stage 2 Monte Carlo simulations.
2. **Multi-Objective Evolutionary Optimization (NSGA-II):** Replace fixed scalarized fitness (`0.80 * mean_wr + 0.20 * min_wr`) with Pareto-front optimization across `(mean_wr, min_wr)`—and optionally Going-First/Second balance—to expose the trade-off between average win rate and worst-case matchup resilience.
3. **Parameterized Heuristic Tuning & Co-Evolution:** Expose hardcoded scoring weights and guard/discard thresholds in `heuristics/` as tunable vectors optimized via **Optuna (TPE)**, **CMA-ES**, or **co-evolution** alongside decklists so deck changes and piloting policy adapt together.
4. **Shallow Lookahead Search (ISMCTS / Rollouts):** Add 1–2 turn *Information Set Monte Carlo Tree Search* selectively on high-impact phases (**Battle Phase** attack sequencing & **Guard Step**), paired with a lightweight tabular value function `V(state)` trained on per-turn simulation logs.
5. **Continuous Meta Database Expansion:** Periodically add new competitive archetypes, `FlexDeckSpec` GA targets, and card sets as the format evolves.

---

## License & Disclaimer

- **Source Code License:** Released under the **MIT License** (see [LICENSE](LICENSE)).
- **IP Disclaimer:** This is an unofficial, non-commercial educational and research simulation project. *Cardfight!! Vanguard*, card names, and official game rules are trademarks and copyrights of **Bushiroad**. No official card artwork or rulebook PDFs are redistributed in this repository.
