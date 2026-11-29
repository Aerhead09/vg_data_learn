"""Nirvana Bagarvan (266KX6) - Mulligan, Discard Scoring & On-Discard AUTOs."""

from typing import List, Optional, Tuple
from core.models import PlayerState, CardInstance

_NIRV = "ニルヴァーナ"
_ARS = "アルスヴェルリーナ"
_STRA = "ストラヴェルリーナ"
_BAUR = "バウルヴェルリーナ"
_GARNA = "ガルナヴェルリーナ"
_MIR = "ミラズヴェルリーナ"
_APA = "アパラジア"
_ARG = "アルグネアス"
_CINDI = "シンディ"
_BLESS = "ブレシア"
_TS = "トリクスタ"

_XOD_K = (_ARS, _STRA, _BAUR, _GARNA, _MIR)
_TAL_K = (_ARS, _STRA, _BAUR, _GARNA, _MIR, _TS)
_VAI = "ヴェルリーナ"
_FR, _BK, _ALL = ("FL", "FR"), ("BL", "BC", "BR"), ("FL", "FR", "BL", "BC", "BR")


def _is_xod(c: CardInstance) -> bool:
    return any(k in c.name for k in _XOD_K)


def _is_tal(c: CardInstance) -> bool:
    return any(k in c.name for k in _TAL_K)


def _is_pd(c: CardInstance) -> bool:
    return _APA in c.name or _ARG in c.name


def _srt(cards: List[CardInstance], fn) -> List[CardInstance]:
    return sorted(cards, key=lambda c: (fn(c), c.name, c.uid))


def _xrk(c: CardInstance) -> int:
    return next((i for i, k in enumerate((_STRA, _ARS, _MIR, _BAUR, _GARNA)) if k in c.name), 9)


def _pds(zone: List[CardInstance], arg_first: bool = False) -> List[CardInstance]:
    return _srt([c for c in zone if _is_pd(c) and not c.is_sentinel], lambda c: (0 if _ARG in c.name else 1) if arg_first else (0 if _APA in c.name else 1))


