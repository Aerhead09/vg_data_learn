"""
Deterministic Card-Level Mechanics Verification Suite for LiaelDraconisPolicy
=============================================================================
Verifies exact CR 4.59 & printed card-text behavior for both 4GD9X & DZ-SS22 Erika decks:
1. Rideline Adolfus (SB1 Draw 2, 1 Normal Unit discard vs Order trap) & Elgenia (3+ normal recycle)
2. Liael=Draconis [ACT](VC) (EB4 + bind Drop normal + discard -> Drive +1)
3. Liael=Draconis [AUTO](VC) bind-call + Urte & Ruelle top-5 G3 search + Gabwelius RG Drive Check
4. Liael=Draconis [Divine Skill] (Stand superior ride from Drop/Soul, Drive = 1, no Persona Ride)
5. Almov (EC1, attacks first, EOB Soul +5k front RGs) & Religeal (SB1 top-7 & +5k/+10k CONT)
6. Kikil (+10k bind CONT, max 1 on RC, EOB Soul/Drop + Draw 1)
7. DZ-SS22 staples: Euphyuria (+5k/+2k & SB1 drop recycle), Guragaon (+5k & CC1), Gratias Gradale, Amartinoa OT
8. Liael=Amorta [AUTO](GC) Pseudo-PG (discard 1 + return 2 from Bind, bypasses Sentinel Restrict)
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
from heuristics.liael_draconis import LiaelDraconisPolicy

_DRAC = "聖なる時の運命者 リィエル゠ドラコニス"
_AMORTA = "時の運命者 リィエル゠アモルタ"
_ELG = "麗弦の奏者 エルジェニア"
_ADOL = "愛琴の奏者 アドルファス"
_GAB = "聖竜 ガブエリウス"
_REL = "明刃の騎士 レリジアル"
_KIKIL = "銀鍵の魔法 キキィル"
_ALMOV = "悠弓の騎士 アルモーヴ"
_URTE = "刻天想命 ウルト＆ルエル"
_EUPH = "昂薬の魔法 ユユリア"
_GURA = "ぐらがおん"
_NEBULA = "星海より手繰る星霧騎士の道"
_GRAIL = "恩寵湛えし聖なる杯"
_AMAR = "栄典の光竜神 アマルティノア"


def _c(uid, name, grade=2, power=10000, shield=5000, ctype="Normal Unit"):
    return CardInstance(
        uid=uid, name=name, base_grade=grade, base_power=power, base_shield=shield,
        card_type=ctype, clan_nation="Keter Sanctuary",
    )


class TestLiaelDraconisMechanics(unittest.TestCase):

    def setUp(self):
        self.game = VanguardGameEngine(
            "liael_draconis_4gd9x", "liael_draconis_erika_ss22", seed=42, verbose=False
        )
        self.p = self.game.p1
        self.opp = self.game.p2
        self.pol = LiaelDraconisPolicy(self.game)
        self.orch = HeuristicPolicyEngine(self.game)
        for s in ("FL", "FR", "BL", "BC", "BR"):
            self.p.rc[s] = None
            self.opp.rc[s] = None
        self.game.turn = 3

    def test_01_rideline_adolfus_and_elgenia(self):
        """Adolfus discards a Normal Unit (skipping Orders) to avoid 2-card discard; Elgenia protects Divine target."""
        adol = _c(101, _ADOL, grade=1, power=8000)
        elg = _c(102, _ELG, grade=2, power=10000)
        neb = _c(103, _NEBULA, grade=3, power=0, shield=0, ctype="Normal Order")
        gab = _c(104, _GAB, grade=3, power=13000, shield=0)
        self.p.soul = [_c(100, "Starter", grade=0, power=6000)]
        self.p.hand = [neb, gab]
        self.p.drop = []
        self.p.deck = [_c(105, "Draw1", grade=0, power=5000, ctype="Trigger Unit (Critical)"),
                       _c(106, "Draw2", grade=0, power=5000, ctype="Trigger Unit (Heal)"),
                       _c(107, "DeckStay", grade=0, power=5000, ctype="Trigger Unit (Critical)")]

        self.pol.on_ride(self.p, adol, elg)
        self.assertEqual(len(self.p.soul), 0)
        self.assertEqual(len(self.p.hand), 3)  # 2 + 2 drawn - 1 normal discarded = 3
        self.assertIn(gab, self.p.drop)
        self.assertIn(neb, self.p.hand)  # Order was NOT illegally used as Normal Unit discard

        # Elgenia rode upon by Draconis: with 3 normals + 1 sole Liael in drop (opp G3), protects Liael & returns 3 others
        drac = _c(110, _DRAC, grade=3, power=13000, shield=0)
        amorta_drop = _c(111, _AMORTA, grade=3, power=13000, shield=0)
        n1, n2, n3 = _c(112, "N1"), _c(113, "N2"), _c(114, "N3")
        self.opp.vc = UnitState(_c(115, _DRAC, grade=3, power=13000, shield=0), "VC")
        self.p.vc = UnitState(drac, "VC")
        self.p.soul = [elg]
        self.p.drop = [amorta_drop, n1, n2, n3]
        self.p.hand = []
        self.p.deck = [_c(116, "TopCard")]
        self.pol.on_ride(self.p, elg, drac)
        self.assertIn(amorta_drop, self.p.drop)  # Protected for Divine Skill!
        self.assertEqual(len(self.p.hand), 1)   # Drew 1 card after returning 3 normals!

    def test_02_draconis_act_triple_drive_and_eb_guard(self):
        """Draconis ACT requires EB(4), binds Gabwelius from Drop, discards 1, and grants Drive +1 (3 total)."""
        drac = _c(201, _DRAC, grade=3, power=13000, shield=0)
        gab = _c(202, _GAB, grade=3, power=13000, shield=0)
        neb = _c(203, _NEBULA, grade=3, power=0, shield=0, ctype="Normal Order")
        self.p.vc = UnitState(drac, "VC")
        self.p.drop = [gab]
        self.p.hand = [neb]
        self.p.deck = [_c(204, _GAB, grade=3, power=13000, shield=0)]
        self.p.bind = []

        # Guarded when Energy < 4
        self.p.energy = 3
        self.assertFalse(self.pol._main_activate_draconis_act(self.p))
        self.assertEqual(self.game.get_unit_drive(self.p, self.p.vc), 2)

        # Fires at Energy == 4
        self.p.energy = 4
        self.assertTrue(self.pol._main_activate_draconis_act(self.p))
        self.assertEqual(self.p.energy, 0)
        self.assertIn(gab, self.p.bind)
        self.assertIn(neb, self.p.drop)
        self.assertEqual(self.game.get_unit_drive(self.p, self.p.vc), 3)
        # 1/Turn guard
        self.p.energy = 4
        self.assertFalse(self.pol._main_activate_draconis_act(self.p))

    def test_03_draconis_bind_urte_call_gabwelius_and_rg_drive(self):
        """Draconis binds rested Urte -> top-5 G3 search -> calls Gabwelius -> Gabwelius requires >=4 damage for Drive Check."""
        drac = _c(301, _DRAC, grade=3, power=13000, shield=0)
        urte = _c(302, _URTE, grade=2, power=10000)
        gab_bind = _c(303, _GAB, grade=3, power=13000, shield=0)
        gab_deck = _c(304, _GAB, grade=3, power=13000, shield=0)
        drac_deck = _c(305, _DRAC, grade=3, power=13000, shield=0)
        self.p.vc = UnitState(drac, "VC")
        self.p.rc["FL"] = UnitState(urte, "FL", rested=True)
        self.p.bind = [gab_bind]
        # 4 damage required for Gabwelius's [AUTO](RC) skill!
        self.p.damage = [
            {"card": _c(306 + i, f"D{i}"), "face_up": True} for i in range(4)
        ]
        self.p.soul = []
        self.p.hand = []
        self.p.deck = [drac_deck, gab_deck, _c(311, "Filler1"), _c(312, "Filler2")]

        self.pol.on_attack_deck(self.p, self.opp, self.p.vc, booster=None)
        self.assertIn(urte, self.p.bind)
        self.assertIn(drac_deck, self.p.hand)  # Urte top-5 G3 search resolved!
        self.assertIsNotNone(self.p.rc["FL"])
        self.assertEqual(self.p.rc["FL"].card.name, _GAB)
        self.assertTrue(self.p.rc["FL"].called_by_vg_ability)
        self.assertTrue(self.p.unit_placed_by_divine_vg_this_turn)

        # Official ruling check: at 3 damage, Gabwelius gets NEITHER +5k NOR CB1 Drive Check!
        gab_u = self.p.rc["FL"]
        saved_dmg = self.p.damage.pop()
        cb_before = self.p.face_up_damage_count
        self.pol.on_attack_deck(self.p, self.opp, gab_u, booster=None)
        self.assertEqual(gab_u.power_battle, 0)
        self.assertEqual(self.game.get_unit_drive(self.p, gab_u), 0)
        self.assertEqual(self.p.face_up_damage_count, cb_before)

        # At 4 damage, Gabwelius pays CB1 -> +10k and Drive = 1!
        self.p.damage.append(saved_dmg)
        cb_before = self.p.face_up_damage_count
        self.pol.on_attack_deck(self.p, self.opp, gab_u, booster=None)
        self.assertEqual(gab_u.power_battle, 10000)
        self.assertEqual(self.game.get_unit_drive(self.p, gab_u), 1)
        self.assertEqual(self.p.face_up_damage_count, cb_before - 1)

    def test_04_draconis_divine_skill_stand_ride_drive_one(self):
        """Draconis Divine Skill rides G3 Liael from Drop as [Stand] with Drive=1 when PR/CB/lethal is available."""
        drac1 = _c(401, _DRAC, grade=3, power=13000, shield=0)
        drac2 = _c(402, _DRAC, grade=3, power=13000, shield=0)
        self.p.vc = UnitState(drac1, "VC", rested=True)
        self.opp.vc = UnitState(_c(403, _DRAC, grade=3, power=13000, shield=0), "VC")
        self.opp.damage = [{"card": _c(404, "D1"), "face_up": True}, {"card": _c(405, "D2"), "face_up": True}]
        self.p.drop = [drac2]
        self.p.soul = []
        self.p.damage = []
        self.p.persona_ride_active = False

        # Smart timing: holds Divine Skill when no Persona Ride, 0 CB, and low damage
        self.pol.on_end_of_battle_deck(self.p, self.p.vc, booster=None, back_slot="BC")
        self.assertFalse(self.p.divine_skill_used_game)

        # With CB(1) available, fires Divine Skill cleanly -> Drive = 1 and no Persona Ride
        self.p.damage = [{"card": _c(406, "MyD1"), "face_up": True}]
        self.pol.on_end_of_battle_deck(self.p, self.p.vc, booster=None, back_slot="BC")
        self.assertTrue(self.p.divine_skill_used_game)
        self.assertIs(self.p.vc.card, drac2)
        self.assertFalse(self.p.vc.rested)
        self.assertEqual(self.game.get_unit_drive(self.p, self.p.vc), 1)
        self.assertFalse(self.p.persona_ride_active)
        self.assertIn(drac1, self.p.soul)

    def test_05_almov_sequencing_buff_and_religeal_cont(self):
        """Almov column attacks first, enters Soul -> +5k to all front RGs; Religeal gets +5k / +10k with Gabwelius."""
        self.p.vc = UnitState(_c(501, _DRAC, grade=3, power=13000, shield=0), "VC")
        self.opp.vc = UnitState(_c(502, _DRAC, grade=3, power=13000, shield=0), "VC")
        rel = _c(503, _REL, grade=2, power=10000)
        almov = _c(504, _ALMOV, grade=1, power=8000)
        kikil = _c(505, _KIKIL, grade=2, power=10000)
        self.p.rc["FL"] = UnitState(kikil, "FL")
        self.p.rc["FR"] = UnitState(rel, "FR")
        self.p.rc["BR"] = UnitState(almov, "BR")
        self.p.bind = []

        # Almov-boosted FR attacks BEFORE FL Kikil!
        self.assertEqual(self.pol.pick_next_attacker_slot(self.p), "FR")
        # Religeal CONT: +5k without Gabwelius
        self.assertEqual(self.game.get_unit_power(self.p, self.p.rc["FR"], is_turn_player=True), 15000)
        # Religeal CONT: +10k with Gabwelius in Bind Zone
        self.p.bind.append(_c(506, _GAB, grade=3, power=13000, shield=0))
        self.assertEqual(self.game.get_unit_power(self.p, self.p.rc["FR"], is_turn_player=True), 20000)

        # Almov EOB boost -> Soul -> +5k to ALL front-row RGs (including FL Kikil!)
        self.pol.on_end_of_battle_deck(self.p, self.p.rc["FR"], self.p.rc["BR"], "BR")
        self.assertIsNone(self.p.rc["BR"])
        self.assertIn(almov, self.p.soul)
        self.assertEqual(self.p.almov_front_rg_buff_count, 1)
        self.assertEqual(self.game.get_unit_power(self.p, self.p.rc["FL"], is_turn_player=True), 15000)

    def test_06_kikil_bind_cont_singleton_and_eob_draw(self):
        """Kikil gets +10k if same name in Bind, never double-deploys, and EOB moves to Soul + draws 1."""
        self.p.vc = UnitState(_c(601, _DRAC, grade=3, power=13000, shield=0), "VC")
        k1 = _c(602, _KIKIL, grade=2, power=10000)
        k2 = _c(603, _KIKIL, grade=2, power=10000)
        k_bind = _c(604, _KIKIL, grade=2, power=10000)
        self.p.bind = [k_bind]
        self.p.hand = [k1, k2]
        self.p.soul = []
        self.p.deck = [_c(605, "DrawCard")]

        self.pol.execute_main_phase(self.p)
        kikil_on_rc = [u for u in self.p.rc.values() if u is not None and u.card.name == _KIKIL]
        self.assertEqual(len(kikil_on_rc), 1)
        ku = kikil_on_rc[0]
        self.assertEqual(self.game.get_unit_power(self.p, ku, is_turn_player=True), 20000)

        hand_before = len(self.p.hand)
        self.pol.on_end_of_battle_deck(self.p, ku, None, "BL")
        self.assertIsNone(self.p.rc[ku.circle])
        self.assertIn(ku.card, self.p.soul)
        self.assertEqual(len(self.p.hand), hand_before + 1)

    def test_07_erika_ss22_euphyuria_guragaon_grail_and_amartinoa(self):
        """Verifies Euphyuria recycle, Guragaon +5k/CC1, Gratias Gradale Persona Ride, and Amartinoa OT RG drive."""
        drac = _c(701, _DRAC, grade=3, power=13000, shield=0)
        euph = _c(702, _EUPH, grade=1, power=8000)
        gura = _c(703, _GURA, grade=1, power=8000)
        gab_drop = _c(704, _GAB, grade=3, power=13000, shield=0)
        grail = _c(705, _GRAIL, grade=3, power=0, shield=0, ctype="Normal Order (Regalis Piece)")
        self.p.vc = UnitState(drac, "VC")
        self.p.ridden_this_turn = False
        self.p.regalis_piece_used_game = False
        self.p.orders_played_this_turn = 0
        self.p.hand = [grail]
        self.p.deck = [
            _c(706, "Draw1", grade=0, power=5000, shield=15000, ctype="Trigger Unit (Critical)"),
            _c(707, "Draw2", grade=0, power=5000, shield=15000, ctype="Trigger Unit (Critical)"),
        ]

        # Gratias Gradale activates Persona Ride + Draw 1
        self.pol.execute_main_phase(self.p)
        self.assertTrue(self.p.persona_ride_active)
        self.assertTrue(self.p.regalis_piece_used_game)
        self.assertEqual(len(self.p.hand), 1)

        # Euphyuria boosting Draconis: +7k battle power, SB1 recycles Gabwelius from Drop -> +5k turn to VC
        self.p.rc["BC"] = UnitState(euph, "BC")
        self.p.rc["FL"] = UnitState(_c(708, _GAB, grade=3, power=13000, shield=0), "FL")
        self.p.drop = [gab_drop]
        self.p.soul = [_c(709, "SoulFodder")]
        self.pol.on_attack_deck(self.p, self.opp, self.p.vc, booster=self.p.rc["BC"])
        self.assertEqual(self.p.rc["BC"].power_battle, 7000)
        self.assertEqual(self.p.vc.power_turn, 5000)
        self.assertNotIn(gab_drop, self.p.drop)
        self.assertEqual(self.p.deck[-1], gab_drop)

        # Guragaon +5k CONT & EOB retire CC(1) after Divine VG call
        self.p.unit_placed_by_divine_vg_this_turn = True
        self.p.rc["BL"] = UnitState(gura, "BL")
        self.p.damage = [{"card": _c(710, "FD"), "face_up": False}]
        self.assertEqual(self.game.get_unit_power(self.p, self.p.rc["BL"], is_turn_player=True), 13000)
        self.pol.on_end_of_battle_deck(self.p, self.p.rc["FL"], self.p.rc["BL"], "BL")
        self.assertIsNone(self.p.rc["BL"])
        self.assertEqual(self.p.face_up_damage_count, 1)

        # Amartinoa OverTrigger grants RG drive checks for turn
        amar = _c(711, _AMAR, grade=0, power=5000, shield=50000, ctype="Trigger Unit (OverTrigger)")
        self.p.trigger_zone.append(amar)
        self.game.resolve_trigger_icon(self.p, amar, is_drive_check=True)
        self.assertTrue(self.p.amartinoa_ot_active_turn)
        self.assertEqual(self.game.get_unit_drive(self.p, self.p.rc["FL"]), 1)

    def test_08_amorta_pseudo_pg_bypasses_sentinel_restrict(self):
        """Liael=Amorta [AUTO](GC) discards 1 & returns 2 Bind cards -> guards Fated One VG even under Sentinel Restrict."""
        self.p.vc = UnitState(_c(801, _DRAC, grade=3, power=13000, shield=0), "VC")
        self.opp.vc = UnitState(_c(802, "OppVG", grade=3, power=13000, shield=0), "VC")
        amorta = _c(803, _AMORTA, grade=3, power=13000, shield=0)
        fodder = _c(804, _NEBULA, grade=3, power=0, shield=0, ctype="Normal Order")
        b_gab = _c(805, _GAB, grade=3, power=13000, shield=0)
        b_urte = _c(806, _URTE, grade=2, power=10000)
        b_almov = _c(807, _ALMOV, grade=1, power=8000)
        self.p.hand = [amorta, fodder]
        self.p.bind = [b_gab, b_urte, b_almov]
        self.p.damage = [{"card": _c(810 + i, f"D{i}"), "face_up": True} for i in range(5)]
        self.opp.sentinel_restrict_current_battle = True  # Sentinel Restrict active — Amorta is NOT a Sentinel!

        is_pged = self.orch._execute_guard_step(
            self.opp, self.p, self.opp.vc, atk_power=48000, atk_crit=2, atk_drive=2
        )
        self.assertTrue(is_pged)
        self.assertIn(amorta, self.p.gc)
        self.assertIn(fodder, self.p.drop)
        # Preserved sole Gabwelius in Bind Zone while returning Urte & Almov to deck bottom!
        self.assertEqual(self.p.bind, [b_gab])
        self.assertIn(b_urte, self.p.deck[-2:])
        self.assertIn(b_almov, self.p.deck[-2:])

    def test_09_50kdr_cerrgaon_fire_regalis_and_hikari_shield(self):
        """Verifies 50KDR JP Cerrgaon (+5k CONT & EOB top-2), Fire Regalis Drop call, and Hikari(Future) 20k shield."""
        self.p.vc = UnitState(_c(901, _DRAC, grade=3, power=13000, shield=0), "VC")
        self.opp.vc = UnitState(_c(902, _DRAC, grade=3, power=13000, shield=0), "VC")
        hikari = _c(903, "Divinez 明導ヒカリ(未来)", grade=0, power=4000, shield=15000, ctype="Trigger Unit (Front)")
        self.assertEqual(self.game.get_card_shield_value(self.p, self.opp, hikari), 20000)

        # Fire Regalis played from Drop -> binds self, calls Cerrgaon from top 5, sets regalis_piece_used_game
        fire = _c(904, "煌結晶", grade=3, power=0, shield=0, ctype="Normal Order (Regalis Piece)")
        cerr = _c(905, "せるがおん", grade=1, power=8000, ctype="Normal Unit (High Beast)")
        self.p.drop = [fire]
        self.p.hand = []
        self.p.bind = []
        self.p.orders_played_this_turn = 0
        self.p.regalis_piece_used_game = False
        self.p.deck = [cerr, _c(906, "Top1", grade=0, power=5000, ctype="Trigger Unit (Critical)"),
                       _c(907, "Top2", grade=0, power=5000, ctype="Trigger Unit (Heal)"),
                       _c(908, "Top3"), _c(909, "Top4")]

        self.pol.execute_main_phase(self.p)
        self.assertTrue(self.p.regalis_piece_used_game)
        self.assertIn(fire, self.p.bind)
        cerr_slots = [s for s, u in self.p.rc.items() if u is not None and u.card.name == "せるがおん"]
        self.assertEqual(len(cerr_slots), 1)
        cerr_u = self.p.rc[cerr_slots[0]]
        # Order played this turn -> Cerrgaon CONT +5000 (13,000)
        self.assertEqual(self.game.get_unit_power(self.p, cerr_u, is_turn_player=True), 13000)

        # Cerrgaon EOB boost when rg_count > opp.rg_count -> retires, looks top 2, adds 1 to hand
        self.p.rc["FL"] = UnitState(_c(910, _KIKIL, grade=2, power=10000), "FL")
        hand_before = len(self.p.hand)
        self.pol.resolve_end_of_battle(self.p, self.p.rc["FL"], cerr_u, cerr_slots[0])
        self.assertIsNone(self.p.rc[cerr_slots[0]])
        self.assertIn(cerr, self.p.drop)
        # Both Kikil EOB (+1 draw) and Cerrgaon EOB (+1 top-2 add) trigger cleanly -> +2 cards in hand!
        self.assertEqual(len(self.p.hand), hand_before + 2)

    def test_10_audit_ruling_and_heuristic_fixes(self):
        """Verifies CR 4.17 removal, 0-hand ACT, ACT-before-hand-Nebula, Urte drop bind, SB Draconis, and Amorta hold."""
        # 1. OverTrigger & Forefront Oriflamme move to removed_from_fight (NEVER p.bind!)
        ot = _c(1001, "水界の精霊王 イドスファロ", grade=0, power=5000, shield=50000, ctype="Trigger Unit (OverTrigger)")
        self.p.bind = []
        self.p.removed_from_fight = []
        self.p.trigger_zone.append(ot)
        self.p.deck = [_c(1002, "DrawFiller")]
        self.game.resolve_trigger_icon(self.p, ot, is_drive_check=True)
        self.assertIn(ot, self.p.removed_from_fight)
        self.assertNotIn(ot, self.p.bind)

        orif = _c(1003, "G2 Forefront Oriflamme (Sworn Battle Flag)", grade=2, power=0, shield=0, ctype="Blitz Order")
        self.p.vc = UnitState(_c(1004, _DRAC, grade=3, power=13000, shield=0), "VC")
        self.opp.vc = UnitState(_c(1005, "EnemyVG", grade=3, power=13000, shield=0), "VC")
        self.p.hand = [orif]
        self.p.damage = [{"card": _c(1006 + i, f"Dm{i}"), "face_up": True} for i in range(4)]
        self.p.orders_played_this_turn = 0
        self.orch._execute_guard_step(self.opp, self.p, self.opp.vc, atk_power=25000, atk_crit=1, atk_drive=0)
        self.assertIn(orif, self.p.removed_from_fight)
        self.assertNotIn(orif, self.p.bind)

        # 2. Draconis ACT runs BEFORE hand Nebula Knight Order -> discards Nebula -> plays Nebula from Drop!
        # Also prioritizes Urte in Drop for free Top-5 G3 search!
        self.p.vc = UnitState(_c(1010, _DRAC, grade=3, power=13000, shield=0), "VC")
        self.p.energy = 4
        self.p.orders_played_this_turn = 0
        neb = _c(1011, _NEBULA, grade=3, power=0, shield=0, ctype="Normal Order")
        amorta_hand = _c(1012, _AMORTA, grade=3, power=13000, shield=0)
        urte_drop = _c(1013, _URTE, grade=2, power=10000)
        drac_top = _c(1014, _DRAC, grade=3, power=13000, shield=0)
        rel_top = _c(1015, _REL, grade=2, power=10000)
        self.p.hand = [neb, amorta_hand]
        self.p.drop = [urte_drop]
        self.p.bind = []
        self.p.soul = [_c(1016, _DRAC, grade=3, power=13000, shield=0)]
        self.p.deck = [drac_top, rel_top, _c(1017, "F1"), _c(1018, "F2"), _c(1019, "F3")]
        self.pol.execute_main_phase(self.p)
        self.assertIn(urte_drop, self.p.bind)          # Bound Urte from Drop
        self.assertIn(neb, self.p.bind)                # Discarded Nebula -> Played from Drop -> Bound!
        self.assertIn(drac_top, self.p.hand)           # Urte top-5 added Draconis to hand!
        self.assertIn(amorta_hand, self.p.hand)        # Sole Amorta preserved in hand (not called as vanilla!)
        self.assertEqual(len(self.p.soul), 0)          # Religeal legally SB'd sole Draconis from Soul!

        # 3. Draconis ACT legally fires even at 0 cards in hand (discard is effect, not cost)
        self.p.vc = UnitState(_c(1020, _DRAC, grade=3, power=13000, shield=0), "VC")
        self.p.energy = 4
        self.p.hand = []
        self.p.drop = [_c(1021, _GAB, grade=3, power=13000, shield=0)]
        self.assertTrue(self.pol._main_activate_draconis_act(self.p))
        self.assertEqual(self.game.get_unit_drive(self.p, self.p.vc), 3)


if __name__ == "__main__":
    unittest.main()
