"""Bavsargra Aksayya - On-Place RC Helpers & Fire Regalis."""

from core.models import PlayerState, UnitState
from heuristics.bavsargra.mulligan_and_discard import (
    _BAV, _SEALED, _YYUG, _APAL, _KAAN, _VAIR,
    _DYAAVA, _REG, _MIG, _FR, _ALL,
    _is_arms, _is_any_tm, _is_new_tm, _srt,
)
from heuristics.bavsargra.arms_helpers import arm_prio


def resolve_on_place_rc(pol, p: PlayerState, unit: UnitState, from_hand: bool = False) -> None:
    """Resolves Yyugmashad, Apalra, Kaankshati, Migdald Unique Skill & Vairlord on-place RC abilities."""
    g, nm = pol.game, unit.card.name
    if _VAIR in nm:
        unit.cannot_be_chosen = True
    if from_hand and _YYUG in nm and p.vg_has_name(_SEALED) and p.energy >= 3 and len(p.deck) >= 2:
        if (arm_dc := pol._mull_pick_discard(p, prefer_arms=True)) and g.pay_eb(p, 3):
            g.discard_from_hand(p, arm_dc, reason="Yyugmashad")
            g.draw_cards(p, 2, reason="Yyugmashad", source_card=nm)
            if g.opponent_of(p).vg_grade() >= 3:
                unit.power_turn += 5000
            g.record_stat(p, nm, "skill_activations", 1)
    elif from_hand and _APAL in nm and p.vg_has_name(_SEALED) and p.deck:
        hits = _srt(
            [x for x in p.deck[:5] if _VAIR in x.name or _is_any_tm(x) or _is_arms(x)],
            lambda x: 0 if (_VAIR in x.name and not any(_VAIR in d.name for d in p.drop)) else (1 if _is_new_tm(x) else (2 if _is_arms(x) else 3)),
        )
        if hits:
            p.deck.remove(hits[0])
            p.drop.append(hits[0])
        g.rng.shuffle(p.deck)
        g.record_stat(p, nm, "skill_activations", 1)
    elif from_hand and _KAAN in nm and p.vg_has_name(_BAV) and p.soul:
        dc = pol._mull_pick_discard(p)
        want_arm = p.armed_count < 2 or not any(_DYAAVA in x.name for x in p.hand + p.drop + p.armed_cards)
        if want_arm and dc and (pol.deck_specific_discard_score(p, dc) or 40) >= 30:
            dk = _srt([x for x in p.deck if _is_arms(x)], lambda x: arm_prio(x, p))
            dr = _srt([x for x in p.drop if _is_arms(x)], lambda x: arm_prio(x, p))
            if (dk or dr) and g.pay_sb(p, 1):
                g.discard_from_hand(p, dc, reason="Kaankshati")
                if dk:
                    p.deck.remove(dk[0])
                    p.hand.append(dk[0])
                    g.rng.shuffle(p.deck)
                else:
                    p.drop.remove(dr[0])
                    p.hand.append(dr[0])
                g.record_stat(p, nm, "skill_activations", 1)
    elif _MIG in nm and g.phase != "BATTLE" and not getattr(p, "unique_skill_used_game", False):
        p.unique_skill_used_game = True
        unit.power_turn += 5000
        g.record_stat(p, nm, "skill_activations", 1)
        if p.energy >= 3 and p.deck and g.pay_eb(p, 3):
            g.draw_cards(p, 1, reason="Migdald", source_card=nm)
            if g.check_timing():
                return
            opp = g.opponent_of(p)
            tgts = sorted([s for s in _ALL if opp.rc.get(s) is not None], key=lambda s: (0 if s in _FR else 1, -opp.rc[s].card.base_power, s))
            if tgts:
                ret = opp.rc[tgts[0]]
                g.flush_original_dress(opp, ret)
                opp.rc[tgts[0]] = None
                if "Token" not in ret.card.card_type:
                    opp.drop.append(ret.card)
                p.opp_rg_retired_this_turn = True


def play_fire_regalis(pol, p: PlayerState) -> bool:
    """Plays Fire Regalis from Drop or Hand respecting CR 9.9.2.3 Order Limit."""
    g = pol.game
    if p.vg_grade() < 3 or getattr(p, "regalis_piece_used_game", False) or not pol._main_can_order(p) or not p.deck:
        return False
    if p.armed_count < 2 and not any(_is_arms(c) for c in p.drop) and any(_is_arms(c) for c in p.hand):
        return False
    is_r = lambda c: _REG in c.name or "Fire Regalis" in c.name
    dr, hr = _srt([c for c in p.drop if is_r(c)]), _srt([c for c in p.hand if is_r(c)])
    if not (reg := (dr[0] if dr else (hr[0] if hr else None))):
        return False
    (p.drop if dr else p.hand).remove(reg)
    p.bind.append(reg)
    p.orders_played_this_turn += 1
    p.regalis_piece_used_game = True
    g.record_stat(p, reg.name, "played_as_order", 1)
    g.record_stat(p, reg.name, "skill_activations", 1)
    if top5 := [c for c in p.deck[:5] if not c.is_regalis_piece]:
        best = _srt(top5, lambda c: next((i for i, k in enumerate((_YYUG, _BAV, _VAIR)) if k in c.name), 3 if _is_new_tm(c) else (4 if _is_arms(c) else 5)))[0]
        p.deck.remove(best)
        p.hand.append(best)
        g.rng.shuffle(p.deck)
    else:
        g.rng.shuffle(p.deck)
        if p.deck:
            g.draw_cards(p, 1, reason="Fire Regalis", source_card=reg.name)
    return True
