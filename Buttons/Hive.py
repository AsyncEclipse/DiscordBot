"""The Hive's Harvest and Queen slots: unlocking after a Harvest, and locking after a Queen dies."""
import asyncio
import copy
import json

import discord
from discord.ui import View, Button

from Buttons.Population import PopulationButtons
from Buttons.Upgrade import UpgradeButtons
from helpers import FactionData, Hive
from helpers.DrawHelper import DrawHelper
from helpers.GamestateHelper import GamestateHelper

CUBE_TYPES = ("money", "science", "material")
SQUARES = ("money", "science", "material", "neutral", "moneyadv", "scienceadv", "materialadv", "neutraladv")
# A Harvest only adds population cubes and its marker: restarting must not rewind ships that moved since.
HARVEST_TILE_FIELDS = tuple(f"{square}_pop" for square in SQUARES) + ("harvestTypes", "harvested")


class HiveButtons:
    @staticmethod
    def square_label(square: str, index: str):
        adv = "Advanced " if "adv" in square else ""
        return f"{adv}{square.replace('adv', '').capitalize()} {int(index) + 1}"

    @staticmethod
    def squares(game: GamestateHelper, player, tile: str):
        """The sector's squares the Hive could populate (empty) and those already holding a cube (full)."""
        # every track counts as stocked: a Harvest may put any cube type on any square
        stocked = {**player, "money_pop_cubes": 13, "science_pop_cubes": 13, "material_pop_cubes": 13}
        empty = [square.split("_", 1)[1] for square in PopulationButtons.findEmptyPopulation(game, stocked)
                 if square.startswith(f"{tile}_") and "orbital" not in square]
        state = game.gamestate["board"][tile]
        full = [f"{square}_{index}" for square in SQUARES for index, cubes in enumerate(state.get(f"{square}_pop", []))
                if cubes > 0]
        return empty, full

    @staticmethod
    def harvest_menu(game: GamestateHelper, player, tile: str):
        view = View()
        empty, full = HiveButtons.squares(game, player, tile)
        choices = [("Place", square) for square in empty] + [("Replace", square) for square in full]
        for verb, square in (choices[:21] if Hive.harvest_ships(player) else []):  # 4 more buttons follow
            name, index = square.rsplit("_", 1)
            view.add_item(Button(label=f"{verb}: {HiveButtons.square_label(name, index)}",
                                 style=discord.ButtonStyle.blurple,
                                 custom_id=f"FCID{player['color']}_hiveSquare_{tile}_{square}"))
        if player.get("hiveUnlockPending"):
            view.add_item(Button(label="Unlock a Queen slot", style=discord.ButtonStyle.green,
                                 custom_id=f"FCID{player['color']}_hiveUnlockMenu_{tile}"))
        if player.get("hiveUpgradeAvailable"):
            view.add_item(Button(label="Queen Upgrade (free)", style=discord.ButtonStyle.green,
                                 custom_id=f"FCID{player['color']}_hiveUpgrade"))
        if player.get("hiveHarvestUndo"):
            view.add_item(Button(label="Restart Harvest", style=discord.ButtonStyle.red,
                                 custom_id=f"FCID{player['color']}_hiveRestartHarvest"))
        view.add_item(Button(label="Done Harvesting", style=discord.ButtonStyle.red,
                             custom_id=f"FCID{player['color']}_hiveHarvestDone"))
        content = (f"{player['player_name']}, Harvest in {game.get_tile_label(tile)}: place or replace cubes"
                   f" (each uses a colony ship; {player.get('harvest_colony_ships', 0)} Harvest-only and"
                   f" {player['colony_ships']} normal left), then take your free Queen upgrade.")
        return content, view

    @staticmethod
    async def startHarvest(game: GamestateHelper, player, interaction: discord.Interaction):
        if not Hive.has_queen(player):
            await interaction.followup.send("Only the Hive can Harvest.", ephemeral=True)
            return
        if player.get("hiveHarvest"):
            content, view = HiveButtons.harvest_menu(game, player, player["hiveHarvest"])
            await interaction.channel.send(content, view=view)
            return
        await HiveButtons.offerLocks(game, interaction.channel)
        sectors = Hive.harvest_sectors(game, player)
        if not sectors:
            await interaction.followup.send("Harvest requires everyone to have passed and all combat to be resolved,"
                                            " with your Queen in an unharvested sector you control.",
                                            ephemeral=True)
            return
        view = View()
        for tile in sectors:
            view.add_item(Button(label=game.get_tile_label(tile), style=discord.ButtonStyle.blurple,
                                 custom_id=f"FCID{player['color']}_hiveHarvestSector_{tile}"))
        await interaction.channel.send(f"{player['player_name']}, choose the sector your Queen Harvests.", view=view)

    @staticmethod
    async def harvestSector(game: GamestateHelper, player, interaction: discord.Interaction, buttonID: str):
        tile = buttonID.split("_")[1]
        if player.get("hiveHarvest"):
            await interaction.followup.send("You are already Harvesting; finish or restart that Harvest first.",
                                            ephemeral=True)
            return
        if tile not in Hive.harvest_sectors(game, player):
            await interaction.followup.send("That sector cannot be Harvested.", ephemeral=True)
            return
        before = Hive.harvest_player_state(player)
        player["hiveHarvestUndo"] = {
            "changes": [],
            "tile": {key: copy.deepcopy(game.gamestate["board"][tile][key])
                     for key in HARVEST_TILE_FIELDS if key in game.gamestate["board"][tile]},
        }
        game.gamestate["board"][tile]["harvested"] = player["color"]  # the marker stays after the Queen dies
        if player.get("harvestScore", 0) < Hive.MAX_HARVEST_SCORE:
            player["harvestScore"] = player.get("harvestScore", 0) + 1
            if Hive.locked_slots(player):
                player["hiveUnlockPending"] = player.get("hiveUnlockPending", 0) + 1
        player["hiveUpgradeAvailable"] = True
        player["hiveHarvest"] = tile
        Hive.record_harvest_changes(player, before)
        game.update()
        await interaction.message.delete()
        content, view = HiveButtons.harvest_menu(game, player, tile)
        await interaction.channel.send(content, view=view)

    @staticmethod
    async def showMenu(game: GamestateHelper, player, interaction: discord.Interaction, tile: str):
        content, view = HiveButtons.harvest_menu(game, player, tile)
        await interaction.message.edit(content=content, view=view)

    @staticmethod
    async def backToMenu(game: GamestateHelper, player, interaction: discord.Interaction, buttonID: str):
        tile = buttonID.split("_")[1]
        if player.get("hiveHarvest") != tile:
            await interaction.followup.send("That Harvest is already finished.", ephemeral=True)
            return
        await HiveButtons.showMenu(game, player, interaction, tile)

    @staticmethod
    async def chooseSquare(game: GamestateHelper, player, interaction: discord.Interaction, buttonID: str):
        tile, name, index = buttonID.split("_")[1:4]
        empty, full = HiveButtons.squares(game, player, tile)
        if player.get("hiveHarvest") != tile or f"{name}_{index}" not in empty + full or not Hive.harvest_ships(player):
            await interaction.followup.send("That square cannot be used for this Harvest.", ephemeral=True)
            return
        replacing = f"{name}_{index}" in full
        returning = game.gamestate["board"][tile].get("harvestTypes", {}).get(f"{name}{int(index) + 1}",
                                                                              name.replace("adv", ""))
        view = View()
        for cube in CUBE_TYPES:
            # a replaced cube goes back to its track first, so its own type is always available
            if player[f"{cube}_pop_cubes"] >= 2 or (replacing and cube == returning):
                view.add_item(Button(label=cube.capitalize(), style=discord.ButtonStyle.blurple,
                                     custom_id=f"FCID{player['color']}_hivePut_{tile}_{name}_{index}_{cube}"))
        view.add_item(Button(label="Back", style=discord.ButtonStyle.gray,
                             custom_id=f"FCID{player['color']}_hiveMenu_{tile}"))
        await interaction.message.edit(content=f"{player['player_name']}, which cube goes on"
                                               f" {HiveButtons.square_label(name, index)}?", view=view)

    @staticmethod
    async def put(game: GamestateHelper, player, interaction: discord.Interaction, buttonID: str):
        tile, name, index, cube = buttonID.split("_")[1:5]
        state = game.gamestate["board"][tile]
        empty, full = HiveButtons.squares(game, player, tile)
        slot = f"{name}_{index}"
        if (player.get("hiveHarvest") != tile or slot not in empty + full or cube not in CUBE_TYPES
                or not Hive.harvest_ships(player)):
            await interaction.followup.send("That cube cannot be placed.", ephemeral=True)
            return
        player_id = game.get_player_from_color(player["color"])
        key = f"{name}{int(index) + 1}"
        returned = state.get("harvestTypes", {}).get(key, name.replace("adv", "")) if slot in full else None
        if player[f"{cube}_pop_cubes"] + (returned == cube) < 2:
            await interaction.followup.send(f"No {cube} cube is left to place.", ephemeral=True)
            return
        before = Hive.harvest_player_state(player)
        if returned is not None:  # the replaced cube goes back to the track it came from
            state.get("harvestTypes", {}).pop(key, None)
            state[f"{name}_pop"][int(index)] = 0
            if returned in CUBE_TYPES:
                player[f"{returned}_pop_cubes"] = min(13, player[f"{returned}_pop_cubes"] + 1)
        game.add_pop_specific(name, cube, int(index), tile, player_id, 0)  # the colony ship is spent below
        Hive.spend_harvest_ship(player)
        Hive.record_harvest_changes(player, before)
        if cube != name.replace("adv", ""):
            state.setdefault("harvestTypes", {})[f"{name}{int(index) + 1}"] = cube
        game.update()
        if returned == "neutral":
            view = View()
            for track in CUBE_TYPES:
                if player[f"{track}_pop_cubes"] < 13:
                    view.add_item(Button(label=track.capitalize(), style=discord.ButtonStyle.blurple,
                                         custom_id=f"FCID{player['color']}_addCubeToTrack_{track}_hive"))
            await interaction.channel.send("A cube with no set track was replaced,"
                                           " please tell the bot what track you want it to go on.", view=view)
        await HiveButtons.showMenu(game, player, interaction, tile)
        drawing = DrawHelper(game.gamestate)
        asyncio.create_task(interaction.channel.send(
            f"{player['player_name']} put a {cube} cube on {HiveButtons.square_label(name, index)} of"
            f" {game.get_tile_label(tile)}.", file=await asyncio.to_thread(drawing.board_tile_image_file, tile)))

    @staticmethod
    async def unlockMenu(game: GamestateHelper, player, interaction: discord.Interaction, buttonID: str):
        if not player.get("hiveUnlockPending") or not Hive.locked_slots(player):
            await interaction.followup.send("You have no Locked Queen slot to open.", ephemeral=True)
            return
        tile = buttonID.split("_")[1]
        view = View()
        for index in Hive.locked_slots(player):
            view.add_item(Button(label=f"Slot {index + 1}", style=discord.ButtonStyle.blurple,
                                 custom_id=f"FCID{player['color']}_hiveUnlock_{index}_{tile}"))
        view.add_item(Button(label="Back", style=discord.ButtonStyle.gray,
                             custom_id=f"FCID{player['color']}_hiveMenu_{tile}"))
        if player.get("hiveHarvestUndo"):
            view.add_item(Button(label="Restart Harvest", style=discord.ButtonStyle.red,
                                 custom_id=f"FCID{player['color']}_hiveRestartHarvest"))
        await interaction.message.edit(content=f"{player['player_name']}, which Locked Queen slot opens?", view=view)

    @staticmethod
    async def unlock(game: GamestateHelper, player, interaction: discord.Interaction, buttonID: str):
        index, tile = int(buttonID.split("_")[1]), buttonID.split("_")[2]
        if not player.get("hiveUnlockPending") or index not in Hive.locked_slots(player):
            await interaction.followup.send("That Queen slot cannot be unlocked.", ephemeral=True)
            return
        before = Hive.harvest_player_state(player)
        Hive.unlock_slot(player, index)
        Hive.record_harvest_changes(player, before)
        player["hiveUnlockPending"] -= 1
        game.update()
        await interaction.channel.send(f"{player['player_name']} unlocked Queen slot {index + 1}.")
        await HiveButtons.showMenu(game, player, interaction, tile)

    @staticmethod
    async def upgrade(game: GamestateHelper, player, interaction: discord.Interaction):
        if not player.get("hiveUpgradeAvailable"):
            await interaction.followup.send("You have no free Queen upgrade left.", ephemeral=True)
            return
        await UpgradeButtons.startUpgrade(game, player, interaction, False, "hiveq", "1")

    @staticmethod
    async def finishHarvest(game: GamestateHelper, player, interaction: discord.Interaction):
        if player.get("hiveUnlockPending") and Hive.locked_slots(player):
            await interaction.followup.send("Pick the Queen slot to unlock before you finish harvesting.",
                                            ephemeral=True)
            return
        player.pop("hiveHarvest", None)
        player.pop("hiveUnlockPending", None)
        player.pop("hiveUpgradeAvailable", None)
        player.pop("hiveHarvestUndo", None)
        game.update()
        await interaction.message.delete()

    @staticmethod
    async def restartHarvest(game: GamestateHelper, player, interaction: discord.Interaction):
        snapshot = player.get("hiveHarvestUndo")
        if snapshot is None:
            await interaction.followup.send("There is no Harvest to restart.", ephemeral=True)
            return
        if "changes" not in snapshot:
            # Old snapshots cannot distinguish Harvest changes from intervening events.
            await interaction.followup.send("This Harvest predates safe restart tracking. Finish this Harvest"
                                            " instead; the next Harvest can be restarted safely.", ephemeral=True)
            return
        tile = player.get("hiveHarvest")
        Hive.undo_harvest_changes(player)
        if player.get("upgradeUndo", {}).get("hiveHarvest") == tile:
            player.pop("upgradeUndo", None)
        for key in ("hiveHarvest", "hiveHarvestUndo", "hiveUnlockPending", "hiveUpgradeAvailable"):
            player.pop(key, None)
        if tile in game.gamestate["board"]:
            state = game.gamestate["board"][tile]
            for key in HARVEST_TILE_FIELDS:
                state.pop(key, None)
            state.update(copy.deepcopy({key: snapshot["tile"][key]
                                        for key in HARVEST_TILE_FIELDS if key in snapshot["tile"]}))
        game.update()
        await interaction.message.delete()
        await interaction.channel.send(f"{player['player_name']} restarted their Harvest.")
        await HiveButtons.startHarvest(game, player, interaction)

    @staticmethod
    async def offerLocks(game: GamestateHelper, channel):
        """A Queen died: say who takes the Trophy, then her owner replaces a Locked tile over any Queen slot."""
        taker = game.gamestate.pop("queenTrophyNews", None)
        if taker:
            game.update()
            await channel.send(f"{game.getPlayerObjectFromColor(taker)['player_name']} killed the Queen and takes"
                               f" the Hive trophy: +{Hive.TROPHY_VP} VP.")
        for player in game.gamestate["players"].values():
            if not player.get("hiveLockPending") or player.get("eliminated"):
                continue
            with open("data/parts.json") as parts_file:
                part_names = json.load(parts_file)
            view = View()
            for index, part in enumerate(player["starbase_parts"]):
                if part not in ("lck", "mus"):
                    view.add_item(Button(label=f"Slot {index + 1} ({part_names[part]['name']})",
                                         style=discord.ButtonStyle.red,
                                         custom_id=f"FCID{player['color']}_hiveLock_{index}"))
            if not view.children:
                player["hiveLockPending"] = 0
                game.update()
                continue
            player.pop("hiveLockPrompted", None)
            game.update()
            await channel.send(f"{player['player_name']}, your Queen died: your Harvest score drops by 1 and a"
                               " Locked tile covers any Queen slot (a part in it is lost)."
                               " Choose the slot.", view=view)

    @staticmethod
    async def blockPendingLocks(game: GamestateHelper, interaction: discord.Interaction, player=None):
        players = [player] if player is not None else game.gamestate["players"].values()
        if not any(other.get("hiveLockPending") and not other.get("eliminated") for other in players):
            return False
        await HiveButtons.offerLocks(game, interaction.channel)
        players = [player] if player is not None else game.gamestate["players"].values()
        if not any(other.get("hiveLockPending") and not other.get("eliminated") for other in players):
            return False
        await interaction.channel.send("The Hive must choose a Queen slot to lock before continuing"
                                       " the turn or upkeep.")
        return True

    @staticmethod
    async def lock(game: GamestateHelper, player, interaction: discord.Interaction, buttonID: str):
        index = int(buttonID.split("_")[1])
        if (not player.get("hiveLockPending") or not 0 <= index < len(player["starbase_parts"])
                or player["starbase_parts"][index] in ("lck", "mus")):
            await interaction.followup.send("That Queen slot cannot be locked.", ephemeral=True)
            return
        Hive.lock_slot(player, index)
        player["hiveLockPending"] -= 1
        player.pop("hiveLockPrompted", None)
        game.update()
        await interaction.message.delete()
        await interaction.channel.send(f"{player['player_name']} locked Queen slot {index + 1}.")
        await HiveButtons.offerLocks(game, interaction.channel)
