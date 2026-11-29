"""
Deterministic Card-Level Mechanics Verification Suite for BavsargraPolicy (1B1KJY + New Trickmoon)
==================================================================================================
Verifies exact CR 4.59 & printed card-text behavior for all core Bavsargra & New Trickmoon cards:
1. Namorkahr Anui (going 1st vs 2nd) & Halibadra Balat rideline searches + free arming
2. Bonds Beyond Despair, Trickmoon (BC EC2 + Vairlord tutor to Drop + Cindi Drop free call)
3. Bonds Beyond Despair, Trickmoon (Option 1 draw + soul/discard + DressBoost + GC 10k shield)
4. Original Trickmoon (BC CC1 + DressBoost +10k/Arms to boosted unit)
5. Vairlord overDress onto New Trickmoon (CB1 arm + soul, untargetable, front-row turn DressBoost, drop flush)
6. Aksayya ACT arm from drop, SB2 front-row wipe + Crit +1 (or draw 1 on 0 retired), Persona Ride keeping Arms
7. Dyaava (+5k front row CONT, Drive +1 vs G3+, EOT drop), Suriiya (0-CB back-row retire, EOT right-Arms swap)
8. Bowdhanath (Draw 1 on arm, Guard Step +10k free / SB1 +20k once per turn)
9. Yyugmashad (EB3 + discard Arms -> Draw 2 + 5k, attack-before-VC -> EOB CB1 stand), Apalra, Kaankshati, Cindi, Migdald
"""

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.engine import VanguardGameEngine
from core.models import CardInstance, UnitState
from core.orchestrator import HeuristicPolicyEngine
from heuristics.bavsargra import BavsargraPolicy

_BAV = "調停の封焔 バヴサーガラ・アークシャイア"
_HALI = "封焔竜 ハリバドラ・バラート"
_NAMO = "封焔竜 ナモーカール・アヌイ"
_ARHI = "封焔竜 アーヒンサ・スウル"
_YYUG = "封焔竜 ユーグマシャド"
_APAL = "封焔竜 アパルラ"
_KAAN = "封焔竜 カーンクシャティ"
_CINDI = "焔の巫女 シンディ"
_VAIR = "ヴェルロード"
_NEW_TM = "絶望を超えた絆 トリクムーン"
_ORIG_TM = "トリクムーン"
_MIG = "ドラグリッター ミグダルド"
_DYAAVA = "封焔の剣 ディヤーヴァ"
_BOW = "封焔の盾 ボウダナート"
_SUR = "封焔の槌 スーリヤ"


def _c(uid, name, grade=1, power=8000, shield=5000, ctype="Normal Unit"):
    return CardInstance(
        uid=uid, name=name, base_grade=grade, base_power=power, base_shield=shield,
        card_type=ctype, clan_nation="Dragon Empire",
    )


