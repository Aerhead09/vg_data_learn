# CR 4.59 CANONICAL RULES & EDGE-CASE CHEATSHEET
**Standard:** Bushiroad Comprehensive Rules ver. 4.59 (Last Updated: August 28, 2026)  
**Scope:** Canonical lookup table for Vanguard simulator development.

---

## 1. COMPREHENSIVE PHASE TIMINGS & RESET CADENCE (B1)

| Phase / Step | CR Citation | Core Rules, Action Order & Buff Lifetimes | Implementation Invariant |
| :--- | :--- | :--- | :--- |
| **Stand Phase** | `CR 9.2` | 1. Turn player stands all rested units on VC and RC simultaneously.<br>2. Units with continuous "cannot Stand" effects remain rested. | Engine sets `tp.vc.rested = False` and `u.rested = False` (skips if `cannot_stand == True`). |
| **Draw Phase** | `CR 9.3` | Turn player draws 1 card from the top of the deck. Deck-out triggers immediate game loss during Check Timing (`CR 13.2.3`). | `self.game.draw_cards(tp, 1, reason="Turn Draw")`. Deck-out loss checked immediately. |
| **Ride Phase** | `CR 9.6` | 1. **Ride Step (`9.6.2`):** Normal Ride from Ride Deck (discard 1 card from hand) or from Hand (matching or $+1$ grade).<br>2. **Stride Step (`9.6.3`):** If both players are G3+ (or turn player started turn on G3+), discard cards totaling Grade $\ge 3$ to Stride from G-Zone. | 1 Ride Deck ride per turn. Normal Ride from hand triggers Persona Ride if matching name/icon. |
| **Main Phase** | `CR 9.9` | Free sequencing of: Call Normal Units from hand to RC (`9.9.2.1`), play Normal Orders (`9.9.2.3`, max 1/turn), activate `[ACT]` abilities. | `execute_main_phase` called **once** per turn. Iterative action loops must have hard caps (`MAX_MAIN_ACTIONS`). |
| **Battle: Attack Step** | `CR 10.4` | Choose standing front-row unit; rest it. Choose standing back-row unit with `Boost` in same column; rest it. Resolve `[AUTO]` when-attacks abilities. | Booster power adds to attacker power. Check `can_unit_boost`. |
| **Battle: Guard Step** | `CR 10.5` | Defender plays Blitz Orders (subject to order limit), calls Sentinels/units to `(GC)`, and intercepts with eligible units (`10.5.1.2`). | Intercepts move to `(GC)` even if rested (`14.4.2`). Guardian cards grant shield value. |
| **Battle: Drive Step** | `CR 10.6` | If attacking unit has Drive $\ge 1$, perform drive checks sequentially from deck top through Trigger Zone to hand. | Engine automatic: `perform_drive_check()`. Triggers allocate power/crit deterministically. |
| **Battle: Damage Step** | `CR 10.7` | Compare `atk_power >= def_power`. If hit and not PGed, inflict damage equal to attacker's Critical. All cards on `(GC)` move to Drop (`10.7.1.10`). | Engine automatic: `inflict_damage()`. `defender.gc` emptied to `defender.drop`. |
| **Battle: Close Step** | `CR 10.8` | Resolve End-of-Battle abilities (`on_end_of_battle_deck`). **All battle-duration buffs (`power_battle`, `crit_battle`) reset to 0 (`10.8.1.2`).** | `power_battle` and `crit_battle` reset on both players' units immediately after Close Step. |
| **End Phase** | `CR 9.11` | 1. G-Units on VC return to G-Zone face up; restore Heart card as VC (`9.11.1`).<br>2. **All turn-duration buffs (`power_turn`, `crit_turn`, `drive_turn`) reset to 0 (`9.11.2`).**<br>3. `used_1_per_turn` flags clear. | Reset on both players' units. Check for Extra Turn abilities. |
| **Check Timing** | `CR 11.6.1` | Checked after any rule action or ability resolution: 1. Rule actions resolve (deck-out `13.2.3`, $\ge 6$ damage `13.2.2`).<br>2. Standby `[AUTO]` abilities resolve. | If game over, `self.game.check_timing()` sets `winner` and returns `True`. |

