"""
Universal Mathematical Guard Solver (Phase 1A)
==============================================
Deck-agnostic, stateless Guard Step solver implementing:
1. Fair public-zone exact remaining trigger counting + hypergeometric drive probabilities.
2. Exact minimal-sacrifice shield cover DP (multiples of 5,000 shield) that avoids
   wasting OverTriggers, high-value combo cards, or resource-gated GC cards on small hits.
3. Unified decision scoring across No-Guard, 1-to-pass, 2-to-pass, 3-to-pass, and PG
   parameterized by `guard_aggression` (0.0 conservative .. 1.0 aggressive).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from core.models import CardInstance, PlayerState, UnitState
from core.telemetry_logger import count_public_seen_triggers, is_overtrigger_card
from heuristics.policy_params import DEFAULT_POLICY_PARAMS, PolicyParams


_SPECIAL_GC_COST_HINTS = (
    "Idylon",
    "Lustration Dragon",
    "リード・ラビット",
    "ミスバーフ",
    "ネクスロト",
)


@dataclass(frozen=True)
class TriggerOdds:
    unknown_pool: int
    rem_triggers: int
    rem_crits: int
    rem_ot: int
    p_ge_1: float
    p_ge_2: float
    p_any_crit: float
    p_ot: float


@dataclass(frozen=True)
class GuardCoverSolution:
    used_intercepts: Tuple[Tuple[str, UnitState, int], ...]
    used_hand: Tuple[Tuple[CardInstance, int], ...]
    sacrifice_cost: float
    total_shield: int


@dataclass(frozen=True)
class GuardPlan:
    mode: str  # "no_guard", "pg", "normal"
    needed_shield: int
    pass_level: int  # 0=no_guard/pg, 1=1-to-pass, 2=2-to-pass, 3=3-to-pass
    odds: TriggerOdds
    cover: Optional[GuardCoverSolution] = None


def compute_drive_trigger_odds(opp: PlayerState, atk_drive: int) -> TriggerOdds:
    """
    Computes exact hypergeometric probabilities of opponent checking >=1 trigger,
    >=2 triggers, >=1 Critical trigger, or OverTrigger during `atk_drive` checks
    using ONLY public-zone information (never inspects `opp.deck` or `opp.hand`).
    """
    seen = count_public_seen_triggers(opp)
    rem_triggers = max(0, 16 - seen["seen_triggers"])
    rem_ot = 0 if seen["seen_ot"] >= 1 else 1
    rem_normal = max(0, rem_triggers - rem_ot)
    # Standard D-format ratio: 8 Crits out of 15 normal triggers if exact crit count unknown
    rem_crits = min(rem_normal, max(0, 8 - seen["seen_crits"]))

    deck_n = len(opp.deck)
    unknown_pool = max(deck_n, deck_n + len(opp.hand))

    if atk_drive <= 0 or deck_n <= 0 or rem_triggers <= 0 or unknown_pool <= 0:
        return TriggerOdds(
            unknown_pool=unknown_pool,
            rem_triggers=rem_triggers,
            rem_crits=rem_crits,
            rem_ot=rem_ot,
            p_ge_1=0.0,
            p_ge_2=0.0,
            p_any_crit=0.0,
            p_ot=0.0,
        )

    n = unknown_pool
    k = min(rem_triggers, n)
    d = min(atk_drive, deck_n, n)
    total_ways = math.comb(n, d)
    if total_ways <= 0:
        return TriggerOdds(n, rem_triggers, rem_crits, rem_ot, 0.0, 0.0, 0.0, 0.0)

    non_trig = n - k
    p0 = (math.comb(non_trig, d) / total_ways) if non_trig >= d else 0.0
    if d >= 1 and k >= 1 and non_trig >= (d - 1):
        p1 = (math.comb(k, 1) * math.comb(non_trig, d - 1)) / total_ways
    else:
        p1 = 0.0

    p_ge_1 = max(0.0, min(1.0, 1.0 - p0))
    p_ge_2 = max(0.0, min(1.0, 1.0 - p0 - p1))

    k_crit = min(rem_crits, n)
    if k_crit > 0:
        non_crit = n - k_crit
        p0_crit = (math.comb(non_crit, d) / total_ways) if non_crit >= d else 0.0
        p_any_crit = max(0.0, min(1.0, 1.0 - p0_crit))
    else:
        p_any_crit = 0.0

    p_ot = (d / n) if (rem_ot > 0 and n > 0) else 0.0

    return TriggerOdds(
        unknown_pool=n,
        rem_triggers=rem_triggers,
        rem_crits=rem_crits,
        rem_ot=rem_ot,
        p_ge_1=p_ge_1,
        p_ge_2=p_ge_2,
        p_any_crit=p_any_crit,
        p_ot=p_ot,
    )


def _shield_needed_for_margin(atk_power: int, cur_def_power: int, margin: int) -> int:
    diff = atk_power + margin - cur_def_power
    if diff < 0:
        return 0
    return (diff // 5000 + 1) * 5000


def _card_sacrifice_cost(
    defender_p: PlayerState,
    card: CardInstance,
    shield: int,
    *,
    is_intercept: bool,
    unit: Optional[UnitState],
    needed_shield: int,
    is_lethal: bool,
    hand_name_counts: Dict[str, int],
    params: PolicyParams = DEFAULT_POLICY_PARAMS,
) -> float:
    """
    Assigns a deterministic sacrifice cost (lower = cheaper to spend on GC).
    """
    if is_intercept:
        # Intercepting preserves hand size; rested front-row RGs are cheapest.
        base = params.intercept_rested_cost if (unit is not None and unit.rested) else params.intercept_standing_cost
        if card.base_grade >= 3:
            base += 0.14
        elif card.base_power >= 10000 and unit is not None and not unit.rested:
            base += 0.06
        return base

    # Hand guard unit
    if is_overtrigger_card(card):
        # Strongly protect 50k OT against small non-lethal attacks
        if is_lethal or needed_shield >= 35000:
            return 1.55
        if needed_shield >= 25000:
            return min(2.65, params.ot_small_cost * 0.60)
        return params.ot_small_cost

    has_special_gc_cost = (
        shield > card.base_shield
        and any(h in card.name for h in _SPECIAL_GC_COST_HINTS)
    )
    extra_res_penalty = 0.22 if has_special_gc_cost else 0.0

    if card.is_trigger:
        if shield >= 20000:
            return (params.trigger_15k_cost + 0.06) + extra_res_penalty
        if shield >= 15000:
            return params.trigger_15k_cost + extra_res_penalty
        return max(0.20, params.trigger_15k_cost - 0.04) + extra_res_penalty

    # Normal unit from hand
    dup_discount = 0.12 if hand_name_counts.get(card.name, 0) >= 2 else 0.0
    if card.base_grade >= 3:
        # Shield-bearing G3 (e.g., Soul Saver Dragon, Freivulvz): slight combo premium
        base = (params.normal_unit_cost + 0.12) - dup_discount
    else:
        base = params.normal_unit_cost - dup_discount
        if defender_p.vg_grade() < card.base_grade:
            base += 0.12
    return base + extra_res_penalty


def solve_minimal_sacrifice_cover(
    defender_p: PlayerState,
    needed_shield: int,
    avail_intercepts: List[Tuple[str, UnitState, int]],
    avail_hand_guards: List[Tuple[CardInstance, int]],
    is_lethal: bool,
    params: Optional[PolicyParams] = None,
) -> Optional[GuardCoverSolution]:
    """
    Exact 0-1 knapsack DP over 5,000-shield increments to find the minimum-sacrifice
    subset of intercepts + hand guards providing >= `needed_shield`.
    Completely deterministic (canonical tie-breaking by card name, uid, slot).
    """
    if needed_shield <= 0:
        return GuardCoverSolution((), (), 0.0, 0)

    total_avail = sum(x[2] for x in avail_intercepts) + sum(x[1] for x in avail_hand_guards)
    if total_avail < needed_shield:
        return None

    cfg = params if params is not None else DEFAULT_POLICY_PARAMS

    hand_counts: Dict[str, int] = {}
    for c in defender_p.hand:
        hand_counts[c.name] = hand_counts.get(c.name, 0) + 1

    # Unified candidate list: (is_int, idx_in_src, shield, cost, tie_key, payload)
    items: List[Tuple[bool, int, int, float, Tuple[Any, ...], Any]] = []
    for idx, (slot, unit, sh) in enumerate(avail_intercepts):
        if sh <= 0:
            continue
        cost = _card_sacrifice_cost(
            defender_p,
            unit.card,
            sh,
            is_intercept=True,
            unit=unit,
            needed_shield=needed_shield,
            is_lethal=is_lethal,
            hand_name_counts=hand_counts,
            params=cfg,
        )
        items.append((True, idx, sh, cost, (0, slot, unit.card.name, str(unit.card.uid)), (slot, unit, sh)))

    for idx, (card, sh) in enumerate(avail_hand_guards):
        if sh <= 0:
            continue
        cost = _card_sacrifice_cost(
            defender_p,
            card,
            sh,
            is_intercept=False,
            unit=None,
            needed_shield=needed_shield,
            is_lethal=is_lethal,
            hand_name_counts=hand_counts,
            params=cfg,
        )
        items.append((False, idx, sh, cost, (1, "", card.name, str(card.uid)), (card, sh)))

    # Sort deterministically so DP transitions never depend on incidental list order
    items.sort(key=lambda x: x[4])

    target_u = (needed_shield + 4999) // 5000
    # dp[u] = (objective_cost, raw_cost, total_shield, card_count, chosen_indices_tuple)
    # For u < target_u: exact shield units u; for u == target_u: >= target_u (includes overshield penalty)
    inf = 1e18
    dp: List[Optional[Tuple[float, float, int, int, Tuple[int, ...]]]] = [None] * (target_u + 1)
    dp[0] = (0.0, 0.0, 0, 0, ())

    for item_i, (_is_int, _src_idx, sh, cost, _tie, _payload) in enumerate(items):
        sh_u = max(1, sh // 5000)
        # Traverse backwards for 0-1 knapsack
        for u in range(target_u, -1, -1):
            cur = dp[u]
            if cur is None:
                continue
            if u == target_u:
                continue  # Already covered; adding more cards strictly worsens objective
            _cur_obj, cur_raw, cur_sh, cur_cnt, cur_chosen = cur
            new_sh = cur_sh + sh
            new_raw = cur_raw + cost
            new_cnt = cur_cnt + 1
            new_chosen = cur_chosen + (item_i,)
            nxt_u = min(target_u, u + sh_u)

            if nxt_u == target_u:
                excess_units = max(0, (new_sh - needed_shield) // 5000)
                new_obj = new_raw + cfg.overshield_penalty * excess_units
            else:
                new_obj = new_raw

            cand = (new_obj, new_raw, new_sh, new_cnt, new_chosen)
            prev = dp[nxt_u]
            if prev is None or (cand[0], cand[3], cand[2], cand[4]) < (prev[0], prev[3], prev[2], prev[4]):
                dp[nxt_u] = cand

    best = dp[target_u]
    if best is None or best[0] >= inf:
        return None

    _best_obj, best_raw, best_sh, _best_cnt, chosen_indices = best
    used_int: List[Tuple[str, UnitState, int]] = []
    used_hand: List[Tuple[CardInstance, int]] = []
    for item_i in chosen_indices:
        is_int, _src_idx, _sh, _cost, _tie, payload = items[item_i]
        if is_int:
            used_int.append(payload)
        else:
            used_hand.append(payload)

    return GuardCoverSolution(
        used_intercepts=tuple(used_int),
        used_hand=tuple(used_hand),
        sacrifice_cost=best_raw,
        total_shield=best_sh,
    )


def _count_opp_other_standing_front_rgs(attacker_p: PlayerState, attacker_unit: UnitState) -> int:
    cnt = 0
    for s in ("FL", "FR"):
        u = attacker_p.rc.get(s)
        if u is not None and u is not attacker_unit and not u.rested and not getattr(u, "cannot_attack", False):
            cnt += 1
    if attacker_p.vc is not None and attacker_p.vc is not attacker_unit and not attacker_p.vc.rested:
        cnt += 1
    return cnt


def _estimate_pg_cost(
    defender_p: PlayerState,
    has_free_elem: bool,
    has_paid_elem: bool,
    has_unit_pg: bool,
    has_special_pg: bool,
    is_lethal: bool,
    cur_dmg: int,
    atk_crit: int,
    opp_standing_others: int,
    params: PolicyParams = DEFAULT_POLICY_PARAMS,
) -> Optional[float]:
    if has_free_elem:
        # Free Elementaria (0 discard, removed from fight): high value, very cheap
        return 0.90 if (is_lethal or cur_dmg >= 3 or atk_crit >= 2) else 1.25
    if has_unit_pg and len(defender_p.hand) == 1:
        # 0-hand free Sentinel PG
        return 0.95
    if not (has_paid_elem or has_unit_pg or has_special_pg):
        return None

    # Paid PG consumes PG + 1 discard (~2 cards), slightly cheaper if Ticket/fodder exists
    has_cheap_fodder = any(
        c.is_pseudo_ticket
        or "Persona Shield" in c.name
        or "Twincast" in c.name
        or "Fire Regalis" in c.name
        or "Nebula Knight Order" in c.name
        for c in defender_p.hand
    )
    base = max(0.80, params.pg_paid_cost - 0.35) if has_cheap_fodder else params.pg_paid_cost
    if not is_lethal and cur_dmg <= 3 and atk_crit == 1:
        base += 0.45
    if not is_lethal and opp_standing_others >= 2 and cur_dmg <= 4:
        base += 0.15
    return base


class UniversalGuardSolver:
    """Stateless universal Guard Step planner invoked by BaseDeckPolicy."""

    @staticmethod
    def plan_guard(
        game: Any,
        defender_p: PlayerState,
        attacker_p: PlayerState,
        attacker_unit: UnitState,
        atk_power: int,
        cur_def_power: int,
        atk_crit: int,
        atk_drive: int,
        avail_intercepts: List[Tuple[str, UnitState, int]],
        avail_hand_guards: List[Tuple[CardInstance, int]],
        *,
        has_free_elem: bool,
        has_paid_elem: bool,
        has_unit_pg: bool,
        has_special_pg: bool = False,
        blitz_shield_avail: int = 0,
        blitz_cost_est: float = 0.85,
        guard_aggression: Optional[float] = None,
        params: Optional[PolicyParams] = None,
    ) -> GuardPlan:
        """
        Evaluates No-Guard vs 1-to-pass vs 2-to-pass vs 3-to-pass vs PG using exact
        remaining trigger probabilities and minimal-sacrifice cover cost.
        """
        cfg = params if params is not None else DEFAULT_POLICY_PARAMS
        eff_aggr = cfg.guard_aggression if guard_aggression is None else guard_aggression

        cur_dmg = len(defender_p.damage)
        is_lethal = (cur_dmg + atk_crit >= 6)
        odds = compute_drive_trigger_odds(attacker_p, atk_drive)
        opp_others = _count_opp_other_standing_front_rgs(attacker_p, attacker_unit)

        # Already defending above attack power with 0 drives -> guaranteed no-hit
        need_1 = _shield_needed_for_margin(atk_power, cur_def_power, 0)
        if need_1 == 0 and atk_drive == 0:
            return GuardPlan(mode="no_guard", needed_shield=0, pass_level=0, odds=odds)

        # Clamp aggression to [0.0, 1.0]: higher aggression => more willing to take non-lethal damage / risk 1-to-pass
        aggr = max(0.0, min(1.0, float(eff_aggr)))

        def _best_cover_with_optional_blitz(req_sh: int) -> Optional[GuardCoverSolution]:
            if req_sh <= 0:
                return GuardCoverSolution((), (), 0.0, 0)
            direct = solve_minimal_sacrifice_cover(
                defender_p, req_sh, avail_intercepts, avail_hand_guards, is_lethal, params=cfg
            )
            if blitz_shield_avail <= 0:
                return direct
            rem_after_blitz = max(0, req_sh - blitz_shield_avail)
            if rem_after_blitz == 0:
                blitz_sol = GuardCoverSolution((), (), blitz_cost_est, blitz_shield_avail)
            else:
                sub = solve_minimal_sacrifice_cover(
                    defender_p, rem_after_blitz, avail_intercepts, avail_hand_guards, is_lethal, params=cfg
                )
                if sub is None:
                    blitz_sol = None
                else:
                    blitz_sol = GuardCoverSolution(
                        sub.used_intercepts,
                        sub.used_hand,
                        sub.sacrifice_cost + blitz_cost_est,
                        sub.total_shield + blitz_shield_avail,
                    )
            if direct is None:
                return blitz_sol
            if blitz_sol is None:
                return direct
            return blitz_sol if blitz_sol.sacrifice_cost < direct.sacrifice_cost else direct

        # Compute minimal-sacrifice covers for 1-to-pass, 2-to-pass, and (rarely) 3-to-pass
        cover_1 = _best_cover_with_optional_blitz(need_1)

        need_2 = _shield_needed_for_margin(atk_power, cur_def_power, 10000) if atk_drive >= 1 else need_1
        cover_2 = (
            _best_cover_with_optional_blitz(need_2)
            if (atk_drive >= 1 and need_2 > need_1)
            else None
        )

        need_3 = _shield_needed_for_margin(atk_power, cur_def_power, 20000) if (atk_drive >= 3 and is_lethal) else 0
        cover_3 = (
            _best_cover_with_optional_blitz(need_3)
            if (need_3 > need_2 and odds.p_ge_2 >= 0.12)
            else None
        )

        # Risk weight of letting this attack hit (in card-sacrifice equivalents)
        if is_lethal:
            hit_penalty = cfg.hit_penalty_lethal
        elif cur_dmg == 4 and atk_crit == 1:
            # At 4 dmg, a crit trigger during drive check makes the attack lethal!
            hit_penalty = cfg.hit_penalty_dmg4 + cfg.crit_risk_weight_dmg4 * odds.p_any_crit + (0.6 if opp_others >= 1 else 0.0)
        elif atk_crit >= 2:
            hit_penalty = cfg.hit_penalty_crit2 + 0.5 * cur_dmg
        elif cur_dmg == 3:
            hit_penalty = cfg.hit_penalty_dmg3 + 1.8 * odds.p_any_crit
        elif cur_dmg == 2:
            hit_penalty = cfg.hit_penalty_dmg2 + 1.1 * odds.p_any_crit
        elif cur_dmg == 1:
            hit_penalty = cfg.hit_penalty_dmg1 + 0.7 * odds.p_any_crit
        else:
            # 0 damage: taking 1 damage supplies CB1; only guard if ultra-cheap (e.g. 1 rested intercept)
            hit_penalty = cfg.hit_penalty_dmg0_nodrive if atk_drive == 0 else max(0.10, cfg.hit_penalty_dmg0_nodrive - 0.17)

        # Adjust hit penalty by guard_aggression (0.5 is neutral)
        hit_penalty *= (1.15 - 0.30 * aggr)

        # Evaluate candidate options: (total_expected_cost, mode, needed_shield, pass_level, cover)
        options: List[Tuple[float, str, int, int, Optional[GuardCoverSolution]]] = []

        # Option 0: No-Guard (always evaluated; for lethal it's only picked if nothing else is affordable)
        p_hit_if_no_guard = 1.0 if need_1 > 0 else odds.p_ge_1
        no_guard_score = hit_penalty * p_hit_if_no_guard
        options.append((no_guard_score, "no_guard", 0, 0, None))

        # Option 1: 1-to-pass
        if cover_1 is not None and need_1 > 0:
            p_break_1 = odds.p_ge_1 if atk_drive >= 1 else 0.0
            score_1 = cover_1.sacrifice_cost + hit_penalty * p_break_1
            options.append((score_1, "normal", need_1, 1, cover_1))

        # Option 2: 2-to-pass
        if cover_2 is not None and need_2 > 0:
            p_break_2 = (odds.p_ge_2 + 0.5 * odds.p_ot) if atk_drive >= 2 else (0.5 * odds.p_ot)
            score_2 = cover_2.sacrifice_cost + hit_penalty * p_break_2
            options.append((score_2, "normal", need_2, 2, cover_2))

        # Option 3: 3-to-pass (lethal triple-drive fallback when PG unavailable/expensive)
        if cover_3 is not None and need_3 > 0:
            p_break_3 = 0.5 * odds.p_ot
            score_3 = cover_3.sacrifice_cost + hit_penalty * p_break_3
            options.append((score_3, "normal", need_3, 3, cover_3))

        # Option 4: Perfect Guard (Elementaria / Unit PG / Special PG)
        pg_cost = _estimate_pg_cost(
            defender_p,
            has_free_elem=has_free_elem,
            has_paid_elem=has_paid_elem,
            has_unit_pg=has_unit_pg,
            has_special_pg=has_special_pg,
            is_lethal=is_lethal,
            cur_dmg=cur_dmg,
            atk_crit=atk_crit,
            opp_standing_others=opp_others,
            params=cfg,
        )
        if pg_cost is not None:
            # Prevent burning a paid PG on a tiny non-VC attack that can be cheaply covered
            if (
                not has_free_elem
                and attacker_unit.circle != "VC"
                and atk_drive == 0
                and cover_1 is not None
                and need_1 <= 15000
                and cover_1.sacrifice_cost <= 1.25
            ):
                pg_cost += 1.50
            options.append((pg_cost, "pg", need_2 if atk_drive >= 2 else need_1, 0, None))

        # Pick minimum expected cost option deterministically
        best_score, best_mode, best_need, best_pass, best_cover = min(
            options,
            key=lambda x: (round(x[0], 6), 0 if x[1] == "normal" else (1 if x[1] == "pg" else 2), x[2]),
        )

        # Safety: if lethal and we chose no_guard despite having any legal defense, force best defense
        if is_lethal and best_mode == "no_guard":
            defenses = [o for o in options if o[1] != "no_guard"]
            if defenses:
                best_score, best_mode, best_need, best_pass, best_cover = min(
                    defenses,
                    key=lambda x: (round(x[0], 6), 0 if x[1] == "pg" else 1, x[2]),
                )

        return GuardPlan(
            mode=best_mode,
            needed_shield=best_need,
            pass_level=best_pass,
            odds=odds,
            cover=best_cover,
        )
