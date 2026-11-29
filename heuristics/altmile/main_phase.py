"""Altmile Policy: Main Phase & On-Place RC Mixin."""

from typing import Dict, List, Tuple
from core.models import PlayerState, CardInstance, UnitState

MAX_MAIN_ACTIONS = 12

_ALT_G3 = "G3 Blue Sky Knight, Altmile"
_SIC = "G1 Laurel Knight, Sicilus"
_FRONT_RULES: Tuple[Tuple[str, int], ...] = (
    ("Yscudyyd", 100), ("Twin Sword", 95), ("Livarot", 90),
    ("Great Spear", 88), ("Zero", 85), ("Turnarr", 82),
)
_BACK_RULES: Tuple[Tuple[str, int], ...] = (
    ("G1 Lake Maiden, Lien (Aichi)", 95), ("G1 Cerrgaon", 90), ("G1 Inflame Lion", 88), ("G1 Lustration Dragon", 80),
)


def _call_rank_key(c: CardInstance, rules: Tuple[Tuple[str, int], ...], default: int = 70):
    score = next((s for pat, s in rules if pat in c.name), default)
    return (-score, -c.base_power, -c.base_grade, c.name, c.uid)


def _g2_drop_candidates(p: PlayerState) -> List[CardInstance]:
    return sorted(
        [
            x for x in p.drop
            if x.is_unit and p.effective_grade_in_zone(x, "drop") == 2
            and x.name != "G2 Protection Twincast (Regalis Piece)"
        ],
        key=lambda x: (1 if "Whitfred" in x.name else 0, -x.base_power, x.name, x.uid),
    )


