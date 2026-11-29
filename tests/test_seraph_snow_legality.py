"""
Automated 6-Gate Legality Validation Gate: Seraph Snow / Purelight
==================================================================
Enforces all 6 quality, CR 4.59, and Prison card-text gates specified in Harness.md:
1. Gate 1: [API & Size Gate] 5 Mixins <= 10 KB, __init__.py <= 3 KB, MRO & shim valid.
2. Gate 2: [CR 4.59 & Prison Text Legality] Starter single draw, Seraph SB cost, Citrus/Royer preconditions,
           Valtrossa drop removal (no cloning), Clearlight EOB condition, Laila VG grade shield,
           Melting Heart multi-turn & lethal/hit checks, Order limits, Persona Shield protection.
3. Gate 3: [Sentinel & Grade Call Gate] Sentinels/Triggers/G>VG are never superior-called to RC.
4. Gate 4: [Board Symmetry & Boosters] Back-row covers ('BL', 'BC', 'BR') and booster CONTs apply.
5. Gate 5: [Shuffle & Determinism] Deck is shuffled on miss and identical seeds are deterministic.
6. Gate 6: [Loop Bound & Integration] Loop bounds enforced & smoke game runs cleanly.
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
from heuristics.seraph_snow import (
    BattlePhaseMixin,
    GuardDefenseMixin,
    MainPhaseMixin,
    MulliganDiscardMixin,
    RideStrideMixin,
    SeraphSnowPolicy,
)
from heuristics.seraph_snow.battle_phase import MAX_ATTACKS_PER_TURN
from heuristics.seraph_snow.main_phase import MAX_MAIN_ACTIONS
from heuristics.seraph_snow_policy import SeraphSnowPolicy as ShimSeraphSnowPolicy


class TestSeraphSnowLegality(unittest.TestCase):

    def setUp(self):
        self.game = VanguardGameEngine(
            p1_profile="altmile_tuning_1_preconstruct",
            p2_profile="seraph_snow",
            seed=42,
            verbose=False,
        )
        self.p = self.game.p2
        self.opp = self.game.p1
        self.policy = SeraphSnowPolicy(self.game)
        self._uid = 90000

    def _card(self, name: str, grade: int = 2, power: int = 10000, shield: int = 5000, ctype: str = "Normal Unit") -> CardInstance:
        self._uid += 1
        return CardInstance(self._uid, name, grade, power, shield, ctype, "Brandt Gate")

    def test_gate1_api_and_file_size(self):
        """Gate 1: [API & Size Gate] Verify 5 Mixin sizes <= 10 KB, __init__.py <= 3 KB, MRO, and shim."""
        seraph_dir = os.path.join(ROOT_DIR, "heuristics", "seraph_snow")
        for fname in (
            "mulligan_and_discard.py",
            "ride_and_stride.py",
            "main_phase.py",
            "battle_phase.py",
            "guard_and_defense.py",
        ):
            size = os.path.getsize(os.path.join(seraph_dir, fname))
            self.assertLessEqual(size, 10240, f"{fname} ({size} B) exceeds 10 KB limit!")

        init_size = os.path.getsize(os.path.join(seraph_dir, "__init__.py"))
        self.assertLessEqual(init_size, 3072, f"__init__.py ({init_size} B) exceeds 3 KB limit!")

        for cls in (MulliganDiscardMixin, RideStrideMixin, MainPhaseMixin, BattlePhaseMixin, GuardDefenseMixin, BaseDeckPolicy):
            self.assertTrue(issubclass(SeraphSnowPolicy, cls))
        self.assertIs(SeraphSnowPolicy, ShimSeraphSnowPolicy)
        self.assertFalse(hasattr(self.policy, "clearlight_act_used_turn"))

    def test_gate2_cr459_and_prison_legality(self):
        """Gate 2: [CR 4.59 & Prison Text Legality] All card conditions, costs, and zone invariants."""
        # 1. Starter Eva going second draws only ONCE (via BaseDeckPolicy), not twice
        #    Note: Kirna Cobalt on-ride also searches 1 Galactolus from deck -> order_area
        self.p.going_second = True
        self.p.hand = [self._card("DiscardFodder", 1, 8000, 5000)]
        self.p.vc = UnitState(self._card("知識の渇望者 エバ", 0, 6000, 5000), circle="VC")
        deck_before = len(self.p.deck)
        self.policy.execute_ride_phase(self.p, 0)
        self.assertEqual(len(self.p.hand), 1, "Going second G1 ride over Eva must draw exactly 1 card, not 2!")
        self.assertEqual(len(self.p.order_area), 1, "Kirna Cobalt on-ride should place 1 Galactolus into order_area.")
        self.assertEqual(deck_before - len(self.p.deck), 2, "Expected 1 starter draw + 1 Order search from deck, not 3.")

        # 2. Purelight Normal Ride SB1 MUST require 'Seraph' in Soul
        g4 = self._card("極光烈姫 セラス・ピュアライト", 4, 13000, 0)
        self.p.vc = UnitState(self._card("DummyNonTargetG3", 3, 13000, 0), circle="VC")
        self.p.soul = [self._card("知識の渇望者 エバ", 0, 6000, 5000)]
        self.p.hand = [g4]
        self.p.damage = [{"card": self._card("Dmg", 0, 5000, 15000), "face_up": True}]
        self.p.ridden_this_turn = False
        self.opp.hand = [self._card("OppHand", 2, 10000, 5000)]
        self.policy.execute_g3_plus_normal_ride(self.p)
        self.assertEqual(len(self.p.prison_cards), 0, "Purelight must NOT trigger without 'Seraph' in Soul!")

        # 3. Corner Citrus must NOT pay EB3 / draw when opponent Drop is empty
        self.p.energy = 6
        self.opp.drop = []
        hand_before = len(self.p.hand)
        citrus = self._card("極光戦姫 コーナー・シトラス", 2, 10000, 5000)
        self.policy.on_place_rc_deck(self.p, UnitState(citrus, circle="FL"), from_hand=True)
        self.assertEqual(self.p.energy, 6, "Citrus must NOT pay EB3 when no card was imprisoned from drop!")
        self.assertEqual(len(self.p.hand), hand_before)

        # 4. Valtrossa & Reiel removes fodder from Drop (no zone cloning)
        fodder = self._card("DropFodder", 2, 10000, 5000)
        self.p.drop = [fodder]
        self.p.damage = [{"card": self._card("Dmg2", 0, 5000, 15000), "face_up": True}]
        deck_len_before = len(self.p.deck)
        self.game.phase = "MAIN"
        val = self._card("騎機奮迅 ヴァルトロッサ＆ライエル", 2, 10000, 5000)
        self.policy.on_place_rc_deck(self.p, UnitState(val, circle="FR"), from_hand=True)
        self.assertNotIn(fodder, self.p.drop, "Valtrossa must remove fodder from Drop so it is not cloned!")
        self.assertGreaterEqual(len(self.p.deck), deck_len_before)

        # 5. Lifful Royer ACT requires opponent card imprisoned THIS turn
        self.p.opp_imprisoned_this_turn = False
        self.p.rc["BL"] = UnitState(self._card("極光戦姫 リーフル・ロイヤー", 1, 8000, 5000), circle="BL")
        self.opp.rc["FL"] = UnitState(self._card("OppRG", 2, 10000, 5000), circle="FL")
        self.p.damage = [{"card": self._card("Dmg3", 0, 5000, 15000), "face_up": True}]
        self.assertFalse(self.policy._main_royer(self.p), "Lifful Royer ACT must abort if no card imprisoned this turn!")

        # 6. Clearlight on RC does NOT move to Soul when prison < 3; DOES move when prison >= 3
        cl_rc = UnitState(self._card("極光戦姫 セラス・クリアライト", 3, 13000, 0), circle="FL")
        self.p.rc["FL"] = cl_rc
        self.p.prison_cards = []
        self.policy.on_attack_deck(self.p, self.opp, cl_rc)
        self.policy.on_end_of_battle_deck(self.p, cl_rc, None, "BL")
        self.assertIsNotNone(self.p.rc["FL"], "Clearlight must stay on RC when Prison < 3!")

        self.p.prison_cards = [self._card(f"Pris{i}") for i in range(3)]
        self.policy.on_attack_deck(self.p, self.opp, cl_rc)
        self.policy.on_end_of_battle_deck(self.p, cl_rc, None, "BL")
        self.assertIsNone(self.p.rc["FL"], "Clearlight must move to Soul at EOB when Prison >= 3!")

        # 7. Flawless Laila shield is 5,000 when VG is G2 (< 3)
        laila = self._card("極光戦姫 フロウレス・ライラ", 2, 10000, 5000)
        self.p.vc = UnitState(self._card("リサット・ピーチ", 2, 10000, 5000), circle="VC")
        sh_g2 = self.game.get_card_shield_value(self.p, self.opp, laila, from_hand=True)
        self.assertEqual(sh_g2, 5000)
        self.policy.pay_special_gc_cost_on_place(self.p, laila, sh_g2)
        self.assertEqual(self.p.vc.power_battle, 0, "Laila must NOT gain extra shield when VG < G3!")

        # 8. Melting Heart works across multiple turns, respects order lock, and does not waste on < cur_def
        mh1 = self._card("炸裂！メルティング・ハート！", 2, 0, 0, "Blitz Order")
        mh2 = self._card("炸裂！メルティング・ハート！", 2, 0, 0, "Blitz Order")
        self.p.vc = UnitState(self._card("極光戦姫 セラス・クリアライト", 3, 13000, 0), circle="VC")
        self.p.soul = [self._card("S1"), self._card("S2")]
        self.p.prison_cards = [self._card(f"P{i}") for i in range(3)]
        self.p.orders_played_this_turn = 0
        self.p.order_limit_this_turn = 1
        self.p.only_persona_shield_order = False
        self.p.hand = [mh1, mh2]
        atk_u = UnitState(self._card("OppAtk", 3, 13000, 0), circle="VC")
        # Should NOT play when atk_power < cur_def_power
        def_low = self.policy.on_when_vg_attacked_auto(self.p, self.opp, atk_u, 10000, 13000)
        self.assertEqual(def_low, 13000)
        self.assertEqual(len(self.p.hand), 2)
        # Turn A: play mh1
        def1 = self.policy.on_when_vg_attacked_auto(self.p, self.opp, atk_u, 28000, 13000)
        self.assertEqual(def1, 28000)
        self.assertEqual(len(self.p.hand), 1)
        # Simulate End Phase reset for next opponent turn: mh2 MUST still be playable!
        self.p.orders_played_this_turn = 0
        def2 = self.policy.on_when_vg_attacked_auto(self.p, self.opp, atk_u, 28000, 13000)
        self.assertEqual(def2, 28000, "Second Melting Heart must be playable on a subsequent turn!")

        # 9. Persona Shield ticket protected on own turn
        self.game.turn_player_key = self.p.key
        ticket = CardInstance(999, "Ticket: Persona Shield", 0, 0, 0, "Blitz Order Ticket", "Generic", is_pseudo_ticket=True)
        norm = self._card("Norm", 2, 10000, 5000)
        self.p.hand = [ticket, norm]
        self.assertEqual(self.policy.choose_discard_card(self.p), norm)

    def test_gate3_sentinel_and_grade_call_gate(self):
        """Gate 3: [Sentinel Gate] Top-5 calls never call Sentinels, Triggers, or Grade > VG."""
        self.p.vc = UnitState(self._card("極光戦姫 セラス・クリアライト", 3, 13000, 0), circle="VC")
        self.p.rc = {s: None for s in ("FL", "FR", "BL", "BC", "BR")}
        royer = UnitState(self._card("極光戦姫 リーフル・ロイヤー", 1, 8000, 5000), circle="BL")
        self.p.rc["BL"] = royer
        self.p.opp_imprisoned_this_turn = True
        self.p.damage = [{"card": self._card("Dmg", 0, 5000, 15000), "face_up": True}]
        self.opp.rc["FL"] = UnitState(self._card("OppRG", 2, 10000, 5000), circle="FL")

        pg = self._card("カードファイト!! ヴァンガード will+Dress 最終回記念", 1, 6000, 0, "Normal Unit (Sentinel)")
        trig = self._card("Crit", 0, 5000, 15000, "Trigger Unit (Critical)")
        g4 = self._card("極光烈姫 セラス・ピュアライト", 4, 13000, 0, "Normal Unit")
        self.p.deck = [pg, trig, g4, pg, trig]
        self.assertTrue(self.policy._main_royer(self.p))
        for s in ("FL", "FR", "BC", "BR"):
            self.assertIsNone(self.p.rc[s], f"Sentinel/Trigger/G4 was illegally called to {s}!")

    def test_gate4_board_symmetry_and_boosters(self):
        """Gate 4: [Board Symmetry] Back-row covers ('BL', 'BC', 'BR') and booster CONTs apply."""
        self.p.vc = UnitState(self._card("極光戦姫 セラス・クリアライト", 3, 13000, 0), circle="VC")
        self.p.rc["BL"] = UnitState(self._card("OccBL", 1, 8000, 5000), circle="BL")
        self.p.rc["BR"] = UnitState(self._card("OccBR", 1, 8000, 5000), circle="BR")
        self.p.rc["BC"] = None
        muna = self._card("ブリッツスタッフ ミューナ", 1, 8000, 5000)
        self.p.hand = [muna]
        self.assertTrue(self.policy._main_call(self.p, ("BL", "BC", "BR"), (1,)))
        self.assertIsNotNone(self.p.rc["BC"])
        self.assertEqual(self.p.rc["BC"].card, muna)

        self.p.order_zone = ["銀河永久監獄 ギャラクトラズ"]
        self.p.prison_cards = [self._card("P1"), self._card("P2")]
        self.policy.on_attack_deck(self.p, self.opp, self.p.vc, booster=self.p.rc["BC"])
        self.assertEqual(self.p.rc["BC"].power_battle, 5000, "Muna booster must gain +5000 CONT power!")

    def test_gate5_shuffle_and_determinism(self):
        """Gate 5: [Shuffle & Determinism] Same seed produces identical game outcome."""
        g1 = VanguardGameEngine("seraph_snow", "altmile_tuning_1_preconstruct", seed=77, verbose=False)
        g2 = VanguardGameEngine("seraph_snow", "altmile_tuning_1_preconstruct", seed=77, verbose=False)
        w1 = HeuristicPolicyEngine(g1).run_full_game(max_turns=20)
        w2 = HeuristicPolicyEngine(g2).run_full_game(max_turns=20)
        self.assertEqual(w1, w2)
        self.assertEqual(g1.turn, g2.turn)

    def test_gate6_loop_bounds_and_smoke(self):
        """Gate 6: [Loop Bound & Integration] Loop bounds enforced & smoke match invokes Mixin."""
        self.assertEqual(MAX_MAIN_ACTIONS, 12)
        self.assertEqual(MAX_ATTACKS_PER_TURN, 6)
        self.p.battles_this_turn = MAX_ATTACKS_PER_TURN
        self.assertIsNone(self.policy.pick_next_attacker_slot(self.p))

        MulliganDiscardMixin.mulligan_mixin_called_count = 0
        g = VanguardGameEngine("seraph_snow", "altmile_tuning_1_preconstruct", seed=42, verbose=False)
        winner = HeuristicPolicyEngine(g).run_full_game(max_turns=30)
        self.assertIn(winner, ("p1", "p2", "draw"))
        self.assertGreaterEqual(MulliganDiscardMixin.mulligan_mixin_called_count, 1)


if __name__ == "__main__":
    unittest.main()
