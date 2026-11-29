"""
Comprehensive 6-Gate Legality, Architecture & CR 4.59 Verification Suite for RezaelPolicy.
Enforces every invariant from strategy/Agent.md, strategy/EngineAPI.md, strategy/CRCheatsheet.md,
and strategy/Harness.md without running full Monte Carlo simulations.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.engine import VanguardGameEngine
from core.models import CardInstance, UnitState
from core.orchestrator import HeuristicPolicyEngine
from runners.match_runner import run_matchup
from heuristics.base_policy import BaseDeckPolicy
from heuristics.rezael import (
    BattlePhaseMixin,
    GuardDefenseMixin,
    MainPhaseMixin,
    MulliganDiscardMixin,
    RezaelPolicy,
    RideStrideMixin,
)
from heuristics.rezael.battle_phase import MAX_ATTACKS_PER_TURN
from heuristics.rezael.main_phase import MAX_MAIN_ACTIONS
from heuristics.rezael_policy import RezaelPolicy as LegacyRezaelPolicy

_BENTESTA = "G1 Sincere Scout, Bentesta"
_AZENCIEL = "G2 Knight of True Courage, Azenciel"
_G3_REZAEL = "G3 Fated One of Miracles, Rezael"
_VERITAS = "G4 Miracle of the Moon, Rezael Veritas"
_FREIVULVZ = "G3 Phantasm True Beast of Twin Skies, Freivulvz"
_ORCADES = "G2 Knight of Vast Grace, Orcades"
_FLOWER = "G2 Flower Rain Angel"
_REFISTOL = "G2 Phantasm True Beast of Miracles, Refistol"
_PRESC = "G1 Prescription Angel"
_BLITZ = "G2 Forefront Oriflamme (Sworn Battle Flag)"
_PG = "G1 Sentinel (PG)"
_ELEM_CREST = "G1 Elementaria Sanctitude (Crest Ver.)"
_GATE = "Token: Gate of the Moon"


def _make_card(
    uid: str,
    name: str,
    grade: int = 2,
    power: int = 10000,
    shield: int = 5000,
    card_type: str = "Normal Unit",
    is_sentinel: bool = False,
    is_pseudo_ticket: bool = False,
) -> CardInstance:
    ct = f"{card_type} / Sentinel" if is_sentinel and "Sentinel" not in card_type else card_type
    return CardInstance(
        uid=uid,
        name=name,
        base_grade=grade,
        base_power=power,
        base_shield=shield,
        card_type=ct,
        clan_nation="Keter Sanctuary",
        is_pseudo_ticket=is_pseudo_ticket,
    )


class TestRezaelLegality6Gates(unittest.TestCase):
    """Automated 6-Gate legality and structural test suite for RezaelPolicy."""

    # ------------------------------------------------------------------
    # GATE 1: API Signature, Mixin Size Caps & Stateless Architecture
    # ------------------------------------------------------------------
    def test_gate1_api_and_file_size(self):
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        pkg_dir = os.path.join(base_dir, "heuristics", "rezael")
        mixin_files = [
            "mulligan_and_discard.py",
            "ride_and_stride.py",
            "main_phase.py",
            "battle_phase.py",
            "guard_and_defense.py",
        ]
        for fname in mixin_files:
            fpath = os.path.join(pkg_dir, fname)
            self.assertTrue(os.path.isfile(fpath), f"Missing mixin file: {fname}")
            size = os.path.getsize(fpath)
            self.assertLessEqual(size, 10240, f"{fname} is {size} bytes (> 10 KB)")
            self.assertLessEqual(size, 10000, f"{fname} is {size} bytes (> 10000 B)")

        init_path = os.path.join(pkg_dir, "__init__.py")
        self.assertTrue(os.path.isfile(init_path))
        self.assertLessEqual(os.path.getsize(init_path), 3072)

        self.assertIs(LegacyRezaelPolicy, RezaelPolicy)
        for cls in (
            MulliganDiscardMixin,
            RideStrideMixin,
            MainPhaseMixin,
            BattlePhaseMixin,
            GuardDefenseMixin,
            BaseDeckPolicy,
        ):
            self.assertTrue(issubclass(RezaelPolicy, cls))

        game = VanguardGameEngine(
            "rezael_veritas", "altmile_tuning_1_preconstruct", seed=1, verbose=False
        )
        policy = RezaelPolicy(game)
        self.assertEqual(set(policy.__dict__.keys()), {"game"})
        self.assertTrue(hasattr(MulliganDiscardMixin, "mulligan_mixin_called_count"))

    # ------------------------------------------------------------------
    # GATE 2: CR 4.59 Legality (Ticket CR 15.5, Persona Ride, VG Grade Sum, Prescription Order Filter, Freivulvz Rest Intercept)
    # ------------------------------------------------------------------
    def test_gate2_cr459_legality(self):
        game = VanguardGameEngine(
            "rezael_veritas", "altmile_tuning_1_preconstruct", seed=10, verbose=False
        )
        p, opp = game.p1, game.p2
        policy = HeuristicPolicyEngine(game).policy_for(p)
        g3r = _make_card("r1", _G3_REZAEL, grade=3, power=13000, shield=0)
        p.vc = UnitState(g3r, "VC")

        # 2a. Ticket: Persona Shield never discarded on own turn (CR 15.5)
        game.turn_player_key = p.key
        ticket = _make_card("t1", "Persona Shield", grade=0, power=0, shield=5000, is_pseudo_ticket=True)
        fodder = _make_card("f1", _ORCADES)
        p.hand = [ticket, fodder]
        self.assertEqual(policy.choose_discard_card(p, for_stride=False, is_guard_step=False), fodder)
        p.hand = [ticket]
        self.assertIsNone(policy.choose_discard_card(p, for_stride=False, is_guard_step=False))

        # 2b. Riding G4 Veritas over G3 Rezael does NOT activate Persona Ride (CR 6.3.8)
        ver = _make_card("v1", _VERITAS, grade=4, power=13000, shield=0, card_type="Normal Unit / Triple Drive")
        p.hand = [ver]
        p.ridden_this_turn = False
        p.persona_ride_active = False
        policy.execute_g3_plus_normal_ride(p)
        self.assertEqual(p.vc.card, ver)
        self.assertFalse(p.persona_ride_active)

        # 2c. G3 Rezael on-attack enforces grade-sum <= damage count and distinct grades
        p.vc = UnitState(g3r, "VC")
        p.rc = {k: None for k in p.rc}
        p.damage = [{"card": _make_card(f"dm{i}", f"Dmg{i}"), "face_up": True} for i in range(2)]
        fre = _make_card("fr1", _FREIVULVZ, grade=3, power=13000, shield=0)
        g2a = _make_card("o1", _ORCADES, grade=2, power=10000)
        g2b = _make_card("n1", "G2 Knight of Swift Bow, Nilberis", grade=2, power=10000)
        g1a = _make_card("d1", "G1 Dissection Angel", grade=1, power=8000)
        p.drop = [fre, g2a, g2b, g1a]
        policy.on_attack_deck(p, opp, p.vc)
        called_grades = [u.card.base_grade for u in p.rc.values() if u is not None]
        self.assertLessEqual(sum(called_grades), 2)
        self.assertEqual(len(called_grades), len(set(called_grades)))

        # 2d. Prescription Angel ignores Blitz Order in Damage Zone (is_unit filter)
        p.vc = UnitState(ver, "VC")
        p.rc = {k: None for k in p.rc}
        p.rc["BR"] = UnitState(_make_card("pa1", _PRESC, grade=1, power=8000), "BR")
        p.deck = [_make_card(f"dk{i}", f"D{i}") for i in range(5)]
        p.damage = [
            {"card": _make_card("bz", _BLITZ, grade=2, power=0, shield=10000, card_type="Blitz Order"), "face_up": True},
            {"card": _make_card("other", _ORCADES, grade=2, power=10000, shield=5000), "face_up": True},
        ]
        new_def = policy.on_when_vg_attacked_auto(p, opp, UnitState(_make_card("ea", "Enemy", 3, 13000, 0), "VC"), 28000, 13000)
        self.assertEqual(new_def, 13000)
        self.assertIsNotNone(p.rc["BR"])

        # 2e. Freivulvz can intercept from Rest with Gate of the Moon + lethal bypasses preservation
        p.order_zone = [_GATE]
        fre_u = UnitState(_make_card("fr_i", _FREIVULVZ, grade=3, power=13000, shield=5000), "FL")
        fre_u.rested = True
        p.rc["FL"] = fre_u
        self.assertTrue(game.can_unit_intercept(p, fre_u))
        self.assertFalse(policy.should_preserve_intercept(p, "FL", fre_u, 5000, True))

    # ------------------------------------------------------------------
    # GATE 3: Sentinel Call Gate (Main Phase, Flower Rain, G3 Rezael, G4 Veritas)
    # ------------------------------------------------------------------
    def test_gate3_sentinel_call_gate(self):
        game = VanguardGameEngine(
            "rezael_veritas", "altmile_tuning_1_preconstruct", seed=20, verbose=False
        )
        p, opp = game.p1, game.p2
        policy = HeuristicPolicyEngine(game).policy_for(p)
        ver = _make_card("v1", _VERITAS, grade=4, power=13000, shield=0, card_type="Normal Unit / Triple Drive")
        p.vc = UnitState(ver, "VC")
        p.rc = {k: None for k in p.rc}
        p.damage = [{"card": _make_card(f"d{i}", f"D{i}"), "face_up": True} for i in range(5)]

        pg = _make_card("pg", _PG, grade=1, power=6000, shield=0, is_sentinel=True)
        elem = _make_card("el", _ELEM_CREST, grade=1, power=6000, shield=0, card_type="Blitz Order / Sentinel", is_sentinel=True)
        p.hand = [pg, elem]
        p.drop = [pg]
        p.deck = [_make_card("dk1", "G3 Empty Filler", grade=3, power=13000, shield=0)]
        self.assertFalse(policy._main_call_back(p))
        self.assertIn(pg, p.hand)
        self.assertIn(elem, p.hand)

        # Flower Rain & Veritas Drop call skip Sentinel PG
        flo_u = UnitState(_make_card("flo", _FLOWER, grade=2, power=10000), "BL")
        p.rc["BL"] = flo_u
        p.order_zone = [_GATE]
        p.drop = [_make_card("pg_d", _PG, grade=1, power=6000, shield=0, is_sentinel=True)]
        policy.on_place_rc_deck(p, flo_u, from_hand=True)
        policy.on_attack_deck(p, opp, p.vc)
        for slot, u in p.rc.items():
            if u is not None:
                self.assertFalse(u.card.is_sentinel, f"Sentinel illegally called to {slot}")

    # ------------------------------------------------------------------
    # GATE 4: Back-Row Board Symmetry (BL / BC / BR)
    # ------------------------------------------------------------------
    def test_gate4_board_symmetry(self):
        game = VanguardGameEngine(
            "rezael_veritas", "altmile_tuning_1_preconstruct", seed=30, verbose=False
        )
        p = game.p1
        policy = HeuristicPolicyEngine(game).policy_for(p)
        p.vc = UnitState(_make_card("vc", _VERITAS, grade=4, power=13000, shield=0), "VC")
        p.rc = {k: None for k in p.rc}
        p.rc["BL"] = UnitState(_make_card("bl", _PRESC, grade=1, power=8000), "BL")
        p.rc["BR"] = UnitState(_make_card("br", _PRESC, grade=1, power=8000), "BR")
        dis = _make_card("d1", "G1 Dissection Angel", grade=1, power=8000)
        p.hand = [dis]

        self.assertTrue(policy._main_call_back(p))
        self.assertIsNotNone(p.rc["BC"])
        self.assertEqual(p.rc["BC"].card.uid, "d1")

    # ------------------------------------------------------------------
    # GATE 5: Deck Shuffle After Search & Seed Determinism
    # ------------------------------------------------------------------
    def test_gate5_shuffle_and_determinism(self):
        game = VanguardGameEngine(
            "rezael_veritas", "altmile_tuning_1_preconstruct", seed=55, verbose=False
        )
        p = game.p1
        policy = HeuristicPolicyEngine(game).policy_for(p)
        shuffles = []
        orig_shuffle = game.rng.shuffle
        game.rng.shuffle = lambda seq: (shuffles.append(len(seq)), orig_shuffle(seq))

        # 5a. Bentesta miss, Orcades empty, Refistol miss, Gate ACT, Divine Skill all shuffle
        ben = _make_card("b1", _BENTESTA, grade=1, power=8000)
        aze = _make_card("a1", _AZENCIEL, grade=2, power=10000)
        p.vc = UnitState(aze, "VC")
        p.deck = [_make_card(f"dk{i}", _ORCADES) for i in range(10)]
        policy.on_ride(p, ben, aze)

        g3r = _make_card("r1", _G3_REZAEL, grade=3, power=13000, shield=0)
        p.vc = UnitState(g3r, "VC")
        p.order_zone = [_GATE]
        p.damage = [{"card": _make_card(f"dm{i}", f"D{i}"), "face_up": True} for i in range(4)]
        p.soul = [_make_card("s1", _AZENCIEL)]
        p.energy = 6
        p.deck = [_make_card("ptb1", _REFISTOL), _make_card("ptb2", _REFISTOL)] + [_make_card(f"x{i}", _ORCADES) for i in range(8)]
        policy.on_place_rc_deck(p, UnitState(_make_card("o1", _ORCADES), "FL"), from_hand=True)
        policy.on_place_rc_deck(p, UnitState(_make_card("rf1", _REFISTOL), "FL"), from_hand=True)
        policy._main_gate_of_the_moon(p)
        policy._main_divine_skill(p)
        self.assertGreaterEqual(len(shuffles), 5)

        # 5b. Identical seed -> identical 2-match results
        res_a = run_matchup("rezael_veritas", "altmile_tuning_1_preconstruct", total_matches=2, seed_base=77)
        res_b = run_matchup("rezael_veritas", "altmile_tuning_1_preconstruct", total_matches=2, seed_base=77)
        self.assertEqual(res_a["total_d1_wins"], res_b["total_d1_wins"])
        self.assertEqual(res_a["total_d2_wins"], res_b["total_d2_wins"])

    # ------------------------------------------------------------------
    # GATE 6: Loop Bounds & Live 2-Match Smoke Integration
    # ------------------------------------------------------------------
    def test_gate6_integration_and_loop_bounds(self):
        self.assertEqual(MAX_MAIN_ACTIONS, 12)
        self.assertEqual(MAX_ATTACKS_PER_TURN, 6)

        game = VanguardGameEngine(
            "rezael_veritas", "altmile_tuning_1_preconstruct", seed=99, verbose=False
        )
        p = game.p1
        policy = HeuristicPolicyEngine(game).policy_for(p)
        p.rc["FL"] = UnitState(_make_card("fl", _ORCADES), "FL")
        p.battles_this_turn = MAX_ATTACKS_PER_TURN
        self.assertIsNone(policy.pick_next_attacker_slot(p))

        before_mulligan = MulliganDiscardMixin.mulligan_mixin_called_count
        res = run_matchup(
            "rezael_veritas", "altmile_tuning_1_preconstruct", total_matches=2, seed_base=42
        )
        self.assertEqual(res["total_matches"], 2)
        self.assertEqual(res["total_d1_wins"] + res["total_d2_wins"], 2)
        self.assertGreater(MulliganDiscardMixin.mulligan_mixin_called_count, before_mulligan)


if __name__ == "__main__":
    unittest.main()
