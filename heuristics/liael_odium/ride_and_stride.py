"""Liael=Odium: Ride Line, Persona Ride, Animus Copy & Gauge Auto Mixin."""

from core.models import CardInstance, PlayerState, UnitState

_ODIUM, _ANIMUS, _AMORTA, _LIAEL = "オディウム", "アニムス", "アモルタ", "リィエル"
_BANE, _URTE, _ANACH = "断罪", "ウルト", "アナクロノス"


def _has(c_name: str, *keys: str) -> bool:
    return any(k in c_name for k in keys)


class RideStrideMixin:
    """Handles rideline AUTOs, Liael=Animus copy/CONT ride, Persona Ride, and Gauge AUTO triggers."""

    def _ride_has_timepiece(self, p: PlayerState) -> bool:
        return getattr(p, "has_destined_timepiece", False) or any(
            _has(z, "時辰儀", "Destined Timepiece") for z in getattr(p, "order_zone", [])
        )

    def _ride_is_liael_vg(self, p: PlayerState) -> bool:
        return p.vg_has_name(_LIAEL) or p.vg_has_name("Liael")

    def _ride_is_odium_vg(self, p: PlayerState) -> bool:
        return (
            p.vg_has_name(_ODIUM)
            or p.vg_has_name("Odium")
            or (p.vg_has_name(_ANIMUS) and getattr(p, "animus_copied_odium", False))
        )

    def _ride_has_g3_liael_rd_or_vc(self, p: PlayerState, require_g3_vc: bool = False) -> bool:
        in_rd = any(
            c.base_grade >= 3 and _has(c.name, _LIAEL, "Liael")
            for c in getattr(p, "ride_deck", [])
        )
        vc_ok = (p.vg_grade() >= 3 if require_g3_vc else p.vc is not None) and self._ride_is_liael_vg(p)
        return in_rd or vc_ok

    def _ride_resolve_gauge_auto(
        self, p: PlayerState, c: CardInstance, by_liael_g3_vg: bool = False
    ):
        """Resolves abilities triggered when a card is placed into the Regress Gauge."""
        g = self.game
        if _has(c.name, _BANE, "Distorted"):
            if len(p.deck) >= 1:
                g.draw_cards(p, 1, reason="Distorted Bane Gauge AUTO", source_card=c.name)
            if p.vc is not None:
                p.vc.power_turn += 10000
                g.record_stat(p, c.name, "skill_activations", 1)
                g.log(f"    [AUTO] '{c.name}' -> Draw 1, VG +10,000 Power!")
            return

        if by_liael_g3_vg and _has(c.name, _URTE, "Urte") and len(p.deck) >= 1:
            g3s = sorted(
                [x for x in p.deck[:5] if x.base_grade == 3 and not x.is_regalis_piece],
                key=lambda x: (
                    0 if _has(x.name, _ANIMUS, "Animus") else (1 if _has(x.name, _ODIUM, "Odium") else (2 if _has(x.name, _BANE, "Distorted") else 3)),
                    -x.base_power, x.name, x.uid,
                ),
            )
            if g3s:
                chosen = g3s[0]
                p.deck.remove(chosen)
                p.hand.append(chosen)
                p.drawn_set_this_game.add(chosen.name)
                g.record_stat(p, c.name, "skill_activations", 1)
                g.log(f"    [AUTO] '{c.name}' retrieved G3 '{chosen.name}' to hand!")
            g.rng.shuffle(p.deck)

    def on_ride_deck_discard(self, p: PlayerState, disc: CardInstance):
        """Resolves Laela auto-ability when discarded as Ride Deck cost."""
        self._mulligan_resolve_laela_discard(p, disc, reserve_soul=0)

    def on_ride(self, p: PlayerState, old_vg: CardInstance, new_vg: CardInstance):
        """Resolves rideline on-ride auto abilities and Liael=Animus VG placement copy."""
        g = self.game
        if not hasattr(p, "regress_gauges"):
            p.regress_gauges = []

        if (
            old_vg is not None
            and _has(old_vg.name, "ティティ", "Titi")
            and p.going_second
            and "Energy Generator" not in p.crest_zone
            and not getattr(p, "_starter_drawn", False)
        ):
            g.draw_cards(p, 1, reason="Starter Draw", source_card=old_vg.name)
            p._starter_drawn = True

        if _has(new_vg.name, "ティグラット", "Tiglat"):
            has_rd = any(c.base_grade == 3 and _has(c.name, _LIAEL, "Liael") for c in getattr(p, "ride_deck", []))
            if has_rd or p.vc is not None:
                p.has_destined_timepiece = True
                if "時辰儀・宿命之翼" not in p.order_zone:
                    p.order_zone.append("時辰儀・宿命之翼")
                g.record_stat(p, new_vg.name, "skill_activations", 1)
                g.log("  [AUTO] Tiglat placed '時辰儀・宿命之翼' in Order Zone!")

        elif _has(new_vg.name, "時空巨兵", "Severed Lifeline") and old_vg is not None and _has(old_vg.name, "ティグラット", "Tiglat"):
            discardable = self._mulligan_discardable_hand(p)
            if discardable:
                chosen = min(
                    discardable,
                    key=lambda c: (
                        0 if _has(c.name, _BANE, "Distorted") else (1 if _has(c.name, _ANACH, "Anachronos") else 2),
                        -(self.deck_specific_discard_score(p, c) or 50),
                        -c.base_power, -c.base_grade, c.name, c.uid,
                    ),
                )
                p.hand.remove(chosen)
                p.regress_gauges.append(chosen)
                g.draw_cards(p, 2, reason="G2 Ride Ability", source_card=new_vg.name)
                g.record_stat(p, new_vg.name, "skill_activations", 1)
                self._ride_resolve_gauge_auto(p, chosen, by_liael_g3_vg=False)

        elif _has(new_vg.name, _ANIMUS, "Animus"):
            odium_src = [
                c for c in (p.soul + p.drop)
                if c.base_grade == 3 and _has(c.name, _ODIUM, "Odium", _AMORTA)
            ]
            if odium_src:
                p.animus_copied_odium = True
                g.record_stat(p, new_vg.name, "skill_activations", 1)
                g.log(f"  [AUTO] '{new_vg.name}' copied '{odium_src[0].name}'!")

    def execute_g3_plus_normal_ride(self, p: PlayerState):
        """Normal Ride on Turn 4+ (Liael=Animus [CONT] over Odium/Amorta, or Liael=Odium Persona Ride)."""
        if p.vc is None or getattr(p, "ridden_this_turn", False) or p.vg_grade() < 3:
            return

        old_card = p.vc.card
        can_animus = _has(old_card.name, _ODIUM, "Odium", _AMORTA) or getattr(p, "animus_copied_odium", False)
        animus = sorted([c for c in p.hand if _has(c.name, _ANIMUS, "Animus")], key=lambda c: (c.name, c.uid)) if can_animus else []
        odium = sorted([c for c in p.hand if _has(c.name, _ODIUM, "Odium")], key=lambda c: (c.name, c.uid))
        chosen = animus[0] if animus else (odium[0] if odium else None)
        if chosen is None:
            return

        p.hand.remove(chosen)
        p.soul.append(old_card)
        p.vc = UnitState(card=chosen, circle="VC", rested=False)
        p.ridden_this_turn = True
        self.game.record_stat(p, chosen.name, "ridden_or_stridden", 1)

        if old_card.name == chosen.name or (_has(chosen.name, _ANIMUS, "Animus") and can_animus) or (_has(chosen.name, _ODIUM, "Odium") and getattr(p, "animus_copied_odium", False)):
            p.persona_ride_active = True
            self.game.draw_cards(p, 1, reason="Persona Ride", source_card=chosen.name)
            self.game.log(f"  [PERSONA RIDE] Normal Rode '{chosen.name}'!")
        self.on_ride(p, old_card, chosen)
