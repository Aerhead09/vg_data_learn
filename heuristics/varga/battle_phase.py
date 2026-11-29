"""Varga Dragres "Tensei": Battle Phase, 3-VG Attack Chain & EOB Mixin."""

from typing import List, Optional, Tuple
from core.models import CardInstance, PlayerState, UnitState

MAX_ATTACKS_PER_TURN = 6
_FR, _SLOTS = ("FL", "FR"), ("FL", "FR", "BL", "BC", "BR")
_OPP_COL = {"FL": ("FR", "BR"), "FR": ("FL", "BL"), "VC": ("BC",)}
_COL_PAIRS = (("FL", "FR", "BL"), ("FR", "FL", "BR"))
_VAR, _SHU, _ASH = "ヴァルガ", "シュウラ", "燼華のドラグリッター シュウラ"
_BEL, _NAB, _ROK, _FUG, _DIN = "ベリジェアクロ", "ナビーラ", "ロクセイ", "ボルダーアクス", "ディノフェスト"


def _st(u: Optional[UnitState]) -> Optional[UnitState]:
    return u if (u is not None and not u.rested and not getattr(u, "cannot_attack", False)) else None


def _bkey(item: Tuple[str, UnitState]):
    s, u = item
    return (0 if s in _FR else 1, 1 if _FUG in u.card.name else 0, 0 if _BEL in u.card.name else 1, _SLOTS.index(s), u.card.uid)


def _dkey(c: CardInstance):
    sc = 100 if _VAR in c.name else (95 if _ASH in c.name else (90 if _SHU in c.name else (85 if _BEL in c.name else (80 if _NAB in c.name else 60))))
    return (-sc, -c.base_power, -c.base_grade, c.name, c.uid)


