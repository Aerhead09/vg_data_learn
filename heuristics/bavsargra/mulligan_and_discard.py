"""Bavsargra Aksayya (1B1KJY + New Trickmoon) - Mulligan & Discard Scoring."""

from typing import List, Optional, Tuple
from core.models import PlayerState, CardInstance

_BAV = "バヴサーガラ"
_SEALED = "封焔"
_HALI = "ハリバドラ"
_NAMO = "ナモーカール"
_ARHI = "アーヒンサ"
_YYUG = "ユーグマシャド"
_APAL = "アパルラ"
_KAAN = "カーンクシャティ"
_CINDI = "シンディ"
_VAIR = "ヴェルロード"
_NEW_TM = "絶望を超えた絆"
_TM = "トリクムーン"
_MIG = "ミグダルド"
_DYAAVA = "ディヤーヴァ"
_BOW = "ボウダナート"
_SUR = "スーリヤ"
_AXE = "トヴァシュトリ"
_REG = "煌結晶"
_FLAME = "祭禮"

_FR = ("FL", "FR")
_BK = ("BL", "BC", "BR")
_ALL = ("FL", "FR", "BL", "BC", "BR")


def _is_left_arms(c: CardInstance) -> bool:
    return _BOW in c.name


def _is_right_arms(c: CardInstance) -> bool:
    return _DYAAVA in c.name or _SUR in c.name or _AXE in c.name


def _is_arms(c: CardInstance) -> bool:
    return _is_left_arms(c) or _is_right_arms(c)


def _is_new_tm(c: CardInstance) -> bool:
    return _NEW_TM in c.name


def _is_orig_tm(c: CardInstance) -> bool:
    return _TM in c.name and _NEW_TM not in c.name


def _is_any_tm(c: CardInstance) -> bool:
    return _TM in c.name


def _srt(cards: List[CardInstance], key_fn=None) -> List[CardInstance]:
    if key_fn is None:
        return sorted(cards, key=lambda c: (-c.base_power, -c.base_grade, c.name, c.uid))
    return sorted(cards, key=lambda c: (key_fn(c), -c.base_power, -c.base_grade, c.name, c.uid))


