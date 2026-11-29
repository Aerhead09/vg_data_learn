"""Varga Dragres "Tensei": Guard & Defensive Response Mixin."""

from core.models import CardInstance, PlayerState, UnitState


class GuardDefenseMixin:
    """Handles Nabilla Drop bind-guard, Misbah GC cost safety, and hand/intercept holds."""

    def on_when_vg_attacked_auto(
        self,
        defender_p: PlayerState,
        attacker_p: PlayerState,
        attacker_unit: UnitState,
        atk_power: int,
        cur_def_power: int,
    ) -> int:
        """Dragritter, Nabilla [AUTO](Drop): Bind self for +10k to G3+ Varga VG."""
        if (
            defender_p.vc is None
            or getattr(defender_p, "nabilla_used_turn", False)
            or defender_p.vg_grade() < 3
            or not defender_p.vg_has_name("ヴァルガ")
            or cur_def_power > atk_power
        ):
            return cur_def_power

        nabilla_in_drop = sorted(
            [c for c in defender_p.drop if "ナビーラ" in c.name],
            key=lambda c: (c.name, c.uid),
        )
        if not nabilla_in_drop:
            return cur_def_power

        has_pg = any(c.is_sentinel for c in defender_p.hand)
        atk_crit = self.game.get_unit_crit(attacker_p, attacker_unit)
        if has_pg and (atk_crit >= 2 or atk_power - cur_def_power >= 25000 or len(defender_p.damage) >= 5):
            return cur_def_power
        if len(defender_p.damage) <= 2 and atk_crit == 1:
            return cur_def_power

        c = nabilla_in_drop[0]
        defender_p.drop.remove(c)
        defender_p.bind.append(c)
        defender_p.nabilla_used_turn = True
        defender_p.vc.power_battle += 10000
        cur_def_power += 10000
        self.game.record_stat(defender_p, c.name, "skill_activations", 1)
        self.game.record_stat(defender_p, c.name, "total_shield_value", 10000)
        self.game.log(
            f"  🛡️ [Nabilla AUTO (Drop)]: Bound from Drop -> VG gets +10,000 Power (VG Power: {cur_def_power})!"
        )
        return cur_def_power

    def pay_special_gc_cost_on_place(self, defender_p: PlayerState, card: CardInstance, sh: int):
        """Misbah GC cost: prioritize EB2, else SB1 while preserving Varga in Soul."""
        if "ミスバーフ" in card.name and sh >= 15000:
            if defender_p.energy >= 2 and self.game.pay_eb(defender_p, 2):
                self.game.record_stat(defender_p, card.name, "skill_activations", 1)
            elif len(defender_p.soul) >= 1 and self.game.pay_sb(defender_p, 1, exclude_names=["ヴァルガ"]):
                self.game.record_stat(defender_p, card.name, "skill_activations", 1)

    def should_preserve_in_hand_for_guard(
        self, defender_p: PlayerState, card: CardInstance, is_lethal: bool
    ) -> bool:
        """Preserve 1 G3 Varga in hand for Persona Ride / ACT bind unless lethal."""
        if not is_lethal and "ヴァルガ" in card.name:
            vargas_in_hand = sum(1 for c in defender_p.hand if "ヴァルガ" in c.name)
            if vargas_in_hand <= 1:
                return True
        return False

    def should_preserve_intercept(
        self, p: PlayerState, slot: str, unit: UnitState, needed_shield: int, is_lethal: bool
    ) -> bool:
        """Preserve Shuura on RC for revival/multi-attack unless lethal."""
        if not is_lethal and unit is not None and "シュウラ" in unit.card.name:
            return True
        return False
