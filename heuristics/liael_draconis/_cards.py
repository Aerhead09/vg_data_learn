"""Shared card predicates, slot pickers, and stateless helpers for Liael=Draconis mixins."""

from typing import Optional, Tuple
from core.models import CardInstance, PlayerState, UnitState

FRONT_SLOTS = ("FL", "FR")
BACK_SLOTS = ("BL", "BC", "BR")
ALL_SLOTS = ("FL", "FR", "BL", "BC", "BR")

DRACONIS = ("ドラコニス", "Draconis")
AMORTA = ("アモルタ", "Amorta")
LIAEL = ("リィエル", "Liael")
GAB = ("ガブエリウス", "Gabwelius")
REL = ("レリジアル", "Religeal")
KIKIL = ("キキィル",)
ALMOV = ("アルモーヴ", "Almov")
URTE = ("ウルト", "Urte")
EUPH = ("ユユリア", "Euphyuria")
GURA = ("ぐらがおん",)
DISS = ("ディセクション", "Dissection")
CERR = ("せるがおん", "Cerrgaon")
BLADE = ("ブレードフェザー", "Bladefeather")
NEBULA = ("星霧騎士の道", "Nebula Knight")
FIRE = ("煌結晶", "Fire Regalis")
TWIN = ("双つに連なる守護の法陣", "Twincast")
GRAIL = ("恩寵湛えし聖なる杯", "Gratias Gradale")
YSCUD = ("Yscudyyd", "イスクディート")
ORIF = ("Oriflamme", "戦旗")


def has_any(name: str, keys) -> bool:
    return any(k in name for k in keys)


def is_g3_liael_vg(p: PlayerState) -> bool:
    return p.vg_grade() >= 3 and (p.vg_has_name("リィエル") or p.vg_has_name("Liael"))


def has_g3_liael_rd(p: PlayerState) -> bool:
    return any(c.base_grade >= 3 and has_any(c.name, LIAEL) for c in p.ride_deck)


def has_kikil_on_rc(p: PlayerState) -> bool:
    return any(u is not None and has_any(u.card.name, KIKIL) for u in p.rc.values())


def avail_soul_excl(p: PlayerState):
    """Returns (all_soul, soft_exclude) — Draconis Divine Skill can ride from Drop too, so never block SB!"""
    excl = ["ドラコニス", "Draconis"] if not p.divine_skill_used_game else None
    return list(p.soul), excl


def deploy_rank(name: str) -> int:
    for idx, keys in enumerate((ALMOV, YSCUD, REL, KIKIL, URTE, CERR, EUPH, DISS, GURA, GAB)):
        if has_any(name, keys):
            return idx
    return 10


def pick_deploy_slot(p: PlayerState, c: CardInstance) -> Optional[str]:
    nm = c.name
    if has_any(nm, EUPH) or has_any(nm, DISS) or has_any(nm, GURA):
        order = ("BC", "BL", "BR")
    elif has_any(nm, ALMOV) or has_any(nm, CERR):
        order = ("BL", "BR", "BC")
    else:
        order = BACK_SLOTS if c.base_grade == 1 else FRONT_SLOTS
    for s in order:
        if p.rc.get(s) is None:
            return s
    return None


def pick_battle_call_slot(p: PlayerState, chosen: CardInstance) -> Optional[str]:
    for s in FRONT_SLOTS:
        if p.rc.get(s) is None:
            return s
    for s in FRONT_SLOTS:
        u = p.rc.get(s)
        if u is not None and u.rested:
            return s
    if chosen.base_grade <= 1:
        for s in BACK_SLOTS:
            if p.rc.get(s) is None:
                return s
    return None


def pick_draconis_act_bind(game, p: PlayerState) -> Tuple[Optional[str], Optional[CardInstance]]:
    """Selects (rc_slot_or_None, card) to bind for Draconis [ACT](VC), preferring Drop over RC."""
    b_names = {b.name for b in p.bind}
    opp = game.opponent_of(p)
    need_div = (
        opp is not None and opp.vg_grade() >= 3 and not p.divine_skill_used_game
        and not any(s.base_grade >= 3 and has_any(s.name, LIAEL) for s in p.soul)
    )
    l_drops = [c for c in p.drop if c.base_grade >= 3 and has_any(c.name, LIAEL)]
    sole_uid = l_drops[0].uid if (need_div and len(l_drops) == 1) else None

    d_norms = [c for c in p.drop if c.is_unit and not c.is_trigger and not c.is_order and c.uid != sole_uid]
    if d_norms:
        def b_key(c: CardInstance):
            has_cp = any(d.name == c.name for d in p.deck)
            new_b = c.name not in b_names
            if has_any(c.name, URTE) and p.deck:
                r = 0  # Free top-5 G3 search makes Draconis ACT hand-neutral!
            elif has_any(c.name, GAB) and new_b and has_cp:
                r = 1
            elif has_any(c.name, KIKIL) and new_b and has_cp:
                r = 2
            elif has_any(c.name, REL) and new_b and has_cp:
                r = 3
            elif new_b and has_cp and not c.from_ride_deck:
                r = 4
            elif has_cp and not c.from_ride_deck:
                r = 5
            else:
                r = 6
            return (r, -c.base_power, -c.base_grade, c.name, c.uid)

        d_norms.sort(key=b_key)
        best_drop = d_norms[0]
        # If Drop only has 0-copy junk (e.g. Ride Deck G1) while RC has Urte, bind RC Urte for free G3 search
        if b_key(best_drop)[0] >= 6:
            rc_urte = next(
                ((s, u.card) for s in ALL_SLOTS if (u := p.rc.get(s)) is not None and has_any(u.card.name, URTE)),
                None,
            )
            if rc_urte is not None and p.deck:
                return rc_urte
        return None, best_drop

    rc_cands = [
        (0 if has_any(u.card.name, URTE) else (1 if s in BACK_SLOTS else 2), u.card.base_power, s, u.card)
        for s in ALL_SLOTS
        if (u := p.rc.get(s)) is not None and u.card.is_unit and not u.card.is_trigger
    ]
    if rc_cands:
        rc_cands.sort(key=lambda x: (x[0], x[1], x[2], x[3].uid))
        return rc_cands[0][2], rc_cands[0][3]
    return None, None


