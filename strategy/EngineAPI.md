# ENGINE API, DATA MODELS & ORCHESTRATION SPECIFICATION
**Engine Standard:** Bushiroad Comprehensive Rules ver. 4.59  
**Source Code Baseline:** `core/engine.py`, `core/models.py`, `core/orchestrator.py`  
**Reference Document for:** `heuristics/<deck_name>/` Modular Policy Mixins

---

## 1. TURN PHASE SEQUENCE & ENGINE CALL ORDER (S1 & S3)

The simulation engine (`core/orchestrator.py` via `HeuristicPolicyEngine`) drives all phases deterministically. The policy never executes phases out of sequence.

### A. Global Turn Flow & Policy Hook Call Order
```text
Game Start:
  ├─ Draw 5 Opening Cards
  └─ perform_mulligan() ──────────────► pol.select_mulligan_keeps(p)

Turn Loop (Turns 1..N until win/deck-out/turn cap):
  ├─ [9.2] STAND PHASE (Engine automatic: stands all units unless cannot_stand)
  ├─ [9.3] DRAW PHASE  (Engine automatic: draw 1 card)
  ├─ [9.6] RIDE PHASE  ────────────────► pol.execute_ride_phase(p, vg_grade_start)
  │     ├─ Normal Ride from Ride Deck ─► pol.choose_discard_card(p, for_stride=False)
  │     │                             └► pol.on_ride_deck_discard(p, disc)
  │     ├─ On-Ride AUTO Triggers ─────► pol.on_ride(p, old_vg, new_vg)
  │     ├─ G3+ Normal Ride from Hand ─► pol.execute_g3_plus_normal_ride(p)
  │     └─ Stride Step (if applicable) ─► pol.execute_stride_step(p)
  ├─ [9.9] MAIN PHASE (Called ONCE) ───► pol.execute_main_phase(p)
  │     ├─ Call units to RC ───────────► pol.on_place_rc_deck(p, unit, from_hand)
  │     ├─ Play Normal Orders (Limit: 1/turn)
  │     └─ Activate ACT / Ignition skills
  ├─ [9.10] BATTLE PHASE (Turn 2+ only) ─► while not check_timing():
  │     ├─ Pick Next Attacker ────────► pol.pick_next_attacker_slot(p) -> "FL"|"FR"|"VC"|None
  │     │   (If None -> Exit Battle Phase)
  │     ├─ 10.4 Attack Step ──────────► pol.should_boost_attack(p, slot, atk, booster)
  │     │                             └► pol.resolve_on_attack(...) -> pol.on_attack_deck(...)
  │     ├─ 10.5 Guard Step (Defender) ─► def_pol.on_when_vg_attacked_auto(...)
  │     │     ├─ Blitz Orders ─────────► def_pol.choose_discard_card(...) [if cost]
  │     │     ├─ Sentinels (PG) ───────► def_pol.choose_discard_card(...) [if cost]
  │     │     ├─ Intercepts ───────────► def_pol.should_preserve_intercept(...)
  │     │     ├─ Hand Guards ──────────► def_pol.should_preserve_in_hand_for_guard(...)
  │     │     └─ GC Placement Costs ───► def_pol.pay_special_gc_cost_on_place(...)
  │     ├─ 10.6 Drive Step ───────────► Engine automatic: perform_drive_check()
  │     ├─ 10.7 Damage Step ──────────► Engine automatic: inflict_damage() if hit
  │     └─ 10.8 Close Step ───────────► pol.resolve_end_of_battle(...) -> pol.on_end_of_battle_deck(...)
  └─ [9.11] END PHASE ────────────────► Engine automatic:
        ├─ Return G-Unit to G-Zone face up (Restore Heart to VC)
        ├─ Reset turn buffs (power_turn=0, crit_turn=0, drive_turn=0)
        ├─ Clear used_1_per_turn flags
        └─ Check Extra Turn abilities (e.g., Liael=Odium Divine Skill)
```

### B. Phase Sequence & Engine Hook Contract Table

