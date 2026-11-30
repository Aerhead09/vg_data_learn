"""
Structured Card Effect Primitives & Declarative Registry (Phase 3A)
===================================================================
Enables defining card skills ([ACT], [AUTO]) declaratively as structured
data (`EffectSpec` / JSON dicts: timing + condition + cost + effects) rather
than writing bespoke procedural Python if/else code for every new card.

Fully compliant with CR 4.59 & EngineAPI.md:
- Never mutates read-only `CardInstance` attributes.
- Uses canonical engine APIs (`pay_cb`, `pay_sb`, `pay_eb`, `draw_cards`,
  `counter_charge`, `place_unit_on_rc`, `discard_from_hand`, `record_stat`).
- Always calls `game.rng.shuffle(p.deck)` after any deck search / top-look.
- Enforces Sentinel call restriction (`not c.is_sentinel`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from core.models import CardInstance, PlayerState, UnitState


@dataclass(frozen=True)
class EffectSpec:
    """Declarative representation of a single card ability."""

    effect_id: str
    card_pattern: str  # Exact name or substring match
    timing: str  # "on_place_rc", "on_attack", "on_end_of_battle", "on_when_vg_attacked", "act_main"
    condition: Dict[str, Any] = field(default_factory=dict)
    cost: Dict[str, Any] = field(default_factory=dict)
    effects: Tuple[Dict[str, Any], ...] = ()
    exact_name: bool = False

    def matches_card(self, card_name: str) -> bool:
        if self.exact_name:
            return card_name == self.card_pattern
        return self.card_pattern in card_name

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "EffectSpec":
        return cls(
            effect_id=str(data["effect_id"]),
            card_pattern=str(data["card_pattern"]),
            timing=str(data["timing"]),
            condition=dict(data.get("condition") or {}),
            cost=dict(data.get("cost") or {}),
            effects=tuple(dict(e) for e in (data.get("effects") or ())),
            exact_name=bool(data.get("exact_name", False)),
        )


def _check_condition(
    game: Any,
    p: PlayerState,
    opp: PlayerState,
    spec: EffectSpec,
    *,
    unit: Optional[UnitState] = None,
    booster: Optional[UnitState] = None,
    from_hand: Optional[bool] = None,
) -> bool:
    cond = spec.condition
    if not cond:
        return True

    if "min_vg_grade" in cond and p.vg_grade() < int(cond["min_vg_grade"]):
        return False
    if "min_opp_vg_grade" in cond and opp.vg_grade() < int(cond["min_opp_vg_grade"]):
        return False
    if "vg_name_contains" in cond and not p.vg_has_name(str(cond["vg_name_contains"])):
        return False
    if "phase_not" in cond and game.phase == str(cond["phase_not"]):
        return False
    if "phase_is" in cond and game.phase != str(cond["phase_is"]):
        return False
    if "from_hand" in cond and from_hand is not None and bool(from_hand) != bool(cond["from_hand"]):
        return False
    if "circle_in" in cond and unit is not None and unit.circle not in cond["circle_in"]:
        return False
    if "circle_not" in cond and unit is not None and unit.circle == str(cond["circle_not"]):
        return False
    if "min_rg_count" in cond and p.rg_count < int(cond["min_rg_count"]):
        return False
    if "min_total_units" in cond:
        tot = (1 if p.vc is not None else 0) + p.rg_count
        if tot < int(cond["min_total_units"]):
            return False
    if cond.get("requires_boost", False) and booster is None:
        return False
    if "min_damage" in cond and len(p.damage) < int(cond["min_damage"]):
        return False
    if "min_deck" in cond and len(p.deck) < int(cond["min_deck"]):
        return False
    if cond.get("requires_persona_ride", False) and not p.persona_ride_active:
        return False
    if cond.get("requires_order_played", False) and p.orders_played_this_turn <= 0:
        return False
    if cond.get("more_rgs_than_opp", False) and p.rg_count <= opp.rg_count:
        return False
    if "once_per_turn_key" in cond and unit is not None:
        if unit.used_1_per_turn.get(str(cond["once_per_turn_key"]), False):
            return False
    return True


def _can_pay_cost(
    game: Any,
    p: PlayerState,
    cost: Dict[str, Any],
    *,
    unit: Optional[UnitState] = None,
    card: Optional[CardInstance] = None,
) -> bool:
    if not cost:
        return True

    cb = int(cost.get("cb", 0))
    if cb > 0 and not game.can_pay_cb(p, cb):
        return False

    sb = int(cost.get("sb", 0))
    if sb > 0:
        excl = cost.get("sb_exclude_names") or []
        avail_soul = [c for c in p.soul if not any(ex in c.name for ex in excl)]
        if len(avail_soul) < sb:
            return False

    eb = int(cost.get("eb", 0))
    if eb > 0 and p.energy < eb:
        return False

    if cost.get("retire_self", False) or cost.get("soul_self", False) or cost.get("bottom_deck_self", False):
        if unit is None or unit.circle == "VC" or p.rc.get(unit.circle) is not unit:
            return False

    if cost.get("bind_self_drop", False):
        if card is None or card not in p.drop:
            return False

    disc = int(cost.get("discard_hand", 0))
    if disc > 0:
        legal_hand = [c for c in p.hand if not c.is_pseudo_ticket and "Persona Shield" not in c.name]
        if len(legal_hand) < disc:
            return False

    return True


def _pay_cost(
    game: Any,
    policy: Any,
    p: PlayerState,
    cost: Dict[str, Any],
    source_name: str,
    *,
    unit: Optional[UnitState] = None,
    card: Optional[CardInstance] = None,
) -> bool:
    if not _can_pay_cost(game, p, cost, unit=unit, card=card):
        return False

    cb = int(cost.get("cb", 0))
    if cb > 0 and not game.pay_cb(p, cb, source_card=source_name):
        return False

    sb = int(cost.get("sb", 0))
    if sb > 0:
        excl = cost.get("sb_exclude_names") or None
        if not game.pay_sb(p, sb, exclude_names=excl):
            return False

    eb = int(cost.get("eb", 0))
    if eb > 0 and not game.pay_eb(p, eb):
        return False

    if cost.get("retire_self", False) and unit is not None:
        p.rc[unit.circle] = None
        p.drop.append(unit.card)
    elif cost.get("soul_self", False) and unit is not None:
        p.rc[unit.circle] = None
        p.soul.append(unit.card)
    elif cost.get("bottom_deck_self", False) and unit is not None:
        p.rc[unit.circle] = None
        game.move_card_to_deck_bottom(p, unit.card)

    if cost.get("bind_self_drop", False) and card is not None and card in p.drop:
        p.drop.remove(card)
        p.bind.append(card)

    disc = int(cost.get("discard_hand", 0))
    for _ in range(disc):
        chosen = policy.choose_discard_card(p, for_stride=False, is_guard_step=False)
        if chosen is None:
            return False
        game.discard_from_hand(p, chosen, reason=f"{source_name} Cost")

    return True


def execute_effect_spec(
    game: Any,
    policy: Any,
    p: PlayerState,
    opp: PlayerState,
    spec: EffectSpec,
    *,
    unit: Optional[UnitState] = None,
    card: Optional[CardInstance] = None,
    booster: Optional[UnitState] = None,
    from_hand: Optional[bool] = None,
) -> bool:
    """Evaluates condition, pays cost, and resolves all primitive effects of `spec`."""
    if not _check_condition(
        game, p, opp, spec, unit=unit, booster=booster, from_hand=from_hand
    ):
        return False

    src_card = card if card is not None else (unit.card if unit is not None else None)
    src_name = src_card.name if src_card is not None else spec.card_pattern

    if not _pay_cost(game, policy, p, spec.cost, src_name, unit=unit, card=src_card):
        return False

    opt_key = spec.condition.get("once_per_turn_key")
    if opt_key and unit is not None:
        unit.used_1_per_turn[str(opt_key)] = True

    game.record_stat(p, src_name, "skill_activations", 1)

    for eff in spec.effects:
        op = str(eff.get("op", ""))
        val = int(eff.get("amount", 0))

        if op == "power_turn" and unit is not None:
            unit.power_turn += val
        elif op == "power_battle" and unit is not None:
            unit.power_battle += val
        elif op == "crit_turn" and unit is not None:
            unit.crit_turn += val
        elif op == "crit_battle" and unit is not None:
            unit.crit_battle += val
        elif op == "vg_power_battle" and p.vc is not None:
            p.vc.power_battle += val
            game.record_stat(p, src_name, "guarded_with", 1)
            game.record_stat(p, src_name, "total_shield_value", val)
        elif op == "draw" and val > 0:
            if len(p.deck) >= val:
                game.draw_cards(p, val, reason=f"{src_name} [{spec.effect_id}]", source_card=src_name)
        elif op == "counter_charge" and val > 0:
            game.counter_charge(p, val, source_card=src_name)
        elif op == "soul_charge" and val > 0:
            for _ in range(min(val, len(p.deck))):
                p.soul.append(p.deck.pop(0))
        elif op == "energy_charge" and val > 0:
            p.energy = min(10, p.energy + val)
        elif op == "stand_self" and unit is not None and not getattr(unit, "cannot_stand", False):
            unit.rested = False
        elif op == "retire_opp_rg":
            for slot in ("FL", "FR", "BL", "BC", "BR"):
                ou = opp.rc.get(slot)
                if ou is not None and not getattr(ou, "cannot_be_chosen", False):
                    opp.rc[slot] = None
                    opp.drop.append(ou.card)
                    break
        elif op == "top_look_call":
            look = int(eff.get("look", 5))
            max_grade = int(eff.get("max_grade", p.vg_grade()))
            cands = [
                c for c in p.deck[:look]
                if c.is_unit and not c.is_trigger and not c.is_sentinel and c.base_grade <= max_grade
            ]
            if cands:
                cands.sort(key=lambda c: (-c.base_grade, -c.base_power, c.name, str(c.uid)))
                chosen = cands[0]
                slot = policy.pick_best_rc_slot_for_call(p, chosen)
                if slot is not None:
                    p.deck.remove(chosen)
                    game.rng.shuffle(p.deck)
                    nu = game.place_unit_on_rc(p, chosen, slot, called_by_ability=True, source_card=src_name)
                    game.record_stat(p, src_name, "units_called_by_skill", 1)
                    if eff.get("trigger_on_place", True):
                        policy.resolve_on_place_rc(p, nu, from_hand=False)
                else:
                    game.rng.shuffle(p.deck)
            else:
                game.rng.shuffle(p.deck)
        elif op == "top_look_add_hand":
            look = int(eff.get("look", 5))
            min_g = int(eff.get("min_grade", 0))
            max_g = int(eff.get("max_grade", 4))
            cands = [
                c for c in p.deck[:look]
                if c.is_unit and not c.is_trigger and min_g <= c.base_grade <= max_g
            ]
            if cands:
                cands.sort(key=lambda c: (-c.base_grade, -c.base_power, c.name, str(c.uid)))
                chosen = cands[0]
                p.deck.remove(chosen)
                p.hand.append(chosen)
                p.drawn_set_this_game.add(chosen.name)
                game.record_stat(p, chosen.name, "total_drawn", 1)
                game.record_stat(p, src_name, "cards_drawn", 1)
            game.rng.shuffle(p.deck)

    return True


class EffectPrimitiveRegistry:
    """Registry holding declarative `EffectSpec` definitions grouped by timing."""

    def __init__(self):
        self._by_timing: Dict[str, List[EffectSpec]] = {}

    def register(self, spec: EffectSpec) -> None:
        bucket = self._by_timing.setdefault(spec.timing, [])
        bucket[:] = [s for s in bucket if s.effect_id != spec.effect_id]
        bucket.append(spec)

    def register_many(self, specs: Sequence[EffectSpec | Dict[str, Any]]) -> None:
        for item in specs:
            self.register(item if isinstance(item, EffectSpec) else EffectSpec.from_dict(item))

    def get_matching(self, timing: str, card_name: str) -> List[EffectSpec]:
        return [s for s in self._by_timing.get(timing, ()) if s.matches_card(card_name)]

    def clear(self) -> None:
        self._by_timing.clear()

    def resolve_for_card(
        self,
        game: Any,
        policy: Any,
        p: PlayerState,
        opp: PlayerState,
        timing: str,
        *,
        unit: Optional[UnitState] = None,
        card: Optional[CardInstance] = None,
        booster: Optional[UnitState] = None,
        from_hand: Optional[bool] = None,
    ) -> int:
        target_card = card if card is not None else (unit.card if unit is not None else None)
        if target_card is None:
            return 0
        fired = 0
        for spec in self.get_matching(timing, target_card.name):
            if execute_effect_spec(
                game,
                policy,
                p,
                opp,
                spec,
                unit=unit,
                card=target_card,
                booster=booster,
                from_hand=from_hand,
            ):
                fired += 1
        return fired


# Global registry (opt-in for newly registered declarative cards; empty by default so legacy decks are unaffected)
GLOBAL_EFFECT_REGISTRY = EffectPrimitiveRegistry()
