"""
Comprehensive 6-Gate Legality, Architecture & CR 4.59 Verification Suite for VargaPolicy.
Enforces every invariant from strategy/Agent.md, strategy/EngineAPI.md, strategy/CRCheatsheet.md,
and strategy/Harness.md without running full Monte Carlo simulations.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.engine import VanguardGameEngine
from core.models import CardInstance, UnitState
from core.orchestrator import HeuristicPolicyEngine
from runners.match_runner import run_matchup
from heuristics.base_policy import BaseDeckPolicy
from heuristics.varga import (
    BattlePhaseMixin,
    GuardDefenseMixin,
    MainPhaseMixin,
    MulliganDiscardMixin,
    RideStrideMixin,
    VargaPolicy,
)
from heuristics.varga.battle_phase import MAX_ATTACKS_PER_TURN
from heuristics.varga.main_phase import MAX_MAIN_ACTIONS
from heuristics.varga_policy import VargaPolicy as LegacyVargaPolicy


def _make_card(
    uid: str,
    name: str,
    grade: int = 1,
    power: int = 8000,
    shield: int = 5000,
    card_type: str = "Normal Unit",
    is_sentinel: bool = False,
    is_pseudo_ticket: bool = False,
) -> CardInstance:
    ct = f"{card_type} / Sentinel" if is_sentinel and "Sentinel" not in card_type else card_type
    return CardInstance(
        uid=uid,
        name=name,
        base_grade=grade,
        base_power=power,
        base_shield=shield,
        card_type=ct,
        clan_nation="Dragon Empire",
        is_pseudo_ticket=is_pseudo_ticket,
    )


class TestVargaLegality6Gates(unittest.TestCase):
    """Automated 6-Gate legality and structural test suite for VargaPolicy."""

    # ------------------------------------------------------------------
    # GATE 1: API Signature, Mixin Size Caps & Stateless Architecture
    # ------------------------------------------------------------------
    def test_gate1_api_and_file_size(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        pkg_dir = os.path.join(base_dir, "heuristics", "varga")
        mixin_files = [
            "mulligan_and_discard.py",
            "ride_and_stride.py",
            "main_phase.py",
            "battle_phase.py",
            "guard_and_defense.py",
        ]
        for fname in mixin_files:
            fpath = os.path.join(pkg_dir, fname)
            self.assertTrue(os.path.isfile(fpath), f"Missing mixin file: {fname}")
            size = os.path.getsize(fpath)
            self.assertLessEqual(size, 10240, f"{fname} is {size} bytes (> 10 KiB limit)")
            self.assertLessEqual(size, 10000, f"{fname} is {size} bytes (> 10000 B decimal limit)")

        init_path = os.path.join(pkg_dir, "__init__.py")
        self.assertTrue(os.path.isfile(init_path))
        self.assertLessEqual(os.path.getsize(init_path), 3072)

        self.assertIs(LegacyVargaPolicy, VargaPolicy)
        for cls in (
            MulliganDiscardMixin,
            RideStrideMixin,
            MainPhaseMixin,
            BattlePhaseMixin,
            GuardDefenseMixin,
            BaseDeckPolicy,
        ):
            self.assertTrue(issubclass(VargaPolicy, cls))

        game = VanguardGameEngine("varga_tensei", "altmile_tuning_1_preconstruct", seed=1, verbose=False)
        policy = VargaPolicy(game)
        self.assertEqual(set(policy.__dict__.keys()), {"game"})
        self.assertTrue(hasattr(MulliganDiscardMixin, "mulligan_mixin_called_count"))

    # ------------------------------------------------------------------
    # GATE 2: CR 4.59 Legality (Orders, Ticket CR 15.5, Normal Call Grade, Guard)
    # ------------------------------------------------------------------
    def test_gate2_cr459_legality(self):
        game = VanguardGameEngine("varga_tensei", "altmile_tuning_1_preconstruct", seed=10, verbose=False)
        p = game.p1
        policy = HeuristicPolicyEngine(game).policy_for(p)
        p.vc = UnitState(_make_card("vc", "無双の羅刹竜 ヴァルガ・ドラグレス “天醒”", grade=3, power=13000, shield=0), "VC")

        # 2a. Order limit & Persona Shield ticket order lock on Fire Regalis
        reg = _make_card("reg", "煌結晶", grade=3, power=0, shield=0, card_type="Normal Order (Regalis Piece)")
        p.hand = [reg]
        p.drop = []
        p.deck = [_make_card("d1", "Filler", grade=1)]
        p.regalis_piece_used_game = False
        p.orders_played_this_turn = 1
        self.assertFalse(policy._main_regalis(p))
        self.assertIn(reg, p.hand)

        p.orders_played_this_turn = 0
        p.only_persona_shield_order = True
        self.assertFalse(policy._main_regalis(p))
        self.assertIn(reg, p.hand)

        # 2b. Ticket: Persona Shield never chosen as discard on own turn (CR 15.5)
        game.turn_player_key = p.key
        ticket = _make_card("t1", "Persona Shield", grade=0, power=0, shield=5000, is_pseudo_ticket=True)
        fodder = _make_card("f1", "ドラグリッター ナビーラ", grade=2, power=10000)
        p.hand = [ticket, fodder]
        self.assertEqual(policy.choose_discard_card(p, for_stride=False, is_guard_step=False), fodder)
        p.hand = [ticket]
        self.assertIsNone(policy.choose_discard_card(p, for_stride=False, is_guard_step=False))

        # 2c. Normal Call Grade restriction (CR 9.9.2.1): G2 cannot be normal-called at G1 VG
        p.vc = UnitState(_make_card("vg1", "ブレイズザンバー・ドラゴン “灯焔”", grade=1, power=8000), "VC")
        p.rc = {k: None for k in p.rc}
        g2_unit = _make_card("g2", "燼華のドラグリッター シュウラ", grade=2, power=10000)
        p.hand = [g2_unit]
        self.assertFalse(policy._main_call_front(p))
        self.assertIn(g2_unit, p.hand)

        # 2d. Lethal guard bypasses intercept and hand preservation
        fl_u = UnitState(g2_unit, "FL")
        fl_u.rested = True
        self.assertFalse(policy.should_preserve_intercept(p, "FL", fl_u, 5000, True))
        varga_hand = _make_card("vh", "無双の羅刹竜 ヴァルガ・ドラグレス “天醒”", grade=3, power=13000, shield=0)
        p.hand = [varga_hand]
        self.assertFalse(policy.should_preserve_in_hand_for_guard(p, varga_hand, True))

    # ------------------------------------------------------------------
    # GATE 3: Sentinel Call Gate
    # ------------------------------------------------------------------
    def test_gate3_sentinel_call_gate(self):
        game = VanguardGameEngine("varga_tensei", "altmile_tuning_1_preconstruct", seed=20, verbose=False)
        p = game.p1
        policy = HeuristicPolicyEngine(game).policy_for(p)
        p.vc = UnitState(_make_card("vc", "無双の羅刹竜 ヴァルガ・ドラグレス “天醒”", grade=3, power=13000, shield=0), "VC")
        p.rc = {k: None for k in p.rc}
        pg = _make_card("pg", "ワイバーンガード バリィ", grade=1, power=6000, shield=0, is_sentinel=True)
        p.hand = [pg]
        p.drop = [pg]
        p.soul = [_make_card("vs", "無双の羅刹竜 ヴァルガ・ドラグレス “天醒”", grade=3, power=13000, shield=0)]
        p.damage = [{"card": _make_card("dm1", "Dmg", grade=0), "face_up": True}]

        self.assertFalse(policy._main_call_back(p))
        self.assertFalse(policy._main_varga_act(p))
        self.assertIn(pg, p.hand)
        for slot, u in p.rc.items():
            if u is not None:
                self.assertFalse(u.card.is_sentinel, f"Sentinel called to {slot}")

    # ------------------------------------------------------------------
    # GATE 4: Back-Row Board Symmetry (BL / BC / BR)
    # ------------------------------------------------------------------
    def test_gate4_board_symmetry(self):
        game = VanguardGameEngine("varga_tensei", "altmile_tuning_1_preconstruct", seed=30, verbose=False)
        p = game.p1
        policy = HeuristicPolicyEngine(game).policy_for(p)
        p.vc = UnitState(_make_card("vc", "無双の羅刹竜 ヴァルガ・ドラグレス “天醒”", grade=3, power=13000, shield=0), "VC")
        p.rc = {k: None for k in p.rc}
        p.rc["BL"] = UnitState(_make_card("bl", "ブレイズザンバー・ドラゴン “灯焔”", grade=1, power=8000), "BL")
        p.rc["BR"] = UnitState(_make_card("br", "ブレイズザンバー・ドラゴン “灯焔”", grade=1, power=8000), "BR")
        belli = _make_card("bel", "旋虐竜 ベリジェアクロ", grade=2, power=10000)
        p.hand = [belli]

        self.assertTrue(policy._main_call_back(p))
        self.assertIsNotNone(p.rc["BC"])
        self.assertEqual(p.rc["BC"].card.uid, "bel")

    # ------------------------------------------------------------------
    # GATE 5: Deck Shuffle After Search & Seed Determinism
    # ------------------------------------------------------------------
    def test_gate5_shuffle_and_determinism(self):
        game = VanguardGameEngine("varga_tensei", "altmile_tuning_1_preconstruct", seed=55, verbose=False)
        p = game.p1
        policy = HeuristicPolicyEngine(game).policy_for(p)
        shuffle_calls = []
        orig_shuffle = game.rng.shuffle

        def _spy_shuffle(seq):
            shuffle_calls.append(len(seq))
            orig_shuffle(seq)

        game.rng.shuffle = _spy_shuffle
        p.vc = UnitState(_make_card("vc", "無双の羅刹竜 ヴァルガ・ドラグレス “天醒”", grade=3, power=13000, shield=0), "VC")
        p.deck = [_make_card(f"x{i}", f"Trigger{i}", grade=0, card_type="Trigger Unit") for i in range(10)]
        dino = UnitState(_make_card("din", "祭砲竜 ディノフェスト", grade=1, power=8000), "BL")
        p.rc["BL"] = dino
        p.opp_rgs_retired_this_turn = 1
        # Even when 0 matches exist in top 5, Dinofest MUST shuffle deck (CR 7.12)
        policy.on_end_of_battle_deck(p, UnitState(_make_card("fl", "Atk", grade=2), "FL"), dino, "BL")
        self.assertEqual(len(shuffle_calls), 1)

        res_a = run_matchup("varga_tensei", "altmile_tuning_1_preconstruct", total_matches=2, seed_base=77)
        res_b = run_matchup("varga_tensei", "altmile_tuning_1_preconstruct", total_matches=2, seed_base=77)
        self.assertEqual(res_a["total_d1_wins"], res_b["total_d1_wins"])
        self.assertEqual(res_a["total_d2_wins"], res_b["total_d2_wins"])

    # ------------------------------------------------------------------
    # GATE 6: Loop Bounds & Live 2-Match Smoke Integration
    # ------------------------------------------------------------------
    def test_gate6_integration_and_loop_bounds(self):
        self.assertEqual(MAX_MAIN_ACTIONS, 12)
        self.assertEqual(MAX_ATTACKS_PER_TURN, 6)

        game = VanguardGameEngine("varga_tensei", "altmile_tuning_1_preconstruct", seed=99, verbose=False)
        p = game.p1
        policy = HeuristicPolicyEngine(game).policy_for(p)
        p.rc["FL"] = UnitState(_make_card("fl", "Attacker", grade=2, power=10000), "FL")
        p.battles_this_turn = MAX_ATTACKS_PER_TURN
        self.assertIsNone(policy.pick_next_attacker_slot(p))

        before_mulligan = MulliganDiscardMixin.mulligan_mixin_called_count
        res = run_matchup("varga_tensei", "altmile_tuning_1_preconstruct", total_matches=2, seed_base=42)
        self.assertEqual(res["total_matches"], 2)
        self.assertEqual(res["total_d1_wins"] + res["total_d2_wins"], 2)
        self.assertGreater(MulliganDiscardMixin.mulligan_mixin_called_count, before_mulligan)


if __name__ == "__main__":
    unittest.main()