def resolve_urte_bind(game, p: PlayerState, bound_card: CardInstance) -> None:
    """Urte & Ruelle [AUTO]: Bound by G3+ Liael VG -> top 5 search 1 non-Regalis G3 + shuffle."""
    if not has_any(bound_card.name, URTE) or not is_g3_liael_vg(p) or not p.deck:
        return
    g3s = sorted(
        [c for c in p.deck[:5] if c.base_grade == 3 and not c.is_regalis_piece],
        key=lambda c: (
            0 if has_any(c.name, DRACONIS) else (1 if has_any(c.name, AMORTA) else (2 if has_any(c.name, GAB) else 3)),
            -c.base_power, c.name, c.uid,
        ),
    )
    if g3s:
        ch = g3s[0]
        p.deck.remove(ch)
        p.hand.append(ch)
        p.drawn_set_this_game.add(ch.name)
        game.record_stat(p, ch.name, "total_drawn", 1)
        game.record_stat(p, bound_card.name, "skill_activations", 1)
        game.record_stat(p, bound_card.name, "cards_drawn_by_skill", 1)
        game.log(f"  [Urte Bind]: Top 5 -> Added '{ch.name}' to Hand!")
    game.rng.shuffle(p.deck)


def pick_rg_to_bind(p: PlayerState, booster: Optional[UnitState], same_name_only: bool) -> Optional[str]:
    """Selects best RC slot to bind (rested Urte > rested front > rested back > standing)."""
    cands = []
    for s in ALL_SLOTS:
        u = p.rc.get(s)
        if u is None or u == booster:
            continue
        copies = sum(1 for c in p.deck if c.name == u.card.name)
        if same_name_only and copies == 0:
            continue
        if has_any(u.card.name, URTE) and u.rested:
            pri = 0
        elif s in FRONT_SLOTS and u.rested:
            pri = 1
        elif s in BACK_SLOTS and u.rested:
            pri = 2
        elif has_any(u.card.name, URTE):
            pri = 3
        else:
            pri = 4 if s in BACK_SLOTS else 5
        cands.append((pri, -copies if same_name_only else 0, u.card.base_power, s, u.card.uid))
    if not cands:
        return None
    cands.sort()
    return cands[0][3]


def resolve_booster_eob(game, p: PlayerState, opp: Optional[PlayerState], booster: Optional[UnitState], back_slot: str) -> None:
    """Resolves EOB boost triggers: Almov soul/+5k, Guragaon CC1, Dissection draw, Bladefeather soul/+2k."""
    if booster is None or p.rc.get(back_slot) != booster:
        return
    bn = booster.card.name
    if has_any(bn, ALMOV) and is_g3_liael_vg(p) and opp is not None and opp.vg_grade() >= 3:
        p.rc[back_slot] = None
        p.soul.append(booster.card)
        p.almov_front_rg_buff_count = getattr(p, "almov_front_rg_buff_count", 0) + 1
        game.record_stat(p, bn, "skill_activations", 1)
    elif has_any(bn, GURA) and getattr(p, "unit_placed_by_divine_vg_this_turn", False) and p.face_down_damage_count > 0:
        p.rc[back_slot] = None
        p.drop.append(booster.card)
        game.record_stat(p, bn, "skill_activations", 1)
        game.counter_charge(p, 1, source_card=bn)
    elif has_any(bn, DISS) and len(p.soul) >= 2 and len(p.hand) <= 5 and len(p.deck) >= 2 and p.face_down_damage_count == 0:
        avail, excl = avail_soul_excl(p)
        if avail and game.pay_sb(p, 1, exclude_names=excl):
            p.rc[back_slot] = None
            p.drop.append(booster.card)
            game.record_stat(p, bn, "skill_activations", 1)
            game.draw_cards(p, 1, reason="Dissection EOB", source_card=bn)
    elif has_any(bn, BLADE) and len(p.soul) <= 2:
        p.rc[back_slot] = None
        p.soul.append(booster.card)
        tgt = next((u for u in (p.vc, p.rc.get("FL"), p.rc.get("FR")) if u is not None and not u.rested), p.vc)
        if tgt is not None:
            tgt.power_turn += 2000
        game.record_stat(p, bn, "skill_activations", 1)