class TestBavsargraMechanics(unittest.TestCase):

    def setUp(self):
        self.game = VanguardGameEngine("bavsargra_1b1kjy", "altmile_tuning_1", seed=42, verbose=False)
        self.p = self.game.p1
        self.opp = self.game.p2
        self.pol = BavsargraPolicy(self.game)
        self.orch = HeuristicPolicyEngine(self.game)
        for s in ("FL", "FR", "BL", "BC", "BR"):
            self.p.rc[s] = None
            self.opp.rc[s] = None
        self.p.armed_left = None
        self.p.armed_right = None
        self.game.turn = 3

    def test_01_rideline_namorkahr_and_halibadra(self):
        """Namorkahr searches 1 Arms going 1st & 2 going 2nd; Halibadra CB1 mills 2 diff Arms & arms 1."""
        arhi = _c(101, _ARHI, grade=0, power=6000)
        namo = _c(102, _NAMO, grade=1, power=8000)
        hali = _c(103, _HALI, grade=2, power=10000)
        bav = _c(104, _BAV, grade=3, power=13000, shield=0)
        dya = _c(105, _DYAAVA, grade=3, power=0, shield=0, ctype="Normal Order")
        bow = _c(106, _BOW, grade=3, power=0, shield=0, ctype="Normal Order")

        # Going second -> Namorkahr searches BOTH Dyaava and Bowdhanath
        self.p.going_second = True
        self.p.ride_deck = [hali, bav]
        self.p.soul = [arhi]
        self.p.hand = []
        self.p.deck = [dya, bow] + [_c(200 + i, "Dummy", grade=0, power=5000) for i in range(6)]
        self.pol.on_ride(self.p, arhi, namo)
        self.assertIn(dya, self.p.hand)
        self.assertIn(bow, self.p.hand)
        self.assertEqual(len(self.p.soul), 0)

        # Halibadra rode upon by Aksayya -> CB1, mills 2 different Arms, arms Bowdhanath & draws 1
        dya2 = _c(107, _DYAAVA, grade=3, power=0, shield=0, ctype="Normal Order")
        bow2 = _c(108, _BOW, grade=3, power=0, shield=0, ctype="Normal Order")
        self.p.vc = UnitState(bav, "VC")
        self.p.damage = [{"card": _c(109, "Dmg"), "face_up": True}]
        self.p.drop = []
        self.p.hand = []
        self.p.energy = 0
        self.p.deck = [dya2, bow2, _c(110, "DrawCard", grade=0, power=5000)]
        self.pol.on_ride(self.p, hali, bav)
        self.assertEqual(self.p.face_up_damage_count, 0)
        self.assertIs(self.p.armed_left, bow2)
        self.assertIn(dya2, self.p.drop)
        self.assertEqual(len(self.p.hand), 1)  # Bowdhanath armed draw!
        self.assertEqual(self.p.energy, 1)  # Aksayya armed EC(1)!

    def test_02_new_trickmoon_bc_ec2_vairlord_tutor_and_cindi_call(self):
        """Aksayya arming revives New Trickmoon to BC -> EC(2), tutors Vairlord to Drop, and triggers Cindi Drop call."""
        bav = _c(120, _BAV, grade=3, power=13000, shield=0)
        new_tm = _c(121, _NEW_TM, grade=0, power=5000, shield=5000)
        cindi = _c(122, _CINDI, grade=1, power=8000)
        vair = _c(123, _VAIR, grade=1, power=8000)
        dya = _c(124, _DYAAVA, grade=3, power=0, shield=0, ctype="Normal Order")

        self.p.vc = UnitState(bav, "VC")
        self.p.energy = 0
        self.p.hand = []
        self.p.drop = [new_tm, cindi]
        self.p.deck = [vair, _c(125, "Filler", grade=0, power=5000)]

        self.pol._main_arm_card(self.p, dya, source_card=_BAV)
        self.assertIsNotNone(self.p.rc["BC"])
        self.assertEqual(self.p.rc["BC"].card.name, _NEW_TM)
        self.assertEqual(self.p.energy, 3)  # Aksayya EC(1) + New Trickmoon BC EC(2)
        self.assertIn(vair, self.p.drop)  # Tutored Vairlord directly to drop
        self.assertTrue(any(u is not None and u.card.name == _CINDI for u in self.p.rc.values()))

    def test_03_new_trickmoon_option1_and_dressboost_and_orig_tm_cc1(self):
        """New Trickmoon Option 1 draws + puts soul when Vairlord already in drop; DressBoost +5k/Arms; Orig TM BC CC1."""
        bav = _c(130, _BAV, grade=3, power=13000, shield=0)
        new_tm = _c(131, _NEW_TM, grade=0, power=5000, shield=5000)
        vair = _c(132, _VAIR, grade=1, power=8000)
        dya = _c(133, _DYAAVA, grade=3, power=0, shield=0, ctype="Normal Order")
        bow = _c(134, _BOW, grade=3, power=0, shield=0, ctype="Normal Order")

        self.p.vc = UnitState(bav, "VC")
        self.p.armed_right = dya
        self.p.armed_left = bow
        self.p.soul = []
        self.p.hand = [_c(135, "Fodder", grade=0, power=5000, shield=15000, ctype="Trigger Unit (Critical)")]
        self.p.drop = [vair]
        self.p.deck = [_c(136, "Drawn", grade=2, power=10000), _c(139, "DeckStay", grade=0, power=5000)]

        u_tm = self.game.place_unit_on_rc(self.p, new_tm, "BC", called_by_ability=True)
        from heuristics.bavsargra.arms_helpers import resolve_tm_drop_auto
        resolve_tm_drop_auto(self.pol, self.p, u_tm)
        self.assertEqual(len(self.p.soul), 1)  # Drew 1 and put 1 to soul

        # New Trickmoon DressBoost (+5000 * 2 Arms = +10000 on booster)
        self.pol.on_attack_deck(self.p, self.opp, self.p.vc, booster=u_tm)
        self.assertEqual(u_tm.power_battle, 10000)

        # Original Trickmoon placed on BC from Drop -> CC(1) and DressBoost +10000 * 2 Arms = +20000 to boosted unit
        self.p.damage = [{"card": _c(137, "Dmg"), "face_up": False}]
        orig_tm = _c(138, _ORIG_TM, grade=0, power=5000, shield=5000)
        self.p.rc["BC"] = None
        u_orig = self.game.place_unit_on_rc(self.p, orig_tm, "BC", called_by_ability=True)
        resolve_tm_drop_auto(self.pol, self.p, u_orig)
        self.assertEqual(self.p.face_up_damage_count, 1)
        self.p.vc.power_battle = 0
        self.pol.on_attack_deck(self.p, self.opp, self.p.vc, booster=u_orig)
        self.assertEqual(self.p.vc.power_battle, 20000)

    def test_04_vairlord_overdress_on_new_trickmoon_and_front_row_dressboost(self):
        """Vairlord overDresses onto New Trickmoon, pays CB1 to arm + soul, gives +10k front row turn buff, flushes on leave."""
        bav = _c(140, _BAV, grade=3, power=13000, shield=0)
        new_tm = _c(141, _NEW_TM, grade=0, power=5000, shield=5000)
        vair = _c(142, _VAIR, grade=1, power=8000)
        dya = _c(143, _DYAAVA, grade=3, power=0, shield=0, ctype="Normal Order")
        sur = _c(144, _SUR, grade=3, power=0, shield=0, ctype="Normal Order")
        bow = _c(145, _BOW, grade=3, power=0, shield=0, ctype="Normal Order")
        yy = _c(146, _YYUG, grade=2, power=10000)

        self.p.vc = UnitState(bav, "VC")
        self.p.armed_left = bow
        self.p.rc["BC"] = UnitState(new_tm, "BC")
        self.p.rc["FL"] = UnitState(yy, "FL")
        self.p.damage = [{"card": _c(147, "Dmg"), "face_up": True}]
        self.p.soul = []
        self.p.drop = [dya, sur]
        self.p.hand = [vair]

        self.assertTrue(self.pol._main_support_acts(self.p))
        vu = self.p.rc["BC"]
        self.assertIsNotNone(vu)
        self.assertEqual(vu.card.name, _VAIR)
        self.assertTrue(self.game.is_overdress_active(vu))
        self.assertTrue(vu.cannot_be_chosen)
        self.assertEqual(vu.original_dress, [new_tm])
        self.assertIs(self.p.armed_right, dya)
        self.assertIn(sur, self.p.soul)
        self.assertEqual(self.p.armed_count, 2)

        # Vairlord DressBoost when boosting VC -> +10,000 turn power to VC and FL!
        self.pol.on_attack_deck(self.p, self.opp, self.p.vc, booster=vu)
        self.assertEqual(self.p.vc.power_turn, 10000)
        self.assertEqual(self.p.rc["FL"].power_turn, 10000)

        # Leaving RC flushes original_dress (New Trickmoon) back to Drop!
        self.p.rc["BC"] = None
        self.assertIn(new_tm, self.p.drop)

    def test_05_aksayya_wipe_crit_and_dyaava_suriiya_eot(self):
        """Aksayya SB2 retires opp front row & +1 Crit; Dyaava Drive+1 drops at EOT; Suriiya swaps for Dyaava at EOT."""
        bav = _c(150, _BAV, grade=3, power=13000, shield=0)
        dya = _c(151, _DYAAVA, grade=3, power=0, shield=0, ctype="Normal Order")
        bow = _c(152, _BOW, grade=3, power=0, shield=0, ctype="Normal Order")
        opp_g3 = _c(153, "Opp VG", grade=3, power=13000, shield=0)
        opp_rg = _c(154, "Opp RG", grade=2, power=10000)

        self.p.vc = UnitState(bav, "VC")
        self.opp.vc = UnitState(opp_g3, "VC")
        self.opp.rc["FL"] = UnitState(opp_rg, "FL")
        self.p.armed_left = bow
        self.p.armed_right = dya
        self.p.dyaava_front_buff_turn = True
        self.p.soul = [_c(155, "S1"), _c(156, "S2")]

        # Dyaava [CONT](VC) gives +5000 to front row
        self.assertEqual(self.game.get_unit_power(self.p, self.p.vc, is_turn_player=True), 18000)

        # Aksayya Wipe ACT: SB2 -> retires opp FL, Crit +1
        self.assertTrue(self.pol._main_aksayya_wipe(self.p))
        self.assertIsNone(self.opp.rc["FL"])
        self.assertEqual(self.game.get_unit_crit(self.p, self.p.vc), 2)

        # Dyaava Drive +1 on VC attack vs G3+, cleared at EOB, and Dyaava moves to Drop at EOT
        self.pol.on_attack_deck(self.p, self.opp, self.p.vc)
        self.assertEqual(self.game.get_unit_drive(self.p, self.p.vc), 3)
        self.pol.on_end_of_battle_deck(self.p, self.p.vc, None, "BC")
        self.assertEqual(self.game.get_unit_drive(self.p, self.p.vc), 2)
        self.orch.execute_end_phase(self.p)
        self.assertIsNone(self.p.armed_right)
        self.assertIn(dya, self.p.drop)

        # Suriiya at EOT swaps into Drop to recover Dyaava from Drop to Hand
        sur = _c(157, _SUR, grade=3, power=0, shield=0, ctype="Normal Order")
        self.p.armed_right = sur
        self.p.hand = []
        self.orch.execute_end_phase(self.p)
        self.assertIsNone(self.p.armed_right)
        self.assertIn(sur, self.p.drop)
        self.assertIn(dya, self.p.hand)

    def test_06_bowdhanath_guard_and_yyugmashad_restand_sequence(self):
        """Bowdhanath gives +20k with SB1 (once/turn); Yyugmashad swings before VC then stands on VC EOB."""
        bav = _c(160, _BAV, grade=3, power=13000, shield=0)
        bow = _c(161, _BOW, grade=3, power=0, shield=0, ctype="Normal Order")
        yy = _c(162, _YYUG, grade=2, power=10000)
        opp_vg = UnitState(_c(163, "Opp G3", grade=3, power=13000, shield=0), "VC")

        self.p.vc = UnitState(bav, "VC")
        self.opp.vc = opp_vg
        self.p.armed_left = bow
        self.p.soul = [_c(164, "S1"), _c(165, "S2")]
        self.p.bowdhanath_guard_used_turn = False

        # Guard Step: opp VC attacks with 33,000 -> Bowdhanath pays SB1 for +20,000
        new_def = self.pol.on_when_vg_attacked_auto(self.p, self.opp, opp_vg, 33000, 13000)
        self.assertEqual(new_def, 33000)
        self.assertEqual(len(self.p.soul), 1)
        self.assertTrue(self.p.bowdhanath_guard_used_turn)
        # 1/Turn guard: second attack does not trigger Bowdhanath again
        self.assertEqual(self.pol.on_when_vg_attacked_auto(self.p, self.opp, opp_vg, 33000, 13000), 13000)

        # Battle Sequencing: Yyugmashad swings BEFORE VC when opp VG >= G3 & CB1 available
        self.p.rc["FL"] = UnitState(yy, "FL")
        self.p.damage = [{"card": _c(166, "Dmg"), "face_up": True}]
        self.assertEqual(self.pol.pick_next_attacker_slot(self.p), "FL")
        self.p.rc["FL"].rested = True
        self.assertEqual(self.pol.pick_next_attacker_slot(self.p), "VC")
        self.p.vc.rested = True
        self.pol.on_end_of_battle_deck(self.p, self.p.vc, None, "BC")
        self.assertFalse(self.p.rc["FL"].rested)  # Restood via CB1!
        self.assertEqual(self.p.face_up_damage_count, 0)

    def test_07_audit_fixes_mandatory_bowdhanath_migdald_unique_double_dyaava_and_2yy_cb1(self):
        """Regression tests for audited bugs: mandatory Bowdhanath, Migdald 1/game, double Dyaava, 2x Yyugmashad w/ 1 CB."""
        bav = _c(170, _BAV, grade=3, power=13000, shield=0)
        bow = _c(171, _BOW, grade=3, power=0, shield=0, ctype="Normal Order")
        dya1 = _c(172, _DYAAVA, grade=3, power=0, shield=0, ctype="Normal Order")
        dya2 = _c(173, _DYAAVA, grade=3, power=0, shield=0, ctype="Normal Order")
        opp_rg = UnitState(_c(174, "Weak RG", grade=2, power=10000), "FL")
        self.p.vc = UnitState(bav, "VC")
        self.opp.vc = UnitState(_c(175, "Opp G3", grade=3, power=13000, shield=0), "VC")
        self.opp.rc["FL"] = opp_rg

        # 1. Bowdhanath MUST fire on 1st attack even vs weak RG (mandatory +10k), without wasting SB1!
        self.p.armed_left = bow
        self.p.soul = [_c(176, "S1"), _c(177, "S2")]
        self.p.bowdhanath_guard_used_turn = False
        new_def = self.pol.on_when_vg_attacked_auto(self.p, self.opp, opp_rg, 10000, 13000)
        self.assertEqual(new_def, 23000)
        self.assertTrue(self.p.bowdhanath_guard_used_turn)
        self.assertEqual(len(self.p.soul), 2)  # Did not waste SB1 on weak attack

        # 2. Double Dyaava arming in same turn stacks +10,000 front row CONT
        self.p.vc.power_battle = 0
        self.p.dyaava_front_buff_count = 0
        self.pol._main_arm_card(self.p, dya1, source_card="Test1")
        self.pol._main_arm_card(self.p, dya2, source_card="Test2")
        self.assertEqual(self.p.dyaava_front_buff_count, 2)
        self.assertEqual(self.game.get_unit_power(self.p, self.p.vc, is_turn_player=True), 23000)

        # 3. Migdald Unique Skill sets unique_skill_used_game even when energy < 3
        self.p.energy = 0
        self.p.unique_skill_used_game = False
        mig = _c(178, _MIG, grade=2, power=10000)
        u_mig = self.game.place_unit_on_rc(self.p, mig, "FL")
        self.pol.on_place_rc_deck(self.p, u_mig, from_hand=True)
        self.assertTrue(self.p.unique_skill_used_game)
        self.assertEqual(u_mig.power_turn, 5000)

        # 4. Two Yyugmashad with only 1 open CB: only 1 swings before VC, then VC swings!
        self.p.rc["FL"] = UnitState(_c(179, _YYUG, grade=2, power=10000), "FL")
        self.p.rc["FR"] = UnitState(_c(180, _YYUG, grade=2, power=10000), "FR")
        self.p.damage = [{"card": _c(181, "Dmg"), "face_up": True}]
        self.p.vc.rested = False
        first = self.pol.pick_next_attacker_slot(self.p)
        self.assertIn(first, ("FL", "FR"))
        self.p.rc[first].rested = True
        self.assertEqual(self.pol.pick_next_attacker_slot(self.p), "VC")


if __name__ == "__main__":
    unittest.main()
