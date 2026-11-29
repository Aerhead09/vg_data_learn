"""Estacion "Kachidoki": Guard & Defensive Response Mixin."""

from core.models import CardInstance, PlayerState, UnitState

_GUARD_SCAN_SLOTS = ("BL", "BC", "BR", "FL", "FR")
_DEBILITATE_SLOTS = ("FL", "FR", "BL", "BC", "BR")


class GuardDefenseMixin:
    """Handles Fredule RC bind-guard, Lead Rabbit/Luvalgros GC triggers, and intercept preservation."""

    def on_when_vg_attacked_auto(
        self,
        defender_p: PlayerState,
        attacker_p: PlayerState,
        attacker_unit: UnitState,
        atk_power: int,
        cur_def_power: int,
    ) -> int:
        """Fredule [AUTO](RC): When G3+ Estacion VG is attacked, bind Fredule from RC for +10,000 Power."""
        if (
            defender_p.vc is None
            or defender_p.vg_grade() < 3
            or not defender_p.vg_has_name("エスタシオン")
            or cur_def_power > atk_power
        ):
            return cur_def_power

        has_pg = not getattr(attacker_p, "sentinel_restrict_current_battle", False) and any(
            c.is_sentinel and (not c.is_blitz_order or defender_p.orders_played_this_turn < defender_p.order_limit_this_turn)
            for c in defender_p.hand
        )
        atk_crit = self.game.get_unit_crit(attacker_p, attacker_unit)
        if has_pg and (atk_crit >= 2 or atk_power - cur_def_power >= 30000 or len(defender_p.damage) >= 5):
            return cur_def_power

        for slot in _GUARD_SCAN_SLOTS:
            u = defender_p.rc.get(slot)
            if u is not None and "フレデュール" in u.card.name:
                defender_p.rc[slot] = None
                defender_p.bind.append(u.card)
                defender_p.vc.power_battle += 10000
                cur_def_power += 10000
                self.game.record_stat(defender_p, u.card.name, "skill_activations", 1)
                self.game.record_stat(defender_p, u.card.name, "total_shield_value", 10000)
                self.game.log(
                    f"  🛡️ [Fredule RC Guard]: Bound '{u.card.name}' from {slot} -> VG +10,000 Power (Def: {cur_def_power})!"
                )
                return cur_def_power

        return cur_def_power

    def pay_special_gc_cost_on_place(self, defender_p: PlayerState, card: CardInstance, sh: int):
        """Lead Rabbit EB2/SB1 cost and Luvalgros GC opponent RG base-power reduction to 5000."""
        if "リード・ラビット" in card.name and sh >= 15000:
            if defender_p.energy >= 2 and self.game.pay_eb(defender_p, 2):
                self.game.record_stat(defender_p, card.name, "skill_activations", 1)
            elif len(defender_p.soul) >= 1 and self.game.pay_sb(defender_p, 1, exclude_names=["エスタシオン"]):
                self.game.record_stat(defender_p, card.name, "skill_activations", 1)

        has_blast = any(defender_p.rc.get(s) is not None and "舞羅主疾" in defender_p.rc[s].card.name for s in _GUARD_SCAN_SLOTS)
        if "ルヴァルグロス" in card.name and has_blast:
            opp = self.game.opponent_of(defender_p)
            cands = [
                (s, u) for s in _DEBILITATE_SLOTS
                if (u := opp.rc.get(s)) is not None and u.card.base_power > 5000
            ]
            if cands:
                t_slot, tgt = min(
                    cands,
                    key=lambda item: (
                        0 if (item[0] in ("FL", "FR") and not item[1].rested) else (1 if item[0] in ("FL", "FR") else 2),
                        -item[1].card.base_power,
                        _DEBILITATE_SLOTS.index(item[0]),
                    ),
                )
                diff = tgt.card.base_power - 5000
                tgt.power_turn -= diff
                self.game.record_stat(defender_p, card.name, "skill_activations", 1)
                self.game.log(
                    f"  🛡️ [Luvalgros GC Skill]: Reduced opponent '{tgt.card.name}' at {t_slot} base power to 5000 (-{diff})!"
                )

    def should_preserve_intercept(
        self, defender_p: PlayerState, slot: str, unit: UnitState, sh: int, is_lethal: bool
    ) -> bool:
        """Allow all intercepts under lethal pressure; otherwise preserve standing FL attacker."""
        if is_lethal:
            return False
        if slot == "FL" and unit is not None and not unit.rested:
            return True
        return False
