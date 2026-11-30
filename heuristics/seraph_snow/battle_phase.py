"""Seraph Snow: Battle Phase Sequencing, On-Attack & End-of-Battle Mixin."""

from typing import Optional
from core.models import PlayerState, UnitState

MAX_ATTACKS_PER_TURN = 6


class BattlePhaseMixin:
    """Handles attack ordering, Prison CONT/AUTO combat buffs, and Clearlight EOB soul move."""

    MAX_ATTACKS_PER_TURN = MAX_ATTACKS_PER_TURN

    def should_attack_vc_first(self, p: PlayerState) -> bool:
        """Attack with VC before non-Clearlight FR when FL has no standing attacker."""
        fl, fr = p.rc.get("FL"), p.rc.get("FR")
        if fl is not None and not fl.rested and not getattr(fl, "cannot_attack", False):
            return False
        if fr is not None and not fr.rested and not getattr(fr, "cannot_attack", False):
            if "セラス・クリアライト" in fr.card.name or "Seraph Clearlight" in fr.card.name:
                return False
        return True

    def get_attack_slot_priority(self, p: PlayerState, slot: str, unit: UnitState) -> Optional[float]:
        """Priority: Clearlight on RC -> FL (if VC standing) -> FR (after VC)."""
        if "セラス・クリアライト" in unit.card.name or "Seraph Clearlight" in unit.card.name:
            return 100.0 if slot == "FL" else 90.0
        vc_standing = p.vc is not None and not p.vc.rested and not getattr(p.vc, "cannot_attack", False)
        if vc_standing:
            return 10.0 if slot == "FL" else 0.0
        return 10.0 if slot == "FR" else 0.0

    def on_attack_deck(
        self, p: PlayerState, opp: PlayerState, attacker: UnitState, booster: Optional[UnitState] = None
    ):
        """Resolves Purelight/Clearlight VC CONT, Clearlight/Exordia AUTO, and RC/Booster CONT."""
        c = attacker.card
        prison_count = len(getattr(p, "prison_cards", []))

        # 1. VC Continuous Front Row buffs (Purelight +5k per 2 & Crit+1 at 10+; Clearlight +5k per 3)
        if p.vc is not None and attacker.circle in ("VC", "FL", "FR"):
            vc_name = p.vc.card.name
            if "ピュアライト" in vc_name or "Purelight" in vc_name:
                attacker.power_battle += (prison_count // 2) * 5000
                if prison_count >= 10:
                    attacker.crit_battle += 1
            elif "セラス・クリアライト" in vc_name or "Seraph Clearlight" in vc_name:
                attacker.power_battle += (prison_count // 3) * 5000

        # 2. G3 Seraph Clearlight [AUTO](VC/RC)
        if ("セラス・クリアライト" in c.name or "Seraph Clearlight" in c.name) and prison_count >= 3:
            attacker.power_battle += 10000
            attacker.drive_turn += 1
            attacker.clearlight_auto_triggered_battle = True
            self.game.record_stat(p, c.name, "skill_activations", 1)
            self.game.log(
                f"  [AUTO] '{c.name}' on {attacker.circle} attacks ({prison_count} in Prison) -> +10000 Power & Drive +1!"
            )

        # 3. RC Continuous buffs (must be on RC, not VC)
        if attacker.circle != "VC":
            if ("フロウレス・ライラ" in c.name or "Flawless Laila" in c.name) and p.vg_grade() >= 3 and prison_count >= 3:
                attacker.power_battle += 5000
            elif ("コーナー・シトラス" in c.name or "Corner Citrus" in c.name) and prison_count >= 3:
                attacker.power_battle += 5000
            elif ("テイザー・ラージュ" in c.name or "Taser Lage" in c.name) and prison_count >= 3:
                attacker.power_battle += 5000
            elif ("リサット・ピーチ" in c.name or "Risatt Peach" in c.name) and prison_count >= 2:
                attacker.power_battle += 5000

        # 4. Booster Continuous buffs on RC (Lifful Royer & Blitz Staff Muna)
        if booster is not None:
            b_name = booster.card.name
            if ("リーフル・ロイヤー" in b_name or "Lifful Royer" in b_name) and prison_count >= 2:
                booster.power_battle += 5000
            elif ("ミューナ" in b_name or "Muna" in b_name) and (p.order_area or p.order_zone):
                booster.power_battle += 5000

        # 5. G2 Veilmail Exordia [AUTO](RC)
        if attacker.circle != "VC" and ("ヴェイルメール" in c.name or "Exordia" in c.name):
            if opp is not None and opp.vg_grade() >= 3:
                attacker.power_battle += 5000
                if p.order_area and not getattr(p, "exordia_rest_order_used_turn", False):
                    p.exordia_rest_order_used_turn = True
                    attacker.power_battle += 5000
                    self.game.record_stat(p, c.name, "skill_activations", 1)
                self.game.log(f"  [AUTO] '{c.name}' attacks vs G3+ VG!")

    def on_end_of_battle_deck(
        self, p: PlayerState, attacker: UnitState, booster: Optional[UnitState], back_slot: str
    ):
        """Moves Clearlight from RC to Soul ONLY if its 3+ Prison AUTO triggered this battle."""
        c = attacker.card
        if (
            ("セラス・クリアライト" in c.name or "Seraph Clearlight" in c.name)
            and attacker.circle in ("FL", "FR")
            and getattr(attacker, "clearlight_auto_triggered_battle", False)
        ):
            slot = attacker.circle
            if p.rc.get(slot) == attacker:
                p.rc[slot] = None
                p.soul.append(c)
                self.game.record_stat(p, c.name, "skill_activations", 1)
                self.game.log(f"  [AUTO] '{c.name}' on {slot} moved to Soul at end of battle!")
