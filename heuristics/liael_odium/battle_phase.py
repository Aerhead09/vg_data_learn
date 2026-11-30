"""Liael=Odium: Battle Phase, Anachronos Gauge Call, Triple Drive & Divine Skill Mixin."""

from typing import Optional
from core.models import CardInstance, PlayerState, UnitState

MAX_ATTACKS_PER_TURN = 6
_ALL = ("FL", "FR", "BL", "BC", "BR")
_BACK = ("BL", "BC", "BR")
_ANACH, _BANE, _URTE, _TICK = "アナクロノス", "断罪", "ウルト", "ティックダウン"


def _has(name: str, *keys: str) -> bool:
    return any(k in name for k in keys)


class BattlePhaseMixin:
    """Handles Start-of-Battle Anachronos calls, attack order, on-attack gauge/retire, and Divine Skill."""

    MAX_ATTACKS_PER_TURN = MAX_ATTACKS_PER_TURN

    def _battle_standing(self, u: Optional[UnitState]) -> Optional[UnitState]:
        return u if (u is not None and not u.rested and not getattr(u, "cannot_attack", False)) else None

    def pick_next_attacker_slot(self, p: PlayerState) -> Optional[str]:
        """Returns next attacking slot ('FL', 'VC', 'FR') or None, bounded by MAX_ATTACKS_PER_TURN."""
        if getattr(p, "battles_this_turn", 0) >= MAX_ATTACKS_PER_TURN:
            return None

        if getattr(p, "battles_this_turn", 0) == 0 and getattr(p, "_extra_turn_pending", False):
            p._extra_turn_pending = False
            p._battle_phase_started_this_turn = False

        if not getattr(p, "_battle_phase_started_this_turn", False):
            p._battle_phase_started_this_turn = True
            self._battle_start_of_battle_phase(p)

        for s in ("FL", "VC", "FR"):
            u = p.vc if s == "VC" else p.rc.get(s)
            if self._battle_standing(u) is not None:
                return s
        return None

    def _battle_start_of_battle_phase(self, p: PlayerState):
        """CR 7.3: Anachronos Dragon [AUTO](Regress Gauge) at Start of Battle Phase."""
        if not hasattr(p, "regress_gauges"):
            p.regress_gauges = []

        anachs = sorted([c for c in p.regress_gauges if _has(c.name, _ANACH, "Anachronos")], key=lambda c: (c.name, c.uid))
        if not anachs or not self.game.can_pay_cb(p, 1) or not p.drop:
            return

        slot = "FL" if p.rc.get("FL") is None else ("FR" if p.rc.get("FR") is None else None)
        if slot is None:
            return

        swaps = sorted(
            p.drop,
            key=lambda c: (
                0 if _has(c.name, _BANE, "Distorted") else (1 if _has(c.name, _ANACH, "Anachronos") else (2 if c.is_unit and not c.is_trigger and "リィエル" not in c.name else 3)),
                -c.base_power, c.name, c.uid,
            ),
        )
        dragon_c, swap_c = anachs[0], swaps[0]
        if self.game.pay_cb(p, 1, source_card=dragon_c.name):
            p.regress_gauges.remove(dragon_c)
            p.drop.remove(swap_c)
            p.regress_gauges.append(swap_c)
            nu = self.game.place_unit_on_rc(p, dragon_c, slot=slot, called_by_ability=True, source_card=dragon_c.name)
            self.game.record_stat(p, dragon_c.name, "skill_activations", 1)
            self.resolve_on_place_rc(p, nu, from_hand=False)
            self._ride_resolve_gauge_auto(p, swap_c, by_liael_g3_vg=False)

    def get_boost_override(
        self, p: PlayerState, slot: str, attacker_unit: UnitState, back_cand: UnitState
    ) -> Optional[bool]:
        if slot == "VC":
            return True
        opp = self.game.opponent_of(p)
        opp_pow = self.game.get_unit_power(opp, opp.vc, is_turn_player=False) if (opp and opp.vc) else 13000
        if self.game.get_unit_power(p, attacker_unit, is_turn_player=True) >= opp_pow + 10000:
            return False
        return None

    def _battle_select_vc_gauge_source(self, p: PlayerState, booster: Optional[UnitState]):
        for key_fn in (
            lambda c: _has(c.name, _BANE, "Distorted"),
            lambda c: _has(c.name, _URTE, "Urte"),
            lambda c: _has(c.name, _ANACH, "Anachronos"),
        ):
            hits = [c for c in p.hand if key_fn(c)]
            if hits:
                return hits[0], None

        for s in _BACK:
            u = p.rc.get(s)
            if u is None or u == booster:
                continue
            if s == "BC" and _has(u.card.name, _TICK, "Tick-down") and p.face_down_damage_count >= 1:
                continue
            return u.card, s

        safe = [c for c in self._mulligan_discardable_hand(p) if not c.is_sentinel and "Over" not in c.card_type and "ヴァルナート" not in c.name]
        cands = safe if safe else (self._mulligan_discardable_hand(p) if len(getattr(p, "regress_gauges", [])) == 4 else [])
        if cands:
            cands.sort(key=lambda c: (-(self.deck_specific_discard_score(p, c) or 50), -c.base_power, c.name, c.uid))
            return cands[0], None
        return None, None

    def on_attack_deck(self, p: PlayerState, opp: PlayerState, attacker: UnitState, booster: Optional[UnitState] = None):
        """Resolves 10th anniversary Arale, Liael=Odium SB1 Triple Drive, and Anachronos RC skills."""
        g = self.game
        if not hasattr(p, "regress_gauges"):
            p.regress_gauges = []

        if attacker.circle == "VC":
            for s in _ALL:
                u = p.rc.get(s)
                if u is None or "10th anniversary" not in u.card.name or "仲町" not in u.card.name:
                    continue
                if u == booster and len(p.soul) >= 1:
                    continue
                p.rc[s] = None
                p.soul.append(u.card)
                attacker.power_turn += 2000
                g.record_stat(p, u.card.name, "skill_activations", 1)
                if opp.vg_grade() >= 3 and p.deck:
                    g.draw_cards(p, 1, reason="Arale RC->Soul AUTO", source_card=u.card.name)

        if attacker.circle == "VC" and p.vg_grade() >= 3 and self._ride_is_odium_vg(p) and len(p.soul) >= 1 and not getattr(attacker, "_odium_td_used", False):
            g_src, rc_slot = self._battle_select_vc_gauge_source(p, booster)
            if g_src is not None and g.pay_sb(p, 1, exclude_names=None):
                if rc_slot is not None:
                    p.rc[rc_slot] = None
                else:
                    p.hand.remove(g_src)
                p.regress_gauges.append(g_src)
                attacker.drive_turn += 1
                attacker._odium_td_used = True
                g.record_stat(p, attacker.card.name, "skill_activations", 1)
                self._ride_resolve_gauge_auto(p, g_src, by_liael_g3_vg=True)

        if attacker.circle != "VC" and _has(attacker.card.name, _ANACH, "Anachronos") and p.vg_grade() >= 3 and self._ride_is_liael_vg(p):
            attacker.power_battle += 5000
            g.record_stat(p, attacker.card.name, "skill_activations", 1)
            if len(p.regress_gauges) >= 3 and p.energy >= 2:
                opp_rgs = [(s, u) for s in _ALL if (u := opp.rc.get(s)) is not None and not getattr(u, "cannot_be_chosen", False)]
                if opp_rgs and g.pay_eb(p, 2):
                    t_slot, ret_u = min(opp_rgs, key=lambda x: (0 if x[0] in ("FL", "FR") else 1, 0 if not x[1].rested else 1, -x[1].card.base_power, x[0]))
                    opp.rc[t_slot] = None
                    opp.drop.append(ret_u.card)
                    p.opp_rg_retired_this_turn = True

    def on_end_of_battle_deck(self, p: PlayerState, attacker: UnitState, booster: Optional[UnitState], back_slot: str):
        """Resolves Tick-down CC1, Animus granted restand, and Liael=Odium Divine Skill Extra Turn."""
        if (
            booster is not None
            and _has(booster.card.name, _TICK, "Tick-down")
            and p.rc.get(back_slot) == booster
            and attacker.circle == "VC"
            and self._ride_is_liael_vg(p)
            and len(getattr(p, "regress_gauges", [])) >= 4
            and (p.face_down_damage_count >= 1 or len(p.soul) == 0)
        ):
            p.rc[back_slot] = None
            p.soul.append(booster.card)
            self.game.counter_charge(p, 1, source_card=booster.card.name)
            self.game.record_stat(p, booster.card.name, "skill_activations", 1)

        if getattr(attacker, "restand_after_battle", False):
            attacker.restand_after_battle = False
            attacker.rested = False

        if attacker.circle == "VC" and p.vg_grade() >= 3 and self._ride_is_odium_vg(p) and not p.divine_skill_used_game and len(getattr(p, "regress_gauges", [])) >= 5:
            if len(self._mulligan_discardable_hand(p)) >= 2:
                for _ in range(2):
                    cands = sorted(
                        self._mulligan_discardable_hand(p),
                        key=lambda c: (-(self.deck_specific_discard_score(p, c) or 50), -c.base_power, -c.base_grade, c.name, c.uid),
                    )
                    self.game.discard_from_hand(p, cands[0], reason="Divine Skill Cost")
                    self._mulligan_resolve_laela_discard(p, cands[0], reserve_soul=1)

                p.divine_skill_used_game = True
                p.has_extra_turn = True
                p._extra_turn_pending = True
                self.game.record_stat(p, attacker.card.name, "skill_activations", 1)
                self.game.log(f"  [DIVINE SKILL] '{attacker.card.name}' grants an ADDITIONAL TURN!")
