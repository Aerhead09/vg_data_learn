"""Stateless combat & order selection helpers for Liael=Draconis mixins."""

from typing import Optional
from core.models import CardInstance, PlayerState, UnitState
from heuristics.liael_draconis._cards import (
    ALL_SLOTS, FRONT_SLOTS, ALMOV, CERR, DRACONIS, EUPH, GAB, KIKIL, LIAEL, REL, URTE, YSCUD,
    avail_soul_excl, has_any, has_g3_liael_rd, is_g3_liael_vg,
)


def order_top_call_rank(
    p: PlayerState, c: CardInstance, has_k: bool, need_e4: bool, bc_empty: bool
) -> int:
    """Ranks top-N candidates for Nebula Knight Order & Fire Regalis."""
    nm = c.name
    if need_e4 and has_any(nm, ALMOV):
        return 0
    if has_any(nm, REL):
        return 1
    if has_any(nm, KIKIL) and not has_k:
        return 2
    if has_any(nm, ALMOV):
        return 3
    if has_any(nm, EUPH) and bc_empty:
        return 4
    if has_any(nm, YSCUD) and not p.unique_skill_used_game:
        return 5
    if has_any(nm, URTE):
        return 6
    if has_any(nm, CERR):
        return 7
    if has_any(nm, LIAEL):
        return 9
    return 8


def pick_divine_candidate(game, p: PlayerState, opp: Optional[PlayerState]):
    """Returns (zone, card) if Draconis Divine Skill should fire at end of VC battle, else None."""
    if (
        p.vc is None or not has_any(p.vc.card.name, DRACONIS)
        or p.divine_skill_used_game or opp is None or opp.vg_grade() < 3
    ):
        return None
    cands = [
        (0 if has_any(c.name, DRACONIS) else 1, 0 if z == "drop" else 1, c.name, c.uid, z, c)
        for z, zl in (("soul", p.soul), ("drop", p.drop))
        for c in zl if c.base_grade >= 3 and has_any(c.name, LIAEL)
    ]
    if not cands:
        return None
    cands.sort(key=lambda x: (x[0], x[1], x[2], x[3]))
    is_drac = (cands[0][0] == 0)
    has_cb = game.can_pay_cb(p, 1)
    if is_drac:
        ok = p.persona_ride_active or has_cb or len(opp.damage) >= 4 or len(p.damage) >= 4
    else:
        # Riding Amorta forfeits Draconis ACT & Persona Ride next turn; only ride for lethal/burst
        ok = len(opp.damage) >= 4 or len(p.damage) >= 4 or (p.persona_ride_active and has_cb)
    return (cands[0][4], cands[0][5]) if ok else None


def resolve_euphyuria_boost(
    game, p: PlayerState, opp: Optional[PlayerState], attacker: UnitState, booster: Optional[UnitState]
) -> None:
    """Resolves Euphyuria +5k/+2k boost and SB1 Drop->Deck bottom recycle +5k buff."""
    if booster is None or not has_any(booster.card.name, EUPH) or not is_g3_liael_vg(p):
        return
    booster.power_battle += 5000
    if attacker.circle != "VC":
        return
    booster.power_battle += 2000

    u_names = {p.vc.card.name} if p.vc is not None else set()
    for s in ALL_SLOTS:
        u = p.rc.get(s)
        if u is not None:
            u_names.add(u.card.name)

    need_div = not p.divine_skill_used_game and not any(
        s.base_grade >= 3 and has_any(s.name, LIAEL) for s in p.soul
    )
    l_drops = [c for c in p.drop if c.base_grade >= 3 and has_any(c.name, LIAEL)]
    sole_uid = l_drops[0].uid if (need_div and len(l_drops) == 1) else None

    recs = sorted(
        [c for c in p.drop if c.name in u_names and not c.from_ride_deck and c.uid != sole_uid],
        key=lambda c: (0 if has_any(c.name, GAB) else (1 if has_any(c.name, KIKIL) else 2), -c.base_power, c.name, c.uid),
    )
    _, excl = avail_soul_excl(p)
    if recs and len(p.soul) >= 1 and game.pay_sb(p, 1, exclude_names=excl):
        rec = recs[0]
        p.drop.remove(rec)
        game.move_card_to_deck_bottom(p, rec)
        tgt = attacker
        if pick_divine_candidate(game, p, opp) is not None:
            st_rgs = [u for s in FRONT_SLOTS if (u := p.rc.get(s)) is not None and not u.rested]
            if st_rgs:
                tgt = st_rgs[0]
        tgt.power_turn += 5000
        game.record_stat(p, booster.card.name, "skill_activations", 1)


