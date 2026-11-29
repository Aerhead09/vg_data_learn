"""
Seraph Snow (Aurora Battle Princess) - Mulligan & Discard Phase Mixin
=====================================================================
Implements opening hand selection and cost discard prioritization strictly
following EngineAPI.md and CRCheatsheet.md specifications.
"""

from typing import List, Optional, Tuple
from core.models import CardInstance, PlayerState


class MulliganDiscardMixin:
    """Handles opening hand mulligan and discard scoring for Seraph Snow."""

    mulligan_mixin_called_count: int = 0

    def select_mulligan_keeps(
        self, p: PlayerState
    ) -> Tuple[List[CardInstance], List[CardInstance]]:
        """Keep 1 each of Sentinel, Upgrader, Purelight, G2 beater, and G1 booster / Blitz Order."""
        MulliganDiscardMixin.mulligan_mixin_called_count += 1
        keep: List[CardInstance] = []
        put_back: List[CardInstance] = []

        has_pg = False
        has_upgrader = False
        has_g4 = False
        has_blitz = False
        has_beater = False
        has_booster = False

        for c in p.hand:
            if c.is_trigger:
                put_back.append(c)
            elif c.is_sentinel and not has_pg:
                keep.append(c)
                has_pg = True
            elif ("アップグレーダー" in c.name or "Upgrader" in c.name) and not has_upgrader:
                keep.append(c)
                has_upgrader = True
            elif ("ピュアライト" in c.name or "Purelight" in c.name) and not has_g4:
                keep.append(c)
                has_g4 = True
            elif ("メルティング・ハート" in c.name or "Melting Heart" in c.name) and not has_blitz:
                keep.append(c)
                has_blitz = True
            elif (
                "フロウレス・ライラ" in c.name
                or "コーナー・シトラス" in c.name
                or "ヴェイルメール" in c.name
                or "ヴァルトロッサ" in c.name
            ) and not has_beater:
                keep.append(c)
                has_beater = True
            elif ("リーフル・ロイヤー" in c.name or "ミューナ" in c.name) and not has_booster:
                keep.append(c)
                has_booster = True
            else:
                put_back.append(c)

        return keep, put_back

    def deck_specific_discard_score(
        self, p: PlayerState, c: CardInstance, for_stride: bool = False
    ) -> Optional[int]:
        """Higher score = discarded first."""
        if "Over" in c.card_type or "OverTrigger" in c.name or "エルドブレアス" in c.name:
            return -100
        if c.is_sentinel:
            return -90

        if "メルティング・ハート" in c.name or "Melting Heart" in c.name:
            mh_cnt = sum(1 for x in p.hand if "メルティング・ハート" in x.name or "Melting Heart" in x.name)
            return 25 if mh_cnt > 1 else -70

        if "アップグレーダー" in c.name or "Upgrader" in c.name:
            up_cnt = sum(1 for x in p.hand if "アップグレーダー" in x.name or "Upgrader" in x.name)
            return 35 if up_cnt > 1 else -60

        if "ピュアライト" in c.name or "Purelight" in c.name:
            g4_cnt = sum(1 for x in p.hand if "ピュアライト" in x.name or "Purelight" in x.name)
            return 45 if g4_cnt > 1 else -45

        if "純黒の影" in c.name:
            return 85 if getattr(p, "regalis_piece_used_game", False) else 30

        if "セラス・クリアライト" in c.name or "Seraph Clearlight" in c.name:
            has_g4 = any("ピュアライト" in x.name or "Purelight" in x.name for x in p.hand)
            return 40 if has_g4 else 15

        if "ブルムスタ" in c.name:
            return 10  # 25,000 shield against G3+ VG

        if "フロウレス・ライラ" in c.name or "コーナー・シトラス" in c.name:
            return 60  # Revivable from Drop by Regalis Piece

        if c.base_grade == 3 and not c.is_trigger:
            return 65

        if c.is_trigger:
            return 20

        return None

    def choose_discard_card(
        self, p: PlayerState, for_stride: bool = False, is_guard_step: bool = False
    ) -> Optional[CardInstance]:
        """Selects discard fodder while enforcing Ticket: Persona Shield CR 15.5 protection."""
        is_opponent_turn = (self.game.turn_player_key != p.key)
        if is_guard_step and is_opponent_turn:
            candidates = list(p.hand)
        else:
            candidates = [
                c for c in p.hand
                if not c.is_pseudo_ticket and "Persona Shield" not in c.name
            ]
        if not candidates:
            return None

        def _score_key(c: CardInstance):
            if c.is_pseudo_ticket:
                score = 98
            else:
                custom = self.deck_specific_discard_score(p, c, for_stride=for_stride)
                if custom is not None:
                    score = custom
                elif c.is_sentinel:
                    score = -80
                elif c.is_trigger:
                    score = 30 if ("Heal" in c.name or "Front" in c.name) else 40
                else:
                    score = 50
            return (-score, -c.base_power, -c.base_grade, c.name, c.uid)

        return min(candidates, key=_score_key)
