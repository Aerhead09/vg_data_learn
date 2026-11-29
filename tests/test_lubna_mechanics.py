"""
Deterministic Mechanic Unit Tests for Ghost meets Gal (Lubna & Santhi - DZ-SS19).
Verifies every CR 4.59 rule fix, cross-phase resource causality, and card ability
using isolated PlayerState fixtures (zero Monte Carlo runs).
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.engine import VanguardGameEngine
from core.models import CardInstance, UnitState
from core.orchestrator import HeuristicPolicyEngine

_G3_LUBNA = "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) ルブナ"
_G2_SANTI = "( ´>ㅿ<`;)Ghost meets Gal( ơ ∇く,,) サンティ"
_G2_LUBNA = "ライブへの道 ルブナ"
_G1_SANTI = "レッスンの日々 サンティ"
_HIGANA = "彼岸の使徒 ヒガナ"
_SERJEAN = "生存舞踏訓練 セルジャーン軍曹"
_FRANCETTE = "ラヴィング・ピンク フランセット"
_PETIE = "小さな名物教師 ペチー先生"
_YUIKA = "クーリング・ハート ユイカ"
_CARRET = "Cerise-Chu♡LiP カレット"
_CRIT = "Shout Out Loud ロティエス"
_STILLE = "雪舞う夜空に祝いの歌を"
_SARKA = "勝ち気な明朗 シャルカ"


def _card(
    uid: str,
    name: str,
    grade: int = 2,
    power: int = 10000,
    shield: int = 5000,
    card_type: str = "Normal Unit",
    is_pseudo_ticket: bool = False,
) -> CardInstance:
    return CardInstance(
        uid=uid,
        name=name,
        base_grade=grade,
        base_power=power,
        base_shield=shield,
        card_type=card_type,
        clan_nation="Lyrical Monasterio",
        is_pseudo_ticket=is_pseudo_ticket,
    )


class TestLubnaMechanics(unittest.TestCase):
    def setUp(self):
        self.game = VanguardGameEngine(
            "lubna_santhi_2f596g", "altmile_tuning_1_preconstruct", seed=42, verbose=False
        )
        self.orch = HeuristicPolicyEngine(self.game)
        self.p = self.game.p1
        self.opp = self.game.p2
        self.pol = self.orch.policy_for(self.p)
        for pl in (self.p, self.opp):
            pl.rc = {k: None for k in pl.rc}
            pl.drop = []
            pl.bind = []
            pl.soul = []
            pl.damage = []
            pl.hand = []
            pl.gc = []
            pl.energy = 0
            pl.is_in_legion = False
            pl.legion_mate = None

    def _set_g3_lubna_vc(self, p=None):
        tgt = p or self.p
        vg = _card("vg_lub", _G3_LUBNA, grade=3, power=13000, shield=0)
        tgt.vc = UnitState(vg, "VC")
        return vg

    def test_01_legion_persona_ride_loss_and_mulligan_order_filter(self):
        # CR 6.4.1.3.1: Normal riding G3 Lubna over a D-Legioned VG must NOT trigger Persona Ride
        self._set_g3_lubna_vc()
        self.p.is_in_legion = True
        self.p.legion_mate = UnitState(_card("mt", _G2_SANTI), "VC")
        self.p.drop = [
            _card("t1", _CRIT, grade=0, power=5000, shield=15000, card_type="Trigger Unit (Critical)"),
            _card("t2", _CRIT, grade=0, power=5000, shield=15000, card_type="Trigger Unit (Critical)"),
            _card("n1", _FRANCETTE),
            _card("n2", _G2_SANTI),
        ]
        self.p.deck = [_card("dk1", "DeckCard", grade=1)]
        lub_h = _card("lh", _G3_LUBNA, grade=3, power=13000, shield=0)
        self.p.hand = [lub_h]
        self.p.persona_ride_active = False

        self.pol.execute_g3_plus_normal_ride(self.p)
        self.assertEqual(self.p.vc.card, lub_h)
        self.assertFalse(self.p.is_in_legion)
        self.assertFalse(self.p.persona_ride_active)
        self.assertEqual(len(self.p.hand), 0)  # No Persona Ride draw

        # Mulligan must not let G2 Blitz Order block keeping a G2 Normal Unit
        stille = _card("st", _STILLE, grade=2, power=0, shield=10000, card_type="Blitz Order")
        fran = _card("fr", _FRANCETTE, grade=2, power=10000, shield=5000)
        self.p.hand = [stille, fran]
        keeps, put_back = self.pol.select_mulligan_keeps(self.p)
        self.assertIn(fran, keeps)
        self.assertIn(stille, put_back)

    def test_02_higana_persona_shield_protection_and_superior_call_on_place(self):
        # Higana must NOT put Ticket: Persona Shield into Soul (CR 15.5)
        self._set_g3_lubna_vc()
        self.p.damage = [{"card": _card("d1", "D1"), "face_up": True}]
        self.p.deck = [_card("dk1", "Dk1"), _card("dk2", "Dk2"), _card("dk3", "Dk3")]
        ticket = _card("tk", "Ticket: Persona Shield", grade=0, power=0, shield=0, card_type="Blitz Order Ticket", is_pseudo_ticket=True)
        hig = _card("hg", _HIGANA, grade=2, power=10000)
        self.p.hand = [hig, ticket]

        self.assertFalse(self.pol._main_call_higana(self.p))
        self.assertIn(ticket, self.p.hand)
        self.assertNotIn(ticket, self.p.soul)

        # Superior-calling Higana from deck top 5 (e.g. Fire Regalis) triggers Higana [AUTO](RC)
        fodder = _card("fod", _FRANCETTE, grade=2, power=10000)
        self.p.hand = [fodder]
        self.p.deck = [hig, _card("dk4", "Dk4"), _card("dk5", "Dk5")]
        u_hig = self.game.place_unit_on_rc(self.p, hig, "FL", called_by_ability=True)
        self.pol.on_place_rc_deck(self.p, u_hig, from_hand=False)
        self.assertIn(fodder, self.p.soul)
        self.assertEqual(len(self.p.hand), 2)

    def test_03_serjean_buffs_lubna_or_santi_and_santi_mode1_retire(self):
        # Serjean buffs Santi/Lubna (+5000), NOT itself; superior-called Serjean triggers [AUTO]
        self._set_g3_lubna_vc()
        self.p.energy = 2
        santi_u = self.game.place_unit_on_rc(self.p, _card("sn", _G2_SANTI), "FL")
        ser_c = _card("sr", _SERJEAN)
        target_c = _card("tg", _G2_SANTI)
        self.p.deck = [target_c]
        u_ser = self.game.place_unit_on_rc(self.p, ser_c, "FR", called_by_ability=True)
        self.pol.on_place_rc_deck(self.p, u_ser, from_hand=False)
        self.assertEqual(u_ser.power_turn, 0)
        self.assertEqual(santi_u.power_turn, 5000)
        self.assertIn(target_c, self.p.hand)

        # Santi On-Place Mode 1 retires opponent RG when board full or in Battle Phase (skips Resist)
        self.game.phase = "BATTLE"
        self.p.damage = [{"card": _card("d1", "D1"), "face_up": True}]
        self.p.lubna_restand_used = True
        opp_res = UnitState(_card("or", "ResistUnit"), "FL")
        opp_res.cannot_be_chosen = True
        opp_ok = UnitState(_card("oo", "ValidUnit"), "FR")
        self.opp.rc["FL"] = opp_res
        self.opp.rc["FR"] = opp_ok

        santi_rc = self.game.place_unit_on_rc(self.p, _card("sn2", _G2_SANTI), "FL", called_by_ability=True)
        self.pol.on_place_rc_deck(self.p, santi_rc, from_hand=False)
        self.assertIsNotNone(self.opp.rc["FL"])
        self.assertIsNone(self.opp.rc["FR"])

    def test_04_drop_bind_relegion_deadlock_guard_and_yuika_column_both_ways(self):
        # When in Legion and Drop has exact 2 normals (1 is Days of Lesson Santi), do NOT bind from Drop
        self._set_g3_lubna_vc()
        self._set_g3_lubna_vc(self.opp)
        self.p.is_in_legion = True
        self.p.legion_mate = UnitState(_card("mt", _G2_SANTI), "VC")
        self.p.damage = [{"card": _card(f"d{i}", f"D{i}"), "face_up": True} for i in range(2)]
        santi_drop = _card("sd", _G1_SANTI, grade=1, power=8000)
        self.p.drop = [
            _card("t1", _CRIT, grade=0, power=5000, shield=15000, card_type="Trigger Unit (Critical)"),
            _card("t2", _CRIT, grade=0, power=5000, shield=15000, card_type="Trigger Unit (Critical)"),
            santi_drop,
            _card("n2", _G2_SANTI),
        ]
        self.p.deck = [_card("lub_dk", _G3_LUBNA, grade=3, power=13000, shield=0)]
        self.assertFalse(self.pol._ride_superior_ride_santi(self.p))
        self.assertIn(santi_drop, self.p.drop)

        # Yuika placed in BL after FL is already present -> Yuika triggers when FL gets another unit,
        # and placing booster on BL triggers Yuika if Yuika is on FL (symmetric column check)
        yuika_fl = self.game.place_unit_on_rc(self.p, _card("yk", _YUIKA, grade=1, power=8000), "FL")
        petie_bl = self.game.place_unit_on_rc(self.p, _card("pt", _PETIE, grade=1, power=8000), "BL")
        self.pol.on_place_rc_deck(self.p, petie_bl, from_hand=True)
        self.assertEqual(yuika_fl.power_turn, 5000)

    def test_05_francette_no_standing_bounce_petie_ec2_priority_and_yuika_sb_guard(self):
        # Francette must NOT bounce standing attackers or BL booster waiting for Santi Stand
        self._set_g3_lubna_vc()
        self.p.is_in_legion = True
        self.p.legion_mate = UnitState(_card("mt", _G2_SANTI), "VC")
        self.p.legioned_this_turn = True
        self.p.energy = 3
        fran = self.game.place_unit_on_rc(self.p, _card("frn", _FRANCETTE), "FL")
        fran.rested = True
        bl_boost = self.game.place_unit_on_rc(self.p, _card("bl", _PETIE, grade=1, power=8000), "BL")
        bl_boost.rested = True
        fr_stand = self.game.place_unit_on_rc(self.p, _card("fr", _HIGANA), "FR")
        fr_stand.rested = False  # Standing attacker!

        self.pol.on_end_of_battle_deck(self.p, fran, bl_boost, "BL")
        self.assertIsNotNone(self.p.rc["FR"], "Must NOT bounce standing FR attacker!")
        self.assertIsNotNone(self.p.rc["BL"], "Must NOT bounce BL booster waiting for Santi Stand!")

        # Petie prioritizes EC(2) over CC(1) when Energy < 3 and VC still needs EB3 for 2nd attack
        self.p.energy = 1
        self.p.damage = [{"card": _card("dm", "D1"), "face_up": False}]
        self.p.hand = [_card("h1", _HIGANA)]
        self.p.vc.rested = False
        self.p.vg_attack_count_turn = 1
        self.p.petie_used_turn = False
        bc_petie = self.game.place_unit_on_rc(self.p, _card("pt_bc", _PETIE, grade=1, power=8000), "BC")
        bc_petie.rested = True
        self.pol.on_end_of_battle_deck(self.p, self.p.vc, bc_petie, "BC")
        self.assertEqual(self.p.energy, 3)
        self.assertIsNotNone(self.p.rc["BC"])

        # Yuika must NOT pay SB1 if attacker (G2 Lubna) already moved itself to Soul!
        g2_lub_rc = self.game.place_unit_on_rc(self.p, _card("gl", _G2_LUBNA), "FL")
        yk_bl = self.game.place_unit_on_rc(self.p, _card("yk2", _YUIKA, grade=1, power=8000), "BL")
        g3_lub_s = _card("s_g3", _G3_LUBNA, grade=3, power=13000, shield=0)
        fod_s = _card("s_fod", "Starter", grade=0, power=6000)
        self.p.soul = [g3_lub_s, fod_s]
        self.pol.on_end_of_battle_deck(self.p, g2_lub_rc, yk_bl, "BL")
        self.assertEqual(len(self.p.soul), 3)  # G2 Lubna entered soul, Yuika did NOT waste SB1!

    def test_06_carret_single_soul_cost_lubna_soul_order_and_stille_nacht_30k(self):
        # Carret pays SB1 even when Soul == 1 (matching engine shield) and protects Lubna in Soul
        g3_lub_s = _card("s_g3", _G3_LUBNA, grade=3, power=13000, shield=0)
        fod_s = _card("s_fod", "Starter", grade=0, power=6000)
        self.p.soul = [g3_lub_s, fod_s]
        self.p.energy = 0
        carret = _card("cr", _CARRET, grade=0, power=5000, shield=5000, card_type="Trigger Unit (Front)")
        self.pol.pay_special_gc_cost_on_place(self.p, carret, 20000)
        self.assertIn(g3_lub_s, self.p.soul)
        self.assertNotIn(fod_s, self.p.soul)

        # Soul Guard uses G2 Lubna (+10k) first for 0-drive RG attack when +10k is enough
        self._set_g3_lubna_vc()
        g2_lub_s = _card("s_g2", _G2_LUBNA)
        self.p.soul = [g3_lub_s, g2_lub_s]
        self.p.damage = [{"card": _card("dm", "D1"), "face_up": True}]
        rg_atk = UnitState(_card("ea", "EnemyRG"), "FL")
        new_def = self.pol.on_when_vg_attacked_auto(self.p, self.opp, rg_atk, 20000, 13000)
        self.assertEqual(new_def, 23000)
        self.assertIn(g3_lub_s, self.p.soul)
        self.assertNotIn(g2_lub_s, self.p.soul)

        # Stille Nacht grants +30,000 when vg_hit_this_turn is True (Orchestrator drift fix)
        self.p.vg_hit_this_turn = True
        self._set_g3_lubna_vc(self.opp)
        self.assertEqual(self.game.get_card_shield_value(self.p, self.opp, _card("sn", _STILLE, grade=2, power=0, shield=10000, card_type="Blitz Order")), 30000)
        self.p.hand = [_card("sn_h", _STILLE, grade=2, power=0, shield=10000, card_type="Blitz Order")]
        self.p.orders_played_this_turn = 0
        self.p.order_limit_this_turn = 1
        self.p.damage = [{"card": _card(f"dm{i}", f"D{i}"), "face_up": True} for i in range(4)]
        self.orch._execute_guard_step(self.opp, self.p, self.opp.vc, 38000, 1, 2)
        # 13000 + 30000 = 43000 > 38000 without needing extra hand cards
        self.assertEqual(len(self.p.hand), 0)
        self.assertGreaterEqual(self.p.vc.power_battle, 30000)


if __name__ == "__main__":
    unittest.main()