def resolve_kikil_eob(game, p: PlayerState, attacker: UnitState) -> None:
    """Kikil [AUTO](RC): Mandatory EOB retire/soul + draw 1 if sole Kikil on RC."""
    if attacker.circle == "VC" or not has_any(attacker.card.name, KIKIL) or p.rc.get(attacker.circle) != attacker:
        return
    other_k = any(
        s != attacker.circle and u is not None and u.card.name == attacker.card.name
        for s, u in p.rc.items()
    )
    if other_k:
        return
    on_drac = p.vg_grade() >= 3 and (p.vg_has_name("ドラコニス") or p.vg_has_name("Draconis"))
    rd_drac = any(c.base_grade == 3 and has_any(c.name, DRACONIS) for c in p.ride_deck)
    if not (on_drac or rd_drac):
        return
    p.rc[attacker.circle] = None
    if on_drac and (len(p.soul) <= 2 or any(b.name == attacker.card.name for b in p.bind)):
        p.soul.append(attacker.card)
    else:
        p.drop.append(attacker.card)
    game.record_stat(p, attacker.card.name, "skill_activations", 1)
    if p.deck:
        game.draw_cards(p, 1, reason="Kikil EOB", source_card=attacker.card.name)


def resolve_on_place_liael_rc(game, p: PlayerState, unit: UnitState, from_hand: bool) -> None:
    """Resolves Almov EC1, Religeal SB1 top-7, Gabwelius SB1 top/bot, and Urte & Ruelle CB1."""
    nm, g3_liael = unit.card.name, is_g3_liael_vg(p)

    if has_any(nm, ALMOV):
        if g3_liael or has_g3_liael_rd(p):
            p.energy = min(10, p.energy + 1)
            game.record_stat(p, nm, "skill_activations", 1)
        return

    if has_any(nm, REL) and g3_liael and len(p.soul) >= 1 and p.deck:
        _, excl = avail_soul_excl(p)
        if game.pay_sb(p, 1, exclude_names=excl):
            game.record_stat(p, nm, "skill_activations", 1)
            hits = sorted(
                [c for c in p.deck[:7] if (c.base_grade >= 3 and has_any(c.name, LIAEL)) or has_any(c.name, GAB)],
                key=lambda c: (0 if has_any(c.name, DRACONIS) else (1 if has_any(c.name, GAB) else 2), -c.base_power, c.name, c.uid),
            )
            if hits:
                pick = hits[0]
                p.deck.remove(pick)
                p.hand.append(pick)
                p.drawn_set_this_game.add(pick.name)
                game.record_stat(p, pick.name, "total_drawn", 1)
                game.record_stat(p, nm, "cards_drawn_by_skill", 1)
            game.rng.shuffle(p.deck)
        return

    if has_any(nm, GAB) and len(p.soul) >= 1 and p.deck:
        _, excl = avail_soul_excl(p)
        if game.pay_sb(p, 1, exclude_names=excl):
            game.record_stat(p, nm, "skill_activations", 1)
            top = p.deck[0]
            opp = game.opponent_of(p)
            # At exact 4 damage with dmg >= opp.dmg, bottom-deck a Heal Trigger so Draconis's Drive Check won't self-heal out of 4-dmg Gabwelius!
            is_heal = top.is_trigger and ("Heal" in top.card_type or "Heal" in top.name or "インヴィガレイト" in top.name or "アラウヌス" in top.name or "エレイン" in top.name)
            avoid_heal = (
                is_heal and unit.called_by_vg_ability and len(p.damage) == 4
                and opp is not None and len(p.damage) >= len(opp.damage)
                and game.can_pay_cb(p, 1) and not getattr(p, "rg_drive_check_performed_this_turn", False)
            )
            if not top.is_trigger or avoid_heal:
                top_c = p.deck.pop(0)
                game.move_card_to_deck_bottom(p, top_c)
                unit.power_turn += 5000
        return

    if has_any(nm, URTE) and from_hand and (g3_liael or has_g3_liael_rd(p)):
        l_drops = sorted([c for c in p.drop if has_any(c.name, LIAEL)], key=lambda c: (0 if has_any(c.name, DRACONIS) else 1, c.name, c.uid))
        has_drac = any(has_any(c.name, DRACONIS) for c in p.hand)
        safe_cb = game.can_pay_cb(p, 2) or (game.can_pay_cb(p, 1) and (p.vg_grade() < 3 or not has_drac))
        if l_drops and safe_cb and game.pay_cb(p, 1, source_card=nm):
            rec = l_drops[0]
            p.drop.remove(rec)
            p.hand.append(rec)
            game.record_stat(p, nm, "skill_activations", 1)
