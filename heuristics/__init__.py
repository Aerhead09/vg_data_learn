"""
Modular Deck Heuristics Registry & Factory
==========================================
Maps each deck profile key in `card_database.json` to its dedicated `BaseDeckPolicy` subclass:
- `stock_altmile` / `tuned_altmile` / `altmile_tuning_1`..`5` -> `AltmilePolicy` (`heuristics/altmile_policy.py`)
- `rezael_veritas`                  -> `RezaelPolicy` (`heuristics/rezael_policy.py`)
- `maxtune_aichi`                   -> `AichiPolicy` (`heuristics/aichi_policy.py`)
- `zerith_mirazh`                   -> `ZerithPolicy` (`heuristics/zerith_policy.py`)
- `varga_tensei`                    -> `VargaPolicy` (`heuristics/varga_policy.py`)
- `estacion`                        -> `EstacionPolicy` (`heuristics/estacion_policy.py`)
- `liciafell` / `liciafell_1zqj8c`  -> `LiciafellPolicy` (`heuristics/liciafell_policy.py`)
"""

from typing import Any
from heuristics.base_policy import BaseDeckPolicy
from heuristics.altmile_policy import AltmilePolicy
from heuristics.rezael_policy import RezaelPolicy
from heuristics.aichi_policy import AichiPolicy
from heuristics.zerith_policy import ZerithPolicy
from heuristics.varga_policy import VargaPolicy
from heuristics.estacion_policy import EstacionPolicy
from heuristics.liciafell_policy import LiciafellPolicy
from heuristics.liael_draconis_policy import LiaelDraconisPolicy
from heuristics.liael_odium_policy import LiaelOdiumPolicy
from heuristics.seraph_snow_policy import SeraphSnowPolicy
from heuristics.chronojet_policy import ChronojetPolicy
from heuristics.overlord_policy import OverlordPolicy
from heuristics.lubna_policy import LubnaPolicy
from heuristics.nirvana_policy import NirvanaPolicy
from heuristics.bavsargra_policy import BavsargraPolicy
from heuristics.prison_counter_policy import PrisonCounterPolicyMixin


def create_deck_policy(game: Any, player: Any) -> BaseDeckPolicy:
    """Instantiates the appropriate modular DeckPolicy for `player.profile_key`."""
    pk = player.profile_key.lower()
    if "altmile" in pk or "precon_test" in pk:
        return AltmilePolicy(game)
    if "lubna" in pk or "santhi" in pk or "ルブナ" in pk or "サンティ" in pk:
        return LubnaPolicy(game)
    if "chronojet" in pk or "chrono" in pk or "クロノ" in pk:
        return ChronojetPolicy(game)
    if "overlord" in pk or "オーバーロード" in pk:
        return OverlordPolicy(game)
    if "rezael" in pk:
        return RezaelPolicy(game)
    if "aichi" in pk:
        return AichiPolicy(game)
    if "zerith" in pk:
        return ZerithPolicy(game)
    if "varga" in pk:
        return VargaPolicy(game)
    if "estacion" in pk:
        return EstacionPolicy(game)
    if "liciafell" in pk or "リシアフェール" in pk:
        return LiciafellPolicy(game)
    if "draconis" in pk or "ドラコニス" in pk or "4gd9x" in pk or "50kdr" in pk or "erika_ss22" in pk:
        return LiaelDraconisPolicy(game)
    if "liael" in pk or "odium" in pk or "リィエル" in pk:
        return LiaelOdiumPolicy(game)
    if "seraph" in pk or "prison" in pk or "セラス" in pk:
        return SeraphSnowPolicy(game)
    if "nirvana" in pk or "ニルヴァーナ" in pk or "266kx6" in pk:
        return NirvanaPolicy(game)
    if "bavsargra" in pk or "バヴサーガラ" in pk or "1b1kjy" in pk:
        return BavsargraPolicy(game)
    return BaseDeckPolicy(game)


__all__ = [
    "BaseDeckPolicy",
    "AltmilePolicy",
    "RezaelPolicy",
    "AichiPolicy",
    "ZerithPolicy",
    "VargaPolicy",
    "EstacionPolicy",
    "LiciafellPolicy",
    "LiaelDraconisPolicy",
    "LiaelOdiumPolicy",
    "SeraphSnowPolicy",
    "ChronojetPolicy",
    "OverlordPolicy",
    "LubnaPolicy",
    "NirvanaPolicy",
    "BavsargraPolicy",
    "PrisonCounterPolicyMixin",
    "create_deck_policy",
]
