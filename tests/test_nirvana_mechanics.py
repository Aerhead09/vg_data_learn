"""
Deterministic Card-Level Mechanics Verification Suite for NirvanaPolicy (266KX6)
==============================================================================
Verifies exact CR 4.59 & printed card-text behavior for all key Nirvana Bagarvan cards:
1. Rino & Reiyu rideline searches (+ mandatory shuffle)
2. Ars Vairina & Blessia on-discard triggers
3. Nirvana ACT revive + Cindi Drop auto-call + Cindi ACT soul-recovery
4. Ars Vairina X-overDress Drop vacuum (suppressing originalDress AUTOs) + restood Crit + EOT retire
5. Stravairina X-overDress CONT + Persona Ride multi-stand + 5-dress board wipe
6. Mirrors Vairina & Baur Vairina X-overDress attack skills (CC/Draw & RC Drive Check)
7. Aparajea & Argneas on-become-originalDress AUTOs (Draw + untargetable & SB1 -> CC1)
8. Trickstar & Suendi originalDress Guard (+10,000 Shield on lethal attack)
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
from heuristics.nirvana import NirvanaPolicy

_NIRV = "天輪神竜 ニルヴァーナ・バガヴァーン"
_RINO = "巡り逢う焔の巫女 リノ"
_REIYU = "祈り紡ぐ焔の巫女 レイユ"
_EGG = "サンライト・エッグ"
_ARS = "武装裁刃 アルスヴェルリーナ"
_STRA = "武装焔聖剣 ストラヴェルリーナ"
_BAUR = "武装烈砲 バウルヴェルリーナ"
_MIR = "武装鏡鳴 ミラズヴェルリーナ"
_APA = "焔天の装裂竜 アパラジア"
_ARG = "装穿竜 アルグネアス"
_CINDI = "焔の巫女 シンディ"
_BLESS = "焔の巫女 ブレシア"
_TS = "トリクスタ＆スエンディ"


def _c(uid, name, grade=1, power=8000, shield=5000, ctype="Normal Unit"):
    return CardInstance(
        uid=uid,
        name=name,
        base_grade=grade,
        base_power=power,
        base_shield=shield,
        card_type=ctype,
        clan_nation="Dragon Empire",
    )


class TestNirvanaMechanics(unittest.TestCase):

    def setUp(self):
        self.game = VanguardGameEngine("nirvana_266kx6", "altmile_tuning_1", seed=42, verbose=False)
        self.p = self.game.p1
        self.opp = self.game.p2
        self.pol = NirvanaPolicy(self.game)
        self.orch = HeuristicPolicyEngine(self.game)
        for s in ("FL", "FR", "BL", "BC", "BR"):
            self.p.rc[s] = None
            self.opp.rc[s] = None
        self.game.turn = 3

    def test_01_rino_and_reiyu_rideline_searches(self):
        """Rino searches Trickstar & Suendi; Reiyu SB1 looks top 7 for Blaze Maiden/Talisman/Prayer Dragon."""
        egg = _c(101, _EGG, grade=0, power=6000)
        rino = _c(102, _RINO, grade=1, power=8000)
        reiyu = _c(103, _REIYU, grade=2, power=10000)
        nirv = _c(104, _NIRV, grade=3, power=13000, shield=0)
        ts = _c(105, _TS, grade=0, power=5000)
        ars = _c(106, _ARS, grade=3, power=13000, shield=0)

        self.p.ride_deck = [reiyu, nirv]
        self.p.hand = []
        self.p.deck = [_c(200 + i, "Dummy", grade=0, power=5000) for i in range(10)] + [ts]
        self.pol.on_ride(self.p, egg, rino)
        self.assertIn(ts, self.p.hand)

        # Reiyu rode upon by G3 Nirvana
        self.p.soul = [egg, rino]
        self.p.hand = []
        self.p.deck = [ars] + [_c(300 + i, "Dummy", grade=0, power=5000) for i in range(10)]
        self.pol.on_ride(self.p, reiyu, nirv)
        self.assertIn(ars, self.p.hand)
        self.assertEqual(len(self.p.soul), 1)  # Paid SB1

    def test_02_ars_and_blessia_on_discard_triggers(self):
        """Discarding Ars moves self to Soul & mills Talisman; discarding Blessia with EB3 searches X-overDress."""
        ars = _c(110, _ARS, grade=3, power=13000, shield=0)
        ts_dk = _c(111, _TS, grade=0, power=5000)
        self.p.hand = [ars]
        self.p.soul = []
        self.p.drop = []
        self.p.deck = [ts_dk, _c(112, "Dummy", grade=0, power=5000)]

        self.game.discard_from_hand(self.p, ars, reason="Ride Deck")
        self.pol.on_ride_deck_discard(self.p, ars)
        self.assertIn(ars, self.p.soul)
        self.assertNotIn(ars, self.p.drop)
        self.assertIn(ts_dk, self.p.drop)

        # Blessia discard with G3 Nirvana in ride deck + EB3
        bless = _c(113, _BLESS, grade=1, power=8000)
        stra_dk = _c(114, _STRA, grade=3, power=13000, shield=0)
        self.p.ride_deck = [_c(115, _NIRV, grade=3, power=13000, shield=0)]
        self.p.energy = 3
        self.p.hand = [bless]
        self.p.deck = [stra_dk, _c(116, "Dummy", grade=0, power=5000)]
        self.game.discard_from_hand(self.p, bless, reason="Ride Deck")
        self.pol.on_ride_deck_discard(self.p, bless)
        self.assertEqual(self.p.energy, 0)
        self.assertIn(stra_dk, self.p.hand)

    def test_03_nirvana_revive_cindi_drop_and_cindi_act(self):
        """Nirvana ACT revives Trickstar & Aparajea -> triggers Cindi Drop call -> Cindi ACT recovers X-overDress."""
        self.p.vc = UnitState(_c(120, _NIRV, grade=3, power=13000, shield=0), "VC")
        ts = _c(121, _TS, grade=0, power=5000)
        apa = _c(122, _APA, grade=2, power=10000)
        cindi = _c(123, _CINDI, grade=1, power=8000)
        ars_drop = _c(124, _ARS, grade=3, power=13000, shield=0)
        fodder = _c(125, "焔の巫女 ゾンネ", grade=0, power=5000, shield=15000, ctype="Trigger Unit (Critical)")

        self.p.hand = [fodder]
        self.p.drop = [ts, apa, cindi, ars_drop]
        self.p.soul = []

        ok = self.pol._main_nirvana_revive(self.p)
        self.assertTrue(ok)
        rc_names = [u.card.name for u in self.p.rc.values() if u is not None]
        self.assertIn(_TS, rc_names)
        self.assertIn(_APA, rc_names)
        self.assertIn(_CINDI, rc_names)

        # Cindi ACT puts self to soul & recovers Ars Vairina from drop to hand
        ok_c = self.pol._main_support_acts(self.p)
        self.assertTrue(ok_c)
        self.assertIn(cindi, self.p.soul)
        self.assertIn(ars_drop, self.p.hand)

    def test_04_ars_x_overdress_drop_vacuum_restand_crit_and_eot_retire(self):
        """Ars vacuums Drop suppressing Aparajea AUTO, gets +1k/dress, +1 Crit when restood, and retires at EOT."""
        self.p.vc = UnitState(_c(130, _NIRV, grade=3, power=13000, shield=0), "VC")
        self.p.rc["FL"] = UnitState(_c(131, _TS, grade=0, power=5000), "FL")
        ars = _c(132, _ARS, grade=3, power=13000, shield=0)
        self.p.hand = [ars]
        # Drop contains Aparajea + 4 fillers -> total 5 Drop cards + 1 Trickstar = 6 originalDress!
        drop_cards = [_c(133, _APA, grade=2, power=10000)] + [_c(140 + i, f"D{i}", grade=0, power=5000) for i in range(4)]
        self.p.drop = list(drop_cards)
        deck_before = len(self.p.deck)

        self.assertTrue(self.pol._main_x_overdress(self.p))
        ars_u = self.p.rc["FL"]
        self.assertIsNotNone(ars_u)
        self.assertTrue(ars_u.is_x_overdress)
        self.assertEqual(len(ars_u.original_dress), 6)
        self.assertEqual(len(self.p.drop), 0)
        # Aparajea on-become-originalDress draw MUST be suppressed by Ars Vairina!
        self.assertEqual(len(self.p.deck), deck_before)

        # Attack after being stood by Nirvana ability -> +6000 power, +1 crit, flagged for EOT retire
        ars_u.stood_by_ability_this_turn = True
        self.pol.on_attack_deck(self.p, self.opp, ars_u)
        self.assertEqual(ars_u.power_battle, 6000)
        self.assertEqual(ars_u.crit_battle, 1)
        self.assertTrue(ars_u.ars_retire_at_eot)

        # End Phase retires Ars AND returns all 6 originalDress cards + Ars (7 total) to Drop!
        self.orch.execute_end_phase(self.p)
        self.assertIsNone(self.p.rc["FL"])
        self.assertEqual(len(self.p.drop), 7)

    def test_05_stravairina_persona_ride_multistand_and_board_wipe(self):
        """Persona Ride Nirvana stands Stravairina & Ars; Stravairina CB1 stands RGs & wipes opp board at 5+ dress."""
        self.p.vc = UnitState(_c(150, _NIRV, grade=3, power=13000, shield=0), "VC")
        self.p.persona_ride_active = True
        self.p.damage = [{"card": _c(151 + i, f"Dmg{i}"), "face_up": True} for i in range(2)]
        self.opp.vc = UnitState(_c(155, "Opp G3", grade=3, power=13000, shield=0), "VC")
        self.opp.rc["FL"] = UnitState(_c(156, "Opp RG1", grade=2, power=10000), "FL")
        self.opp.rc["BR"] = UnitState(_c(157, "Opp RG2", grade=1, power=8000), "BR")
        self.opp.crimson_moon_markers.add("FL")

        stra_u = UnitState(_c(158, _STRA, grade=3, power=13000, shield=0), "FL", rested=True)
        stra_u.is_x_overdress = True
        stra_u.original_dress = [_c(160 + i, f"OD{i}") for i in range(5)]
        ars_u = UnitState(_c(166, _ARS, grade=3, power=13000, shield=0), "FR", rested=True)
        ars_u.is_x_overdress = True
        arg_u = UnitState(_c(167, _ARG, grade=1, power=8000), "BL", rested=True)
        self.p.rc["FL"], self.p.rc["FR"], self.p.rc["BL"] = stra_u, ars_u, arg_u

        self.pol.on_attack_deck(self.p, self.opp, self.p.vc)
        self.assertFalse(stra_u.rested)
        self.assertFalse(ars_u.rested)
        self.assertFalse(arg_u.rested)  # Stood by Stravairina's CB1!
        self.assertEqual(self.p.face_up_damage_count, 0)  # Paid CB1 (Nirvana) + CB1 (Stravairina)
        self.assertEqual(len(self.opp.crimson_moon_markers), 0)
        self.assertIsNone(self.opp.rc["FL"])
        self.assertIsNone(self.opp.rc["BR"])

    def test_06_mirrors_and_baur_vairina_skills(self):
        """Mirrors attaches Vairina from drop and CC1/Draw on attack; Baur pays CB1 for 1 drive check vs <=1 opp RG."""
        self.p.vc = UnitState(_c(170, _NIRV, grade=3, power=13000, shield=0), "VC")
        self.p.vc.rested = True
        self.p.damage = [{"card": _c(171, "D0"), "face_up": False}, {"card": _c(172, "D1"), "face_up": True}]

        # Mirrors attack -> +10k, drops Vairina originalDress -> CC1
        mir_u = UnitState(_c(173, _MIR, grade=2, power=10000), "FL")
        mir_u.is_x_overdress = True
        v_od = _c(174, _ARS, grade=3, power=13000, shield=0)
        mir_u.original_dress = [_c(175, _TS, grade=0, power=5000), v_od]
        self.p.rc["FL"] = mir_u

        self.pol.on_attack_deck(self.p, self.opp, mir_u)
        self.assertEqual(mir_u.power_battle, 10000)
        self.assertIn(v_od, self.p.drop)
        self.assertEqual(self.p.face_up_damage_count, 2)  # Counter Charged 1!

        # Baur attack vs 0 opp RGs -> +10k (5 open * 2k) and CB1 -> drive_turn = 1, cleared on EOB
        baur_u = UnitState(_c(176, _BAUR, grade=3, power=13000, shield=0), "FR")
        baur_u.is_x_overdress = True
        self.p.rc["FR"] = baur_u
        self.pol.on_attack_deck(self.p, self.opp, baur_u)
        self.assertEqual(baur_u.power_battle, 10000)
        self.assertEqual(self.game.get_unit_drive(self.p, baur_u), 1)
        self.pol.on_end_of_battle_deck(self.p, baur_u, None, None)
        self.assertEqual(self.game.get_unit_drive(self.p, baur_u), 0)

    def test_07_aparajea_and_argneas_original_dress_autos(self):
        """Stravairina X-overDress over Trickstar + Aparajea + Argneas triggers Draw 1, untargetable, and SB1->CC1."""
        self.p.vc = UnitState(_c(180, _NIRV, grade=3, power=13000, shield=0), "VC")
        self.p.rc["FL"] = UnitState(_c(181, _TS, grade=0, power=5000), "FL")
        self.p.rc["BL"] = UnitState(_c(182, _APA, grade=2, power=10000), "BL")
        self.p.rc["BR"] = UnitState(_c(183, _ARG, grade=1, power=8000), "BR")
        self.p.hand = [_c(184, _STRA, grade=3, power=13000, shield=0)]
        self.p.soul = [_c(185, "Soul1")]
        self.p.damage = [{"card": _c(186, "FD"), "face_up": False}]
        hand_before = len(self.p.hand)

        self.assertTrue(self.pol._main_x_overdress(self.p))
        stra_u = self.p.rc["FL"]
        self.assertIsNotNone(stra_u)
        self.assertEqual(len(stra_u.original_dress), 3)
        self.assertEqual(len(self.p.hand), hand_before)  # -1 Stravairina + 1 Aparajea draw
        self.assertEqual(stra_u.cannot_be_chosen_until_turn, self.game.turn + 1)
        self.assertEqual(self.p.face_up_damage_count, 1)  # Argneas SB1 -> CC1!

    def test_08_trickstar_suendi_original_dress_guard(self):
        """Trickstar & Suendi moves from originalDress to (GC) with +10,000 Shield on lethal attack."""
        self.p.vc = UnitState(_c(190, _NIRV, grade=3, power=13000, shield=0), "VC")
        self.p.damage = [{"card": _c(191 + i, f"D{i}"), "face_up": True} for i in range(5)]
        ts_od = _c(197, _TS, grade=0, power=5000, shield=5000)
        ars_u = UnitState(_c(198, _ARS, grade=3, power=13000, shield=0), "FL")
        ars_u.is_x_overdress = True
        ars_u.original_dress = [ts_od]
        self.p.rc["FL"] = ars_u

        atk_u = UnitState(_c(199, "Opp Attacker", grade=2, power=18000, shield=0), "FL")
        new_def = self.pol.on_when_vg_attacked_auto(self.p, self.opp, atk_u, 18000, 13000)
        self.assertEqual(new_def, 23000)  # +10,000 Shield! (23k > 18k)
        self.assertIn(ts_od, self.p.gc)
        self.assertEqual(len(ars_u.original_dress), 0)
        self.assertFalse(ars_u.is_x_overdress)
        self.assertFalse(self.game.is_x_overdress_active(ars_u))

    def test_09_x_overdress_active_clears_when_original_dress_empties(self):
        """Losing last originalDress via Trickstar guard or Mirrors attack ends X-overDress state (CONT power & Triple Drive)."""
        self.p.vc = UnitState(_c(200, _NIRV, grade=3, power=13000, shield=0), "VC")
        self.p.damage = [{"card": _c(201 + i, f"D{i}"), "face_up": True} for i in range(5)]
        ts_od = _c(207, _TS, grade=0, power=5000, shield=5000)
        stra_u = UnitState(_c(208, _STRA, grade=3, power=13000, shield=0), "FL")
        stra_u.is_x_overdress = True
        stra_u.original_dress = [ts_od]
        self.p.rc["FL"] = stra_u

        # Active X-overDress: +10,000 CONT power on Stravairina and Triple Drive (3) on Nirvana VC
        self.assertTrue(self.game.is_x_overdress_active(stra_u))
        self.assertEqual(self.game.get_unit_power(self.p, stra_u, True), 23000)
        self.assertEqual(self.game.get_unit_drive(self.p, self.p.vc), 3)

        # Guard with last originalDress Trickstar -> loses X-overDress state immediately
        atk_u = UnitState(_c(209, "Opp", grade=2, power=18000, shield=0), "FL")
        self.pol.on_when_vg_attacked_auto(self.p, self.opp, atk_u, 18000, 13000)
        self.assertFalse(self.game.is_x_overdress_active(stra_u))
        self.assertEqual(self.game.get_unit_power(self.p, stra_u, True), 13000)
        self.assertEqual(self.game.get_unit_drive(self.p, self.p.vc), 2)

        # Mirrors dropping its sole Vairina originalDress also clears is_x_overdress
        self.p.vc.rested = True
        self.p.damage = [{"card": _c(210, "FD"), "face_up": False}]
        mir_u = UnitState(_c(211, _MIR, grade=2, power=10000), "FR")
        mir_u.is_x_overdress = True
        mir_u.original_dress = [_c(212, _ARS, grade=3, power=13000, shield=0)]
        self.p.rc["FR"] = mir_u
        self.pol.on_attack_deck(self.p, self.opp, mir_u)
        self.assertFalse(mir_u.is_x_overdress)
        self.assertFalse(self.game.is_x_overdress_active(mir_u))

    def test_10_jp_valnaat_overtrigger_and_ars_restand_crit(self):
        """JP Valnaat OT grants restand_ot and restanding Ars sets stood_by_ability_this_turn for +1 Crit."""
        self.p.vc = UnitState(_c(220, _NIRV, grade=3, power=13000, shield=0), "VC")
        ars_u = UnitState(_c(221, _ARS, grade=3, power=13000, shield=0), "FL", rested=False)
        ars_u.is_x_overdress = True
        ars_u.original_dress = [_c(222, _TS, grade=0, power=5000)]
        self.p.rc["FL"] = ars_u

        valnaat = _c(223, "焼尽の精霊王 ヴァルナート", grade=0, power=5000, shield=50000, ctype="Trigger Unit (OverTrigger)")
        self.game.resolve_trigger_icon(self.p, valnaat, is_drive_check=True)
        self.assertTrue(ars_u.granted_restand_ot)

        # Ars attacks (becomes rested) -> End of battle triggers Valnaat OT restand -> stood_by_ability_this_turn = True
        ars_u.rested = True
        self.pol.resolve_end_of_battle(self.p, ars_u, None, None)
        self.assertFalse(ars_u.rested)
        self.assertTrue(getattr(ars_u, "stood_by_ability_this_turn", False))

        # 2nd attack by Ars now receives +1 Crit!
        self.pol.on_attack_deck(self.p, self.opp, ars_u)
        self.assertEqual(ars_u.crit_battle, 1)

    def test_11_original_dress_flush_on_retire_and_intercept(self):
        """Retiring or intercepting an X-overDress unit flushes all originalDress cards to Drop without duplication."""
        import copy

        od1, od2, od3 = _c(231, _TS), _c(232, _APA), _c(233, _ARG)
        stra_u = UnitState(_c(230, _STRA, grade=3, power=13000, shield=0), "FL")
        stra_u.is_x_overdress = True
        stra_u.original_dress = [od1, od2, od3]
        self.p.rc["FL"] = stra_u
        self.p.drop = []

        # Opponent retire (plain assignment to None) triggers _RearGuardDict auto-flush
        self.p.rc["FL"] = None
        self.p.drop.append(stra_u.card)
        self.assertEqual(len(self.p.drop), 4)
        for c in (od1, od2, od3, stra_u.card):
            self.assertIn(c, self.p.drop)
        self.assertFalse(stra_u.is_x_overdress)

        # Explicit flush_original_dress + slot clear (Intercept flow) produces zero duplicates
        od4, od5 = _c(234, _TS), _c(235, _APA)
        mir_u = UnitState(_c(236, _MIR, grade=2, power=10000, shield=5000), "FR")
        mir_u.is_x_overdress = True
        mir_u.original_dress = [od4, od5]
        self.p.rc["FR"] = mir_u
        self.p.drop = []
        self.game.flush_original_dress(self.p, mir_u)
        self.p.rc["FR"] = None
        self.assertEqual(len(self.p.drop), 2)
        self.assertIn(od4, self.p.drop)
        self.assertIn(od5, self.p.drop)

        # Deepcopy safety on _RearGuardDict
        rc_copy = copy.deepcopy(self.p.rc)
        self.assertIsInstance(rc_copy, dict)

    def test_12_aparajea_untargetable_blocks_opponents_and_expires(self):
        """Aparajea sets cannot_be_chosen (blocking Overlord/Nirvana retire) and expires at end of opponent's next turn."""
        from heuristics.overlord.main_phase import _retire as ov_retire

        self.p.vc = UnitState(_c(240, _NIRV, grade=3, power=13000, shield=0), "VC")
        self.p.rc["FL"] = UnitState(_c(241, _TS, grade=0, power=5000), "FL")
        self.p.rc["BL"] = UnitState(_c(242, _APA, grade=2, power=10000), "BL")
        self.p.hand = [_c(243, _STRA, grade=3, power=13000, shield=0)]

        self.assertTrue(self.pol._main_x_overdress(self.p))
        stra_u = self.p.rc["FL"]
        self.assertTrue(getattr(stra_u, "cannot_be_chosen", False))
        self.assertEqual(stra_u.cannot_be_chosen_until_turn, self.game.turn + 1)

        # Overlord targeted retire MUST ignore untargetable Stravairina
        self.assertFalse(ov_retire(self.game, self.opp, ("FL", "FR", "BL", "BC", "BR")))
        self.assertIs(self.p.rc["FL"], stra_u)

        # Nirvana mirror targeted retire MUST ignore untargetable Stravairina
        self.opp.vc = UnitState(_c(244, _NIRV, grade=3, power=13000, shield=0), "VC")
        self.opp.soul = [_c(245, "S1"), _c(246, "S2")]
        self.assertFalse(self.pol._main_retire(self.opp))
        self.assertIs(self.p.rc["FL"], stra_u)

        # Advance to opponent's next turn (turn 4) -> End Phase clears cannot_be_chosen
        self.game.turn = 4
        self.orch.execute_end_phase(self.opp)
        self.assertFalse(getattr(stra_u, "cannot_be_chosen", False))
        self.assertEqual(getattr(stra_u, "cannot_be_chosen_until_turn", 0), 0)

    def test_13_deploy_mats_before_xod_cindi_guard_and_prison_bailout(self):
        """Main phase deploys Aparajea before Stravairina X-overDress, skips wasteful Cindi ACT, and bails out Prison."""
        self.p.vc = UnitState(_c(250, _NIRV, grade=3, power=13000, shield=0), "VC")
        self.p.rc["FL"] = UnitState(_c(251, _TS, grade=0, power=5000), "FL")
        apa = _c(252, _APA, grade=2, power=10000)
        stra = _c(253, _STRA, grade=3, power=13000, shield=0)
        self.p.hand = [apa, stra]
        self.p.drop = []
        self.p.soul = []

        self.pol.execute_main_phase(self.p)
        stra_u = self.p.rc["FL"]
        self.assertIsNotNone(stra_u)
        self.assertEqual(stra_u.card.name, _STRA)
        self.assertEqual(len(stra_u.original_dress), 2)

        # Cindi ACT should NOT sacrifice Cindi when hand already has >=2 X-overDress and Soul >= 2
        self.p.rc["BL"] = UnitState(_c(254, _CINDI, grade=1, power=8000), "BL")
        self.p.hand = [_c(255, _ARS, grade=3, power=13000, shield=0), _c(256, _MIR, grade=2, power=10000)]
        self.p.soul = [_c(257, "S1"), _c(258, "S2")]
        self.p.drop = [_c(259, _BAUR, grade=3, power=13000, shield=0)]
        self.assertFalse(self.pol._main_support_acts(self.p))
        self.assertIsNotNone(self.p.rc["BL"])

        # Prison bailout executes cleanly during execute_main_phase
        imprisoned_ts = _c(260, _TS, grade=0, power=5000)
        self.opp.prison_cards = [imprisoned_ts]
        self.opp.order_zone = ["銀河中央監獄 ギャラクトラズ"]
        self.p.soul = [_c(262, "S1"), _c(263, "S2"), _c(264, "S3")]
        self.p.rc["FR"] = None
        self.p.hand = []
        self.pol.execute_main_phase(self.p)
        self.assertNotIn(imprisoned_ts, self.opp.prison_cards)

    def test_14_guard_step_deferral_and_aparajea_protects_stravairina(self):
        """Trickstar & Drop Twincast defer to PG/Elementaria & unguardable OT attacks; Aparajea won't discard sole Stravairina."""
        self.p.vc = UnitState(_c(270, _NIRV, grade=3, power=13000, shield=0), "VC")
        self.opp.vc = UnitState(_c(271, "Opp G3", grade=3, power=13000, shield=0), "VC")
        self.p.damage = [{"card": _c(272 + i, f"D{i}"), "face_up": True} for i in range(5)]
        ts_od = _c(278, _TS, grade=0, power=5000, shield=5000)
        stra_u = UnitState(_c(279, _STRA, grade=3, power=13000, shield=0), "FL")
        stra_u.is_x_overdress = True
        stra_u.original_dress = [_c(280, _APA, grade=2, power=10000), ts_od]
        self.p.rc["FL"] = stra_u

        # 14a: With PG in hand vs big VC swing (38k, lethal), neither Drop Twincast nor Trickstar & Suendi should waste before PG!
        tc_drop = _c(281, "双つに連なる守護の法陣", grade=2, power=0, shield=0, ctype="Blitz Order (Regalis Piece)")
        pg_hand = _c(282, "スパークルリジェクター・ドラゴン", grade=1, power=6000, shield=0, ctype="Normal Unit / Sentinel")
        fodder = _c(283, _CINDI, grade=1, power=8000, shield=5000)
        self.p.drop = [tc_drop]
        self.p.hand = [pg_hand, fodder]
        self.orch.policies[self.p.key] = self.pol
        self.game.turn_player_key = self.opp.key
        is_pged = self.orch._execute_guard_step(self.opp, self.p, self.opp.vc, 38000, 1, 2)
        self.assertTrue(is_pged)
        self.assertIn(tc_drop, self.p.drop)
        self.assertIn(ts_od, stra_u.original_dress)

        # 14b: Against unguardable 100M OT attack with no PG, Trickstar & Drop Twincast must NOT waste themselves
        self.p.hand = [fodder]
        self.p.gc = []
        is_pged2 = self.orch._execute_guard_step(self.opp, self.p, self.opp.vc, 100_023_000, 1, 0)
        self.assertFalse(is_pged2)
        self.assertIn(tc_drop, self.p.drop)
        self.assertIn(ts_od, stra_u.original_dress)

        # 14c: Aparajea on-place must NOT discard the sole Stravairina in hand
        self.game.turn_player_key = self.p.key
        self.p.soul = [_c(284, "S1")]
        sole_stra = _c(285, _STRA, grade=3, power=13000, shield=0)
        self.p.hand = [sole_stra]
        self.p.deck = [_c(286, _ARG, grade=1, power=8000)]
        apa_u = UnitState(_c(287, _APA, grade=2, power=10000), "BL")
        self.p.rc["BL"] = apa_u
        self.pol._main_on_place(self.p, apa_u, from_deck=False)
        self.assertIn(sole_stra, self.p.hand)
        self.assertEqual(len(self.p.soul), 1)


if __name__ == "__main__":
    unittest.main()
