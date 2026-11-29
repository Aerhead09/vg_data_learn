"""
Deterministic Mechanic Unit Tests for Varga Dragres "Tensei" (DZ-BT17).
Verifies every card ability, cost guard, resource causality, and CR 4.59 rule fix
using isolated PlayerState fixtures (zero 30-turn Monte Carlo runs).
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.engine import VanguardGameEngine
from core.models import CardInstance, UnitState
from core.orchestrator import HeuristicPolicyEngine


def _card(
    uid: str,
    name: str,
    grade: int = 2,
    power: int = 10000,
    shield: int = 5000,
    card_type: str = "Normal Unit",
    is_sentinel: bool = False,
) -> CardInstance:
    ct = f"{card_type} (Sentinel)" if is_sentinel and "Sentinel" not in card_type else card_type
    return CardInstance(
        uid=uid,
        name=name,
        base_grade=grade,
        base_power=power,
        base_shield=shield,
        card_type=ct,
        clan_nation="Dragon Empire",
    )


class TestVargaMechanics(unittest.TestCase):
    def setUp(self):
        self.game = VanguardGameEngine("varga_tensei", "altmile_tuning_1_preconstruct", seed=42, verbose=False)
        self.orch = HeuristicPolicyEngine(self.game)
        self.p = self.game.p1
        self.opp = self.game.p2
        self.pol = self.orch.policy_for(self.p)
        self.p.rc = {k: None for k in self.p.rc}
        self.opp.rc = {k: None for k in self.opp.rc}
        self.p.drop = []
        self.p.bind = []
        self.p.soul = []
        self.p.damage = []
        self.p.hand = []

    def _set_g3_varga_vc(self, p=None):
        tgt = p or self.p
        vg = _card("vg_varga", "無双の羅刹竜 ヴァルガ・ドラグレス “天醒”", grade=3, power=13000, shield=0)
        tgt.vc = UnitState(vg, "VC")
        return vg

    def test_01_persona_ride_and_ridden_this_turn_guard(self):
        vg = self._set_g3_varga_vc()
        pr_copy = _card("pr1", "無双の羅刹竜 ヴァルガ・ドラグレス “天醒”", grade=3, power=13000, shield=0)
        self.p.hand = [pr_copy]
        self.p.deck = [_card("d1", "Filler", grade=1)]
        self.p.ridden_this_turn = False
        self.p.persona_ride_active = False

        self.pol.execute_g3_plus_normal_ride(self.p)
        self.assertTrue(self.p.persona_ride_active)
        self.assertTrue(self.p.ridden_this_turn)
        self.assertIn(vg, self.p.soul)
        self.assertEqual(len(self.p.hand), 1)  # Drew 1

        # Second call in same turn must NOT ride again
        pr_copy2 = _card("pr2", "無双の羅刹竜 ヴァルガ・ドラグレス “天醒”", grade=3, power=13000, shield=0)
        self.p.hand.append(pr_copy2)
        self.pol.execute_g3_plus_normal_ride(self.p)
        self.assertIn(pr_copy2, self.p.hand)

    def test_02_gojo_turn1_preserves_soul_and_on_place_triggers_from_any_zone(self):
        # Turn 1: VG is G1, soul has 1 card -> Gojo must NOT pay SB1 to stand on Turn 1
        self.p.vc = UnitState(_card("vg1", "ブレイズザンバー・ドラゴン “灯焔”", grade=1, power=8000), "VC")
        varga_soul = _card("vs1", "無双の羅刹竜 ヴァルガ・ドラグレス “天醒”", grade=3, power=13000, shield=0)
        self.p.soul = [varga_soul]
        gojo = _card("g1", "ドラゴンモンク ゴジョー", grade=1, power=8000)
        self.p.drop = [gojo]
        self.p.deck = [_card(f"dk{i}", f"Deck{i}", grade=1) for i in range(5)]

        self.pol.on_ride_deck_discard(self.p, gojo)
        self.assertIn(varga_soul, self.p.soul)
        self.assertIsNotNone(self.p.rc["BL"])
        self.assertTrue(self.p.rc["BL"].rested)

        # Varga [ACT] reviving Gojo from Drop must trigger Gojo On-Place Draw 1 / Discard 1
        self._set_g3_varga_vc()
        self.p.rc["BL"] = None
        gojo2 = _card("g2", "ドラゴンモンク ゴジョー", grade=1, power=8000)
        fodder = _card("fod", "ドラグリッター ナビーラ", grade=2, power=10000)
        self.p.hand = [fodder]
        self.p.drop = [gojo2]
        self.p.damage = [{"card": _card("dm1", "Dmg1", grade=0), "face_up": True}]
        self.p.varga_act_used_turn = False

        self.assertTrue(self.pol._main_varga_act(self.p))
        self.assertIsNotNone(self.p.rc["BL"])
        self.assertEqual(self.p.rc["BL"].card, gojo2)
        self.assertIn(fodder, self.p.drop)  # Discarded via Gojo On-Place [AUTO]

    def test_03_varga_act_does_not_bind_without_valid_revive(self):
        self._set_g3_varga_vc()
        varga_soul = _card("vs", "無双の羅刹竜 ヴァルガ・ドラグレス “天醒”", grade=3, power=13000, shield=0)
        self.p.soul = [varga_soul]
        self.p.drop = [_card("sh", "燼華のドラグリッター シュウラ", grade=2, power=10000)]
        self.p.damage = []  # Damage 0 -> cannot revive G2!

        self.assertFalse(self.pol._main_varga_act(self.p))
        self.assertIn(varga_soul, self.p.soul)
        self.assertEqual(len(self.p.bind), 0)

    def test_04_rokusei_revived_by_varga_act_disables_opponent_intercept(self):
        self._set_g3_varga_vc()
        self.p.soul = [_card("vs", "無双の羅刹竜 ヴァルガ・ドラグレス “天醒”", grade=3, power=13000, shield=0)]
        rok = _card("rok", "猛炎の武僧 ロクセイ", grade=1, power=8000)
        self.p.drop = [rok]
        self.p.damage = [{"card": _card("dm1", "Dmg1", grade=0), "face_up": True}]
        self.opp.cannot_intercept_this_turn = False

        self.assertTrue(self.pol._main_varga_act(self.p))
        self.assertTrue(self.opp.cannot_intercept_this_turn)

    def test_05_varga_attack1_no_restand_if_cb_not_paid(self):
        self._set_g3_varga_vc()
        self._set_g3_varga_vc(self.opp)
        self.p.damage = []  # 0 CB
        self.p.varga_cb_reduction_turn = False
        self.p.varga_attacks_this_turn = 0
        self.p.vc.rested = True

        self.pol.on_attack_deck(self.p, self.opp, self.p.vc)
        self.assertFalse(getattr(self.p, "varga_auto_restand_armed", False))

        self.pol.on_end_of_battle_deck(self.p, self.p.vc, None, "BC")
        self.assertTrue(self.p.vc.rested, "Varga must NOT restand without paying Attack #1 CB1!")
        self.assertEqual(self.p.vc.power_turn, 0)

    def test_06_rokusei_requires_actual_front_row_retire_in_same_column(self):
        self._set_g3_varga_vc()
        self._set_g3_varga_vc(self.opp)
        self.p.damage = [{"card": _card("dm1", "Dmg1", grade=0), "face_up": True}]
        self.p.deck = [_card(f"dk{i}", f"Deck{i}", grade=1) for i in range(5)]
        rok_bl = _card("rok_bl", "猛炎の武僧 ロクセイ", grade=1, power=8000)
        rok_br = _card("rok_br", "猛炎の武僧 ロクセイ", grade=1, power=8000)
        self.p.rc["BL"] = UnitState(rok_bl, "BL")
        self.p.rc["BR"] = UnitState(rok_br, "BR")
        # Only FR on our side (or opp.FL) has a unit; FL and opp.FR are BOTH empty!
        self.p.rc["FR"] = UnitState(_card("f1", "Dummy", grade=2, power=10000), "FR")

        self.pol.on_attack_deck(self.p, self.opp, self.p.vc)
        # BL column (our FL & opp FR) had NO retire -> Rokusei on BL must stay & NOT draw!
        self.assertIsNotNone(self.p.rc["BL"])
        # BR column (our FR retired) -> Rokusei on BR retires & draws 1!
        self.assertIsNone(self.p.rc["BR"])
        self.assertEqual(len(self.p.hand), 1)

    def test_07_dinofest_column_mirror_and_non_unit_filter(self):
        self._set_g3_varga_vc()
        self._set_g3_varga_vc(self.opp)
        dino_bc = UnitState(_card("dbc", "祭砲竜 ディノフェスト", grade=1, power=8000), "BC")
        self.p.rc["BC"] = dino_bc
        # Opp BC occupied -> boosting VC must NOT gain +5000 even if opp FR is empty
        self.opp.rc["BC"] = UnitState(_card("obc", "OppBooster", grade=1, power=8000), "BC")
        self.pol.on_attack_deck(self.p, self.opp, self.p.vc, booster=dino_bc)
        self.assertEqual(dino_bc.power_battle, 0)

        # Opp BC empty -> boosting VC DOES gain +5000 (opp VC is not a Rear-Guard)
        self.opp.rc["BC"] = None
        self.pol.on_attack_deck(self.p, self.opp, self.p.vc, booster=dino_bc)
        self.assertEqual(dino_bc.power_battle, 5000)

        # FL booster Dinofest (on BL) faces opp FR/BR; if opp BR is occupied, no +5000
        fl_u = UnitState(_card("fl_u", "Attacker", grade=2, power=10000), "FL")
        dino_bl = UnitState(_card("dbl", "祭砲竜 ディノフェスト", grade=1, power=8000), "BL")
        self.p.rc["FL"] = fl_u
        self.p.rc["BL"] = dino_bl
        self.opp.rc["FR"] = None
        self.opp.rc["BR"] = UnitState(_card("obr", "OppBack", grade=1, power=8000), "BR")
        self.pol.on_attack_deck(self.p, self.opp, fl_u, booster=dino_bl)
        self.assertEqual(dino_bl.power_battle, 0)

        # Dinofest EOB must NOT pick G3 Normal Order (煌結晶) as a "unit grade 2+"
        reg = _card("reg", "煌結晶", grade=3, power=0, shield=0, card_type="Normal Order (Regalis Piece)")
        self.p.deck = [reg] + [_card(f"dk{i}", f"G1_{i}", grade=1, power=8000) for i in range(4)]
        self.p.opp_rgs_retired_this_turn = 1
        self.pol.on_end_of_battle_deck(self.p, fl_u, dino_bl, "BL")
        self.assertNotIn(reg, self.p.hand)

    def test_08_fugan_varga_condition_nabilla_crit_and_misbah_soul(self):
        # Fugan must NOT +5k or retire+draw when VG is not G3+ Varga
        self.p.vc = UnitState(_card("non_v", "Other G3", grade=3, power=13000, shield=0), "VC")
        fugan = UnitState(_card("fug", "ボルダーアクス・ドラゴン “斧巌”", grade=2, power=10000), "FL")
        self.p.rc["FL"] = fugan
        self.pol.on_attack_deck(self.p, self.opp, fugan)
        self.assertEqual(fugan.power_battle, 0)
        self.pol.on_end_of_battle_deck(self.p, fugan, None, "BL")
        self.assertIsNotNone(self.p.rc["FL"])

        # Nabilla checks get_unit_crit (crit_turn=1 -> crit 2) vs PG
        self._set_g3_varga_vc()
        nab = _card("nab", "ドラグリッター ナビーラ", grade=2, power=10000)
        pg = _card("pg", "ワイバーンガード バリィ", grade=1, power=6000, shield=0, is_sentinel=True)
        self.p.drop = [nab]
        self.p.hand = [pg]
        self.p.damage = [{"card": _card(f"d{i}", f"D{i}", grade=0), "face_up": True} for i in range(3)]
        atk_u = UnitState(_card("ovg", "Opp VG", grade=3, power=13000, shield=0), "VC")
        atk_u.crit_turn = 1  # Total crit = 2 (crit_battle is 0)
        new_def = self.pol.on_when_vg_attacked_auto(self.p, self.opp, atk_u, 23000, 13000)
        self.assertEqual(new_def, 13000, "Nabilla should save itself when PG handles crit 2+ attack!")
        self.assertIn(nab, self.p.drop)

        # Misbah GC SB1 preserves Varga in Soul
        varga_s = _card("vs", "無双の羅刹竜 ヴァルガ・ドラグレス “天醒”", grade=3, power=13000, shield=0)
        other_s = _card("os", "ヴァージルア", grade=0, power=6000)
        self.p.soul = [varga_s, other_s]
        self.p.energy = 0
        misbah = _card("mis", "ドラグリッター ミスバーフ", grade=0, power=5000, shield=5000, card_type="Trigger Unit (Draw)")
        self.pol.pay_special_gc_cost_on_place(self.p, misbah, 20000)
        self.assertIn(varga_s, self.p.soul)
        self.assertNotIn(other_s, self.p.soul)


if __name__ == "__main__":
    unittest.main()
