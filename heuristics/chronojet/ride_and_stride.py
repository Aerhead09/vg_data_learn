"""Chronojet Policy: Ride Line, Clockwize Recovery & Stride Phase Mixin."""

from typing import List, Optional, Tuple
from core.models import CardInstance, PlayerState, UnitState

_ALL: Tuple[str, ...] = ("FL", "FR", "BL", "BC", "BR")
_G3_SEARCH_RANKS: Tuple[Tuple[str, int], ...] = (("バリフ", 100), ("ノクタルジオ", 95), ("クロノジェット", 90))


def _is_jet(c: CardInstance) -> bool:
    return "Chronojet" in c.name or "クロノジェット" in c.name


def _dkey(c: CardInstance):
    return (-c.base_power, -c.base_grade, c.name, c.uid)


def _no_ticket(c: CardInstance) -> bool:
    return not c.is_pseudo_ticket and "Persona Shield" not in c.name


class RideStrideMixin:
    """Mixin for Ride Phase, Clockwize recovery, and Stride Step in Chronojet."""

    def _ride_pay_sb(self, p: PlayerState, count: int) -> bool:
        if self.game.pay_sb(p, count):
            p.sb_paid_this_turn = getattr(p, "sb_paid_this_turn", 0) + count
            return True
        return False

    def _ride_check_clockwize_recovery(self, p: PlayerState, disc: Optional[CardInstance]) -> bool:
        """Clockwize [AUTO](RC/Drop): EB3 & bind self when discarded on your turn."""
        g = self.game
        if g.turn_player_key != p.key or disc is None or not _no_ticket(disc) or "クロックワイズ" in disc.name or disc not in p.drop or p.energy < 3 or getattr(p, "clockwise_used_this_turn", False):
            return False
        cw_drop = sorted([c for c in p.drop if "クロックワイズ" in c.name and c != disc], key=_dkey)
        cw_rc = next(((s, p.rc[s]) for s in ("BC", "BL", "BR", "FL", "FR") if p.rc.get(s) is not None and "クロックワイズ" in p.rc[s].card.name), None)
        if (not cw_drop and cw_rc is None) or not g.pay_eb(p, 3):
            return False
        if cw_drop:
            cw_c = cw_drop[0]
            p.drop.remove(cw_c)
        else:
            p.rc[cw_rc[0]] = None
            cw_c = cw_rc[1].card
        p.bind.append(cw_c)
        p.clockwise_used_this_turn = True
        p.drop.remove(disc)
        p.hand.append(disc)
        p.drawn_set_this_game.add(disc.name)
        g.record_stat(p, cw_c.name, "skill_activations", 1)
        g.record_stat(p, cw_c.name, "cards_drawn_by_skill", 1)
        return True

    def on_ride(self, p: PlayerState, old_vg: CardInstance, new_vg: CardInstance):
        """Resolves DZ-SS16 Masergear (no Crest) and Smokegear on-ride AUTOs."""
        g = self.game
        if old_vg is None or new_vg is None:
            return
        if "メーザーギア" in new_vg.name and "ドラン" in old_vg.name:
            if not any(c.base_grade == 3 and _is_jet(c) for c in p.ride_deck) or not p.deck:
                return
            g.record_stat(p, new_vg.name, "skill_activations", 1)
            g.draw_cards(p, min(2, len(p.deck)), reason="Masergear On-Ride [AUTO]", source_card=new_vg.name)
            cands = [c for c in p.hand if _no_ticket(c)]
            if cands:
                bot = min(cands, key=lambda c: (-(self.deck_specific_discard_score(p, c) or 0), *_dkey(c)))
                p.hand.remove(bot)
                g.move_card_to_deck_bottom(p, bot)
        elif _is_jet(new_vg) and new_vg.base_grade == 3 and "スモークギア" in old_vg.name and self._ride_pay_sb(p, 1):
            g.record_stat(p, old_vg.name, "skill_activations", 1)
            g3s = [c for c in p.deck if c.base_grade == 3 and c.is_unit]
            if g3s:
                in_h = {pat for pat, _ in _G3_SEARCH_RANKS if any(pat in c.name for c in p.hand)}
                target = min(g3s, key=lambda c: (-next((sc + (20 if pat not in in_h else 0) for pat, sc in _G3_SEARCH_RANKS if pat in c.name), 60), *_dkey(c)))
                p.deck.remove(target)
                p.hand.append(target)
                p.drawn_set_this_game.add(target.name)
                g.record_stat(p, target.name, "total_drawn", 1)
                g.record_stat(p, old_vg.name, "cards_drawn_by_skill", 1)
            g.rng.shuffle(p.deck)

    def on_ride_deck_discard(self, p: PlayerState, disc: CardInstance):
        """Resolves Wings of Bonds, Nocturgio (G3 ride), and Clockwize."""
        g = self.game
        if disc is None:
            return
        if "天へと導く絆の翼" in disc.name:
            paid = g.pay_eb(p, 3) if p.energy >= 3 else (g.pay_cb(p, 1, source_card=disc.name) if g.can_pay_cb(p, 1) else False)
            if paid:
                if disc in p.drop:
                    p.drop.remove(disc)
                    p.removed_from_fight.append(disc)
                g.record_stat(p, disc.name, "skill_activations", 1)
                if p.deck:
                    g.draw_cards(p, 1, reason="Wings of Bonds Ride Discard [AUTO]", source_card=disc.name)
                return
        if "ノクタルジオ" in disc.name and p.vc is not None and p.vc.card.base_grade == 3 and p.deck:
            g.record_stat(p, disc.name, "skill_activations", 1)
            g.draw_cards(p, 1, reason="Nocturgio Ride G3 Discard [AUTO]", source_card=disc.name)
        self._ride_check_clockwize_recovery(p, disc)

    def execute_g3_plus_normal_ride(self, p: PlayerState):
        """DZ-SS16 Chronojet has no Persona Ride; resets per-turn Ride-phase flags."""
        p.crest_grade_0_applied_turn = p.clockwise_used_this_turn = False
        p.sb_paid_this_turn = 0

    def _ride_select_g_unit(self, p: PlayerState, fd_g: List[CardInstance], cost_len: int) -> CardInstance:
        fate = [c for c in fd_g if "フェイトライダー" in c.name]
        nxt = [c for c in fd_g if "ネクステージ" in c.name]
        mys = [c for c in fd_g if "ミステリーフレア" in c.name]
        if p.g_zone_face_up_count == 0 and fate:
            return fate[0]
        real_left = sum(1 for c in p.hand if _no_ticket(c)) - cost_len
        has_jet = any(_is_jet(c) for c in p.drop + p.hand)
        if p.g_zone_face_up_count >= 1 and len(nxt) >= 2 and p.face_up_damage_count >= 1 and real_left >= 1 and has_jet:
            return nxt[0]
        if sum(x.base_grade for x in p.bind) >= 7 and mys:
            return mys[0]
        return fate[0] if fate else (nxt[0] if nxt else (mys[0] if mys else fd_g[0]))

    def _ride_select_stride_discards(self, p: PlayerState) -> List[CardInstance]:
        no_b = not any(u is not None and "バリフ" in u.card.name for u in p.rc.values())
        bal = sorted([c for c in p.hand if "バリフ" in c.name], key=_dkey)
        noc = sorted([c for c in p.hand if "ノクタルジオ" in c.name], key=_dkey)
        stb = sorted([c for c in p.hand if "スチームブレス" in c.name], key=_dkey)
        jet = sorted([c for c in p.hand if c.base_grade == 3 and _is_jet(c)], key=_dkey)
        for grp in ((bal if no_b else []), noc, stb, jet, bal):
            if grp:
                return [grp[0]]
        cands = sorted([c for c in p.hand if _no_ticket(c) and not c.is_sentinel and (c.base_grade > 0 or "スチームブレス" in c.name)], key=lambda c: (-(self.deck_specific_discard_score(p, c, for_stride=True) or 0), *_dkey(c)))
        out, acc = [], 0
        for c in cands:
            out.append(c)
            acc += 3 if "スチームブレス" in c.name else c.base_grade
            if acc >= 3:
                return out
        return []

    def execute_stride_step(self, p: PlayerState):
        """Executes Stride Step (CR 9.8), discard AUTOs, Heart Chronojet & Mystery-flare."""
        fd_g = [c for c in p.g_zone if not c.face_up]
        if p.vc is None or not fd_g or not (discards := self._ride_select_stride_discards(p)):
            return
        g, chosen_g = self.game, self._ride_select_g_unit(p, fd_g, len(discards))
        called_balih: Optional[CardInstance] = None
        for dc in discards:
            g.discard_from_hand(p, dc, reason="Stride Cost")
            if "バリフ" in dc.name and called_balih is None and not any(u is not None and "バリフ" in u.card.name for u in p.rc.values()):
                called_balih = dc
            elif "ノクタルジオ" in dc.name:
                g.record_stat(p, dc.name, "skill_activations", 1)
                if p.deck:
                    g.draw_cards(p, 1, reason="Nocturgio Stride Discard [AUTO]", source_card=dc.name)
            if dc is not called_balih:
                self._ride_check_clockwize_recovery(p, dc)

        chosen_g.face_up = True
        p.g_zone.remove(chosen_g)
        old_vg = p.vc.card
        p.hearts, p.vc, p.stridden_this_turn = [old_vg], UnitState(chosen_g, circle="VC", rested=False), True
        g.record_stat(p, chosen_g.name, "ridden_or_stridden", 1)

        if called_balih is not None and called_balih in p.drop:
            if open_s := [s for s in _ALL if p.rc.get(s) is None]:
                p.drop.remove(called_balih)
                u_b = g.place_unit_on_rc(p, called_balih, open_s[0], called_by_ability=True, source_card=called_balih.name)
                u_b.effective_grade = 1
                g.record_stat(p, called_balih.name, "skill_activations", 1)

        if _is_jet(old_vg):
            opp = g.opponent_of(p)
            opp_rgs = [opp.rc[s] for s in _ALL if opp.rc.get(s) is not None and not getattr(opp.rc[s], "cannot_be_chosen", False)]
            g.record_stat(p, old_vg.name, "skill_activations", 1)
            if opp_rgs:
                t = min(opp_rgs, key=lambda u: (0 if u.circle in ("FL", "FR") else 1, -u.card.base_power, u.circle))
                opp.rc[t.circle] = None
                g.move_card_to_deck_bottom(opp, t.card)
            elif p.deck:
                g.draw_cards(p, 1, reason="Chronojet On-Stride [AUTO]", source_card=old_vg.name)

        if "ミステリーフレア" in chosen_g.name and p.vc is not None:
            bg = sum(x.base_grade for x in p.bind)
            if bg >= 3:
                g.record_stat(p, chosen_g.name, "skill_activations", 1)
                p.vc.drive_turn += 1
            if bg >= 7:
                p.vc.crit_turn += 1
            if bg >= 13:
                for u in [p.vc] + [p.rc.get(s) for s in _ALL]:
                    if u is not None:
                        u.power_turn += 10000
