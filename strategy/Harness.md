# SIMULATION HARNESS & TEST FIXTURE SPECIFICATION
**Engine Standard:** Bushiroad Comprehensive Rules ver. 4.59  
**Harness Entrypoint:** `runners/match_runner.py`  
**Test Suite Standard:** Python `unittest` (`tests/test_<deck_name>_legality.py`)

---

## 1. SIMULATION HARNESS SPECIFICATION (S2)

The Monte Carlo simulation harness executes high-volume, reproducible, statistically rigorous head-to-head deck matchups.

### A. Harness Architecture & Call Chain
```text
runners/match_runner.py: run_matchup(deck1_key, deck2_key, total_matches=1000, seed_base=42)
  │
  ├─ 1. Load Profiles & Database: config.load_card_database()
  │     └─ Verify deck1_key and deck2_key exist in db["deck_profiles"]
  │
  ├─ 2. Stage 1: Half Matches (500 matches)
  │     ├─ P1 (First)  = Deck 1 (Instantiates Deck1Policy via create_deck_policy)
  │     ├─ P2 (Second) = Deck 2 (Instantiates Deck2Policy via create_deck_policy)
  │     └─ Loop g_idx = 1..500:
  │           ├─ Seed: seed = seed_base + g_idx (e.g. 42 + 1 = 43)
  │           ├─ Engine: VanguardGameEngine(deck1_key, deck2_key, seed=seed, verbose=False)
  │           ├─ Orchestrator: HeuristicPolicyEngine(engine)
  │           └─ Winner: orchestrator.run_full_game()
  │
  ├─ 3. Stage 2: Half Matches (500 matches) - Fair Side Swap
  │     ├─ P1 (First)  = Deck 2 (Deck2Policy)
  │     ├─ P2 (Second) = Deck 1 (Deck1Policy)
  │     └─ Loop g_idx = 501..1000:
  │           ├─ Seed: seed = seed_base + g_idx
  │           └─ Winner: orchestrator.run_full_game()
  │
  └─ 4. Aggregation & Reporting
        ├─ Win rates: Overall, Going First, Going Second
        ├─ 95% Confidence Interval: calculate_margin_of_error(wins, total)
        ├─ Card Telemetry: merge_telemetries() aggregated per card
        ├─ Export: runners/excel_reporter.py -> reports/<deck1>_vs_<deck2>.xlsx
        └─ Return summary dictionary
```

### B. Opponent Policy Resolution
- In all simulations, the opponent is **NOT** a random agent or dummy player.
- The opponent policy is automatically resolved from `card_database.json["deck_profiles"][opp_profile_key]["policy"]` through `heuristics.create_deck_policy(game, opp_player)`.
- If testing against a vanilla or baseline profile, select an existing meta profile (e.g. `altmile_tuning_1_preconstruct`, `varga_fated_dzbt01`, `chronojet_dzbt16`).

### C. Seeding & Reproducibility Guarantee
- Every match is seeded deterministically using `seed = seed_base + g_idx`.
- Given the same `seed_base` (default: `42`), the exact sequence of 1,000 matches will produce identical card draws, drive checks, damage checks, and decisions.
- Unseeded RNG, Python `hash()`, `id()`, and system clock calls are **strictly forbidden** inside policies to preserve this guarantee.

### D. Output Report Structure
```python
{
    "deck1_key": "altmile_tuning_1_preconstruct",
    "deck1_label": "Tuned Altmile (Tuning 1 Pre-Construct)",
    "deck2_key": "lubna_santhi_2f596g",
    "deck2_label": "Ghost meets Gal (Lubna & Santhi 2F596G)",
    "total_matches": 1000,
    "half_matches": 500,
    "duration_seconds": 22.85,
    "d1_first_wins": 312,
    "d1_second_wins": 262,
    "total_d1_wins": 574,
    "total_d2_wins": 426,
    "d1_overall_wr": 0.574,
    "d2_overall_wr": 0.426,
    "margin_of_error_95": 0.0306,  # 57.4% +/- 3.06%
    "avg_turns": 10.54,
    "d1_telemetry": { "<card_name>": CardTelemetry(...) },
    "d2_telemetry": { "<card_name>": CardTelemetry(...) },
    "match_logs": [ ... ]
}
```

---

## 2. DETERMINISTIC TEST FIXTURE SPECIFICATION (A4)

