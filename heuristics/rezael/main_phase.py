"""Rezael Veritas: Main Phase, Gate of the Moon, Divine Skill & On-Place RC Mixin."""

from typing import List, Optional
from core.models import CardInstance, PlayerState, UnitState

MAX_MAIN_ACTIONS = 12
_FRONT, _BACK = ("FL", "FR"), ("BL", "BC", "BR")
_G3R = "G3 Fated One of Miracles, Rezael"
_VER = "G4 Miracle of the Moon, Rezael Veritas"
_FRE = "G3 Phantasm True Beast of Twin Skies, Freivulvz"
_ORC = "G2 Knight of Vast Grace, Orcades"
_FLO = "G2 Flower Rain Angel"
_REF = "G2 Phantasm True Beast of Miracles, Refistol"
_NIL = "G2 Knight of Swift Bow, Nilberis"
_DIS = "G1 Dissection Angel"
_GATE = "Token: Gate of the Moon"


def _mkey(c: CardInstance, ranks: tuple):
    return (-next((v for k, v in ranks if k in c.name), 50), -c.base_power, -c.base_grade, c.name, c.uid)


def _has_rezael_acc(p: PlayerState) -> bool:
    if p.vg_grade() >= 3 and p.vg_has_name("Rezael"):
        return True
    return any(c.base_grade >= 3 and "Rezael" in c.name for c in getattr(p, "ride_deck", []))


def _is_fodder(c: CardInstance) -> bool:
    return "Phantasm True Beast" in c.name or "Rezael Veritas" in c.name


