"""Bavsargra Aksayya - Pure Helper Module for Arming, Trickmoon Drop AUTOs & Vairlord overDress."""

from typing import Optional
from core.models import PlayerState, CardInstance, UnitState
from heuristics.bavsargra.mulligan_and_discard import (
    _BAV, _YYUG, _APAL, _CINDI, _VAIR,
    _DYAAVA, _BOW, _SUR, _REG, _FR, _BK,
    _is_arms, _is_left_arms, _is_any_tm, _is_new_tm, _is_orig_tm, _srt,
)


def arm_prio(c: CardInstance, p: PlayerState) -> int:
    if p.armed_right is None and _DYAAVA in c.name:
        return 0
    if p.armed_left is None and _BOW in c.name:
        return 1
    if p.armed_right is None and _SUR in c.name:
        return 2
    if _DYAAVA in c.name:
        return 3
    return 4 if _BOW in c.name else 5


def open_slot(p: PlayerState, pref: tuple) -> Optional[str]:
    return next((s for s in pref if p.rc.get(s) is None), None)


def trigger_cindi_drop(pol, p: PlayerState) -> None:
    """Cindi [AUTO](Drop): Free-call to RC when G3+ Bavsargra VG ability places Trickmoon outside battle."""
    g = pol.game
    if p.vg_grade() < 3 or not p.vg_has_name(_BAV) or g.phase == "BATTLE":
        return
    if any(u is not None and _CINDI in u.card.name for u in p.rc.values()):
        return
    cs = _srt([c for c in p.drop if _CINDI in c.name])
    sl = open_slot(p, ("BL", "BR", "BC", "FL", "FR"))
    if cs and sl:
        p.drop.remove(cs[0])
        g.place_unit_on_rc(p, cs[0], sl, called_by_ability=True, source_card=cs[0].name)
        g.record_stat(p, cs[0].name, "skill_activations", 1)


def resolve_tm_drop_auto(pol, p: PlayerState, u: UnitState) -> None:
    """Resolves Bonds Beyond Despair, Trickmoon and original Trickmoon Drop-to-RC AUTOs."""
    g = pol.game
    if _is_new_tm(u.card):
        if u.circle == "BC":
            p.energy = min(10, p.energy + 2)
            g.log(f"  ⚡ [New Trickmoon BC]: Energy Charge (2) -> Energy: {p.energy}")
        has_v = (
            any(_VAIR in c.name for c in p.drop + p.hand)
            or any(x is not None and _VAIR in x.card.name for x in p.rc.values())
        )
        v_dk = _srt([c for c in p.deck if _VAIR in c.name])
        if not has_v and v_dk:
            p.deck.remove(v_dk[0])
            p.drop.append(v_dk[0])
            g.rng.shuffle(p.deck)
            g.log(f"  ✨ [New Trickmoon Drop AUTO]: Searched & discarded '{v_dk[0].name}'!")
        elif p.deck:
            g.draw_cards(p, 1, reason="New Trickmoon Drop AUTO", source_card=u.card.name)
            if g.check_timing():
                return
            if len(p.soul) < 3 and (sf := pol._mull_pick_soul_fodder(p)) is not None and sf in p.hand:
                p.hand.remove(sf)
                p.soul.append(sf)
            elif (dc := pol._mull_pick_discard(p)) is not None and dc in p.hand:
                g.discard_from_hand(p, dc, reason="New Trickmoon Drop AUTO")
        g.record_stat(p, u.card.name, "skill_activations", 1)
    elif _is_orig_tm(u.card) and u.circle == "BC":
        g.counter_charge(p, 1, source_card=u.card.name)
        g.record_stat(p, u.card.name, "skill_activations", 1)


def perform_overdress_vairlord(pol, p: PlayerState, vc: CardInstance, sl: str, src: str) -> UnitState:
    """Stacks Vairlord over Trickmoon at `sl` and resolves its CB1 arming + soul AUTO."""
    g, tm_u = pol.game, p.rc[sl]
    orig = [tm_u.card] + list(getattr(tm_u, "original_dress", []))
    if hasattr(tm_u, "original_dress"):
        tm_u.original_dress.clear()
    p.rc[sl] = None
    nu = g.place_unit_on_rc(p, vc, sl, called_by_ability=(src != vc.name), source_card=src)
    nu.is_overdress = True
    nu.original_dress = orig
    nu.cannot_be_chosen = True
    if g.can_pay_cb(p, 1):
        pool = [("d", c) for c in p.drop if _is_arms(c)] + [("h", c) for c in p.hand if _is_arms(c)]
        if pool and g.pay_cb(p, 1, source_card=vc.name):
            g.record_stat(p, vc.name, "skill_activations", 1)
            pool.sort(key=lambda x: (arm_prio(x[1], p), 0 if x[0] == "d" else 1, x[1].name, x[1].uid))
            z1, a1 = pool[0]
            (p.drop if z1 == "d" else p.hand).remove(a1)
            if len(pool) >= 2:
                rem = sorted(
                    pool[1:],
                    key=lambda x: (0 if x[0] == "d" else 1, 0 if _SUR in x[1].name else 1, x[1].name, x[1].uid),
                )
                z2, a2 = rem[0]
                zn2 = p.drop if z2 == "d" else p.hand
                if a2 in zn2:
                    zn2.remove(a2)
                    p.soul.append(a2)
            arm_card(pol, p, a1, source_card=vc.name)
    return nu


