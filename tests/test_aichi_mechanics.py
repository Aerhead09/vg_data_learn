"""
Deterministic Mechanic Unit Tests for Aichi Icon ("maxtune_aichi").
Verifies every card ability, cost guard, resource causality, and CR 4.59 fix
using isolated PlayerState fixtures (zero Monte Carlo benchmarks).
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.engine import VanguardGameEngine
from core.models import CardInstance, UnitState
from core.orchestrator import HeuristicPolicyEngine

_BARCGAL = "G0 Barcgal (Aichi)"
_WINGAL = "G1 Wingal (Aichi)"
_BB = "G2 Blaster Blade (Aichi)"
_ALFRED = "G3 King of Knights, Alfred (Aichi)"
_SSD = "G3 Soul Saver Dragon (Aichi)"
_GANCELOT = "G3 Solitary Knight, Gancelot"
_AKANE = "G2 High Dog Breeder, Akane (Aichi)"
_GALLATIN = "G2 Knight of Silence, Gallatin (Aichi)"
_LIEN = "G1 Lake Maiden, Lien (Aichi)"
_PONGAL = "G1 Pongal (Aichi)"
_CERRGAON = "G1 Cerrgaon"
_FIRE_REG = "G3 Fire Regalis (Piece)"
_PG = "G1 Sentinel (PG)"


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
        clan_nation="Keter Sanctuary / Royal Paladin",
    )


class TestAichiMechanics(unittest.TestCase):
    def setUp(self):
        self.game = VanguardGameEngine(
            "maxtune_aichi", "altmile_tuning_1_preconstruct", seed=42, verbose=False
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
            pl.ride_deck = []
            pl.energy = 0

    def _set_vc(self, p, card: CardInstance):
        p.vc = UnitState(card=card, circle="VC", rested=False)

    def test_01_wingal_on_ride_requires_g3_aichi_in_ride_deck_and_bc_boost(self):
        barc = _card("b1", _BARCGAL, grade=0, power=6000)
        wing = _card("w1", _WINGAL, grade=1, power=8000)
        self.p.soul = [barc]
        self._set_vc(self.p, wing)

        # Without G3 Aichi in Ride Deck -> must NOT call Barcgal
        self.p.ride_deck = [_card("rd2", _BB, grade=2, power=10000)]
        self.pol.on_ride(self.p, barc, wing)
        self.assertIsNone(self.p.rc["BC"])
        self.assertIn(barc, self.p.soul)

        # With G3 Aichi in Ride Deck -> calls Barcgal from Soul to BC
        self.p.ride_deck.append(_card("rd3", _ALFRED, grade=3, power=13000, shield=0))
        self.pol.on_ride(self.p, barc, wing)
        self.assertIsNotNone(self.p.rc["BC"])
        self.assertEqual(self.p.rc["BC"].card, barc)
        self.assertNotIn(barc, self.p.soul)

        # Engine Wingal [CONT](RC) +5k applies when boosting Blaster Blade on RC or VC
        bb_vc = _card("bb_vc", _BB, grade=2, power=10000)
        self._set_vc(self.p, bb_vc)
        wing_bc = UnitState(_card("w_bc", _WINGAL, grade=1, power=8000), "BC")
        self.p.rc["BC"] = wing_bc
        self.assertEqual(self.game.get_unit_power(self.p, wing_bc, True), 13000)

    def test_02_blaster_blade_cost_reveal_and_cannot_be_chosen(self):
        bb = _card("bb1", _BB, grade=2, power=10000)
        self._set_vc(self.p, bb)
        self.p.energy = 3

        opp_res = UnitState(_card("or1", "Protected Ace", grade=2, power=10000), "FL")
        opp_res.cannot_be_chosen = True
        opp_norm = UnitState(_card("on1", "Normal RG", grade=2, power=10000), "FR")
        self.opp.rc["FL"] = opp_res
        self.opp.rc["FR"] = opp_norm

        # No G3 Aichi in ride deck & VG is G2 -> cannot pay cost
        self.p.ride_deck = []
        self.pol.on_ride(self.p, _card("w", _WINGAL, grade=1, power=8000), bb)
        self.assertIsNotNone(self.opp.rc["FR"])
        self.assertEqual(self.p.energy, 3)

        # Add G3 Aichi to ride deck -> pays EB3 and retires FR (skips Resist FL)
        self.p.ride_deck = [_card("rd3", _ALFRED, grade=3, power=13000, shield=0)]
        self.pol.on_ride(self.p, _card("w", _WINGAL, grade=1, power=8000), bb)
        self.assertEqual(self.p.energy, 0)
        self.assertIsNotNone(self.opp.rc["FL"])
        self.assertIsNone(self.opp.rc["FR"])
        self.assertIn(opp_norm.card, self.opp.drop)

    def test_03_lien_ride_discard_and_loot_no_self_sabotage(self):
        self.game.phase = "RIDE"
        self.game.turn_player_key = self.p.key
        self._set_vc(self.p, _card("vg2", _BB, grade=2, power=10000))
        bb_soul = _card("bbs", _BB, grade=2, power=10000)
        wing_soul = _card("ws", _WINGAL, grade=1, power=8000)
        self.p.soul = [bb_soul, wing_soul]

        lien1 = _card("l1", _LIEN, grade=1, power=8000)
        lien2 = _card("l2", _LIEN, grade=1, power=8000)
        gal = _card("g1", _GALLATIN, grade=2, power=10000)
        self.p.drop = [lien1]
        self.p.hand = [lien2, gal]
        self.p.deck = [_card(f"dk{i}", f"Deck{i}", grade=1) for i in range(5)]

        self.pol.on_ride_deck_discard(self.p, lien1)
        # Paid SB1 Wingal (preserved BB in soul), called Lien1 in Stand, loot discarded Gallatin (kept Lien2!)
        self.assertIn(bb_soul, self.p.soul)
        self.assertNotIn(wing_soul, self.p.soul)
        self.assertIsNotNone(self.p.rc["BL"])
        self.assertFalse(self.p.rc["BL"].rested)
        self.assertIn(lien2, self.p.hand)
        self.assertIn(gal, self.p.drop)

    def test_04_akane_no_overcall_on_occupied_back_and_high_beast_boost(self):
        self._set_vc(self.p, _card("alf", _ALFRED, grade=3, power=13000, shield=0))
        self.p.damage = [
            {"card": _card("d1", "Dmg1", grade=0), "face_up": True},
            {"card": _card("d2", "Dmg2", grade=0), "face_up": True},
        ]
        pongal = _card("pg1", _PONGAL, grade=1, power=8000)
        self.p.deck = [pongal] + [_card(f"dk{i}", f"Deck{i}", grade=1) for i in range(4)]

        # If BL already has Wingal (e.g. called by Alfred), Akane on FL must NOT overcall BL or pay CB1
        wing_u = UnitState(_card("wbl", _WINGAL, grade=1, power=8000), "BL")
        ak_u = UnitState(_card("ak1", _AKANE, grade=2, power=10000), "FL")
        self.p.rc["BL"] = wing_u
        self.p.rc["FL"] = ak_u
        self.pol.on_place_rc_deck(self.p, ak_u, from_hand=False)
        self.assertEqual(self.p.rc["BL"], wing_u)
        self.assertEqual(self.p.face_up_damage_count, 2)

        # If BR is empty, Akane on FR calls Pongal to BR and gains +5k when boosted
        ak_fr = UnitState(_card("ak2", _AKANE, grade=2, power=10000), "FR")
        self.p.rc["FR"] = ak_fr
        self.pol.on_place_rc_deck(self.p, ak_fr, from_hand=False)
        self.assertIsNotNone(self.p.rc["BR"])
        self.assertEqual(self.p.rc["BR"].card, pongal)
        self.assertEqual(self.p.face_up_damage_count, 1)

        self.pol.on_attack_deck(self.p, self.opp, ak_fr, booster=self.p.rc["BR"])
        self.assertEqual(ak_fr.power_battle, 5000)

    def test_05_alfred_cross_persona_ride_no_overcall_and_no_sentinel_call(self):
        ssd = _card("ssd1", _SSD, grade=3, power=13000, shield=0)
        alf = _card("alf1", _ALFRED, grade=3, power=13000, shield=0)
        self._set_vc(self.p, ssd)
        self.p.hand = [alf, _card("alf2", _ALFRED, grade=3, power=13000, shield=0)]
        self.p.deck = [_card("d1", "Filler", grade=1)]
        self.p.ridden_this_turn = False
        self.p.persona_ride_active = False

        self.pol.execute_g3_plus_normal_ride(self.p)
        self.assertTrue(self.p.persona_ride_active)
        self.assertTrue(self.p.ridden_this_turn)
        self.assertEqual(self.p.vc.card, alf)
        self.assertIn(ssd, self.p.soul)

        # Second call in same turn must NOT ride again
        self.pol.execute_g3_plus_normal_ride(self.p)
        self.assertEqual(self.p.vc.card, alf)

        # Alfred cannot be boosted
        self.assertFalse(
            self.pol.should_boost_attack(
                self.p, "VC", self.p.vc, UnitState(_card("bc", _LIEN, grade=1), "BC")
            )
        )

        # Alfred [AUTO](VC): When FL & FR are both standing, must NOT overcall standing attacker!
        self.p.rc["FL"] = UnitState(_card("fl_s", _GALLATIN, grade=2, power=10000), "FL")
        self.p.rc["FR"] = UnitState(_card("fr_s", _GALLATIN, grade=2, power=10000), "FR")
        self.p.damage = [{"card": _card("dm", "Dmg", grade=0), "face_up": True}]
        pg_aichi = _card("pg_a", "G1 Sentinel (Aichi)", grade=1, power=6000, shield=0, is_sentinel=True)
        bb_deck = _card("bbd", _BB, grade=2, power=10000)
        self.p.deck = [pg_aichi, bb_deck]
        self.pol.on_attack_deck(self.p, self.opp, self.p.vc)
        self.assertEqual(self.p.face_up_damage_count, 1)  # Did NOT pay CB1 to self-sabotage!

        # When FL & BL are rested, Alfred calls bb_deck to FL and skips Sentinel
        self.p.rc["FL"].rested = True
        self.pol.on_attack_deck(self.p, self.opp, self.p.vc)
        self.assertEqual(self.p.rc["FL"].card, bb_deck)
        self.assertIn(pg_aichi, self.p.deck)

    def test_06_soul_saver_act_column_selection_and_cannot_stand(self):
        ssd = _card("ssd", _SSD, grade=3, power=13000, shield=0)
        self._set_vc(self.p, ssd)
        alf_soul = _card("as", _ALFRED, grade=3, power=13000, shield=0)
        self.p.soul = [alf_soul]
        self.p.damage = [{"card": _card("dm", "Dmg", grade=0), "face_up": True}]

        # 0 RG -> [ACT] does NOT fire
        self.assertFalse(self.pol._main_soul_saver_act(self.p))
        self.assertFalse(self.p.soul_saver_armed_this_turn)

        # Setup: BL only (lone booster, rested), FR has Gancelot (rested) -> must stand FR, not BL!
        bl_u = UnitState(_card("bl", _LIEN, grade=1, power=8000), "BL", rested=True)
        fr_u = UnitState(_card("fr", _GANCELOT, grade=3, power=13000, shield=0), "FR", rested=True)
        self.p.rc["BL"] = bl_u
        self.p.rc["FR"] = fr_u
        self.assertTrue(self.pol._main_soul_saver_act(self.p))
        self.assertTrue(self.p.soul_saver_armed_this_turn)
        self.assertNotIn(alf_soul, self.p.soul)

        self.p.persona_ride_active = False
        self.pol.on_attack_deck(self.p, self.opp, self.p.vc)
        self.assertFalse(fr_u.rested)
        self.assertEqual(fr_u.power_turn, 5000)
        self.assertTrue(bl_u.rested)

        # Respect cannot_stand on Persona Ride stand
        fl_u = UnitState(_card("fl", _GALLATIN, grade=2, power=10000), "FL", rested=True)
        fl_u.cannot_stand = True
        self.p.rc["FL"] = fl_u
        fr_u.rested = True
        self.p.vc.used_1_per_turn.clear()
        self.p.persona_ride_active = True
        self.pol.on_attack_deck(self.p, self.opp, self.p.vc)
        self.assertTrue(fl_u.rested)
        self.assertFalse(fr_u.rested)

    def test_07_gancelot_and_pongal_eob_causality(self):
        # 7a. Non-PR Soul Saver armed: FR has stronger Gancelot+Pongal, FL has Gancelot #1.
        # Attack #1 on FL must STILL run EOB because SSD will choose FR+BR!
        ssd = _card("ssd", _SSD, grade=3, power=13000, shield=0)
        self._set_vc(self.p, ssd)
        self.p.soul_saver_armed_this_turn = True
        self.p.persona_ride_active = False

        bb1 = _card("bb1", _BB, grade=2, power=10000)
        bb2 = _card("bb2", _BB, grade=2, power=10000)
        self.p.soul = [bb1, bb2]

        gal_fl = UnitState(_card("gfl", _GALLATIN, grade=2, power=10000), "FL", rested=True)
        pong_bl = UnitState(_card("pbl", _PONGAL, grade=1, power=8000), "BL", rested=True)
        ganc_fr = UnitState(_card("gfr", _GANCELOT, grade=3, power=13000, shield=0), "FR")
        self.p.rc["FL"] = gal_fl
        self.p.rc["BL"] = pong_bl
        self.p.rc["FR"] = ganc_fr

        # Fire Regalis in top 5 must be skipped by Pongal (is_regalis_piece)
        reg = _card("reg", _FIRE_REG, grade=3, power=0, shield=0, card_type="Normal Order (Regalis Piece)")
        g3_alf = _card("ga", _ALFRED, grade=3, power=13000, shield=0)
        self.p.deck = [reg, g3_alf]
        self.pol.on_end_of_battle_deck(self.p, gal_fl, pong_bl, "BL")
        self.assertIsNone(self.p.rc["BL"])
        self.assertIn(g3_alf, self.p.hand)
        self.assertNotIn(reg, self.p.hand)

        # 7b. Dual Gancelot with only 1 BB in soul -> first Gancelot holds off so second keeps +10k/+1 Crit
        self.p.rc = {k: None for k in self.p.rc}
        self.p.soul = [bb1]
        self.p.hand = []
        ganc1 = UnitState(_card("gc1", _GANCELOT, grade=3, power=13000, shield=0), "FL", rested=True)
        ganc2 = UnitState(_card("gc2", _GANCELOT, grade=3, power=13000, shield=0), "FR", rested=False)
        self.p.rc["FL"] = ganc1
        self.p.rc["FR"] = ganc2
        self.pol.on_end_of_battle_deck(self.p, ganc1, None, "BL")
        self.assertIn(bb1, self.p.soul)  # Kept BB so gc2 keeps 23k/Crit2!

        # Once gc2 attacks (rested), gc2 pulls bb1 to hand
        ganc2.rested = True
        self.pol.on_end_of_battle_deck(self.p, ganc2, None, "BR")
        self.assertIn(bb1, self.p.hand)
        self.assertIsNone(self.p.rc["FR"])

    def test_08_gallatin_drop_guard_and_zero_damage_skip(self):
        self._set_vc(self.p, _card("alf", _ALFRED, grade=3, power=13000, shield=0))
        opp_u = UnitState(_card("ovg", "Opp VG", grade=3, power=13000, shield=0), "VC")
        gal = _card("gal_d", _GALLATIN, grade=2, power=10000)
        self.p.drop = [gal]

        # At 0 damage & non-lethal 1 crit, Gallatin must NOT waste drop bind
        self.p.damage = []
        res_0 = self.pol.on_when_vg_attacked_auto(self.p, self.opp, opp_u, 23000, 13000)
        self.assertEqual(res_0, 13000)
        self.assertIn(gal, self.p.drop)

        # At 1+ damage and guardable threshold -> binds Gallatin for +10k
        self.p.damage = [{"card": _card("dm", "Dmg", grade=0), "face_up": True}]
        res_1 = self.pol.on_when_vg_attacked_auto(self.p, self.opp, opp_u, 18000, 13000)
        self.assertEqual(res_1, 23000)
        self.assertIn(gal, self.p.bind)
        self.assertTrue(self.p.gallatin_drop_guard_used_turn)


if __name__ == "__main__":
    unittest.main()
