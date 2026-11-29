"""Aichi Icon ("maxtune_aichi"): Battle Phase & End-of-Battle Mixin."""

from typing import List, Optional, Tuple
from core.models import CardInstance, PlayerState, UnitState

MAX_ATTACKS_PER_TURN = 6
_ALF = "G3 King of Knights, Alfred (Aichi)"
_SSD = "G3 Soul Saver Dragon (Aichi)"
_GAN = "G3 Solitary Knight, Gancelot"
_BB = "G2 Blaster Blade (Aichi)"
_AKA = "G2 High Dog Breeder, Akane (Aichi)"
_GAL = "G2 Knight of Silence, Gallatin (Aichi)"
_PON = "G1 Pongal (Aichi)"
_CER = "G1 Cerrgaon"
_WIN = "G1 Wingal (Aichi)"


def _alf_f_key(c: CardInstance):
    pr = 96 if c.name == _BB else (94 if c.name == _AKA else (90 if c.name == _GAL else 80))
    return (-pr, -c.base_power, -c.base_grade, c.name, c.uid)


def _alf_b_key(c: CardInstance, f_name: str):
    pr = 96 if (c.name == _WIN and "Blaster Blade" in f_name) else (95 if c.name == _PON else (90 if c.name == _WIN else 85))
    return (-pr, -c.base_power, -c.base_grade, c.name, c.uid)


def _add_hand_stat(g, p: PlayerState, card: CardInstance, src: str):
    p.hand.append(card)
    p.drawn_set_this_game.add(card.name)
    g.record_stat(p, card.name, "total_drawn", 1)
    g.record_stat(p, src, "cards_drawn_by_skill", 1)


