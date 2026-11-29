"""Liciafell: Guard Step, Phantom Skill & Defense Preservation Mixin."""

from typing import Dict, List, Tuple
from core.models import CardInstance, PlayerState, UnitState

_SOUL_PROTECT = ["リヴェサル", "ルティカ", "チェルナーチカ", "エルベリーナ", "ミーファ", "赫月"]


def _guard_sort_cards(cards: List[CardInstance]) -> List[CardInstance]:
    return sorted(cards, key=lambda c: (-c.base_power, -c.base_grade, c.name, c.uid))


class GuardDefenseMixin:
    """Handles Liciafell Phantom Skill, special GC costs, and hand/intercept holds."""

    def on_when_vg_attacked_auto(
        self,
        defender_p: PlayerState,
        attacker_p: PlayerState,
        attacker_unit: UnitState,
        atk_power: int,
        cur_def_power: int,
    ) -> int:
        """Phantom Skill [AUTO](VC)[1/Turn]: Bind 1 Crimson Moon -> Call unique Moonflowers from Soul to GC."""
        if (
            defender_p.vc is None
            or defender_p.vg_grade() < 3
            or not defender_p.vg_has_name("リシアフェール")
            or getattr(defender_p, "liciafell_phantom_turn", -1) == self.game.turn
        ):
            return cur_def_power

        margin = 10000 if self.game.get_unit_drive(attacker_p, attacker_unit) >= 1 else 0
        if cur_def_power > atk_power + margin:
            return cur_def_power

        cur_dmg = len(defender_p.damage)
        atk_crit = self.game.get_unit_crit(attacker_p, attacker_unit)
        is_lethal = (cur_dmg + atk_crit >= 6)
        if not is_lethal and atk_crit == 1 and cur_dmg == 0:
            return cur_def_power

        is_vc_attack = (attacker_unit.circle == "VC")
        deficit = atk_power + margin - cur_def_power
        is_massive = (atk_power >= 35000 or deficit >= 20000)
        is_danger = (cur_dmg >= 5 or (cur_dmg >= 4 and atk_crit >= 2))
        if not (is_vc_attack or is_massive or is_danger):
            return cur_def_power

        cm_drop = _guard_sort_cards([c for c in defender_p.drop if "赫月" in c.name])
        cm_soul = _guard_sort_cards([c for c in defender_p.soul if "赫月" in c.name])
        cm_hand = _guard_sort_cards([c for c in defender_p.hand if "赫月" in c.name])
        if cm_drop:
            cm_card, src_zone = cm_drop[0], "Drop"
        elif cm_soul:
            cm_card, src_zone = cm_soul[0], "Soul"
        elif cm_hand:
            cm_card, src_zone = cm_hand[0], "Hand"
        else:
            return cur_def_power

        unique_mf: Dict[str, Tuple[CardInstance, int]] = {}
        for c in _guard_sort_cards(defender_p.soul):
            if c is cm_card or "月華" not in c.name or not c.is_unit or c.name in unique_mf:
                continue
            sh = self.game.get_card_shield_value(defender_p, attacker_p, c, from_hand=False)
            if sh > 0:
                unique_mf[c.name] = (c, sh)

        if not unique_mf:
            return cur_def_power

        sorted_mf = sorted(
            unique_mf.values(),
            key=lambda item: (-item[1], -item[0].base_power, item[0].name, item[0].uid),
        )
        needed = ((atk_power + margin - cur_def_power) // 5000 + 1) * 5000
        acc = 0
        selected: List[Tuple[CardInstance, int]] = []
        for c, sh in sorted_mf:
            selected.append((c, sh))
            acc += sh
            if acc >= needed:
                break

        if not selected:
            return cur_def_power

        atk_drive = self.game.get_unit_drive(attacker_p, attacker_unit)
        orch_margin = 10000 if (atk_drive >= 2 and (is_lethal or atk_crit >= 2 or cur_dmg >= 4)) else 0
        rem_needed = max(0, ((atk_power + orch_margin - (cur_def_power + acc)) // 5000 + 1) * 5000)
        if rem_needed > 0:
            if not is_lethal and atk_crit == 1 and ((cur_dmg <= 2 and rem_needed >= 15000) or (cur_dmg == 3 and rem_needed >= 25000)):
                return cur_def_power
            has_pg = any(c.is_sentinel and not c.is_blitz_order for c in defender_p.hand)
            if has_pg and (is_lethal or rem_needed >= 30000 or (atk_crit >= 2 and rem_needed >= 20000)):
                return cur_def_power
            hand_sh = sum(
                self.game.get_card_shield_value(defender_p, attacker_p, c, from_hand=True)
                for c in defender_p.hand if c.is_unit and not c.is_sentinel
            )
            if cur_def_power + acc + hand_sh <= atk_power:
                return cur_def_power

        (defender_p.drop if src_zone == "Drop" else (defender_p.soul if src_zone == "Soul" else defender_p.hand)).remove(cm_card)
        defender_p.bind.append(cm_card)
        defender_p.liciafell_phantom_turn = self.game.turn

        called_names = []
        for c, sh in selected:
            defender_p.soul.remove(c)
            defender_p.gc.append(c)
            if "ルティカ" in c.name and sh >= 10000:
                drop_mf = sorted(
                    [x for x in defender_p.drop if "月華" in x.name],
                    key=lambda x: (1 if "ヴィレア" in x.name else 0, -x.base_power, x.name, x.uid),
                )
                if drop_mf:
                    r_card = drop_mf[0]
                    defender_p.drop.remove(r_card)
                    self.game.move_card_to_deck_bottom(defender_p, r_card)

            defender_p.vc.power_battle += sh
            cur_def_power += sh
            self.game.record_stat(defender_p, c.name, "guarded_with", 1)
            self.game.record_stat(defender_p, c.name, "total_shield_value", sh)
            called_names.append(f"{c.name}(+{sh})")

        self.game.record_stat(defender_p, defender_p.vc.card.name, "skill_activations", 1)
        self.game.log(
            f"  [Phantom Skill]: Bound '{cm_card.name}' ({src_zone}) -> Soul Guard: {', '.join(called_names)} (Def: {cur_def_power})"
        )
        return cur_def_power

    def pay_special_gc_cost_on_place(self, defender_p: PlayerState, card: CardInstance, sh: int):
        """Pays on-GC costs for Misbah, Habitable Zone, Rutica, and Henieytrack without super()."""
        if "ミスバーフ" in card.name and sh >= 15000:
            if defender_p.energy >= 2:
                self.game.pay_eb(defender_p, 2)
            elif len(defender_p.soul) >= 1:
                self.game.pay_sb(defender_p, 1, exclude_names=_SOUL_PROTECT)
        elif "ハビタブルゾォン" in card.name and len(defender_p.deck) > 8:
            if defender_p.energy >= 3 and self.game.pay_eb(defender_p, 3):
                self.game.record_stat(defender_p, card.name, "skill_activations", 1)
                self.game.draw_cards(defender_p, 1, reason="Habitable Zone GC Draw", source_card=card.name)
            elif defender_p.face_up_damage_count >= 3 and self.game.pay_cb(defender_p, 1, source_card=card.name):
                self.game.record_stat(defender_p, card.name, "skill_activations", 1)
                self.game.draw_cards(defender_p, 1, reason="Habitable Zone GC Draw", source_card=card.name)
        elif "ルティカ" in card.name and sh >= 10000:
            drop_mf = sorted(
                [x for x in defender_p.drop if "月華" in x.name],
                key=lambda x: (1 if "ヴィレア" in x.name else 0, -x.base_power, x.name, x.uid),
            )
            if drop_mf:
                r_card = drop_mf[0]
                defender_p.drop.remove(r_card)
                self.game.move_card_to_deck_bottom(defender_p, r_card)
        elif "ヘニエイトラック" in card.name and sh >= 10000 and len(defender_p.soul) >= 1:
            self.game.pay_sb(defender_p, 1, exclude_names=_SOUL_PROTECT)

    def should_preserve_in_hand_for_guard(
        self, defender_p: PlayerState, card: CardInstance, is_lethal: bool
    ) -> bool:
        """Preserves the last G3 Liciafell copy in hand for Persona Ride unless facing lethal."""
        if is_lethal:
            return False
        if "リシアフェール" in card.name and card.base_grade >= 3:
            cnt = sum(1 for c in defender_p.hand if "リシアフェール" in c.name and c.base_grade >= 3)
            if cnt <= 1:
                return True
        return False

    def should_preserve_intercept(
        self, defender_p: PlayerState, slot: str, unit: UnitState, sh: int, is_lethal: bool
    ) -> bool:
        """Preserves Elberina on RC for offensive turns unless facing lethal."""
        if not is_lethal and "エルベリーナ" in unit.card.name:
            return True
        return False
