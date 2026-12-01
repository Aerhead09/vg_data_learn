"""
Verification Suite: Exact Blitz-in-DP Guard & Selective UCB1 ISMCTS
===================================================================
Covers:
1. Exact Blitz-in-DP Guard:
   - Oriflamme -> spawned Ticket: Persona Shield 2-order chain inside DP & execution.
   - Non-greedy Blitz preservation when cheaper intercept/hand cover exists.
   - Regalis Piece mutual exclusion (Twincast vs Wings of Bond) & Wings +25k Soul/Drop bind.
   - Stille Nacht dynamic shield (+10k VC / +20k RG / +30k after VG hit) & CR order limits.
   - All 15 archetypes stateless invariant (`policy.__dict__ == {'game'}`), default search off,
     and all 5 EngineAPI.md defensive hooks preserved.
2. Selective UCB1 ISMCTS:
   - Adaptive simulation budget (0 on <=1 action, 8-16 scaling by branching/urgency).
   - Trained `DEFAULT_STATE_VALUE_MODEL` loaded from `data/models/state_value_weights.json`.
   - Battle Phase SO-ISMCTS determinism, live state/RNG isolation, and fair deck determinization.
   - Optional 1-turn lookahead (`lookahead_turns=1`) and opt-in Guard Step UCB1 ISMCTS.
"""

import random
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.engine import VanguardGameEngine
from core.models import CardInstance, CardTelemetry, UnitState
from core.orchestrator import HeuristicPolicyEngine
from core.state_env import VanguardStepEnv
from heuristics import (
    AichiPolicy,
    AltmilePolicy,
    BaseDeckPolicy,
    BavsargraPolicy,
    ChronojetPolicy,
    EstacionPolicy,
    LiaelDraconisPolicy,
    LiaelOdiumPolicy,
    LiciafellPolicy,
    LubnaPolicy,
    NirvanaPolicy,
    OverlordPolicy,
    RezaelPolicy,
    SeraphSnowPolicy,
    VargaPolicy,
    ZerithPolicy,
)
from heuristics.shallow_search import ShallowBattleSearch, compute_adaptive_budget
from heuristics.state_value import DEFAULT_STATE_VALUE_MODEL, DEFAULT_TRAINED_WEIGHTS_PATH
from heuristics.universal_guard import (
    BlitzOrderCandidate,
    enumerate_legal_blitz_bundles,
    solve_minimal_sacrifice_cover,
)


def _card(
    uid: int,
    name: str,
    grade: int = 2,
    power: int = 10000,
    shield: int = 5000,
    card_type: str = "Normal Unit",
    clan_nation: str = "Keter Sanctuary",
    is_pseudo_ticket: bool = False,
) -> CardInstance:
    return CardInstance(
        uid=uid,
        name=name,
        base_grade=grade,
        base_power=power,
        base_shield=shield,
        card_type=card_type,
        clan_nation=clan_nation,
        is_pseudo_ticket=is_pseudo_ticket,
    )


