"""Faction facts from data/factions.json.

A faction's numbers, colour, artwork key and abilities live in the file, not in
`if player["name"] == ...` branches. A game saved before a field was added keeps
its old copy of the row, so facts are read from the file here, keyed by name.
"""
import json

with open("data/factions.json", "r") as f:
    FACTIONS = json.load(f)

BY_NAME = {name: faction for faction in FACTIONS.values()
           for name in [faction["name"], *faction.get("name_aliases", [])]}


def of(player):
    """The faction row for a player: the player's own copy wins, the file fills in what a save predates."""
    if not player:
        return {}
    row = BY_NAME.get(player.get("name"))
    if row is None:
        return player
    return {**row, **player}


def has(player, ability):
    """Whether the player's faction declares the ability."""
    return ability in of(player).get("abilities", [])


def mobile_starbase(player):
    """The faction's Starbase has a drive or can move (the Harvester, the Hive Queen, Mobile Monasteries)."""
    return has(player, "harvester") or has(player, "queen") or has(player, "mobile_monasteries")


def starbase_react_bonus(player):
    """Mobile Monasteries: a react (Move, Build or Upgrade) gets one extra activation for Starbases only."""
    return int(bool(player.get("passed")) and has(player, "mobile_monasteries"))


TECH_TRACK = [-8, -6, -4, -3, -2, -1, 0, 0]
TECH_TRACK_VP = [0, 0, 0, 0, 1, 2, 3, 5]
CALL_TO_ARMS_MATERIALS = {"int": 1, "cru": 2, "drd": 3}
TECH_MASTERS_EXTRA = {"first": 2, "step": 1}
# The community parts option replaces a base tech with its modded twin everywhere.
COMMUNITY_TECH_SWAP = {"imh": "imhmod", "phs": "phsmod"}


def starting_tech(tech, community_parts):
    """A faction's printed starting tech, or its community twin when that option is on."""
    return COMMUNITY_TECH_SWAP.get(tech, tech) if community_parts else tech


def tech_track(player):
    """The faction's printed research discounts, indexed from the last slot."""
    return of(player).get("tech_track", TECH_TRACK)


def tech_track_max(player):
    """How many Tech Tiles the faction's track holds (seven unless the board prints fewer)."""
    return of(player).get("tech_track_max", 7)


def tech_count(player, tray):
    """Techs that count against a tray: one shared line (Mind) counts all three trays together."""
    trays = ("military", "grid", "nano") if has(player, "mind") else (tray,)
    return sum(len(player.get(f"{t}_tech", [])) for t in trays)


def tech_line(player):
    """The tiles on a shared line, in the order they were bought (tray order for a save that predates it)."""
    line = player.get("tech_line")
    if line is not None:
        return line
    return [tech for tray in ("military", "grid", "nano") for tech in player.get(f"{tray}_tech", [])]


def tech_track_vp(player):
    """End-game VP by number of Tech Tiles on one track."""
    return of(player).get("tech_track_vp", TECH_TRACK_VP)


def tech_track_display(player):
    """The printed discount cells, first printed cell first."""
    track = tech_track(player)
    return [track[tech_track_max(player) - 1 - index]
            for index in range(tech_track_max(player))]


def trade_value(player, resource):
    """Resources of this kind that trade for 1 of another (science 2:1 for The Spiral)."""
    return of(player).get(f"{resource}_trade_value", player["trade_value"])


def trade_ratio_text(player):
    """The player's trade ratio as text, naming any resource that trades differently."""
    text = f"{player['trade_value']}:1"
    for resource in ("materials", "money", "science"):
        if trade_value(player, resource) != player["trade_value"]:
            text += f", {resource} {trade_value(player, resource)}:1"
    return text


def call_to_arms_materials(player):
    """The printed materials gained per ship type destroyed while the sector is not yours."""
    return of(player).get("call_to_arms_materials", CALL_TO_ARMS_MATERIALS)


def tech_masters_extra(player):
    """Tech Masters' extra science: the first wrong-tray cost and the step added per later use."""
    return of(player).get("tech_masters_extra", TECH_MASTERS_EXTRA)


def orbital_cube_types(player):
    """The cube types an orbital takes: gold only for Larval Hive."""
    return ["money"] if has(player, "larval_hive") else ["money", "science"]


def science_trade_value(player):
    """Resources paid per Science: Goblins buy at 6:1; Spiral's science_trade_value is its selling rate."""
    return of(player).get("science_buy_value", player["trade_value"])


def discovery_science(player, amount):
    """Science from Discovery Tiles and Artifact Keys; the Goblins halve it, rounding up."""
    return -(-amount // 2) if has(player, "halve_discovery_science") else amount


def action_apt(player, action, default=None):
    """The activations this action has, including a paid Midas Touch activation.

    A default lets an old save that predates the field behave as it did before.
    """
    apt = player[f"{action}_apt"] if default is None else player.get(f"{action}_apt", default)
    return apt + (1 if player.get("midasBoost") == action else 0)


def artwork_name(full_name):
    """The image and emoji key of a faction: artwork names differ from data keys (exl -> exile)."""
    return BY_NAME.get(full_name, {}).get("artwork", full_name)


def battle_rep_points(player):
    """Kurita: the +1/-1 battle markers sitting next to the reputation tiles still on the track."""
    bonuses = player.get("reputationBonuses", {})
    return sum(bonuses.get(str(x), 0) for x, tile in enumerate(player["reputation_track"]) if isinstance(tile, int))


def starting_sector_line(faction_key, sectors):
    """List all home-sector planets, including unpopulated advanced squares."""
    sector = sectors[FACTIONS[faction_key]["home_planet"]]
    planets = []
    for resource, icon, label in (("money", "🟡", "Money"),
                                  ("science", "🟣", "Science"),
                                  ("material", "🟤", "Materials"),
                                  ("neutral", "⚪", "Neutral")):
        for suffix, prefix in (("", ""), ("adv", "Advanced ")):
            count = len(sector[f"{resource}{suffix}_pop"])
            if count:
                planets.append(f"{count} {icon} {prefix}{label}")
    return "- Starting sector planets: " + ", ".join(planets)


def income_track(player, resource):
    """The income wheel for a resource: Goblins have their own science wheel; old saves predate it."""
    row = of(player)
    if resource == "science":
        return row.get("science_population_track", row["population_track"])
    return row["population_track"]