class MulliganDiscardMixin:
    """Mulligan keeps and discard/soul-fodder scoring tailored to Bavsargra Aksayya."""

    def select_mulligan_keeps(self, p: PlayerState) -> Tuple[List[CardInstance], List[CardInstance]]:
        keep: List[CardInstance] = []
        put_back: List[CardInstance] = []
        counts = {"yyug": 0, "bav": 0, "tm": 0, "cindi": 0, "g2": 0, "reg": 0, "arms": 0, "pg": 0}
        ordered = _srt(list(p.hand), lambda c: (
            0 if _YYUG in c.name else
            1 if _is_new_tm(c) else
            2 if _CINDI in c.name else
            3 if _BAV in c.name else
            4 if (_APAL in c.name or _KAAN in c.name or _MIG in c.name) else
            5 if (_REG in c.name or "Fire Regalis" in c.name) else
            6 if _is_arms(c) else
            7 if c.is_sentinel else 8
        ))
        for c in ordered:
            if c.is_trigger:
                put_back.append(c)
            elif _YYUG in c.name and counts["yyug"] < 1:
                keep.append(c)
                counts["yyug"] += 1
            elif _is_any_tm(c) and counts["tm"] < 1:
                keep.append(c)
                counts["tm"] += 1
            elif _CINDI in c.name and counts["cindi"] < 1:
                keep.append(c)
                counts["cindi"] += 1
            elif _BAV in c.name and counts["bav"] < 1:
                keep.append(c)
                counts["bav"] += 1
            elif (_APAL in c.name or _KAAN in c.name or _MIG in c.name) and counts["g2"] < 1:
                keep.append(c)
                counts["g2"] += 1
            elif (_REG in c.name or "Fire Regalis" in c.name) and counts["reg"] < 1:
                keep.append(c)
                counts["reg"] += 1
            elif _is_arms(c) and counts["arms"] < 1 and counts["yyug"] >= 1:
                keep.append(c)
                counts["arms"] += 1
            elif ("清浄の盾" in c.name or "Elementaria" in c.name) and counts["pg"] < 1 and len(keep) >= 2:
                keep.append(c)
                counts["pg"] += 1
            else:
                put_back.append(c)
        return keep, put_back

    def deck_specific_discard_score(
        self, p: PlayerState, c: CardInstance, for_stride: bool = False
    ) -> Optional[int]:
        """Higher score = discarded FIRST. Prioritizes Drop-zone combo setup."""
        nm = c.name
        if c.is_pseudo_ticket or "Persona Shield" in nm:
            return -999
        if (_REG in nm or "Fire Regalis" in nm) and not getattr(p, "regalis_piece_used_game", False):
            return 96  # Playable directly from Drop Zone!
        has_new_tm_drop = any(_is_new_tm(x) for x in p.drop)
        has_tm_rc = any(u is not None and _is_any_tm(u.card) for u in p.rc.values())
        if _is_new_tm(c):
            return 94 if (not has_new_tm_drop and not has_tm_rc) else 72
        if _is_orig_tm(c):
            return 91 if (not any(_is_orig_tm(x) for x in p.drop) and not has_tm_rc) else 70
        if _APAL in nm:
            return 89 if not any(_APAL in x.name for x in p.drop) else 65
        if _CINDI in nm:
            return 87 if not any(_CINDI in x.name for x in p.drop) else 62
        if _VAIR in nm:
            if not any(_VAIR in x.name for x in p.drop) and (p.vg_grade() < 3 or has_new_tm_drop or has_tm_rc):
                return 86
            return 55
        if _is_arms(c):
            arms_in_hand = sum(1 for x in p.hand if _is_arms(x))
            if _SUR in nm:
                return 84 if (arms_in_hand >= 2 or not any(_SUR in x.name for x in p.drop)) else 64
            if _DYAAVA in nm or _BOW in nm:
                if arms_in_hand >= 2:
                    return 82
                return 68 if not any(x.name == nm for x in p.drop) else 52
        if _KAAN in nm:
            return 58
        if _MIG in nm:
            return -25
        if _YYUG in nm:
            yy_cnt = sum(1 for x in p.hand if _YYUG in x.name)
            return 42 if yy_cnt >= 3 else -45
        if _BAV in nm:
            bav_cnt = sum(1 for x in p.hand if _BAV in x.name)
            return 48 if bav_cnt >= 2 else -60
        if _FLAME in nm or "炎麗剣舞" in nm:
            return -55
        if c.is_sentinel or "清浄の盾" in nm or "Elementaria" in nm:
            return -85
        return None

    def _mull_pick_discard(
        self, p: PlayerState, exclude_uids: Tuple[int, ...] = (), prefer_arms: bool = False
    ) -> Optional[CardInstance]:
        cands = [
            c for c in p.hand
            if c.uid not in exclude_uids
            and not c.is_pseudo_ticket
            and "Persona Shield" not in c.name
        ]
        if prefer_arms:
            arms_cands = [c for c in cands if _is_arms(c)]
            if not arms_cands:
                return None
            cands = arms_cands
        if not cands:
            return None

        def _rank(c: CardInstance):
            sc = self.deck_specific_discard_score(p, c, for_stride=False)
            if sc is None:
                if c.is_sentinel:
                    sc = -85
                elif c.is_trigger:
                    sc = -90 if "OverTrigger" in c.card_type else 35
                else:
                    sc = 50
            return (-sc, c.base_grade, c.base_power, c.name, c.uid)

        return min(cands, key=_rank)

    def _mull_pick_soul_fodder(self, p: PlayerState) -> Optional[CardInstance]:
        """Selects best hand card to put into Soul (Aksayya ACT / New Trickmoon Option 1)."""
        cands = [
            c for c in p.hand
            if not c.is_pseudo_ticket
            and "Persona Shield" not in c.name
            and not c.is_sentinel
        ]
        if not cands:
            return None

        def _soul_rank(c: CardInstance):
            nm = c.name
            if _BAV in nm and sum(1 for x in p.hand if _BAV in x.name) == 1:
                sc = -70
            elif _YYUG in nm and sum(1 for x in p.hand if _YYUG in x.name) <= 2:
                sc = -45
            elif _FLAME in nm or "炎麗剣舞" in nm:
                sc = -55
            elif "OverTrigger" in c.card_type:
                sc = -90
            elif _is_arms(c):
                sc = 75 if sum(1 for x in p.hand if _is_arms(x)) >= 2 else 50
            elif _KAAN in nm:
                sc = 72
            elif c.is_trigger:
                sc = 62 if "Critical" in c.card_type else 56
            elif _is_any_tm(c):
                sc = 40  # Prefer Trickmoon in Drop, not Soul
            elif _APAL in nm or _CINDI in nm or _VAIR in nm:
                sc = 45
            else:
                sc = 55
            return (-sc, c.base_grade, c.base_power, c.name, c.uid)

        return min(cands, key=_soul_rank)
