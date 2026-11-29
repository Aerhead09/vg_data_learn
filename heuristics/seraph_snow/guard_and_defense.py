"""Seraph Snow: Guard Step, Melting Heart Blitz Order & Defense Preservation Mixin."""

from core.models import CardInstance, PlayerState, UnitState


class GuardDefenseMixin:
    """Handles Melting Heart Blitz Order and hand/intercept guard preservation."""

    def on_when_vg_attacked_auto(
        self,
        defender_p: PlayerState,
        attacker_p: PlayerState,
        attacker_unit: UnitState,
        atk_power: int,
        cur_def_power: int,
    ) -> int:
        """Resolves Blitz Order '炸裂！メルティング・ハート！' (SB1 -> -5000 per Prison card)."""
        if defender_p.vc is None or atk_power < cur_def_power:
            return cur_def_power

        prison_count = len(getattr(defender_p, "prison_cards", []))
        if (
            defender_p.orders_played_this_turn < defender_p.order_limit_this_turn
            and not getattr(defender_p, "only_persona_shield_order", False)
            and defender_p.vg_grade() >= 2
            and prison_count > 0
            and len(defender_p.soul) >= 1
        ):
            melting = next(
                (c for c in defender_p.hand if "メルティング・ハート" in c.name or "Melting Heart" in c.name),
                None,
            )
            if melting is not None:
                debuff = 5000 * prison_count
                atk_crit = self.game.get_unit_crit(attacker_p, attacker_unit)
                is_lethal = (len(defender_p.damage) + atk_crit >= 6)
                if is_lethal or len(defender_p.damage) >= 3 or debuff >= 15000 or (atk_power - cur_def_power >= 15000):
                    if self.game.pay_sb(defender_p, 1, exclude_names=["セラス", "Seraph"]):
                        defender_p.hand.remove(melting)
                        defender_p.drop.append(melting)
                        defender_p.orders_played_this_turn += 1
                        attacker_unit.power_turn -= debuff
                        cur_def_power += debuff
                        self.game.record_stat(defender_p, melting.name, "played_as_order", 1)
                        self.game.record_stat(defender_p, melting.name, "guarded_with", 1)
                        self.game.record_stat(defender_p, melting.name, "total_shield_value", debuff)
                        self.game.log(
                            f"  [Blitz Order: Melting Heart]: SB1 -> '{attacker_unit.card.name}' "
                            f"-{debuff} Power ({prison_count} in Prison)!"
                        )
        return cur_def_power

    def should_preserve_in_hand_for_guard(
        self, defender_p: PlayerState, card: CardInstance, is_lethal: bool
    ) -> bool:
        """Preserves last Security Upgrader (while VG <= G3) and Melting Heart unless lethal."""
        if is_lethal:
            return False

        if "アップグレーダー" in card.name or "Upgrader" in card.name:
            upgrader_cnt = sum(1 for c in defender_p.hand if "アップグレーダー" in c.name or "Upgrader" in c.name)
            if upgrader_cnt <= 1 and defender_p.vg_grade() <= 3:
                return True

        if "メルティング・ハート" in card.name or "Melting Heart" in card.name:
            return True

        return False

    def should_preserve_intercept(
        self, defender_p: PlayerState, slot: str, unit: UnitState, sh: int, is_lethal: bool
    ) -> bool:
        return False
