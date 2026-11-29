"""Chronojet Policy: Battle Phase, Time Leap & Nextage Restand Mixin."""

from typing import Optional, Tuple
from core.models import CardInstance, PlayerState, UnitState

MAX_ATTACKS_PER_TURN = 6
_FRONT, _BACK, _ALL = ("FL", "FR"), ("BL", "BR", "BC"), ("FL", "FR", "BL", "BC", "BR")
_FATE_RANKS = (("アップストリーム", 90), ("ナアマ", 85), ("バリフ", 82), ("ジジ", 80))
_G1_RANKS = (("ジジ", 95), ("クロックワイズ", 80), ("スチームブレス", 70))


def _is_jet(name: str) -> bool:
    return "Chronojet" in name or "クロノジェット" in name


def _rkey(c: CardInstance, rules: Tuple[Tuple[str, int], ...], default: int = 50):
    sc = next((v for p, v in rules if p in c.name), default)
    return (-sc, -c.base_power, -c.base_grade, c.name, c.uid)


class BattlePhaseMixin:
    """Mixin for Battle Phase sequencing, Time Leap, and Nextage restand."""

    def pick_next_attacker_slot(self, p: PlayerState) -> Optional[str]:
        if getattr(p, "battles_this_turn", 0) >= MAX_ATTACKS_PER_TURN:
            return None
        if p.has_chronojet_crest and not getattr(p, "crest_grade_0_applied_turn", False):
            p.crest_grade_0_applied_turn = True
            for s in _ALL:
                u = p.rc.get(s)
                if u is not None and u.card.base_grade >= 3:
                    u.effective_grade = 0
                    break

        def _st(u: Optional[UnitState]) -> Optional[UnitState]:
            return u if (u is not None and not u.rested and not getattr(u, "cannot_attack", False)) else None

        for s in _FRONT:
            if (u := _st(p.rc.get(s))) is not None and "アップストリーム" in u.card.name:
                return s
        if _st(p.vc) is not None:
            return "VC"
        return next((s for s in _FRONT if _st(p.rc.get(s)) is not None), None)

    def should_boost_attack(self, p: PlayerState, slot: str, attacker: UnitState, booster: UnitState) -> bool:
        if slot == "VC" or ("ジジ" in booster.card.name and p.stridden_this_turn):
            return True
        if "アップストリーム" in attacker.card.name:
            opp = self.game.opponent_of(p)
            def_p = self.game.get_unit_power(opp, opp.vc, is_turn_player=False) if (opp and opp.vc) else 13000
            return self.game.get_unit_power(p, attacker, True) < def_p
        return True

    def _battle_faterider(self, p: PlayerState, attacker: UnitState, booster: Optional[UnitState]):
        g, c = self.game, attacker.card
        fd_g = [x for x in p.g_zone if not x.face_up]
        elig = [(s, p.rc[s]) for s in _ALL if p.rc.get(s) is not None and getattr(p.rc[s], "effective_grade", p.rc[s].card.base_grade) <= 2]
        if not fd_g or not elig or not g.can_pay_cb(p, 1):
            return

        pool = [x for x in elig if x[1] != booster] or elig
        slot_b, u_b = min(
            pool,
            key=lambda x: (0 if (x[0] in _FRONT and x[1].rested) else (1 if x[0] in _BACK else 2), -getattr(x[1], "effective_grade", x[1].card.base_grade), x[0]),
        )
        if not g.pay_cb(p, 1, source_card=c.name):
            return

        g.record_stat(p, c.name, "skill_activations", 1)
        flips = [x for x in fd_g if "フェイトライダー" in x.name or "ミステリーフレア" in x.name]
        (flips[0] if flips else fd_g[0]).face_up = True

        p.rc[slot_b] = None
        g.move_card_to_deck_bottom(p, u_b.card)
        tg = getattr(u_b, "effective_grade", u_b.card.base_grade) + 1
        targets = sorted(
            [x for x in p.deck if x.is_unit and not x.is_sentinel and not x.is_trigger and x.base_grade == tg],
            key=lambda x: _rkey(x, _FATE_RANKS),
        )
        if targets:
            cc = targets[0]
            if cc.base_grade >= 2:
                c_slot = next((s for s in _FRONT if p.rc.get(s) is None), next((s for s in _FRONT if p.rc.get(s) is not None and p.rc[s].rested), None))
            else:
                c_slot = next((s for s in _BACK if p.rc.get(s) is None), slot_b if slot_b in _BACK else None)
            if c_slot is not None:
                p.deck.remove(cc)
                g.rng.shuffle(p.deck)
                nu = g.place_unit_on_rc(p, cc, c_slot, called_by_ability=True, called_by_vg=True, source_card=c.name)
                self.resolve_on_place_rc(p, nu, from_hand=False)
            else:
                g.rng.shuffle(p.deck)
        else:
            g.rng.shuffle(p.deck)

        st_f = [p.rc[s] for s in _FRONT if p.rc.get(s) is not None and not p.rc[s].rested]
        (st_f[0] if st_f else attacker).power_turn += 5000 * p.g_zone_face_up_count

    def on_attack_deck(self, p: PlayerState, opp: PlayerState, attacker: UnitState, booster: Optional[UnitState] = None):
        g, c = self.game, attacker.card
        chrono = p.has_chrono_icon or p.has_chronojet_crest
        if attacker.circle != "VC" and "アップストリーム" in c.name and p.gb_count >= 1:
            attacker.power_battle += 5000
            g.record_stat(p, c.name, "skill_activations", 1)
        elif attacker.circle != "VC" and "バリフ" in c.name and p.gb_count >= 1 and chrono:
            attacker.power_battle += 10000
            g.record_stat(p, c.name, "skill_activations", 1)
        elif attacker.circle != "VC" and "スモークギア" in c.name and p.gb_count >= 1 and chrono:
            attacker.power_battle += 5000
        elif attacker.circle != "VC" and "ヴァラック" in c.name and opp is not None and opp.vg_grade() >= 3:
            attacker.power_battle += 10000 if (len(p.soul) >= 5 or getattr(p, "sb_paid_this_turn", 0) >= 3) else 5000
            g.record_stat(p, c.name, "skill_activations", 1)
        elif attacker.circle == "VC" and "フェイトライダー" in c.name:
            self._battle_faterider(p, attacker, booster)
        elif attacker.circle == "VC" and _is_jet(c.name) and p.gb_count >= 2:
            attacker.power_battle += 5000 * sum(1 for x in p.bind if _is_jet(x.name))
            g.record_stat(p, c.name, "skill_activations", 1)

    def _battle_nextage(self, p: PlayerState, attacker: UnitState):
        g, c = self.game, attacker.card
        fd_next = [x for x in p.g_zone if not x.face_up and "ネクステージ" in x.name]
        real_h = [x for x in p.hand if not x.is_pseudo_ticket and "Persona Shield" not in x.name]
        chrono_h = any(_is_jet(h.name) or "メーザーギア" in h.name or "スモークギア" in h.name for h in p.hearts)
        if not fd_next or not p.hearts or not chrono_h or not real_h or not g.pay_cb(p, 1, source_card=c.name):
            return

        disc = self.choose_discard_card(p, for_stride=False) or real_h[0]
        g.discard_from_hand(p, disc, reason="Nextage Cost")
        self._ride_check_clockwize_recovery(p, disc)

        fd_next[0].face_up = True
        c.face_up = True
        p.g_zone.append(c)
        p.vc = UnitState(p.hearts.pop(0), circle="VC", rested=False)
        p.vg_restood_this_battle_phase = True

        j_drop = sorted([x for x in p.drop if _is_jet(x.name)], key=lambda x: (-x.base_power, x.name, x.uid))
        j_hand = sorted([x for x in p.hand if _is_jet(x.name)], key=lambda x: (-x.base_power, x.name, x.uid))
        bound = False
        if j_drop:
            p.drop.remove(j_drop[0])
            p.bind.append(j_drop[0])
            bound = True
        elif j_hand:
            p.hand.remove(j_hand[0])
            p.bind.append(j_hand[0])
            bound = True

        p.vc.drive_turn = (0 if p.g_zone_face_up_count >= 3 else -1) if bound else -2
        g.record_stat(p, c.name, "skill_activations", 1)
        g.log(f"  [Nextage [AUTO]]: Stood '{p.vc.card.name}' (Drives={g.get_unit_drive(p, p.vc)}, GB={p.gb_count})!")

    def _battle_gigi_soul_draw(self, p: PlayerState, u: UnitState):
        if u.circle in p.rc and p.rc.get(u.circle) == u:
            p.rc[u.circle] = None
            p.soul.append(u.card)
            self.game.record_stat(p, u.card.name, "skill_activations", 1)
            if p.deck:
                self.game.draw_cards(p, 1, reason="Gigi End of Battle [AUTO]", source_card=u.card.name)

    def on_end_of_battle_deck(self, p: PlayerState, attacker: UnitState, booster: Optional[UnitState], back_slot: str):
        g, c = self.game, attacker.card
        chrono = p.has_chrono_icon or p.has_chronojet_crest
        if chrono and p.stridden_this_turn:
            if booster is not None and "ジジ" in booster.card.name:
                self._battle_gigi_soul_draw(p, booster)
            elif attacker.circle != "VC" and "ジジ" in c.name:
                self._battle_gigi_soul_draw(p, attacker)

        if attacker.circle != "VC" and "アップストリーム" in c.name and p.gb_count >= 1:
            if p.rc.get(attacker.circle) == attacker:
                p.rc[attacker.circle] = None
            g.move_card_to_deck_bottom(p, c)
            g.record_stat(p, c.name, "skill_activations", 1)
            g1s = sorted(
                [x for x in p.deck if x.base_grade == 1 and x.is_unit and not x.is_sentinel and not x.is_trigger],
                key=lambda x: _rkey(x, _G1_RANKS),
            )
            b_slot = next((s for s in _BACK if p.rc.get(s) is None), next((s for s in _BACK if p.rc.get(s) is not None and p.rc[s].rested), None))
            if g1s and b_slot is not None:
                p.deck.remove(g1s[0])
                g.rng.shuffle(p.deck)
                nu = g.place_unit_on_rc(p, g1s[0], b_slot, called_by_ability=True, source_card=c.name)
                self.resolve_on_place_rc(p, nu, from_hand=False)
            else:
                g.rng.shuffle(p.deck)
        elif attacker.circle == "VC" and "ネクステージ" in c.name:
            self._battle_nextage(p, attacker)