---

## 2. ORDERS, BLITZ ORDERS & SPECIAL CARDS (B2)

| Topic | CR Citation | Canonical Rule & Implementation Invariant |
| :--- | :--- | :--- |
| **Order Limit** | `CR 9.9.2.3`, `11.8.2.1` | Default limit is **$1$ Order per turn total** across Normal Orders and Blitz Orders combined. Playing an order increases `p.orders_played_this_turn` by 1. |
| **Normal Orders** | `CR 9.9.2.3` | Played only during Main Phase. Costs paid from resources (`CB`, `SB`, `EB`); effect resolves; order card placed in `p.drop` (or `p.order_area` if continuous / set order). |
| **Blitz Orders** | `CR 10.5` | Played only during Guard Step of opponent's attack. Placed in `p.drop` (or `p.bind` if specified by card text) after granting shield buff to VC. |
| **Persona Shield Ticket** | `CR 15.5`, `Supp. A1` | Blitz Order Ticket. Has `[CONT]Hand`: **CANNOT be chosen or discarded for Ride Deck costs or own card skills.** Playing it raises turn Blitz Order limit to 2 (`only_persona_shield_order = True`). Grants $+10,000$ Power ($+15,000$ if opponent has crest). |
| **Regalis Piece** | `CR 14.51.2` | Max 1 Regalis Piece card in deck; max **1 Regalis Piece effect resolution per game**. Checked via `p.regalis_piece_used_game = True`. Subsequent attempts must abort. |
| **Elementaria Sanctitude**| Card Text / `CR 10.5` | Blitz Order Sentinel. Free to play (0 discard) if opponent's Vanguard has Triple Drive (or $\ge 3$ drives) OR if you have no non-Energy crest while opponent has one. Otherwise requires discarding 1 card. Removed from fight upon resolution (`p.removed_from_fight`). |
| **Order Zone Storage** | `CR 17.10.3.1` | Cards stored in Order Zone via *Scout/Engage* or set orders count toward Order Zone card counts and name checks. |

---

## 3. STRIDE, G-UNITS & G-ZONE MECHANICS (B3)

| Topic | CR Citation | Canonical Rule & Implementation Invariant |
| :--- | :--- | :--- |
| **Stride Precondition**| `CR 9.6.3.1` | Both players must have Grade $\ge 3$ Vanguard, OR the turn player must have begun the turn on Grade $\ge 3$ (and both have G-Zone cards available). |
| **Stride Cost** | `CR 9.6.3.2` | Discard cards from hand whose sum of grades equals 3 or more (or pay special cost, e.g. Heart skill). |
| **Heart State** | `CR 6.4.1.4` | Previous Vanguard becomes a "Heart" card placed under the Stridden G-Unit (`p.hearts.append(old_vg)`). The Stridden G-Unit acquires the card names and base power of the Heart card (`CR 6.4.1.4.2`). |
| **Generation Break (GB)**| `CR 14.14.1` | Generation Break counts the number of face-up G-Units in the player's G-Zone **plus** any face-up G-Unit currently on `(VC)`. Tracked via property `p.gb_count`. |
| **Stride End Phase** | `CR 9.11.1` | At the beginning of End Phase, the G-Unit returns to G-Zone face up (`c.face_up = True; p.g_zone.append(c)`). The top Heart card is restored as the active Vanguard on `(VC)`. |
| **G-Guardian** | `CR 10.5.1.2.3` | Can be called to `(GC)` during Guard Step if both players are G3+ by discarding a Heal trigger from hand and flipping 1 face-down G-Unit in G-Zone face up. |

---

## 4. D-LEGION & SEEK MATE MECHANICS

