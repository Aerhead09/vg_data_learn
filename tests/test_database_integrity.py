"""
Modular Card & Deck Database Integrity & Alias Layer Verification Suite
=======================================================================
Enforces canonical schema v2.0 invariants across data/cards/, data/decks/,
data/deck_tunings/, data/metadata.json, config.CardDatabaseMap, and core.models.
"""

import collections
import copy
import json
import pathlib
import pickle
import sys
import unittest

ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import config
from core.engine import VanguardGameEngine
from runners.match_runner import run_matchup

EXPECTED_CARD_SCHEMA = frozenset({
    "canonical_key",
    "code",
    "print_codes",
    "jp_name",
    "en_name",
    "aliases",
    "grade",
    "type",
    "category",
    "clan_nation",
    "nation",
    "race",
    "power",
    "shield",
    "critical",
    "tags",
    "effects_lang",
    "effects",
    "ruling_note",
})

ALLOWED_TYPES = frozenset({
    "Normal Unit",
    "Normal Unit (Sentinel)",
    "Normal Unit (Ace Unit)",
    "Normal Unit (Triple Drive)",
    "Normal Unit (High Beast)",
    "Trigger Unit (Critical)",
    "Trigger Unit (Front)",
    "Trigger Unit (Draw)",
    "Trigger Unit (Heal)",
    "Trigger Unit (OverTrigger)",
    "G Unit (Triple Drive)",
    "Normal Order",
    "Normal Order (Regalis Piece)",
    "Blitz Order",
    "Blitz Order (Sentinel)",
    "Blitz Order (Regalis Piece)",
    "Blitz Order Ticket",
    "Set Order",
    "Token Unit",
    "Token Set Order",
    "Crest",
})