class MainPhaseMixin:
    """Mixin for Main Phase and On-Place RC decisions in Altmile."""

    def on_place_rc_deck(self, p: PlayerState, unit: UnitState, from_hand: bool):
        g, c = self.game, unit.card

        # 1. Twin Sword: On-Place RC with Altmile Crest -> SB2 or CB1 (keep CB>=3) -> Draw 1
        if c.name == "G2 Knight of Twin Sword (10k Shield)" and p.has_altmile_crest:
            if len(p.soul) >= 2 and g.pay_sb(p, 2):
                g.record_stat(p, c.name, "skill_activations", 1)
                g.draw_cards(p, 1, reason="Twin Sword [AUTO] (SB2)", source_card=c.name)
            elif g.can_pay_cb(p, 3) and g.pay_cb(p, 1, source_card=c.name):
                g.record_stat(p, c.name, "skill_activations", 1)
                g.draw_cards(p, 1, reason="Twin Sword [AUTO] (CB1)", source_card=c.name)

        # 2. Great Spear: On-Place RC with Altmile Crest -> EB3 (conserve for Yscudyyd) -> search
        elif c.name == "G3 Knight of Great Spear (G2 in Deck/Drop)" and p.has_altmile_crest:
            has_ysc = not getattr(p, "unique_skill_used_game", False) and any("Yscudyyd" in x.name for x in p.hand)
            if p.energy >= (6 if has_ysc else 3):
                spears = sorted(
                    [x for x in p.deck if x.name == c.name],
                    key=lambda x: (-x.base_power, -x.base_grade, x.name, x.uid),
                )
                if spears and g.pay_eb(p, 3):
                    found = spears[0]
                    p.deck.remove(found)
                    p.hand.append(found)
                    p.drawn_set_this_game.add(found.name)
                    g.record_stat(p, found.name, "total_drawn", 1)
                    g.record_stat(p, c.name, "skill_activations", 1)
                    g.record_stat(p, c.name, "cards_drawn_by_skill", 1)
                    g.rng.shuffle(p.deck)
                    g.log(f"  [Great Spear (EB3)]: Added '{found.name}' to Hand!")

        # 3. Lustration Dragon: Return 2 distinct G2s from Drop to bottom -> +5000
        elif c.name == "G1 Lustration Dragon" and p.has_altmile_crest:
            by_name: Dict[str, CardInstance] = {}
            for x in _g2_drop_candidates(p):
                if x.name not in by_name:
                    by_name[x.name] = x
            if len(by_name) >= 2:
                chosen = list(by_name.values())[:2]
                for x in chosen:
                    p.drop.remove(x)
                    g.move_card_to_deck_bottom(p, x)
                unit.power_turn += 5000
                g.record_stat(p, c.name, "skill_activations", 1)
                g.log(f"  [Lustration Dragon]: Returned {[x.name for x in chosen]} -> +5000 Power!")

        # 4. Lake Maiden, Lien: Draw 1, Discard 1 (+ Bradiark check)
        elif c.name == "G1 Lake Maiden, Lien (Aichi)" and len(p.deck) >= 1:
            g.record_stat(p, c.name, "skill_activations", 1)
            g.draw_cards(p, 1, reason="Lien [AUTO] Loot", source_card=c.name)
            disc = self.choose_discard_card(p, for_stride=False)
            if disc is not None:
                g.discard_from_hand(p, disc, reason="Lien [AUTO] Loot Discard")
                g.log(f"  [Lien [AUTO](RC)]: Drew 1 & Discarded '{disc.name}'!")
                self._ride_check_bradiark_recovery(p, disc)

        # 5. Bradiark: Top-deck scry & +2000 Power
        elif "Bradiark" in c.name:
            opp = g.opponent_of(p)
            if opp.vc is not None and p.vg_grade() <= opp.vg_grade() and len(p.deck) >= 1:
                unit.power_turn += 2000
                top_c = p.deck[0]
                if not top_c.is_trigger and top_c.base_shield == 0 and len(p.deck) > 5:
                    p.deck.pop(0)
                    p.deck.append(top_c)
                    act = "bottomed"
                else:
                    act = "kept"
                g.record_stat(p, c.name, "skill_activations", 1)
                g.log(f"  [Bradiark (RC)]: Top '{top_c.name}' {act} & +2000 Power!")

    def execute_main_phase(self, p: PlayerState):
        self.execute_prison_bailout(p)
        for _ in range(MAX_MAIN_ACTIONS):
            if self.game.check_timing():
                break
            mutated = any((
                self._main_activate_sicilus(p),
                self._main_play_orders(p),
                self._main_deploy_front_row(p),
                self._main_deploy_back_row(p),
                self._main_activate_pir(p),
            ))
            if not mutated:
                break

    def _main_activate_sicilus(self, p: PlayerState) -> bool:
        g = self.game
        if not (p.vg_has_name("Blue Sky Knight, Altmile") or p.g_zone_face_up_count >= 1):
            return False
        if any(c.name == _ALT_G3 for c in p.hand):
            return False
        sicilus = [c for c in p.hand if c.name == _SIC]
        alt_drop = [c for c in p.drop if c.name == _ALT_G3]
        alt_deck = [c for c in p.deck if c.name == _ALT_G3]
        if not sicilus or not (alt_drop or alt_deck):
            return False

        sic = sicilus[0]
        g.discard_from_hand(p, sic, reason="Sicilus [ACT](Hand) Cost")
        g.record_stat(p, sic.name, "skill_activations", 1)
        if alt_drop:
            found = alt_drop[0]
            p.drop.remove(found)
        else:
            found = alt_deck[0]
            p.deck.remove(found)
            g.rng.shuffle(p.deck)
        p.hand.append(found)
        p.drawn_set_this_game.add(found.name)
        g.record_stat(p, found.name, "total_drawn", 1)
        g.record_stat(p, sic.name, "cards_drawn_by_skill", 1)
        g.log(f"  [Sicilus (Hand)]: Fetched '{found.name}' to Hand!")
        return True

    def _main_play_orders(self, p: PlayerState) -> bool:
        before = p.orders_played_this_turn
        self.play_keter_top_deck_orders(p)
        return p.orders_played_this_turn > before

    def _main_deploy_front_row(self, p: PlayerState) -> bool:
        vg_g = p.vg_grade()
        if vg_g < 2:
            return False
        alt_cnt = sum(1 for x in p.hand if x.name == _ALT_G3)
        for slot in ("FL", "FR"):
            if p.rc.get(slot) is not None:
                continue
            attackers = [
                c for c in p.hand
                if c.is_unit and not c.is_sentinel and not c.is_trigger
                and 2 <= c.base_grade <= vg_g
                and not (c.name == _ALT_G3 and alt_cnt <= 1)
            ]
            if attackers:
                chosen = min(attackers, key=lambda c: _call_rank_key(c, _FRONT_RULES))
                p.hand.remove(chosen)
                u = self.game.place_unit_on_rc(p, chosen, slot, called_by_ability=False)
                self.resolve_on_place_rc(p, u, from_hand=True)
                return True
        return False

    def _main_deploy_back_row(self, p: PlayerState) -> bool:
        if p.vg_grade() < 2 or self.should_conserve_rear_guards_against_prison(p):
            return False
        fodder_cnt = sum(1 for x in p.hand if x.name in (_ALT_G3, _SIC))
        for slot in sorted(("BL", "BC", "BR"), key=lambda s: (1 if s == "BC" else 0, s)):
            if p.rc.get(slot) is not None:
                continue
            boosters = [
                c for c in p.hand
                if c.is_unit and not c.is_sentinel and not c.is_trigger and c.base_grade == 1
                and not (c.name == _SIC and fodder_cnt <= 1)
            ]
            if boosters:
                chosen = min(boosters, key=lambda c: _call_rank_key(c, _BACK_RULES))
                p.hand.remove(chosen)
                u = self.game.place_unit_on_rc(p, chosen, slot, called_by_ability=False)
                self.resolve_on_place_rc(p, u, from_hand=True)
                return True
        return False

    def _main_activate_pir(self, p: PlayerState) -> bool:
        if not p.has_altmile_crest:
            return False
        for s in ("FL", "FR", "BL", "BC", "BR"):
            u = p.rc.get(s)
            if u is not None and u.card.name == "G1 Knight of Reform, Pir" and not u.used_1_per_turn.get("pir"):
                g2_drop = _g2_drop_candidates(p)
                if g2_drop:
                    t = g2_drop[0]
                    u.used_1_per_turn["pir"] = True
                    p.drop.remove(t)
                    self.game.move_card_to_deck_bottom(p, t)
                    u.power_turn += 2000
                    self.game.record_stat(p, u.card.name, "skill_activations", 1)
                    self.game.log(f"  [Pir (RC)]: Returned '{t.name}' -> +2000 Power!")
                    return True
        return False