class TestBlitzDPAndUCB1ISMCTS(unittest.TestCase):
    def setUp(self):
        self.game = VanguardGameEngine("altmile_tuning_1", "rezael_veritas", seed=123, verbose=False)
        self.orch = HeuristicPolicyEngine(self.game)
        self.p1 = self.game.p1
        self.p2 = self.game.p2

    def test_01_oriflamme_to_ticket_chain_in_dp_and_execution(self):
        """Going 2nd Oriflamme -> spawned Ticket: Persona Shield is solved atomically in DP and executed legally."""
        def_p = self.p1
        atk_p = self.p2
        def_p.going_second = True
        def_p.persona_shield_ticket_added_game = False
        def_p.orders_played_this_turn = 0
        def_p.order_limit_this_turn = 1
        def_p.only_persona_shield_order = False
        def_p.vc = UnitState(_card(1, "Def VG", grade=3, power=13000, shield=0), "VC")
        atk_p.vc = UnitState(_card(2, "Atk VG", grade=3, power=13000, shield=0), "VC")
        atk_p.persona_ride_active = False
        atk_p.crest_zone = ["Energy Generator"]
        def_p.rc = {s: None for s in def_p.rc}
        def_p.damage = [{"card": _card(10 + i, f"D{i}"), "face_up": True} for i in range(5)]

        ori = _card(
            50,
            "G2 Forefront Oriflamme (Sworn Battle Flag)",
            grade=2,
            power=0,
            shield=0,
            card_type="Blitz Order",
        )
        g2_keep = _card(51, "G2 Hand Unit", grade=2, power=10000, shield=5000)
        def_p.hand = [ori, g2_keep]
        def_p.drop = []
        def_p.removed_from_fight = []

        # Attack 33,000 vs 13,000 VG (0 drive) -> needs 25,000 shield.
        # Only Oriflamme (15k) + spawned Ticket (10k) = 25k covers without spending g2_keep!
        cands = self.orch._collect_legal_blitz_candidates(atk_p, def_p, atk_p.vc)
        bundles = enumerate_legal_blitz_bundles(def_p, cands)
        self.assertTrue(
            any(len(b) == 2 and b[0].kind == "oriflamme" and b[1].kind == "ticket" for b in bundles),
            "Oriflamme -> spawned Ticket chain must be enumerated as a CR-legal Blitz bundle!",
        )

        sol = solve_minimal_sacrifice_cover(
            def_p,
            needed_shield=25000,
            avail_intercepts=[],
            avail_hand_guards=[(g2_keep, 5000)],
            is_lethal=True,
            avail_blitz_orders=cands,
        )
        self.assertIsNotNone(sol)
        self.assertEqual([b.kind for b in sol.used_blitz], ["oriflamme", "ticket"])
        self.assertEqual(len(sol.used_hand), 0)
        self.assertEqual(sol.total_shield, 25000)

        # Execute full Guard Step through orchestrator with telemetry enabled and confirm exact zone/CR/telemetry transitions
        self.game.telemetry = {
            def_p.profile_key: {
                ori.name: CardTelemetry(name=ori.name, copies_in_deck=2),
                "Ticket: Persona Shield": CardTelemetry(name="Ticket: Persona Shield", copies_in_deck=0),
            }
        }
        is_pged = self.orch._execute_guard_step(
            atk_p, def_p, atk_p.vc, atk_power=33000, atk_crit=1, atk_drive=0
        )
        self.assertFalse(is_pged)
        self.assertEqual(def_p.vc.power_battle, 25000)
        self.assertEqual(def_p.orders_played_this_turn, 2)
        self.assertEqual(def_p.order_limit_this_turn, 2)
        self.assertTrue(def_p.only_persona_shield_order)
        self.assertTrue(def_p.persona_shield_ticket_added_game)
        self.assertIn(ori, def_p.removed_from_fight)
        self.assertIn(g2_keep, def_p.hand)

        # Telemetry regression checks: Oriflamme records played_as_order, Ticket is NOT double-counted in games_drawn
        p_tel = self.game.telemetry[def_p.profile_key]
        self.assertEqual(p_tel[ori.name].played_as_order, 1)
        self.assertEqual(p_tel[ori.name].guarded_with, 1)
        self.assertEqual(p_tel["Ticket: Persona Shield"].total_drawn, 1)
        self.assertEqual(p_tel["Ticket: Persona Shield"].games_drawn, 0, "games_drawn must only be incremented once at end-of-game finalization!")
        self.assertIn("Ticket: Persona Shield", def_p.drawn_set_this_game)

    def test_02_non_greedy_blitz_preservation_when_intercept_cheaper(self):
        """Exact Blitz-in-DP must preserve Twincast / Stille Nacht when a rested 5k intercept is cheaper."""
        def_p = self.p1
        atk_p = self.p2
        def_p.vc = UnitState(_card(1, "Def VG", grade=3, power=13000, shield=0), "VC")
        atk_p.vc = UnitState(_card(2, "Atk VG", grade=3, power=13000, shield=0), "VC")
        atk_rg = UnitState(_card(3, "Atk RG", grade=2, power=10000, shield=5000), "FL")
        atk_p.rc["FL"] = atk_rg
        def_p.rc = {s: None for s in def_p.rc}
        def_int = UnitState(_card(4, "G2 Rested Beater", grade=2, power=10000, shield=5000), "FL", rested=True)
        def_p.rc["FL"] = def_int
        def_p.damage = [{"card": _card(10 + i, f"D{i}"), "face_up": True} for i in range(4)]
        def_p.orders_played_this_turn = 0
        def_p.order_limit_this_turn = 1
        def_p.regalis_piece_used_game = False
        def_p.only_persona_shield_order = False
        def_p.drop = []

        twincast = _card(
            60,
            "G2 Protection Twincast (Regalis Piece)",
            grade=2,
            power=0,
            shield=0,
            card_type="Blitz Order (Regalis Piece)",
        )
        stille = _card(
            61,
            "Stille Nacht",
            grade=2,
            power=0,
            shield=0,
            card_type="Blitz Order",
        )
        def_p.hand = [twincast, stille]

        # 15,000 RG attack vs 13,000 VG (0 drive) -> needs 5,000 shield.
        # Rested intercept (cost 0.56) is cheaper than Twincast (0.72) or Stille Nacht (0.82).
        is_pged = self.orch._execute_guard_step(
            atk_p, def_p, atk_rg, atk_power=15000, atk_crit=1, atk_drive=0
        )
        self.assertFalse(is_pged)
        self.assertIsNone(def_p.rc["FL"], "Rested intercept should have been used!")
        self.assertIn(twincast, def_p.hand, "Twincast must be preserved instead of greedily burned!")
        self.assertIn(stille, def_p.hand, "Stille Nacht must be preserved instead of greedily burned!")
        self.assertEqual(def_p.orders_played_this_turn, 0)
        self.assertFalse(def_p.regalis_piece_used_game)

    def test_03_twincast_vs_wings_of_bond_regalis_mutual_exclusion_and_25k_bind(self):
        """Twincast and Wings of Bond are mutually exclusive Regalis Pieces; Wings binds Soul for +25k & draws 1."""
        def_p = self.p1
        atk_p = self.p2
        def_p.vc = UnitState(_card(1, "Chronojet Dragon", grade=3, power=13000, shield=0), "VC")
        atk_p.vc = UnitState(_card(2, "Atk VG", grade=3, power=13000, shield=0), "VC")
        def_p.rc = {s: None for s in def_p.rc}
        def_p.damage = [{"card": _card(10 + i, f"D{i}"), "face_up": True} for i in range(5)]
        def_p.energy = 3
        def_p.orders_played_this_turn = 0
        def_p.order_limit_this_turn = 2  # Even with 2 order slots, cannot play 2 Regalis Pieces!
        def_p.regalis_piece_used_game = False
        def_p.only_persona_shield_order = False

        soul_cj = _card(70, "Chronojet Dragon", grade=3, power=13000, shield=0)
        def_p.soul = [soul_cj]
        def_p.drop = []
        def_p.bind = []

        twincast = _card(71, "G2 Protection Twincast (Regalis Piece)", grade=2, power=0, shield=0, card_type="Blitz Order (Regalis Piece)")
        wings = _card(72, "Wings of Bond", grade=2, power=0, shield=0, card_type="Blitz Order (Regalis Piece)")
        def_p.hand = [twincast, wings]

        cands = self.orch._collect_legal_blitz_candidates(atk_p, def_p, atk_p.vc)
        bundles = enumerate_legal_blitz_bundles(def_p, cands)
        for bdl in bundles:
            reg_cnt = sum(1 for step in bdl if step.uses_regalis)
            self.assertLessEqual(reg_cnt, 1, "CR 14.51.2: Never combine two Regalis Pieces in one bundle!")

        # 33,000 attack vs 13,000 VG -> needs 25,000 shield; Wings of Bond (+25k with Soul bind) covers alone!
        deck_before = len(def_p.deck)
        self.orch._execute_guard_step(atk_p, def_p, atk_p.vc, atk_power=33000, atk_crit=1, atk_drive=0)
        self.assertEqual(def_p.vc.power_battle, 25000)
        self.assertTrue(def_p.regalis_piece_used_game)
        self.assertEqual(def_p.energy, 0)
        self.assertIn(wings, def_p.bind)
        self.assertIn(soul_cj, def_p.bind)
        self.assertIn(twincast, def_p.hand)
        self.assertEqual(len(def_p.deck), deck_before - 1, "Wings of Bond must draw 1 card!")

    def test_04_stille_nacht_dynamic_shield_and_cr_order_limit_enforcement(self):
        """Stille Nacht scales 10k/20k/30k accurately and respects CR order limits and only_persona_shield_order."""
        def_p = self.p1
        atk_p = self.p2
        def_p.vc = UnitState(_card(1, "Def VG", grade=3, power=13000, shield=0), "VC")
        atk_p.vc = UnitState(_card(2, "Atk VG", grade=3, power=13000, shield=0), "VC")
        atk_rg = UnitState(_card(3, "Atk RG", grade=2, power=10000, shield=5000), "FL")
        def_p.orders_played_this_turn = 0
        def_p.order_limit_this_turn = 1
        def_p.only_persona_shield_order = False
        def_p.vg_hit_this_turn = False

        stille = _card(80, "雪舞う夜空に祝いの歌を (Stille Nacht)", grade=2, power=0, shield=0, card_type="Blitz Order")
        ticket = _card(81, "Ticket: Persona Shield", grade=0, power=0, shield=0, card_type="Blitz Order Ticket", is_pseudo_ticket=True)
        def_p.hand = [stille, ticket]

        # vs VC (not hit yet) -> 10k
        c_vc = {c.kind: c for c in self.orch._collect_legal_blitz_candidates(atk_p, def_p, atk_p.vc)}
        self.assertEqual(c_vc["stille_nacht"].shield, 10000)

        # vs RG (not hit yet) -> 20k
        c_rg = {c.kind: c for c in self.orch._collect_legal_blitz_candidates(atk_p, def_p, atk_rg)}
        self.assertEqual(c_rg["stille_nacht"].shield, 20000)

        # after VG hit this turn -> 30k
        def_p.vg_hit_this_turn = True
        c_hit = {c.kind: c for c in self.orch._collect_legal_blitz_candidates(atk_p, def_p, atk_p.vc)}
        self.assertEqual(c_hit["stille_nacht"].shield, 30000)

        # only_persona_shield_order=True -> blocks Stille Nacht, still allows Ticket
        def_p.only_persona_shield_order = True
        c_only_tk = self.orch._collect_legal_blitz_candidates(atk_p, def_p, atk_p.vc)
        self.assertEqual([c.kind for c in c_only_tk], ["ticket"])

        # Order limit exhausted -> 0 Blitz candidates
        def_p.orders_played_this_turn = 1
        def_p.order_limit_this_turn = 1
        self.assertEqual(self.orch._collect_legal_blitz_candidates(atk_p, def_p, atk_p.vc), [])

    def test_05_all_15_archetypes_stateless_and_5_engine_api_hooks(self):
        """All 15 archetype policies stay stateless, keep search off by default, and expose all 5 EngineAPI hooks."""
        all_policy_classes = (
            BaseDeckPolicy,
            AltmilePolicy,
            RezaelPolicy,
            AichiPolicy,
            ZerithPolicy,
            VargaPolicy,
            EstacionPolicy,
            LiciafellPolicy,
            LiaelDraconisPolicy,
            LiaelOdiumPolicy,
            SeraphSnowPolicy,
            ChronojetPolicy,
            OverlordPolicy,
            LubnaPolicy,
            NirvanaPolicy,
            BavsargraPolicy,
        )
        required_5_hooks = (
            "on_when_vg_attacked_auto",
            "should_preserve_intercept",
            "should_preserve_in_hand_for_guard",
            "choose_discard_card",
            "pay_special_gc_cost_on_place",
        )
        for cls in all_policy_classes:
            pol = cls(self.game)
            self.assertEqual(set(pol.__dict__.keys()), {"game"}, f"{cls.__name__} broke stateless invariant!")
            self.assertFalse(pol.use_shallow_battle_search, f"{cls.__name__} must default use_shallow_battle_search=False")
            self.assertFalse(pol.use_ismcts_guard_search, f"{cls.__name__} must default use_ismcts_guard_search=False")
            for hook in required_5_hooks:
                self.assertTrue(callable(getattr(pol, hook, None)), f"{cls.__name__} missing EngineAPI hook {hook}")

    def test_06_adaptive_budget_and_default_trained_state_value_model(self):
        """Adaptive ISMCTS budget scales cleanly in [8, 16] and DEFAULT_STATE_VALUE_MODEL loads trained weights."""
        self.assertTrue(DEFAULT_TRAINED_WEIGHTS_PATH.is_file(), "Trained state_value_weights.json must exist!")
        self.assertIn("total_matches", DEFAULT_STATE_VALUE_MODEL.metadata)
        self.assertEqual(len(DEFAULT_STATE_VALUE_MODEL.metadata.get("archetypes", [])), 15)

        # 0/1 legal action -> 0 iterations bypass
        self.assertEqual(compute_adaptive_budget(self.game, self.p1, 0), 0)
        self.assertEqual(compute_adaptive_budget(self.game, self.p1, 1), 0)

        # Low-urgency early turn (2 actions, turn 2, 0 dmg) -> lower bound (8)
        self.game.turn = 2
        self.p1.damage = []
        self.p2.damage = []
        low_b = compute_adaptive_budget(self.game, self.p1, 2, min_iterations=8, max_iterations=16)
        self.assertEqual(low_b, 8)

        # High-urgency late turn (5 actions, turn 7, 4 dmg) -> upper bound (16)
        self.game.turn = 7
        self.p2.damage = [{"card": _card(i, f"D{i}"), "face_up": True} for i in range(4)]
        high_b = compute_adaptive_budget(self.game, self.p1, 5, min_iterations=8, max_iterations=16)
        self.assertEqual(high_b, 16)

    def test_07_ucb1_ismcts_battle_fairness_determinism_and_rng_isolation(self):
        """UCB1 SO-ISMCTS is deterministic, visits root cleanly, shuffles cloned decks fairly, and isolates live state."""
        g = VanguardGameEngine("altmile_tuning_1", "rezael_veritas", seed=303, verbose=False)
        orch = HeuristicPolicyEngine(g)
        g.turn = 6
        g.turn_player_key = "p1"
        g.phase = "BATTLE"
        g.p1.vc = UnitState(_card(1, "G3 Blue Sky Knight, Altmile", grade=3, power=13000, shield=0), "VC")
        g.p2.vc = UnitState(_card(2, "G4 Miracle of the Moon, Rezael Veritas", grade=4, power=13000, shield=0), "VC")
        g.p1.rc["FL"] = UnitState(_card(3, "G2 Beater L", grade=2, power=10000), "FL")
        g.p1.rc["FR"] = UnitState(_card(4, "G2 Beater R", grade=2, power=10000), "FR")
        g.p1.rc["BL"] = UnitState(_card(5, "G1 Booster L", grade=1, power=8000), "BL")
        g.p2.damage = [{"card": _card(10 + i, f"OD{i}"), "face_up": True} for i in range(4)]

        rng_before = g.rng.getstate()
        p1_deck_before = [c.uid for c in g.p1.deck]
        p2_deck_before = [c.uid for c in g.p2.deck]

        # Verify fair determinization actually shuffles cloned decks without touching live decks
        env = VanguardStepEnv(g, orch)
        c_env = env.clone(rng_seed=999)
        c_env.determinize_hidden_decks(random.Random(999))
        self.assertNotEqual([c.uid for c in c_env.game.p1.deck], p1_deck_before)
        self.assertNotEqual([c.uid for c in c_env.game.p2.deck], p2_deck_before)
        self.assertEqual([c.uid for c in g.p1.deck], p1_deck_before)

        act1, stats1 = ShallowBattleSearch.search_battle_action_with_stats(
            g, orch, g.p1, min_iterations=8, max_iterations=16
        )
        act2, stats2 = ShallowBattleSearch.search_battle_action_with_stats(
            g, orch, g.p1, min_iterations=8, max_iterations=16
        )

        self.assertIsNotNone(act1)
        self.assertEqual(act1, act2)
        self.assertEqual(stats1, stats2)
        self.assertGreaterEqual(stats1["iterations"], 8)
        self.assertLessEqual(stats1["iterations"], 16)
        self.assertEqual(stats1["root_visits"], stats1["iterations"])
        self.assertEqual(g.rng.getstate(), rng_before)
        self.assertEqual([c.uid for c in g.p1.deck], p1_deck_before)
        self.assertEqual([c.uid for c in g.p2.deck], p2_deck_before)

    def test_08_ucb1_ismcts_1_turn_lookahead_and_guard_step_search_determinism(self):
        """Optional 1-turn lookahead and opt-in Guard Step UCB1 ISMCTS run deterministically with zero live mutation."""
        orig_battle = AltmilePolicy.use_shallow_battle_search
        orig_guard = AltmilePolicy.use_ismcts_guard_search
        orig_min = AltmilePolicy.shallow_search_min_iterations
        orig_max = AltmilePolicy.shallow_search_max_iterations
        orig_la = AltmilePolicy.shallow_search_lookahead_turns
        try:
            AltmilePolicy.use_shallow_battle_search = True
            AltmilePolicy.use_ismcts_guard_search = True
            AltmilePolicy.shallow_search_min_iterations = 8
            AltmilePolicy.shallow_search_max_iterations = 10
            AltmilePolicy.shallow_search_lookahead_turns = 1

            g1 = VanguardGameEngine("altmile_tuning_1", "rezael_veritas", seed=777, verbose=False)
            w1 = HeuristicPolicyEngine(g1).run_full_game()

            g2 = VanguardGameEngine("altmile_tuning_1", "rezael_veritas", seed=777, verbose=False)
            w2 = HeuristicPolicyEngine(g2).run_full_game()

            self.assertEqual(w1, w2)
            self.assertEqual(g1.turn, g2.turn)
            self.assertEqual(len(g1.p1.damage), len(g2.p1.damage))
            self.assertEqual(len(g1.p2.damage), len(g2.p2.damage))
        finally:
            AltmilePolicy.use_shallow_battle_search = orig_battle
            AltmilePolicy.use_ismcts_guard_search = orig_guard
            AltmilePolicy.shallow_search_min_iterations = orig_min
            AltmilePolicy.shallow_search_max_iterations = orig_max
            AltmilePolicy.shallow_search_lookahead_turns = orig_la


if __name__ == "__main__":
    unittest.main()
