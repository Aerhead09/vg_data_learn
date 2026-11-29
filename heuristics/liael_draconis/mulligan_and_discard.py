"""Liael=Draconis: Opening Hand Mulligan & Discard Priority Mixin."""

from typing import List, Optional, Tuple
from core.models import CardInstance, PlayerState

_DRACONIS = ("ドラコニス", "Draconis")
_AMORTA = ("アモルタ", "Amorta")
_LIAEL = ("リィエル", "Liael")
_GAB = ("ガブエリウス", "Gabwelius")
_REL = ("レリジアル", "Religeal")
_KIKIL = ("キキィル",)
_ALMOV = ("アルモーヴ", "Almov")
_URTE = ("ウルト", "Urte")
_EUPH = ("ユユリア", "Euphyuria")
_GURA = ("ぐらがおん",)
_DISS = ("ディセクション", "Dissection")
_CERR = ("せるがおん", "Cerrgaon")
_NEBULA = ("星霧騎士の道", "Nebula Knight")
_FIRE = ("煌結晶", "Fire Regalis")
_TWIN = ("双つに連なる守護の法陣", "Twincast")
_GRAIL = ("恩寵湛えし聖なる杯", "Gratias Gradale")
_YSCUD = ("Yscudyyd", "イスクディート")
_ORIF = ("Oriflamme", "戦旗")


def _mulligan_has(name: str, keys: Tuple[str, ...]) -> bool:
    return any(k in name for k in keys)


