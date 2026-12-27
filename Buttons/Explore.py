import asyncio
import discord
from Buttons.DiscoveryTile import DiscoveryTileButtons
from helpers import FactionData
from helpers.GamestateHelper import GamestateHelper
from helpers.PlayerHelper import PlayerHelper
from helpers.DrawHelper import DrawHelper
from helpers.Turtugan import DeepSpace, Harvester
from discord.ui import View, Button
from jproperties import Properties


class ExploreButtons:
    @staticmethod
    def getListOfTilesPlayerIsIn(game, player):
        tile_map = game.gamestate["board"]
        tiles = []
        for tile in tile_map:
            if any([tile_map[tile].get("owner") == player["color"],
                    ExploreButtons.doesPlayerHaveUnpinnedShips(player, tile_map[tile].get("player_ships", []),game, tile)]):
                tiles.append(tile)
        return tiles

    @staticmethod
    def doesPlayerHaveUnpinnedShips(player, playerShips, game, tile):
        from helpers.CombatHelper import Combat
        player_helper = PlayerHelper(game.get_player_from_color(player['color']), player)
        playerShipsCount = 0
        alliedShips = 0
        opponentShips = 0
        if len(playerShips) == 0:
            return False
        # Gnats: 2 Swarm Interceptors count as one ship for pinning, whoever is counting
        playerShips = list(playerShips)
        for color in {ship.split("-")[0] for ship in playerShips if ship.endswith("-int")}:
            if FactionData.has(game.getPlayerObjectFromColor(color), "gnats"):
                for _ in range(playerShips.count(f"{color}-int") // 2):
                    playerShips.remove(f"{color}-int")
        for ship in playerShips:
            if "mon" not in ship:
                if player["color"] in ship and "orb" not in ship:
                    playerShipsCount += 1
                elif "orb" not in ship and game.areAllied(player["color"], ship.split("-")[0]):
                    # Allied ships never pin each other; they count together against opponents.
                    alliedShips += 1
                else:
                    if "gcds" in ship:
                        opponentShips += 99
                    if "orb" in ship:
                        
                        if game.gamestate["board"][tile]["owner"] != player["color"]:
                            if Combat.exile_orbital_exists(game, tile):
                                opponentShips += 1
                        else:
                            if Combat.exile_orbital_exists(game, tile):
                                playerShipsCount += 1
                    elif "anc" not in ship or not FactionData.has(player, "may_not_fight_ancients"):
                        opponentShips = opponentShips + 1
        researchedTechs = player_helper.getTechs()
        if "clo" in researchedTechs or "cld" in researchedTechs or FactionData.has(player, "phase_module"):
            playerShipsCount *= 2
        return playerShipsCount > 0 and playerShipsCount + alliedShips > opponentShips

    @staticmethod
    def getTilesToExplore(game: GamestateHelper, player):
        configs = Properties()
        if game.gamestate.get("5playerhyperlane"):
            if game.gamestate.get("player_count") == 5:
                with open("data/tileAdjacencies_5p.properties", "rb") as f:
                    configs.load(f)
            elif game.gamestate.get("player_count") == 4:
                with open("data/tileAdjacencies_4p.properties", "rb") as f:
                    configs.load(f)
            else:
                with open("data/tileAdjacencies.properties", "rb") as f:
                    configs.load(f)
        else:
            with open("data/tileAdjacencies.properties", "rb") as f:
                configs.load(f)
        tilesViewed = []
        wormHoleGen = PlayerHelper.has_wormhole_generator(player)
        playerTiles = ExploreButtons.getListOfTilesPlayerIsIn(game, player)
        for tile in playerTiles:
            tile_entry = game.gamestate["board"][tile]
            stored = tile_entry.get("adjacent")
            candidates = stored if stored is not None else configs.get(tile)[0].split(",")
            for index, adjTile in enumerate(candidates):
                tile_orientation_index = (index + int(tile_entry["orientation"]) // 60) % 6
                if all([adjTile not in tilesViewed,
                        (stored is not None or wormHoleGen
                         or tile_orientation_index in tile_entry["wormholes"]),
                        "back" in game.gamestate.get("board", {}).get(str(adjTile), {}).get("sector", [])]):
                    if (int(adjTile) > 299 and len(game.gamestate["tile_deck_300"]) == 0
                            and len(game.gamestate.get("tile_discard_deck_300", [])) == 0
                            and not DeepSpace.has_reserve(player)):
                        continue
                    tilesViewed.append(adjTile)
        return tilesViewed

    @staticmethod
    async def startExplore(game: GamestateHelper, player, player_helper: PlayerHelper,
                           interaction: discord.Interaction, buttonID: str):
        previous_finish = player.pop("exploreFinishMessage", None)
        if previous_finish is not None:
            try:
                await (await interaction.channel.fetch_message(previous_finish)).delete()
            except discord.NotFound:
                print(f"Explore finish prompt {previous_finish} was already deleted.")
            game.update_player(player_helper)
        if "2" not in buttonID:
            player_helper.spend_influence_on_action("explore")
            await interaction.channel.send(f"{player['player_name']} is using their turn to explore")
            game.update_player(player_helper)
        else:
            await interaction.channel.send(f"{player['player_name']} is resolving their second explore")
        if FactionData.has(player, "harvester"):
            # each Explore action grants a fresh free Harvester move
            player_helper.stats["harvester_free_move_used"] = False
            game.update_player(player_helper)
        view = View()
        for tile in ExploreButtons.getTilesToExplore(game, player):
            view.add_item(Button(label=str(tile), style=discord.ButtonStyle.blurple,
                                 custom_id=f"FCID{player['color']}_exploreTile_" + str(tile)))
        view.add_item(Button(label="Restart Turn", style=discord.ButtonStyle.gray,
                             custom_id=f"FCID{player['color']}_restartTurn"))
        await interaction.channel.send(f"{player['player_name']} select the tile you would like to explore",
                                       view=view)
        if FactionData.action_apt(player, "explore") > 1 and "2" not in buttonID:
            view2 = View()
            view2.add_item(Button(label="Start 2nd explore", style=discord.ButtonStyle.green,
                                  custom_id=f"FCID{player['color']}_startExplore2"))
            view2.add_item(Button(label="Decline 2nd Explore", style=discord.ButtonStyle.red,
                                  custom_id=f"FCID{player['color']}_deleteMsg"))
            await interaction.channel.send(f"{player['player_name']} after exploring the first time, "
                                           "you may use this button to explore again.", view=view2)
        await interaction.message.delete()

    @staticmethod
    async def exploreTile(game: GamestateHelper, player, interaction: discord.Interaction, customID: str):
        drawing = DrawHelper(game.gamestate)
        view = View()
        msg = customID.split("_")
        position = msg[1]
        # only on the first press: a Draco option press comes after the draw, which may have emptied the 300 deck
        if len(msg) == 2 and position not in ExploreButtons.getTilesToExplore(game, player):
            await interaction.channel.send(f"{player['player_name']}, you cannot explore"
                                           f" position {position} right now.")
            await interaction.message.delete()
            return
        if len(msg) == 2 and DeepSpace.can_offer(player, position):
            await DeepSpace.offer(game, player, interaction, position)
            await interaction.message.delete()
            return
        if len(msg) > 2:
            tileID = msg[2]
            game.tile_discard(msg[3])
        else:
            tileID = game.tile_draw(msg[1])
            if FactionData.has(player, "two_sector_choices"):
                ring = min(3, int(msg[1]) // 100)
                discard = 0
                if "tile_discard_deck_300" in game.gamestate:
                    discard = len(game.gamestate["tile_discard_deck_300"])
                if ring != 3 or discard + len(game.gamestate["tile_deck_300"]) > 0:
                    tileID2 = game.tile_draw(msg[1])
                    image = await asyncio.to_thread(drawing.base_tile_image, tileID)
                    image2 = await asyncio.to_thread(drawing.base_tile_image, tileID2)
                    await interaction.channel.send("Option #1",
                                                   file=await asyncio.to_thread(drawing.show_single_tile, image))
                    await interaction.channel.send("Option #2",
                                                   file=await asyncio.to_thread(drawing.show_single_tile, image2))
                    view.add_item(Button(label="Option #1", style=discord.ButtonStyle.green,
                                         custom_id=f"FCID{player['color']}_exploreTile_{position}_{tileID}_{tileID2}"))
                    view.add_item(Button(label="Option #2", style=discord.ButtonStyle.green,
                                         custom_id=f"FCID{player['color']}_exploreTile_{position}_{tileID2}_{tileID}"))
                    await interaction.channel.send(f"{player['player_name']} select the tile you wish to resolve.",
                                                   view=view)
                    await interaction.message.delete()
                    return
        await ExploreButtons.showExploredTile(game, player, interaction, position, tileID)
        await interaction.message.delete()

    @staticmethod
    async def showExploredTile(game: GamestateHelper, player, interaction: discord.Interaction,
                               position: str, tileID: str, source: str = "deck"):
        drawing = DrawHelper(game.gamestate)
        view = View()
        image = await asyncio.to_thread(drawing.base_tile_image, tileID)
        file2 = await asyncio.to_thread(drawing.show_single_tile, image)
        message = f"Tile explored in position {position}: Tile {tileID}."
        if source == "reserve":
            message += (" Drawn from the Deep Space Explorers reserve"
                        f" ({len(player.get('deep_space_sectors', []))} left).")
        await interaction.channel.send(message, file=file2)
        playerTiles = ExploreButtons.getListOfTilesPlayerIsIn(game, player)
        view, file = await asyncio.to_thread(drawing.draw_possible_oritentations, tileID, position,
                                             playerTiles, view, player)

        view.add_item(Button(label="Discard Tile", style=discord.ButtonStyle.red,
                             custom_id=f"FCID{player['color']}_discardTile_{tileID}"))
        asyncio.create_task(interaction.channel.send(f"{player['player_name']} select the orientation you prefer"
                                                     " or discard the tile.", view=view, file=file))

    @staticmethod
    async def reservedTile(game: GamestateHelper, player, interaction: discord.Interaction, customID: str):
        position, choice, token = customID.split("_")[1:4]
        if position not in ExploreButtons.getTilesToExplore(game, player):
            await interaction.followup.send(
                f"{player['player_name']}, you cannot explore position {position} right now.", ephemeral=True)
            return
        if not DeepSpace.can_offer(player, position) and choice != "random":
            await interaction.followup.send("That sector is no longer in your Deep Space reserve.", ephemeral=True)
            return
        tileID, error = DeepSpace.take(game, player, position, choice, token)
        if error == "stale":
            await interaction.followup.send("That Deep Space Explorers choice was already resolved.", ephemeral=True)
            return
        if error == "empty":
            await interaction.followup.send("The S3 deck is empty, so choose a reserved sector instead.",
                                            ephemeral=True)
            return
        if error == "missing":
            await interaction.followup.send("That sector is no longer in your Deep Space reserve.", ephemeral=True)
            return
        await ExploreButtons.showExploredTile(game, player, interaction, position, tileID, source="reserve")
        await interaction.message.delete()

    @staticmethod
    def addHarvesterMoveButton(game: GamestateHelper, player, view: View):
        if (FactionData.has(player, "harvester") and not player.get("harvester_free_move_used")
                and Harvester.sectors_with_harvester(game, player)):
            view.add_item(Button(label="Move Harvester (free)", style=discord.ButtonStyle.green,
                                 custom_id=f"FCID{player['color']}_startMoveHarvester"))

    @staticmethod
    async def placeTile(game: GamestateHelper, interaction: discord.Interaction, player,
                        customID: str, player_helper: PlayerHelper):
        msg = customID.split("_")
        game.add_tile(msg[1], int(msg[3]), msg[2])
        player_helper.specifyDetailsOfAction(f"Explored {msg[1]}.")
        view2 = View()
        game.update_player(player_helper)
        await interaction.channel.send(f"Tile added to position {msg[1]}")
        if (game.gamestate["board"][msg[1]]["ancient"] == 0
                or FactionData.has(player, "may_not_fight_ancients")):
            if "bh" in game.gamestate["board"][msg[1]].get("type", ""):
                await interaction.channel.send("This is a black hole tile, "
                                               "so its discovery tile cannot be claimed until a ship moves in, "
                                               "at which point a die will be rolled and it might teleport.")
            else:
                from Buttons.Influence import InfluenceButtons
                await InfluenceButtons.offerInfluenceDisc(
                    game, interaction.channel, msg[1], [player["color"]],
                    f"{player['player_name']}, choose whether or not"
                    " to place influence in the tile." + game.displayPlayerStats(player))
                if all([game.gamestate["board"][msg[1]]["ancient"] == 0,
                        game.gamestate["board"][msg[1]]["disctile"] > 0]):
                    await DiscoveryTileButtons.exploreDiscoveryTile(game, msg[1], interaction, player)
                
        else:
            if game.gamestate["board"][msg[1]].get("type", "") == "nebula":
                await interaction.channel.send("This is a Nebula Sector: it is split into three Subsectors and has"
                                               " no Influence Space, so no Influence Discs may ever be placed here."
                                               " Its Discovery Tiles can only be claimed by having a Ship in their"
                                               " Subsector at the end of the Combat Phase.")
            else:
                ancients = game.gamestate["board"][msg[1]]["ancient"]
                await interaction.channel.send(f"There are {ancients} ancients in this tile, "
                                               "so you will not be able to claim it until you fight and destroy them.")

        ExploreButtons.addHarvesterMoveButton(game, player, view2)
        view2.add_item(Button(label="Finish Action", style=discord.ButtonStyle.red,
                              custom_id=f"FCID{player['color']}_finishAction"))
        finish = await interaction.channel.send(f"{player['player_name']} when you're finished resolving your action, "
                                                "you proceed to end of turn things with this button.", view=view2)
        player["exploreFinishMessage"] = finish.id
        game.update_player(player_helper)
        await interaction.message.delete()

    @staticmethod
    async def discardTile(game: GamestateHelper, interaction: discord.Interaction, player, customID: str):
        msg = customID.split("_")
        game.tile_discard(msg[1])
        await interaction.channel.send("Tile discarded")
        view = View()
        ExploreButtons.addHarvesterMoveButton(game, player, view)
        view.add_item(Button(label="Finish Action", style=discord.ButtonStyle.red,
                             custom_id=f"FCID{player['color']}_finishAction"))
        finish = await interaction.channel.send(f"{player['player_name']} when finished you may resolve your action "
                                                "with this button.", view=view)
        player["exploreFinishMessage"] = finish.id
        game.update()
        await interaction.message.delete()