class MainPhaseMixin:
    """Handles Gate of the Moon ACT, Divine Skill ACT, RC deployment, and On-Place AUTOs."""

    def _main_pick_slot(self, p: PlayerState, card: CardInstance, avoid: Optional[List[str]] = None) -> Optional[str]:
        av = set(avoid or [])
        slots = _BACK if (card.base_grade <= 1 or (card.name == _FLO and p.vg_grade() >= 3)) else _FRONT
        return next((s for s in slots if s not in av and p.rc.get(s) is None), next((s for s in slots if s not in av and p.rc.get(s) is not None and p.rc[s].rested), None))

    def _main_place(self, p: PlayerState, card: CardInstance, slot: str, from_hand: bool, src: str):
        u = self.game.place_unit_on_rc(p, card, slot, called_by_ability=not from_hand, source_card=src)
        self.resolve_on_place_rc(p, u, from_hand=from_hand)

    def on_place_rc_deck(self, p: PlayerState, unit: UnitState, from_hand: bool):
        """Resolves Orcades, Refistol, Flower Rain Angel, and Nilberis On-Place RC abilities."""
        g, c = self.game, unit.card
        if c.name == _ORC and from_hand and _has_rezael_acc(p):
            vg_g = p.vg_grade()
            valid = [x for x in p.deck if x.is_unit and not x.is_trigger and not x.is_sentinel and x.base_grade <= vg_g]
            if valid:
                tgt = min(valid, key=lambda x: _mkey(x, ((_FRE, 100), (_REF, 90), (_NIL, 80))))
                p.deck.remove(tgt)
                p.drop.append(tgt)
                g.record_stat(p, c.name, "skill_activations", 1)
                g.log(f"  [Orcades [AUTO]]: Dumped '{tgt.name}' from Deck to Drop!")
            g.rng.shuffle(p.deck)

        elif c.name == _REF and g.can_pay_cb(p, 1) and g.pay_cb(p, 1, source_card=c.name):
            g.record_stat(p, c.name, "skill_activations", 1)
            on_ver = (p.vc is not None and p.vc.card.name == _VER)
            need_fod = on_ver and g.phase != "BATTLE" and not any(_is_fodder(x) for x in p.hand)
            cb_ok = (g.phase == "BATTLE" or p.vg_grade() < 3 or p.face_up_damage_count >= 1)
            hits = sorted([x for x in p.deck[:7] if x.base_grade >= 3 and "Rezael" in x.name], key=lambda x: (0 if x.name == _VER else 1, -x.base_power, x.name, x.uid))
            if hits and cb_ok and ((not any(x.name == _VER for x in p.hand) and not on_ver) or need_fod):
                f = hits[0]
                p.deck.remove(f)
                p.hand.append(f)
                p.drawn_set_this_game.add(f.name)
                g.record_stat(p, f.name, "total_drawn", 1)
                g.record_stat(p, c.name, "cards_drawn_by_skill", 1)
                g.rng.shuffle(p.deck)
                g.log(f"  [Refistol [AUTO]]: Top 7 -> Added '{f.name}' to Hand!")
            else:
                g.rng.shuffle(p.deck)
                g.counter_charge(p, 1, source_card=c.name)

        elif c.name == _FLO and from_hand and _has_rezael_acc(p):
            min_cb = 2 if p.vg_grade() >= 3 else 1
            if p.face_up_damage_count >= min_cb and g.pay_cb(p, 1, source_card=c.name):
                g.record_stat(p, c.name, "skill_activations", 1)
                g2d = sorted([x for x in p.drop if x.is_unit and not x.is_sentinel and not x.is_trigger and x.base_grade >= 2 and x.name != _G3R], key=lambda x: _mkey(x, ((_ORC, 95), (_NIL, 90), (_REF, 85), (_FLO, 75), (_FRE, 60))))
                ef = [s for s in _FRONT if p.rc.get(s) is None]
                if g.phase != "BATTLE" and p.has_gate_of_the_moon and g2d and ef:
                    p.drop.remove(g2d[0])
                    self._main_place(p, g2d[0], ef[0], False, c.name)
                else:
                    g.draw_cards(p, 1, reason="Flower Rain Angel [AUTO]", source_card=c.name)

        elif c.name == _NIL and unit.called_by_vg_ability and p.vg_grade() >= 3:
            unit.power_turn += 10000
            g.record_stat(p, c.name, "skill_activations", 1)

    def execute_main_phase(self, p: PlayerState):
        """Bounded Main Phase action loop (MAX_MAIN_ACTIONS = 12)."""
        p.gate_of_the_moon_used_turn = False
        self.execute_prison_bailout(p)
        for _ in range(MAX_MAIN_ACTIONS):
            if self.game.check_timing() or not any((
                self._main_divine_skill(p),
                self._main_gate_of_the_moon(p),
                self._main_call_front(p),
                self._main_call_back(p),
            )):
                break

    def _main_divine_skill(self, p: PlayerState) -> bool:
        if p.divine_skill_used_game or p.vc is None or len(p.soul) < 1:
            return False
        on_g3, on_ver = (p.vc.card.name == _G3R), (p.vc.card.name == _VER and any(x.name == _G3R for x in p.soul + p.drop))
        if not (on_g3 or on_ver):
            return False
        crits = sorted([c for c in p.drop if "Critical" in c.name or "Critical" in c.card_type], key=lambda c: (c.name, c.uid))
        ok = on_ver or len(p.damage) >= 4 or (len(p.damage) >= 3 and len(crits) >= 2 and not any(x.name == _VER for x in p.hand))
        if not ok or not (self.game.pay_sb(p, 1, exclude_names=["Fated One of Miracles, Rezael"]) or self.game.pay_sb(p, 1)):
            return False
        p.divine_skill_used_game = True
        p.rezael_miracle_heal_armed = True
        p.vc.drive_turn += 1
        for ct in crits:
            p.drop.remove(ct)
            p.deck.append(ct)
        self.game.rng.shuffle(p.deck)
        self.game.record_stat(p, p.vc.card.name, "skill_activations", 1)
        self.game.log(f"  ✨⚡ [{p.name} DIVINE SKILL]: Returned {len(crits)} Crits, Drive +1, Miracle Heal ARMED!")
        return True

    def _main_gate_of_the_moon(self, p: PlayerState) -> bool:
        if not p.has_gate_of_the_moon or getattr(p, "gate_of_the_moon_used_turn", False):
            return False
        ptb = sorted([c for c in p.deck if "Phantasm True Beast" in c.name and not c.is_sentinel], key=lambda c: (0 if "Refistol" in c.name else 1, -c.base_power, c.name, c.uid))
        slot = next((s for s in _FRONT if p.rc.get(s) is None), None)
        min_s = 2 if p.divine_skill_used_game else 3
        if not ptb or slot is None or (p.energy < 3 and len(p.soul) < min_s):
            return False
        refs = [c for c in ptb if "Refistol" in c.name]
        ch = refs[0] if (refs and (p.face_down_damage_count > 0 or p.vg_grade() == 3 or self.game.can_pay_cb(p, 1))) else ptb[0]
        paid = self.game.pay_eb(p, 3) if (p.energy >= 6 or (p.energy >= 3 and len(p.soul) < min_s)) else (
            self.game.pay_sb(p, 2, exclude_names=["Fated One of Miracles, Rezael"]) or self.game.pay_sb(p, 2)
        )
        if not paid:
            return False
        p.gate_of_the_moon_used_turn = True
        p.deck.remove(ch)
        self.game.rng.shuffle(p.deck)
        self.game.record_stat(p, _GATE, "skill_activations", 1)
        self.game.log(f"  🌙 [Gate of the Moon [ACT]]: Called '{ch.name}' to {slot}!")
        self._main_place(p, ch, slot, False, _GATE)
        return True

    def _main_call_front(self, p: PlayerState) -> bool:
        vg_g = p.vg_grade()
        ef = [s for s in _FRONT if p.rc.get(s) is None]
        if vg_g < 2 or not ef:
            return False
        on_ver = (p.vc is not None and p.vc.card.name == _VER)
        fod = sum(1 for x in p.hand if _is_fodder(x))
        cands = sorted([
            c for c in p.hand
            if c.is_unit and not c.is_sentinel and not c.is_trigger and 2 <= c.base_grade <= vg_g and c.name != _VER
            and not (c.name == _FLO and vg_g >= 3 and any(p.rc.get(b) is None for b in _BACK))
            and not (on_ver and _is_fodder(c) and fod <= 1)
        ], key=lambda c: _mkey(c, ((_ORC, 95), (_REF, 90), (_NIL, 85), (_FLO, 80))))
        if not cands:
            return False
        p.hand.remove(cands[0])
        self._main_place(p, cands[0], ef[0], True, cands[0].name)
        return True

    def _main_call_back(self, p: PlayerState) -> bool:
        vg_g = p.vg_grade()
        eb = [s for s in _BACK if p.rc.get(s) is None]
        if vg_g < 1 or not eb:
            return False
        cands = sorted([
            c for c in p.hand
            if c.is_unit and not c.is_sentinel and not c.is_trigger and c.base_grade <= vg_g
            and (c.base_grade == 1 or (c.name == _FLO and vg_g >= 3))
        ], key=lambda c: _mkey(c, ((_DIS, 90), (_FLO, 85))))
        if not cands:
            return False
        p.hand.remove(cands[0])
        self._main_place(p, cands[0], eb[0], True, cands[0].name)
        return True
