"""Seraph Snow: Ride Line, Prison Imprison Helpers & G4 Purelight Ride Mixin."""

from typing import Callable, Optional
from core.models import CardInstance, PlayerState, UnitState

_ALL, _B, _F = ("FL", "FR", "BL", "BC", "BR"), ("BL", "BC", "BR"), ("FL", "FR")
_SER, _PUR, _UPG = "セラス", "ピュアライト", "アップグレーダー"


def _has(n: str, jp: str, en: str) -> bool:
    return jp in n or en in n


class RideStrideMixin:
    """Handles rideline AUTOs, Normal/Persona Ride, Security Upgrader Superior Ride, and Prison helpers."""

    def _ride_ensure_prison(self, p: PlayerState):
        if not hasattr(p, "prison_cards"):
            p.prison_cards = []

    def _ride_has_g3_seraph_rd(self, p: PlayerState) -> bool:
        return any(c.base_grade == 3 and _has(c.name, _SER, "Seraph") for c in p.ride_deck)

    def _ride_has_purelight_available(self, p: PlayerState) -> bool:
        return any(_has(c.name, _PUR, "Purelight") for c in (p.deck + p.drop + p.hand))

    def _ride_pay_sb_seraph(self, p: PlayerState) -> bool:
        """Pays SB1 specifically with a 'Seraph' card as required by G4 Purelight."""
        cands = sorted([c for c in p.soul if _has(c.name, _SER, "Seraph")], key=lambda c: (1 if _PUR in c.name else 0, c.base_grade, c.name, c.uid))
        if not cands:
            return False
        p.soul.remove(cands[0])
        p.drop.append(cands[0])
        self.game.log(f"  [{p.name} COST]: SB1 'Seraph' -> ['{cands[0].name}']")
        return True

    def _ride_imprison_zone(self, p: PlayerState, zone: list, count: int, lbl: str, key_fn: Optional[Callable[[CardInstance], tuple]] = None) -> int:
        self._ride_ensure_prison(p)
        moved = 0
        for _ in range(count):
            if not zone:
                break
            ch = min(zone, key=key_fn) if key_fn else zone[0]
            zone.remove(ch)
            p.prison_cards.append(ch)
            moved += 1
            self.game.log(f"  [Prison]: '{ch.name}' from opp {lbl} (Total: {len(p.prison_cards)})")
        if moved > 0:
            p.opp_imprisoned_this_turn = True
        return moved

    def _ride_imprison_from_opp_hand(self, p: PlayerState, opp: Optional[PlayerState], count: int = 1) -> int:
        return 0 if opp is None else self._ride_imprison_zone(p, opp.hand, count, "Hand", lambda c: (c.is_sentinel, c.is_trigger, c.base_shield, -c.base_grade, c.name, c.uid))

    def _ride_imprison_from_opp_soul(self, p: PlayerState, opp: Optional[PlayerState], count: int = 1) -> int:
        return 0 if opp is None else self._ride_imprison_zone(p, opp.soul, count, "Soul")

    def _ride_imprison_from_opp_drop(self, p: PlayerState, opp: Optional[PlayerState], count: int = 1) -> int:
        return 0 if opp is None else self._ride_imprison_zone(p, opp.drop, count, "Drop", lambda c: (0 if c.is_trigger else 1, -c.base_grade, -c.base_power, c.name, c.uid))

    def _ride_imprison_from_opp_rc(self, p: PlayerState, opp: Optional[PlayerState], count: int = 1) -> int:
        if opp is None:
            return 0
        self._ride_ensure_prison(p)
        moved = 0
        for _ in range(count):
            slots = [s for s in _ALL if opp.rc.get(s) is not None and not getattr(opp.rc[s], "cannot_be_chosen", False)]
            if not slots:
                break
            bs = min(slots, key=lambda s: (0 if s in _F else 1, -opp.rc[s].card.base_power, s))
            tu = opp.rc[bs]
            opp.rc[bs] = None
            p.prison_cards.append(tu.card)
            moved += 1
            self.game.log(f"  [Prison]: '{tu.card.name}' from opp {bs} (Total: {len(p.prison_cards)})")
        if moved > 0:
            p.opp_imprisoned_this_turn = True
        return moved

    def _ride_mount_purelight(self, p: PlayerState, g4_c: CardInstance, pay_cb: bool):
        g, opp = self.game, self.game.opponent_of(p)
        p.soul.append(p.vc.card)
        p.vc = UnitState(card=g4_c, circle="VC", rested=False)
        p.ridden_this_turn = True
        g.record_stat(p, g4_c.name, "ridden_or_stridden", 1)
        if (not pay_cb or g.can_pay_cb(p, 1)) and any(_has(c.name, _SER, "Seraph") for c in p.soul):
            if (not pay_cb or g.pay_cb(p, 1, source_card=g4_c.name)) and self._ride_pay_sb_seraph(p):
                g.record_stat(p, g4_c.name, "skill_activations", 1)
                self._ride_imprison_from_opp_hand(p, opp, 2)
                self._ride_imprison_from_opp_rc(p, opp, 2)
                self._ride_imprison_from_opp_soul(p, opp, 2)

    def on_ride_deck_discard(self, p: PlayerState, disc: CardInstance):
        pass

    def on_ride(self, p: PlayerState, old_vg: CardInstance, new_vg: CardInstance):
        """Resolves Kirna Cobalt & Risatt Peach on-ride AUTOs (starter draw handled by BaseDeckPolicy)."""
        g, opp = self.game, self.game.opponent_of(p)
        p.ridden_this_turn = True
        self._ride_ensure_prison(p)

        if old_vg and _has(old_vg.name, "エバ", "Eva") and p.going_second and "Energy Generator" not in p.crest_zone:
            g.draw_cards(p, 1, reason="Starter Draw", source_card=old_vg.name)

        if _has(new_vg.name, "キルナ・コバルト", "Kirna Cobalt") and self._ride_has_g3_seraph_rd(p):
            ph = sorted([c for c in p.hand if _has(c.name, "ギャラクトラズ", "Galactolus")], key=lambda c: (c.name, c.uid))
            pd = sorted([c for c in p.deck if _has(c.name, "ギャラクトラズ", "Galactolus")], key=lambda c: (c.name, c.uid))
            if (pc := ph[0] if ph else (pd[0] if pd else None)) is not None:
                if pc in p.hand:
                    p.hand.remove(pc)
                    if p.deck:
                        g.draw_cards(p, 1, reason="Kirna Cobalt Order Place", source_card=new_vg.name)
                else:
                    p.deck.remove(pc)
                g.rng.shuffle(p.deck)
                p.order_area.append(pc)
                p.order_zone.append(pc.name)
                p.has_prison = True
                g.record_stat(p, new_vg.name, "skill_activations", 1)
                g.log(f"  [AUTO] '{new_vg.name}' placed '{pc.name}' in Order Zone!")

        elif _has(new_vg.name, "リサット・ピーチ", "Risatt Peach"):
            if p.has_prison and self._ride_has_g3_seraph_rd(p) and p.soul and g.pay_sb(p, 1, exclude_names=[_SER, "Seraph"]):
                if p.deck:
                    g.draw_cards(p, 1, reason="Risatt Peach On-Ride", source_card=new_vg.name)
                self._ride_imprison_from_opp_hand(p, opp, 1)
                g.record_stat(p, new_vg.name, "skill_activations", 1)

    def execute_g3_plus_normal_ride(self, p: PlayerState):
        """Skips Normal Ride when Security Upgrader can superior ride G4 Purelight in Main Phase."""
        g = self.game
        p.upgrader_used_this_turn = False
        p.opp_imprisoned_this_turn = False
        p.exordia_rest_order_used_turn = False
        if p.vc is None or getattr(p, "ridden_this_turn", False) or p.vg_grade() < 3:
            return

        up_rc = any(u is not None and _has(u.card.name, _UPG, "Upgrader") for u in p.rc.values())
        up_hd = any(_has(c.name, _UPG, "Upgrader") for c in p.hand)
        if self._ride_has_purelight_available(p) and (up_rc or (up_hd and any(p.rc.get(s) is None for s in _ALL))):
            g.log("  [Ride Phase]: Holding Security Upgrader -> Skipping Normal Ride!")
            return

        if g4s := sorted([c for c in p.hand if _has(c.name, _PUR, "Purelight")], key=lambda c: (c.name, c.uid)):
            p.hand.remove(g4s[0])
            self._ride_mount_purelight(p, g4s[0], pay_cb=True)
            g.log(f"  [Normal Ride]: Rode G4 '{g4s[0].name}' on VC!")
            return

        if p.vg_grade() == 3 and _has(p.vc.card.name, "セラス・クリアライト", "Seraph Clearlight"):
            cls = sorted([c for c in p.hand if _has(c.name, "クリアライト", "Clearlight")], key=lambda c: (c.name, c.uid))
            if cls and p.vc.card.name == cls[0].name:
                p.hand.remove(cls[0])
                p.soul.append(p.vc.card)
                p.vc = UnitState(card=cls[0], circle="VC", rested=False)
                p.persona_ride_active = True
                p.ridden_this_turn = True
                g.record_stat(p, cls[0].name, "ridden_or_stridden", 1)
                if p.deck:
                    g.draw_cards(p, 1, reason="Persona Ride Draw", source_card=cls[0].name)
                g.log(f"  [Persona Ride]: Rode '{cls[0].name}' -> Drew 1, Front Row +10,000!")

    def _ride_superior_upgrader(self, p: PlayerState) -> bool:
        """Security Upgrader [ACT](RC): Retire -> Superior Ride G4 Purelight STAND (CB0)."""
        if p.vc is None or getattr(p, "ridden_this_turn", False) or getattr(p, "upgrader_used_this_turn", False) or p.vg_grade() < 3 or not (p.vg_has_name(_SER) or p.vg_has_name("Seraph")):
            return False
        pur = next((c for z in (p.deck, p.drop, p.hand) for c in sorted(z, key=lambda x: (x.name, x.uid)) if _has(c.name, _PUR, "Purelight")), None)
        if pur is None:
            return False
        up_s = next((s for s in (_B + _F) if p.rc.get(s) is not None and _has(p.rc[s].card.name, _UPG, "Upgrader")), None)
        if up_s is None:
            up_h = sorted([c for c in p.hand if _has(c.name, _UPG, "Upgrader")], key=lambda c: (c.name, c.uid))
            open_s = [s for s in (_B + _F) if p.rc.get(s) is None]
            if not up_h or not open_s:
                return False
            up_s = open_s[0]
            p.hand.remove(up_h[0])
            self._main_rc(p, up_h[0], up_s, False, up_h[0].name)

        up_u = p.rc[up_s]
        p.rc[up_s] = None
        p.drop.append(up_u.card)
        for z in (p.deck, p.drop, p.hand):
            if pur in z:
                z.remove(pur)
                break
        self.game.rng.shuffle(p.deck)
        p.upgrader_used_this_turn = True
        self.game.record_stat(p, up_u.card.name, "skill_activations", 1)
        self._ride_imprison_from_opp_drop(p, self.game.opponent_of(p), 1)
        self._ride_mount_purelight(p, pur, pay_cb=False)
        self.game.log(f"  [ACT: Upgrader]: Retired {up_s} -> Superior Rode '{pur.name}' STAND!")
        return True
