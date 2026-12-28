import asyncio
import copy
from contextlib import contextmanager
import json
import time
import discord
import config
import shutil
from helpers import FactionData, Hive
from helpers.DrawHelper import DrawHelper
from helpers.EmojiHelper import Emoji
from helpers.PlayerHelper import PlayerHelper
from helpers.ShipHelper import ship_damage_slots
from helpers.Turtugan import DeepSpace, Harvester
import os
from jproperties import Properties
import random
import tempfile
from discord.ui import View, Button

# Nebula Sectors (295/395) are one hex split into three Subsectors. Edges are
# indexed 0=N, 1=NE, 2=SE, 3=S, 4=SW, 5=NW at zero rotation; the parent board position holds
# the Ancient subsector, subsectors b/c the discovery ones.
NEBULA_WEDGES = {"": (1, 2), "b": (0, 5), "c": (3, 4)}


ALLIANCE_TILES = ["nova", "flare", "vortex"]
LAST_ROUND = 8


def areAlliedByPlayer(playerA, playerB):
    """True when two player dicts share a trade tile neither has betrayed."""
    shared = set(playerA.get("alliances", {})).intersection(playerB.get("alliances", {}))
    return any(not playerA["alliances"][tile] and not playerB["alliances"][tile] for tile in shared)