| Phase / Step | Engine Trigger & Action | Policy Hook Invoked | State Guaranteed Valid Before Hook |
| :--- | :--- | :--- | :--- |
| **Mulligan** | Game setup; draws 5 cards. | `select_mulligan_keeps(p)` | `len(p.hand) == 5`, `len(p.deck) == 45`. |
| **Stand Phase** | `tp.vc.rested = False`; standing RGs un-rested. | *None (Engine Automatic)* | All valid units are standing. |
| **Draw Phase** | `self.game.draw_cards(tp, 1)`. | *None (Engine Automatic)* | Top card of deck moved to hand. |
| **Ride Phase** | Evaluates Ride Deck & hand rides. | `choose_discard_card(p, for_stride=False)`<br>`on_ride_deck_discard(p, disc)`<br>`on_ride(p, old_vg, new_vg)`<br>`execute_g3_plus_normal_ride(p)` | `p.vc` contains current Vanguard; `p.ride_deck` contains available higher-grade rideline units. |
| **Main Phase** | `execute_main_phase(p)` called **exactly once** per turn. | `execute_main_phase(p)`<br>`on_place_rc_deck(p, u, from_hand)` | `self.game.phase == "MAIN"`; Energy Generator has already ticked energy; turn draw completed. |
| **Battle: Select**| Engine runs attack loop. | `pick_next_attacker_slot(p)` | Standing units on `"FL"`, `"FR"`, `"VC"` ready; returns slot name or `None` to stop. |
| **Battle: Boost** | Engine detects rear-unit in column. | `should_boost_attack(p, slot, atk, booster)` | Both attacker and booster are valid; `self.game.can_unit_boost(p, booster)` is `True`. |
| **Battle: On-Atk**| Attacker & booster rested. | `on_attack_deck(p, opp, atk, booster)` | Attacking power/crit not yet finalized; auto-skills can buff `power_turn` or `power_battle`. |
| **Guard: Defend** | Defender's guard sequence begins. | `on_when_vg_attacked_auto(def_p, atk_p, atk_u, atk_pow, cur_def_pow)` | Attack stats finalized; defender can activate Drop/Soul auto skills (Whitfred, Gallatin). |
| **Guard: Pres.**  | Defender computes needed shield. | `should_preserve_intercept(...)`<br>`should_preserve_in_hand_for_guard(...)` | Intercept units & hand units enumerated; hook returns `True` to protect cards from being spent. |
| **Guard: Discard**| Sentinel or Blitz Order played with discard cost. | `choose_discard_card(p, for_stride=False, is_guard_step=True)` | Discard candidate must not be Persona Shield ticket or required combo piece. |
| **Drive Step** | `self.game.perform_drive_check(p, drive_count)`. | *None (Engine Automatic)* | Revealed triggers resolve automatically to units via engine heuristics. |
| **Damage Step** | Power compared; `inflict_damage()` if hit. | *None (Engine Automatic)* | Damage check loop executed; triggers resolve automatically. |
| **Close Step** | Guardian circle cleared to Drop. | `on_end_of_battle_deck(p, atk, booster, back_slot)` | Battle completed; temporary battle buffs cleared after hook returns. |
| **End Phase** | G-Unit returns; turn flags cleared. | *None (Engine Automatic)* | Reset of `power_turn`, `orders_played_this_turn`, `used_1_per_turn`. |

### C. Trigger & Drive / Damage Check Specification (S3)
> [!IMPORTANT]
> **The game engine handles all trigger resolutions automatically.** Policy mixins **DO NOT** and **CANNOT** intercept drive checks, damage checks, or trigger allocation decisions.
- **Drive Check:** `self.game.perform_drive_check(p, drive_count)` pops the top card of the deck to `p.trigger_zone`, calls `resolve_trigger_icon`, and moves the card to `p.hand`.
- **Damage Check:** `self.game.inflict_damage(defender_p, damage_count)` pops the top card of the deck to `p.trigger_zone`, calls `resolve_trigger_icon`, checks Miracle Heal abilities (e.g. Rezael Divine Skill), and moves the card to `defender_p.damage` face-up.
- **Engine Trigger Allocation Heuristics:**
  - **Critical Trigger:** +1 Critical to highest-power standing attacker or restander Vanguard (e.g., Rezael Veritas, Varga, Lubna); +10,000 Power to standing front-row beater or VC.
  - **Draw Trigger:** Draws 1 card via `self.game.draw_cards()`; +10,000 Power to best unit.
  - **Front Trigger:** +10,000 Power to all front-row units (`"FL"`, `"VC"`, `"FR"`).
  - **Heal Trigger:** If `len(p.damage) >= len(opp.damage)`, heals 1 card (prioritizing face-down damage cards) from Damage Zone to Drop Zone; +10,000 Power to best unit.
  - **OverTrigger (OT):** +100,000,000 Power to chosen unit; draws 1 card; removes OT from fight (`p.removed_from_fight`); activates nation-specific additional effect (e.g., restanding rear-guards or calling from drop).