class TestDatabaseIntegrity(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.db = config.load_card_database()
        cls.cards = cls.db["cards"]
        cls.decks = cls.db["deck_profiles"]
        cls.meta = cls.db["metadata"]

    def test_01_uniform_canonical_card_schema(self):
        """Every canonical card must conform to the exact 19-field v2.0 schema."""
        self.assertIsInstance(self.cards, config.CardDatabaseMap)
        self.assertEqual(len(self.cards), self.meta["canonical_card_count"])
        for key, card in self.cards.items():
            self.assertEqual(
                frozenset(card.keys()),
                EXPECTED_CARD_SCHEMA,
                f"Card '{key}' schema mismatch: {sorted(card.keys())}",
            )
            self.assertEqual(card["canonical_key"], key)
            self.assertIn(card["type"], ALLOWED_TYPES, f"Unexpected type for '{key}': {card['type']}")
            self.assertIsInstance(card["grade"], int)
            self.assertIsInstance(card["power"], int)
            self.assertIsInstance(card["shield"], int)
            self.assertIsInstance(card["critical"], int)
            self.assertIsInstance(card["aliases"], list)
            self.assertIsInstance(card["print_codes"], list)
            self.assertIsInstance(card["nation"], list)
            self.assertTrue(len(card["nation"]) >= 1)
            self.assertIsInstance(card["tags"], list)
            self.assertIsInstance(card["effects"], list)
            self.assertNotIn(key, card["aliases"])

    def test_02_zero_duplicate_cards_and_zero_mojibake(self):
        """No duplicate canonical keys, no duplicate jp_name, and no corrupted '???' text."""
        seen_keys = set()
        by_jp = collections.defaultdict(list)
        by_specific_code = collections.defaultdict(list)

        for p in sorted(config.CARDS_DIR.rglob("*.json")):
            raw_text = p.read_text(encoding="utf-8")
            self.assertNotIn("???", raw_text, f"Mojibake '???' found in {p}")
            self.assertNotIn("\ufffd", raw_text, f"Replacement char found in {p}")
            data = json.loads(raw_text)
            for k, v in data.items():
                self.assertNotIn(k, seen_keys, f"Duplicate card key '{k}' across JSON files")
                seen_keys.add(k)
                if v.get("jp_name"):
                    by_jp[v["jp_name"]].append(k)
                # Specific print codes contain '/' (e.g. DZ-BT03/034)
                code = v.get("code", "")
                if "/" in code and "Regalis Piece" not in code:
                    by_specific_code[code].append(k)

        dup_jp = {jp: ks for jp, ks in by_jp.items() if len(ks) > 1}
        dup_code = {c: ks for c, ks in by_specific_code.items() if len(ks) > 1}
        self.assertEqual(dup_jp, {}, f"Duplicate jp_name entries found: {dup_jp}")
        self.assertEqual(dup_code, {}, f"Duplicate specific print codes found: {dup_code}")

    def test_03_card_file_placement_and_generic_cards(self):
        """Every card file matches classify_card_target_path and generic staples live in generic/."""
        for p in sorted(config.CARDS_DIR.rglob("*.json")):
            data = json.loads(p.read_text(encoding="utf-8"))
            for k, v in data.items():
                expected_path = config.classify_card_target_path(v)
                self.assertEqual(
                    expected_path.resolve(),
                    p.resolve(),
                    f"Card '{k}' misplaced in {p}, expected {expected_path}",
                )

        # Verify previously misplaced generic cards are now in data/cards/generic/
        for key, expected_rel in (
            ("エネルギージェネレーター", "generic/specials.json"),
            ("夜天の精霊王 ニクラスゼリア", "generic/triggers.json"),
            ("天へと導く絆の翼", "generic/blitz_orders.json"),
            ("G3 Primordial Heartblaze (Regalis Piece)", "generic/normal_orders.json"),
            ("G2 Protection Twincast (Regalis Piece)", "generic/blitz_orders.json"),
            ("G3 Fire Regalis (Piece)", "generic/normal_orders.json"),
            ("G1 Elementaria Sanctitude (PG)", "generic/sentinels.json"),
        ):
            actual = config.classify_card_target_path(self.cards[key]).relative_to(config.CARDS_DIR)
            self.assertEqual(actual.as_posix(), expected_rel)

    def test_04_order_base_stats_valid(self):
        """All Order cards must have 0 base power and 0 base shield."""
        for key, card in self.cards.items():
            if "Order" in card["type"]:
                self.assertEqual(card["power"], 0, f"Order '{key}' has non-zero power {card['power']}")
                self.assertEqual(card["shield"], 0, f"Order '{key}' has non-zero shield {card['shield']}")

    def test_05_alias_resolution_and_serialization(self):
        """CardDatabaseMap transparently resolves all legacy EN/JP aliases across direct, deepcopy, and pickle."""
        expected_aliases = {
            "Exalted Dragon": "G2 Exalted Dragon",
            "イグゾールテッド・ドラゴン": "G2 Exalted Dragon",
            "Forefront Oriflamme": "G2 Forefront Oriflamme (Sworn Battle Flag)",
            "陣頭を往く誓いの戦旗": "G2 Forefront Oriflamme (Sworn Battle Flag)",
            "Brilliant Dragon, Bradiark": "G1 Brilliant Dragon, Bradiark",
            "輝く光竜 ブラディアーク": "G1 Brilliant Dragon, Bradiark",
            "G1 Elementaria Sanctitude (Crest Ver.)": "G1 Elementaria Sanctitude (PG)",
            "四精織り成す清浄の盾": "G1 Elementaria Sanctitude (PG)",
            "Elementaria Sanctitude": "G1 Elementaria Sanctitude (PG)",
            "双つに連なる守護の法陣": "G2 Protection Twincast (Regalis Piece)",
            "心に熾るは原初の篝火": "G3 Primordial Heartblaze (Regalis Piece)",
            "煌結晶": "G3 Fire Regalis (Piece)",
            "水界の精霊王 イドスファロ": "G0 OverTrigger: Idosfaro",
            "焼尽の精霊王 ヴァルナート": "G0 OverTrigger: Valnaat",
            "Energy Generator": "エネルギージェネレーター",
            "Nyxlaszelia": "夜天の精霊王 ニクラスゼリア",
            "Wings of Bonds Guiding to Heaven": "天へと導く絆の翼",
        }
        cards_copy = copy.deepcopy(self.cards)
        cards_pkl = pickle.loads(pickle.dumps(self.cards))

        for alias, canonical in expected_aliases.items():
            for cmap in (self.cards, cards_copy, cards_pkl):
                self.assertIn(alias, cmap)
                self.assertEqual(cmap.resolve_key(alias), canonical)
                self.assertEqual(cmap[alias]["canonical_key"], canonical)
                self.assertEqual(cmap.get(alias)["canonical_key"], canonical)
            self.assertEqual(config.resolve_card_key(alias, self.cards), canonical)
            self.assertEqual(config.get_card_info(alias, self.cards)["canonical_key"], canonical)

        # Search helper works across EN, JP, and print codes
        self.assertIn("G1 Elementaria Sanctitude (PG)", self.cards.search("DZ-SS12/019"))
        self.assertIn("G1 Elementaria Sanctitude (PG)", self.cards.search("清浄の盾"))
        self.assertIn("G3 Primordial Heartblaze (Regalis Piece)", self.cards.search("DZ-BT09/018"))

    def test_06_all_decks_valid_and_tunings_synced(self):
        """All 42 deck profiles have 4-card ride_deck, 50-card main_deck, 0 missing refs, and synced tunings."""
        self.assertEqual(len(self.decks), self.meta["deck_profile_count"])
        for pk, prof in self.decks.items():
            starter = prof["starter"]
            rd = prof["ride_deck"]
            md = prof["main_deck"]
            self.assertEqual(len(rd), 4, f"Deck '{pk}' ride_deck length is {len(rd)}, expected 4")
            self.assertEqual(rd[0], starter, f"Deck '{pk}' ride_deck[0] must equal starter")
            self.assertEqual(sum(md.values()), 50, f"Deck '{pk}' main_deck total != 50")

            for zone, names in (
                ("starter", [starter]),
                ("ride_deck", rd),
                ("g_deck", prof.get("g_deck", [])),
                ("main_deck", list(md.keys())),
            ):
                for cname in names:
                    self.assertIn(cname, self.cards, f"Deck '{pk}' {zone} references missing card '{cname}'")

            # Engine instantiation check for every profile
            eng = VanguardGameEngine(pk, "stock_altmile", seed=123, db=self.db)
            self.assertEqual(len(eng.p1.deck), 50)
            self.assertEqual(len(eng.p1.ride_deck), 3)
            self.assertEqual(eng.p1.vc.card.name, starter)

        # Verify data/deck_tunings/altmile_tuning_1..5.json are 100% synced with data/decks/altmile.json
        altmile_file = config.DECKS_DIR / "altmile.json"
        altmile_profiles = json.loads(altmile_file.read_text(encoding="utf-8"))
        tunings_dir = config.DATA_DIR / "deck_tunings"
        for tp in sorted(tunings_dir.glob("*.json")):
            self.assertIn(tp.stem, altmile_profiles)
            tuning_data = json.loads(tp.read_text(encoding="utf-8"))
            self.assertEqual(
                tuning_data,
                altmile_profiles[tp.stem],
                f"{tp.name} is out of sync with data/decks/altmile.json[{tp.stem}]",
            )

    def test_07_smoke_simulations_across_all_12_archetypes(self):
        """All 12 archetypes execute end-to-end smoke matches cleanly through the alias layer."""
        representatives = [
            "maxtune_aichi",
            "bavsargra_1b1kjy",
            "chronojet_1bmmf2",
            "estacion",
            "liael_odium_utlsu",
            "liciafell_1zqj8c",
            "lubna_santhi_2f596g",
            "nirvana_266kx6",
            "overlord_172rec",
            "rezael_veritas",
            "seraph_snow_wet16",
            "varga_tensei",
            "zerith_mirazh",
        ]
        for opp in representatives:
            res = run_matchup("altmile_tuning_1", opp, total_matches=2, seed_base=42)
            self.assertEqual(res["total_matches"], 2, f"Smoke matchup altmile_tuning_1 vs {opp} failed")


if __name__ == "__main__":
    unittest.main()
