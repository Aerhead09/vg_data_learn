"""
Cardfight!! Vanguard Simulation Environment - Core Data Models (CR ver. 4.45)
=============================================================================
Data models representing cards, units, telemetry metrics, and full player state:
- CardInstance: Representation of individual cards across all zones.
- UnitState: Representation of units stationed on circles (VC/RC/GC).
- CardTelemetry: Quantitative tracking of individual card performance.
- PlayerState: Comprehensive state of a player (all 13 zones, counters, Crests).
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Any
import config

@dataclass

class CardInstance:

    uid: int

    name: str

    base_grade: int

    base_power: int

    base_shield: int

    card_type: str

    clan_nation: str

    from_ride_deck: bool = False

    face_up: bool = False

    is_pseudo_ticket: bool = False

    canonical_key: str = ""

    def __post_init__(self):
        if not self.canonical_key:
            self.canonical_key = self.name



    @property

    def is_unit(self) -> bool:

        return "Unit" in self.card_type



    @property

    def is_order(self) -> bool:

        return "Order" in self.card_type



    @property

    def is_blitz_order(self) -> bool:

        return "Blitz Order" in self.card_type



    @property

    def is_normal_order(self) -> bool:

        return "Normal Order" in self.card_type



    @property

    def is_trigger(self) -> bool:

        return "Trigger" in self.card_type



    @property

    def is_sentinel(self) -> bool:

        return "Sentinel" in self.card_type or "Elementaria" in self.name or "清浄の盾" in self.name or "プラナプリベント" in self.name or "シャルカ" in self.name or "Sarka" in self.name

    @property
    def is_regalis_piece(self) -> bool:
        return "Regalis Piece" in self.card_type or "Regalis" in self.card_type or "レガリスピース" in self.card_type or "双つに連なる守護の法陣" in self.name or "Twincast" in self.name





@dataclass

class UnitState:

    card: CardInstance

    circle: str  # "VC", "FL", "FR", "BL", "BC", "BR"

    rested: bool = False

    power_turn: int = 0

    power_battle: int = 0

    crit_turn: int = 0

    crit_battle: int = 0

    drive_turn: int = 0

    called_this_turn: bool = False

    called_by_ability: bool = False

    called_by_vg_ability: bool = False

    called_by_altmile_ability: bool = False

    used_1_per_turn: Dict[str, bool] = field(default_factory=dict)

    granted_restand_ot: bool = False

    restand_ot_used: bool = False

    cannot_attack: bool = False





@dataclass

class CardTelemetry:

    name: str

    copies_in_deck: int = 0

    games_played: int = 0

    games_won_when_drawn: int = 0

    games_drawn: int = 0

    total_drawn: int = 0

    called_to_rc: int = 0

    ridden_or_stridden: int = 0

    played_as_order: int = 0

    guarded_with: int = 0

    total_shield_value: int = 0

    discarded_for_cost: int = 0

    skill_activations: int = 0

    cards_drawn_by_skill: int = 0

    attacks_made: int = 0

    units_called_by_skill: int = 0

    counter_charged: int = 0

    attacks_made: int = 0

    attacks_hit_vg: int = 0

    pg_forced: int = 0

    stuck_in_hand_at_end: int = 0





class _RearGuardDict(dict):
    """RC slot dict that automatically flushes originalDress cards to owner.drop when a unit leaves RC."""

    def __init__(self, owner: Optional["PlayerState"] = None, initial: Optional[Dict[str, Optional[UnitState]]] = None):
        super().__init__(initial or {})
        self._owner = owner

    def __setitem__(self, key: str, value: Optional[UnitState]) -> None:
        old = dict.get(self, key)
        super().__setitem__(key, value)
        if old is not None and old is not value and self._owner is not None:
            # Skip flush if `old` was moved to another RC slot (still present in dict values)
            if not any(u is old for u in dict.values(self)):
                od = getattr(old, "original_dress", None)
                if od:
                    self._owner.drop.extend(od)
                    od.clear()
                if hasattr(old, "is_x_overdress"):
                    old.is_x_overdress = False
                if hasattr(old, "is_overdress"):
                    old.is_overdress = False


class PlayerState:

    def __init__(self, key: str, profile_key: str, profile_data: Dict[str, Any], cards_db: Dict[str, Any], uid_counter: List[int]):

        self.key = key  # "p1" or "p2"

        self.profile_key = profile_key

        self.name = profile_data["name"]

        self.going_second = (key == "p2")



        def make_card(c_name: str, from_rd: bool = False, face_up: bool = False) -> CardInstance:

            info = cards_db[c_name] if c_name in cards_db else config.get_card_info(c_name, cards_db)

            canonical = info.get("canonical_key") or config.resolve_card_key(c_name, cards_db)

            uid_counter[0] += 1

            return CardInstance(

                uid=uid_counter[0],

                name=c_name,

                base_grade=info["grade"],

                base_power=info["power"],

                base_shield=info["shield"],

                card_type=info["type"],

                clan_nation=info.get("clan_nation", ""),

                from_ride_deck=from_rd,

                face_up=face_up,

                canonical_key=canonical,

            )



        self._make_card_fn = make_card



        # 1. Starter on VC & Ride Deck Zone (CR 4.18)

        starter_name = profile_data["starter"]

        starter_card = make_card(starter_name, from_rd=True, face_up=True)

        self.vc: Optional[UnitState] = UnitState(card=starter_card, circle="VC")

        self.hearts: List[CardInstance] = []



        self.ride_deck: List[CardInstance] = []

        for rd_name in profile_data["ride_deck"]:

            if rd_name == starter_name:

                continue

            self.ride_deck.append(make_card(rd_name, from_rd=True, face_up=False))



        # 2. G Zone (CR 4.14)

        self.g_zone: List[CardInstance] = []

        for g_name in profile_data.get("g_deck", []):

            self.g_zone.append(make_card(g_name, from_rd=False, face_up=False))



        # 3. Main Deck Zone (CR 4.5)

        self.deck: List[CardInstance] = []

        for c_name, count in profile_data["main_deck"].items():

            for _ in range(count):

                self.deck.append(make_card(c_name, from_rd=False, face_up=False))



        # 4. Other 13 Official Zones

        self.hand: List[CardInstance] = []

        self.rc: Dict[str, Optional[UnitState]] = _RearGuardDict(
            self,
            {
                "FL": None, "FR": None,
                "BL": None, "BC": None, "BR": None,
            },
        )

        self.gc: List[CardInstance] = []

        self.trigger_zone: List[CardInstance] = []

        self.soul: List[CardInstance] = []

        self.drop: List[CardInstance] = []

        self.bind: List[CardInstance] = []

        self.removed_from_fight: List[CardInstance] = []  # CR 4.17 Removed Cards (OverTrigger, Twincast Drop, Elementaria Free)

        self.damage: List[Dict[str, Any]] = []  # [{"card": CardInstance, "face_up": bool}]

        self.order_area: List[CardInstance] = []

        self.order_zone: List[str] = []

        self.prison_cards: List[CardInstance] = []  # CR 4.13 Imprisoned cards in this player's Prison

        self.crest_zone: List[str] = []

        self.crimson_moon_markers: set = set()



        # 5. Player Attributes & Turn Flags (CR Section 3)

        self.vanguard_damage: int = 0

        self.energy: int = 0

        self.persona_ride_active: bool = False

        self.stridden_this_turn: bool = False

        self.orders_played_this_turn: int = 0

        self.order_limit_this_turn: int = 1

        self.only_persona_shield_order: bool = False

        self.persona_shield_ticket_added_game: bool = False

        self.regalis_piece_used_game: bool = False

        self.divine_skill_used_game: bool = False

        self.unique_skill_used_game: bool = False

        self.rezael_miracle_heal_armed: bool = False

        self.unit_placed_by_ability_this_turn: bool = False

        self.next_heart_altmile_cb_reduction: int = 0

        self.crest_altmile_bounce_used_turn: bool = False

        self.rg_called_by_rg_skill_in_battle_phase: bool = False

        self.vg_restood_this_battle_phase: bool = False

        self.battles_this_turn: int = 0

        self.sentinel_restrict_current_battle: bool = False

        self.whitfred_drop_guard_used_turn: bool = False

        self.gallatin_drop_guard_used_turn: bool = False

        self.dissection_cc_used_turn: bool = False

        self.soul_saver_armed_this_turn: bool = False

        # D-Legion state (CR 9.10)
        self.is_in_legion: bool = False
        self.legion_mate: Optional[UnitState] = None
        self.legioned_this_turn: bool = False
        self.lubna_soul_guard_used_this_turn: bool = False
        self.lubna_g2_soul_guard_used_this_turn: bool = False

        # Arms state (CR 14.37 - Bavsargra Left/Right Deity Arms)
        self.armed_left: Optional[CardInstance] = None
        self.armed_right: Optional[CardInstance] = None
        self.dyaava_front_buff_count: int = 0
        self.dyaava_drop_at_eot: bool = False
        self.bowdhanath_guard_used_turn: bool = False

        # Liael=Draconis & Keter OverTrigger turn flags
        self.almov_front_rg_buff_count: int = 0
        self.unit_placed_by_divine_vg_this_turn: bool = False
        self.rg_drive_check_performed_this_turn: bool = False
        self.amartinoa_ot_active_turn: bool = False

        # Optional per-player policy parameter vector (Phase 2A theta tuning / co-evolution)
        self.policy_params: Optional[Any] = profile_data.get("policy_params")

        # Telemetry per card name for this game

        self.drawn_set_this_game: set = set()

    @property
    def dyaava_front_buff_turn(self) -> bool:
        return self.dyaava_front_buff_count > 0

    @dyaava_front_buff_turn.setter
    def dyaava_front_buff_turn(self, val: bool) -> None:
        if val:
            if self.dyaava_front_buff_count == 0:
                self.dyaava_front_buff_count = 1
        else:
            self.dyaava_front_buff_count = 0

    @property
    def armed_cards(self) -> List[CardInstance]:
        return [c for c in (self.armed_left, self.armed_right) if c is not None]

    @property
    def armed_count(self) -> int:
        return (1 if self.armed_left is not None else 0) + (1 if self.armed_right is not None else 0)



    @property
    def has_altmile_crest(self) -> bool:
        return "Crest: Blue Sky Knight, Altmile" in self.crest_zone

    @property
    def has_chronojet_crest(self) -> bool:
        return "Crest: Chronojet Dragon" in self.crest_zone or any("Chronojet" in c or "クロノジェット" in c for c in self.crest_zone)

    @property
    def has_chrono_icon(self) -> bool:
        """True if player's Vanguard or Hearts have the Chrono icon (DZ-SS16 Chrono rideline / Chronojet / Nextage / Dran / Masergear / Smokegear)."""
        if self.vc is not None:
            v_name = self.vc.card.name
            if any(k in v_name for k in ["クロノ", "メーザーギア", "スモークギア", "ネクステージ", "フェイトライダー", "ミステリーフレア"]):
                return True
        if self.hearts:
            for h in self.hearts:
                if any(k in h.name for k in ["クロノ", "メーザーギア", "スモークギア"]):
                    return True
        return False



    @property

    def has_gate_of_the_moon(self) -> bool:

        return "Token: Gate of the Moon" in self.order_zone



    @property

    def has_erosion_fantome_cage(self) -> bool:

        return "泡沫結界・幻影侵蝕" in self.order_zone or "Token: Erosion Fantôme Cage" in self.order_zone

    @property
    def has_prison(self) -> bool:
        return getattr(self, "_has_prison_flag", False) or any("ギャラクトラズ" in c.name or "監獄" in c.name or "Prison" in c.name for c in self.order_area) or any("ギャラクトラズ" in name or "監獄" in name or "Prison" in name for name in self.order_zone)

    @has_prison.setter
    def has_prison(self, val: bool):
        self._has_prison_flag = val

    @property
    def prison_count(self) -> int:
        return len(self.prison_cards)



    @property

    def is_zerith(self) -> bool:

        return self.vg_has_name("ゼーリス") or self.vg_has_name("Zerith")



    def is_aichi_card(self, card: CardInstance) -> bool:

        return "(Aichi)" in card.name



    def vg_has_aichi_icon(self) -> bool:

        return self.vc is not None and "(Aichi)" in self.vc.card.name



    def is_kai_card(self, card: CardInstance) -> bool:

        kai_names = (

            "ドラゴニック・オーバーロード",

            "ボーテックス・ドラゴン",

            "ドラゴンナイト ネハーレン",

            "バーサーク・ドラゴン",

            "鎧の化身 バー",

            "リザードソルジャー コンロー",

            "約束の火 エルモ",

            "ドラゴンモンク ゴジョー",

            "ワイバーンストライク ジャラン",

            "ワイバーンガード バリィ",

            "魔竜導師 ラクシャ",

            "槍の化身 ター",

            "ドラゴンモンク ゲンジョウ",

            "(Kai)",

        )

        return any(k in card.name for k in kai_names)



    def vg_has_kai_icon(self) -> bool:

        if not self.vc:

            return False

        return self.is_kai_card(self.vc.card) or any(self.is_kai_card(h) for h in self.hearts)



    def has_blaster_blade_in_soul_or_rc(self) -> bool:

        if any(c.name == "G2 Blaster Blade (Aichi)" for c in self.soul):

            return True

        return any(

            u is not None and u.card.name == "G2 Blaster Blade (Aichi)"

            for u in self.rc.values()

        )



    @property

    def g_zone_face_up_count(self) -> int:

        return sum(1 for c in self.g_zone if c.face_up)



    @property

    def gb_count(self) -> int:

        """CR 14.14.1: Number of face up G units on VC and G zone."""

        on_vc = 1 if (self.vc and "G Unit" in self.vc.card.card_type) else 0

        return self.g_zone_face_up_count + on_vc



    @property

    def face_up_damage_count(self) -> int:

        return sum(1 for d in self.damage if d["face_up"])



    @property

    def face_down_damage_count(self) -> int:

        return sum(1 for d in self.damage if not d["face_up"])



    @property

    def rg_count(self) -> int:

        return sum(1 for u in self.rc.values() if u is not None)



    @property
    def is_legion(self) -> bool:
        return getattr(self, "is_in_legion", False) and getattr(self, "legion_mate", None) is not None

    def vg_names(self) -> List[str]:

        """CR 6.4.1.4.2: Stridden G-Unit acquires all card names of the Heart card.
           CR 9.10.6: Legion Vanguard has card names of both Leader and Mate."""

        if not self.vc:

            return []

        names = [self.vc.card.name]

        if self.is_legion and self.legion_mate:
            names.append(self.legion_mate.card.name)

        for h in self.hearts:

            names.append(h.name)

        return names



    def vg_has_name(self, substr: str) -> bool:

        return any(substr in n for n in self.vg_names())



    def vg_grade(self) -> int:

        return self.vc.card.base_grade if self.vc else 0



    def effective_grade_in_zone(self, card: CardInstance, zone: str) -> int:

        """CR 11.11: Continuous grade modifiers in specific zones."""

        if card.name == "G3 Knight of Great Spear (G2 in Deck/Drop)" and zone in ("deck", "drop"):

            if self.has_altmile_crest:

                return 2

        return card.base_grade



    def is_royal_paladin_in_deck(self, card: CardInstance) -> bool:

        if "Royal Paladin" in card.clan_nation:

            return True

        if card.name == "G2 Soaring Knight, Whitfred" and self.vg_has_name("Altmile"):

            return True

        return False



