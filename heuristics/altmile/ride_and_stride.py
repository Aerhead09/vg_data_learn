"""Altmile Policy: Ride & Stride Phase Mixin."""

from typing import List, Optional, Tuple
from core.models import PlayerState, CardInstance, UnitState

_LIVAROT_RULES: Tuple[Tuple[str, int], ...] = (
    ("Twin Sword", 90), ("Great Spear", 85), ("Zero", 80), ("Whitfred", 75),
)
_STRIDE_RULES: Tuple[Tuple[str, int], ...] = (
    ("Yscudyyd", 98), ("Twin Sword", 95), ("Exalted Dragon", 92), ("Turnarr", 91),
    ("Livarot", 90), ("Great Spear", 89), ("Zero", 88), ("Whitfred", 80), ("Inflame Lion", 76), ("Cerrgaon", 75),
)
_ALT_G3 = "G3 Blue Sky Knight, Altmile"
_SIC = "G1 Laurel Knight, Sicilus"


def _rank_key(c: CardInstance, rules: Tuple[Tuple[str, int], ...], default: int = 60):
    score = next((s for pat, s in rules if pat in c.name), default)
    return (-score, -c.base_power, -c.base_grade, c.name, c.uid)


class RideStrideMixin:
    """Mixin for Ride Phase, Bradiark discard recovery, and Stride Step in Altmile."""

    def on_ride(self, p: PlayerState, old_vg: CardInstance, new_vg: CardInstance):
        g = self.game
        if new_vg.name == "G1 Knight of Thin Moon, Felax" and "Millius" in old_vg.name:
            if not p.has_altmile_crest:
                p.crest_zone.append("Crest: Blue Sky Knight, Altmile")
                g.log(f"  [{p.name} Crest]: Acquired Altmile Crest!")
            g.draw_cards(p, 1, reason="Felax On-Ride [AUTO]", source_card=new_vg.name)
            return

        if "Altmile" in new_vg.name and new_vg.base_grade == 3 and "Livarot" in old_vg.name:
            if not g.pay_sb(p, 1):
                return
            g2_rp = [
                c for c in p.deck
                if p.effective_grade_in_zone(c, "deck") == 2 and p.is_royal_paladin_in_deck(c)
            ]
            if not g2_rp:
                return
            target = min(g2_rp, key=lambda c: _rank_key(c, _LIVAROT_RULES))
            p.deck.remove(target)
            p.hand.append(target)
            p.drawn_set_this_game.add(target.name)
            g.record_stat(p, target.name, "total_drawn", 1)
            g.record_stat(p, old_vg.name, "cards_drawn_by_skill", 1)
            g.rng.shuffle(p.deck)
            g.log(f"  [Livarot On-Ride]: Searched deck -> Added '{target.name}' to Hand!")

    def on_ride_deck_discard(self, p: PlayerState, disc: CardInstance):
        self._ride_check_bradiark_recovery(p, disc)

    def _ride_check_bradiark_recovery(self, p: PlayerState, discarded_card: Optional[CardInstance]) -> bool:
        """Bradiark [AUTO](RC/Drop): EB3 & remove self -> return discarded card in Drop to Hand."""
        g = self.game
        if p.energy < 3 or discarded_card is None or discarded_card.is_pseudo_ticket:
            return False
        if discarded_card not in p.drop or "Bradiark" in discarded_card.name:
            return False
        if any(k in discarded_card.name for k in ("Twincast", "Nebula Knight Order", "Fire Regalis", "Heartblaze")):
            return False
        if "Whitfred" in discarded_card.name and sum(1 for x in p.drop if "Whitfred" in x.name) <= 1:
            return False

        # Conserve EB3 for Yscudyyd Unique Skill unless Yscudyyd was discarded or EB >= 6
        has_ysc = not getattr(p, "unique_skill_used_game", False) and any("Yscudyyd" in x.name for x in p.hand)
        if has_ysc and p.energy < 6 and "Yscudyyd" not in discarded_card.name:
            return False

        b_drop = [c for c in p.drop if "Bradiark" in c.name and c != discarded_card]
        b_rc = next(
            ((s, p.rc.get(s)) for s in ("BL", "BC", "BR", "FL", "FR")
             if p.rc.get(s) is not None and "Bradiark" in p.rc.get(s).card.name),
            None,
        )
        if (not b_drop and b_rc is None) or not g.pay_eb(p, 3):
            return False

        if b_drop:
            b_card, loc = b_drop[0], "Drop"
            p.drop.remove(b_card)
        else:
            s, u = b_rc
            p.rc[s] = None
            b_card, loc = u.card, f"RC {s}"

        p.removed_from_fight.append(b_card)
        p.drop.remove(discarded_card)
        p.hand.append(discarded_card)
        p.drawn_set_this_game.add(discarded_card.name)
        g.record_stat(p, b_card.name, "skill_activations", 1)
        g.record_stat(p, b_card.name, "cards_drawn_by_skill", 1)
        g.log(f"  [Bradiark ({loc})]: EB3 & Removed -> Returned '{discarded_card.name}' to Hand!")
        return True

    def execute_stride_step(self, p: PlayerState):
        if p.vc is None:
            return
        fd_g = [c for c in p.g_zone if not c.face_up]
        if not fd_g:
            return

        g3_alt = [c for c in p.hand if c.base_grade == 3 and "Altmile" in c.name]
        aerial = [c for c in fd_g if c.name == "G4 Aerial Divine Knight, Altmile"]
        gablade = [c for c in fd_g if c.name == "G4 Shrouded Divine Knight, Gablade"]

        chosen_g: Optional[CardInstance] = None
        discards: List[CardInstance] = []

        if p.g_zone_face_up_count >= 1 and aerial:
            if not g3_alt and hasattr(self, "_main_activate_sicilus"):
                self._main_activate_sicilus(p)
                g3_alt = [c for c in p.hand if c.base_grade == 3 and "Altmile" in c.name]
            if g3_alt:
                chosen_g, discards = aerial[0], [g3_alt[0]]

        paid_by_hb = False
        if chosen_g is None and gablade:
            chosen_g = gablade[0]
            if self._try_pay_primordial_heartblaze_stride(p):
                paid_by_hb = True
            else:
                spears = [c for c in p.hand if c.name == "G3 Knight of Great Spear (G2 in Deck/Drop)"]
                sicilus = [c for c in p.hand if c.name == _SIC]
                others = [c for c in p.hand if c.base_grade == 3 and not c.is_pseudo_ticket and c not in g3_alt]
                if spears:
                    discards = [spears[0]]
                elif others:
                    discards = [others[0]]
                elif sicilus:
                    discards = [sicilus[0]]
                elif g3_alt:
                    discards = [g3_alt[0]]
                else:
                    cands = sorted(
                        [c for c in p.hand if not c.is_sentinel and not c.is_pseudo_ticket and "Persona Shield" not in c.name and c.base_grade > 0],
                        key=lambda c: (-c.base_grade, -c.base_power, c.name, c.uid),
                    )
                    total_g = 0
                    for c in cands:
                        discards.append(c)
                        total_g += (3 if c.name == _SIC else c.base_grade)
                        if total_g >= 3:
                            break
                    if total_g < 3:
                        discards = []

        if not chosen_g or (not discards and not paid_by_hb):
            return

        g = self.game
        for dc in discards:
            g.discard_from_hand(p, dc, reason="Stride Cost")
            self._ride_check_bradiark_recovery(p, dc)

        chosen_g.face_up = True
        p.g_zone.remove(chosen_g)
        old_vg = p.vc.card
        p.hearts = [old_vg]
        p.vc = UnitState(card=chosen_g, circle="VC", rested=False)
        p.stridden_this_turn = True
        g.record_stat(p, chosen_g.name, "ridden_or_stridden", 1)
        g.log(f"  [{p.name} STRIDE]: '{chosen_g.name}' (Heart: '{old_vg.name}', GB={p.gb_count})")
        self._ride_resolve_on_stride(p, old_vg)

    def _ride_resolve_on_stride(self, p: PlayerState, old_vg: CardInstance):
        g = self.game
        if "Altmile" in old_vg.name:
            for zone in (p.soul, p.drop):
                livs = [c for c in zone if c.name == "G2 Knight of Absolute Blade, Livarot"]
                if livs:
                    rd = [c for c in livs if c.from_ride_deck]
                    t = rd[0] if rd else livs[0]
                    zone.remove(t)
                    g.move_card_to_deck_bottom(p, t)
                    p.next_heart_altmile_cb_reduction = 1
                    g.record_stat(p, t.name, "skill_activations", 1)
                    g.log(f"  [Livarot On-Stride]: Returned '{t.name}' -> Heart Altmile CB -1!")
                    break

        if "Blue Sky Knight, Altmile" not in old_vg.name:
            return
        cb = max(0, 1 - getattr(p, "next_heart_altmile_cb_reduction", 0))
        if not g.can_pay_cb(p, cb):
            return
        if cb > 0:
            g.pay_cb(p, cb, source_card=old_vg.name)
        p.next_heart_altmile_cb_reduction = 0
        g.record_stat(p, old_vg.name, "skill_activations", 1)

        fodder = (_ALT_G3, _SIC)
        fodder_cnt = sum(1 for x in p.hand if x.name in fodder)
        units = sorted(
            [c for c in p.hand if c.is_unit and not c.is_sentinel and not c.is_trigger and not (c.name in fodder and fodder_cnt <= 1)],
            key=lambda c: _rank_key(c, _STRIDE_RULES),
        )
        placed: List[UnitState] = []
        for c in units[:2]:
            if c not in p.hand:
                continue
            front = [s for s in ("FL", "FR") if p.rc.get(s) is None]
            back = [s for s in ("BL", "BC", "BR") if p.rc.get(s) is None]
            opts = front if c.base_grade >= 2 else back
            if not opts:
                continue
            p.hand.remove(c)
            placed.append(
                g.place_unit_on_rc(
                    p, c, opts[0], called_by_ability=True, called_by_vg=True, called_by_altmile=True, source_card=old_vg.name
                )
            )

        buffs = [p.rc.get(s) for s in ("FL", "FR") if p.rc.get(s) is not None]
        if len(buffs) < 2 and p.vc is not None:
            buffs.append(p.vc)
        for bt in buffs[:2]:
            bt.power_turn += 5000
        for u in placed:
            self.resolve_on_place_rc(p, u, from_hand=True)
        g.log(f"  [Heart Altmile]: Buffed {[bt.circle for bt in buffs[:2]]} +5000 Power!")
        for pu in placed:
            self.resolve_on_place_rc(p, pu, from_hand=True)
