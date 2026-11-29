"""Liael=Draconis: Guard Step, Amorta Pseudo-PG & Hand/Intercept Preservation Mixin."""

from typing import List
from core.models import CardInstance, PlayerState, UnitState

_DRACONIS = ("ドラコニス", "Draconis")
_AMORTA = ("アモルタ", "Amorta")
_GAB = ("ガブエリウス", "Gabwelius")
_KIKIL = ("キキィル",)
_URTE = ("ウルト", "Urte")
_INVIG = ("インヴィガレイト", "Invigorate")


def _guard_has(name: str, keys) -> bool:
    return any(k in name for k in keys)


class GuardDefenseMixin:
    """Implements Liael=Amorta [AUTO](GC) Pseudo-PG and smart card/intercept preservation."""

    def try_deck_special_perfect_guard(
        self,
        defender_p: PlayerState,
        attacker_p: PlayerState,
        attacker_unit: UnitState,
        needed_shield: int,
        is_lethal: bool,
    ) -> bool:
        """Liael=Amorta [AUTO](GC): Discard 1 & return 2 from Bind to deck bottom -> Fated One VG cannot be hit."""
        if defender_p.vc is None:
            return False
        vg_name = defender_p.vc.card.name
        if not ("運命者" in vg_name or "Fated One" in vg_name):
            return False
        if len(defender_p.bind) < 2:
            return False

        amortas = sorted(
            [c for c in defender_p.hand if _guard_has(c.name, _AMORTA)],
            key=lambda c: (c.name, c.uid),
        )
        if not amortas or len(defender_p.hand) < 2:
            return False

        atk_crit = self.game.get_unit_crit(attacker_p, attacker_unit)
        atk_drive = self.game.get_unit_drive(attacker_p, attacker_unit)
        high_drive_threat = (
            atk_drive >= 3 and len(defender_p.damage) >= 4 and needed_shield >= 20000
        )
        if not (is_lethal or needed_shield >= 30000 or (atk_crit >= 2 and needed_shield >= 20000) or high_drive_threat):
            return False

        amorta = amortas[0]
        defender_p.hand.remove(amorta)
        disc = self.choose_discard_card(defender_p, for_stride=False, is_guard_step=True)
        if disc is None:
            defender_p.hand.append(amorta)
            return False

        # Choose 2 cards from Bind Zone to return to bottom of deck (keep sole Gabwelius/Kikil if possible!)
        name_counts = {}
        for b in defender_p.bind:
            name_counts[b.name] = name_counts.get(b.name, 0) + 1

        def bind_return_rank(c: CardInstance):
            is_key = _guard_has(c.name, _GAB) or _guard_has(c.name, _KIKIL)
            # Prefer returning duplicate key cards (recycles deck!) or non-key cards first
            if is_key and name_counts.get(c.name, 0) >= 2:
                pri = 0
            elif not is_key:
                pri = 1
            else:
                pri = 2
            return (pri, c.base_grade, c.name, c.uid)

        chosen_returns: List[CardInstance] = []
        for _ in range(2):
            rem = sorted(defender_p.bind, key=bind_return_rank)
            pick = rem[0]
            defender_p.bind.remove(pick)
            name_counts[pick.name] = max(0, name_counts.get(pick.name, 1) - 1)
            self.game.move_card_to_deck_bottom(defender_p, pick)
            chosen_returns.append(pick)

        defender_p.gc.append(amorta)
        self.game.discard_from_hand(defender_p, disc, reason="Liael=Amorta Pseudo-PG Cost")
        self.game.record_stat(defender_p, amorta.name, "guarded_with", 1)
        self.game.record_stat(defender_p, amorta.name, "skill_activations", 1)
        self.game.record_stat(attacker_p, attacker_unit.card.name, "pg_forced", 1)
        self.game.log(
            f"  🛡️⏳ [{defender_p.name} Amorta Pseudo-PG]: Discarded '{disc.name}' & returned "
            f"{[c.name for c in chosen_returns]} from Bind -> '{vg_name}' cannot be hit!"
        )
        return True

    def should_preserve_in_hand_for_guard(
        self, defender_p: PlayerState, card: CardInstance, is_lethal: bool
    ) -> bool:
        if is_lethal:
            return False

        nm = card.name
        if _guard_has(nm, _DRACONIS):
            if sum(1 for c in defender_p.hand if _guard_has(c.name, _DRACONIS)) <= 1:
                return True
        if _guard_has(nm, _AMORTA) and len(defender_p.bind) >= 2:
            if sum(1 for c in defender_p.hand if _guard_has(c.name, _AMORTA)) <= 1:
                return True
        if _guard_has(nm, _INVIG):
            opp = self.game.opponent_of(defender_p)
            if opp is not None and opp.battles_this_turn < 2 and not opp.vg_restood_this_battle_phase:
                return True
        return False

    def should_preserve_intercept(
        self, defender_p: PlayerState, slot: str, unit: UnitState, sh: int, is_lethal: bool
    ) -> bool:
        if is_lethal or len(defender_p.damage) >= 4:
            return False

        opp = self.game.opponent_of(defender_p)
        opp_vg = opp.vc.card.name if (opp is not None and opp.vc is not None) else ""
        if any(k in opp_vg for k in ("Varga", "ヴァルガ", "Overlord", "オーバーロード", "バヴサーガラ")):
            return False

        if len(defender_p.damage) <= 2 and (
            _guard_has(unit.card.name, _URTE) or _guard_has(unit.card.name, _KIKIL)
        ):
            return True
        return False