| Topic | CR Citation | Canonical Rule & Implementation Invariant |
| :--- | :--- | :--- |
| **Seek Mate Precondition**| `CR 6.4`, `14.11.2.2`| Opponent Vanguard must be Grade $\ge 3$. Legion ability can only be activated if Vanguard has not Legioned yet (`not p.is_in_legion`). |
| **Drop Recycling Ratio**| `CR 14.11.2.2` | Must return 4 cards from Drop Zone to Deck and shuffle. Policy heuristic enforces strict recycle ratio: at least 2 Triggers and at least 2 High-Shield/Combo Normals. Abort if drop lacks valid cards. |
| **D-Legion Persona Ride Loss**| `CR 6.4.1.3.1` | While in D-Legion, **both Leader and Mate lose their Persona Ride icon**. Normal Riding over a Legioned VC does NOT grant Persona Ride buffs. |
| **Attack & Target Rules**| `CR 6.4.3.2.2`, `6.4.4`| Only the Leader can be chosen as an attack target. Standing or resting one unit stands or rests both Leader and Mate simultaneously. |
| **Power Calculation**| `CR 6.4.1.4` | When attacking, the Power of Leader and Mate are combined into a single total attacking power value. |

---

## 5. GENERAL MECHANICS & SPECIAL KEYWORDS

| Domain | CR Citation | Canonical Rule & Implementation Invariant |
| :--- | :--- | :--- |
| **Golden Precedence** | `CR 1.3.1`, `1.3.2.1` | Card text overrides Comprehensive Rules when contradictory. Prohibitive rules override permissive rules ("cannot" overrides "can"). Changing a unit to a state it already holds does nothing (`1.3.3`). |
| **Damage Zone** | `CR 4.11.3`, `7.24` | Face-down damage cards have **no card information** (no name, grade, or text) and cannot be referenced for skill conditions or paid for CB. Face-down damage cards CANNOT pay CB. Always guard with `if d["face_up"]:`. |
| **Energy Cap** | `CR 3.1.3`, `13.13.1`| Energy cannot exceed $10$. Excess energy above cap is immediately reduced to 10 as a Rule Action. |
| **Deck Search & Shuffle** | `CR 7.5`, `7.12` | Searching a hidden zone (`p.deck`) allows choosing not to find even if matching cards exist. Any deck search or card extraction **MUST** call `self.game.rng.shuffle(p.deck)` immediately afterward. |
| **Persona Ride** | `CR 6.3.8` | Triggers **only** when normal riding from hand when both old and new Vanguard share the exact card name and both have the Persona Ride icon. Effect: Draw 1 card + Front Row units get $+10,000$ Power for turn (`p.persona_ride_active = True`). |
| **Attack & Restraint** | `CR 10.4.1.3`, `14.6`| Only standing front-row units may attack (unless granted back-row attack ability). Units with `Restraint` cannot be chosen to attack (`14.6`). |
| **Boosting** | `CR 1.3.7.4`, `10.4.1.12`| Only a standing back-row unit with `Boost` in the same column may boost. Resting the booster locks in the boost even if the booster moves circles mid-battle (`1.3.7.4`). |
| **Guard & Intercept** | `CR 10.5.1.2.4`, `14.4.2`| Eligible rear-guards with `Intercept` can move to `(GC)` **even if currently in the Rest state** (`14.4.2`), provided they are not the unit currently being attacked. |
| **Dominate (CR 4.59)** | `CR 7.39` | Dominated units are treated as units mastered by dominating player, use dominating player's column orientation (`7.39.3`), cannot boost or intercept (`7.39.6`), and perform drive checks from dominating player's deck (`7.39.7`). |
| **Attach & Alchemix** | `CR 6.9`, `6.10` | **Attach:** Attached unit on `(VC)` grants power/skills to Vanguard, cannot attack, and moves to RC rested at End Phase (`6.9.5`). **Alchemix:** Stack on RC splits upon leaving circle (`6.10.3.2.1`). |
| **Check Timing** | `CR 11.6.1` | Rule Actions (deck-out `13.2.3`, $\ge 6$ damage `13.2.2`, energy cap `13.13.1`) always resolve **before** standby `[AUTO]` abilities. |
