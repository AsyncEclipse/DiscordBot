import asyncio
import logging
import discord
from Buttons.DiscoveryTile import DiscoveryTileButtons
from Buttons.Explore import ExploreButtons
from Buttons.Population import PopulationButtons
from Buttons.Turn import TurnButtons
from helpers import FactionData, Hive
from helpers.DrawHelper import DrawHelper
from helpers.GamestateHelper import GamestateHelper
from helpers.PlayerHelper import PlayerHelper
from discord.ui import View, Button
from jproperties import Properties


class InfluenceButtons:

    @staticmethod
    def areTwoTilesAdjacent(game: GamestateHelper, tile1, tile2, configs, wormholeGen: bool):
        def is_adjacent(tile_a, tile_b):
            board = game.gamestate["board"]
            # also covers the "x" off-map placeholder in the adjacency files
            if tile_a not in board:
                return False
            if "adjacent" in board.get(tile_a, {}):
                # Nebula Subsector: every edge is a wormhole
                if tile_b in board[tile_a].get("nebula_internal", []):
                    return True
                return board.get(tile_b, {}).get("nebula_parent", tile_b) in board[tile_a]["adjacent"]
            if "adjacent" in board.get(tile_b, {}):
                if tile_a not in board[tile_b]["adjacent"]:
                    return False
                tile_b = board[tile_b].get("nebula_parent", tile_b)
            for index, adjTile in enumerate(configs.get(tile_a)[0].split(",")):
                if tile_a in game.gamestate["board"] and tile_b in game.gamestate["board"] and adjTile == tile_b:
                    tile_orientation_index = (index + (int(game.gamestate["board"][tile_a]["orientation"]) // 60)) % 6
                    if tile_orientation_index in game.gamestate["board"][tile_a].get("wormholes", []):
                        return True
            if tile_a in game.gamestate["board"] and tile_b in game.gamestate["board"]:
                if game.gamestate["board"][tile_a].get("warp", 0) == 1:
                    if game.gamestate["board"][tile_b].get("warp", 0) == 1:
                        return True
            return False

        if wormholeGen:
            return is_adjacent(tile1, tile2) or is_adjacent(tile2, tile1)
        else:
            return is_adjacent(tile1, tile2) and is_adjacent(tile2, tile1)

    @staticmethod
    def getTilesToInfluence(game: GamestateHelper, player):
        from helpers.CombatHelper import Combat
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
        tile_map = game.gamestate["board"]
        player_helper = PlayerHelper(game.get_player_from_color(player["color"]), player)
        techsResearched = player_helper.getTechs()
        wormHoleGen = "wog" in techsResearched
        if "shrine_in_storage" in player:
            if all(player_helper.stats["shrine_in_storage"][n] == 0 for n in [0, 1, 2]):
                wormHoleGen = True
        tilesToInfluence = []
        playerTiles = InfluenceButtons.getListOfTilesPlayerIsInForInfluence(game, player)
        for tile in playerTiles:
            stored = tile_map[tile].get("adjacent")
            for adjTile in (stored if stored is not None else configs.get(tile)[0].split(",")):
                if adjTile not in tilesViewed and InfluenceButtons.areTwoTilesAdjacent(game, tile, adjTile,
                                                                                       configs, wormHoleGen):
                    tilesViewed.append(adjTile)
                    if adjTile not in game.gamestate["board"]:
                        continue
                    if "bh" in game.gamestate["board"][adjTile].get("type", ""):
                        continue
                    if "exploded" in game.gamestate["board"][adjTile].get("type", ""):
                        continue
                    if "nebula" in game.gamestate["board"][adjTile].get("type", ""):
                        continue
                    if "player_ships" not in game.gamestate["board"][adjTile]:
                        continue
                    playerShips = game.gamestate["board"][adjTile]["player_ships"][:]
                    playerShips.append(player["color"])
                    # AI ships are checked by pinning below, including Draco's Ancient exception.
                    colorsInTile = [c for c in Combat.findPlayersInTile(game, adjTile)
                                    if c not in (player["color"], "ai") and not game.areAllied(player["color"], c)]
                    if all([game.gamestate["board"][adjTile].get("owner") == 0,
                            ExploreButtons.doesPlayerHaveUnpinnedShips(player, playerShips, game, adjTile),
                            len(colorsInTile) == 0, "ai-grd" not in playerShips]):
                        tilesToInfluence.append(adjTile)
            if tile_map[tile].get("warp", 0) == 1:
                for tile2 in tile_map:
                    if tile2 not in tilesViewed and tile_map[tile2].get("warp", 0) == 1:
                        tilesViewed.append(tile2)
                        if "bh" in game.gamestate["board"][tile2].get("type", ""):
                            continue
                        if "exploded" in game.gamestate["board"][tile2].get("type", ""):
                            continue
                        if "player_ships" not in game.gamestate["board"][tile2]:
                            continue
                        playerShips = game.gamestate["board"][tile2]["player_ships"][:]
                        playerShips.append(player["color"])
                        colorsInTile = [c for c in Combat.findPlayersInTile(game, tile2)
                                        if c not in (player["color"], "ai") and not game.areAllied(player["color"], c)]
                        if all([game.gamestate["board"][tile2].get("owner") == 0,
                                ExploreButtons.doesPlayerHaveUnpinnedShips(player, playerShips, game, tile2),
                                len(colorsInTile) == 0]):
                            tilesToInfluence.append(tile2)
            if tile not in tilesViewed:
                tilesViewed.append(tile)
                playerShips = game.gamestate["board"][tile]["player_ships"][:]
                playerShips.append(player["color"])
                if all([game.gamestate["board"][tile].get("owner") == 0,
                        ExploreButtons.doesPlayerHaveUnpinnedShips(player, playerShips, game, tile)]):
                    if any("ai" in s for s in playerShips):
                        if any("anc" in s for s in playerShips):
                            if not FactionData.has(player, "may_not_fight_ancients"):
                                continue
                        else:
                            continue
                    tilesToInfluence.append(tile)
        return tilesToInfluence

    @staticmethod
    def getListOfTilesPlayerIsInForInfluence(game, player):
        tile_map = game.gamestate["board"]
        tiles = []
        for tile in tile_map:
            if any([tile_map[tile].get("owner") == player["color"],
                    InfluenceButtons.doesPlayerHaveShips(player, tile_map[tile].get("player_ships", []))]):
                tiles.append(tile)
        return tiles
    @staticmethod
    def doesPlayerHaveShips(player, playerShips):
        playerShipsCount = 0
        if len(playerShips) == 0:
            return False
        for ship in playerShips:
            if "mon" not in ship:
                if player["color"] in ship and "orb" not in ship:
                    playerShipsCount = playerShipsCount + 1
        return playerShipsCount > 0

    @staticmethod
    def pendingInfluence(game: GamestateHelper, player):
        """Sectors where this player was offered an influence disc and has not answered yet."""
        offers = game.gamestate.get("influenceOffers", {})
        return [pos for pos, offer in offers.items() if player["color"] in offer["colors"]]

    @staticmethod
    async def offerInfluenceDisc(game: GamestateHelper, channel, pos: str, colors, message: str):
        """Offer the disc in a sector: placing it or declining answers the offer."""
        view = View()
        for color in colors:
            suffix = f" ({game.getPlayerObjectFromColor(color)['name']})" if len(colors) > 1 else ""
            view.add_item(Button(label=f"Place Influence{suffix}", style=discord.ButtonStyle.blurple,
                                 custom_id=f"FCID{color}_addInfluenceFinish_{pos}"))
            view.add_item(Button(label=f"Decline Influence Placement{suffix}", style=discord.ButtonStyle.red,
                                 custom_id=f"FCID{color}_declineInfluence_{pos}"))
        sent = await channel.send(message, view=view)
        game.gamestate.setdefault("influenceOffers", {})[pos] = {
            "colors": list(colors), "channel": channel.id, "message": sent.id}
        game.update()

    @staticmethod
    def declineOffer(game: GamestateHelper, player, pos: str):
        """Drop this player's offer; True once nobody is left waiting on the sector."""
        offers = game.gamestate.get("influenceOffers", {})
        offer = offers.get(pos)
        if offer is not None and player["color"] in offer["colors"]:
            offer["colors"].remove(player["color"])
        closed = offer is None or not offer["colors"]
        if closed:
            offers.pop(pos, None)
        game.update()
        return closed

    @staticmethod
    async def deleteOfferMessage(interaction: discord.Interaction, offer):
        """The offer lives in a combat thread, so the delete may come from another channel."""
        try:
            channel = await interaction.client.fetch_channel(offer["channel"])
            await (await channel.fetch_message(offer["message"])).delete()
        except discord.NotFound:
            logging.getLogger(__name__).info(
                "Influence offer message %s in channel %s was already deleted.",
                offer["message"], offer["channel"])

    @staticmethod
    async def declineInfluence(game: GamestateHelper, player, interaction: discord.Interaction, buttonID: str):
        pos = buttonID.split("_")[1]
        if InfluenceButtons.declineOffer(game, player, pos):
            await interaction.message.delete()
        await interaction.channel.send(f"{player['player_name']} declined the influence disc in {pos}.")

    @staticmethod
    async def declinePendingInfluence(game: GamestateHelper, player, interaction: discord.Interaction):
        """Ending a turn without answering an influence offer declines it."""
        offers = game.gamestate.get("influenceOffers", {})
        for pos in InfluenceButtons.pendingInfluence(game, player):
            offer = offers[pos]
            if InfluenceButtons.declineOffer(game, player, pos):
                await InfluenceButtons.deleteOfferMessage(interaction, offer)
            await interaction.channel.send(f"{player['player_name']} declined the influence disc in {pos}.")

    @staticmethod
    async def startInfluence(game: GamestateHelper, p1, interaction: discord.Interaction):
        view = View()
        apt = FactionData.action_apt(p1, "influence", 2)
        if not p1.get("influenceActionActive"):
            p1["influenceActionActive"] = True
            p1["influenceActionUsed"] = 0
            p1["influenceActionReturned"] = 0
            p1["influenceColonyShipsRefreshed"] = False
            game.update()
        await interaction.channel.send(f"{p1['player_name']} is using their turn to influence.")
        view.add_item(Button(label="Remove Influence", style=discord.ButtonStyle.red,
                             custom_id=f"FCID{p1['color']}_removeInfluenceStart"))
        # always offered: removing a disc during the action can make a sector eligible
        view.add_item(Button(label="Add  Influence", style=discord.ButtonStyle.green,
                             custom_id=f"FCID{p1['color']}_addInfluenceStart"))
        colony_ships = FactionData.of(p1).get("influence_colony_ships", 2)
        view.add_item(Button(label=f"Refresh {colony_ships} Colony Ship{'s' if colony_ships > 1 else ''}",
                             style=discord.ButtonStyle.blurple,
                             custom_id=f"FCID{p1['color']}_refreshPopShips"))
        view.add_item(Button(label="Put Down Population", style=discord.ButtonStyle.gray,
                             custom_id=f"FCID{p1['color']}_startPopDrop"))
        view.add_item(Button(label="Conclude Influence Action", style=discord.ButtonStyle.red,
                             custom_id=f"FCID{p1['color']}_finishInfluenceAction"))
        view.add_item(Button(label="Restart Turn", style=discord.ButtonStyle.gray,
                             custom_id=f"FCID{p1['color']}_restartTurn"))
        await interaction.message.delete()
        await interaction.channel.send(f"{p1['player_name']} you have {apt}"
                                       f" Influence activation{'s' if apt != 1 else ''}."
                                       " Each activation moves one disc from your track or a sector you control"
                                       " to your track or an eligible sector. To relocate a disc, remove it first,"
                                       " then add it. You may also refresh colony ships or put down population"
                                       " during this action.", view=view)

    @staticmethod
    async def addInfluenceStart(game: GamestateHelper, p1, interaction: discord.Interaction):
        view = View()
        tiles = InfluenceButtons.getTilesToInfluence(game, p1)
        if not tiles:
            await interaction.channel.send(f"{p1['player_name']}, there is no sector you can influence right now.")
            return
        for tile in tiles:
            view.add_item(Button(label=tile, style=discord.ButtonStyle.blurple,
                                 custom_id=f"FCID{p1['color']}_addInfluenceFinish_" + tile))
        await interaction.channel.send(f"{p1['player_name']} choose the tile you would like to influence", view=view)
        drawing = DrawHelper(game.gamestate)
        asyncio.create_task(interaction.followup.send(file=await asyncio.to_thread(drawing.mergeLocationsFile,
                                                                                   tiles), ephemeral=True))

    @staticmethod
    async def addInfluenceFinish(game: GamestateHelper, p1, interaction: discord.Interaction, buttonID: str):
        from helpers.CombatHelper import Combat
        tileLoc = buttonID.split("_")[1]
        if (p1.get("influenceActionActive")
                and p1.get("influenceActionUsed", 0) >= FactionData.action_apt(p1, "influence", 2)
                and not p1.get("influenceActionReturned", 0)):
            await interaction.channel.send(f"{p1['player_name']} has no Influence Activations left this action.")
            return
        if p1.get("influenceActionActive") and tileLoc in p1.get("influenceActionSectors", []):
            await interaction.channel.send(f"{p1['player_name']} already used an Influence Activation in {tileLoc}"
                                           " this action.")
            return
        offer = game.gamestate.get("influenceOffers", {}).get(tileLoc)
        if offer is not None and p1["color"] not in offer["colors"]:
            await interaction.channel.send(f"{p1['player_name']} already declined the influence disc in {tileLoc}.")
            return
        if p1["influence_discs"] < 1:
            await interaction.channel.send(f"{p1['player_name']} does not have any more influence disks.")
            return
        if game.gamestate["board"][tileLoc]["owner"] != 0:
            await interaction.channel.send(f"Someone else controls {tileLoc}. "
                                           "Remove their control via valid means first.")
            return
        if game.gamestate["board"][tileLoc].get("type", "") == "nebula":
            await interaction.channel.send("Nebula Sectors may never contain Influence Discs.")
            return
        game.gamestate.get("influenceOffers", {}).pop(tileLoc, None)
        game.add_control(p1["color"], tileLoc)
        if p1.get("influenceActionActive"):
            p1.setdefault("influenceActionSectors", []).append(tileLoc)
            if p1.get("influenceActionReturned", 0):
                p1["influenceActionReturned"] -= 1
            else:
                p1["influenceActionUsed"] = p1.get("influenceActionUsed", 0) + 1
            game.update()
        await interaction.channel.send(f"{p1['player_name']} acquired control of {tileLoc}.")
        await PopulationButtons.offerAncientsCube(game, p1, interaction, tileLoc)
        if Combat.discoveryTileClaimable(game, tileLoc):
            # FAQ: the first player to place an Influence Disc takes the tile at once.
            await DiscoveryTileButtons.exploreDiscoveryTile(game, tileLoc, interaction, p1)
        await interaction.message.delete()

    @staticmethod
    async def refreshPopShips(game: GamestateHelper, player, interaction: discord.Interaction, buttonID: str):
        if not player.get("influenceActionActive") or player.get("influenceColonyShipsRefreshed"):
            await interaction.followup.send("Colony ships can only be refreshed once per Influence action.",
                                            ephemeral=True)
            return
        count = FactionData.of(player).get("influence_colony_ships", 2)
        player["influenceColonyShipsRefreshed"] = True
        numShips = game.refresh_colony_ships(game.get_player_from_color(player["color"]), count)
        view = View.from_message(interaction.message)
        for button in view.children:
            if buttonID in button.custom_id:
                view.remove_item(button)
        ability = "Few in Number: " if FactionData.of(player).get("artwork") == "vorlons" else ""
        await interaction.channel.send(f"{ability}{player['player_name']} now has {numShips}"
                                       f" colony ship{'s' if numShips != 1 else ''} available to use."
                                       f" This action's refresh allowance ({count}) has been used.")
        await interaction.message.edit(view=view)

    @staticmethod
    async def finishInfluenceAction(game: GamestateHelper, player, interaction: discord.Interaction,
                                    player_helper: PlayerHelper):
        player_helper.stats.pop("influenceActionActive", None)
        player_helper.stats.pop("influenceActionUsed", None)
        player_helper.stats.pop("influenceActionReturned", None)
        player_helper.stats.pop("influenceActionSectors", None)
        player_helper.stats.pop("influenceColonyShipsRefreshed", None)
        player_helper.spend_influence_on_action("influence")
        game.update_player(player_helper)
        await TurnButtons.finishAction(player, game, interaction, player_helper)

    @staticmethod
    async def removeInfluenceStart(game: GamestateHelper, player, interaction: discord.Interaction):
        view = View()
        tiles = game.get_owned_tiles(player)
        for tile in tiles:
            view.add_item(Button(label=tile, style=discord.ButtonStyle.blurple,
                                 custom_id=f"FCID{player['color']}_removeInfluenceFinish_{tile}_normal"))
        await interaction.channel.send(f"{player['player_name']}, choose the tile"
                                       " you would like to remove influence from", view=view)

        drawing = DrawHelper(game.gamestate)
        if len(tiles) > 0:
            asyncio.create_task(interaction.followup.send(file=await asyncio.to_thread(drawing.mergeLocationsFile,
                                                                                       tiles), ephemeral=True))

    @staticmethod
    async def removeInfluenceFinish(game: GamestateHelper, interaction: discord.Interaction,
                                    buttonID: str, delete: bool, player=None):
        tileLoc = buttonID.split("_")[1]
        if (player is not None and delete and player.get("influenceActionActive")
                and player.get("influenceActionUsed", 0) >= FactionData.action_apt(player, "influence", 2)):
            await interaction.channel.send(f"{player['player_name']} has no Influence Activations left this action.")
            return
        if (player is not None and delete and player.get("influenceActionActive")
                and tileLoc in player.get("influenceActionSectors", [])):
            await interaction.channel.send(f"{player['player_name']} already used an Influence Activation in"
                                           f" {tileLoc} this action.")
            return
        owner = game.gamestate["board"][tileLoc]["owner"]
        if owner == 0:
            await interaction.channel.send(f"No owner found of {tileLoc}.")
            return
        p1 = game.getPlayerObjectFromColor(owner)
        graveYard = buttonID.split("_")[2] == "graveYard"
        cap = None
        if graveYard and player is not None:
            from helpers.CombatHelper import Combat  # imported here: CombatHelper imports this module
            cap = Combat.gnats_cube_cap(game, tileLoc, player["color"])
        if cap is not None and len(PopulationButtons.findFullPopulation(game, tileLoc)) > cap:
            # Gnats: each Interceptor destroys one planet, so only some cubes die and the sector stays held.
            for pop in PopulationButtons.findFullPopulation(game, tileLoc)[:cap]:
                game.remove_pop([f"{pop}_pop"], tileLoc, game.get_player_from_color(p1["color"]), True)
            await interaction.channel.send(f"Gnats: each Interceptor destroys only one planet, so {cap} population"
                                           f" cube{'s' if cap != 1 else ''} died and {p1['player_name']} keeps {tileLoc}.")
            if delete:
                await interaction.message.delete()
            return
        soulCaptured = (graveYard and player is not None
                        and PlayerHelper.capture_wraith_soul(player, game.gamestate["board"][tileLoc], last_cube=False))
        game.remove_control(p1["color"], tileLoc)
        if player is not None and delete and player.get("influenceActionActive"):
            player["influenceActionUsed"] = player.get("influenceActionUsed", 0) + 1
            player["influenceActionReturned"] = player.get("influenceActionReturned", 0) + 1
            player.setdefault("influenceActionSectors", []).append(tileLoc)
            game.update()
        await interaction.channel.send(f"{p1['player_name']} lost control of {tileLoc}.")
        if soulCaptured:
            game.update_player(PlayerHelper(game.get_player_from_color(player["color"]), player))
            await interaction.channel.send(
                PlayerHelper.wraith_soul_message(player, game.get_tile_label(tileLoc)))
        for pop in PopulationButtons.findFullPopulation(game, tileLoc):
            neutralCubes, orbitalCubes = game.remove_pop([f"{pop}_pop"], tileLoc,
                                                         game.get_player_from_color(p1["color"]), graveYard)
            if neutralCubes > 0:
                view = View()
                planetTypes = ["money", "science", "material"]
                for planetT in planetTypes:
                    if p1[f"{planetT}_pop_cubes"] < 13:
                        view.add_item(Button(label=planetT.capitalize(), style=discord.ButtonStyle.blurple,
                                             custom_id=f"FCID{p1['color']}_addCubeToTrack_{planetT}"))
                await interaction.channel.send("A neutral cube, or a cube whose track is full, was removed, "
                                               "please tell the bot what track you want it to go on.", view=view)
            if orbitalCubes > 0:
                view = View()
                planetTypes = ["money", "science"]
                for planetT in planetTypes:
                    if p1[f"{planetT}_pop_cubes"] < 13:
                        view.add_item(Button(label=planetT.capitalize(), style=discord.ButtonStyle.blurple,
                                             custom_id=f"FCID{p1['color']}_addCubeToTrack_{planetT}"))
                await interaction.channel.send("An orbital cube was removed, "
                                               "please tell the bot what track you want it to go on.", view=view)
            else:
                await interaction.channel.send(f"{p1['username']} Removed 1 {pop.replace('adv', '')} population.")
        if delete:
            await interaction.message.delete()
        p1 = game.getPlayerObjectFromColor(owner)
        if len(p1["owned_tiles"]) == 0:
            view = View()
            view.add_item(Button(label="Confirm Elimination", style=discord.ButtonStyle.red,
                                            custom_id=f"FCID{p1['color']}_eliminatePlayer"))
            view.add_item(Button(label="False Alarm", style=discord.ButtonStyle.gray,
                                            custom_id=f"FCID{p1['color']}_deleteMsg"))
            await interaction.channel.send(f"{p1['player_name']} you lost control of your last sector, and may be eliminated if you "
                                           "cannot afford upkeep or if you have no more ships on the board. "
                                           "Press this button to confirm elimination", view=view)

    @staticmethod
    async def eliminatePlayer(game: GamestateHelper, player, interaction: discord.Interaction,
                                    player_helper: PlayerHelper, delete:bool):
        player_helper.setEliminated(True)
        had_first_player = player.get("firstPlayer")
        player_helper.setFirstPlayer(False)
        if FactionData.has(player, "harvester"):
            player["harvester_placements"] = []
        if FactionData.has(player, "deep_space_explorers"):
            game.gamestate.setdefault("tile_deck_300", []).extend(player.get("deep_space_sectors", []))
            player["deep_space_sectors"] = []
        game.update_player(player_helper)
        if delete:
            await interaction.message.delete()
        player_name = player["player_name"]
        player_color = player["color"]
        for tile in game.gamestate["board"]:
            if "back" in game.gamestate["board"][tile]["sector"] or "owner" not in game.gamestate["board"][tile]:
                continue
            if game.gamestate["board"][tile]["owner"] == player_color:
                game.gamestate["board"][tile]["owner"] = 0
                # every population square, the Exiles' orbital included
                for key, squares in game.gamestate["board"][tile].items():
                    if key.endswith("_pop") and squares:
                        squares[0] = 0
            game.gamestate["board"][tile]["player_ships"] = [e
                                                            for e in game.gamestate["board"][tile]["player_ships"]
                                                            if (player_color not in e or "mon" in e or "orb" in e)]
            game.pruneEntryOrder(tile)
        try:
            if player_name in game.gamestate["pass_order"]:
                game.gamestate["pass_order"].remove(player_name)
        except KeyError:
            pass
        try:
            if player_name in game.gamestate["turn_order"]:
                game.gamestate["turn_order"].remove(player_name)
        except KeyError:
            pass
        try:
            if player_color in game.gamestate["peopleToCheckWith"]:
                game.gamestate["peopleToCheckWith"].remove(player_color)
        except KeyError:
            pass
        if had_first_player:  # the first remaining player to pass starts the next round
            heir = next(iter(game.gamestate.get("pass_order", [])), None)
            for seat in game.gamestate["players"].values():
                seat["firstPlayer"] = seat["player_name"] == heir
        for pos in InfluenceButtons.pendingInfluence(game, player):
            InfluenceButtons.declineOffer(game, player, pos)
        game.update()


    @staticmethod
    async def addCubeToTrack(game: GamestateHelper, p1, interaction: discord.Interaction, buttonID: str):
        pop = buttonID.split("_")[1]
        harvest_return = buttonID.endswith("_hive")
        if harvest_return and not p1.get("hiveHarvest"):
            await interaction.followup.send("That Harvest is already finished.", ephemeral=True)
            return
        cubes = p1[f"{pop}_pop_cubes"]
        player = game.getPlayerObjectFromColor(p1["color"])
        oldIncome = player["population_track"][player[f"{pop}_pop_cubes"] - 1]
        if cubes > 12:
            await interaction.channel.send(f"The {pop} track is full. Cannot add more cubes to this track.")
            return
        before = Hive.harvest_player_state(p1) if harvest_return else None
        game.remove_pop([f"{pop}_pop"], "dummy", game.get_player_from_color(p1["color"]), False)
        if before is not None:
            Hive.record_harvest_changes(p1, before)
            game.update()
        income = player["population_track"][player[f"{pop}_pop_cubes"] - 1]
        await interaction.channel.send(f"{p1['player_name']} added 1 {pop.replace('adv', '')}"
                                       f" population back to its track. "
                                       f"Income went from {oldIncome} to {income}.")
        await interaction.message.delete()
