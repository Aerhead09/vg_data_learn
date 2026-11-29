"""
Comprehensive 6-Gate Legality, Architecture & CR 4.59 Verification Suite for LiaelDraconisPolicy
================================================================================================
Enforces every invariant from strategy/Agent.md, strategy/EngineAPI.md,
strategy/CRCheatsheet.md, and strategy/Harness.md across both deck profiles:
- liael_draconis_4gd9x (Decklog 4GD9X)
- liael_draconis_erika_ss22 (DZ-SS22 Erika Myojo Random Master Deck)
"""

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.engine import VanguardGameEngine
from core.models import CardInstance, UnitState
from runners.match_runner import run_matchup
from heuristics import create_deck_policy
from heuristics.base_policy import BaseDeckPolicy
from heuristics.liael_odium import LiaelOdiumPolicy
from heuristics.liael_draconis import (
    LiaelDraconisPolicy,
    MulliganDiscardMixin,
    RideStrideMixin,
    MainPhaseMixin,
    BattlePhaseMixin,
    GuardDefenseMixin,
)
from heuristics.liael_draconis._cards import pick_deploy_slot
from heuristics.liael_draconis.main_phase import MAX_MAIN_ACTIONS
from heuristics.liael_draconis.battle_phase import MAX_ATTACKS_PER_TURN
from heuristics.liael_draconis_policy import LiaelDraconisPolicy as LegacyShimDraconisPolicy

_DRAC = "聖なる時の運命者 リィエル゠ドラコニス"
_AMORTA = "時の運命者 リィエル゠アモルタ"
_AEGIS = "アイジスメア・ドラゴン"
_PALLAD = "パラディウムジール・ドラゴン"
_DISS = "ディセクション・エンジェル"
_EUPH = "昂薬の魔法 ユユリア"
_ALPACC = "天音の楽士 アルパック"
_INVIG = "インヴィガレイト・セージ"
_NEBULA = "星海より手繰る星霧騎士の道"
_GRAIL = "恩寵湛えし聖なる杯"


def _card(uid, name, grade=1, power=8000, shield=5000, ctype="Normal Unit", is_sentinel=False, is_ticket=False):
    ct = f"{ctype} (Sentinel)" if is_sentinel and "Sentinel" not in ctype else ctype
    return CardInstance(
        uid=uid,
        name=name,
        base_grade=grade,
        base_power=power,
        base_shield=shield,
        card_type=ct,
        clan_nation="Keter Sanctuary",
        is_pseudo_ticket=is_ticket,
    )


