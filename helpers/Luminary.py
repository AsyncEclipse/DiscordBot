"""Turn a game's ships into a Luminary battle link.

Luminary (https://luminary.baysoft.dev) keeps a battle in its URL: `d` is the
defender, `a` the attacker, and each ship type is `<fleet>.<preset>=<count>`.
Stats that differ from the preset follow as `<fleet>.<preset>.<stat>=<n>`.
"""
from collections import Counter
from urllib.parse import urlencode

from helpers.ShipHelper import PlayerShip

BASE_URL = "https://luminary.baysoft.dev/"
PLAYER_SHIPS = {"int": "interceptor", "cru": "cruiser", "drd": "dreadnought",
                "sb": "starbase", "orb": "orbital"}
NPC_SHIPS = {"anc": ("ancient", 2), "grd": ("guardian", 1), "gcds": ("gcds", 1)}
DICE = {"yellow": "ion", "orange": "plasma", "blue": "soliton", "red": "antimatter"}
WEAPON_KEYS = ("ion", "plasma", "soliton", "antimatter",
               "ion-m", "plasma-m", "soliton-m", "antimatter-m")


# Luminary's no-faction starting blueprints. Only the differences travel in
# the link, so a stock cruiser is just `a.cruiser=2` and its upgrades follow.
def _starting(init, ion, hull=0, comp=0):
    stats = {key: 0 for key in ("hull", "comp", "shield", "heal", "rift") + WEAPON_KEYS}
    stats.update(init=init, ion=ion, hull=hull, comp=comp)
    return stats


STARTING = {
    "interceptor": _starting(3, 1),
    "cruiser": _starting(2, 1, hull=1, comp=1),
    "dreadnought": _starting(1, 2, hull=2, comp=1),
    "starbase": _starting(4, 1, hull=2, comp=1),
    "orbital": _starting(0, 2, hull=3, comp=1),
}


def board_ships(gamestate, color):
    """How many of each hull this colour has on the board."""
    counts = Counter()
    for tile in gamestate.get("board", {}).values():
        for ship in tile.get("player_ships", []):
            owner, _, kind = ship.partition("-")
            if owner == color and kind in PLAYER_SHIPS:
                counts[PLAYER_SHIPS[kind]] += 1
    return counts


def ship_stats(player, ship_type):
    """A PlayerShip's combat stats in Luminary's parameter names."""
    model = PlayerShip(player, ship_type)
    stats = {"hull": model.hull, "comp": model.computer, "shield": model.shield,
             "init": model.speed, "heal": model.repair, "rift": 0}
    stats.update({key: 0 for key in WEAPON_KEYS})
    for die in model.dice:
        if die == "pink":
            stats["rift"] += 1
        elif die in DICE:
            stats[DICE[die]] += 1
    for die in model.missile:
        if die in DICE:
            stats[f"{DICE[die]}-m"] += 1
    return stats


def player_fleet(gamestate, player):
    """[(preset, count, stats)] for every hull the player has on the board."""
    ships = board_ships(gamestate, player["color"])
    return [(ship_type, count, ship_stats(player, ship_type))
            for ship_type, count in ships.items()
            if player.get(f"{ship_type}_parts")]


def npc_preset(gamestate, code):
    """The game's Ancient/Guardian/GCDS variant, as a Luminary preset key."""
    preset = NPC_SHIPS[code][0]
    advanced = gamestate.get("advanced_ai", False)
    worlds_far = gamestate.get("wa_ai", False)
    override = gamestate.get(f"{code}_type")
    if override:
        advanced = "adv" in override
        worlds_far = "wa" in override
    suffix = "-wa" if worlds_far else "-adv" if advanced else ""
    return preset + suffix


def npc_fleet(gamestate, code):
    """The selected NPC at its standard strength, in the game's variant."""
    return [(npc_preset(gamestate, code), NPC_SHIPS[code][1], None)]


def npc_name(gamestate, code):
    preset = npc_preset(gamestate, code)
    base, _, variant = preset.partition("-")
    names = {"ancient": "Ancient", "guardian": "Guardian", "gcds": "GCDS"}
    return names[base] + (f" ({variant.upper()})" if variant else "")


def antimatter_splitter(player):
    techs = (player.get("military_tech", []) + player.get("grid_tech", [])
             + player.get("nano_tech", []))
    return "ans" in techs


def battle_url(defender, attacker, defender_splitter=False, attacker_splitter=False):
    """Build the shareable URL for two fleets of (preset, count, stats)."""
    params = [("v", "2")]
    for key, fleet, splitter in (("d", defender, defender_splitter),
                                 ("a", attacker, attacker_splitter)):
        for preset, count, stats in fleet:
            params.append((f"{key}.{preset}", str(count)))
            for name, value in (stats or {}).items():
                if value != STARTING[preset][name]:
                    params.append((f"{key}.{preset}.{name}", str(value)))
        if splitter:
            params.append((f"{key}.ams", "1"))
    return f"{BASE_URL}?{urlencode(params)}"
