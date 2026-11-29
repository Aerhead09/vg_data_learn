"""Bavsargra Aksayya (1B1KJY + New Trickmoon) - Rideline & Persona Ride."""

from core.models import PlayerState, CardInstance, UnitState
from heuristics.bavsargra.mulligan_and_discard import (
    _BAV, _HALI, _NAMO, _ARHI, _DYAAVA, _BOW, _SUR,
    _is_arms, _srt,
)


class RideStrideMixin:
    """Namorkahr Anui & Halibadra Balat rideline AUTOs and Aksayya Persona Ride."""

    def on_ride(self, p: PlayerState, old_vg: CardInstance, new_vg: CardInstance):
        g = self.game
        # G1 Namorkahr Anui [AUTO]: Rode from Arhinsa Svr -> SB1 & reveal Aksayya from Ride Deck
        if _NAMO in new_vg.name and _ARHI in old_vg.name:
            has_bav_rd = any(_BAV in c.name and c.base_grade >= 3 for c in p.ride_deck)
            if has_bav_rd and len(p.soul) >= 1 and g.pay_sb(p, 1):
                g.record_stat(p, new_vg.name, "skill_activations", 1)
                targets = (_DYAAVA, _BOW) if p.going_second else (
                    (_DYAAVA,) if not any(_DYAAVA in c.name for c in p.hand) else (_BOW,)
                )
                searched = []
                for pat in targets:
                    hits = _srt([c for c in p.deck if pat in c.name])
                    if hits:
                        chosen = hits[0]
                        p.deck.remove(chosen)
                        p.hand.append(chosen)
                        searched.append(chosen.name)
                if not searched and not p.going_second:
                    # Fallback to the other Arms if first choice was not in deck
                    fallback_pat = _BOW if targets[0] == _DYAAVA else _DYAAVA
                    hits = _srt([c for c in p.deck if fallback_pat in c.name])
                    if hits:
                        chosen = hits[0]
                        p.deck.remove(chosen)
                        p.hand.append(chosen)
                        searched.append(chosen.name)
                g.rng.shuffle(p.deck)
                g.log(f"  🔥 [Namorkahr Anui On-Ride]: SB1 -> Added {searched} to hand!")
            return

        # G2 Halibadra Balat [AUTO]: Rode upon by Bavsargra Aksayya -> CB1, mill 2 different Arms, arm 1 from Drop
        if _BAV in new_vg.name and _HALI in old_vg.name:
            if g.can_pay_cb(p, 1) and g.pay_cb(p, 1, source_card=old_vg.name):
                g.record_stat(p, old_vg.name, "skill_activations", 1)
                prio = (_DYAAVA, _BOW, _SUR)
                milled = []
                seen_names = set()
                for pat in prio:
                    if len(milled) >= 2:
                        break
                    hits = _srt([c for c in p.deck if pat in c.name and c.name not in seen_names])
                    if hits:
                        c_arm = hits[0]
                        p.deck.remove(c_arm)
                        p.drop.append(c_arm)
                        seen_names.add(c_arm.name)
                        milled.append(c_arm.name)
                g.rng.shuffle(p.deck)
                g.log(f"  🔥 [Halibadra Balat On-Ride]: CB1 -> Discarded Arms {milled} from deck!")

                # Arm up to 1 Arms card from Drop (prefer Bowdhanath for draw+defense, else Dyaava)
                drop_arms = _srt(
                    [c for c in p.drop if _is_arms(c)],
                    lambda c: 0 if _BOW in c.name else (1 if _DYAAVA in c.name else 2),
                )
                if drop_arms:
                    chosen_arm = drop_arms[0]
                    p.drop.remove(chosen_arm)
                    self._main_arm_card(p, chosen_arm, source_card=old_vg.name)

    def execute_g3_plus_normal_ride(self, p: PlayerState):
        """Persona Ride: Ride Bavsargra Aksayya from hand over G3 Bavsargra Aksayya."""
        if p.vc is None or p.vc.card.base_grade < 3 or _BAV not in p.vc.card.name:
            return
        pr_cands = _srt([c for c in p.hand if _BAV in c.name and c.base_grade >= 3])
        if not pr_cands:
            return
        pr = pr_cands[0]
        old_vg = p.vc.card
        p.hand.remove(pr)
        p.soul.append(old_vg)
        p.vc = UnitState(card=pr, circle="VC", rested=False)
        p.persona_ride_active = True
        p.ridden_this_turn = True
        self.game.record_stat(p, pr.name, "ridden_or_stridden", 1)
        self.game.draw_cards(p, 1, reason="Persona Ride", source_card=pr.name)
        self.game.log(f"  ✨ [{p.name} PERSONA RIDE!]: Rode '{pr.name}' (Armed cards remain equipped: {p.armed_count})")