class TestLiaelDraconisLegality6Gates(unittest.TestCase):

    def setUp(self):
        self.game = VanguardGameEngine(
            p1_profile="liael_draconis_4gd9x",
            p2_profile="liael_draconis_erika_ss22",
            seed=42,
            verbose=False,
        )
        self.p1 = self.game.p1
        self.p2 = self.game.p2
        self.pol = LiaelDraconisPolicy(self.game)

    def test_gate1_api_file_size_mro_and_factory(self):
        """Gate 1: All files <= 10 KB, __init__.py <= 3 KB, exact MRO, factory routing for both Draconis & Odium."""
        pkg = ROOT_DIR / "heuristics" / "liael_draconis"
        for pyf in sorted(pkg.glob("*.py")):
            if pyf.name == "__init__.py":
                continue
            sz = pyf.stat().st_size
            self.assertLessEqual(sz, 10240, f"{pyf.name} exceeds 10 KB ({sz} bytes)")

        init_sz = (pkg / "__init__.py").stat().st_size
        self.assertLessEqual(init_sz, 3072, f"__init__.py exceeds 3 KB ({init_sz} bytes)")

        self.assertIs(LegacyShimDraconisPolicy, LiaelDraconisPolicy)
        expected_mro = [
            LiaelDraconisPolicy,
            MulliganDiscardMixin,
            RideStrideMixin,
            MainPhaseMixin,
            BattlePhaseMixin,
            GuardDefenseMixin,
            BaseDeckPolicy,
        ]
        self.assertEqual(list(LiaelDraconisPolicy.__mro__[:7]), expected_mro)
        self.assertIsInstance(create_deck_policy(self.game, self.p1), LiaelDraconisPolicy)
        self.assertIsInstance(create_deck_policy(self.game, self.p2), LiaelDraconisPolicy)

        # Ensure Liael=Odium routing remains intact and not shadowed
        g_od = VanguardGameEngine("liael_odium_utlsu", "altmile_tuning_1", seed=42, verbose=False)
        self.assertIsInstance(create_deck_policy(g_od, g_od.p1), LiaelOdiumPolicy)

    def test_gate2_cr459_legality(self):
        """Gate 2: Persona Shield ticket protected, Order Limit <= 1, Gratias Gradale ride-lock, Alpacc & Invigorate shields."""
        ticket = _card(9001, "Ticket: Persona Shield", grade=0, power=0, shield=0, ctype="Blitz Order Ticket", is_ticket=True)
        pg = _card(9002, _AEGIS, grade=1, power=6000, shield=0, is_sentinel=True)
        neb = _card(9003, _NEBULA, grade=3, power=0, shield=0, ctype="Normal Order")
        self.game.turn_player_key = self.p1.key
        self.p1.hand = [ticket, pg, neb]
        chosen = self.pol.choose_discard_card(self.p1, for_stride=False)
        self.assertIsNotNone(chosen)
        self.assertEqual(chosen.name, _NEBULA)
        self.assertFalse(chosen.is_pseudo_ticket)

        # Alpacc +5k shield vs G3+ attacker; Invigorate Sage +15k shield on 2nd+ attack
        self.p2.vc = UnitState(_card(9004, _DRAC, grade=3, power=13000, shield=0), "VC")
        alp = _card(9005, _ALPACC, grade=0, power=4000, shield=15000, ctype="Trigger Unit (Front)")
        inv = _card(9006, _INVIG, grade=0, power=4000, shield=10000, ctype="Trigger Unit (Heal)")
        self.assertEqual(self.game.get_card_shield_value(self.p1, self.p2, alp), 20000)
        self.p2.battles_this_turn = 1
        self.assertEqual(self.game.get_card_shield_value(self.p1, self.p2, inv), 10000)
        self.p2.battles_this_turn = 2
        self.assertEqual(self.game.get_card_shield_value(self.p1, self.p2, inv), 25000)

        # Order limit: 2 Nebula Orders cannot both fire in 1 turn
        self.p1.vc = UnitState(_card(9007, _DRAC, grade=3, power=13000, shield=0), "VC")
        self.p1.rc = {s: None for s in ("FL", "FR", "BL", "BC", "BR")}
        self.p1.drop = [_card(9008, _NEBULA, grade=3, power=0, shield=0, ctype="Normal Order")]
        self.p1.hand = [_card(9009, _NEBULA, grade=3, power=0, shield=0, ctype="Normal Order")]
        self.pol.execute_main_phase(self.p1)
        self.assertLessEqual(self.p1.orders_played_this_turn, self.p1.order_limit_this_turn)

        # Gratias Gradale cannot be played if already ridden this turn
        self.p2.vc = UnitState(_card(9010, _DRAC, grade=3, power=13000, shield=0), "VC")
        self.p2.ridden_this_turn = True
        self.p2.orders_played_this_turn = 0
        self.p2.regalis_piece_used_game = False
        self.p2.hand = [_card(9011, _GRAIL, grade=3, power=0, shield=0, ctype="Normal Order (Regalis Piece)")]
        self.pol.execute_main_phase(self.p2)
        self.assertFalse(self.p2.persona_ride_active)
        self.assertFalse(self.p2.regalis_piece_used_game)

    def test_gate3_sentinel_call_gate(self):
        """Gate 3: Sentinels (Aegismare & Palladium Zeal) are NEVER called to RC."""
        self.game.turn = 3
        for pl, pg_name in ((self.p1, _AEGIS), (self.p2, _PALLAD)):
            pl.vc = UnitState(_card(9020, _DRAC, grade=3, power=13000, shield=0), "VC")
            pl.rc = {s: None for s in ("FL", "FR", "BL", "BC", "BR")}
            pl.hand = [
                _card(9021, pg_name, grade=1, power=6000, shield=0, is_sentinel=True),
                _card(9022, pg_name, grade=1, power=6000, shield=0, is_sentinel=True),
            ]
            pl.drop = []
            self.pol.execute_main_phase(pl)
            for u in pl.rc.values():
                if u is not None:
                    self.assertFalse(u.card.is_sentinel, f"Sentinel '{u.card.name}' called to RC!")

    def test_gate4_board_symmetry_and_jp_dissection(self):
        """Gate 4: Back-row includes ('BL', 'BC', 'BR') and JP Dissection Angel gets +2k on both turns."""
        self.p1.rc = {
            "FL": UnitState(_card(9030, "F1", grade=2, power=10000), "FL"),
            "FR": UnitState(_card(9031, "F2", grade=2, power=10000), "FR"),
            "BL": UnitState(_card(9032, "B1", grade=1, power=8000), "BL"),
            "BC": None,
            "BR": UnitState(_card(9033, "B3", grade=1, power=8000), "BR"),
        }
        euph = _card(9034, _EUPH, grade=1, power=8000)
        self.assertEqual(pick_deploy_slot(self.p1, euph), "BC")

        diss_u = UnitState(_card(9035, _DISS, grade=1, power=8000), "BC")
        self.p1.rc["BC"] = diss_u
        self.p2.vc = UnitState(_card(9036, _DRAC, grade=3, power=13000, shield=0), "VC")
        self.assertEqual(self.game.get_unit_power(self.p1, diss_u, is_turn_player=True), 10000)
        self.assertEqual(self.game.get_unit_power(self.p1, diss_u, is_turn_player=False), 10000)

    def test_gate5_shuffle_and_determinism(self):
        """Gate 5: Identical seeds produce identical outcomes for both Draconis decks."""
        r1 = run_matchup("liael_draconis_4gd9x", "altmile_tuning_1", total_matches=4, seed_base=42)
        r2 = run_matchup("liael_draconis_4gd9x", "altmile_tuning_1", total_matches=4, seed_base=42)
        self.assertEqual(r1["total_d1_wins"], r2["total_d1_wins"])
        self.assertEqual(r1["avg_turns"], r2["avg_turns"])

        e1 = run_matchup("liael_draconis_erika_ss22", "altmile_tuning_1", total_matches=4, seed_base=77)
        e2 = run_matchup("liael_draconis_erika_ss22", "altmile_tuning_1", total_matches=4, seed_base=77)
        self.assertEqual(e1["total_d1_wins"], e2["total_d1_wins"])
        self.assertEqual(e1["avg_turns"], e2["avg_turns"])

    def test_gate6_loop_bounds_and_smoke_matchups(self):
        """Gate 6: Hard loop bounds enforced and mirror/meta smoke matches complete with 0 sentinel RC calls."""
        self.assertEqual(MAX_MAIN_ACTIONS, 12)
        self.assertEqual(MAX_ATTACKS_PER_TURN, 6)

        self.p1.battles_this_turn = MAX_ATTACKS_PER_TURN
        self.p1.vc = UnitState(_card(9040, _DRAC, grade=3, power=13000, shield=0), "VC")
        self.assertIsNone(self.pol.pick_next_attacker_slot(self.p1))

        res = run_matchup("liael_draconis_4gd9x", "liael_draconis_erika_ss22", total_matches=4, seed_base=100)
        self.assertEqual(res["total_matches"], 4)
        self.assertEqual(res["d1_telemetry"][_AEGIS].called_to_rc, 0)
        self.assertEqual(res["d2_telemetry"][_PALLAD].called_to_rc, 0)

        res50 = run_matchup("liael_draconis_50kdr", "liael_draconis_4gd9x", total_matches=4, seed_base=200)
        self.assertEqual(res50["total_matches"], 4)
        self.assertEqual(res50["d1_telemetry"][_PALLAD].called_to_rc, 0)


if __name__ == "__main__":
    unittest.main()
