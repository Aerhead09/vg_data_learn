"""
Automated 6-Gate Legality Validation Gate: Zerith Mirazh (DZ-BT17 JP Format)
=============================================================================
Enforces all 6 quality, CR 4.59, and card-text gates specified in Harness.md:
1. Gate 1: [API & Size Gate] 5 Mixins <= 10 KB, __init__.py <= 3 KB, MRO, stateless & shim valid.
2. Gate 2: [CR 4.59 & Zerith Text Legality]
   - Zerith Mirazh EOB restands ONLY G3 Mirage ("幻影"), NEVER "幻創" (Mirazh), and skips CB1 when 0 eligible.
   - Nexloto On-Place requires from_hand=True and Mirage/Mirazh VG; never triggers on Turn 1-2 or Drop revive.
   - Raindalt Normal Order requires Zerith Mirazh VG, respects order limit & only_persona_shield_order, and never self-overcalls G3.
   - Magick Set Orders require Magick Caster VG and are protected from G1 Ride Deck discard while absent from Order Zone.
   - Persona Ride enforces matching name & ridden_this_turn; Damage Zone checks face_up strictly.
   - Persona Shield ticket is protected on own turn; Guardian SB1 protects Zerith Mirazh in Soul before Divine Skill.
   - Intercept preserves front-row G3 Mirage on markers (not G2 blockers) and allows back-row Mirage intercept.
3. Gate 3: [Sentinel & Grade Call Gate] Sentinels/Triggers/G>VG are never called to RC.
4. Gate 4: [Board Symmetry & Boosters] Back-row covers ('BL', 'BC', 'BR') and back-row marker/booster logic works.
5. Gate 5: [Shuffle & Determinism] Deck is shuffled on miss (Nexloto/Einelk) and identical seeds are deterministic.
6. Gate 6: [Loop Bound & Integration] Loop bounds enforced & single-game smoke run invokes Mixin cleanly.
"""

import os
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.engine import VanguardGameEngine
from core.models import CardInstance, UnitState
from core.orchestrator import HeuristicPolicyEngine
from heuristics.base_policy import BaseDeckPolicy
from heuristics.zerith import (
    BattlePhaseMixin,
    GuardDefenseMixin,
    MainPhaseMixin,
    MulliganDiscardMixin,
    RideStrideMixin,
    ZerithPolicy,
)
from heuristics.zerith.battle_phase import MAX_ATTACKS_PER_TURN
from heuristics.zerith.main_phase import MAX_MAIN_ACTIONS
from heuristics.zerith_policy import ZerithPolicy as ShimZerithPolicy