class BattlePhaseMixin:
    """Handles Varga 3-attack sequencing, front-row wipe, Shuura revival, Divine Skill, and EOB."""

    def pick_next_attacker_slot(self, p: PlayerState) -> Optional[str]:
        """Attack sequence: pre-VG RGs -> Varga #1 -> Varga #2 -> Varga #3 -> revived RGs."""
        if getattr(p, "battles_this_turn", 0) >= MAX_ATTACKS_PER_TURN:
            return None
        idx = getattr(p, "varga_attacks_this_turn", 0)
        if idx == 0:
            return next((s for s in _FR if _st(p.rc.get(s)) is not None), "VC" if _st(p.vc) is not None else None)
        if idx in (1, 2) and _st(p.vc) is not None:
            return "VC"
        return next((s for s in _FR if _st(p.rc.get(s)) is not None), None)

    def should_boost_attack(self, p: PlayerState, slot: str, atk: UnitState, bst: UnitState) -> bool:
        """Save VC boost for Divine Skill Twin Drive when Varga will restand; always boost Turn 2 VC."""
        opp = self.game.opponent_of(p)
        if slot == "VC":
            if p.vg_grade() < 3 or not p.vg_has_name(_VAR):
                return True
            idx = getattr(p, "varga_attacks_this_turn", 0)
            if idx >= 2 or p.divine_skill_used_game:
                return True
            can_res = getattr(p, "varga_cb_reduction_turn", False) or self.game.can_pay_cb(p, 1)
            can_div = opp.vg_grade() >= 3 and (len(p.damage) >= 4 or len(opp.damage) >= 4 or p.persona_ride_active) and self.game.can_pay_cb(p, 1)
            return (not can_res) if idx == 0 else (not can_div)
        if getattr(p, "varga_attacks_this_turn", 0) == 0 and bst and _DIN in bst.card.name:
            can_act = (p.rg_count > opp.rg_count) or (getattr(p, "opp_rgs_retired_this_turn", 0) > 0)
            has_rev = p.vg_grade() >= 3 and p.vg_has_name(_VAR) and opp.vg_grade() >= 3 and _SHU in atk.card.name and self.game.can_pay_cb(p, 1)
            if not can_act and has_rev:
                return False
        return True

    def on_attack_deck(self, p: PlayerState, opp: PlayerState, atk: UnitState, booster: Optional[UnitState] = None):
        """Resolves Varga wipe + Shuura revival, DZ-BT01 Shuura bounce shield, Fugan, and Dinofest."""
        g = self.game
        if atk.circle == "VC" and _VAR in atk.card.name:
            p.varga_attacks_this_turn = getattr(p, "varga_attacks_this_turn", 0) + 1
            if p.varga_attacks_this_turn == 1 and not getattr(p, "varga_auto_used_turn", False):
                self._battle_varga_atk1(p, opp, atk)
        elif atk.circle != "VC":
            if atk.card.name == "ドラグリッター シュウラ" and p.energy >= 2 and g.pay_eb(p, 2):
                atk.power_battle += 5000; g.record_stat(p, atk.card.name, "skill_activations", 1)
                cands = [(s, u) for s in _SLOTS if (u := p.rc.get(s)) is not None and u != atk and _SHU not in u.card.name]
                if cands:
                    p.protected_bounce_target = min(cands, key=_bkey)[1]
            elif _FUG in atk.card.name and p.vg_grade() >= 3 and p.vg_has_name(_VAR):
                atk.power_battle += 5000; atk.fugan_eob_armed = True; g.record_stat(p, atk.card.name, "skill_activations", 1)

        if booster and _DIN in booster.card.name and p.vg_grade() >= 3:
            cols = _OPP_COL.get(atk.circle, ())
            if cols and all(opp.rc.get(s) is None for s in cols):
                booster.power_battle += 5000; g.record_stat(p, booster.card.name, "skill_activations", 1)

    def _battle_varga_atk1(self, p: PlayerState, opp: PlayerState, atk: UnitState):
        g = self.game
        if getattr(p, "varga_cb_reduction_turn", False):
            p.varga_cb_reduction_turn = False
        elif not g.pay_cb(p, 1, source_card=atk.card.name):
            return
        p.varga_auto_used_turn = p.varga_auto_restand_armed = True
        atk.power_turn += 10000; g.record_stat(p, atk.card.name, "skill_activations", 1)
        g.log(f"  🔥 [{p.name} Varga AUTO]: Front Row Retire +10,000!")

        retired_ours: List[Tuple[str, CardInstance]] = []
        our_s, opp_s = [], []
        for s in _FR:
            if (u := p.rc.get(s)) is not None:
                our_s.append(s); p.rc[s] = None
                if getattr(p, "protected_bounce_target", None) == u:
                    p.hand.append(u.card)
                else:
                    retired_ours.append((s, u.card)); p.drop.append(u.card)
        for s in _FR:
            if (ou := opp.rc.get(s)) is not None:
                opp.rc[s] = None; opp.drop.append(ou.card); opp_s.append(s)
                p.opp_rgs_retired_this_turn = getattr(p, "opp_rgs_retired_this_turn", 0) + 1
        for our_f, opp_f, bk_s in _COL_PAIRS:
            if our_f in our_s or opp_f in opp_s:
                self._battle_rokusei(p, bk_s)

        shu_cnt = sum(1 for _, c in retired_ours if _SHU in c.name)
        need_div = not p.divine_skill_used_game and opp.vg_grade() >= 3 and (len(p.damage) >= 4 or len(opp.damage) >= 4 or p.persona_ride_active)
        min_cb = 0 if (len(opp.damage) >= 5 and shu_cnt >= 2) else (1 if need_div else 0)
        for s, c in retired_ours:
            if opp.vg_grade() >= 3 and p.face_up_damage_count > min_cb and _SHU in c.name and c in p.drop:
                if g.pay_cb(p, 1, source_card=c.name):
                    p.drop.remove(c)
                    nu = g.place_unit_on_rc(p, c, s, called_by_ability=True, source_card=c.name)
                    nu.power_turn += 10000; g.record_stat(p, c.name, "skill_activations", 1)
                    if hasattr(self, "on_place_rc_deck"):
                        self.on_place_rc_deck(p, nu, from_hand=False)

    def _battle_rokusei(self, p: PlayerState, back_s: str):
        bk = p.rc.get(back_s)
        if bk is not None and _ROK in bk.card.name and p.vg_grade() >= 3 and p.vg_has_name(_VAR):
            p.rc[back_s] = None; p.drop.append(bk.card)
            self.game.record_stat(p, bk.card.name, "skill_activations", 1)
            self.game.draw_cards(p, 1, reason="Rokusei Front-Retire [AUTO]", source_card=bk.card.name)

    def on_end_of_battle_deck(self, p: PlayerState, atk: UnitState, booster: Optional[UnitState], back_slot: str):
        """Resolves Varga EOB restand, Divine Skill, Fugan retire+draw, and Dinofest top-5 search."""
        g, opp = self.game, self.game.opponent_of(p)
        if atk.circle == "VC" and _VAR in atk.card.name:
            if getattr(p, "varga_auto_restand_armed", False):
                p.varga_auto_restand_armed = False
                atk.rested = False; atk.power_turn += 5000; atk.drive_turn -= 2
                if opp.vg_grade() >= 3:
                    for s in _FR:
                        if p.rc.get(s) is not None:
                            p.rc[s].power_turn += 5000
                g.record_stat(p, atk.card.name, "skill_activations", 1)
            elif getattr(p, "varga_attacks_this_turn", 0) >= 2 and not p.divine_skill_used_game:
                can_div = (len(p.damage) >= 4 or len(opp.damage) >= 4 or p.persona_ride_active) and g.can_pay_cb(p, 1) and opp.vg_grade() >= 3
                if can_div and g.pay_cb(p, 1, source_card=atk.card.name):
                    p.divine_skill_used_game = True; atk.rested = False; atk.drive_turn = 0
                    g.record_stat(p, atk.card.name, "skill_activations", 1)
        elif _FUG in atk.card.name and (getattr(atk, "fugan_eob_armed", False) or (p.vg_grade() >= 3 and p.vg_has_name(_VAR))):
            for s in _FR:
                if p.rc.get(s) == atk:
                    p.rc[s] = None
                    (p.hand if getattr(p, "protected_bounce_target", None) == atk else p.drop).append(atk.card)
                    g.record_stat(p, atk.card.name, "skill_activations", 1)
                    g.draw_cards(p, 1, reason="Boulderaxe Fugan EOB [AUTO]", source_card=atk.card.name)
                    self._battle_rokusei(p, "BL" if s == "FL" else "BR")
                    break

        if booster and _DIN in booster.card.name and p.rc.get(back_slot) == booster:
            if (p.rg_count > opp.rg_count) or (getattr(p, "opp_rgs_retired_this_turn", 0) > 0):
                p.rc[back_slot] = None; p.bind.append(booster.card)
                g.record_stat(p, booster.card.name, "skill_activations", 1)
                cands = sorted([c for c in p.deck[:5] if c.is_unit and c.base_grade >= 2 and c.name != booster.card.name and not c.is_sentinel], key=_dkey)
                if cands:
                    best = cands[0]
                    p.deck.remove(best); p.hand.append(best); p.drawn_set_this_game.add(best.name)
                    g.record_stat(p, best.name, "total_drawn", 1)
                g.rng.shuffle(p.deck)
