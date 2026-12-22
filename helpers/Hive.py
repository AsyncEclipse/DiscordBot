"""The Hive's rules that are plain state: Hive Mind, the Queen's shield, her slots, Harvest and the Trophy.

The Queen is the faction's Starbase ("sb"): it moves like the Turtugan Harvester
(`FactionData.mobile_starbase`), and `ship_stock[3]` is the "only 1 Queen" guard
(0 while she lives, 1 once she dies).
"""
import copy

from helpers import FactionData

SHIP_RANK = {"int": 0, "cru": 1, "drd": 2, "sb": 3}
SHIP_NAMES = {"int": "Interceptor", "cru": "Cruiser", "drd": "Dreadnought", "sb": "Queen"}
MAX_HARVEST_SCORE = 5
TROPHY_VP = 2
CONVERSION_BASE = 10  # the Queen costs 10 Materials; a converted ship pays the difference
SHORT = {"interceptor": "int", "cruiser": "cru", "dread": "drd", "dreadnought": "drd", "starbase": "sb"}


def classes_present(game, pos, color):
    """The Hive's ship classes (short names) in a sector."""
    return {ship.split("-")[1] for ship in game.gamestate["board"][pos].get("player_ships", [])
            if ship.split("-")[0] == color and ship.split("-")[1] in SHIP_RANK}


def mind_bonus(game, pos, color, unit):
    """Hive Mind: +1 to Hit for each larger Hive ship class present."""
    if color == "ai" or not FactionData.has(game.getPlayerObjectFromColor(color), "hive_mind"):
        return 0
    rank = SHIP_RANK.get(SHORT.get(unit, unit), len(SHIP_RANK))
    return sum(1 for other in classes_present(game, pos, color) if SHIP_RANK[other] > rank)


def queen_shield(game, pos, color, unit):
    """The Queen gets a -1 Shield (one more point of shield) for each other Hive ship present."""
    # "-1 Shield" is Eclipse's printed shield notation (harder to hit): the bonus is positive, do not flip the sign.
    if color == "ai" or SHORT.get(unit, unit) != "sb":
        return 0
    if not FactionData.has(game.getPlayerObjectFromColor(color), "queen"):
        return 0
    ships = [ship for ship in game.gamestate["board"][pos].get("player_ships", [])
             if ship.split("-")[0] == color and ship.split("-")[1] in SHIP_RANK]
    return len(ships) - 1  # shields subtract from the roll, so this makes her harder to hit


def has_queen(player):
    return FactionData.has(player, "queen")


def ship_label(player, ship):
    """A ship class's name for players to read: the Hive's Starbase is the Queen."""
    return "Queen" if ship in ("starbase", "sb") and has_queen(player) else ship


def locked_slots(player):
    return [index for index, part in enumerate(player["starbase_parts"]) if part == "lck"]


def set_slot(player, index, part):
    """Lock or unlock a Queen slot in the blueprint and in its printed copy, so removing a part cannot undo it."""
    for key in ("starbase_parts", "old_starbase_parts"):
        if key in player:
            player[key] = [part if i == index else old for i, old in enumerate(player[key])]


def unlock_slot(player, index):
    set_slot(player, index, "empty")


def lock_slot(player, index):
    set_slot(player, index, "lck")


def harvested_sectors(game, color):
    return [pos for pos, tile in game.gamestate["board"].items() if tile.get("harvested") == color]


def harvest_sectors(game, player):
    """Unharvested sectors the Hive controls and the Queen occupies at the end of the Combat Phase."""
    from helpers.CombatHelper import Combat
    if (not game.is_everyone_passed() or Combat.findTilesInConflict(game)
            or Combat.findTilesInContention(game)):
        return []
    return [pos for pos, tile in game.gamestate["board"].items()
            if f"{player['color']}-sb" in tile.get("player_ships", []) and tile.get("owner") == player["color"]
            and not tile.get("harvested")]


def harvest_ships(player):
    return player.get("colony_ships", 0) + player.get("harvest_colony_ships", 0)


def spend_harvest_ship(player):
    """A cube placed or replaced uses one colony ship; the Harvest-only ones go first."""
    if player.get("harvest_colony_ships", 0) > 0:
        player["harvest_colony_ships"] -= 1
    else:
        player["colony_ships"] -= 1


def harvest_vp(player):
    return player.get("harvestScore", 0)


def trophy_vp(gamestate, player):
    return TROPHY_VP if gamestate.get("queenTrophy") == player["color"] else 0


def queen_destroyed(game, owner_color, destroyer):
    """A Queen died: lose a Harvest Score point and owe a Locked tile; a player (not the AI) holds the Trophy."""
    player = game.getPlayerObjectFromColor(owner_color)
    player["harvestScore"] = max(0, player.get("harvestScore", 0) - 1)
    player["hiveLockPending"] = player.get("hiveLockPending", 0) + 1
    if destroyer not in ("ai", "blackhole", "supernova") and destroyer != owner_color:
        game.gamestate["queenTrophy"] = destroyer
        game.gamestate["queenTrophyNews"] = destroyer  # offerLocks announces it, it has a channel


HARVEST_PLAYER_FIELDS = (
    "money_pop_cubes", "science_pop_cubes", "material_pop_cubes", "colony_ships",
    "harvest_colony_ships", "harvestScore", "starbase_parts", "old_starbase_parts",
    "ancient_parts", "detailsOflastAction",
)


def harvest_player_state(player):
    return {key: copy.deepcopy(player[key]) for key in HARVEST_PLAYER_FIELDS if key in player}


def record_harvest_changes(player, before):
    """Record only this Harvest operation, so other events are never part of its undo."""
    snapshot = player.get("hiveHarvestUndo")
    if snapshot is None or "changes" not in snapshot:
        return
    after = harvest_player_state(player)
    for key in HARVEST_PLAYER_FIELDS:
        if before.get(key) != after.get(key):
            snapshot["changes"].append([key, before.get(key), after.get(key)])


def undo_harvest_changes(player):
    for key, before, after in reversed(player["hiveHarvestUndo"]["changes"]):
        current = player.get(key)
        if isinstance(after, int):
            if before is None and current == after:
                player.pop(key, None)
            else:
                player[key] = max(0, current - (after - (before or 0)))
        elif key in ("starbase_parts", "old_starbase_parts") and before is not None:
            for index in reversed(range(len(after))):
                if index >= len(current) or current[index] != after[index]:
                    continue
                if index >= len(before):
                    current.pop(index)
                elif before[index] != after[index]:
                    current[index] = before[index]
        elif key == "ancient_parts":
            for part in set((before or []) + after):
                difference = (before or []).count(part) - after.count(part)
                if difference > 0:
                    current.extend([part] * difference)
                for count in range(-difference):
                    if part in current:
                        current.remove(part)
        elif current == after:
            if before is None:
                player.pop(key, None)
            else:
                player[key] = before