def arm_card(pol, p: PlayerState, arm: CardInstance, source_card: str = "") -> None:
    """Equips Left/Right Deity Arms to VC and triggers Arms AUTO, Aksayya AUTO & Apalra Drop AUTO."""
    g = pol.game
    if _is_left_arms(arm):
        if p.armed_left is not None:
            p.drop.append(p.armed_left)
        p.armed_left = arm
    else:
        if p.armed_right is not None:
            p.drop.append(p.armed_right)
        p.armed_right = arm
    g.log(f"  ⚔️ [Armed VC]: '{arm.name}' via {source_card or 'Order'} (Armed={p.armed_count})")

    # 1. Arms [AUTO](VC): When armed
    if _DYAAVA in arm.name:
        p.dyaava_front_buff_count = getattr(p, "dyaava_front_buff_count", 0) + 1
        g.record_stat(p, arm.name, "skill_activations", 1)
    elif _BOW in arm.name and p.deck:
        g.draw_cards(p, 1, reason="Bowdhanath Armed", source_card=arm.name)
        g.record_stat(p, arm.name, "skill_activations", 1)
    elif _SUR in arm.name:
        opp = g.opponent_of(p)
        bks = sorted(
            [s for s in _BK if (ou := opp.rc.get(s)) is not None and not getattr(ou, "cannot_be_chosen", False)],
            key=lambda s: (-opp.rc[s].card.base_power, s),
        )
        if bks:
            ret = opp.rc[bks[0]]
            g.flush_original_dress(opp, ret)
            opp.rc[bks[0]] = None
            if "Token" not in ret.card.card_type:
                opp.drop.append(ret.card)
            p.opp_rg_retired_this_turn = True
        if p.vc is not None:
            p.vc.power_turn += 10000
        g.record_stat(p, arm.name, "skill_activations", 1)

    # 2. Aksayya [AUTO](VC)[1/Turn]: When armed -> EC(1) & call G1- from drop (or overDress Vairlord)
    if p.vc is not None and _BAV in p.vc.card.name and not p.vc.used_1_per_turn.get("aksayya_armed"):
        p.vc.used_1_per_turn["aksayya_armed"] = True
        p.energy = min(10, p.energy + 1)
        vnm = p.vc.card.name
        g.record_stat(p, vnm, "skill_activations", 1)
        tm_s = [s for s in ("BC", "BL", "BR", "FL", "FR") if (u := p.rc.get(s)) is not None and _is_any_tm(u.card)]
        vs = _srt([c for c in p.drop if _VAIR in c.name])
        nts = _srt([c for c in p.drop if _is_new_tm(c)])
        ots = _srt([c for c in p.drop if _is_orig_tm(c)])
        cds = _srt([c for c in p.drop if _CINDI in c.name])
        if vs and tm_s:
            p.drop.remove(vs[0])
            perform_overdress_vairlord(pol, p, vs[0], tm_s[0], vnm)
        elif ots and p.rc.get("BC") is None and p.face_down_damage_count >= 1 and (not nts or p.energy >= 4):
            p.drop.remove(ots[0])
            resolve_tm_drop_auto(pol, p, g.place_unit_on_rc(p, ots[0], "BC", called_by_ability=True, called_by_vg=True, source_card=vnm))
            trigger_cindi_drop(pol, p)
        elif nts and (sl := open_slot(p, ("BC", "BL", "BR", "FL", "FR"))):
            p.drop.remove(nts[0])
            resolve_tm_drop_auto(pol, p, g.place_unit_on_rc(p, nts[0], sl, called_by_ability=True, called_by_vg=True, source_card=vnm))
            trigger_cindi_drop(pol, p)
        elif ots and (sl := open_slot(p, ("BC", "BL", "BR", "FL", "FR"))):
            p.drop.remove(ots[0])
            resolve_tm_drop_auto(pol, p, g.place_unit_on_rc(p, ots[0], sl, called_by_ability=True, called_by_vg=True, source_card=vnm))
            trigger_cindi_drop(pol, p)
        elif cds and (sl := open_slot(p, ("BL", "BR", "BC", "FL", "FR"))):
            p.drop.remove(cds[0])
            g.place_unit_on_rc(p, cds[0], sl, called_by_ability=True, called_by_vg=True, source_card=vnm)

    # 3. Apalra [AUTO](Drop): When VG armed -> EB(3), call to RC & +5000 until end of turn
    yy_eb = any(_YYUG in c.name for c in p.hand) and any(_is_arms(c) for c in p.hand)
    for ap in _srt([c for c in p.drop if _APAL in c.name]):
        sl = open_slot(p, _FR + _BK)
        if sl is None or p.energy < 3 or (yy_eb and p.energy < 6):
            break
        if g.pay_eb(p, 3):
            p.drop.remove(ap)
            nu = g.place_unit_on_rc(p, ap, sl, called_by_ability=True, source_card=ap.name)
            nu.power_turn += 5000
            g.record_stat(p, ap.name, "skill_activations", 1)
