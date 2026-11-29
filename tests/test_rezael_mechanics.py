"""
Deterministic Mechanic Unit Tests for Rezael Veritas (DZ-BT01..DZ-BT11 + Promo).
Verifies every card ability, cost guard, CR 4.59 timing fix, and Engine Drift fix
using isolated PlayerState fixtures (zero 30-turn Monte Carlo runs).
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.engine import VanguardGameEngine
from core.models import CardInstance, UnitState
from core.orchestrator import HeuristicPolicyEngine

_SOEL = "G0 Wings of Aspiration, Soel"
_BENTESTA = "G1 Sincere Scout, Bentesta"
_AZENCIEL = "G2 Knight of True Courage, Azenciel"
_G3_REZAEL = "G3 Fated One of Miracles, Rezael"
_VERITAS = "G4 Miracle of the Moon, Rezael Veritas"
_FREIVULVZ = "G3 Phantasm True Beast of Twin Skies, Freivulvz"
_FLOWER = "G2 Flower Rain Angel"
_ORCADES = "G2 Knight of Vast Grace, Orcades"
_REFISTOL = "G2 Phantasm True Beast of Miracles, Refistol"
_NILBERIS = "G2 Knight of Swift Bow, Nilberis"
_PRESC = "G1 Prescription Angel"
_DISSECT = "G1 Dissection Angel"
_CRIT = "G0 Critical Trigger"
_IDYLON = "G0 Effect Draw Trigger (Idylon 20k)"
_HEAL = "G0 Heal Trigger"
_OT = "G0 OverTrigger: Idosfaro"
_BLITZ = "G2 Forefront Oriflamme (Sworn Battle Flag)"
_REGALIS = "G2 Protection Twincast (Regalis Piece)"
_PG = "G1 Sentinel (PG)"
_ELEM_PG = "G1 Elementaria Sanctitude (PG)"
_ELEM_CREST = "G1 Elementaria Sanctitude (Crest Ver.)"
_GATE = "Token: Gate of the Moon"


def _card(
    uid: str,
    name: str,
    grade: int = 2,
    power: int = 10000,
    shield: int = 5000,
    card_type: str = "Normal Unit",
    nation: str = "Keter Sanctuary",
) -> CardInstance:
    return CardInstance(
        uid=uid,
        name=name,
        base_grade=grade,
        base_power=power,
        base_shield=shield,
        card_type=card_type,
        clan_nation=nation,
    )


class TestRezaelMechanics(unittest.TestCase):
    def setUp(self):
        self.game = VanguardGameEngine(
            "rezael_veritas", "altmile_tuning_1_preconstruct", seed=42, verbose=False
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
            pl.order_zone = []

    def _set_vc(self, p, card: CardInstance):
        p.vc = UnitState(card=card, circle="VC", rested=False)

    def test_01_rideline_bentesta_and_azenciel(self):
        # 1a. Bentesta -> Azenciel: top 7 hit adds card & shuffles deck
        ben = _card("b1", _BENTESTA, grade=1, power=8000)
        aze = _card("a1", _AZENCIEL, grade=2, power=10000)
        ver = _card("v1", _VERITAS, grade=4, power=13000, shield=0, card_type="Normal Unit / Triple Drive")
        self.p.soul = [ben]
        self._set_vc(self.p, aze)
        self.p.deck = [ver] + [_card(f"dk{i}", f"Filler{i}", grade=1) for i in range(9)]

        shuffles = []
        orig = self.game.rng.shuffle
        self.game.rng.shuffle = lambda seq: (shuffles.append(len(seq)), orig(seq))
        self.pol.on_ride(self.p, ben, aze)
        self.assertIn(ver, self.p.hand)
        self.assertEqual(len(shuffles), 1)

        # 1b. Bentesta top-7 miss -> calls Bentesta from Soul to BC & SC1 + shuffles deck
        self.p.hand = []
        self.p.rc = {k: None for k in self.p.rc}
        ben2 = _card("b2", _BENTESTA, grade=1, power=8000)
        self.p.soul = [ben2]
        self.p.deck = [_card(f"m{i}", f"Trigger{i}", grade=0, power=5000, shield=15000, card_type="Critical Trigger") for i in range(8)]
        self.pol.on_ride(self.p, ben2, aze)
        self.assertIsNotNone(self.p.rc["BC"])
        self.assertEqual(self.p.rc["BC"].card, ben2)
        self.assertEqual(len(self.p.soul), 1)  # SC1 from top of deck
        self.assertEqual(len(shuffles), 2)

        # 1c. Azenciel -> G3 Rezael places Token: Gate of the Moon once
        g3r = _card("r1", _G3_REZAEL, grade=3, power=13000, shield=0)
        self.p.order_zone = []
        self._set_vc(self.p, g3r)
        self.pol.on_ride(self.p, aze, g3r)
        self.assertEqual(self.p.order_zone.count(_GATE), 1)

    def test_02_g4_veritas_ride_and_divine_ride_lock(self):
        # 2a. Null VC guard
        self.p.vc = None
        ver = _card("v1", _VERITAS, grade=4, power=13000, shield=0, card_type="Normal Unit / Triple Drive")
        self.p.hand = [ver]
        self.pol.execute_g3_plus_normal_ride(self.p)
        self.assertIn(ver, self.p.hand)

        # 2b. Normal ride Veritas over G3 Rezael sets ridden_this_turn & blocks 2nd ride
        g3r = _card("r1", _G3_REZAEL, grade=3, power=13000, shield=0)
        self._set_vc(self.p, g3r)
        self.p.ridden_this_turn = False
        self.pol.execute_g3_plus_normal_ride(self.p)
        self.assertEqual(self.p.vc.card, ver)
        self.assertTrue(self.p.ridden_this_turn)
        self.assertFalse(self.p.persona_ride_active)

        ver2 = _card("v2", _VERITAS, grade=4, power=13000, shield=0, card_type="Normal Unit / Triple Drive")
        self.p.hand = [ver2]
        self.pol.execute_g3_plus_normal_ride(self.p)
        self.assertIn(ver2, self.p.hand)

        # 2c. Non-Rezael G3+ cannot ride when Divine Skill or Gate of the Moon active
        self.p.ridden_this_turn = False
        self.p.divine_skill_used_game = True
        self.p.order_zone = [_GATE]
        self._set_vc(self.p, g3r)
        other_g4 = _card("o4", "G4 Some Other Sovereign", grade=4, power=13000, shield=0)
        self.p.hand = [other_g4]
        self.pol.execute_g3_plus_normal_ride(self.p)
        self.assertEqual(self.p.vc.card, g3r)

    def test_03_gate_of_the_moon_act_1_per_turn_and_cost_guard(self):
        ver = _card("v1", _VERITAS, grade=4, power=13000, shield=0, card_type="Normal Unit / Triple Drive")
        self._set_vc(self.p, ver)
        self.p.order_zone = [_GATE]
        self.p.energy = 6
        self.p.soul = [_card("s1", _G3_REZAEL, grade=3, power=13000, shield=0)]
        self.p.deck = [_card("r_dk", _REFISTOL, grade=2, power=10000), _card("d_dk", _ORCADES, grade=2, power=10000)]

        # 3a. Cost guard: NO open front slot -> skips EB3/SB2 cleanly
        self.p.rc["FL"] = UnitState(_card("o1", _ORCADES), "FL")
        self.p.rc["FR"] = UnitState(_card("o2", _ORCADES), "FR")
        self.p.gate_of_the_moon_used_turn = False
        self.assertFalse(self.pol._main_gate_of_the_moon(self.p))
        self.assertEqual(self.p.energy, 6)

        # 3b. Open FL + 1/Turn guard -> calls Phantasm True Beast, pays EB3, shuffles, CONT +5k active
        self.p.rc["FL"] = None
        self.assertTrue(self.pol._main_gate_of_the_moon(self.p))
        self.assertTrue(self.p.gate_of_the_moon_used_turn)
        self.assertEqual(self.p.energy, 3)
        self.assertIsNotNone(self.p.rc["FL"])
        self.assertEqual(self.p.rc["FL"].card.name, _REFISTOL)
        # Gate CONT +5000 on Phantasm True Beast RC + Veritas CONT +5000 to all units
        self.assertEqual(self.game.get_unit_power(self.p, self.p.vc, True), 18000)
        self.assertEqual(self.game.get_unit_power(self.p, self.p.rc["FL"], True), 20000)
        # 2nd activation same turn is blocked
        self.p.rc["FR"] = None
        self.p.rc["FL"] = None
        self.assertFalse(self.pol._main_gate_of_the_moon(self.p))

    def test_04_divine_skill_miracle_heal_cr459_and_elementaria(self):
        # 4a. Divine Skill on Veritas via Soul/Drop G3 Rezael: returns Crit triggers, Drive +1, arms Miracle Heal
        ver = _card("v1", _VERITAS, grade=4, power=13000, shield=0, card_type="Normal Unit / Triple Drive")
        g3r = _card("r1", _G3_REZAEL, grade=3, power=13000, shield=0)
        fodder_s = _card("s2", _AZENCIEL, grade=2, power=10000)
        c1 = _card("ct1", _CRIT, grade=0, power=5000, shield=15000, card_type="Critical Trigger")
        c2 = _card("ct2", _CRIT, grade=0, power=5000, shield=15000, card_type="Critical Trigger")
        self._set_vc(self.p, ver)
        self.p.soul = [g3r, fodder_s]
        self.p.drop = [c1, c2]
        self.p.deck = [_card("x1", _ORCADES), _card("x2", _NILBERIS)]
        self.assertTrue(self.pol._main_divine_skill(self.p))
        self.assertTrue(self.p.divine_skill_used_game)
        self.assertTrue(self.p.rezael_miracle_heal_armed)
        self.assertEqual(self.p.vc.drive_turn, 1)
        self.assertEqual(self.game.get_unit_drive(self.p, self.p.vc), 4)  # Triple Drive (3) + 1
        self.assertIn(g3r, self.p.soul)  # exclude_names kept G3 Rezael in Soul
        self.assertIn(c1, self.p.deck)
        self.assertIn(c2, self.p.deck)

        # 4a-bis. When G3 Rezael is the ONLY card in Soul on Veritas, Divine Skill still activates (SB1 moves G3 Rezael to Drop)
        self.p.divine_skill_used_game = False
        self.p.soul = [g3r]
        self.p.drop = []
        self.assertTrue(self.pol._main_divine_skill(self.p))
        self.assertIn(g3r, self.p.drop)

        # 4b. CR 4.59 Miracle Heal: at 4 damage taking 5th non-Heal trigger heals 5 -> 4
        self.p.damage = [{"card": _card(f"dm{i}", f"Dmg{i}"), "face_up": True} for i in range(4)]
        trig5 = _card("t5", _CRIT, grade=0, power=5000, shield=15000, card_type="Trigger Unit (Critical)")
        self.p.deck = [trig5, _card("ex1", "Filler1")]
        self.game.inflict_damage(self.p, 1)
        self.assertEqual(len(self.p.damage), 4)
        self.assertEqual(self.p.drop[-1].uid, "dm0")  # Healed 1 card from damage to drop
        self.assertFalse(self.p.rezael_miracle_heal_armed)
        self.assertIsNone(self.game.winner)

        # 4c. CR 4.59 Miracle Heal: at 5 damage taking 6th Critical trigger loses via check_timing BEFORE Miracle Heal
        self.p.damage = [{"card": _card(f"dm{i}", f"Dmg{i}"), "face_up": True} for i in range(5)]
        self.p.rezael_miracle_heal_armed = True
        self.game.winner = None
        trig6 = _card("t6", _CRIT, grade=0, power=5000, shield=15000, card_type="Trigger Unit (Critical)")
        self.p.deck = [trig6, _card("ex2", "Filler2")]
        self.game.inflict_damage(self.p, 1)
        self.assertEqual(self.game.winner, self.opp.key)
        self.assertEqual(len(self.p.damage), 6)
        self.assertTrue(self.p.rezael_miracle_heal_armed)

        # 4d. CR 4.59 Miracle Heal: at 5 damage taking OverTrigger -> OT removed from fight (CR 4.17), len(damage)==5 -> heals 5 -> 4
        self.p.damage = [{"card": _card(f"dm{i}", f"Dmg{i}"), "face_up": True} for i in range(5)]
        self.p.rezael_miracle_heal_armed = True
        self.game.winner = None
        ot = _card("ot1", _OT, grade=0, power=5000, shield=50000, card_type="Trigger Unit (Over)")
        self.p.deck = [ot, _card("ex3", "Filler3"), _card("ex4", "Filler4")]
        self.game.inflict_damage(self.p, 1)
        self.assertIsNone(self.game.winner)
        self.assertIn(ot, self.p.removed_from_fight)
        self.assertEqual(len(self.p.damage), 4)
        self.assertFalse(self.p.rezael_miracle_heal_armed)

        # 4e. Elementaria Engine Drift fix:
        # Attacker = G3 Rezael with Drive +1 (total 3 drives, NOT Triple Drive) -> Elementaria (PG) is NOT free (requires discard)
        self.game.winner = None
        g3_atk = UnitState(_card("ra", _G3_REZAEL, grade=3, power=13000, shield=0, card_type="Normal Unit"), "VC")
        g3_atk.drive_turn = 1
        self._set_vc(self.p, g3_atk.card)
        self.p.vc = g3_atk
        self._set_vc(self.opp, _card("opp_v", "Enemy G3", grade=3, power=13000, shield=0))
        el_pg = _card("epg", _ELEM_PG, grade=1, power=6000, shield=0, card_type="Blitz Order / Sentinel", nation="Cray Elemental")
        fodder = _card("fod", _ORCADES)
        self.opp.hand = [el_pg, fodder]
        self.opp.damage = [{"card": _card(f"od{i}", f"OD{i}"), "face_up": True} for i in range(5)]
        self.orch._execute_guard_step(self.p, self.opp, g3_atk, 33000, 1, 3)
        self.assertNotIn(fodder, self.opp.hand)  # Had to discard fodder because Drive +1 != Triple Drive

        # 4f. Attacker = G4 Veritas (Triple Drive) & Defender has Elementaria Crest Ver. at G4 VG vs Energy Generator only -> free discard!
        ver_atk = UnitState(_card("va", _VERITAS, grade=4, power=13000, shield=0, card_type="Normal Unit / Triple Drive"), "VC")
        self.p.vc = ver_atk
        self.p.crest_zone = ["Energy Generator", "Other Quest Crest"]
        self._set_vc(self.opp, _card("opp_v4", "Enemy G4", grade=4, power=13000, shield=0))
        self.opp.orders_played_this_turn = 0
        self.opp.crest_zone = ["Energy Generator"]
        el_cr = _card("ecr", _ELEM_CREST, grade=1, power=6000, shield=0, card_type="Blitz Order / Sentinel", nation="Cray Elemental")
        fod2 = _card("fod2", _ORCADES)
        self.opp.hand = [el_cr, fod2]
        self.opp.damage = [{"card": _card(f"od2_{i}", f"OD2_{i}"), "face_up": True} for i in range(5)]
        self.orch._execute_guard_step(self.p, self.opp, ver_atk, 38000, 1, 3)
        self.assertIn(el_cr, self.opp.removed_from_fight)
        self.assertIn(fod2, self.opp.hand)  # Free PG without discard!

    def test_05_on_place_orcades_flower_rain_and_refistol(self):
        g3r = _card("r1", _G3_REZAEL, grade=3, power=13000, shield=0)
        self._set_vc(self.p, g3r)
        self.p.order_zone = [_GATE]

        # 5a. Orcades dumps non-sentinel/non-trigger unit <= VG grade from Deck & shuffles
        fre = _card("fr_dk", _FREIVULVZ, grade=3, power=13000, shield=0)
        pg_dk = _card("pg_dk", _PG, grade=1, power=6000, shield=0, card_type="Normal Unit / Sentinel")
        self.p.deck = [pg_dk, fre, _card("d1", _ORCADES), _card("d2", _DISSECT, grade=1, power=8000)]
        orc_u = self.game.place_unit_on_rc(self.p, _card("orc1", _ORCADES), "FL", called_by_ability=False)
        self.pol.on_place_rc_deck(self.p, orc_u, from_hand=True)
        self.assertIn(fre, self.p.drop)
        self.assertNotIn(pg_dk, self.p.drop)

        # 5b. Flower Rain excludes Sentinel/Trigger/G3 Rezael when reviving from Drop
        self.game.phase = "MAIN"
        self.p.rc["FR"] = None
        self.p.damage = [{"card": _card("dm0", "D0"), "face_up": True}, {"card": _card("dm1", "D1"), "face_up": True}]
        self.p.drop = [
            _card("g3r_d", _G3_REZAEL, grade=3, power=13000, shield=0),
            _card("pg_d", _PG, grade=1, power=6000, shield=0, card_type="Normal Unit / Sentinel"),
            _card("cr_d", _CRIT, grade=0, power=5000, shield=15000, card_type="Critical Trigger"),
            _card("nil_d", _NILBERIS),
        ]
        flo_u = self.game.place_unit_on_rc(self.p, _card("flo1", _FLOWER), "BL", called_by_ability=False)
        self.pol.on_place_rc_deck(self.p, flo_u, from_hand=True)
        self.assertIsNotNone(self.p.rc["FR"])
        self.assertEqual(self.p.rc["FR"].card.name, _NILBERIS)

        # 5c. Refistol On-Place miss -> CC1 (net 0 CB spent)
        self.p.damage = [{"card": _card("dm2", "D2"), "face_up": True}, {"card": _card("dm3", "D3"), "face_up": True}]
        self.p.deck = [_card(f"dk{i}", _ORCADES) for i in range(8)]
        ref_u = self.game.place_unit_on_rc(self.p, _card("ref1", _REFISTOL), "FL", called_by_ability=True)
        fu_before = self.p.face_up_damage_count
        self.pol.on_place_rc_deck(self.p, ref_u, from_hand=False)
        self.assertEqual(self.p.face_up_damage_count, fu_before)

    def test_06_veritas_on_attack_no_overcall_and_discard_priority(self):
        # 6a. 2 non-Freivulvz in Drop + Freivulvz in Hand -> Veritas reserves open front slot (no overcall)
        ver = _card("v1", _VERITAS, grade=4, power=13000, shield=0, card_type="Normal Unit / Triple Drive")
        self._set_vc(self.p, ver)
        self.p.order_zone = [_GATE]
        self.p.damage = [{"card": _card("dm0", "D0"), "face_up": True}]
        fre_h = _card("fr_h", _FREIVULVZ, grade=3, power=13000, shield=0)
        nil_d = _card("nil_d", _NILBERIS)
        orc_d = _card("orc_d", _ORCADES)
        self.p.hand = [fre_h]
        self.p.drop = [nil_d, orc_d]
        self.pol.on_attack_deck(self.p, self.opp, self.p.vc)
        names_rc = {u.card.name for u in self.p.rc.values() if u is not None}
        self.assertIn(_FREIVULVZ, names_rc)
        self.assertIn(_NILBERIS, names_rc)

        # 6b. Cost guard: if Drop & Hand have no valid Veritas targets (or only Grade 4 Veritas with empty Drop), skip CB1
        self.p.damage = [{"card": _card("dm1", "D1"), "face_up": True}]
        v_copy = _card("vc_dup", _VERITAS, grade=4, power=13000, shield=0, card_type="Normal Unit / Triple Drive")
        self.p.hand, self.p.drop = [v_copy], []
        self.p.vc.used_1_per_turn.clear()
        self.pol.on_attack_deck(self.p, self.opp, self.p.vc)
        self.assertEqual(self.p.face_up_damage_count, 1)
        self.assertIn(v_copy, self.p.hand)

        # 6c. Discard priority: VC skill cost discards redundant 0-shield Veritas before Freivulvz
        self.game.turn_player_key = self.p.key
        self.p.hand = [fre_h, v_copy]
        self.assertEqual(self.pol.choose_discard_card(self.p, for_stride=False, is_guard_step=False), v_copy)

        # 6d. Opponent-turn discard protects 10k shield Oriflamme over 0-shield Veritas
        self.game.turn_player_key = self.opp.key
        ori = _card("ori1", _BLITZ, grade=2, power=0, shield=10000, card_type="Blitz Order")
        self.p.hand = [ori, v_copy]
        self.assertEqual(self.pol.choose_discard_card(self.p, for_stride=False, is_guard_step=False), v_copy)

    def test_07_five_battle_sequence_restand_and_refistol_5th_pg_lock(self):
        # Verify attack sequence, Freivulvz restand (-3 Drive, bottom 2 PTB, +Power), and Battle #5 Refistol PG Lock
        ver = _card("v1", _VERITAS, grade=4, power=13000, shield=0, card_type="Normal Unit / Triple Drive")
        self._set_vc(self.p, ver)
        self.p.order_zone = [_GATE]
        orc_u = self.game.place_unit_on_rc(self.p, _card("orc", _ORCADES), "FL", called_by_ability=False)
        nil_u = self.game.place_unit_on_rc(self.p, _card("nil", _NILBERIS), "FR", called_by_ability=False)
        self.assertEqual(self.pol.pick_next_attacker_slot(self.p), "FL")

        # Simulate battle 1 & 2 clearing front row -> battle 3 VC attacks
        self.p.rc["FL"] = None
        self.p.rc["FR"] = None
        self.p.battles_this_turn = 3
        self.assertEqual(self.pol.pick_next_attacker_slot(self.p), "VC")

        # Call Freivulvz + Refistol via VG ability for battles 4 & 5
        fre_u = self.game.place_unit_on_rc(self.p, _card("fr1", _FREIVULVZ, grade=3, power=13000, shield=0), "FL", called_by_ability=True, called_by_vg=True, source_card=_VERITAS)
        ref_u = self.game.place_unit_on_rc(self.p, _card("rf1", _REFISTOL), "FR", called_by_ability=True, called_by_vg=True, source_card=_VERITAS)
        ptb1 = _card("ptb1", _REFISTOL)
        ptb2 = _card("ptb2", _FREIVULVZ, grade=3, power=13000, shield=0)
        self.p.drop = [ptb1, ptb2]
        self.p.vc.rested = True
        self.p.deck = [_card("dk0", "TopCard")]

        # After VC attacks -> EOB Freivulvz restands Veritas (-3 Drive -> 0 total) & bottoms 2 PTB
        self.pol.on_end_of_battle_deck(self.p, self.p.vc, None, "")
        self.assertFalse(self.p.vc.rested)
        self.assertTrue(fre_u.rested)
        self.assertTrue(self.p.vg_restood_this_battle_phase)
        self.assertEqual(self.game.get_unit_drive(self.p, self.p.vc), 0)
        self.assertEqual(self.p.deck[-2:], [ptb2, ptb1])

        # Battle 4 = rested Veritas stands; Battle 5 = Refistol sets sentinel_restrict_current_battle
        self.assertEqual(self.pol.pick_next_attacker_slot(self.p), "VC")
        self.p.vc.rested = True
        self.p.battles_this_turn = 5
        self.p.damage = [{"card": _card(f"dm{i}", f"D{i}"), "face_up": True} for i in range(4)]
        self.p.sentinel_restrict_current_battle = False
        self.pol.on_attack_deck(self.p, self.opp, ref_u)
        self.assertTrue(self.p.sentinel_restrict_current_battle)
        self.assertEqual(ref_u.power_battle, 10000)

    def test_08_guard_prescription_angel_and_dissection_timing(self):
        # 8a. Prescription Angel ignores Blitz Order in Damage, calls Idylon 20k, pays EB2, & null VC guard
        self.p.vc = None
        self.assertEqual(self.pol.on_when_vg_attacked_auto(self.p, self.opp, UnitState(_card("ea", "Enemy"), "VC"), 25000, 13000), 13000)

        ver = _card("v1", _VERITAS, grade=4, power=13000, shield=0, card_type="Normal Unit / Triple Drive")
        self._set_vc(self.p, ver)
        self.p.rc["BR"] = UnitState(_card("pa1", _PRESC, grade=1, power=8000), "BR")
        self.p.deck = [_card("dk0", "Top1"), _card("dk1", "Top2"), _card("dk2", "Top3")]
        self.p.energy = 3
        blitz_dmg = {"card": _card("bz", _BLITZ, grade=2, power=0, shield=10000, card_type="Blitz Order"), "face_up": True}
        idy_dmg = {"card": _card("idy", _IDYLON, grade=0, power=4000, shield=5000, card_type="Trigger Unit (Draw)"), "face_up": True}
        fu_other = {"card": _card("o_dm", _ORCADES), "face_up": True}
        self.p.damage = [blitz_dmg, idy_dmg, fu_other]
        opp_vc = UnitState(_card("ea", "Enemy", grade=3, power=13000, shield=0), "VC")
        self.opp.vc = opp_vc
        new_def = self.pol.on_when_vg_attacked_auto(self.p, self.opp, opp_vc, 28000, 13000)
        self.assertEqual(new_def, 33000)  # +20000 Idylon shield
        self.assertEqual(self.p.energy, 1)  # Paid EB2 for Idylon +15k shield
        self.assertFalse(blitz_dmg["face_up"])  # Flipped non-unit Blitz Order face-down for CB1 first
        self.assertTrue(fu_other["face_up"])
        self.assertIn(idy_dmg["card"], self.p.gc)
        self.assertIsNone(self.p.rc["BR"])

        # 8b. Defer Prescription Angel when PG handles Crit 2+ / lethal, UNLESS Sentinel is restricted by Refistol #5
        self.p.rc["BR"] = UnitState(_card("pa2", _PRESC, grade=1, power=8000), "BR")
        self.p.hand = [_card("pg1", _PG, grade=1, power=6000, shield=0, card_type="Normal Unit / Sentinel")]
        opp_vc.crit_turn = 1
        self.assertEqual(self.pol.on_when_vg_attacked_auto(self.p, self.opp, opp_vc, 30000, 13000), 13000)
        self.opp.sentinel_restrict_current_battle = True
        heal_dmg = {"card": _card("hl", _HEAL, grade=0, power=5000, shield=15000, card_type="Trigger Unit (Heal)"), "face_up": True}
        self.p.damage.append(heal_dmg)
        self.assertEqual(self.pol.on_when_vg_attacked_auto(self.p, self.opp, opp_vc, 25000, 13000), 28000)
        self.opp.sentinel_restrict_current_battle = False

        # 8c. should_preserve_in_hand_for_guard protects ride target & last fodder on non-lethal, releases on lethal
        g3r = _card("r1", _G3_REZAEL, grade=3, power=13000, shield=0)
        self._set_vc(self.p, g3r)
        ver_h = _card("vh1", _VERITAS, grade=4, power=13000, shield=0, card_type="Normal Unit / Triple Drive")
        self.assertTrue(self.pol.should_preserve_in_hand_for_guard(self.p, ver_h, is_lethal=False))
        self.assertFalse(self.pol.should_preserve_in_hand_for_guard(self.p, ver_h, is_lethal=True))

        # 8d. Dissection holds boost for VC Drive CC1 and preserves 1 Soul when Divine Skill unused
        self.p.damage = [{"card": _card("fd", "FaceDown"), "face_up": False}]
        self.p.soul = [_card("s1", _G3_REZAEL, grade=3, power=13000, shield=0), _card("s2", _AZENCIEL)]
        dis_u = UnitState(_card("d1", _DISSECT, grade=1, power=8000), "BL")
        orc_u = UnitState(_card("orc", _ORCADES), "FL")
        self.p.rc["BL"], self.p.rc["FL"] = dis_u, orc_u
        self.assertFalse(self.pol.should_boost_attack(self.p, "FL", orc_u, dis_u))
        self.assertTrue(self.pol.should_boost_attack(self.p, "VC", self.p.vc, dis_u))

        # With only 1 Soul and divine_skill_used_game == False (non-soul-entering attacker) -> Dissection EOB keeps last Soul!
        ref_u = UnitState(_card("ref", _REFISTOL), "FL")
        self.p.rc["FL"] = ref_u
        self.p.divine_skill_used_game = False
        self.p.soul = [_card("s_only", _AZENCIEL)]
        self.pol.on_end_of_battle_deck(self.p, ref_u, dis_u, "BL")
        self.assertIsNotNone(self.p.rc["BL"])
        self.assertEqual(len(self.p.soul), 1)


if __name__ == "__main__":
    unittest.main()
