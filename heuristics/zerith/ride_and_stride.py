"""Zerith Mirazh: Ride Line, Einelk Discard Search & Persona Ride Mixin."""

from core.models import CardInstance, PlayerState, UnitState

_MAGICK_ORDERS = (
    "回復魔法 エクスルーナス",
    "促進魔法 ヴォクストール",
    "強化魔法 スタルキング",
)


def _is_mirage(name: str) -> bool:
    return ("幻影" in name or "Mirage" in name or "Fantôme" in name) and not (
        "幻創" in name or "Mirazh" in name
    )


class RideStrideMixin:
    """Handles Zerith rideline AUTOs, Einelk discard search, and Persona Ride."""

    def on_ride_deck_discard(self, p: PlayerState, disc: CardInstance):
        """Einelk [AUTO]: When discarded during your turn, cost-free top-7 search."""
        if "エィネルク" in disc.name and p.vg_has_name("ゼーリス"):
            self.game.record_stat(p, disc.name, "skill_activations", 1)
            self.game.log("  [Einelk Ride Discard AUTO]: Discarded during turn -> Top 7 Search!")
            self._ride_resolve_einelk_skill(p, source_name=disc.name)

    def _ride_resolve_einelk_skill(self, p: PlayerState, source_name: str = "追憶の妖精 エィネルク"):
        """Look at top 7 cards -> add up to 1 G3 Mirage or Great Magic card, then shuffle."""
        if len(p.deck) <= 5:
            return
        top_7 = p.deck[:7]
        targets = [
            c for c in top_7
            if (c.base_grade == 3 and _is_mirage(c.name)) or "レインダルト" in c.name
        ]
        if targets:
            has_rain = any("レインダルト" in x.name for x in p.hand) or any(
                "レインダルト" in x.name for x in p.drop
            )

            def _einelk_key(c: CardInstance):
                if "レインダルト" in c.name:
                    pr = 90 if not has_rain else 50
                else:
                    pr = 70
                return (-pr, -c.base_power, -c.base_grade, c.name, c.uid)

            chosen = min(targets, key=_einelk_key)
            p.deck.remove(chosen)
            p.hand.append(chosen)
            p.drawn_set_this_game.add(chosen.name)
            self.game.record_stat(p, chosen.name, "total_drawn", 1)
            self.game.record_stat(p, source_name, "cards_drawn_by_skill", 1)
            self.game.log(f"  [Einelk Skill]: Looked at top 7, added '{chosen.name}' to Hand!")

        self.game.rng.shuffle(p.deck)

    def on_ride(self, p: PlayerState, old_vg: CardInstance, new_vg: CardInstance):
        """G1 Apprentice Mage & G2 Rare Genius Zerith on-ride AUTOs."""
        p.nexloto_searched_this_turn = False

        # G1 Apprentice Mage Zerith: rode upon Future Mage -> SB1 -> up to 3 Magick Set Orders
        if old_vg is not None and old_vg.name == "未来の魔法師 ゼーリス" and new_vg.name == "見習い魔法師 ゼーリス":
            if self.game.pay_sb(p, 1):
                self.game.record_stat(p, new_vg.name, "skill_activations", 1)
                self.game.log("  [Apprentice Mage Zerith]: Paid SB1 -> Deploying Magick Set Orders!")
                hand_draws = 0
                searched_deck = False
                for m_name in _MAGICK_ORDERS:
                    in_hand = sorted([c for c in p.hand if c.name == m_name], key=lambda c: c.uid)
                    if in_hand:
                        card = in_hand[0]
                        p.hand.remove(card)
                        p.order_zone.append(m_name)
                        hand_draws += 1
                        self.game.log(f"    -> Placed '{m_name}' from Hand into Order Zone!")
                    else:
                        searched_deck = True
                        in_deck = sorted([c for c in p.deck if c.name == m_name], key=lambda c: c.uid)
                        if in_deck:
                            card = in_deck[0]
                            p.deck.remove(card)
                            p.order_zone.append(m_name)
                            self.game.log(f"    -> Placed '{m_name}' from Deck into Order Zone!")
                if searched_deck:
                    self.game.rng.shuffle(p.deck)
                if hand_draws > 0:
                    self.game.draw_cards(
                        p, hand_draws, reason="Apprentice Mage (Hand Replenish)", source_card=new_vg.name
                    )

        # G2 Rare Genius Zerith rode upon by G3 Zerith: Drop Raindalt & +1 Order Play
        if (
            old_vg is not None
            and old_vg.name == "稀代の魔法師 ゼーリス"
            and "ゼーリス" in new_vg.name
            and new_vg.base_grade == 3
        ):
            self.game.record_stat(p, old_vg.name, "skill_activations", 1)
            self.game.log("  [Rare Genius Zerith]: Ridden by G3 Zerith -> Put Great Magic to Drop & +1 Order Play!")
            p.order_limit_this_turn = 2
            rain_in_dmg = [
                d for d in p.damage if d["face_up"] and "レインダルト" in d["card"].name
            ]
            if rain_in_dmg and len(p.deck) > 2:
                dmg_entry = rain_in_dmg[0]
                p.damage.remove(dmg_entry)
                p.drop.append(dmg_entry["card"])
                new_dmg_card = p.deck.pop(0)
                p.damage.append({"card": new_dmg_card, "face_up": True})
                self.game.log(
                    f"    -> Put '{dmg_entry['card'].name}' from Damage into Drop & '{new_dmg_card.name}' to Damage!"
                )
                self.game.check_timing()
            else:
                raindalts = sorted(
                    [c for c in p.deck if "レインダルト" in c.name],
                    key=lambda c: (c.name, c.uid),
                )
                if raindalts:
                    c = raindalts[0]
                    p.deck.remove(c)
                    p.drop.append(c)
                    self.game.log(f"    -> Put '{c.name}' from Deck into Drop Zone!")
                self.game.rng.shuffle(p.deck)

    def execute_g3_plus_normal_ride(self, p: PlayerState):
        """CR 6.3.8: Persona Ride from Hand when VG is Grade 3 Zerith Mirazh."""
        if p.vc is None or getattr(p, "ridden_this_turn", False):
            return
        old_vg = p.vc.card
        if old_vg.base_grade < 3 or "ゼーリス “幻創”" not in old_vg.name or len(p.deck) < 5:
            return

        persona_cards = sorted(
            [c for c in p.hand if c.name == old_vg.name],
            key=lambda c: c.uid,
        )
        if not persona_cards:
            return

        ride_card = persona_cards[0]
        p.hand.remove(ride_card)
        p.soul.append(old_vg)
        p.vc = UnitState(card=ride_card, circle="VC", rested=False)
        p.ridden_this_turn = True
        p.persona_ride_active = True
        p.nexloto_searched_this_turn = False
        self.game.record_stat(p, ride_card.name, "ridden_or_stridden", 1)
        self.game.log(
            f"  [{p.name} PERSONA RIDE -> VC]: Rode '{ride_card.name}' over '{old_vg.name}'! "
            f"(Front Row +10000 Power & Draw 1)"
        )
        self.game.draw_cards(p, 1, reason="Persona Ride (CR 6.3.8)", source_card=ride_card.name)

    def _add_deck_search_card(self, p: PlayerState, card: CardInstance, src: str):
        p.deck.remove(card)
        p.hand.append(card)
        p.drawn_set_this_game.add(card.name)
        self.game.record_stat(p, card.name, "total_drawn", 1)
        self.game.record_stat(p, src, "cards_drawn_by_skill", 1)

    def on_place_rc_deck(self, p: PlayerState, unit: UnitState, from_hand: bool):
        """Nexloto (top-5 G3 search on Mirage/Mirazh VG) & Fontaine (CB1 top-X search)."""
        c, g = unit.card, self.game
        key = lambda x: (-x.base_power, -x.base_grade, x.name, x.uid)
        if (
            "ネクスロト" in c.name
            and from_hand
            and not getattr(p, "nexloto_searched_this_turn", False)
            and any(k in n for n in p.vg_names() for k in ("幻影", "Mirage", "Fantôme", "幻創", "Mirazh"))
            and len(p.deck) >= 10
            and len(p.hand) <= 8
        ):
            p.nexloto_searched_this_turn = True
            g.record_stat(p, c.name, "skill_activations", 1)
            if v := [x for x in p.deck[:5] if x.base_grade >= 3 and not x.is_regalis_piece and "法陣" not in x.name]:
                no_p = sum(1 for x in p.hand if "ゼーリス “幻創”" in x.name) == 0
                ch = min(
                    v,
                    key=lambda x: (
                        -(100 if ("ゼーリス “幻創”" in x.name and no_p) else (90 if "レインダルト" in x.name else (85 if "ゼーリス “幻創”" in x.name else 50))),
                        *key(x),
                    ),
                )
                self._add_deck_search_card(p, ch, c.name)
            g.rng.shuffle(p.deck)
        elif "フォンタイン" in c.name and p.vg_has_name("ゼーリス"):
            cnt = sum(1 for u in p.rc.values() if u is not None and _is_mirage(u.card.name)) + (
                1 if p.vc and _is_mirage(p.vc.card.name) else 0
            )
            if cnt >= 1 and p.face_up_damage_count >= 2 and len(p.deck) >= 12 and len(p.hand) <= 8 and g.pay_cb(p, 1, source_card=c.name):
                g.record_stat(p, c.name, "skill_activations", 1)
                if looked := p.deck[: min(cnt, len(p.deck))]:
                    best = min(
                        looked,
                        key=lambda x: (-(10 if x.is_sentinel else (8 if "レインダルト" in x.name else (7 if x.base_grade >= 3 else 4))), *key(x)),
                    )
                    self._add_deck_search_card(p, best, c.name)
                    if rem := sorted([x for x in looked if x != best and (_is_mirage(x.name) or x.is_normal_order)], key=key):
                        p.deck.remove(rem[0])
                        p.drop.append(rem[0])
                g.rng.shuffle(p.deck)
