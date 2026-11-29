"""
Unit & Integration Test Suite: Chronojet Dragon (Takasaki Finalist 1BMMF2)
==========================================================================
Verifies CR ver. 4.45 and `agent.md` compliance for:
1. Policy instantiation & factory mapping
2. Mulligan contract (zero triggers in keep, strictly adheres to agent.md)
3. Ride Line sequence (Dran -> Masergear acquires Crest & draws 1 -> Smokegear searches G3)
4. Stride step with Balih (discarded for Stride -> superior called to RC as G1)
5. Stride step with Nocturgio (discarded for Stride -> draws 1 card)
6. Crest: Chronojet Dragon continuous power (+5k per face-up G-card to front row, Heart 13k power)
7. Chronodragon Nextage restand loop (attacks -> end of battle: returns to G-Zone, stands Chronojet with Twin Drive)
8. Chronojet Dragon GB2 guard restriction (opponent cannot call G1+ from hand to GC, normal PG blocked, G0 triggers allowed)
9. Upstream Dragon time-leap (attacks at +5k -> bottoms itself -> calls Gigi to back row -> Gigi draws 1)
10. Shield values (Balih 10k shield, Nocturgio 15k shield, Sneering Puppeteer 20k shield)

NOTE: Compliant with user instruction: "jangan dipake match dulu".
"""

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.engine import VanguardGameEngine
from core.orchestrator import HeuristicPolicyEngine
from core.models import UnitState, CardInstance
from heuristics.chronojet_policy import ChronojetPolicy