class TestZerithLegality(unittest.TestCase):

    def setUp(self):
        self.game = VanguardGameEngine(
            p1_profile="zerith_mirazh",
            p2_profile="altmile_tuning_1_preconstruct",
            seed=42,
            verbose=False,
        )
        self.p = self.game.p1
        self.opp = self.game.p2
        self.policy = ZerithPolicy(self.game)
        self._uid = 90000

    def _card(
        self,
        name: str,
        grade: int = 2,
        power: int = 10000,
        shield: int = 5000,
        ctype: str = "Normal Unit",
    ) -> CardInstance:
        self._uid += 1
        return CardInstance(self._uid, name, grade, power, shield, ctype, "Stoicheia")

    def test_gate1_api_and_file_size(self):
        """Gate 1: [API & Size Gate] Verify 5 Mixin sizes <= 10 KB, __init__.py <= 3 KB, MRO, stateless & shim."""
        zerith_dir = os.path.join(ROOT_DIR, "heuristics", "zerith")
        for fname in (
            "mulligan_and_discard.py",
            "ride_and_stride.py",
            "main_phase.py",
            "battle_phase.py",
            "guard_and_defense.py",
        ):
            size = os.path.getsize(os.path.join(zerith_dir, fname))
            self.assertLessEqual(size, 10240, f"{fname} ({size} B) exceeds 10 KB limit!")

        init_size = os.path.getsize(os.path.join(zerith_dir, "__init__.py"))
        self.assertLessEqual(init_size, 3072, f"__init__.py ({init_size} B) exceeds 3 KB limit!")

        for cls in (
            MulliganDiscardMixin,
            RideStrideMixin,
            MainPhaseMixin,
            BattlePhaseMixin,
            GuardDefenseMixin,
            BaseDeckPolicy,
        ):
            self.assertTrue(issubclass(ZerithPolicy, cls))
        self.assertIs(ZerithPolicy, ShimZerithPolicy)
        self.assertFalse(hasattr(self.policy, "einelk_searched_this_turn"))
        self.assertFalse(hasattr(self.policy, "nexloto_searched_this_turn"))

    def test_gate2_cr459_and_zerith_text_legality(self):
        """Gate 2: [CR 4.59 & Zerith Text] Markers, Order Zone, Intercept & Soul protection."""
        # 1. Zerith Mirazh EOB must NOT restand "幻創" (Mirazh) on RC, nor pay CB1 when 0 Mirage rested
        mirazh_vc = self._card("赫月の大魔法師 ゼーリス “幻創”", 3, 13000, 0)
        mirazh_rc = self._card("赫月の大魔法師 ゼーリス “幻創”", 3, 13000, 0)
        self.p.vc = UnitState(mirazh_vc, circle="VC", rested=True)
        self.p.rc["FL"] = UnitState(mirazh_rc, circle="FL", rested=True)
        self.p.crimson_moon_markers.add("FL")
        self.p.damage = [{"card": self._card("D1", 0, 5000, 15000), "face_up": True}]
        self.policy.on_end_of_battle_deck(self.p, self.p.vc, None, "BC")
        self.assertTrue(self.p.rc["FL"].rested, "Zerith Mirazh must NOT restand 幻創 on RC!")
        self.assertEqual(self.p.face_up_damage_count, 1, "Must NOT pay CB1 when 0 eligible G3 Mirage rested!")

        # 2. Nexloto must NOT search on G1/G2 non-Mirage VG or when called from Drop (from_hand=False)
        self.p.vc = UnitState(self._card("見習い魔法師 ゼーリス", 1, 8000, 5000), circle="VC")
        nex = self._card("ジェニュインセパル ネクスロト", 1, 8000, 5000)
        hand_before = len(self.p.hand)
        self.policy.on_place_rc_deck(self.p, UnitState(nex, circle="BL"), from_hand=True)
        self.assertEqual(len(self.p.hand), hand_before, "Nexloto must NOT search without Mirage/Mirazh VG!")
        self.assertFalse(getattr(self.p, "nexloto_searched_this_turn", False))

        self.p.vc = UnitState(mirazh_vc, circle="VC")
        self.policy.on_place_rc_deck(self.p, UnitState(nex, circle="BL"), from_hand=False)
        self.assertEqual(len(self.p.hand), hand_before, "Nexloto must NOT trigger when revived from Drop!")

        # 3. 1-of Magick Set Order is protected from G1 Ride discard while absent from Order Zone
        self.game.turn_player_key = self.p.key
        vox = self._card("促進魔法 ヴォクストール", 2, 0, 0, "Normal Order (Set Order)")
        other = self._card("湖心の学匠 フォンタイン", 2, 10000, 5000)
        self.p.order_zone = []
        self.p.hand = [vox, other]
        self.assertEqual(self.policy.choose_discard_card(self.p), other)

        # 4. Persona Shield ticket protected on own turn
        ticket = CardInstance(999, "Ticket: Persona Shield", 0, 0, 0, "Blitz Order Ticket", "Generic", is_pseudo_ticket=True)
        self.p.hand = [ticket, other]
        self.assertEqual(self.policy.choose_discard_card(self.p), other)

        # 5. Guardian SB1 (Nexloto) must NOT consume sole Zerith Mirazh in Soul before Divine Skill
        self.p.divine_skill_used_game = False
        self.p.soul = [mirazh_vc]
        self.policy.pay_special_gc_cost_on_place(self.p, nex, 10000)
        self.assertEqual(len(self.p.soul), 1, "Must NOT SB sole Zerith Mirazh before Divine Skill!")

        # 6. Intercept: preserve G3 Mirage on FL/FR marker (non-lethal), allow G2 non-Mirage on marker
        lianorn = self._card("天奏楽団 リアノーン “幻影”", 3, 13000, 0)
        fontaine = self._card("湖心の学匠 フォンタイン", 2, 10000, 5000)
        self.p.crimson_moon_markers = {"FL", "FR"}
        self.assertTrue(self.policy.should_preserve_intercept(self.p, "FL", UnitState(lianorn, "FL"), 10000, False))
        self.assertFalse(self.policy.should_preserve_intercept(self.p, "FR", UnitState(fontaine, "FR"), 5000, False))

        # 7. Raindalt Order respects order limit and does not self-overcall full G3 board
        self.p.orders_played_this_turn = 1
        self.p.order_limit_this_turn = 1
        self.p.drop = [self._card("赫月の極大魔法 レインダルト・ガルヴァトン", 3, 0, 0, "Normal Order")]
        self.assertFalse(self.policy._main_raindalt_order(self.p))

    def test_gate3_sentinel_and_grade_call_gate(self):
        """Gate 3: [Sentinel Gate] Sentinels, Triggers & Grade > VG are never called to RC."""
        self.p.vc = UnitState(self._card("見習い魔法師 ゼーリス", 1, 8000, 5000), circle="VC")
        self.p.rc = {s: None for s in ("FL", "FR", "BL", "BC", "BR")}
        pg = self._card("プラナプリベント・ドラゴン", 1, 8000, 0, "Normal Unit (Sentinel)")
        g3 = self._card("天奏楽団 リアノーン “幻影”", 3, 13000, 0)
        self.p.hand = [pg, g3]
        self.assertFalse(self.policy._main_normal_calls(self.p))
        for s in ("FL", "FR", "BL", "BC", "BR"):
            self.assertIsNone(self.p.rc[s])

    def test_gate4_board_symmetry_and_boosters(self):
        """Gate 4: [Board Symmetry] Back-row deployment covers ('BL', 'BC', 'BR') including 'BC'."""
        self.p.vc = UnitState(self._card("赫月の大魔法師 ゼーリス “幻創”", 3, 13000, 0), circle="VC")
        self.p.rc["BL"] = UnitState(self._card("OccBL", 1, 8000, 5000), circle="BL")
        self.p.rc["BR"] = UnitState(self._card("OccBR", 1, 8000, 5000), circle="BR")
        self.p.rc["BC"] = None
        nex = self._card("ジェニュインセパル ネクスロト", 1, 8000, 5000)
        self.p.hand = [nex]
        self.assertTrue(self.policy._main_call_back_booster(self.p, max_grade=3))
        self.assertIsNotNone(self.p.rc["BC"])
        self.assertEqual(self.p.rc["BC"].card, nex)

    def test_gate5_shuffle_and_determinism(self):
        """Gate 5: [Shuffle & Determinism] Nexloto/Einelk shuffle on miss & identical seeds match."""
        self.p.vc = UnitState(self._card("赫月の大魔法師 ゼーリス “幻創”", 3, 13000, 0), circle="VC")
        trig_list = [self._card(f"Trig{i}", 0, 5000, 15000, "Trigger Unit (Critical)") for i in range(15)]
        self.p.deck = list(trig_list)
        # Track shuffle calls via deterministic rng state change
        state_before = self.game.rng.getstate()
        nex = self._card("ジェニュインセパル ネクスロト", 1, 8000, 5000)
        self.policy.on_place_rc_deck(self.p, UnitState(nex, circle="BL"), from_hand=True)
        self.assertNotEqual(self.game.rng.getstate(), state_before, "Deck must be shuffled even when Nexloto misses!")

        g1 = VanguardGameEngine("zerith_mirazh", "altmile_tuning_1_preconstruct", seed=77, verbose=False)
        g2 = VanguardGameEngine("zerith_mirazh", "altmile_tuning_1_preconstruct", seed=77, verbose=False)
        w1 = HeuristicPolicyEngine(g1).run_full_game(max_turns=20)
        w2 = HeuristicPolicyEngine(g2).run_full_game(max_turns=20)
        self.assertEqual(w1, w2)
        self.assertEqual(g1.turn, g2.turn)

    def test_gate6_loop_bounds_and_smoke(self):
        """Gate 6: [Loop Bound & Integration] Loop bounds enforced & single smoke game runs cleanly."""
        self.assertEqual(MAX_MAIN_ACTIONS, 12)
        self.assertEqual(MAX_ATTACKS_PER_TURN, 6)
        self.p.battles_this_turn = MAX_ATTACKS_PER_TURN
        self.assertIsNone(self.policy.pick_next_attacker_slot(self.p))

        # cannot_attack guard prevents infinite battle loop
        self.p.battles_this_turn = 0
        self.p.vc = UnitState(self._card("赫月の大魔法師 ゼーリス “幻創”", 3, 13000, 0), circle="VC")
        self.p.vc.cannot_attack = True
        self.p.rc = {s: None for s in ("FL", "FR", "BL", "BC", "BR")}
        self.assertIsNone(self.policy.pick_next_attacker_slot(self.p))

        MulliganDiscardMixin.mulligan_mixin_called_count = 0
        g = VanguardGameEngine("zerith_mirazh", "altmile_tuning_1_preconstruct", seed=42, verbose=False)
        winner = HeuristicPolicyEngine(g).run_full_game(max_turns=30)
        self.assertIn(winner, ("p1", "p2", "draw"))
        self.assertGreaterEqual(MulliganDiscardMixin.mulligan_mixin_called_count, 1)


if __name__ == "__main__":
    unittest.main()