class MulliganDiscardMixin:
    """Mulligan keeps, discard priority scoring (HIGHER = discard first), and on-discard AUTOs."""

    def select_mulligan_keeps(self, p: PlayerState) -> Tuple[List[CardInstance], List[CardInstance]]:
        keep: List[CardInstance] = []
        put_back: List[CardInstance] = []
        cnt = {}
        limits = [
            (_ARS, 2), (_BLESS, 1), (_APA, 1), (_CINDI, 1),
            (_NIRV, 1), (_STRA, 1), (_ARG, 1),
        ]
        for c in p.hand:
            if c.is_trigger or c.is_order:
                put_back.append(c)
            elif c.is_sentinel and cnt.get("pg", 0) < 1:
                keep.append(c)
                cnt["pg"] = 1
            else:
                matched = False
                for key, lim in limits:
                    if key in c.name and cnt.get(key, 0) < lim:
                        keep.append(c)
                        cnt[key] = cnt.get(key, 0) + 1
                        matched = True
                        break
                if not matched:
                    put_back.append(c)
        return keep, put_back

    def deck_specific_discard_score(
        self, p: PlayerState, c: CardInstance, for_stride: bool = False, is_guard_step: bool = False
    ) -> Optional[int]:
        """Follows BaseDeckPolicy convention: HIGHER score = discarded FIRST; negative = protected."""
        if c.is_pseudo_ticket or "Persona Shield" in c.name:
            return -9999
        if c.is_sentinel or "Elementaria" in c.name or "清浄の盾" in c.name:
            return -95
        if "OverTrigger" in c.card_type or "ヴァルナート" in c.name or c.base_shield == 50000:
            return -90
        nm = c.name
        is_own_turn = (self.game.turn_player_key == p.key) and not is_guard_step
        if is_own_turn:
            if _ARS in nm:
                ars_cnt = sum(1 for x in p.hand if _ARS in x.name)
                other_xod = any(_is_xod(x) and _ARS not in x.name for x in p.hand)
                return 98 if (ars_cnt >= 2 or p.vg_grade() <= 1 or other_xod) else 35
            if _BLESS in nm and p.energy >= 3:
                return 96
            if "守護の法陣" in nm or "Twincast" in nm:
                return 92 if not p.regalis_piece_used_game else 60
            if _CINDI in nm and not any(u is not None and _CINDI in u.card.name for u in p.rc.values()):
                return 90
            if _ARG in nm and p.vg_grade() >= 3 and p.vg_has_name(_NIRV) and p.energy >= 3:
                if any(_is_xod(d) for d in p.drop):
                    return 88
            if _TS in nm:
                return 82 if not any(_TS in d.name for d in p.drop) else 45
            if _APA in nm:
                return 72 if sum(1 for x in p.hand if _APA in x.name) >= 2 else 35
            if _NIRV in nm:
                return -80  # Protect Persona Ride Nirvana!
            if _STRA in nm or _MIR in nm or _BAUR in nm or _GARNA in nm:
                cnt_same = sum(1 for x in p.hand if x.name == nm)
                return 68 if cnt_same >= 2 else 12
            if c.is_trigger:
                return 25 if "Heal" in c.card_type or "Front" in c.card_type else 36
            return 50
        # Guard step / opponent turn discard (PG cost)
        if _NIRV in nm:
            return -70
        if _ARS in nm or _STRA in nm:
            return -30
        if c.is_trigger and c.base_shield >= 15000:
            return -20
        return 60 if any(k in nm for k in (_CINDI, _BLESS, _ARG)) else 25

    def _mulligan_pick_discard(self, p: PlayerState) -> Optional[CardInstance]:
        cands = [c for c in p.hand if not c.is_pseudo_ticket and "Persona Shield" not in c.name]
        if not cands:
            return None
        cands.sort(key=lambda c: (-(self.deck_specific_discard_score(p, c, False, False) or 0), c.base_shield, c.name, c.uid))
        return cands[0]

    def _mulligan_on_discard_triggers(self, p: PlayerState, disc: CardInstance) -> None:
        if disc is None:
            return
        nm = disc.name
        if _ARS in nm and disc in p.drop:
            p.drop.remove(disc)
            p.soul.append(disc)
            self.game.record_stat(p, nm, "skill_activations", 1)
            need_ts = not any(_TS in d.name for d in p.drop)
            tals = [c for c in p.deck if _is_tal(c)]
            if tals:
                tals.sort(key=lambda c: (0 if (need_ts and _TS in c.name) else (1 if any(k in c.name for k in (_MIR, _GARNA, _BAUR)) else (2 if _STRA in c.name else 3)), c.name, c.uid))
                chosen = tals[0]
                p.deck.remove(chosen)
                p.drop.append(chosen)
                self.game.log(f"  [Ars Discard]: ->Soul & milled '{chosen.name}' to Drop!")
            self.game.rng.shuffle(p.deck)
        elif _BLESS in nm:
            has_rd = any(c.base_grade >= 3 and _NIRV in c.name for c in getattr(p, "ride_deck", []))
            if (has_rd or (p.vg_grade() >= 3 and p.vg_has_name(_NIRV))) and p.energy >= 3:
                xods = [c for c in p.deck if _is_xod(c)]
                if xods and self.game.pay_eb(p, 3):
                    no_ars = not any(_ARS in h.name for h in p.hand)
                    no_stra = not any(_STRA in h.name for h in p.hand)
                    xods.sort(key=lambda c: (0 if (no_ars and _ARS in c.name) else (1 if (no_stra and _STRA in c.name) else (2 if _ARS in c.name else 3)), c.name, c.uid))
                    chosen = xods[0]
                    p.deck.remove(chosen)
                    p.hand.append(chosen)
                    self.game.record_stat(p, nm, "skill_activations", 1)
                    self.game.log(f"  [Blessia Discard]: EB3 -> Searched '{chosen.name}'!")
                self.game.rng.shuffle(p.deck)
        elif _ARG in nm and p.vg_grade() >= 3 and p.vg_has_name(_NIRV) and p.energy >= 3:
            drop_x = _srt([c for c in p.drop if _is_xod(c)], _xrk)
            if drop_x and self.game.pay_eb(p, 3):
                chosen = drop_x[0]
                p.drop.remove(chosen)
                p.hand.append(chosen)
                self.game.record_stat(p, nm, "skill_activations", 1)
                self.game.log(f"  [Argneas Discard]: EB3 -> Recovered '{chosen.name}'!")