class GamestateHelper:
    def __init__(self, game_id: discord.TextChannel = None, nameID: str = None):
        if game_id is not None:
            nameID = game_id.name
        if "-" in nameID:
            game_id = nameID.split("-")[0]
        else:
            game_id = nameID
        self.game_id = game_id
        self.save_batch_depth = 0
        self.has_pending_save = False
        self.gamestate = self.get_gamestate()

    def getPlayersID(self, player):
        return player["player_name"].replace(">@", "").replace(">", "")

    def setRound(self, rnd: int):
        self.gamestate["roundNum"] = rnd
        self.update()

    def addShrine(self, tile, shrineType):
        self.gamestate["board"][tile][f"{shrineType}_shrine"] = 1
        if "shrines" in self.gamestate["board"][tile]:
            self.gamestate["board"][tile]["shrines"] += 1
        else:
            self.gamestate["board"][tile]["shrines"] = 1
        self.update()

    def initilizeKey(self, key):
        self.gamestate[key] = []
        self.update()

    def changeShip(self, ship, value):
        self.gamestate[ship+"_type"] = value
        self.update()
    def removeFromKey(self, key, deletion):
        if deletion in self.gamestate.get(key, []):
            self.gamestate[key].remove(deletion)
            self.update()

    def addToKey(self, key, addition):
        if addition not in self.gamestate.get(key, []):
            self.gamestate[key].append(addition)
            self.update()

    def saveLastButtonPressed(self, buttonID: str, pressed_at: float = 0, message_id=None):
        self.gamestate["lastButton"] = buttonID
        self.gamestate["lastButtonTime"] = pressed_at
        self.gamestate["lastButtonMessage"] = message_id
        self.update()

    def changeColor(self, colorOld, colorNew):
        def replace_string_in_dict(original_dict, old_string, new_string):
            new_dict = {}
            for key, value in original_dict.items():
                new_key = key.replace(old_string, new_string)
                if isinstance(value, dict):
                    new_value = replace_string_in_dict(value, old_string, new_string)
                elif isinstance(value, list):
                    new_value = [item.replace(old_string, new_string)
                                 if isinstance(item, str) else item for item in value]
                elif isinstance(value, str):
                    new_value = value.replace(old_string, new_string)
                else:
                    new_value = value
                new_dict[new_key] = new_value
            return new_dict
        modified_dict = replace_string_in_dict(self.gamestate, colorOld, colorNew)

        self.gamestate = modified_dict
        self.update()

    async def endGame(self, interaction: discord.Interaction):
        guild = interaction.guild
        self.gamestate["gameEnded"] = True
        self.update()
        history_path = f'GameHistory/{self.game_id}'
        if os.path.exists(history_path):
            shutil.make_archive(history_path, 'zip', history_path)
            stats_channel = discord.utils.get(guild.channels, name='ggranger-stats-paradise')
            if stats_channel:
                zf = discord.File(f'{history_path}.zip')
                await stats_channel.send(file=zf)
            os.remove(f'{history_path}.zip')
            shutil.rmtree(f'{history_path}')
        category = interaction.channel.category
        role = discord.utils.get(guild.roles, name=self.game_id)
        for channel in guild.channels:
            if isinstance(channel, discord.TextChannel) and self.game_id in channel.name:
                await channel.delete()
        if len(category.channels) < 1:
            await category.delete()
        chronicles_channel = discord.utils.get(guild.channels, name='game-chronicles')
        if chronicles_channel and isinstance(chronicles_channel, discord.TextChannel):
            message_to_send = self.game_id + " has concluded!"
            message = await chronicles_channel.send(message_to_send)
            thread = await message.create_thread(name=self.game_id)
            drawing = DrawHelper(self.gamestate)
            map = await asyncio.to_thread(drawing.show_game)
            await thread.send(file=map)
            winner, highestScore, faction = self.getWinner()
            await thread.send(f"{role.mention} final state here. {winner} won with {highestScore} points.")
        if role:
            await role.delete()
        file_path = f"{config.gamestate_path}/{self.game_id}_saveFile.json"
        if os.path.exists(file_path):
            os.remove(file_path)

    def updatePingTime(self):
        self.gamestate["lastPingTime"] = time.time()
        self.update()

    def getScoringUnits(self):
        """Players grouped the way they score: an Alliance is a single unit.
        Each unit is (colors, score, resources), with an Alliance's VP and
        resources averaged across its members and rounded down, as the rules
        require. Best unit first."""
        drawing = DrawHelper(self.gamestate)
        units = []
        seen = set()
        for playerID in self.gamestate["players"]:
            playerObj = self.get_player(playerID)
            if playerObj["color"] in seen:
                continue
            colors = [playerObj["color"]] + self.getAlliedColors(playerObj)
            seen.update(colors)
            score = 0
            resources = 0
            for color in colors:
                member = self.getPlayerObjectFromColor(color)
                score += drawing.get_public_points(member, False)
                resources += member["science"] + member["money"] + member["materials"]
            units.append((colors, score // len(colors), resources // len(colors)))
        units.sort(key=lambda unit: (unit[1], unit[2]), reverse=True)
        return units

    def getUnitScore(self, player, showPrivateRegardless=False):
        """The score this player actually wins with. An Alliance shares one score."""
        drawing = DrawHelper(self.gamestate)
        colors = [player["color"]] + self.getAlliedColors(player)
        total = sum(drawing.get_public_points(self.getPlayerObjectFromColor(color), showPrivateRegardless)
                    for color in colors)
        return total // len(colors)

    def getWinner(self):
        units = self.getScoringUnits()
        if not units:
            return ("", 0, "")
        colors, score, _resources = units[0]
        names = [self.getPlayerObjectFromColor(color)["player_name"] for color in colors]
        factions = [self.getPlayerObjectFromColor(color)["name"] for color in colors]
        return (" and ".join(names), score, " and ".join(factions))

    def setAdvancedAI(self, status: bool):
        self.gamestate["advanced_ai"] = status
        self.update()

    def setOutlines(self, status: bool):
        self.gamestate["turnOffLines"] = not status
        self.update()
    
    def setCommunityMode(self, status: bool):
        self.gamestate["communityMode"] = status
        self.update()

    def setFancyShips(self, status: bool):
        self.gamestate["fancy_ships"] = status
        self.update()

    def setAlliances(self, status: bool):
        self.gamestate["alliances"] = status
        self.update()

    def isLastRound(self):
        """The bot plays rounds 1..LAST_ROUND; upkeep past it declares the winner."""
        return self.gamestate.get("roundNum", 1) >= LAST_ROUND

    async def declareWinner(self, interaction: discord.Interaction):
        self.gamestate["gameEnded"] = True
        self.update()
        drawing = DrawHelper(self.gamestate)
        winner, highestScore, faction = self.getWinner()
        if interaction.message:
            await interaction.message.delete()
        guild = interaction.guild
        role = discord.utils.get(guild.roles, name=self.game_id)
        stats = await asyncio.to_thread(drawing.show_game)
        await interaction.channel.send(f"{role.mention} {winner} is the winner with {highestScore} points",
                                       file=stats)
        view = View()
        view.add_item(Button(label="End Game", style=discord.ButtonStyle.blurple, custom_id="FCIDdummy_endGame"))
        await interaction.channel.send("Hit this button to cleanup the channels.", view=view)

    def getLocationFromID(self, id):
        return next((tile for tile in self.gamestate["board"]
                     if self.gamestate["board"][tile]["sector"] == str(id)),
                    None)

    def preGameTasks(self):
        """The pre-game actions still to do, as [player id, task] pairs."""
        return self.gamestate.get("pre_game", {}).get("tasks", [])

    def get_gamestate(self):
        with open(f"{config.gamestate_path}/{self.game_id}.json", "r") as f:
            gamestate = json.load(f)
        for player in gamestate.get("players", {}).values():
            PlayerHelper.sync_blueprint_slots(player)
            if (Hive.has_queen(player) and any(
                    entry.split("_")[1] == f"{player['color']}-sb" for entry in player.get("blackHoleReturn", []))):
                player["ship_stock"][3] = 0
            if not FactionData.of(player).get("minor_species_build_discounts", True):
                # Remove Minor Species discounts applied by older bot versions.
                for key, value in FactionData.BY_NAME[player["name"]].items():
                    if key.startswith("cost_"):
                        player[key] = value
        return gamestate

    def saveEndRound(self):
        output_dir = f'GameHistory/{self.game_id}'
        if not os.path.exists(output_dir):
            os.makedirs(output_dir)
        with open(f'GameHistory/{self.game_id}/{self.game_id}-{self.gamestate["roundNum"]-1}.json', "w") as outfile:
            json.dump(self.gamestate, outfile)

    def get_saveFile(self):
        if not os.path.exists(f"{config.gamestate_path}/{self.game_id}_saveFile.json"):
            data = {
                "oldestSaveNum": 0,
                "newestSaveNum": 0
            }
            with open(f"{config.gamestate_path}/{self.game_id}_saveFile.json", 'w') as json_file:
                json.dump(data, json_file, indent=4)
        with open(f"{config.gamestate_path}/{self.game_id}_saveFile.json", "r") as f:
            saveFile = json.load(f)
        return saveFile

    def addPlayers(self, list):
        for i in list:
            if i[0] not in self.gamestate["players"]:
                self.gamestate["players"].update({i[0]: {"player_name": f"<@{str(i[0])}>"}})
        self.update()

    def tile_draw(self, ring):
        ring = int(int(ring) / 100)
        ring = min(3, ring)
        if all([len(self.gamestate[f"tile_deck_{ring}00"]) == 0,
                len(self.gamestate.get(f"tile_discard_deck_{ring}00", [])) > 0]):
            self.gamestate[f"tile_deck_{ring}00"] = self.gamestate[f"tile_discard_deck_{ring}00"]
            self.gamestate[f"tile_discard_deck_{ring}00"] = []
        random.shuffle(self.gamestate[f"tile_deck_{ring}00"])
        tile = self.gamestate[f"tile_deck_{ring}00"].pop(0)
        self.update()
        return tile

    def tile_draw_specific(self, ring, system):
        ring = int(int(ring) / 100)
        ring = min(3, ring)
        if system in self.gamestate[f"tile_deck_{ring}00"]:
            self.gamestate[f"tile_deck_{ring}00"].remove(system)
        self.update()
        return system

    def add_specific_tile_to_deck(self, ring, system):
        ring = int(int(ring) / 100)
        ring = min(3, ring)
        if system not in self.gamestate[f"tile_deck_{ring}00"]:
            self.gamestate[f"tile_deck_{ring}00"].append(system)
        self.update()
        return system

    def tile_discard(self, sector):
        firstNum = int(int(sector) / 100)
        firstNum = min(3, firstNum)
        if "tile_discard_deck_" + str(firstNum) + "00" not in self.gamestate:
            self.gamestate["tile_discard_deck_" + str(firstNum) + "00"] = []
        self.gamestate[f"tile_discard_deck_{firstNum}00"].append(sector)
        self.update()

    @staticmethod
    def getShipFullName(shipAbbreviation):
        if shipAbbreviation == "int":
            return "interceptor"
        elif shipAbbreviation == "cru":
            return "cruiser"
        elif shipAbbreviation == "drd":
            return "dreadnought"
        elif shipAbbreviation == "sb":
            return "starbase"
        elif shipAbbreviation == "orb":
            return "orbital"
        elif shipAbbreviation == "mon":
            return "monolith"
        else:
            return shipAbbreviation

    @staticmethod
    def getShipShortName(shipName: str):
        shipName = shipName.lower()
        if shipName == "interceptor":
            return "int"
        elif shipName == "cruiser":
            return "cru"
        elif shipName == "dreadnought" or shipName == "dread":
            return "drd"
        elif shipName == "starbase":
            return "sb"
        elif shipName == "orbital":
            return "orb"
        elif shipName == "monolith":
            return "mon"
        else:
            return shipName

    @staticmethod
    def getShipsWithParts(player):
        """Ship types this faction actually fields (its blueprints live in its data)."""
        return [ship for ship in ("interceptor", "cruiser", "dread", "starbase", "orb")
                if FactionData.of(player).get(f"{ship}_parts")]

    def rotate_tile(self, position, orientation):
        tile = self.gamestate["board"][position]
        tile.update({"orientation": (tile["orientation"] + orientation) % 360})
        self.gamestate["board"][position] = tile
        self.update()

    def addWarpPortal(self, position):
        tile = self.gamestate["board"][position]
        tile.update({"warp": 1})
        tile["warpPoint"] = 1
        self.gamestate["board"][position] = tile
        self.update()

    def add_tile(self, position, orientation, sector, owner=None):

        with open("data/sectors.json") as f:
            tile_data = json.load(f)
        try:
            tile = tile_data[sector]
            if owner is not None:
                tile["owner"] = owner
                if position not in self.gamestate["players"][self.get_player_from_color(owner)]["owned_tiles"]:
                    self.gamestate["players"][self.get_player_from_color(owner)]["owned_tiles"].append(position)

            if tile["ancient"] or tile["guardian"] or tile["gcds"]:
                adv = ""
                anc, grd, gcds = tile["ancient"], tile["guardian"], tile["gcds"]
                if anc:
                    tile["player_ships"].append("ai-anc" + adv)
                    if tile["ancient"] > 1:
                        tile["player_ships"].append("ai-anc" + adv)
                if grd:
                    tile["player_ships"].append("ai-grd" + adv)
                if gcds:
                    tile["player_ships"].append("ai-gcds" + adv)
            tile.update({"sector": sector})
            tile.update({"orientation": orientation})
        except KeyError:
            tile = {"sector": sector, "orientation": orientation}
        self.gamestate["board"][position] = tile

        configs = Properties()
        if self.gamestate.get("5playerhyperlane"):
            if self.gamestate.get("player_count") == 5:
                with open("data/tileAdjacencies_5p.properties", "rb") as f:
                    configs.load(f)
            elif self.gamestate.get("player_count") == 4:
                with open("data/tileAdjacencies_4p.properties", "rb") as f:
                    configs.load(f)
            else:
                with open("data/tileAdjacencies.properties", "rb") as f:
                    configs.load(f)
        else:
            with open("data/tileAdjacencies.properties", "rb") as f:
                configs.load(f)
        if position is not None and sector != "sector3back" and sector != "supernovaExploded":
            tiles = configs.get(position)[0].split(",")
            for adjTile in tiles:
                discard = 0
                if "tile_discard_deck_300" in self.gamestate:
                    discard = len(self.gamestate["tile_discard_deck_300"])
                if (adjTile not in self.gamestate["board"] and adjTile in configs
                        and (len(self.gamestate["tile_deck_300"]) + discard > 0
                             or DeepSpace.keep_outer_rim(self))):
                    self.add_tile(adjTile, 0, "sector3back")
        if position is not None and tile.get("type") == "nebula":
            neighbors = configs.get(position)[0].split(",")
            suffixes = [""] + list(tile["subsectors"])
            for suffix in suffixes:
                sub = tile if suffix == "" else {**copy.deepcopy(tile), **tile["subsectors"][suffix],
                                                 "ancient": 0, "player_ships": [], "nebula_parent": position}
                # every Nebula edge is a wormhole, and siblings connect through internal wormholes
                sub["adjacent"] = ([neighbors[(d - orientation // 60) % 6] for d in NEBULA_WEDGES[suffix]]
                                   + [position + s for s in suffixes if s != suffix])
                sub["nebula_internal"] = [position + s for s in suffixes if s != suffix]
                self.gamestate["board"][position + suffix] = sub
        self.update()

    def nebula_subsector_for_edge(self, parent, edge):
        local_edge = (edge + self.gamestate["board"][parent]["orientation"] // 60) % 6
        return parent + next(s for s, wedge in NEBULA_WEDGES.items() if local_edge in wedge)

    def get_tile_label(self, position):
        tile = self.gamestate["board"][position]
        if "nebula_internal" not in tile:
            return position
        parent = tile.get("nebula_parent", position)
        suffix = position[len(parent):].upper() or "A"
        return f"{parent}-{suffix}"

    def add_control(self, color, position):
        self.gamestate["board"][position]["owner"] = color
        if position not in self.gamestate["players"][self.get_player_from_color(color)]["owned_tiles"]:
            self.gamestate["players"][self.get_player_from_color(color)]["owned_tiles"].append(position)
        amount = max(0, self.gamestate["players"][self.get_player_from_color(color)]["influence_discs"] - 1)
        self.gamestate["players"][self.get_player_from_color(color)]["influence_discs"] = amount
        self.update()

    def damage_targets(self, position, ship):
        tile = self.gamestate["board"][position]
        slots = ship_damage_slots(tile, ship)
        if len(slots) == 1:
            return [ship]
        return [f"{ship}:{index}" for index, damage in enumerate(slots) if damage is not None]

    def ship_damage(self, position, target):
        ship, _, slot = target.partition(":")
        slots = ship_damage_slots(self.gamestate["board"][position], ship)
        if slot:
            index = int(slot)
            return slots[index] if 0 <= index < len(slots) else None
        return max((damage for damage in slots if damage is not None), default=0)

    def add_damage(self, target, position, damage):
        ship, _, slot = target.partition(":")
        tile = self.gamestate["board"][position]
        slots = ship_damage_slots(tile, ship)
        index = int(slot) if slot else slots.index(max(value for value in slots if value is not None))
        slots[index] = max(slots[index] + damage, 0)
        tracker = tile.setdefault("damage_tracker", {})
        ship = ship.removesuffix("adv")
        tracker.pop(ship + "adv", None)
        tracker[ship] = slots[0] if len(slots) == 1 else slots
        self.update()
        return slots[index]

    def repair_damage(self, ship, position):
        return self.add_damage(ship, position, -1)

    def destroy_ship(self, target: str, position, destroyer):
        ship = target.partition(":")[0]
        gained = 0
        owner = ship.split("-")[0]
        tile = self.gamestate["board"][position]
        if ship not in tile["player_ships"] and ship + "adv" not in tile["player_ships"]:
            return 0
        if "orb" not in ship:
            self.remove_units([target], position)
        else:
            if tile.get("orbital_pop"):  # absent until its first cube
                self.remove_pop(["orbital_pop"], position, self.get_player_from_color(tile["owner"]), True)
            tile.get("damage_tracker", {}).pop(ship, None)
        if owner != "ai" and tile.get("owner") != owner:
            player = self.getPlayerObjectFromColor(owner)
            if FactionData.has(player, "call_to_arms"):
                gained = FactionData.call_to_arms_materials(player).get(
                    ship.split("-")[1].replace("adv", ""), 0)
                player["materials"] += gained

        kind = ship.split("-")[1]
        if kind == "sb" and FactionData.has(self.getPlayerObjectFromColor(owner), "queen"):
            kind = "queen"  # worth 3 Battle Rep tiles
            Hive.queen_destroyed(self, owner, destroyer)
        if destroyer != "ai" and destroyer not in ship:
            key = "ships_destroyed_by_" + destroyer
            if key not in self.gamestate["board"][position]:
                self.gamestate["board"][position][key] = []
            self.gamestate["board"][position][key].append(kind)
        self.update()
        return gained

    def cleanAllTheTiles(self):
        for position in self.gamestate["board"]:
            self.gamestate["board"][position].pop("damage_tracker", None)
            self.gamestate["board"][position].pop("unitsToRetreat", None)
            self.gamestate["board"][position].pop("pendingRiftDice", None)
            self.gamestate["board"][position].pop("pendingRiftBackfire", None)
            self.gamestate["board"][position].pop("carapaceShields", None)
            self.gamestate["board"][position].pop("carapacePendingMissiles", None)
            self.gamestate["board"][position].pop("carapaceRollOldLength", None)
            self.gamestate["board"][position].pop("lyraRerollPending", None)
            self.gamestate["board"][position].pop("lyraRerollToken", None)
            for key in ("nineLivesPending", "nineLivesOldLength", "nineLivesRiftBackfire", "nineLivesToken",
                        "gnatsPending", "gnatsDecided", "gnatsToken"):
                self.gamestate["board"][position].pop(key, None)
            self.gamestate["board"][position].pop("combatEntryOrder", None)
            self.gamestate["board"][position].pop("firstShotPhase", None)
            self.gamestate["board"][position].pop("firstShotSide", None)
            for player in self.gamestate["players"]:
                color = self.gamestate["players"][player]["color"]
                key = "ships_destroyed_by_" + color
                self.gamestate["board"][position].pop(key, None)
                self.gamestate["board"][position].pop("retreatPenalty" + color, None)
            if "player_ships" in self.gamestate["board"][position]:
                self.fixshipsOrder(position)
        self.update()

    def getReputationTilesToDraw(self, position, color):
        key = "ships_destroyed_by_" + color
        count = 1
        if "retreatPenalty" + color in self.gamestate["board"][position]:
            count = 0
        if count == 0 and FactionData.has(self.getPlayerObjectFromColor(color), "honour_victorious"):
            # Kurita's card removes every Battle Rep draw after any retreat, including destroyed ships.
            self.gamestate["board"][position].pop(key, None)
            self.update()
            return 0
        if key not in self.gamestate["board"][position]:
            self.update()
            return count
        else:
            for ship in self.gamestate["board"][position][key]:
                if "anc" in ship or ship == "sb" or ship == "int" or ship == "orb":
                    count += 1
                if ship == "cru" or "grd" in ship:
                    count += 2
                if ship in ("drd", "queen") or "gcds" in ship:
                    count += 3
            del self.gamestate["board"][position][key]
        self.update()
        return min(5, count)

    def remove_control(self, color, position):
        self.gamestate["board"][position]["owner"] = 0
        if "currentAction" in self.gamestate["board"][position]:
            self.gamestate["board"][position]["currentAction"] = "move"
        self.gamestate["players"][self.get_player_from_color(color)]["owned_tiles"].remove(position)
        amount = min(15, self.gamestate["players"][self.get_player_from_color(color)]["influence_discs"] + 1)
        self.gamestate["players"][self.get_player_from_color(color)]["influence_discs"] = amount
        self.update()

    def add_warp(self, position):
        self.gamestate["board"][position]["warp"] = 1
        self.gamestate["board"][position]["warpDisc"] = 2
        self.update()

    def updatePlayerNames(self, interaction: discord.Interaction):
        if self.gamestate.get("communityMode",False):
            for player in self.gamestate["players"]:
                shortFaction = FactionData.artwork_name(self.gamestate["players"][player]["name"])
                emoji = Emoji.getEmojiByName(Emoji.token_name(shortFaction))
                role = discord.utils.get(interaction.guild.roles, name=self.gamestate["players"][player]["color"])
                if role != None:
                    self.gamestate["players"][player]["player_name"] = f"{role.mention} {emoji}"
        self.update()

    async def updateNamesAndOutRimTiles(self, interaction: discord.Interaction):
        for player in self.gamestate["players"]:
            if "username" not in self.gamestate["players"][player]:
                if not self.gamestate.get("communityMode",False):
                    member = interaction.guild.get_member(int(player))
                    self.gamestate["players"][player]["username"] = (member.display_name if member
                                                                     else self.gamestate["players"][player]["player_name"])
                else:
                    self.gamestate["players"][player]["username"] = "Team "+self.gamestate["players"][player]["color"]
            tiles = self.gamestate["players"][player]["owned_tiles"][:]
            for tile in tiles:
                if any(["owner" not in self.gamestate["board"][tile],
                        self.gamestate["board"][tile]["owner"] != self.gamestate["players"][player]["color"]]):
                    self.gamestate["players"][player]["owned_tiles"].remove(tile)

        if len(self.gamestate["tile_deck_300"]) == 0:
            role = discord.utils.get(interaction.guild.roles, name=self.game_id)
            if len(self.gamestate.get("tile_discard_deck_300", [])) > 0:
                self.gamestate["tile_deck_300"] = self.gamestate["tile_discard_deck_300"]
                self.gamestate["tile_discard_deck_300"] = []
                if role:
                    await interaction.channel.send(role.mention +
                                                   " shuffling the discarded outer rim tiles back into the deck")
            elif not DeepSpace.keep_outer_rim(self):
                keysToRemove = []
                for key, value in self.gamestate["board"].items():
                    if value["sector"] == "sector3back":
                        keysToRemove.append(key)
                if role and len(keysToRemove) > 0:
                    await interaction.channel.send(role.mention + " the outer rim has run out of tiles to explore")
                for key in keysToRemove:
                    del self.gamestate["board"][key]
        self.update()

    def makeEveryoneNotTraitor(self):
        for player in self.gamestate["players"]:
            if "traitor" in self.gamestate["players"][player]:
                self.gamestate["players"][player]["traitor"] = False
        self.update()

    def add_units_illegal(self, unit_list, position):
        color = unit_list[0].split("-")[0]
        for i in unit_list:
            self.gamestate["board"][position]["player_ships"].append(i)
        self.update()

    def add_units(self, unit_list, position):
        color = unit_list[0].split("-")[0]
        player = self.get_player_from_color(color)
        for i in unit_list:
            if "int" in i:
                self.gamestate["players"][player]["ship_stock"][0] -= 1
            if "cru" in i:
                self.gamestate["players"][player]["ship_stock"][1] -= 1
            if "drd" in i:
                self.gamestate["players"][player]["ship_stock"][2] -= 1
            if "sb" in i:
                self.gamestate["players"][player]["ship_stock"][3] -= 1
            if all([color == self.gamestate["board"][position]["owner"],
                    len(self.gamestate["board"][position]["player_ships"]) > 0]):
                self.gamestate["board"][position]["player_ships"].insert(0, i)
            else:
                self.gamestate["board"][position]["player_ships"].append(i)
        self.noteUnitEntry(color, position)
        self.pruneEntryOrder(position)
        self.update()

    def getEntryOrder(self, position):
        """Colours in the order they entered this sector, earliest first. The
        rules use this to break ties between allies for dice assignment,
        reputation draws and influence placement."""
        return self.gamestate["board"].get(position, {}).get("entryOrder", [])

    def getCombatEntryOrder(self, position):
        """Entry order captured when combat began, including players later removed."""
        tile = self.gamestate["board"].get(position, {})
        if "combatEntryOrder" in tile:
            return tile["combatEntryOrder"]
        # shortcut: old saves lack eliminated players' entry order; set combatEntryOrder for an ongoing battle.
        return self.getEntryOrder(position)

    def noteUnitEntry(self, color, position):
        tile = self.gamestate["board"][position]
        entryOrder = tile.setdefault("entryOrder", [])
        if color not in entryOrder:
            entryOrder.append(color)

    def pruneEntryOrder(self, position):
        """Drop colours with no ships left; they are no longer in the sector. Monoliths and Orbitals are
        no ships, except an Orbital of the Exiles from the moment it gets a cube until it loses it."""
        from helpers.CombatHelper import Combat
        tile = self.gamestate["board"].get(position)
        if tile is None or "entryOrder" not in tile:
            return
        present = [ship.split("-")[0] for ship in tile.get("player_ships", [])
                   if "mon" not in ship and ("orb" not in ship or Combat.exile_orbital_exists(self, position))]
        tile["entryOrder"] = [color for color in tile["entryOrder"] if color in present]
        for color in present:
            if color != "ai":
                self.noteUnitEntry(color, position)

    def displayPlayerStats(self, player):
        money = player["money"]
        moneyIncrease = f"+{player['population_track'][player['money_pop_cubes'] - 1]}"
        moneyIncrease2 = "Error"
        if player["money_pop_cubes"] - 2 >= 0:
            moneyIncrease2 = f"+{player['population_track'][player['money_pop_cubes'] - 2]}"
        influence_track = [30, 25, 21, 17, 13, 10, 7, 5, 3, 2, 1, 0, 0, 0, 0, 0]
        moneyDecrease = str(influence_track[player["influence_discs"]])
        moneyDecrease2 = "Error"
        if player["influence_discs"] > 0:
            moneyDecrease2 = "-"+str(influence_track[player["influence_discs"] - 1])
        else:
            moneyDecrease2 = "Illegal (discs have run out)"
        science = player["science"]
        moneyEmoji = Emoji.getEmojiByName("money")
        scienceEmoji = Emoji.getEmojiByName("science")
        materialEmoji = Emoji.getEmojiByName("material")
        scienceIncrease = player["population_track"][player["science_pop_cubes"] - 1]
        scienceIncrease = f"+{scienceIncrease}"
        materials = player["materials"]
        materialsIncrease = player["population_track"][player["material_pop_cubes"] - 1]
        materialsIncrease = f"+{materialsIncrease}"
        msg = "\n".join([". Your current economic situation is as follows:",
                         f"{moneyEmoji}: {money} ({moneyIncrease} - {moneyDecrease})",
                         f"{scienceEmoji}: {science} ({scienceIncrease})",
                         f"{materialEmoji}: {materials} ({materialsIncrease})"])
        if player["influence_discs"] > 0:
            msg +=f"\nIf you spend another disk, your maintenance cost will go from -{moneyDecrease} to {moneyDecrease2}."
        else:
            msg += "\nYou cannot do more actions because you are out of influence disks"
        if player['money_pop_cubes'] > 1:
            msg += f"\nIf you find a way to drop another money cube, your income will go from {moneyIncrease} to {moneyIncrease2}."
        else:
            msg += "\nYou cannot place more money cubes because they have all been placed."
        msg += f"\nYou have {player['colony_ships']}/{player['base_colony_ships']} colony ships ready at this time."
        if "harvest_colony_ships" in player:
            msg += (f"\nHarvest-only colony ships: {player['harvest_colony_ships']}"
                    f"/{player['base_harvest_colony_ships']}. Harvest score: {player.get('harvestScore', 0)}/"
                    f"{Hive.MAX_HARVEST_SCORE}.")
        if FactionData.has(player, "deep_space_explorers"):
            reserve = player.get("deep_space_sectors", [])
            msg += f"\nDeep Space reserve: {len(reserve)} hidden S3 sectors"
        harvesters = player.get("harvester_placements", [])
        if harvesters:
            msg += "\nHarvesters: " + ", ".join(f"{item['position']} {item['square']} (+1 {item['resource']})"
                                                for item in harvesters)
        if FactionData.has(player, "soul_hunters"):
            souls = player.get("wraithSouls", 0)
            msg += f"\nSouls captured: {souls} (+{souls} offboard power, +{souls} VP)"
        return msg

    def setCombatants(self, players, pos):
        tile = self.gamestate["board"][pos]
        tile["combatants"] = players
        if "combatEntryOrder" not in tile:
            entry_order = list(self.getEntryOrder(pos))
            for player in players:
                if player not in entry_order:
                    entry_order.append(player)
            tile["combatEntryOrder"] = entry_order
        self.update()

    def setCurrentSpeed(self, speed, pos):
        self.gamestate["board"][pos]["currentSpeed"] = speed
        self.update()

    def setRetreatingPenalty(self, color, pos):
        self.gamestate["board"][pos]["retreatPenalty" + color] = True
        self.update()

    def setRetreatingUnits(self, unitsToRetreat, pos):
        if "unitsToRetreat" not in self.gamestate["board"][pos]:
            self.gamestate["board"][pos]["unitsToRetreat"] = []
        self.gamestate["board"][pos]["unitsToRetreat"].append(unitsToRetreat)
        self.update()

    def removeCertainRetreatingUnits(self, unitsToRetreat, pos):
        if "unitsToRetreat" not in self.gamestate["board"][pos]:
            self.gamestate["board"][pos]["unitsToRetreat"] = []
        entries = self.gamestate["board"][pos]["unitsToRetreat"]
        if list(unitsToRetreat) in entries:  # saved entries are lists, callers pass tuples
            entries.remove(list(unitsToRetreat))
        self.update()

    def getRetreatingUnits(self, pos):
        if "unitsToRetreat" not in self.gamestate["board"][pos]:
            self.gamestate["board"][pos]["unitsToRetreat"] = []
            self.update()
        return self.gamestate["board"][pos]["unitsToRetreat"]

    def fixshipsOrder(self, pos):
        from collections import OrderedDict

        if "player_ships" not in self.gamestate["board"][pos]:
            return
        self.gamestate["board"][pos]["player_ships"] = [s for s in self.gamestate["board"][pos]["player_ships"] if "-" in s]
        arr = self.gamestate["board"][pos]["player_ships"]
        if len(arr) < 2:
            return
        colors_seen = OrderedDict()
        
        excludedColors = []
        colors_seen["ai"] = 0
        owner = self.gamestate["board"][pos].get("owner")
        if isinstance(owner, str):
            colors_seen[owner] = 1  # the controlling player always battles last, whenever they entered
        for color in self.getEntryOrder(pos):
            colors_seen.setdefault(color, len(colors_seen))

        for item in arr:
            color = item.split('-')[0]
            if color not in colors_seen:
                if "mon" in item or "orb" in item:
                    if color not in excludedColors:
                        excludedColors.append(color)
                else:
                    colors_seen[color] = len(colors_seen)

        for color in excludedColors:
            if color not in colors_seen:
                colors_seen[color] = len(colors_seen)

        self.gamestate["board"][pos]["player_ships"] = sorted([s.replace("adv", "") for s in arr],
                                                              key=lambda x: colors_seen[x.split('-')[0]])
        self.update()

    def setCurrentRoller(self, roller, pos):
        self.gamestate["board"][pos]["currentRoller"] = roller
        self.update()

    def setAttackerAndDefender(self, attacker, defender, pos):
        """Each side is a list of colours: one player, or a whole Alliance.
        The sector owner's side always defends."""
        owner = self.gamestate["board"][pos]["owner"]
        if isinstance(owner, str) and owner in attacker:
            attacker, defender = defender, attacker
        self.gamestate["board"][pos]["attacker"] = attacker
        self.gamestate["board"][pos]["defender"] = defender
        combatants = self.gamestate["board"][pos].setdefault("combatants", [])
        for side in (attacker, defender):
            colors = [side] if isinstance(side, str) else side
            for color in colors:
                if color not in combatants:
                    combatants.append(color)
        self.update()

    def setUnresolvedHits(self, amount, pos):
        self.gamestate["board"][pos]["unresolvedHits"] = amount
        self.update()

    def add_pop_specific(self, originalType: str, popType: str, number: int, position: str, playerID,
                         colony_ships: int = 1):
        if self.gamestate["players"][playerID]["colony_ships"] >= colony_ships:
            self.gamestate["players"][playerID]["colony_ships"] -= colony_ships
        else:
            return False
        if f"{originalType}_pop" in self.gamestate["board"][position]:
            self.gamestate["board"][position][f"{originalType}_pop"][number] += 1
        else:
            self.gamestate["board"][position][f"{originalType}_pop"] = [1]
        if originalType == "orbital":
            self.pruneEntryOrder(position)
        if popType.replace("adv", "") + "_pop_cubes" in self.gamestate["players"][playerID]:
            self.gamestate["players"][playerID][popType.replace("adv", "") + "_pop_cubes"] -= 1
        self.update()
        return True

    def add_disc_pop(self, popType: str, position: str, playerID):
        """Power of the Ancients: one population cube on the influence disc, taken from its track."""
        if self.gamestate["board"][position].get("disc_pop", [0])[0] > 0:
            return False
        if self.gamestate["players"][playerID][f"{popType}_pop_cubes"] < 1:
            return False
        return self.add_pop_specific("disc", popType, 0, position, playerID)
    

    def lookAtAllTheTiles(self, color):
        self.updateSaveFile()
        tiles = ["301", "302", "303", "304", "305", "306", "307", "308", "309", "310", "311", "312", "313",
                              "314", "315", "316", "317", "318", "381", "382", "398", "397", "399", "396", "394", "393",
                              "201","202","203","204","205","206","207","208","209","210","211","214","281","101","102",
                              "103","104","105","106","107","108","109","110"]
        ships = [color+"-int", color+"-int",color+"-int",color+"-int",color+"-int", color+"-int",color+"-int",color+"-int",
                 color+"-cru",color+"-cru",color+"-cru",color+"-cru", color+"-sb",
                  color+"-sb",color+"-sb",color+"-sb", color+"-drd",color+"-drd",color+"-orb",color+"-mon"]
        tileCount = 101
        for tile in tiles:
            self.add_tile(str(tileCount), 0, tile)
            self.add_units_illegal(ships,str(tileCount))
            if tileCount == 106:
                tileCount = 201
            elif tileCount == 212:
                tileCount = 301
            elif tileCount == 318:
                tileCount = 401
            elif tileCount == 424:
                tileCount = 501
            elif tileCount == 530:
                tileCount = 601
            else:
                tileCount = tileCount + 1

    def refresh_colony_ships(self, playerID, count):
        # "base_colony_ships"
        player = self.gamestate["players"][playerID]
        minNum = min(player["colony_ships"] + count, player["base_colony_ships"])
        count -= minNum - player["colony_ships"]
        player["colony_ships"] = minNum
        if count > 0 and "harvest_colony_ships" in player:
            player["harvest_colony_ships"] = min(player["harvest_colony_ships"] + count,
                                                 player["base_harvest_colony_ships"])
        self.update()
        return minNum

    def add_pop(self, pop_list, position, playerID):
        neutralPop = 0
        orbitalPop = 0
        for i in pop_list:
            length = 0
            if i in self.gamestate["board"][position]:
                length = len(self.gamestate["board"][position][i])
            if "orbital" not in i:
                if self.gamestate["board"][position][i][0] + 1 <= length:
                    self.gamestate["board"][position][i][0] += 1
            else:
                self.gamestate["board"][position][i] = [1]
                length = len(self.gamestate["board"][position][i])

            if self.gamestate["board"][position][i][0] <= length:
                if all(["neutral" not in i,
                        "orbital" not in i,
                        self.gamestate["players"][playerID][i.replace("adv", "") + "_cubes"] > 1]):
                    self.gamestate["players"][playerID][i.replace("adv", "") + "_cubes"] -= 1
                else:
                    if "neutral" not in i:
                        orbitalPop += 1
                    else:
                        neutralPop += 1
        self.update()
        return neutralPop, orbitalPop

    def remove_pop(self, pop_list, position, playerID, graveYard: bool):
        neutralPop = 0
        orbitalPop = 0
        for i in pop_list:
            found = False
            if position != "dummy":
                for val, num in enumerate(self.gamestate["board"][position][i]):
                    if num > 0:
                        self.gamestate["board"][position][i][val] = num - 1
                        found = True
                        if i == "orbital_pop":
                            self.pruneEntryOrder(position)
                        harvested = self.gamestate["board"][position].get("harvestTypes", {}).pop(
                            f"{i[:-4]}{val + 1}", None)
                        if harvested:
                            i = f"{harvested}_pop"
                        break
            else:
                found = True
            if found:
                if (i == "orbital_pop"
                        and FactionData.orbital_cube_types(self.gamestate["players"][playerID]) == ["money"]):
                    i = "money_pop"
                if not graveYard:
                    if "neutral" not in i and "orbital" not in i and "disc" not in i:
                        track = i.replace("adv", "") + "_cubes"
                        if self.gamestate["players"][playerID][track] < 13:
                            self.gamestate["players"][playerID][track] += 1
                        else:
                            neutralPop += 1  # its track is full, so the owner picks another track
                    else:
                        player = self.gamestate["players"][playerID]
                        if ("neutral" not in i and "disc" not in i
                                and min(player["money_pop_cubes"], player["science_pop_cubes"]) < 13):
                            orbitalPop += 1
                        else:
                            neutralPop += 1
                else:
                    if "graveYard" not in self.gamestate["players"][playerID]:
                        self.gamestate["players"][playerID]["graveYard"] = []
                    self.gamestate["players"][playerID]["graveYard"].append(i.replace("adv", ""))
        self.update()
        return neutralPop, orbitalPop

    def is_population_gone(self, pos):
        return not any(key.endswith("_pop") and cubes and any(cubes)
                       for key, cubes in self.gamestate["board"][pos].items())

    def move_unit(self, ship, origin, destination):
        """Move a ship with its damage, choosing the healthiest copy of its type."""
        with self.batch_save():
            target = min(self.damage_targets(origin, ship), key=lambda unit: self.ship_damage(origin, unit))
            damage = self.ship_damage(origin, target)
            self.remove_units([target], origin)
            self.add_units([ship], destination)
            moved = self.damage_targets(destination, ship)[-1]
            if damage:
                self.add_damage(moved, destination, damage)
        return moved

    def remove_units(self, unit_list, position):
        color = unit_list[0].split("-")[0]
        player = self.get_player_from_color(color)
        tile = self.gamestate["board"][position]
        for target in unit_list:
            i, _, slot = target.partition(":")
            if i in tile["player_ships"] or i + "adv" in tile["player_ships"]:
                tracker = tile.get("damage_tracker", {})
                ship = i.removesuffix("adv")
                slots = ship_damage_slots(tile, ship)
                if len(slots) > 1 or ship in tracker or ship + "adv" in tracker:
                    index = int(slot) if slot else slots.index(self.ship_damage(position, ship))
                    slots[index] = None
                    tracker.pop(ship + "adv", None)
                    if any(damage is not None for damage in slots):
                        tile.setdefault("damage_tracker", {})[ship] = slots
                    else:
                        tracker.pop(ship, None)
            if i in self.gamestate["board"][position]["player_ships"]:
                if "int" in i:
                    self.gamestate["players"][player]["ship_stock"][0] += 1
                if "cru" in i:
                    self.gamestate["players"][player]["ship_stock"][1] += 1
                if "drd" in i:
                    self.gamestate["players"][player]["ship_stock"][2] += 1
                if "sb" in i:
                    self.gamestate["players"][player]["ship_stock"][3] += 1
                    Harvester.clear(self, position, color)
                self.gamestate["board"][position]["player_ships"].remove(i)
            else:
                if i + "adv" in self.gamestate["board"][position]["player_ships"]:
                    self.gamestate["board"][position]["player_ships"].remove(i + "adv")
        self.pruneEntryOrder(position)
        self.update()

    async def upkeep(self, interaction: discord.Interaction):
        from Buttons.Influence import InfluenceButtons

        for player in self.gamestate["players"]:
            p1 = PlayerHelper(player, self.get_player(player))
            neutrals, orbitals = p1.upkeep()
            harvested = Harvester.produce(self, p1.stats)
            if harvested:
                await interaction.channel.send(f"{p1.stats['player_name']}'s Harvesters produced "
                                               f"{', '.join(harvested)}.")
            for cube in range(orbitals):
                view = View()
                planetTypes = ["money", "science"]
                for planetT in planetTypes:
                    if p1.stats[f"{planetT}_pop_cubes"] < 13:
                        view.add_item(Button(label=planetT.capitalize(), style=discord.ButtonStyle.blurple,
                                             custom_id=f"FCID{p1.stats['color']}_addCubeToTrack_"+planetT))
                await interaction.channel.send(f"{p1.stats['player_name']} An orbital cube was found in your graveyard,"
                                               " please tell the bot what track you want it to go on", view=view)
            for cube in range(neutrals):
                view = View()
                planetTypes = ["money", "science", "material"]
                for planetT in planetTypes:
                    if p1.stats[f"{planetT}_pop_cubes"] < 13:
                        view.add_item(Button(label=planetT.capitalize(),
                                             style=discord.ButtonStyle.blurple,
                                             custom_id=f"FCID{p1.stats['color']}_addCubeToTrack_{planetT}"))
                await interaction.channel.send(f"{p1.stats['player_name']},"
                                               " a neutral cube was found in your graveyard,"
                                               " please tell the bot which track you want it to go on.",
                                               view=view)

        tech_draws = self.gamestate["player_count"] + 3
        tech_draws = min(tech_draws,11)
        newTechs = []
        while tech_draws > 0 and len(self.gamestate["tech_deck"]) > 0:
            random.shuffle(self.gamestate["tech_deck"])
            picked_tech = self.gamestate["tech_deck"].pop(0)
            if picked_tech == "clo":
                picked_tech = "cld"
            self.gamestate["available_techs"].append(picked_tech)
            newTechs.append(picked_tech)
            with open("data/techs.json", "r") as f:
                tech_data = json.load(f)
            if tech_data[picked_tech]["track"] == "any":
                pass
            else:
                tech_draws -= 1
        drawing = DrawHelper(self.gamestate)
        await interaction.channel.send(f"Tech drawn at the end of the round",
                                           file=await asyncio.to_thread(drawing.show_select_techs,"New Techs",newTechs))
        if "turnsInPassingOrder" in self.gamestate and "pass_order" in self.gamestate:
            if self.gamestate["turnsInPassingOrder"]:
                self.setTurnOrder(self.gamestate["pass_order"])
            self.gamestate["pass_order"] = []

        rnd = 1
        if "roundNum" in self.gamestate:
            rnd = self.gamestate["roundNum"]
        if "upkeepSupernovaCheck" + str(rnd) not in self.gamestate:
            self.initilizeKey(f"upkeepSupernovaCheck{rnd}")
            tiles = self.gamestate["board"].copy()
            for position in tiles:
                if self.gamestate["board"][position].get("type") == "supernova":
                    msg = f"Rolled the following dice for the supernova in position {position}: "
                    total = 0
                    for x in range(2):
                        random_number = random.randint(1, 6)
                        if random_number != 1 and random_number != 6:
                            total += random_number
                        num = str(random_number).replace("1", "Miss").replace("6", ":boom:")
                        msg += str(num) + " "
                    if self.gamestate["board"][position]["owner"] != 0:
                        playerObj = self.getPlayerObjectFromColor(self.gamestate["board"][position]["owner"])
                        maxTech = max(FactionData.tech_count(playerObj, tray) for tray in ("grid", "military", "nano"))
                        total += maxTech
                    msg += (f"\nThe sum of that and the owners highest tech track ({str(total)})"
                            f" was compared against the round ({rnd}) and found to be ")
                    if total < rnd:
                        msg += "lesser, so the supernova exploded."
                        if self.gamestate["board"][position]["owner"] != 0:
                            await InfluenceButtons.removeInfluenceFinish(self, interaction,
                                                                         f"removeInfluenceFinish_{position}_normal",
                                                                         False)
                        units = self.gamestate["board"][position]["player_ships"][:]
                        for unit in units:
                            self.destroy_ship(unit, position, "supernova")
                        from Buttons.Hive import HiveButtons
                        await HiveButtons.offerLocks(self, interaction.channel)
                        del self.gamestate["board"][position]
                        self.add_tile(position, 0, "supernovaExploded")
                    else:
                        msg += " equal to or greater, and so the supernova is safe, for now."
                    await interaction.channel.send(msg)
        if "roundNum" in self.gamestate:
            self.gamestate["roundNum"] += 1
        else:
            self.gamestate["roundNum"] = 2
        self.initilizeKey("tilesToResolve")
        self.initilizeKey("queuedQuestions")
        self.initilizeKey("queuedDraws")
        self.cleanAllTheTiles()
        self.update()

    def getPlayerEmoji(self, player):
        shortFaction = FactionData.artwork_name(player["name"])
        emoji = Emoji.getEmojiByName(Emoji.token_name(shortFaction))
        return emoji

    def createRoundNum(self):
        if "roundNum" not in self.gamestate:
            self.gamestate["roundNum"] = 1
            self.update()

    def player_setup(self, player_id, faction, color, interaction: discord.Interaction):
        if self.gamestate["setup_finished"] == 1:
            return ("The game has already been setup!")

        with open("data/factions.json", "r") as f:
            faction_data = json.load(f)

        self.gamestate["players"][str(player_id)].update({"color": color})
        self.gamestate["players"][str(player_id)].update(faction_data[faction])
        player = self.gamestate["players"][str(player_id)]
        community_parts = self.gamestate.get("community_parts", False)
        starting_techs = []
        for track in ("military_tech", "grid_tech", "nano_tech"):
            player[track] = [FactionData.starting_tech(tech, community_parts) for tech in player.get(track, [])]
            starting_techs += player[track]
        # Starting techs are copied in, not researched, so apply their activation bonus here.
        with open("data/techs.json", "r") as f:
            tech_data = json.load(f)
        for tech in starting_techs:
            details = tech_data.get(tech, {})
            if details.get("activ1"):
                player[f"{details['activ1']}_apt"] += 1
                if details["activ1"] == "upgrade":
                    player[f"{details['activ1']}_apt"] += 1
        self.gamestate["players"][str(player_id)].update({"passed": False})
        self.gamestate["players"][str(player_id)].update({"perma_passed": False})
        name = self.gamestate["players"][str(player_id)]["player_name"]
        shortFaction = FactionData.artwork_name(self.gamestate["players"][str(player_id)]["name"])
        emoji = Emoji.getEmojiByName(Emoji.token_name(shortFaction))
        self.gamestate["players"][str(player_id)]["player_name"] = f"{name} {emoji}"
        if self.gamestate.get("communityMode",False):
             role = discord.utils.get(interaction.guild.roles, name=self.gamestate["players"][str(player_id)]["color"])
             if role != None:
                self.gamestate["players"][str(player_id)]["player_name"] = f"{role.mention} {emoji}"
        self.update()
        # return(f"{name} is now setup!")

    def setup_finished(self):

        for i in self.gamestate["players"]:
            if len(self.gamestate["players"][i]) < 3:
                return f"{self.gamestate['players'][i]['player_name']} still needs to be setup!"
            else:
                p1 = PlayerHelper(i, self.get_player(i))
                home = self.get_system_coord(p1.stats["home_planet"])
                for ship in FactionData.of(p1.stats).get("starting_ships", ["int"]):
                    self.gamestate["board"][home]["player_ships"].append(f"{p1.stats['color']}-{ship}")
                self.noteUnitEntry(p1.stats["color"], home)
                if FactionData.has(p1.stats, "money_is_power"):
                    tile = self.gamestate["board"][home]
                    if tile.get("moneyadv_pop") == [0] and p1.stats["money_pop_cubes"] > 0:
                        tile["moneyadv_pop"] = [1]
                        p1.stats["money_pop_cubes"] -= 1
                        self.update_player(p1)
                DeepSpace.draw_reserve(self, p1.stats)

                if FactionData.has(p1.stats, "setup_reputation_tiles"):
                    random.shuffle(self.gamestate["reputation_tiles"])
                    p1.stats["reputation_track"][0] = self.gamestate["reputation_tiles"].pop(0)
                    p1.stats["reputation_track"][1] = self.gamestate["reputation_tiles"].pop(0)
                    self.update_player(p1)

        self.gamestate["setup_finished"] = 1
        self.update()

    def setup_techs_and_outer_rim(self, count: int, galactic_events, hyperlane):
        self.gamestate["player_count"] = count
        draw_count = {2: [5, 12], 3: [8, 14], 4: [14, 16], 5: [16, 18], 6: [18, 20], 7: [22, 22], 8: [24, 24], 9: [24, 26]}

        third_sector_tiles = ["301", "302", "303", "304", "305", "306", "307", "308", "309", "310", "311", "312", "313",
                              "314", "315", "316", "317", "318", "381", "382", "398", "397", "399", "396", "395",
                              "394", "393"]
        if not galactic_events and count < 7:
            third_sector_tiles = ["301", "302", "303", "304", "305", "306", "307", "308", "309", "310",
                                  "311", "312", "313", "314", "315", "316", "317", "318", "381", "382"]
        else:
            ranNum = random.randint(1, 2)
            if ranNum == 1:
                third_sector_tiles.remove("396")
            else:
                third_sector_tiles.remove("399")
            # Nebula Sectors (295 ring 2, 395 ring 3) ship with the galactic events tile pool
            self.gamestate["tile_deck_200"].append("295")
        sector_draws = draw_count[self.gamestate["player_count"]][0]
        tech_draws = draw_count[self.gamestate["player_count"]][1]

        with open("data/techs.json", "r") as f:
            tech_data = json.load(f)

        expanded_galaxy = count > 6
        rift_cannon = self.gamestate.get("rift_cannon", True)
        community_parts = self.gamestate.get("community_parts", False)
        excluded_techs = set()
        if not rift_cannon:
            excluded_techs.add("rican")
        if community_parts:
            excluded_techs.update(FactionData.COMMUNITY_TECH_SWAP)
        else:
            excluded_techs.update(FactionData.COMMUNITY_TECH_SWAP.values())

        for tech_id, tech_info in tech_data.items():
            if tech_id in excluded_techs:
                continue
            if expanded_galaxy and "num_expanded_galaxy" in tech_info:
                tile_count = tech_info["num_expanded_galaxy"]
            else:
                tile_count = tech_info["num"]
            for _ in range(tile_count):
                self.gamestate["tech_deck"].append(tech_id)

        while sector_draws > 0:
            random.shuffle(third_sector_tiles)
            self.gamestate["tile_deck_300"].append(third_sector_tiles.pop(0))
            sector_draws -= 1
        # the S3 sectors the game did not deal into the deck: extra ones a faction can use
        self.gamestate["sector3_spare"] = third_sector_tiles

        while tech_draws > 0:
            random.shuffle(self.gamestate["tech_deck"])
            picked_tech = self.gamestate["tech_deck"].pop(0)
            if picked_tech == "clo":
                picked_tech = "cld"
            self.gamestate["available_techs"].append(picked_tech)

            if tech_data[picked_tech]["track"] == "any":
                pass
            else:
                tech_draws -= 1

        if expanded_galaxy:
            self.gamestate["reputation_tiles"].extend([4, 4, 3, 3, 3, 2, 2, 1, 1])

        minorDraws = 4
        minor_species = ["Cruiser Discount", "Dreadnought Discount", "Monolith Discount", "Orbital Discount",
                         "Tech Discount", "Population Cube",
                         "Three Points", "Point Per Ambassador", "Point Per Reputation Tile"]
        self.gamestate["minor_species"] = []
        if hyperlane:
            self.gamestate["5playerhyperlane"] = True
        else:
            self.gamestate["5playerhyperlane"] = False
        while minorDraws > 0:
            random.shuffle(minor_species)
            self.gamestate["minor_species"].append(minor_species.pop())
            minorDraws -= 1
        self.update()

    def setTurnsInPassingOrder(self, status: bool):
        self.gamestate["turnsInPassingOrder"] = status

    def playerResearchTech(self, playerid, tech, techType):
        self.gamestate["available_techs"].remove(tech)
        player = self.gamestate["players"][playerid]
        if FactionData.has(player, "mind"):
            # a shared line shows the tiles in the order they were bought, not in tray order
            player["tech_line"] = FactionData.tech_line(player) + [tech]
        player[f"{techType}_tech"].append(tech)
        with open("data/techs.json", "r") as f:
            tech_data = json.load(f)
        tech_details = tech_data.get(tech)
        self.gamestate["players"][playerid]["influence_discs"] += tech_details["infdisc"]
        if tech_details["activ1"] != 0:
            self.gamestate["players"][playerid][f"{tech_details['activ1']}_apt"] += 1
            if tech_details["activ1"] == "upgrade":
                self.gamestate["players"][playerid][f"{tech_details['activ1']}_apt"] += 1
        self.update()

    def playerReturnTech(self, playerid, tech, techType):
        self.gamestate["available_techs"].append(tech)
        player = self.gamestate["players"][playerid]
        player[f"{techType}_tech"].remove(tech)
        if FactionData.has(player, "mind"):
            player["tech_line"] = [owned for owned in FactionData.tech_line(player) if owned != tech]
        with open("data/techs.json", "r") as f:
            tech_data = json.load(f)
        tech_details = tech_data.get(tech)
        self.gamestate["players"][playerid]["influence_discs"] -= tech_details["infdisc"]
        if tech_details["activ1"] != 0:
            self.gamestate["players"][playerid][f"{tech_details['activ1']}_apt"] -= 1
            if tech_details["activ1"] == "upgrade":
                self.gamestate["players"][playerid][f"{tech_details['activ1']}_apt"] -= 1
        self.update()


    def playerRemoveAncientMight(self, playerid):
        self.gamestate["players"][playerid]["discoveryTileBonusPointTiles"] = []
        self.update()

    @contextmanager
    def batch_save(self):
        """Persist completed mutations even when resolution raises an exception."""
        self.save_batch_depth += 1
        try:
            yield
        finally:
            self.save_batch_depth -= 1
            if self.save_batch_depth == 0 and self.has_pending_save:
                self.update()

    def update(self):
        if self.save_batch_depth:
            self.has_pending_save = True
            return
        path = f"{config.gamestate_path}/{self.game_id}.json"
        temporary_path = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", dir=config.gamestate_path,
                                             delete=False) as save_file:
                temporary_path = save_file.name
                json.dump(self.gamestate, save_file)
            os.replace(temporary_path, path)
            self.has_pending_save = False
        finally:
            if temporary_path is not None and os.path.exists(temporary_path):
                os.unlink(temporary_path)

    def getNumberOfSaveFiles(self):
        saveFile = self.get_saveFile()
        newSaveNum = saveFile["newestSaveNum"]
        oldSaveNum = saveFile["oldestSaveNum"]
        return newSaveNum - oldSaveNum + 1

    def backUpToLastSaveFile(self):
        phase = self.gamestate.get("pre_game")
        if phase is not None and not phase.get("started"):
            return False
        saveFile = self.get_saveFile()
        newSaveNum = str(saveFile["newestSaveNum"])
        if newSaveNum in saveFile:
            newestSave = saveFile[newSaveNum]
            saved_phase = newestSave.get("pre_game", {})
            if (phase is not None or saved_phase) and not saved_phase.get("started"):
                return False
            self.gamestate = newestSave
            saveFile["newestSaveNum"] -= 1
            self.update()
            del saveFile[newSaveNum]
            with open(f"{config.gamestate_path}/{self.game_id}_saveFile.json", "w") as f:
                json.dump(saveFile, f)
            return True
        else:
            return False

    def updateSaveFile(self):
        saveFile = self.get_saveFile()
        with open(f"{config.gamestate_path}/{self.game_id}_saveFile.json", "w") as f:
            if saveFile["newestSaveNum"] > saveFile["oldestSaveNum"] + 3:
                if str(saveFile["oldestSaveNum"]) in saveFile:
                    del saveFile[str(saveFile["oldestSaveNum"])]
                saveFile["oldestSaveNum"] += 1

            saveFile[str(saveFile["newestSaveNum"] + 1)] = self.gamestate
            saveFile["newestSaveNum"] += 1
            json.dump(saveFile, f)

    def get_player(self, player_id, interaction=None):
        # checked before seat lookup so a seated tester still plays as the active player
        if (interaction is not None and config.dev_mode and config.is_tester(player_id)
                and self.gamestate.get("activePlayerColor")):
            return self.getPlayerObjectFromColor(self.gamestate["activePlayerColor"][0])
        if str(player_id) not in self.gamestate["players"]:
            if interaction is not None:
                member = interaction.guild.get_member(player_id) 
                roles = member.roles
                role_names = [role.name for role in roles if role.name != "@everyone"]
                colors = ["blue", "red", "green", "yellow", "purple", "white", "pink", "brown", "teal"]
                for role_name in role_names:
                    for color in colors:
                        if color in role_name.lower():
                            return self.getPlayerObjectFromColor(color)
            return None
        return self.gamestate["players"][str(player_id)]

    def get_player_from_color(self, color):
        for i in self.gamestate["players"]:
            if self.gamestate["players"][i]["color"] == color:
                return i
        return color

    def getPlayerObjectFromColor(self, color):
        for i in self.gamestate["players"]:
            if self.gamestate["players"][i]["color"] == color:
                return self.gamestate["players"][i]

    # def fillInDiscTiles(self):
    #     listOfDisc = []
    #     with open("data/discoverytiles.json") as f:
    #         discTile_data = json.load(f)
    #     for tile in discTile_data:
    #         for x in range(discTile_data[tile]["num"]):
    #             listOfDisc.append(tile)
    #     random.shuffle(listOfDisc)
    #     self.gamestate["discTiles"]= listOfDisc
    #     self.update()

    def ambassadorsGiven(self, player):
        """Ambassador tiles this player has placed on other players' boards; there are three."""
        color = player["color"]
        return sum(1 for other in self.gamestate["players"].values()
                   for tile in other["reputation_track"]
                   if isinstance(tile, str) and "-" in tile and "minor" not in tile
                   and tile.split("-")[2] == color)

    def canFormMoreRelations(self, player):
        """A relation needs a free slot on the board and one of the player's three ambassador tiles."""
        return (PlayerHelper.has_reputation_slot_for_relation(player)
                and self.ambassadorsGiven(player) < 3)

    def _relation_slot(self, pID):
        """Clear a slot for an ambassador. Reputation tiles in mixed slots first move to free
        reputation-only slots (the rules allow rearranging); only a full track returns its
        lowest tile to the bag. The slot is left as "amb" or "mixed"."""
        player = self.gamestate["players"][pID]
        track = player["reputation_track"]
        bonuses = player.get("reputationBonuses", {})
        for x, tile in enumerate(track):
            spare = track.index("rep") if "rep" in track else None
            if spare is None:
                break
            if isinstance(tile, int) and not PlayerHelper.is_reputation_only_slot(player, x):
                track[spare], track[x] = tile, "mixed"
                # Kurita: a battle marker travels with its tile
                if str(x) in bonuses:
                    bonuses[str(spare)] = bonuses.pop(str(x))
        free = next((x for x, tile in enumerate(track) if tile in ("amb", "mixed")), None)
        if free is not None:
            return free
        # Full track: return the lowest tile anywhere, refilling its slot from a mixed slot if needed
        def worth(x):
            return track[x] + bonuses.get(str(x), 0)
        tiles = [x for x, tile in enumerate(track) if isinstance(tile, int)]
        lowest = min(tiles, key=worth)
        loc = min((x for x in tiles if not PlayerHelper.is_reputation_only_slot(player, x)), key=worth)
        self.gamestate["reputation_tiles"].append(track[lowest])
        bonuses.pop(str(lowest), None)
        if lowest != loc:
            track[lowest] = track[loc]
            if str(loc) in bonuses:
                bonuses[str(lowest)] = bonuses.pop(str(loc))
        track[loc] = "mixed"
        return loc

    def formRelationsBetween(self, player1, player2):
        if not all(self.canFormMoreRelations(player) for player in (player1, player2)):
            return False
        pID = self.get_player_from_color(player1['color'])
        pID2 = self.get_player_from_color(player2['color'])
        loc = self._relation_slot(pID)
        track = self.gamestate["players"][pID]["reputation_track"]
        track[loc] += f"-{FactionData.artwork_name(player2['name'])}-{player2['color']}"

        loc = self._relation_slot(pID2)
        track = self.gamestate["players"][pID2]["reputation_track"]
        track[loc] += f"-{FactionData.artwork_name(player1['name'])}-{player1['color']}"

        self.update()
        return True

    def formMinorSpeciesRelations(self, player, minor_species_name: str):
        if not PlayerHelper.has_reputation_slot_for_relation(player):
            return False
        pID = self.get_player_from_color(player['color'])
        loc = self._relation_slot(pID)
        self.gamestate["players"][pID]["reputation_track"][loc] += f"-minor-{minor_species_name}"
        if ("Discount" in minor_species_name and "Tech" not in minor_species_name
                and FactionData.of(player).get("minor_species_build_discounts", True)):
            discountedUnit = minor_species_name.replace(" Discount", "").replace("Dreadnought", "dread").lower()
            discount = 1
            if "dread" in discountedUnit or "monolith" in discountedUnit:
                discount = 2
            self.gamestate["players"][pID][f"cost_{discountedUnit}"] -= discount
        self.gamestate["minor_species"].remove(minor_species_name)

        self.update()
        return True

    def returnReputation(self, val: int, player):
        loc = 0
        pID = self.get_player_from_color(player["color"])
        for x, tile in enumerate(player["reputation_track"]):
            if isinstance(tile, int) and tile == val:
                loc = x
                lowest = tile
                self.gamestate["players"][pID]["reputation_track"][loc] = (
                    "rep" if PlayerHelper.is_reputation_only_slot(player, loc) else "mixed")
                # Kurita: the battle marker leaves with its tile
                self.gamestate["players"][pID].get("reputationBonuses", {}).pop(str(loc), None)
                self.gamestate["reputation_tiles"].append(lowest)
                self.update()
                return

    def breakRelationsBetween(self, player1, player2):
        pID = self.get_player_from_color(player1['color'])
        pID2 = self.get_player_from_color(player2['color'])
        for x, tile in enumerate(player1["reputation_track"]):
            if isinstance(tile, str) and player2["color"] in tile:
                self.gamestate["players"][pID]["reputation_track"][x] = tile.split("-")[0]
                if tile.split("-")[0] == "amb":
                    for x2, tile2 in enumerate(self.gamestate["players"][pID]["reputation_track"]):
                        if isinstance(tile2, str) and "mixed-" in tile2:
                            self.gamestate["players"][pID]["reputation_track"][x] = self.gamestate["players"][pID]["reputation_track"][x2].replace("mixed-","amb-")
                            self.gamestate["players"][pID]["reputation_track"][x2] = "mixed"
                            break
                break
        for x, tile in enumerate(player2["reputation_track"]):
            if isinstance(tile, str) and player1["color"] in tile:
                self.gamestate["players"][pID2]["reputation_track"][x] = tile.split("-")[0]
                if tile.split("-")[0] == "amb":
                    for x2, tile2 in enumerate(self.gamestate["players"][pID2]["reputation_track"]):
                        if isinstance(tile2, str) and "mixed-" in tile2:
                            self.gamestate["players"][pID2]["reputation_track"][x] = self.gamestate["players"][pID2]["reputation_track"][x2].replace("mixed-","amb-")
                            self.gamestate["players"][pID2]["reputation_track"][x2] = "mixed"
                            break
                break
        self.update()

    def breakMinorSpecies(self, player1):
        pID = self.get_player_from_color(player1['color'])
        for x, tile in enumerate(player1["reputation_track"]):
            if isinstance(tile, str) and "minor" in tile:
                minorName = tile.split("-")[2]
                self.gamestate["minor_species"].append(minorName)
                if ("Discount" in minorName and "Tech" not in minorName
                        and FactionData.of(player1).get("minor_species_build_discounts", True)):
                    discountedUnit = minorName.replace(" Discount", "").replace("Dreadnought", "dread").lower()
                    discount = 1
                    if "dread" in discountedUnit or "monolith" in discountedUnit:
                        discount = 2
                    self.gamestate["players"][pID][f"cost_{discountedUnit}"] += discount
                self.gamestate["players"][pID]["reputation_track"][x] = tile.split("-")[0]
                break
        self.update()

    def getAllianceMembers(self, tile: str):
        """Colours of the players still in this alliance; betrayers have left."""
        return [p["color"] for p in self.gamestate["players"].values()
                if p.get("alliances", {}).get(tile) is False]

    def areAllied(self, colorA, colorB):
        """Two players are allied when they share a tile that neither has betrayed."""
        if colorA == colorB:
            return False
        playerA = self.getPlayerObjectFromColor(colorA)
        playerB = self.getPlayerObjectFromColor(colorB)
        if playerA is None or playerB is None:
            return False
        return areAlliedByPlayer(playerA, playerB)

    def isFormerAlly(self, colorA, colorB):
        """True when colorA betrayed a tile colorB still holds faceup."""
        playerA = self.getPlayerObjectFromColor(colorA)
        playerB = self.getPlayerObjectFromColor(colorB)
        if playerA is None or playerB is None:
            return False
        shared = set(playerA.get("alliances", {})).intersection(playerB.get("alliances", {}))
        return any(playerA["alliances"][tile] and not playerB["alliances"][tile] for tile in shared)

    def getAlliedColors(self, player):
        """Colours of everyone currently allied with this player."""
        return [p["color"] for p in self.gamestate["players"].values()
                if self.areAllied(player["color"], p["color"])]

    def isInAlliance(self, player):
        """True while the player still holds at least one faceup tile."""
        return any(betrayed is False for betrayed in player.get("alliances", {}).values())

    def getMaxAllianceSize(self):
        return 2 if self.gamestate["player_count"] < 6 else 3

    def getUnfoundedAllianceTiles(self):
        """Tile types nobody has founded an alliance on yet."""
        return [tile for tile in ALLIANCE_TILES if not self.getAllianceMembers(tile)]

    def getJoinableAllianceTiles(self, player):
        """Types this player could still take a tile of: not already held (faceup or
        betrayed, which bars rejoining) and not already at the player-count limit."""
        joinable = []
        for tile in ALLIANCE_TILES:
            if tile in player.get("alliances", {}):
                continue
            if len(self.getAllianceMembers(tile)) < self.getMaxAllianceSize():
                joinable.append(tile)
        return joinable

    def formAlliance(self, tile: str, colors):
        """Place a matching faceup tile next to each eligible player's board."""
        if tile not in ALLIANCE_TILES:
            raise ValueError(f"Unknown alliance tile: {tile}")
        if not colors or len(colors) != len(set(colors)):
            raise ValueError("An alliance needs unique player colors")

        players = {player["color"]: player for player in self.gamestate["players"].values()}
        members = set(self.getAllianceMembers(tile))
        for color in colors:
            player = players.get(color)
            if player is None:
                raise ValueError(f"Unknown alliance member: {color}")
            held_tiles = player.get("alliances", {})
            if tile in held_tiles and held_tiles[tile] is True:
                raise ValueError("A betrayer cannot rejoin the same alliance")
            if any(betrayed is False and existing_tile != tile
                   for existing_tile, betrayed in held_tiles.items()):
                raise ValueError("A player cannot belong to more than one alliance")

        if len(members.union(colors)) > self.getMaxAllianceSize():
            raise ValueError("The alliance has reached its maximum size")

        for color in colors:
            players[color].setdefault("alliances", {})[tile] = False
        self.update()

    def betrayAlliance(self, tile: str, color):
        """Flip this player's tile to its Betrayer side. The tile stays, so the
        player can never rejoin this alliance but may join a different one."""
        playerID = self.get_player_from_color(color)
        self.gamestate["players"][playerID].setdefault("alliances", {})[tile] = True
        self.update()

    def drawAllianceTile(self, colors):
        """Found a new alliance on a randomly drawn unfounded tile type."""
        players = {player["color"]: player for player in self.gamestate["players"].values()}
        if not colors or len(colors) != len(set(colors)) or any(color not in players for color in colors):
            raise ValueError("Every alliance member must be a unique player in this game")
        unfounded = [tile for tile in self.getUnfoundedAllianceTiles()
                     if all(tile not in players[color].get("alliances", {}) for color in colors)]
        if not unfounded:
            return None
        tile = random.choice(unfounded)
        self.formAlliance(tile, colors)
        return tile

    def addDiscTile(self, tile: str):
        self.gamestate["board"][tile]["disctile"] = 1
        self.update()

    def replenishDiscTiles(self):
        """Shuffle the discarded discovery tiles back in once the deck runs out."""
        if not self.gamestate["discTiles"] and self.gamestate.get("discTilesDiscard"):
            self.gamestate["discTiles"] = self.gamestate["discTilesDiscard"]
            self.gamestate["discTilesDiscard"] = []
            random.shuffle(self.gamestate["discTiles"])
            self.update()

    def discardDiscTile(self, disc: str):
        self.gamestate.setdefault("discTilesDiscard", []).append(disc)
        self.update()

    def getNextDiscTile(self, tile: str):
        self.replenishDiscTiles()
        nextTile = self.gamestate["discTiles"].pop()
        self.gamestate["board"][tile]["disctile"] = 0
        self.update()
        return nextTile

    def setTurnOrder(self, order):
        self.gamestate["turn_order"] = order
        self.update()

    def addToPassOrder(self, player_name):
        if "pass_order" not in self.gamestate:
            self.gamestate["pass_order"] = []
        if player_name not in self.gamestate["pass_order"]:
            self.gamestate["pass_order"].append(player_name)
        self.update()

    def useMagDisc(self, playerID):
        self.gamestate["players"][playerID]["magDiscTileUsed"] = True
        self.update()

    def update_player(self, *args):
        for ar in args:
            playerID = ar.player_id
            if playerID not in self.gamestate["players"]:
                playerID = self.get_player_from_color(ar.stats.get("color"))
            seat = self.gamestate["players"].get(playerID)
            if seat is None or seat.get("color") != ar.stats.get("color"):
                # A dev-mode tester drives the active player's buttons, so the stats
                # being saved need not belong to the seat holding this id. Never copy
                # one faction's stats into another faction's seat.
                print(f"update_player: ignoring {ar.stats.get('color')} stats for seat {ar.player_id}")
                continue
            self.gamestate["players"][playerID] = ar.stats
        self.update()

    def change_player(self, player_id, new_player_id, new_username, new_player_name):
        stats = self.gamestate["players"][player_id]
        del self.gamestate["players"][player_id]
        self.gamestate["players"][new_player_id] = stats
        self.gamestate["players"][new_player_id]["player_name"] = new_player_name
        self.gamestate["players"][new_player_id]["username"] = new_username
        self.update()

    def update_pulsar_action(self, tile, action):
        self.gamestate["board"][tile]["currentAction"] = action
        self.update()

    def get_system_coord(self, sector):
        for i in (self.gamestate["board"]):
            if self.gamestate["board"][i]["sector"] == sector:
                return i
        return False

    def get_owned_tiles(self, player):
        tile_map = self.gamestate["board"]
        color = player["color"]
        tiles = []
        for tile in tile_map:
            if tile_map[tile].get("owner") == color:
                tiles.append(tile)
        return tiles

    async def showGame(self,  thread, message):
        drawing = DrawHelper(self.gamestate)
        map_result = await asyncio.to_thread(drawing.show_game)
        view = View()
        view.add_item(Button(label="Show Game", style=discord.ButtonStyle.blurple, custom_id="showGame"))
        view.add_item(Button(label="Show Reputation", style=discord.ButtonStyle.gray, custom_id="showReputation"))
        message = await thread.send(message, file=map_result, view=view)

        image_url = message.attachments[0].url
        button = discord.ui.Button(label="View Full Image", url=image_url)
        view = discord.ui.View()
        view.add_item(button)
        await thread.send(view=view)

    async def showUpdate(self, message: str, interaction: discord.Interaction):
        if "-" in interaction.channel.name:
            thread_name = interaction.channel.name.split("-")[0] + "-bot-map-updates"
            thread = discord.utils.get(interaction.channel.threads, name=thread_name)
            if thread is not None:
                asyncio.create_task(self.showGame(thread, message))

    def getPlayerFromHSLocation(self, location):
        if "sector" not in self.gamestate["board"].get(location, []):
            return None
        tileID = self.gamestate["board"][location]["sector"]
        return next((player for player in self.gamestate["players"]
                     if str(self.gamestate["players"][player]["home_planet"]) == tileID), None)

    def getPlayerFromPlayerName(self, player_name):
        return next((player for player in self.gamestate["players"]
                     if str(self.gamestate["players"][player]["player_name"]) == player_name), None)

    def is_everyone_passed(self):
        listHS = [201, 203, 205, 207, 209, 211]
        if self.gamestate["player_count"] > 6:
                listHS = [302,304,306,308,310,312,314,316,318]
        for number in listHS:
            nextPlayer = self.getPlayerFromHSLocation(str(number))
            if nextPlayer is not None:
                player = self.gamestate["players"][nextPlayer]
                if not player.get("eliminated", False) and not player.get("passed", False):
                    return False
        return True

    def get_next_player(self, player):
        if player["player_name"] not in self.gamestate.get("turn_order", []):
            listHS = [201, 203, 205, 207, 209, 211]
            if self.gamestate["player_count"] > 6:
                listHS = [302,304,306,308,310,312,314,316,318]
            playerHSID = player["home_planet"]
            tileLocation = int(self.getLocationFromID(playerHSID))
            index = listHS.index(tileLocation)
            if index is None:
                return None
            newList = listHS[index + 1:] + listHS[:index] + [listHS[index]]
            for number in newList:
                nextPlayer = self.getPlayerFromHSLocation(str(number))
                if all([nextPlayer is not None,
                        not self.gamestate["players"].get(nextPlayer, {}).get("perma_passed", False),
                        not self.gamestate["players"].get(nextPlayer, {}).get("eliminated", False)]):
                    return self.gamestate["players"][nextPlayer]
            return None
        else:
            listPlayers = self.gamestate["turn_order"]
            index = listPlayers.index(player["player_name"])
            newList = listPlayers[index + 1:] + listPlayers[:index] + [listPlayers[index]]
            for player_name in newList:
                nextPlayer = self.getPlayerFromPlayerName(player_name)
                if all([nextPlayer is not None,
                        not self.gamestate["players"].get(nextPlayer, {}).get("perma_passed", False),
                        not self.gamestate["players"].get(nextPlayer, {}).get("eliminated", False)]):
                    return self.gamestate["players"][nextPlayer]
            return None
        # """

        # :param player: takes in a players stats in dict form. NOT a PlayerHelper object!
        # :return:
        # """
        # player_systems = []
        # player_home = player["home_planet"]
        # for i in ["201", "203", "205", "207", "209", "211"]:
        #     if self.gamestate["board"][i].get("owner", 0) != 0:
        #         player_systems.append(i)
        # tile = self.get_system_coord(player_home)
        # index = player_systems.index(tile) + 1
        # index %= len(player_systems)
        # new_player_color = self.gamestate["board"][player_systems[index]]["owner"]
        # return self.get_player_from_color(new_player_color)