class MulliganDiscardMixin:
    """Deterministic mulligan & discard heuristics for Liael=Draconis decks."""

    def _mulligan_discardable_hand(self, p: PlayerState) -> List[CardInstance]:
        return [
            c for c in p.hand
            if not c.is_pseudo_ticket and "Persona Shield" not in c.name
        ]

    def _mulligan_is_normal_unit(self, c: CardInstance) -> bool:
        return (
            c.is_unit
            and not c.is_trigger
            and not c.is_order
            and not c.is_pseudo_ticket
            and "Persona Shield" not in c.name
        )

    def select_mulligan_keeps(
        self, p: PlayerState
    ) -> Tuple[List[CardInstance], List[CardInstance]]:
        """Keeps early EC/search/fodder pieces and returns triggers & redundant copies."""
        keep: List[CardInstance] = []
        put_back: List[CardInstance] = []
        counts = {
            "almov": 0, "rel": 0, "kikil": 0, "urte": 0, "yscud": 0,
            "nebula": 0, "fodder": 0, "draconis": 0, "gab": 0, "booster": 0, "pg": 0,
        }

        ordered = sorted(
            p.hand,
            key=lambda c: (-c.base_grade, -c.base_power, c.name, c.uid),
        )
        for c in ordered:
            nm = c.name
            if c.is_trigger:
                put_back.append(c)
            elif _mulligan_has(nm, _NEBULA) and counts["nebula"] < 1:
                keep.append(c)
                counts["nebula"] += 1
            elif (_mulligan_has(nm, _FIRE) or _mulligan_has(nm, _TWIN)) and counts["fodder"] < 1:
                keep.append(c)
                counts["fodder"] += 1
            elif _mulligan_has(nm, _ALMOV) and counts["almov"] < 1:
                keep.append(c)
                counts["almov"] += 1
            elif _mulligan_has(nm, _YSCUD) and counts["yscud"] < 1:
                keep.append(c)
                counts["yscud"] += 1
            elif _mulligan_has(nm, _REL) and counts["rel"] < 1:
                keep.append(c)
                counts["rel"] += 1
            elif _mulligan_has(nm, _KIKIL) and counts["kikil"] < 1:
                keep.append(c)
                counts["kikil"] += 1
            elif _mulligan_has(nm, _URTE) and counts["urte"] < 1:
                keep.append(c)
                counts["urte"] += 1
            elif _mulligan_has(nm, _DRACONIS) and counts["draconis"] < 1:
                keep.append(c)
                counts["draconis"] += 1
            elif _mulligan_has(nm, _GAB) and counts["gab"] < 1:
                keep.append(c)
                counts["gab"] += 1
            elif (_mulligan_has(nm, _DISS) or _mulligan_has(nm, _EUPH) or _mulligan_has(nm, _CERR)) and counts["booster"] < 1:
                keep.append(c)
                counts["booster"] += 1
            elif c.is_sentinel and counts["pg"] < 1:
                keep.append(c)
                counts["pg"] += 1
            else:
                put_back.append(c)

        return keep, put_back

    def deck_specific_discard_score(
        self, p: PlayerState, c: CardInstance, for_stride: bool = False
    ) -> Optional[int]:
        """Scores hand cards for Ride Deck, Draconis ACT, and Guard Step discards."""
        nm = c.name
        if _mulligan_has(nm, _NEBULA):
            return 96
        if _mulligan_has(nm, _FIRE) and not p.regalis_piece_used_game:
            return 93
        if _mulligan_has(nm, _TWIN):
            return 91

        if c.is_sentinel:
            return -80
        if c.is_trigger and (
            "Over" in c.card_type or c.base_shield == 50000
            or "アマルティノア" in nm or "メルゼンブリア" in nm or "イドスファロ" in nm or "Idosfaro" in nm
        ):
            return -90
        if _mulligan_has(nm, _ORIF):
            return -55

        has_gab_in_bind_or_drop = any(
            _mulligan_has(x.name, _GAB) for x in p.bind
        ) or any(_mulligan_has(x.name, _GAB) for x in p.drop)
        has_kikil_in_bind_or_drop = any(
            _mulligan_has(x.name, _KIKIL) for x in p.bind
        ) or any(_mulligan_has(x.name, _KIKIL) for x in p.drop)
        has_urte_in_drop = any(_mulligan_has(x.name, _URTE) for x in p.drop)
        has_liael_in_drop = any(
            x.base_grade >= 3 and _mulligan_has(x.name, _LIAEL) for x in p.drop
        )
        drac_in_hand = sum(1 for x in p.hand if _mulligan_has(x.name, _DRACONIS))
        amorta_in_hand = sum(1 for x in p.hand if _mulligan_has(x.name, _AMORTA))

        # Prime Drop with Gabwelius / Kikil / Urte for Draconis [ACT] bind!
        if _mulligan_has(nm, _GAB):
            if not has_gab_in_bind_or_drop:
                return 86
            return 68

        if _mulligan_has(nm, _KIKIL):
            kikil_in_hand = sum(1 for x in p.hand if _mulligan_has(x.name, _KIKIL))
            if not has_kikil_in_bind_or_drop and kikil_in_hand >= 2:
                return 84
            if kikil_in_hand >= 2:
                return 74
            return 45

        # Prime Drop with 1 Urte during Ride Phase so Draconis ACT binds it for free Top-5 G3 search!
        if _mulligan_has(nm, _URTE):
            urte_in_hand = sum(1 for x in p.hand if _mulligan_has(x.name, _URTE))
            if not has_urte_in_drop and p.vg_grade() <= 2:
                return 82
            return 58 if urte_in_hand >= 2 else 44

        # Protect sole Amorta as Pseudo-PG once nearing/at G3; discard spare copies first
        if _mulligan_has(nm, _AMORTA):
            if not has_liael_in_drop and not p.divine_skill_used_game and amorta_in_hand >= 2:
                return 80
            if amorta_in_hand >= 2:
                return 65
            if p.vg_grade() >= 3 or len(p.bind) >= 2:
                return -42
            return 28

        # Protect 1 copy of Draconis for Persona Ride
        if _mulligan_has(nm, _DRACONIS):
            if drac_in_hand >= 2:
                if not has_liael_in_drop and not p.divine_skill_used_game:
                    return 79
                return 66
            return -48

        if _mulligan_has(nm, _GRAIL):
            if p.regalis_piece_used_game:
                return 88
            if drac_in_hand == 0:
                return -35
            return 55

        if _mulligan_has(nm, _YSCUD):
            return 15 if not p.unique_skill_used_game else 36

        if _mulligan_has(nm, _GURA):
            return 62
        if _mulligan_has(nm, _EUPH):
            return 56 if sum(1 for x in p.hand if _mulligan_has(x.name, _EUPH)) >= 2 else 42
        if _mulligan_has(nm, _REL):
            return 54 if sum(1 for x in p.hand if _mulligan_has(x.name, _REL)) >= 2 else 38
        if _mulligan_has(nm, _ALMOV):
            return 52 if sum(1 for x in p.hand if _mulligan_has(x.name, _ALMOV)) >= 2 else 36
        if _mulligan_has(nm, _DISS):
            return 50 if sum(1 for x in p.hand if _mulligan_has(x.name, _DISS)) >= 2 else 35

        return None

    def _mulligan_choose_adolfus_normal_discard(self, p: PlayerState) -> Optional[CardInstance]:
        """Selects the best Normal Unit in hand for Adolfus's 1-card Normal Unit discard."""
        normals = [
            c for c in self._mulligan_discardable_hand(p)
            if self._mulligan_is_normal_unit(c) and not c.is_sentinel
        ]
        if not normals:
            return None
        normals.sort(
            key=lambda c: (
                -(self.deck_specific_discard_score(p, c) or 50),
                -c.base_power,
                -c.base_grade,
                c.name,
                c.uid,
            )
        )
        return normals[0]
