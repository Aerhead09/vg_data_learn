"""Zerith Mirazh: Battle Phase Sequencing, On-Attack & Restand Mixin."""

from typing import Optional
from core.models import PlayerState, UnitState

MAX_ATTACKS_PER_TURN = 6
_ALL_SLOTS = ("FL", "FR", "BL", "BC", "BR")


def _is_mirage(name: str) -> bool:
    return ("幻影" in name or "Mirage" in name or "Fantôme" in name) and not (
        "幻創" in name or "Mirazh" in name
    )


class BattlePhaseMixin:
    """Handles 5-attack restand sequencing, booster conservation, Fontaine AUTO & Zerith restand."""

    def pick_next_attacker_slot(self, p: PlayerState) -> Optional[str]:
        """Attack order: restandable FL/FR first -> VC -> remaining FL/FR."""
        if getattr(p, "battles_this_turn", 0) >= MAX_ATTACKS_PER_TURN:
            return None

        def _standing(u: Optional[UnitState]) -> Optional[UnitState]:
            return u if (u is not None and not u.rested and not getattr(u, "cannot_attack", False)) else None

        can_restand = p.vg_has_name("ゼーリス “幻創”") and p.face_up_damage_count >= 1
        if _standing(p.vc) is not None and can_restand:
            for s in ("FL", "FR"):
                u = _standing(p.rc.get(s))
                if u is not None and s in p.crimson_moon_markers and u.card.base_grade == 3 and _is_mirage(u.card.name):
                    return s
            for s in ("FL", "FR"):
                if _standing(p.rc.get(s)) is not None:
                    return s
            return "VC"

        if _standing(p.vc) is not None:
            return "VC"

        for s in ("FL", "FR"):
            if _standing(p.rc.get(s)) is not None:
                return s

        return None

    def should_boost_attack(
        self, p: PlayerState, slot: str, attacker_u: UnitState, booster_u: UnitState
    ) -> bool:
        if booster_u.rested:
            return False
        if slot == "VC":
            return True
        if (
            slot in p.crimson_moon_markers
            and attacker_u.card.base_grade == 3
            and _is_mirage(attacker_u.card.name)
            and p.vc is not None
            and not p.vc.rested
            and p.vg_has_name("ゼーリス “幻創”")
            and p.face_up_damage_count >= 1
        ):
            b_slot = "BL" if slot == "FL" else "BR"
            if (
                b_slot in p.crimson_moon_markers
                and booster_u.card.base_grade == 3
                and _is_mirage(booster_u.card.name)
            ):
                return True
            return False
        return True

    def on_attack_deck(
        self, p: PlayerState, opp: PlayerState, attacker: UnitState, booster: Optional[UnitState] = None
    ):
        """Fontaine [AUTO](Front RC): When G3+ Mirage attacks with G3+ Zerith VG, +5000 Power."""
        if (
            p.vg_grade() >= 3
            and p.vg_has_name("ゼーリス")
            and attacker.card.base_grade >= 3
            and _is_mirage(attacker.card.name)
        ):
            for s in ("FL", "FR"):
                u = p.rc.get(s)
                if u is not None and "フォンタイン" in u.card.name:
                    u.power_turn += 5000
                    self.game.record_stat(p, u.card.name, "skill_activations", 1)
                    self.game.log(f"  [Fontaine AUTO]: G3 Mirage attacked -> {s} gets +5000 Power!")

    def on_end_of_battle_deck(
        self, p: PlayerState, attacker: UnitState, booster: Optional[UnitState], back_slot: str
    ):
        """Zerith Mirazh [AUTO](VC): CB1 -> Stand all G3 Mirage (not Mirazh) on Crimson Moon markers."""
        if attacker.circle != "VC" or not p.vg_has_name("ゼーリス “幻創”"):
            return

        eligible = []
        for circle in _ALL_SLOTS:
            if circle not in p.crimson_moon_markers:
                continue
            unit = p.rc.get(circle)
            if (
                unit is not None
                and unit.rested
                and not getattr(unit, "cannot_stand", False)
                and unit.card.base_grade == 3
                and _is_mirage(unit.card.name)
            ):
                eligible.append(unit)

        if eligible and self.game.pay_cb(p, 1, source_card=attacker.card.name):
            self.game.record_stat(p, attacker.card.name, "skill_activations", 1)
            self.game.log(
                "  [Zerith 'Mirazh' AUTO (End of Battle)]: Paid CB1 -> Restanding G3 Mirage units on markers!"
            )
            for unit in eligible:
                unit.rested = False
                self.game.log(f"    -> [Restood]: {unit.circle} ({unit.card.name})")