class BattlePhaseMixin:
    """Stateless Mixin handling Battle Phase sequencing, On-Attack, and EOB."""

    def pick_next_attacker_slot(self, p: PlayerState) -> Optional[str]:
        """Attack order: FL -> FR -> VC -> restood FL/FR, capped at MAX_ATTACKS_PER_TURN."""
        if getattr(p, "battles_this_turn", 0) >= MAX_ATTACKS_PER_TURN:
            return None
        r = lambda u: u if (u is not None and not u.rested and not getattr(u, "cannot_attack", False)) else None
        fl, fr, vc = r(p.rc.get("FL")), r(p.rc.get("FR")), r(p.vc)
        if vc is not None and not getattr(p, "vg_restood_this_battle_phase", False):
            return "FL" if fl else ("FR" if fr else "VC")
        return "VC" if vc else ("FL" if fl else ("FR" if fr else None))

    def should_boost_attack(self, p: PlayerState, slot: str, attacker_unit: UnitState, back_cand: UnitState) -> bool:
        """Alfred [CONT](VC): This unit cannot be boosted."""
        return not (slot == "VC" and attacker_unit.card.name == _ALF)

    def _battle_best_ssd_column(self, p: PlayerState, predict_all: bool = False) -> Tuple[str, str]:
        best_col, best_key = ("FL", "BL"), (-1, -1)
        gan_c2 = len(p.g_zone) == 0 and p.has_blaster_blade_in_soul_or_rc()
        for idx, (f_s, b_s) in enumerate((("FL", "BL"), ("FR", "BR"))):
            fu, bu = p.rc.get(f_s), p.rc.get(b_s)
            f_ok = fu is not None and not getattr(fu, "cannot_stand", False) and (fu.rested or (predict_all and not getattr(fu, "cannot_attack", False)))
            b_ok = bu is not None and not getattr(bu, "cannot_stand", False) and (bu.rested or predict_all)
            sc = (100 if f_ok else 0) + (10 if b_ok else 0)
            if f_ok and fu is not None:
                sc += (30 if (fu.card.name == _GAN and gan_c2) else (5 if fu.card.name in (_BB, _GAL) else 0))
                sc += fu.card.base_power // 1000
            if (sc, -idx) > best_key:
                best_key, best_col = (sc, -idx), (f_s, b_s)
        return best_col

    def _battle_ssd_will_stand_slot(self, p: PlayerState, slot: str) -> bool:
        if p.vc is None or p.vc.rested or p.vc.card.name != _SSD or not getattr(p, "soul_saver_armed_this_turn", False) or slot not in ("FL", "BL", "FR", "BR"):
            return False
        return True if p.persona_ride_active else (slot in self._battle_best_ssd_column(p, predict_all=True))

    def _battle_pick_alfred_column(self, p: PlayerState, has_f: bool, has_b: bool) -> Optional[Tuple[str, str]]:
        cands = []
        for idx, (f_s, b_s) in enumerate((("FL", "BL"), ("FR", "BR"))):
            fu, bu = p.rc.get(f_s), p.rc.get(b_s)
            fa, ba = (fu is None or fu.rested), (bu is None or bu.rested)
            if (not fa and not (has_b and ba and not has_f)) or (has_f and not fa and not ba):
                continue
            f_sc = 2 if fu is None else (1 if fu.rested else 0)
            b_sc = 2 if bu is None else (1 if bu.rested else 0)
            cands.append(((f_sc + b_sc, f_sc, -idx), (f_s, b_s)))
        return max(cands, key=lambda item: item[0])[1] if cands else None

    def on_attack_deck(self, p: PlayerState, opp: PlayerState, attacker: UnitState, booster: Optional[UnitState] = None):
        """Resolves Alfred column call, Soul Saver stand, Gallatin +5k, and Akane +5k."""
        g, c = self.game, attacker.card

        if c.name == _ALF and attacker.circle == "VC" and not attacker.used_1_per_turn.get("alfred_atk"):
            aichi = lambda gr_fn: [x for x in p.deck if p.is_aichi_card(x) and x.is_unit and not x.is_sentinel and gr_fn(x.base_grade)]
            fc = sorted(aichi(lambda gr: gr >= 2), key=_alf_f_key)
            bc = sorted(aichi(lambda gr: gr == 1), key=lambda x: _alf_b_key(x, ""))
            col = self._battle_pick_alfred_column(p, bool(fc), bool(bc))
            if col is not None and g.can_pay_cb(p, 1) and g.pay_cb(p, 1, source_card=c.name):
                attacker.used_1_per_turn["alfred_atk"] = True
                g.record_stat(p, c.name, "skill_activations", 1)
                f_col, b_col = col
                placed: List[UnitState] = []
                fu = p.rc.get(f_col)
                if fc and (fu is None or fu.rested):
                    p.deck.remove(fc[0])
                    placed.append(g.place_unit_on_rc(p, fc[0], f_col, True, True, source_card=c.name))
                f_name = placed[0].card.name if placed else ""
                b_rem = sorted(aichi(lambda gr: gr == 1), key=lambda x: _alf_b_key(x, f_name))
                bu = p.rc.get(b_col)
                if b_rem and (bu is None or bu.rested):
                    p.deck.remove(b_rem[0])
                    placed.append(g.place_unit_on_rc(p, b_rem[0], b_col, True, True, source_card=c.name))
                g.rng.shuffle(p.deck)
                if opp.vg_grade() >= 3:
                    for pu in placed:
                        pu.power_turn += 5000
                g.log(f"  [Alfred [AUTO](VC)]: Called {[pu.card.name for pu in placed]} to ({f_col}/{b_col})!")
                for pu in placed:
                    self.resolve_on_place_rc(p, pu, from_hand=False)

        elif c.name == _SSD and attacker.circle == "VC" and getattr(p, "soul_saver_armed_this_turn", False) and not attacker.used_1_per_turn.get("ssd_atk"):
            attacker.used_1_per_turn["ssd_atk"] = True
            g.record_stat(p, c.name, "skill_activations", 1)
            cols = [("FL", "BL"), ("FR", "BR")] if p.persona_ride_active else [self._battle_best_ssd_column(p)]
            stood = []
            for f_s, b_s in cols:
                for s_col in (f_s, b_s):
                    u_col = p.rc.get(s_col)
                    if u_col is not None and not getattr(u_col, "cannot_stand", False):
                        u_col.rested = False
                        u_col.power_turn += 5000
                        stood.append(f"{s_col}:{u_col.card.name}")
            g.log(f"  [Soul Saver Dragon [AUTO](VC)]: Stood ({', '.join(stood)}) +5000!")

        elif c.name == _GAL and attacker.circle != "VC" and p.vg_grade() >= 3 and p.vg_has_aichi_icon():
            attacker.power_battle += 5000
            g.record_stat(p, c.name, "skill_activations", 1)

        elif c.name == _AKA and attacker.circle != "VC" and p.vg_grade() >= 3 and booster is not None:
            if "High Beast" in booster.card.card_type or booster.card.name in (_PON, _CER):
                attacker.power_battle += 5000
                g.record_stat(p, c.name, "skill_activations", 1)

    def on_end_of_battle_deck(self, p: PlayerState, attacker: UnitState, booster: Optional[UnitState], back_slot: str):
        """Resolves Gancelot (Soul -> Hand) and Pongal (Soul -> top 5 G3 search)."""
        g = self.game
        if attacker.circle != "VC" and attacker.card.name == _GAN and p.vg_has_aichi_icon() and p.rc.get(attacker.circle) == attacker:
            bbs = sorted([x for x in p.soul if "Blaster Blade" in x.name], key=lambda x: (x.name, x.uid))
            other_gan = any(u is not None and u is not attacker and not u.rested and u.card.name == _GAN for u in p.rc.values())
            bb_rc = any(u is not None and "Blaster Blade" in u.card.name for u in p.rc.values())
            if bbs and not (len(bbs) == 1 and other_gan and not bb_rc) and not self._battle_ssd_will_stand_slot(p, attacker.circle):
                bb = bbs[0]
                p.rc[attacker.circle] = None
                g.move_card_to_deck_bottom(p, attacker.card)
                p.soul.remove(bb)
                g.record_stat(p, attacker.card.name, "skill_activations", 1)
                _add_hand_stat(g, p, bb, attacker.card.name)
                g.log(f"  [Gancelot EOB]: Bottom deck -> Added '{bb.name}' to Hand!")

        if booster is not None and p.rc.get(back_slot) == booster and booster.card.name == _PON and p.is_aichi_card(attacker.card) and len(p.deck) >= 1 and not self._battle_ssd_will_stand_slot(p, back_slot):
            p.rc[back_slot] = None
            p.soul.append(booster.card)
            g.record_stat(p, booster.card.name, "skill_activations", 1)
            g3s = [x for x in p.deck[:5] if x.base_grade == 3 and not x.is_regalis_piece]
            if g3s:
                g3s.sort(key=lambda x: (-(98 if x.name == _ALF else (95 if x.name == _SSD else (90 if x.name == _GAN else 85))), -x.base_power, x.name, x.uid))
                p.deck.remove(g3s[0])
                _add_hand_stat(g, p, g3s[0], booster.card.name)
                g.log(f"  [Pongal EOB]: Moved to Soul -> Added '{g3s[0].name}' to Hand!")
            g.rng.shuffle(p.deck)