Unit tests must never rely on full 30-turn match simulations. Use this standardized fixture pattern to instantiate deterministic, isolated player states for fast unit testing.

### A. Minimal Game & PlayerState Test Factory
```python
import unittest
from core.engine import VanguardGameEngine
from core.models import CardInstance, UnitState, PlayerState
from heuristics.lubna_policy import LubnaPolicy

class BasePolicyTestCase(unittest.TestCase):
    def setUp(self):
        # 1. Initialize engine with fixed seed and silent output
        self.game = VanguardGameEngine(
            p1_profile="altmile_tuning_1_preconstruct",
            p2_profile="lubna_santhi_2f596g",
            seed=42,
            verbose=False,
        )
        self.p = self.game.p2
        self.opp = self.game.p1
        self.policy = LubnaPolicy(self.game)

    def create_mock_card(
        self,
        name: str = "Mock Unit",
        grade: int = 2,
        power: int = 10000,
        shield: int = 5000,
        card_type: str = "Normal Unit",
        clan: str = "Lyrical Monasterio",
        is_sentinel: bool = False,
    ) -> CardInstance:
        """Creates a standalone mock CardInstance with a unique UID."""
        self._uid_counter = getattr(self, "_uid_counter", 9000) + 1
        return CardInstance(
            uid=self._uid_counter,
            name=name,
            base_grade=grade,
            base_power=power,
            base_shield=shield,
            card_type=("Normal Unit (Sentinel)" if is_sentinel else card_type),
            clan_nation=clan,
        )

    def place_mock_unit(self, p: PlayerState, card: CardInstance, slot: str) -> UnitState:
        """Places a unit directly on a circle without side-effects."""
        unit = UnitState(card=card, circle=slot, rested=False)
        if slot == "VC":
            p.vc = unit
        else:
            p.rc[slot] = unit
        return unit
```

### B. Example Test: Verifying Main Phase Preconditions
```python
def test_lubna_seek_mate_cost_guard(self):
    """Validates that Lubna does NOT activate Seek Mate if Soul < 1 or EB < 5."""
    # Build minimal state:
    self.p.energy = 4  # Need 5
    self.p.soul = []   # Need 1
    self.p.vc = self.place_mock_unit(self.p, self.create_mock_card("Lubna", 3, 13000), "VC")
    self.opp.vc = self.place_mock_unit(self.opp, self.create_mock_card("Opponent VG", 3, 13000), "VC")
    
    # Execute Main Phase
    self.policy.execute_main_phase(self.p)
    
    # Assert Seek Mate was guarded and not executed
    self.assertFalse(self.p.is_in_legion, "Seek Mate must abort when energy < 5!")
```

---

## 3. AUTOMATED 6-GATE SMOKE GATE SPEC (`tests/test_<deck_name>_legality.py`)

Before running a 1,000-match Monte Carlo simulation, create `tests/test_<deck_name>_legality.py` and ensure all 6 gates pass:

```python
# Gate 1: [API & Size Gate]
# - All policy mixin files in heuristics/<deck_name>/ must be <= 10 KB (approx <= 300 lines).
# - Zero calls to unmodeled engine methods (e.g. no can_pay_cb without checking face_up damage).

# Gate 2: [CR 4.59 Legality Gate]
# - D-Legion drops contain at least 2 triggers and 2 normals.
# - Order Limit: orders_played_this_turn never exceeds order_limit_this_turn.
# - Persona Shield ticket is NEVER discarded for Ride Deck or card skills.
# - Intercept from Rest state is properly recognized as legal.

# Gate 3: [Sentinel Gate]
# - Sentinel units (c.is_sentinel == True) are NEVER called to RC as beater bodies.
# - Telemetry record for sentinels: called_to_rc == 0.

# Gate 4: [Board Symmetry Gate]
# - Back-row loops and booster logic always iterate over ("BL", "BC", "BR").
# - Center-back ("BC") is never omitted from booster evaluations.

# Gate 5: [Shuffle & Determinism Gate]
# - Every card search or extraction from p.deck calls self.game.rng.shuffle(p.deck).
# - Zero usage of Python set iteration, time.time(), id(), or unseeded random.

# Gate 6: [Loop Bound Gate]
# - Phase loops terminate cleanly within MAX_MAIN_ACTIONS (12) and MAX_ATTACKS_PER_TURN (6).
# - Infinite loop detection: break if an action iteration yields zero state mutations.
```