class TestChronojetPolicy(unittest.TestCase):
    def setUp(self):
        self.game = VanguardGameEngine("chronojet_1bmmf2", "altmile_tuning_1_preconstruct", verbose=False)
        self.orchestrator = HeuristicPolicyEngine(self.game)
        self.policy = self.orchestrator.policy_for(self.game.p1)

    def test_01_policy_instantiation(self):
        """Verifies policy factory maps correctly to ChronojetPolicy."""
        self.assertIsInstance(self.policy, ChronojetPolicy)
        self.assertEqual(self.game.p1.profile_key, "chronojet_1bmmf2")
        self.assertEqual(self.game.p1.vc.card.name, "クロノ・ドラン")

    def test_02_mulligan_contract(self):
        """Verifies select_mulligan_keeps keeps key cards and filters all triggers."""
        p = self.game.p1
        p.hand.clear()
        # Add a mix of cards
        c_balih = CardInstance(1, "スチームファイター バリフ", 3, 13000, 0, "Normal Unit", "Dark States")
        c_upstream = CardInstance(2, "アップストリーム・ドラゴン", 2, 10000, 5000, "Normal Unit", "Dark States")
        c_crit = CardInstance(3, "スチームバトラー ダダシグ", 0, 5000, 15000, "Trigger Unit (Critical)", "Dark States")
        c_heal = CardInstance(4, "スチームメイデン ウルル", 0, 5000, 15000, "Trigger Unit (Heal)", "Dark States")
        c_pg = CardInstance(5, "スチームメイデン アルリム", 1, 8000, 0, "Normal Unit (Sentinel)", "Dark States")

        p.hand = [c_balih, c_upstream, c_crit, c_heal, c_pg]
        keep, put_back = self.policy.select_mulligan_keeps(p)

        self.assertIn(c_balih, keep)
        self.assertIn(c_upstream, keep)
        self.assertIn(c_pg, keep)
        self.assertIn(c_crit, put_back)
        self.assertIn(c_heal, put_back)
        self.assertEqual(len(keep) + len(put_back), 5)

    def test_03_rideline_and_crest(self):
        """Verifies Masergear Dragon in DZ-SS16 reveals G3 from ride deck -> draws 2, bottoms 1 (net +1) WITHOUT Stride Crest."""
        p = self.game.p1
        old_vg = p.vc.card
        new_vg = CardInstance(10, "メーザーギア・ドラゴン", 1, 8000, 5000, "Normal Unit", "Dark States")
        p.vc = UnitState(new_vg, circle="VC")

        init_hand_len = len(p.hand)
        self.policy.on_ride(p, old_vg, new_vg)

        # In DZ-SS16 (Chrono Icon), no Stride Crest is acquired!
        self.assertFalse(p.has_chronojet_crest)
        self.assertNotIn("Crest: Chronojet Dragon", p.crest_zone)
        self.assertEqual(len(p.hand), init_hand_len + 1)

    def test_04_stride_with_balih_superior_call(self):
        """Verifies discarding Balih for Stride calls Balih to RC as effective G1."""
        p = self.game.p1
        vg_g3 = CardInstance(20, "クロノジェット・ドラゴン", 3, 13000, 0, "Normal Unit", "Dark States")
        p.vc = UnitState(vg_g3, circle="VC")
        opp = self.game.p2
        opp.vc = UnitState(CardInstance(21, "G3 Blue Sky Knight, Altmile", 3, 11000, 0, "Normal Unit", "Keter"), circle="VC")

        balih = CardInstance(22, "スチームファイター バリフ", 3, 13000, 0, "Normal Unit", "Dark States")
        p.hand.append(balih)

        self.policy.execute_stride_step(p)

        self.assertTrue(p.stridden_this_turn)
        self.assertEqual(p.vc.card.base_grade, 4)
        # Balih should have been called to RC
        balih_units = [u for u in p.rc.values() if u is not None and "バリフ" in u.card.name]
        self.assertEqual(len(balih_units), 1)

    def test_05_stride_with_nocturgio_draw(self):
        """Verifies discarding Nocturgio for Stride draws 1 card."""
        p = self.game.p1
        vg_g3 = CardInstance(30, "クロノジェット・ドラゴン", 3, 13000, 0, "Normal Unit", "Dark States")
        p.vc = UnitState(vg_g3, circle="VC")
        opp = self.game.p2
        opp.vc = UnitState(CardInstance(31, "G3 Blue Sky Knight, Altmile", 3, 11000, 0, "Normal Unit", "Keter"), circle="VC")

        nocturgio = CardInstance(32, "魂葬竜 ノクタルジオ", 3, 13000, 0, "Normal Unit", "Dark States")
        p.hand.append(nocturgio)
        init_hand = len(p.hand)

        self.policy.execute_stride_step(p)

        self.assertTrue(p.stridden_this_turn)
        # 1 discarded for Stride, 1 drawn from Nocturgio, 1 drawn from Chronojet Heart on-stride (opp has 0 RG) -> net +1 hand
        self.assertEqual(len(p.hand), init_hand + 1)

    def test_06_crest_power_and_heart_power(self):
        """Verifies DZ-SS16 Chrono Icon front row buff: 1+ face-up G -> +5k, 3+ face-up G -> +10k."""
        p = self.game.p1
        heart_c = CardInstance(40, "クロノジェット・ドラゴン", 3, 13000, 0, "Normal Unit", "Dark States")
        p.hearts = [heart_c]
        g_unit = CardInstance(41, "時空竜 フェイトライダー・ドラゴン", 4, 15000, 0, "G Unit", "Dark States")
        p.vc = UnitState(g_unit, circle="VC")

        # Set 2 face up cards in G-Zone -> front row +5000
        g1 = CardInstance(42, "時空竜 フェイトライダー・ドラゴン", 4, 15000, 0, "G Unit", "Dark States", face_up=True)
        g2 = CardInstance(43, "時空竜 フェイトライダー・ドラゴン", 4, 15000, 0, "G Unit", "Dark States", face_up=True)
        p.g_zone = [g1, g2]

        # Base G-Unit (15000) + Heart (13000) + Front row buff (5000) = 33000
        vg_pow = self.game.get_unit_power(p, p.vc, is_turn_player=True)
        self.assertEqual(vg_pow, 33000)

        # Set 3rd face-up in G-Zone -> front row +10000 instead of +5000
        g3 = CardInstance(44, "時空竜 フェイトライダー・ドラゴン", 4, 15000, 0, "G Unit", "Dark States", face_up=True)
        p.g_zone.append(g3)
        vg_pow3 = self.game.get_unit_power(p, p.vc, is_turn_player=True)
        self.assertEqual(vg_pow3, 38000)

    def test_07_nextage_restand_loop(self):
        """Verifies Nextage end-of-battle restands Chronojet with Twin Drive."""
        p = self.game.p1
        p.damage = [{"card": CardInstance(50, "C", 1, 8000, 5000, "Normal Unit", "Dark States"), "face_up": True}]
        p.hand = [CardInstance(51, "DiscardFodder", 1, 8000, 5000, "Normal Unit", "Dark States")]
        p.drop = [CardInstance(52, "クロノジェット・ドラゴン", 3, 11000, 0, "Normal Unit", "Dark States")]

        # Face down nextage in G-zone
        fd_nextage = CardInstance(53, "クロノドラゴン・ネクステージ", 4, 15000, 0, "G Unit", "Dark States", face_up=False)
        g_face_up1 = CardInstance(54, "時空竜 フェイトライダー・ドラゴン", 4, 15000, 0, "G Unit", "Dark States", face_up=True)
        p.g_zone = [fd_nextage, g_face_up1]

        # Active Nextage on VC
        nextage_vc = CardInstance(55, "クロノドラゴン・ネクステージ", 4, 15000, 0, "G Unit", "Dark States")
        p.vc = UnitState(nextage_vc, circle="VC")
        p.hearts = [CardInstance(56, "クロノジェット・ドラゴン", 3, 11000, 0, "Normal Unit", "Dark States")]

        self.policy.on_end_of_battle_deck(p, p.vc, None, "")

        # Nextage should have returned to G-Zone face up, standing Chronojet
        self.assertEqual(p.vc.card.name, "クロノジェット・ドラゴン")
        self.assertFalse(p.vc.rested)
        # Face-up G count: g_face_up1 (1) + flipped fd_nextage (1) + returned nextage_vc (1) = 3 face up!
        # Therefore, Restood Chronojet gets Twin Drive (2 drive checks)!
        self.assertEqual(self.game.get_unit_drive(p, p.vc), 2)

    def test_08_chronojet_gb2_guard_restriction(self):
        """Verifies Chronojet GB2 prevents opponent from calling G1+ from hand to GC (normal PG blocked, G0 allowed)."""
        attacker_p = self.game.p1
        c_jet = CardInstance(60, "クロノジェット・ドラゴン", 3, 11000, 0, "Normal Unit", "Dark States")
        attacker_p.vc = UnitState(c_jet, circle="VC")
        # Set 2 face up cards in G-Zone to activate GB2
        attacker_p.g_zone = [
            CardInstance(61, "G1", 4, 15000, 0, "G Unit", "Dark States", face_up=True),
            CardInstance(62, "G2", 4, 15000, 0, "G Unit", "Dark States", face_up=True)
        ]
        self.assertTrue(attacker_p.gb_count >= 2)

        defender_p = self.game.p2
        defender_p.damage = [{'card': CardInstance(1, 'D', 1, 8000, 5000, 'Normal Unit', 'Keter'), 'face_up': True} for _ in range(5)]
        defender_p.vc = UnitState(CardInstance(99, 'G3 Defender', 3, 13000, 0, 'Normal Unit', 'Keter'), circle='VC')
        # Defender has normal G1 PG and G0 15k Trigger
        g1_pg = CardInstance(63, "G1 Sentinel", 1, 8000, 0, "Normal Unit (Sentinel)", "Keter")
        g0_crit = CardInstance(64, "G0 Critical", 0, 5000, 15000, "Trigger Unit (Critical)", "Keter")
        defender_p.hand = [g1_pg, g0_crit]

        # Under Chronojet GB2, g1_pg cannot be called to GC
        # Run orchestrator battle guard calculation
        guarded = self.orchestrator._execute_guard_step(
            attacker_p=attacker_p,
            defender_p=defender_p,
            attacker_unit=attacker_p.vc,
            atk_power=23000,
            atk_crit=1,
            atk_drive=2
        )

        # G1 PG was NOT used (it's blocked by GB2 guard restrict!)
        self.assertIn(g1_pg, defender_p.hand)
        # G0 Critical was allowed and used to guard!
        self.assertNotIn(g0_crit, defender_p.hand)

    def test_09_upstream_dragon_time_leap(self):
        """Verifies Upstream Dragon attacks with +5k, bottoms itself to call Gigi to back row, and Gigi boosting draws 1."""
        p = self.game.p1
        p.g_zone = [CardInstance(70, "G1", 4, 15000, 0, "G Unit", "Dark States", face_up=True)]
        p.stridden_this_turn = True

        c_upstream = CardInstance(73, "アップストリーム・ドラゴン", 2, 10000, 5000, "Normal Unit", "Dark States")
        u_upstream = self.game.place_unit_on_rc(p, c_upstream, "FL")

        # Attack hook: +5000 power
        self.policy.on_attack_deck(p, self.game.p2, u_upstream)
        self.assertEqual(u_upstream.power_battle, 5000)

        # End of battle hook: bottoms Upstream, calls Gigi to back row
        self.policy.on_end_of_battle_deck(p, u_upstream, None, "BL")

        # Upstream is no longer on FL
        self.assertIsNone(p.rc.get("FL"))
        # Gigi should be in back row
        u_gigi = p.rc.get("BL")
        self.assertIsNotNone(u_gigi)
        self.assertEqual(u_gigi.card.name, "スチームスカラー ジジ")

        # When Gigi boosts in battle, at end of battle it puts itself into soul to draw 1 card!
        init_hand = len(p.hand)
        self.policy.on_end_of_battle_deck(p, self.game.p1.vc, u_gigi, "BL")
        self.assertEqual(len(p.hand), init_hand + 1)
        self.assertIsNone(p.rc.get("BL"))

    def test_10_shield_values(self):
        """Verifies Balih, Nocturgio, and Sneering Puppeteer shield values."""
        defender = self.game.p1
        attacker = self.game.p2
        attacker.vc = UnitState(CardInstance(80, "G3 Altmile", 3, 11000, 0, "Normal Unit", "Keter"), circle="VC")

        c_balih = CardInstance(81, "スチームファイター バリフ", 3, 13000, 0, "Normal Unit", "Dark States")
        sh_balih = self.game.get_card_shield_value(defender, attacker, c_balih)
        self.assertEqual(sh_balih, 10000)

        c_nocturgio = CardInstance(82, "魂葬竜 ノクタルジオ", 3, 13000, 0, "Normal Unit", "Dark States")
        defender.hand.append(CardInstance(83, "G4 Nextage", 4, 15000, 0, "G Unit", "Dark States"))
        sh_nocturgio = self.game.get_card_shield_value(defender, attacker, c_nocturgio)
        self.assertEqual(sh_nocturgio, 15000)

        c_puppeteer = CardInstance(84, "スニアリング・パペティアー", 0, 0, 5000, "Trigger Unit (Draw)", "Dark States")
        defender.energy = 2
        sh_puppeteer = self.game.get_card_shield_value(defender, attacker, c_puppeteer)
        self.assertEqual(sh_puppeteer, 20000)

        # Smokegear Dragon GB1: 5000 base + 5000 GB1 = 10000 shield!
        c_smokegear = CardInstance(85, "スモークギア・ドラゴン", 2, 10000, 5000, "Normal Unit", "Dark States")
        defender.g_zone = [CardInstance(86, "G1", 4, 15000, 0, "G Unit", "Dark States", face_up=True)]
        sh_smokegear = self.game.get_card_shield_value(defender, attacker, c_smokegear)
        self.assertEqual(sh_smokegear, 10000)

    def test_11_faterider_rg_grade_filter(self):
        """Verifies Faterider only targets RGs of Grade <= 2 to prevent searching non-existent G4 in main deck."""
        p = self.game.p1
        p.g_zone = [CardInstance(90, "G1", 4, 15000, 0, "G Unit", "Dark States", face_up=False)]
        p.damage = [{"card": CardInstance(91, "D1", 1, 8000, 5000, "Normal Unit", "Dark States"), "face_up": True}]

        # Put a G3 unit on FR and a G1 unit on BR
        c_g3 = CardInstance(92, "スチームファイター バリフ", 3, 13000, 0, "Normal Unit", "Dark States")
        c_g1 = CardInstance(93, "スチームスカラー ジジ", 1, 8000, 5000, "Normal Unit", "Dark States")
        p.rc["FR"] = UnitState(c_g3, circle="FR")
        p.rc["BR"] = UnitState(c_g1, circle="BR")

        u_faterider = UnitState(CardInstance(94, "時空竜 フェイトライダー・ドラゴン", 4, 15000, 0, "G Unit", "Dark States"), circle="VC")
        p.vc = u_faterider

        self.policy.on_attack_deck(p, self.game.p2, u_faterider)

        # G3 Balih must still be on FR (it must NEVER be bottomed because G3+1=G4 doesn't exist in main deck)
        self.assertIsNotNone(p.rc.get("FR"))
        self.assertEqual(p.rc["FR"].card.name, c_g3.name)
        # G1 Gigi on BR should have been bottomed and replaced by a G2 on FL
        self.assertIsNone(p.rc.get("BR"))
        self.assertIsNotNone(p.rc.get("FL"))
        self.assertEqual(p.rc["FL"].card.base_grade, 2)

    def test_12_chronojet_gb2_bind_power_scaling(self):
        """Verifies Chronojet GB2 grants +5k per Chronojet in Bind Zone (0 if empty)."""
        p = self.game.p1
        p.g_zone = [
            CardInstance(100, "G1", 4, 15000, 0, "G Unit", "Dark States", face_up=True),
            CardInstance(101, "G2", 4, 15000, 0, "G Unit", "Dark States", face_up=True),
        ]
        p.vc = UnitState(CardInstance(102, "クロノジェット・ドラゴン", 3, 13000, 0, "Normal Unit", "Dark States"), circle="VC")
        p.bind.clear()
        self.policy.on_attack_deck(p, self.game.p2, p.vc)
        self.assertEqual(p.vc.power_battle, 0)

        p.vc.power_battle = 0
        p.bind = [
            CardInstance(103, "クロノジェット・ドラゴン", 3, 13000, 0, "Normal Unit", "Dark States"),
            CardInstance(104, "クロノジェット・ドラゴン", 3, 13000, 0, "Normal Unit", "Dark States"),
        ]
        self.policy.on_attack_deck(p, self.game.p2, p.vc)
        self.assertEqual(p.vc.power_battle, 10000)

    def test_13_mystery_flare_on_place_vc_only(self):
        """Verifies Mystery-flare triggers on Stride placement (3+ -> Drive+1, 7+ -> Crit+1, 13+ -> 6 units +10k)."""
        p = self.game.p1
        p.vc = UnitState(CardInstance(110, "クロノジェット・ドラゴン", 3, 13000, 0, "Normal Unit", "Dark States"), circle="VC")
        p.g_zone = [
            CardInstance(111, "時空竜 フェイトライダー・ドラゴン", 4, 15000, 0, "G Unit", "Dark States", face_up=True),
            CardInstance(112, "時空竜 フェイトライダー・ドラゴン", 4, 15000, 0, "G Unit", "Dark States", face_up=True),
            CardInstance(113, "時空竜 ミステリーフレア・ドラゴン", 4, 15000, 0, "G Unit (Triple Drive)", "Dark States", face_up=False),
        ]
        p.hand = [CardInstance(114, "スチームブレス・ドラゴン", 1, 8000, 5000, "Normal Unit", "Dark States")]
        # Bind grade total = 13 (4x G3 + 1x G1)
        p.bind = [CardInstance(120 + i, "クロノジェット・ドラゴン", 3, 13000, 0, "Normal Unit", "Dark States") for i in range(4)]
        p.bind.append(CardInstance(125, "時廻竜 クロックワイズ", 1, 8000, 5000, "Normal Unit", "Dark States"))
        p.rc["FL"] = UnitState(CardInstance(126, "アップストリーム・ドラゴン", 2, 10000, 5000, "Normal Unit", "Dark States"), circle="FL")

        self.policy.execute_stride_step(p)
        self.assertEqual(p.vc.card.name, "時空竜 ミステリーフレア・ドラゴン")
        self.assertEqual(p.vc.drive_turn, 1)  # +1 Drive (NOT +2!)
        self.assertEqual(p.vc.crit_turn, 1)   # +1 Crit
        self.assertEqual(p.vc.power_turn, 10000)
        self.assertEqual(p.rc["FL"].power_turn, 10000)

    def test_14_steam_breath_rc_on_place_and_no_hand_act(self):
        """Verifies DZ-SS16 Steam Breath triggers on RC placement (CB1 -> top 7 G3, +5k) and not from hand."""
        p = self.game.p1
        p.vc = UnitState(CardInstance(130, "クロノジェット・ドラゴン", 3, 13000, 0, "Normal Unit", "Dark States"), circle="VC")
        p.damage = [
            {"card": CardInstance(131, "D1", 1, 8000, 5000, "Normal Unit", "Dark States"), "face_up": True},
            {"card": CardInstance(132, "D2", 1, 8000, 5000, "Normal Unit", "Dark States"), "face_up": True},
        ]
        sb_card = CardInstance(133, "スチームブレス・ドラゴン", 1, 8000, 5000, "Normal Unit", "Dark States")
        u_sb = self.game.place_unit_on_rc(p, sb_card, "BL")
        init_hand = len(p.hand)
        self.policy.on_place_rc_deck(p, u_sb, from_hand=True)
        self.assertEqual(u_sb.power_turn, 5000)
        self.assertEqual(p.face_up_damage_count, 1)
        self.assertGreaterEqual(len(p.hand), init_hand)

    def test_15_nocturgio_ride_g3_draw_and_rc_auto(self):
        """Verifies Nocturgio draws 1 on G3 ride discard and triggers on-place RC when VG is G4."""
        p = self.game.p1
        p.vc = UnitState(CardInstance(140, "クロノジェット・ドラゴン", 3, 13000, 0, "Normal Unit", "Dark States"), circle="VC")
        noct = CardInstance(141, "魂葬竜 ノクタルジオ", 3, 13000, 0, "Normal Unit", "Dark States")
        p.drop.append(noct)
        init_hand = len(p.hand)
        self.policy.on_ride_deck_discard(p, noct)
        self.assertEqual(len(p.hand), init_hand + 1)

        # RC AUTO when VG is G4
        p.vc = UnitState(CardInstance(142, "時空竜 フェイトライダー・ドラゴン", 4, 15000, 0, "G Unit", "Dark States"), circle="VC")
        p.damage = [
            {"card": CardInstance(143, "D1", 1, 8000, 5000, "Normal Unit", "Dark States"), "face_up": True},
            {"card": CardInstance(144, "D2", 1, 8000, 5000, "Normal Unit", "Dark States"), "face_up": True},
        ]
        p.drop = [
            CardInstance(145, "X1", 1, 8000, 5000, "Normal Unit", "Dark States"),
            CardInstance(146, "X2", 1, 8000, 5000, "Normal Unit", "Dark States"),
        ]
        init_soul = len(p.soul)
        u_noct = self.game.place_unit_on_rc(p, noct, "FR")
        self.policy.on_place_rc_deck(p, u_noct, from_hand=True)
        self.assertEqual(len(p.hand), init_hand + 2)
        self.assertEqual(len(p.soul), init_soul + 2)

    def test_16_sneering_puppeteer_sb1_and_wings_removed(self):
        """Verifies Sneering Puppeteer pays SB1 when soul==1 and Wings of Bonds moves to removed_from_fight."""
        p = self.game.p1
        p.energy = 0
        p.soul = [CardInstance(150, "S1", 0, 6000, 5000, "Normal Unit", "Dark States")]
        pup = CardInstance(151, "スニアリング・パペティアー", 0, 5000, 5000, "Trigger Unit (Draw)", "Dark States")
        self.policy.pay_special_gc_cost_on_place(p, pup, 20000)
        self.assertEqual(len(p.soul), 0)

        wings = CardInstance(152, "天へと導く絆の翼", 2, 0, 0, "Blitz Order (Regalis Piece)", "Dark States")
        p.drop.append(wings)
        p.energy = 3
        self.policy.on_ride_deck_discard(p, wings)
        self.assertNotIn(wings, p.drop)
        self.assertIn(wings, p.removed_from_fight)

    def test_17_upstream_gb1_enforced_and_no_drop_revive(self):
        """Verifies Upstream Dragon does NOT revive from drop on ride and does NOT time-leap at GB0."""
        p = self.game.p1
        p.energy = 6
        p.damage = [{"card": CardInstance(160, "D1", 1, 8000, 5000, "Normal Unit", "Dark States"), "face_up": True}]
        up = CardInstance(161, "アップストリーム・ドラゴン", 2, 10000, 5000, "Normal Unit", "Dark States")
        p.drop.append(up)
        old_vg = CardInstance(162, "スモークギア・ドラゴン", 2, 10000, 5000, "Normal Unit", "Dark States")
        new_vg = CardInstance(163, "クロノジェット・ドラゴン", 3, 13000, 0, "Normal Unit", "Dark States")
        p.vc = UnitState(new_vg, circle="VC")
        p.soul.append(old_vg)
        self.policy.on_ride(p, old_vg, new_vg)
        self.assertIn(up, p.drop)
        self.assertIsNone(p.rc.get("FL"))

        # GB0 time leap should NOT trigger
        p.g_zone = []
        u_up = self.game.place_unit_on_rc(p, up, "FL")
        self.policy.on_end_of_battle_deck(p, u_up, None, "BL")
        self.assertEqual(p.rc.get("FL"), u_up)


if __name__ == "__main__":
    unittest.main()
