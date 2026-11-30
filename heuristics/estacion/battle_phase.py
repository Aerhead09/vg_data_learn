"""Estacion "Kachidoki": Battle Phase, Stance, Multi-Attack & EOB Mixin."""

from typing import Optional
from core.models import CardInstance, PlayerState, UnitState

MAX_ATTACKS_PER_TURN = 6
_FRONT_SLOTS = ("FL", "FR")
_BACK_SLOTS = ("BL", "BC", "BR")
_ALL_SLOTS = ("FL", "FR", "BL", "BC", "BR")

_EST, _KACHI, _BLAST = "エスタシオン", "華馳弩樹", "舞羅主疾"
_LUV, _IGN, _GRA = "ルヴァルグロス", "イグナシオ", "グラノリンド"
_FOR, _ALA, _PAN = "フォルリーバス", "アラナ", "パンセ"


def _is_blast_unit(c: CardInstance) -> bool:
    return c.is_unit and not c.is_sentinel and (_LUV in c.name or _IGN in c.name or _GRA in c.name)


def _blast_call_key(c: CardInstance):
    pr = 10 if _LUV in c.name else (8 if _IGN in c.name else 5)
    return (-pr, -c.base_power, -c.base_grade, c.name, c.uid)


class BattlePhaseMixin:
    """Handles Kachidoki stance selection, multi-attack sequencing, VC Blast call, and EOB triggers."""

    def _battle_has_blast_token(self, p: PlayerState) -> bool:
        return any(p.rc.get(s) is not None and _BLAST in p.rc[s].card.name for s in _ALL_SLOTS)

    def _battle_has_blast_target(self, p: PlayerState) -> bool:
        return any(_is_blast_unit(c) for c in p.drop) or any(_is_blast_unit(c) for c in p.deck)

    def determine_battle_stance(self, p: PlayerState):
        """Declares Offense Mode (+5k front row own turn) or Defense Mode (+5k front row opp turn)."""
        if p.vc is None or _KACHI not in p.vc.card.name:
            p.estacion_mode = None
            return

        opp = self.game.opponent_of(p)
        opp_dmg, my_dmg = len(opp.damage), len(p.damage)
        stride_threat = (
            opp.vg_grade() >= 4
            or getattr(opp, "stridden_this_turn", False)
            or bool(getattr(opp, "hearts", []))
            or getattr(opp, "g_zone_face_up_count", 0) >= 1
        )
        if opp_dmg >= 5:
            p.estacion_mode = "offense"
        elif my_dmg >= 3 or stride_threat:
            p.estacion_mode = "defense"
        else:
            p.estacion_mode = "offense"
        self.game.log(f"  [Kachidoki Stance]: Declared {p.estacion_mode.upper()} Mode!")
        self.game.record_stat(p, p.vc.card.name, "skill_activations", 1)

    def pick_next_attacker_slot(self, p: PlayerState) -> Optional[str]:
        """Attack sequence: FL (when VC will multi-call) -> VC -> FR -> remaining standing FL."""
        if getattr(p, "battles_this_turn", 0) >= MAX_ATTACKS_PER_TURN:
            return None

        if not getattr(p, "est_stance_set", False):
            self.determine_battle_stance(p)
            p.est_stance_set = True

        def _standing(u: Optional[UnitState]) -> Optional[UnitState]:
            return u if (u is not None and not u.rested and not getattr(u, "cannot_attack", False)) else None

        fl_u, fr_u, vc_u = _standing(p.rc.get("FL")), _standing(p.rc.get("FR")), _standing(p.vc)
        can_vc_call = (
            vc_u is not None and p.vg_grade() >= 3 and p.vg_has_name(_EST)
            and getattr(p, "plant_gauge_count", 0) >= 2
            and self._battle_has_blast_token(p) and self._battle_has_blast_target(p)
        )
        if fl_u is not None and can_vc_call:
            return "FL"
        if vc_u is not None:
            return "VC"
        if fr_u is not None:
            return "FR"
        return "FL" if fl_u is not None else None

    def get_boost_override(
        self, p: PlayerState, slot: str, attacker_unit: UnitState, back_cand: UnitState
    ) -> Optional[bool]:
        """Save BL booster for the 4th attack when VC will superior-call a new attacker to FL."""
        if (
            slot == "FL" and p.vc is not None and not p.vc.rested
            and getattr(p, "plant_gauge_count", 0) >= 2
            and self._battle_has_blast_token(p) and self._battle_has_blast_target(p)
        ):
            return False
        return None

    def on_attack_deck(
        self, p: PlayerState, opp: PlayerState, attacker: UnitState, booster: Optional[UnitState] = None
    ):
        """Resolves Estacion VC 2-gauge Blast call, Luvalgros +5k, and Pensee +5k/+10k."""
        g, c = self.game, attacker.card

        if (
            attacker.circle == "VC" and p.vg_grade() >= 3 and p.vg_has_name(_EST)
            and getattr(p, "plant_gauge_count", 0) >= 2 and self._battle_has_blast_token(p)
            and not (_KACHI in c.name and not getattr(p, "est_copied", False))
        ):
            b_drop = sorted([x for x in p.drop if _is_blast_unit(x)], key=_blast_call_key)
            b_deck = sorted([x for x in p.deck if _is_blast_unit(x)], key=_blast_call_key)
            slot = next(
                (s for s in _FRONT_SLOTS if p.rc.get(s) is None or p.rc[s].rested),
                next((s for s in _BACK_SLOTS if p.rc.get(s) is None), None),
            )
            if (b_drop or b_deck) and slot is not None:
                p.plant_gauge_count -= 2
                g.record_stat(p, c.name, "skill_activations", 1)
                if b_drop:
                    ch = b_drop[0]
                    p.drop.remove(ch)
                else:
                    ch = b_deck[0]
                    p.deck.remove(ch)
                    g.rng.shuffle(p.deck)
                new_u = g.place_unit_on_rc(p, ch, slot, called_by_ability=True, source_card=c.name)
                g.log(f"  [Estacion VC AUTO]: Gauge -2 -> Called '{ch.name}' to {slot}!")
                if hasattr(self, "on_place_rc_deck"):
                    self.on_place_rc_deck(p, new_u, from_hand=False)

        if _LUV in c.name and attacker.circle != "VC" and p.vg_grade() >= 3 and p.vg_has_name(_EST):
            attacker.power_battle += 5000
            g.record_stat(p, c.name, "skill_activations", 1)

        if _PAN in c.name and attacker.circle != "VC" and opp.vg_grade() >= 3:
            attacker.power_battle += 10000 if len(p.drop) >= 10 else 5000
            g.record_stat(p, c.name, "skill_activations", 1)

    def on_end_of_battle_deck(
        self, p: PlayerState, attacker: UnitState, booster: Optional[UnitState], back_slot: str
    ):
        """Resolves simultaneous Forlibas + Luvalgros EOB triggers and Alana Soul-to-20k boost."""
        g, slot = self.game, attacker.circle
        is_est_g3 = p.vg_grade() >= 3 and p.vg_has_name(_EST)
        forlibas_active = (
            booster is not None and _FOR in booster.card.name and is_est_g3
            and slot in _FRONT_SLOTS and p.rc.get(slot) == attacker and p.rc.get(back_slot) == booster
            and (_LUV in attacker.card.name or "プラント" in attacker.card.name)
        )

        if forlibas_active:
            p.rc[slot] = None
            if "Token" not in attacker.card.card_type:
                p.drop.append(attacker.card)
            p.rc[back_slot] = None
            if "Token" not in booster.card.card_type:
                p.drop.append(booster.card)
            g.record_stat(p, booster.card.name, "skill_activations", 1)
            kachi_conv = (
                p.vc is not None and _KACHI in p.vc.card.name
                and getattr(p, "est_kachi_used", False)
            )
            if (kachi_conv or (p.vc is not None and p.vc.card.name == _EST)) and self._battle_has_blast_token(p) and hasattr(self, "_main_gauge"):
                self._main_gauge(p, 1)
            elif hasattr(p, "_make_card_fn"):
                open_b = [s for s in _BACK_SLOTS if p.rc.get(s) is None]
                if open_b:
                    g.place_unit_on_rc(p, p._make_card_fn("プラント・トークン"), open_b[0], called_by_ability=True, source_card=booster.card.name)

            if _LUV in attacker.card.name:
                g.record_stat(p, attacker.card.name, "skill_activations", 1)
                g.draw_cards(p, 1, reason="Luvalgros End of Battle", source_card=attacker.card.name)

        elif _LUV in attacker.card.name and slot in _FRONT_SLOTS and is_est_g3 and p.rc.get(slot) == attacker:
            p.rc[slot] = None
            p.drop.append(attacker.card)
            g.record_stat(p, attacker.card.name, "skill_activations", 1)
            g.draw_cards(p, 1, reason="Luvalgros End of Battle", source_card=attacker.card.name)

        if booster is not None and _ALA in booster.card.name and p.rc.get(back_slot) == booster:
            p.rc[back_slot] = None
            p.soul.append(booster.card)
            standing = [p.rc[s] for s in _FRONT_SLOTS if p.rc.get(s) is not None and not p.rc[s].rested]
            tgt = standing[0] if standing else (p.rc.get("FL") or p.rc.get("FR") or p.vc)
            if tgt is not None:
                tgt.power_turn += 20000
                g.record_stat(p, booster.card.name, "skill_activations", 1)
                g.log(f"  [Alana Boost AUTO]: Soul -> +20,000 Power to {tgt.circle}!")