---

## 2. ZONE MANIPULATION ARCHITECTURE & API CONTRACT (S4 & A2)

### A. The Hybrid Zone Manipulation Model
The simulation environment uses a hybrid pattern:
1. **Public/Private Zones are Standard Python Lists on `PlayerState`:**  
   `p.hand`, `p.deck`, `p.drop`, `p.soul`, `p.bind`, `p.order_area`, `p.gc`, and `p.damage` are Python lists containing `CardInstance` objects.
2. **Direct List Operations (`.append()`, `.remove()`, `.pop()`) are AUTHORIZED for zone transitions:**  
   When an engine method does not exist for an internal transfer (e.g., Soul Charge, placing in Bind, retiring an opponent's unit), calling `.remove()` on the source zone and `.append()` on the destination zone is standard and encouraged.
3. **Dedicated Engine Methods MUST be used when provided:**  
   Always use `self.game.place_unit_on_rc(...)`, `self.game.draw_cards(...)`, `self.game.discard_from_hand(...)`, `self.game.pay_cb(...)`, `self.game.pay_sb(...)`, `self.game.pay_eb(...)`, and `self.game.counter_charge(...)` because they track statistics, enforce game rules, and handle complex triggers (such as Crest bounce or overload retirement).
4. **Card Template Immutability Invariant:**  
   **NEVER mutate `CardInstance` attributes (`c.base_power`, `c.base_grade`, `c.name`).** Cards in zones are shared templates. Modifying a card's `base_power` corrupts that card across all zones and future turns. Mutate only `UnitState` fields (`u.power_turn`, `u.power_battle`, `u.crit_turn`).

### B. Standard Zone Mutation Operations

| Operation | Canonical Code Pattern | Precondition / Invariant |
| :--- | :--- | :--- |
| **Soul Charge (from Deck)** | `c = p.deck.pop(0)`<br>`p.soul.append(c)` | `len(p.deck) >= 1` |
| **Soul Charge (from Field)** | `old_u = p.rc[slot]`<br>`p.rc[slot] = None`<br>`p.soul.append(old_u.card)` | `p.rc.get(slot) is not None` |
| **Energy Charge** | `p.energy = min(10, p.energy + count)` | Energy cannot exceed 10 (`CR 13.13.1`). |
| **Retire Rear-guard** | `old_u = p.rc[slot]`<br>`p.rc[slot] = None`<br>`p.drop.append(old_u.card)` | `p.rc.get(slot) is not None` |
| **Retire Opponent RG** | `opp = self.game.opponent_of(p)`<br>`ret_u = opp.rc[slot]`<br>`opp.rc[slot] = None`<br>`opp.drop.append(ret_u.card)` | `opp.rc.get(slot) is not None` |
| **Stand / Rest Unit** | `u.rested = False` (Stand)<br>`u.rested = True` (Rest) | Check `not getattr(u, "cannot_stand", False)`. |
| **Move Circle** | `p.rc[to_slot] = p.rc[from_slot]`<br>`p.rc[to_slot].circle = to_slot`<br>`p.rc[from_slot] = None` | `p.rc.get(from_slot) is not None and p.rc.get(to_slot) is None` |
| **Return to Hand (Bounce)**| `u = p.rc[slot]`<br>`p.rc[slot] = None`<br>`p.hand.append(u.card)` | `p.rc.get(slot) is not None` |
| **Bind Card** | `p.zone.remove(card)`<br>`p.bind.append(card)` | `card in p.zone` |
| **Call from Hand to RC** | `p.hand.remove(card)`<br>`self.game.place_unit_on_rc(p, card, slot, source_card=src)` | `card in p.hand and card.is_unit and not card.is_sentinel` |
| **Call from Drop/Soul** | `p.drop.remove(card)` (or `p.soul`)<br>`self.game.place_unit_on_rc(p, card, slot, called_by_ability=True)` | `card in p.drop and card.is_unit and not card.is_sentinel` |
| **Search Deck** | Filter `p.deck` -> `chosen = candidates[0]`<br>`p.deck.remove(chosen)`<br>`self.game.rng.shuffle(p.deck)` | `self.game.rng.shuffle(p.deck)` is **MANDATORY** after any deck search! |

---

## 3. COMPLETE DATA MODELS SPECIFICATION

### A. `CardInstance` (Read-Only Template)
Defined in `core/models.py`:
```python
@dataclass
class CardInstance:
    uid: int                       # Unique integer ID within the match
    name: str                      # Card name (e.g. "Knight of Heavenly Decree, Altmile")
    base_grade: int                # Printed grade (0, 1, 2, 3, 4)
    base_power: int                # Printed power (e.g. 13000)
    base_shield: int               # Printed shield (e.g. 5000, 15000, or 0)
    card_type: str                 # "Normal Unit", "Trigger Unit", "Normal Order", etc.
    clan_nation: str               # "Keter Sanctuary", "Dragon Empire", etc.
    from_ride_deck: bool = False   # True if initialized from ride deck
    face_up: bool = False          # Face-up status (e.g. in G Zone or Damage Zone)
    is_pseudo_ticket: bool = False # True for generated items like Ticket: Persona Shield

    # Structured Keyword Properties (CR 2.13 & CR 14)
    @property
    def is_unit(self) -> bool: ...           # "Unit" in card_type
    @property
    def is_order(self) -> bool: ...          # "Order" in card_type
    @property
    def is_blitz_order(self) -> bool: ...    # "Blitz Order" in card_type
    @property
    def is_normal_order(self) -> bool: ...   # "Normal Order" in card_type
    @property
    def is_trigger(self) -> bool: ...        # "Trigger" in card_type
    @property
    def is_sentinel(self) -> bool: ...       # "Sentinel" in card_type or name match
    @property
    def is_regalis_piece(self) -> bool: ...   # "Regalis Piece" in card_type / name match
```

### B. `UnitState` (Mutable On-Field Unit State)
Stationed on VC, RC, or GC circles:
```python
@dataclass
class UnitState:
    card: CardInstance             # Underlying card template (READ-ONLY)
    circle: str                    # "VC", "FL", "FR", "BL", "BC", "BR"
    rested: bool = False           # True if in Rest state; False if in Stand state
    power_turn: int = 0            # Accumulated power until End Phase (Reset at End Phase)
    power_battle: int = 0          # Accumulated power until Close Step (Reset at Close Step)
    crit_turn: int = 0             # Accumulated crit until End Phase
    crit_battle: int = 0           # Accumulated crit until Close Step
    drive_turn: int = 0            # Accumulated drive modifier until End Phase
    called_this_turn: bool = False # True if placed on circle during current turn
    called_by_ability: bool = False # True if placed by card effect/skill
    called_by_vg_ability: bool = False
    called_by_altmile_ability: bool = False
    used_1_per_turn: Dict[str, bool] # Keys: ability identifiers; reset at End Phase
    cannot_attack: bool = False    # True if prohibited from attacking
    granted_restand_ot: bool = False
    restand_ot_used: bool = False
```

### C. `PlayerState` (All 13 Zones & Turn Status)
```python
class PlayerState:
    key: str                       # "p1" or "p2"
    name: str                      # Profile name (e.g. "Tuned Altmile")
    profile_key: str               # Database profile key
    going_second: bool             # True if player goes second

    # Field & Circles
    vc: Optional[UnitState]        # Vanguard circle unit
    rc: Dict[str, Optional[UnitState]] # Keys: "FL", "FR", "BL", "BC", "BR"
    gc: List[CardInstance]         # Guardian circle cards (cleared to Drop at Close Step)
    hearts: List[CardInstance]     # Heart cards beneath Stridden G-Unit (CR 6.4.1)

    # Official Zones (CR Section 4)
    ride_deck: List[CardInstance]  # Remaining ride deck cards (CR 4.18)
    g_zone: List[CardInstance]     # G Zone cards (Stride & G-Guardians, CR 4.14)
    deck: List[CardInstance]       # Main deck (CR 4.5)
    hand: List[CardInstance]       # Hand (CR 4.6)
    drop: List[CardInstance]       # Drop zone (CR 4.8)
    soul: List[CardInstance]       # Soul (CR 4.9)
    bind: List[CardInstance]       # Bind zone (CR 4.10)
    damage: List[Dict[str, Any]]   # [{"card": CardInstance, "face_up": bool}] (CR 4.11)
    order_area: List[CardInstance] # Active orders played (CR 4.16)
    order_zone: List[str]          # Permanent order zone names/tokens (CR 4.16)
    crest_zone: List[str]          # Names of crests (e.g. "Crest: Blue Sky Knight, Altmile")
    removed_from_fight: List[CardInstance] # OverTriggers, Twincast Drop, Elementaria Free
    prison_cards: List[CardInstance] # Cards imprisoned in this player's Prison (CR 4.13)
    trigger_zone: List[CardInstance] # Temporary zone during drive/damage checks

    # Turn & Game Status Flags
    vanguard_damage: int           # Current pending damage count being resolved
    energy: int                    # Current energy counter (0 to 10, CR 3.1.3)
    persona_ride_active: bool      # True if Persona Ride active this turn (+10k Front Row)
    stridden_this_turn: bool       # True if player has stridden this turn
    orders_played_this_turn: int   # Count of orders played this turn
    order_limit_this_turn: int     # Max orders allowed this turn (default: 1)
    only_persona_shield_order: bool# True if only Persona Shield ticket order allowed
    persona_shield_ticket_added_game: bool
    regalis_piece_used_game: bool  # True if Regalis Piece was played (max 1/game, CR 14.51.2)
    divine_skill_used_game: bool   # True if Divine Skill has been used (max 1/game)
    battles_this_turn: int         # Total battles conducted this turn
    sentinel_restrict_current_battle: bool # True if opponent restricted from using Sentinels
    cannot_intercept_this_turn: bool # True if opponent disabled intercepts

    # D-Legion State (CR 6.4 & CR 9.10)
    is_in_legion: bool             # True if Vanguard is currently in Legion
    legion_mate: Optional[UnitState] # Legion Mate unit stationed alongside Leader on VC
    legioned_this_turn: bool       # True if Legion was performed this turn

    # Essential Helper Methods on PlayerState
    def vg_grade(self) -> int: ... # Returns base_grade of current VC (or 0)
    def vg_names(self) -> List[str]: ... # Names of VC + Hearts + Legion Mate
    def vg_has_name(self, substr: str) -> bool: ...
    @property
    def face_up_damage_count(self) -> int: ...
    @property
    def face_down_damage_count(self) -> int: ...
    @property
    def rg_count(self) -> int: ... # Number of active rear-guards on RC
    @property
    def gb_count(self) -> int: ... # Face-up G-units in G-zone + on VC (CR 14.14.1)
    @property
    def g_zone_face_up_count(self) -> int: ...
```

---

## 4. `VanguardGameEngine` COMPLETE API SPECIFICATION

All engine methods defined in `core/engine.py`:

```python
class VanguardGameEngine:
    p1: PlayerState
    p2: PlayerState
    turn: int                      # Current turn number (1-indexed)
    turn_player_key: str           # "p1" or "p2"
    phase: str                     # "STAND", "DRAW", "RIDE", "MAIN", "BATTLE", "END"
    winner: Optional[str]          # "p1", "p2", or None
    verbose: bool                  # Suppresses print logs during Monte Carlo runs
    rng: random.Random             # Seeded deterministic RNG instance
    current_battle_attacker: Optional[UnitState]
    current_battle_defender: Optional[UnitState]

    # --- 1. Resource & Cost APIs ---
    def can_pay_cb(self, p: PlayerState, count: int) -> bool:
        """Returns True if p.face_up_damage_count >= count."""

    def pay_cb(self, p: PlayerState, count: int, source_card: Optional[str] = None) -> bool:
        """
        Flips 'count' face-up damage cards to face-down.
        Precondition: p.face_up_damage_count >= count
        Returns True on success; records 'cost_paid_cb' telemetry.
        """

    def counter_charge(self, p: PlayerState, count: int, source_card: Optional[str] = None):
        """Flips 'count' face-down damage cards to face-up; records 'counter_charged' telemetry."""

    def pay_sb(self, p: PlayerState, count: int, exclude_names: Optional[List[str]] = None) -> bool:
        """
        Moves 'count' cards from p.soul to p.drop (skipping cards matching exclude_names).
        Precondition: len(available_soul) >= count
        Returns True on success; records 'cost_paid_sb' telemetry.
        """

    def pay_eb(self, p: PlayerState, count: int) -> bool:
        """
        Deducts 'count' energy from p.energy.
        Precondition: p.energy >= count
        Returns True on success; records 'cost_paid_eb' telemetry.
        """

    def draw_cards(self, p: PlayerState, count: int, reason: str = "Rule", source_card: Optional[str] = None) -> List[CardInstance]:
        """
        Pops 'count' cards from top of p.deck to p.hand.
        Precondition: len(p.deck) >= count (otherwise triggers deck-out loss in check_timing)
        Returns list of drawn cards; records 'cards_drawn' / 'total_drawn' telemetry.
        """

    def discard_from_hand(self, p: PlayerState, card: CardInstance, reason: str = "Cost"):
        """
        Moves 'card' from p.hand to p.drop.
        Precondition: card in p.hand and not card.is_pseudo_ticket
        Records 'discarded_for_cost' telemetry.
        """

    # --- 2. Board & Placement APIs ---
    def place_unit_on_rc(
        self,
        p: PlayerState,
        card: CardInstance,
        slot: str,
        called_by_ability: bool = False,
        called_by_vg: bool = False,
        called_by_altmile: bool = False,
        source_card: Optional[str] = None,
    ) -> UnitState:
        """
        Places 'card' onto RC[slot].
        CR 13.3.5: If RC[slot] has an existing unit, retires it to p.drop.
        Handles Crest: Altmile overcall bounce trigger automatically.
        Precondition: slot in ("FL", "FR", "BL", "BC", "BR") and card.is_unit and not card.is_sentinel
        Returns newly created UnitState.
        """

    def move_card_to_deck_bottom(self, p: PlayerState, card: CardInstance):
        """Appends 'card' to bottom of p.deck."""

    # --- 3. Stat & Rule Inspection Queries (Read-Only) ---
    def get_unit_power(self, p: PlayerState, unit: UnitState, is_turn_player: bool) -> int:
        """Calculates total continuous, turn, and battle power modifiers for 'unit'."""

    def get_unit_crit(self, p: PlayerState, unit: UnitState) -> int:
        """Calculates current critical for 'unit'."""

    def get_unit_drive(self, p: PlayerState, unit: UnitState) -> int:
        """Calculates current drive count for 'unit'."""

    def can_unit_boost(self, p: PlayerState, unit: UnitState) -> bool:
        """CR 10.4.1.12: Returns True if unit has Boost ability and is in back row."""

    def can_unit_intercept(self, p: PlayerState, unit: UnitState) -> bool:
        """CR 14.4.2: Returns True if unit has Intercept ability and is eligible to intercept."""

    def get_card_shield_value(self, defender: PlayerState, attacker: PlayerState, card: CardInstance, from_hand: bool = True) -> int:
        """Returns effective shield value of 'card' taking grade/orders/rules into account."""

    # --- 4. Game Control & Telemetry ---
    def check_timing(self) -> bool:
        """
        CR 11.6.1: Checks rule actions (deck-out, >=6 damage).
        Returns True if game ended; sets self.winner.
        """

    def opponent_of(self, p: PlayerState) -> PlayerState:
        """Returns the opposing PlayerState."""

    def record_stat(self, p: PlayerState, card_name: str, field_name: str, amount: int = 1):
        """Standardized telemetry incrementer."""

    def log(self, msg: str):
        """Prints log message only if self.verbose is True."""
```

---

## 5. HOOK SIGNATURES, DEFENSE PRESERVES & RETURN CONTRACTS (A1 & B4)

### A. Guard & Intercept Preservation Semantics (A1)
To eliminate any ambiguity in defensive decision-making:
- `should_preserve_in_hand_for_guard(self, defender_p: PlayerState, card: CardInstance, is_lethal: bool) -> bool`:
  - **`return True`:** **DO NOT** use this card for normal guarding (preserve/protect it in hand for future offensive plays or Persona Ride).
  - **`return False`:** **ALLOW** using this card for normal guarding.
  - **Default in `BaseDeckPolicy`:** `return False`.
- `should_preserve_intercept(self, defender_p: PlayerState, slot: str, unit: UnitState, sh: int, is_lethal: bool) -> bool`:
  - **`return True`:** **DO NOT** intercept with this unit (preserve/protect it on RC for combo execution next turn).
  - **`return False`:** **ALLOW** intercepting with this unit to absorb attack power.
  - **Default in `BaseDeckPolicy`:** `return False`.

### B. Defensive Hooks During Opponent's Turn (B4)
These 5 hooks execute during the opponent's Battle Phase:
1. `on_when_vg_attacked_auto(self, defender_p: PlayerState, attacker_p: PlayerState, attacker_unit: UnitState, atk_power: int, cur_def_power: int) -> int`:
   - Triggered at start of Guard Step.
   - Used for Drop/Soul auto guards (e.g. Whitfred, Gallatin, Prescription Angel).
   - **MUST RETURN the updated `cur_def_power`** after applying any buffs!
2. `should_preserve_intercept(self, defender_p, slot, unit, sh, is_lethal) -> bool`:
   - Evaluates whether front-row (or special back-row) interceptors should be withheld.
3. `should_preserve_in_hand_for_guard(self, defender_p, card, is_lethal) -> bool`:
   - Evaluates whether key combo cards or Persona Ride copies in hand should be preserved.
4. `choose_discard_card(self, p: PlayerState, for_stride: bool = False, is_guard_step: bool = False) -> Optional[CardInstance]`:
   - Called when Sentinel (PG) or Elementaria Sanctitude requires discarding 1 card from hand.
   - If `is_guard_step=True`, select lowest-value card to discard.
5. `pay_special_gc_cost_on_place(self, defender_p: PlayerState, card: CardInstance, sh: int) -> None`:
   - Triggered when a guardian card is placed on `(GC)` if it requires an additional cost (e.g. SB/EB).

---

## 6. TELEMETRY & LOGGING SPECIFICATION (B5 & C7)

### A. Canonical Telemetry Keys (`record_stat`)
Use strictly these keys when invoking `self.game.record_stat(p, card_name, field_name, amount)`:
- `"called_to_rc"`: Units placed onto Rear-guard Circle.
- `"placed_on_gc"`: Cards moved to Guardian Circle.
- `"guarded_with"`: Times a card was used to guard (Hand, Intercept, or Blitz Order).
- `"total_shield_value"`: Cumulative shield value provided by the card.
- `"attacks_made"`: Attacks declared by this card.
- `"attacks_hit_vg"`: Attacks declared by this card that successfully hit the opponent's Vanguard.
- `"pg_forced"`: Times this attacking card forced the opponent to use a Sentinel / Perfect Guard.
- `"skill_activations"`: Times card abilities / ignition skills were activated.
- `"cost_paid_cb"`: Counter-blast paid by or for this card.
- `"cost_paid_sb"`: Soul-blast paid by or for this card.
- `"cost_paid_eb"`: Energy-blast paid by or for this card.
- `"counter_charged"`: Damage cards un-flipped by this card.
- `"cards_drawn"`: Cards drawn into hand via this card's skill.
- `"units_called_by_skill"`: Units superior-called via this card's skill.
- `"played_as_order"`: Normal or Blitz orders resolved.
- `"discarded_for_cost"`: Cards discarded for ride deck, stride, or skill costs.

### B. Logging Level & Verbosity Control (C7)
- In single-match or test runs, `verbose=True` prints readable battle logs.
- In 1,000-match Monte Carlo simulations, `verbose=False` is set.
- All logs **MUST** go through `self.game.log(msg)`. Never use raw `print()` statements inside mixins.
