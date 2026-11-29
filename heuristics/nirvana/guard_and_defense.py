"""Nirvana Bagarvan (266KX6) - Guard Step, Trickstar & Suendi OriginalDress Guard & Preservation."""

from core.models import PlayerState, CardInstance, UnitState

_NIRVANA = "ニルヴァーナ"
_ARS = "アルスヴェルリーナ"
_STRA = "ストラヴェルリーナ"
_TRICKSTAR = "トリクスタ"
_APARAJEA = "アパラジア"

_ALL_SLOTS = ("FL", "FR", "BL", "BC", "BR")


class GuardDefenseMixin:
    """Defensive hooks for Trickstar & Suendi originalDress guard and combo preservation."""

    def _guard_avail_shield(
        self,
        dp: PlayerState,
        ap: PlayerState,
        guard_restrict_g1_plus: bool,
        is_lethal: bool,
    ) -> int:
        total = 0
        if dp.orders_played_this_turn < dp.order_limit_this_turn:
            if not dp.only_persona_shield_order and dp.vg_grade() >= 2:
                if not dp.regalis_piece_used_game and any("Twincast" in c.name or "双つに連なる守護の法陣" in c.name for c in dp.hand):
                    total += 10000
                elif any(k in c.name for c in dp.hand for k in ("Forefront Oriflamme", "蟲の掟", "祭禮", "炎麗剣舞", "I Won What I Wanted!")):
                    total += 15000 + (5000 if ap.persona_ride_active else 0)
            if any(c.name == "Ticket: Persona Shield" for c in dp.hand):
                opp_cr = [cr for cr in ap.crest_zone if cr != "Energy Generator"]
                total += 10000 + (5000 if opp_cr else 0)
        if not getattr(dp, "cannot_intercept_this_turn", False):
            for s, u in dp.rc.items():
                if (
                    u is not None and s in ("FL", "FR")
                    and not getattr(u, "cannot_intercept", False)
                    and self.game.can_unit_intercept(dp, u)
                    and not self.should_preserve_intercept(dp, s, u, 0, is_lethal)
                ):
                    total += self.game.get_card_shield_value(dp, ap, u.card, from_hand=False)
        for c in dp.hand:
            if (
                c.is_unit and not c.is_sentinel
                and not (guard_restrict_g1_plus and c.base_grade >= 1)
                and not self.should_preserve_in_hand_for_guard(dp, c, is_lethal)
            ):
                sh = self.game.get_card_shield_value(dp, ap, c, from_hand=True)
                if sh > 0:
                    total += sh
        return total

    def on_when_vg_attacked_auto(
        self,
        defender_p: PlayerState,
        attacker_p: PlayerState,
        attacker_unit: UnitState,
        atk_power: int,
        cur_def_power: int,
    ) -> int:
        """
        Trickstar & Suendi [AUTO]: When your unit is attacked, may move this card from
        originalDress to (GC) and get [Shield]+5000 (total +10,000 Shield).
        Skips when Elementaria/PG will handle the attack or when the attack still hits anyway.
        """
        if atk_power - cur_def_power + 5000 <= 0:
            return cur_def_power

        atk_crit = self.game.get_unit_crit(attacker_p, attacker_unit)
        atk_drive = self.game.get_unit_drive(attacker_p, attacker_unit)
        cur_dmg = len(defender_p.damage)
        is_lethal = (cur_dmg + atk_crit) >= 6
        if not is_lethal and cur_dmg < 4:
            return cur_def_power

        # Defer to Elementaria Sanctitude (Step C1) if it will unconditionally cover this battle
        elem = [c for c in defender_p.hand if "Elementaria Sanctitude" in c.name or "清浄の盾" in c.name]
        if elem and defender_p.orders_played_this_turn < defender_p.order_limit_this_turn and not defender_p.only_persona_shield_order:
            el = elem[0]
            my_cr = [cr for cr in defender_p.crest_zone if cr != "Energy Generator"]
            opp_cr = [cr for cr in attacker_p.crest_zone if cr != "Energy Generator"]
            has_td = bool(
                attacker_p.vc and (
                    "Triple Drive" in attacker_p.vc.card.card_type
                    or getattr(attacker_p.vc, "_odium_td_used", False)
                    or (attacker_p.vg_has_name(_NIRVANA) and any((uf := attacker_p.rc.get(fs)) is not None and _STRA in uf.card.name and self.game.is_x_overdress_active(uf) for fs in ("FL", "FR")))
                )
            )
            can_el = (len(my_cr) == 0) if "Crest Ver." in el.name else ((defender_p.vg_grade() <= 3) if "Elementaria Sanctitude (PG)" in el.name else True)
            free_el = (len(opp_cr) > 0) if "Crest Ver." in el.name else (has_td if "Elementaria Sanctitude (PG)" in el.name else (has_td or (not my_cr and bool(opp_cr))))
            if can_el and (free_el or len(defender_p.hand) >= 2):
                return cur_def_power

        # Rank slots with most originalDress first so X-overDress units stay active longest
        cand_slots = sorted(
            [
                s for s in _ALL_SLOTS
                if (u := defender_p.rc.get(s)) is not None
                and (od := getattr(u, "original_dress", None))
                and (is_lethal or len(od) >= 2)
                and any(_TRICKSTAR in c.name for c in od)
            ],
            key=lambda s: (-len(defender_p.rc[s].original_dress), 0 if _ARS not in defender_p.rc[s].card.name else 1, s),
        )
        if not cand_slots:
            return cur_def_power

        margin = 10000 if (atk_drive >= 2 and (is_lethal or atk_crit >= 2 or cur_dmg >= 4)) else 0
        # Eligible Trickstars (at most 1 per stack if non-lethal & len==2, else all in slot)
        ts_pool = []
        for s in cand_slots:
            od = defender_p.rc[s].original_dress
            lim = len(od) if is_lethal else max(0, len(od) - 1)
            for ts in sorted([c for c in od if _TRICKSTAR in c.name], key=lambda c: (c.name, c.uid))[:lim]:
                ts_pool.append((s, ts, ts.base_shield + 5000))

        # Determine how many Trickstars could actually be needed (stop at 1-to-pass unless 0 avail hand)
        ts_planned = []
        sim_def = cur_def_power
        for s, ts, sh in ts_pool:
            ts_planned.append((s, ts, sh))
            sim_def += sh
            if sim_def >= atk_power + 5000:
                break
        max_ts_sh = sum(x[2] for x in ts_planned)
        if max_ts_sh == 0:
            return cur_def_power

        guard_restrict_g1 = (
            attacker_unit.circle == "VC" and attacker_p.gb_count >= 2
            and ("Chronojet" in attacker_unit.card.name or "クロノジェット" in attacker_unit.card.name)
        )
        avail_norm = self._guard_avail_shield(defender_p, attacker_p, guard_restrict_g1, is_lethal)

        # Defer to G1 Sentinel PG (Step C2) if Step C2 will STILL activate even after sacrificing Trickstar
        has_pg = (
            any(c.is_sentinel and not c.is_blitz_order for c in defender_p.hand)
            and not guard_restrict_g1
            and not attacker_p.sentinel_restrict_current_battle
        )
        after_def = cur_def_power + max_ts_sh
        after_needed = 0 if (after_def > atk_power + margin or (after_def > atk_power and atk_drive == 0)) else ((atk_power + margin - after_def) // 5000 + 1) * 5000
        if has_pg and after_needed > 0:
            normal_cover = (attacker_unit.circle != "VC" and atk_drive == 0 and after_needed <= 15000 and avail_norm >= after_needed)
            pre_needed = ((atk_power + margin - cur_def_power) // 5000 + 1) * 5000
            if not normal_cover and (is_lethal or after_needed >= 30000 or (atk_crit >= 2 and after_needed >= 20000) or pre_needed >= 30000):
                return cur_def_power

        # Skip sacrificing Trickstar if even hand + intercept + Trickstar cannot block the attack
        min_block = max(0, ((atk_power - cur_def_power) // 5000 + 1) * 5000)
        req_total = min_block if is_lethal else ((atk_power + margin - cur_def_power) // 5000 + 1) * 5000
        if avail_norm + max_ts_sh < req_total:
            return cur_def_power

        for s, ts, sh in ts_planned:
            u = defender_p.rc.get(s)
            if u is None or ts not in u.original_dress:
                continue
            u.original_dress.remove(ts)
            if not u.original_dress:
                u.is_x_overdress = False
            defender_p.gc.append(ts)
            if defender_p.vc is not None:
                defender_p.vc.power_battle += sh
            cur_def_power += sh
            self.game.record_stat(defender_p, ts.name, "guarded_with", 1)
            self.game.record_stat(defender_p, ts.name, "total_shield_value", sh)
            self.game.record_stat(defender_p, ts.name, "skill_activations", 1)
            self.game.log(
                f"  🛡️ [Trickstar & Suendi originalDress Guard]: Moved from {s} to (GC) (+{sh} Shield)!"
            )
            if cur_def_power >= atk_power + 5000:
                break
        return cur_def_power

    def should_preserve_intercept(
        self,
        defender_p: PlayerState,
        slot: str,
        unit: UnitState,
        sh: int,
        is_lethal: bool,
    ) -> bool:
        if is_lethal:
            return False
        if self.game.is_x_overdress_active(unit):
            return True
        if _APARAJEA in unit.card.name and len(defender_p.damage) < 4:
            return True
        return False

    def should_preserve_in_hand_for_guard(
        self,
        defender_p: PlayerState,
        card: CardInstance,
        is_lethal: bool,
    ) -> bool:
        if is_lethal:
            return False
        nm = card.name
        if _NIRVANA in nm or _ARS in nm or _STRA in nm:
            return True
        if _TRICKSTAR in nm and sum(1 for c in defender_p.hand if _TRICKSTAR in c.name) <= 1:
            return True
        return False
