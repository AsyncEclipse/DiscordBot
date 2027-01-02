import discord
from Buttons.BlackHole import BlackHoleButtons
from Buttons.Alliance import AllianceButtons
from Buttons.DiplomaticRelations import DiplomaticRelationsButtons
from Buttons.Explore import ExploreButtons
from Buttons.Harvester import HarvesterButtons
from Buttons.Hive import HiveButtons
from Buttons.Population import PopulationButtons
from Buttons.Pulsar import PulsarButtons
from helpers.EmojiHelper import Emoji
from helpers import FactionData, Hive
from helpers.GamestateHelper import GamestateHelper
from helpers.PlayerHelper import PlayerHelper
from helpers.Turtugan import Harvester
from helpers.DrawHelper import DrawHelper
from discord.ui import View, Button
import asyncio


def _has_ship(color, sector_ships):
    """A ship that counts for the Act of Aggression; orbitals and monuments do not."""
    return any(color in ship and "orb" not in ship and "mon" not in ship for ship in sector_ships)


MIDAS_SURCHARGE_AT = 7
MIDAS_SURCHARGE = 1


class TurnButtons:

    @staticmethod
    def noOneElsePassed(player, game: GamestateHelper):
        for p2 in game.gamestate["players"]:
            if game.gamestate["players"][p2].get("eliminated"):
                continue
            if game.gamestate["players"][p2].get("passed"):
                return False
        return True

    @staticmethod
    def getFirstPlayer(game: GamestateHelper):
        listHS = [201, 203, 205, 207, 209, 211]
        if game.gamestate["player_count"] > 6:
                listHS = [302,304,306,308,310,312,314,316,318]
        for number in listHS:
            nextPlayer = game.getPlayerFromHSLocation(str(number))
            if nextPlayer is not None and game.gamestate["players"].get(nextPlayer, {}).get("firstPlayer", False):
                return game.gamestate["players"][nextPlayer]
        return None

    @staticmethod
    async def restartTurn(player, game: GamestateHelper, interaction: discord.Interaction):
        try:
            color = player["color"]
            if game.gamestate.get("pre_game") and not game.gamestate["pre_game"].get("started"):
                # the game has not started yet: there is no turn to go back to, and rolling
                # back would undo the setup the pre-game phase is built on
                await interaction.channel.send("The game has not started yet, so there is no turn to restart.")
                return
            await interaction.message.delete()
            if not game.backUpToLastSaveFile():
                view = TurnButtons.getStartTurnButtons(game, player, "dummy")
                await interaction.channel.send("There is no eligible turn-start save, so the current turn remains"
                                               " unchanged.")
                await interaction.channel.send(player["player_name"] + " use buttons to do your turn"
                                               + game.displayPlayerStats(player), view=view)
                return
            game = GamestateHelper(interaction.channel)
            player = game.getPlayerObjectFromColor(color)
            view = TurnButtons.getStartTurnButtons(game, player, "dummy")
            game.saveLastButtonPressed("restart")
            await interaction.channel.send(player['player_name'] + " has chosen to back up to last start of turn.")
            await interaction.channel.send(player["player_name"] + " use buttons to do your turn"
                                           + game.displayPlayerStats(player), view=view)
        except discord.NotFound:
            await interaction.channel.send("Ignoring double press")
            # Avoid a double backup by deleting the message first and doing nothing if it was already deleted

    @staticmethod
    async def endTurn(player, game: GamestateHelper, interaction: discord.Interaction):
        if await HiveButtons.blockPendingLocks(game, interaction, player):
            return
        if player.get("researchOwed", 0) > 0:
            await interaction.channel.send(f"{player['player_name']}, pay the remaining {player['researchOwed']}"
                                           " Science for this research before ending the turn.")
            return
        if player["color"] not in game.gamestate.get("activePlayerColor", []):
            try:
                await interaction.message.delete()
            except discord.NotFound:
                pass
            await interaction.followup.send("That turn has already ended.", ephemeral=True)
            return
        from helpers.CombatHelper import Combat
        from Buttons.Influence import InfluenceButtons
        player.pop("freeTechOffer", None)
        await InfluenceButtons.declinePendingInfluence(game, player, interaction)
        nextPlayer = game.get_next_player(player)
        await game.updateNamesAndOutRimTiles(interaction)
        game.initilizeKey("20MinReminder")
        if nextPlayer is not None and not game.is_everyone_passed():
            TurnButtons.startNewTurn(nextPlayer, game)
            view = TurnButtons.getStartTurnButtons(game, nextPlayer, player["color"])
            game.updatePingTime()
            await interaction.channel.send("## " + game.getPlayerEmoji(nextPlayer) + " started their turn")
            await interaction.channel.send(f"{nextPlayer['player_name']} use buttons to do your turn"
                                           + game.displayPlayerStats(nextPlayer), view=view)
        else:
            view = View()
            role = discord.utils.get(interaction.guild.roles, name=game.game_id)
            msg = f"{role.mention}, all players have passed, you may use this button to start the next round"
            if any([len(Combat.findTilesInConflict(game)) > 0,
                    len(Combat.findUnownedTilesToTakeOver(game)) > 0,
                    len(Combat.findTilesInContention(game)) > 0]):
                if not await Combat.startCombatThreads(game, interaction):
                    return
                msg += " after all battles are resolved"
            view = TurnButtons.endOfRoundButtons(game)
            asyncio.create_task(interaction.channel.send(msg + ".", view=view))
        userN = interaction.user.display_name
        if "username" in player:
            userN =player['username']
        msg = f"End of {userN}'s turn."
        if "lastAction" in player and "detailsOflastAction" in player:
            msg = (f"End of {userN}'s turn. "
                   f"They used their action to {player['lastAction']}. {player['detailsOflastAction']}")
        try:
            await interaction.message.delete()
        except discord.NotFound:
            print(f"Message {interaction.message.id} was already deleted.")
        if "-" in interaction.channel.name:
            thread_name = interaction.channel.name.split("-")[0] + "-bot-map-updates"
            thread = discord.utils.get(interaction.channel.threads, name=thread_name)
            if thread is not None:
                asyncio.create_task(game.showGame(thread, msg))
        # print(f"Total elapsed time for non-update part of endTurn: {elapsed_time:.2f} seconds")

    @staticmethod
    def endOfRoundButtons(game: GamestateHelper):
        """The buttons posted once everyone has passed; both ways of ending a round build them here."""
        view = View()
        view.add_item(Button(label="Put Down Population", style=discord.ButtonStyle.gray,
                             custom_id="startPopDrop"))
        if game.gamestate["player_count"] > 3:
            view.add_item(Button(label="Initiate Diplomatic Relations", style=discord.ButtonStyle.gray,
                                custom_id=f"startDiplomaticRelations"))
        if "minor_species" in game.gamestate and len(game.gamestate["minor_species"]) > 0:
            view.add_item(Button(label="Minor Species Relations", style=discord.ButtonStyle.green,
                                custom_id=f"startMinorRelations"))
        if any(Hive.has_queen(other) for other in game.gamestate["players"].values()):
            view.add_item(Button(label="Hive: Harvest", style=discord.ButtonStyle.gray, custom_id="hiveHarvest"))
        view.add_item(Button(label="Run Upkeep", style=discord.ButtonStyle.blurple, custom_id="runUpkeep"))
        return view

    @staticmethod
    async def passForRound(player, game: GamestateHelper, interaction: discord.Interaction,
                           player_helper: PlayerHelper):
        if await HiveButtons.blockPendingLocks(game, interaction, player):
            return
        if player.get("researchOwed", 0) > 0:
            await interaction.channel.send(f"{player['player_name']}, pay the remaining {player['researchOwed']}"
                                           " Science for this research before passing.")
            return
        from helpers.CombatHelper import Combat
        player_helper.stats["allianceLeaveClosed"] = True
        game.update_player(player_helper)
        # Alliance FAQ: Act of Aggression against a former Ally counts at the end of
        # your Action or Turn, so Passing must check it too, not just finishAction.
        await TurnButtons.checkTraitor(game, player, interaction, player_helper)
        if player.get("passed"):
            await interaction.channel.send(f"{player['player_name']} passed on their reaction window.")
        else:

            if TurnButtons.noOneElsePassed(player, game):
                gain = 1 if FactionData.has(player, "all_that_glitters") else 2
                player_helper.adjust_money(gain)
                ability = "All That Glitters: " if FactionData.has(player, "all_that_glitters") else ""
                await interaction.channel.send(f"{ability}{player['player_name']} you gained {gain} money"
                                               " and the first player marker for next round for passing first.")
                player_helper.setFirstPlayer(True)
                for p2 in game.gamestate["players"]:
                    if game.gamestate["players"][p2]["color"] == player["color"]:
                        continue
                    if game.gamestate["players"][p2].get("eliminated"):
                        continue
                    player_helper2 = PlayerHelper(p2, game.gamestate["players"][p2])
                    player_helper2.setFirstPlayer(False)
                    game.update_player(player_helper2)
            else:
                await interaction.channel.send(f"{player['player_name']} passed.")
        player_helper.stats.pop("midasBoost", None)
        player_helper.passTurn(True)
        game.update_player(player_helper)
        nextPlayer = game.get_next_player(player)
        game.addToPassOrder(player["player_name"])
        sendPermaPassButton = False
        if nextPlayer is not None and not game.is_everyone_passed():
            TurnButtons.startNewTurn(nextPlayer, game)
            view = TurnButtons.getStartTurnButtons(game, nextPlayer, player["color"])
            game.updatePingTime()
            await interaction.channel.send("## " + game.getPlayerEmoji(nextPlayer) + " started their turn")
            await interaction.channel.send(nextPlayer["player_name"] + " use buttons to do your turn"
                                           + game.displayPlayerStats(nextPlayer), view=view)
            sendPermaPassButton = True
            
        else:
            view = View()
            role = discord.utils.get(interaction.guild.roles, name=game.game_id)
            msg = f"{role.mention}, all players have passed, you may use this button to start the next round"
            if any([len(Combat.findTilesInConflict(game)) > 0,
                    len(Combat.findUnownedTilesToTakeOver(game)) > 0,
                    len(Combat.findTilesInContention(game)) > 0]):
                if not await Combat.startCombatThreads(game, interaction):
                    return
                msg += " after all battles are resolved"
            view = TurnButtons.endOfRoundButtons(game)
            await interaction.channel.send(msg + ".", view=view)
        await game.updateNamesAndOutRimTiles(interaction)  # fills in 'username' for old saves
        msg2 = f"{player['username']} Passed"
        await interaction.message.delete()
        if "-" in interaction.channel.name:
            thread_name = interaction.channel.name.split("-")[0] + "-bot-map-updates"
            thread = discord.utils.get(interaction.channel.threads, name=thread_name)
            if thread is not None:
                asyncio.create_task(thread.send(msg2))
        if sendPermaPassButton:
            view2 = View()
            view2.add_item(Button(label="Pass Unless Someone Attacks You",
                                  style=discord.ButtonStyle.green, custom_id="permanentlyPass"))
            await interaction.followup.send(interaction.user.mention + " you may use this button to pass on reactions"
                                            " unless someone invades your systems.", view=view2, ephemeral=True)

    @staticmethod
    async def permanentlyPass(player, game: GamestateHelper, interaction:
                              discord.Interaction, player_helper: PlayerHelper):
        player_helper.stats["allianceLeaveClosed"] = True
        player_helper.permanentlyPassTurn(True)
        game.update_player(player_helper)
        await interaction.followup.send("You passed on reactions as long as noone attacks you", ephemeral=True)

    @staticmethod
    async def tradeAtRatio(game: GamestateHelper, player, player_helper: PlayerHelper,
                           interaction: discord.Interaction,  buttonID: str):
        resource_type = buttonID.split("_")[1]
        resource_type2 = buttonID.split("_")[2]
        trade_value = FactionData.trade_value(player, resource_type)
        if trade_value > player[resource_type]:
            await interaction.channel.send(f"{player['player_name']} does not have enough {resource_type} to trade.")
            return
        msg = player_helper.adjust_resource(resource_type, -trade_value)
        msg2 = player_helper.adjust_resource(resource_type2, 1)
        game.update_player(player_helper)
        await interaction.channel.send(msg)
        await interaction.channel.send(msg2)

    @staticmethod
    async def offerBankruptcyResolution(interaction: discord.Interaction, p1: PlayerHelper):
        view = View()
        view.add_item(Button(label="Remove Control of A Sector", style=discord.ButtonStyle.blurple,
                             custom_id=f"FCID{p1.stats['color']}_removeInfluenceStart"))
        for resource_type, button_style in [("materials", discord.ButtonStyle.gray),
                                            ("science", discord.ButtonStyle.gray)]:
            trade_value = FactionData.trade_value(p1.stats, resource_type)
            if p1.stats[resource_type] >= trade_value:
                view.add_item(Button(label=f"Trade {trade_value} {resource_type.capitalize()}",
                                     style=button_style,
                                     custom_id=f"FCID{p1.stats['color']}_tradeAtRatio_{resource_type}_money"))
        if p1.stats["colony_ships"] > 0 and FactionData.has(p1.stats, "colony_ship_resources"):
            emojiC = Emoji.getEmojiByName("colony_ship")
            view.add_item(Button(label="Get 1 Money", style=discord.ButtonStyle.red, emoji=emojiC,
                                 custom_id=f"FCID{p1.stats['color']}_magColShipForResource_money"))
        view.add_item(Button(label="Done Resolving", style=discord.ButtonStyle.red,
                             custom_id=f"FCID{p1.stats['color']}_deleteMsg"))
        message = (f"It appears that {p1.name} would be bankrupt (negative money). "
                   f"They currently have {p1.stats['money']} money and will get {p1.money_income()} in income, "
                   f"but they owe {p1.upkeepCosts()} money. "
                   "Please adjust the money or systems controlled so that upkeep"
                   " can be run without the player entering negative money")
        await interaction.channel.send(message, view=view)

    @staticmethod
    async def readyForUpkeep(game: GamestateHelper, player, interaction: discord.Interaction, p1: PlayerHelper):
        if await HiveButtons.blockPendingLocks(game, interaction, player):
            return
        from Buttons.Influence import InfluenceButtons
        color = player["color"]
        pending = InfluenceButtons.pendingInfluence(game, player)
        if pending:
            await interaction.channel.send(
                f"{player['player_name']} must first place or decline the influence disc in "
                f"{', '.join(pending)} before marking ready for upkeep. "
                "Use the buttons in that sector's thread.")
            return
        game.removeFromKey("peopleToCheckWith", color)
        if p1.checkBankrupt():
            await TurnButtons.offerBankruptcyResolution(interaction, p1)
        # A ship due back from a Black Hole is still in play.
        if not (player["owned_tiles"] or player.get("blackHoleReturn")
                or any(_has_ship(color, tile.get("player_ships", [])) for tile in game.gamestate["board"].values())):
            await InfluenceButtons.offerElimination(interaction.channel, player, "you have no ships and no sectors "
                                                    "left after combat, so you are eliminated.")
        msg = f"{player['player_name']} has marked themselves as ready for upkeep."
        if len(game.gamestate["peopleToCheckWith"]) > 0:
            msg += " Still waiting on the following factions to press the ready for upkeep button:\n"
            for color2 in game.gamestate["peopleToCheckWith"]:
                p2 = game.getPlayerObjectFromColor(color2)
                msg += p2["player_name"]+"\n"
            await interaction.channel.send(msg)
        else:
            view = View()
            view.add_item(Button(label="Run Upkeep", style=discord.ButtonStyle.blurple, custom_id="runUpkeep"))
            msg += " Everyone is now ready for upkeep, please press the button"
            await interaction.channel.send(msg, view=view)

    @staticmethod
    async def runUpkeep(game: GamestateHelper, interaction: discord.Interaction):
        if await HiveButtons.blockPendingLocks(game, interaction):
            return
        from helpers.CombatHelper import Combat
        from Buttons.DiscoveryTile import DiscoveryTileButtons
        # Upkeep clears every pass, so this stops a stale or queued second press from running another round.
        if not game.is_everyone_passed():
            await interaction.channel.send("Not everyone has passed, so upkeep has already run or can't run yet.")
            return
        if not await Combat.validateCombatPlayers(game, interaction.channel):
            return
        if len(Combat.findTilesInConflict(game)) > 0:
            await interaction.channel.send("It appears some tiles are still in conflict. "
                                           "Please resolve them before running upkeep")
            return
        if "peopleToCheckWith" in game.gamestate and len(game.gamestate["peopleToCheckWith"]) > 0:
            msg = " Still waiting on the following players to hit the ready for upkeep button:\n"
            for color2 in game.gamestate["peopleToCheckWith"]:
                p2 = game.getPlayerObjectFromColor(color2)
                msg += p2["player_name"]+"\n"
            await interaction.channel.send(msg)
            return
        pending = game.gamestate.get("influenceOffers", {})
        if pending:
            msg = (" Some influence discs still have to be placed or declined in the Combat Phase:\n")
            for pos, offer in pending.items():
                msg += f"Tile {pos}: {', '.join(offer['colors'])}\n"
            await interaction.channel.send(msg)
            return
        harvesting = [player for player in game.gamestate["players"].values()
                      if player.get("hiveHarvest") and not player.get("eliminated")]
        if harvesting:
            msg = " The Hive must finish Harvesting before upkeep can run:\n"
            for player in harvesting:
                msg += f"{player['player_name']} is Harvesting {game.get_tile_label(player['hiveHarvest'])}\n"
            await interaction.channel.send(msg)
            return
        # The Combat Phase ends here, so no Discovery Tile answer may wait for the next round's tech draw.
        await Combat.settleDiscoveryTiles(game, interaction.channel, force=True)
        await DiscoveryTileButtons.reofferPendingPrompts(game, interaction.channel)
        claims = Combat.pendingDiscoveryClaims(game)
        choices = DiscoveryTileButtons.pendingDiscChoices(game)
        resolutions = game.gamestate.get("pendingDiscoveryResolutions", {})
        if claims or choices or resolutions:
            msg = " Discovery tiles still have to be claimed or chosen before upkeep can run:\n"
            for pos in claims:
                color = Combat.discoveryClaimant(game, pos)
                msg += f"Tile {pos}: {game.getPlayerObjectFromColor(color)['player_name']}\n"
            for pos in choices:
                msg += f"Tile {pos}: the Atlantians still have to choose between the two tiles they drew\n"
            for pos, color in resolutions.items():
                msg += f"Tile {pos}: {game.getPlayerObjectFromColor(color)['player_name']} must resolve the discovery tile\n"
            await interaction.channel.send(msg)
            return
        round_num = game.gamestate.get("roundNum", 0)
        if any(FactionData.has(player, "harvester")
               for player in game.gamestate["players"].values()
               if not player.get("eliminated")):
            if game.gamestate.get("harvester_upkeep_started_round") != round_num:
                game.gamestate["harvester_upkeep_started_round"] = round_num
                for player in game.gamestate["players"].values():
                    if FactionData.has(player, "harvester") and not player.get("eliminated"):
                        player["harvester_placements"] = []
                        player["harvester_upkeep_started_round"] = round_num
                        player.pop("harvester_upkeep_allocated_round", None)
                game.update()
                for player in game.gamestate["players"].values():
                    if FactionData.has(player, "harvester") and not player.get("eliminated"):
                        await HarvesterButtons.startPlace(game, player, interaction)
                return
            pending = [player for player in game.gamestate["players"].values()
                       if FactionData.has(player, "harvester") and not player.get("eliminated")
                       and player.get("harvester_upkeep_allocated_round") != round_num]
            if pending:
                await interaction.channel.send("Waiting for Harvester allocations from: "
                                               + ", ".join(player["player_name"] for player in pending) + ".")
                for player in pending:
                    await HarvesterButtons.startPlace(game, player, interaction)
                return
        for player in game.gamestate["players"]:
            if game.gamestate["players"][player].get("eliminated"):
                continue
            p1 = PlayerHelper(player, game.get_player(player))
            harvested = Harvester.produce(game, p1.stats)
            if harvested:
                await interaction.channel.send(f"{p1.stats['player_name']}'s Harvesters produced "
                                               f"{', '.join(harvested)}.")
            if p1.checkBankrupt():
                await TurnButtons.offerBankruptcyResolution(interaction, p1)
                return
        if "actions" in interaction.channel.name:
            for thread in interaction.channel.threads:
                if "Round" in thread.name:
                    asyncio.create_task(thread.edit(archived=True))
        await game.upkeep(interaction)
        drawing = DrawHelper(game.gamestate)
        game.saveEndRound()
        if game.gamestate["roundNum"] < 9:
            await interaction.channel.send(f"Tech Available At Start Of Round {game.gamestate['roundNum']}",
                                           file=await asyncio.to_thread(drawing.show_available_techs))
            nextPlayer = TurnButtons.getFirstPlayer(game)
            if nextPlayer is not None:
                TurnButtons.startNewTurn(nextPlayer, game)
                view = TurnButtons.getStartTurnButtons(game, nextPlayer, "dummy")
                game.updatePingTime()
                await interaction.channel.send("## " + game.getPlayerEmoji(nextPlayer) + " started their turn")
                message = (f"{nextPlayer['player_name']} use buttons to do the first turn of the round" +
                           game.displayPlayerStats(nextPlayer))
                await interaction.channel.send(message, view=view)
            else:
                await interaction.channel.send("Could not find first player, someone run /player start_turn")
        else:
            view = View()
            view.add_item(Button(label="Declare Winner", style=discord.ButtonStyle.blurple, custom_id="FCIDdummy_declareWinner"))
            await interaction.channel.send("It seems like the game should be ended, "
                                           "hit this button to reveal the winner.", view=view)
        asyncio.create_task(game.showUpdate(f"Start of round {str(game.gamestate['roundNum'])}", interaction))


    @staticmethod
    async def showReputation(game: GamestateHelper, interaction: discord.Interaction, player):
        msg = f"{interaction.user.mention} Your reputation tiles hold the following values: "
        for reputation in player["reputation_track"]:
            if reputation != "mixed" and reputation != "amb" and isinstance(reputation, int):
                msg += str(reputation) + " "

        await interaction.followup.send(msg, ephemeral=True)

    @staticmethod
    async def send_files(interaction, files, view, ephemeralStatus):
        for file in files:
            message = await interaction.followup.send(file=file, ephemeral=ephemeralStatus, view=view)
            image_url = message.attachments[0].url
            button = discord.ui.Button(label="View Full Image", url=image_url)
            view = discord.ui.View()
            view.add_item(button)
            await interaction.followup.send(view=view, ephemeral=ephemeralStatus)

    @staticmethod
    async def send_file(interaction, file):
        await interaction.followup.send(file=file, ephemeral=True)

    @staticmethod
    async def showGame(game: GamestateHelper, interaction: discord.Interaction):
        await game.updateNamesAndOutRimTiles(interaction)
        await TurnButtons.showGameAsync(game, interaction, True)

    @staticmethod
    async def showGameAsync(game: GamestateHelper, interaction: discord.Interaction, ephemeralStatus):
        drawing = DrawHelper(game.gamestate)
        map = await asyncio.to_thread(drawing.show_game)
        view = View()
        button = Button(label="Show Game", style=discord.ButtonStyle.blurple, custom_id="showGame")
        view.add_item(button)
        view.add_item(Button(label="Show Reputation", style=discord.ButtonStyle.gray, custom_id="showReputation"))
        await TurnButtons.send_files(interaction, [map], view, ephemeralStatus)

    @staticmethod
    def startNewTurn(player, game: GamestateHelper):
        """Open Alliance leaving until the player takes an action or passes."""
        player["allianceLeaveClosed"] = False
        player.pop("actionFinished", None)
        player.pop("gnatsUsed", None)
        game.gamestate["activePlayerColor"] = [player["color"]]
        game.update()

    @staticmethod
    def getStartTurnButtons(game: GamestateHelper, p1, lastPlayerColor):
        view = View()
        player = p1
        player_helper = PlayerHelper(game.getPlayersID(player), player)
        number_passed = 0
        ordinal = lambda n: "tsnrhtdd"[(n//10%10!=1)*(n%10<4)*n%10::4]  # noqa
        for p2 in game.gamestate["players"]:
            if game.gamestate["players"][p2].get("passed"):
                number_passed += 1
        if player["influence_discs"] != 0:
            if p1.get("passed"):
                view.add_item(Button(label="Build (1)", style=discord.ButtonStyle.green,
                                     custom_id=f"FCID{player['color']}_startBuild"))
                view.add_item(Button(label="Upgrade (1)", style=discord.ButtonStyle.blurple,
                                     custom_id=f"FCID{player['color']}_startUpgrade"))
                view.add_item(Button(label="Move (1)", style=discord.ButtonStyle.green,
                                     custom_id=f"FCID{player['color']}_startMove"))
                view.add_item(Button(label="Pass On Reaction", style=discord.ButtonStyle.red,
                                     custom_id=f"FCID{p1['color']}_passForRound"))
            else:
                if len(ExploreButtons.getTilesToExplore(game, player)) > 0:
                    view.add_item(Button(label=f"Explore ({p1['explore_apt']})", style=discord.ButtonStyle.green,
                                         custom_id=f"FCID{player['color']}_startExplore"))
                view.add_item(Button(label=f"Research ({p1['research_apt']})", style=discord.ButtonStyle.blurple,
                                     custom_id=f"FCID{player['color']}_startResearch"))
                view.add_item(Button(label=f"Build ({p1['build_apt']})", style=discord.ButtonStyle.green,
                                     custom_id=f"FCID{player['color']}_startBuild"))
                view.add_item(Button(label=f"Upgrade ({p1['upgrade_apt']})", style=discord.ButtonStyle.blurple,
                                     custom_id=f"FCID{player['color']}_startUpgrade"))
                view.add_item(Button(label=f"Move ({p1['move_apt']})", style=discord.ButtonStyle.green,
                                     custom_id=f"FCID{player['color']}_startMove"))
                view.add_item(Button(label=f"Influence ({p1['influence_apt']})", style=discord.ButtonStyle.gray,
                                     custom_id=f"FCID{player['color']}_startInfluence"))
                view.add_item(Button(label=f"Pass ({number_passed + 1}{ordinal(number_passed + 1)})",
                                     style=discord.ButtonStyle.red, custom_id=f"FCID{p1['color']}_passForRound"))
                if FactionData.has(p1, "midas_touch"):
                    view.add_item(Button(label="Midas Touch", style=discord.ButtonStyle.blurple,
                                         custom_id=f"FCID{p1['color']}_midasTouch"))
        else:
            if p1.get("passed"):
                view.add_item(Button(label="Pass On Reaction", style=discord.ButtonStyle.red,
                                     custom_id=f"FCID{p1['color']}_passForRound"))
            else:
                view.add_item(Button(label=f"Pass ({number_passed + 1}{ordinal(number_passed + 1)})",
                                     style=discord.ButtonStyle.red, custom_id=f"FCID{p1['color']}_passForRound"))
        if not p1.get("passed"):
            pulsarView = PulsarButtons.findPulsarOptions(game, p1)
            for child in pulsarView.children:
                view.add_item(child)
        view.add_item(Button(label="Show Game", style=discord.ButtonStyle.gray, custom_id="showGame"))
        view.add_item(Button(label="Show Reputation", style=discord.ButtonStyle.gray, custom_id="showReputation"))
        if p1["colony_ships"] > 0 and FactionData.has(p1, "colony_ship_resources"):
            emojiC = Emoji.getEmojiByName("colony_ship")
            view.add_item(Button(label="Get 1 Science", style=discord.ButtonStyle.red, emoji=emojiC,
                                 custom_id=f"FCID{player['color']}_magColShipForResource_science"))
            view.add_item(Button(label="Get 1 Money", style=discord.ButtonStyle.green, emoji=emojiC,
                                 custom_id=f"FCID{player['color']}_magColShipForResource_money"))
            view.add_item(Button(label="Get 1 Material", style=discord.ButtonStyle.blurple, emoji=emojiC,
                                 custom_id=f"FCID{p1['color']}_magColShipForResource_materials"))
        if len(PopulationButtons.findEmptyPopulation(game, p1)) > 0 and p1["colony_ships"] > 0:
            view.add_item(Button(label="Put Down Population", style=discord.ButtonStyle.gray,
                                 custom_id=f"FCID{p1['color']}_startPopDrop"))
        blackView = BlackHoleButtons.getBlackHoleShips(game, player)
        for child in blackView.children:
            view.add_item(child)
        if all([game.gamestate["player_count"] > 3, not player_helper.isTraitor(),
                len(DiplomaticRelationsButtons.getPlayersWithWhichDiplomatcRelationsCanBeFormed(game, player)) > 0]):
            view.add_item(Button(label="Initiate Diplomatic Relations", style=discord.ButtonStyle.gray,
                                 custom_id=f"FCID{p1['color']}_startDiplomaticRelations"))
        if (not player_helper.isTraitor() and not FactionData.has(p1, "pest")
                and len(game.gamestate.get("minor_species", [])) > 0):
            view.add_item(Button(label="Minor Species Relations", style=discord.ButtonStyle.green,
                                 custom_id=f"FCID{p1['color']}_startMinorRelations"))
        AllianceButtons.addAllianceButtons(view, game, player)
        if game.getNumberOfSaveFiles() > 0:
            view.add_item(Button(label="Undo Last Turn", style=discord.ButtonStyle.red,
                                 custom_id=f"FCID{lastPlayerColor}_undoLastTurn"))
        return view

    @staticmethod
    async def magColShipForResource(game: GamestateHelper, interaction: discord.Interaction,
                                    player, buttonID, player_helper: PlayerHelper):
        resource = buttonID.split("_")[1]
        if player["colony_ships"] < 1:
            await interaction.followup.send("You do not have enough color ships for this.")
            return
        ships = player_helper.adjust_colony_ships(1)
        message = (f"{player['player_name']} exhausted 1 colony ship to get 1 {resource}. "
                   f"They have {ships} colony ship{'s' if ships == 1 else ''} left."
                   + player_helper.adjust_resource(resource, 1))
        await interaction.channel.send(message)
        game.update_player(player_helper)

    @staticmethod
    async def magColShipForSpentResource(game: GamestateHelper, interaction: discord.Interaction,
                                         player, buttonID, player_helper: PlayerHelper):
        resource = buttonID.split("_")[1]
        if resource == "science" and "researchOwed" in player:
            if int(player["researchOwed"]) <= 0:
                await interaction.followup.send("That research cost is already fully paid.", ephemeral=True)
                return
        if player["colony_ships"] < 1:
            await interaction.followup.send("You do not have enough color ships for this.")
            return
        ships = player_helper.adjust_colony_ships(1)
        message = (f"{player['player_name']} exhausted 1 colony ship to get and then immediately spend 1 {resource}. "
                   f"They have {ships} colony ship{'s' if ships == 1 else ''} left.")
        if resource == "science" and "researchOwed" in player:
            owed = int(player["researchOwed"]) - 1
            player_helper.stats["researchOwed"] = owed
            message += (" Research cost paid in full." if owed == 0
                        else f" {owed} Science still owed for this research.")
        await interaction.channel.send(message)
        game.update_player(player_helper)

    @staticmethod
    def midas_touch_cost(player, action):
        costs = FactionData.of(player).get("midas_touch_costs", {})
        surcharge = MIDAS_SURCHARGE if player["influence_discs"] <= MIDAS_SURCHARGE_AT else 0
        return costs.get(action, 0) + surcharge

    @staticmethod
    async def midasTouch(player, game: GamestateHelper, interaction: discord.Interaction):
        """Legion of Midas: pay gold before an action for one more activation of that action."""
        if not FactionData.has(player, "midas_touch") or player.get("passed"):
            await interaction.followup.send("Midas Touch is not available now.", ephemeral=True)
            return
        if player.get("midasBoost"):
            await interaction.followup.send("You already paid for an extra activation this action.", ephemeral=True)
            return
        costs = FactionData.of(player).get("midas_touch_costs", {})
        view = View()
        for action in costs:
            if action == "explore" and not ExploreButtons.getTilesToExplore(game, player):
                continue
            cost = TurnButtons.midas_touch_cost(player, action)
            if player["money"] >= cost:
                view.add_item(Button(label=f"{action.capitalize()} (+1 activation, {cost} money)",
                                     style=discord.ButtonStyle.blurple,
                                     custom_id=f"FCID{player['color']}_midasAction_{action}"))
        if not view.children:
            await interaction.followup.send("You do not have enough money for Midas Touch.", ephemeral=True)
            return
        view.add_item(Button(label="Not now", style=discord.ButtonStyle.gray,
                             custom_id=f"FCID{player['color']}_midasCancel"))
        await interaction.message.delete()
        await interaction.channel.send(f"{player['player_name']}, choose the action to extend with Midas Touch."
                                       f" Each costs 1 more while you have 7 or fewer action disks.", view=view)

    @staticmethod
    async def midasCancel(player, game: GamestateHelper, interaction: discord.Interaction):
        await interaction.message.delete()
        view = TurnButtons.getStartTurnButtons(game, player, "dummy")
        await interaction.channel.send(player["player_name"] + " use buttons to do your turn"
                                       + game.displayPlayerStats(player), view=view)

    @staticmethod
    async def midasAction(player, game: GamestateHelper, interaction: discord.Interaction, buttonID: str):
        from Buttons.Build import BuildButtons
        from Buttons.Explore import ExploreButtons
        from Buttons.Influence import InfluenceButtons
        from Buttons.Move import MoveButtons
        from Buttons.Research import ResearchButtons
        from Buttons.Upgrade import UpgradeButtons
        action = buttonID.split("_")[1]
        if action not in FactionData.of(player).get("midas_touch_costs", {}):
            await interaction.followup.send("Unknown action for Midas Touch.", ephemeral=True)
            return
        if player.get("midasBoost"):
            await interaction.followup.send("You already paid for an extra activation this action.", ephemeral=True)
            return
        cost = TurnButtons.midas_touch_cost(player, action)
        if player["money"] < cost:
            await interaction.followup.send("You do not have enough money for Midas Touch.", ephemeral=True)
            return
        # The paid action starts a turn like any other: undo must return to this point.
        game.updateSaveFile()
        player_helper = PlayerHelper(game.get_player_from_color(player["color"]), player)
        player_helper.adjust_money(-cost)
        player_helper.stats["midasBoost"] = action
        game.update_player(player_helper)
        await interaction.channel.send(f"{player['player_name']} paid {cost} money for Midas Touch:"
                                       f" +1 {action.capitalize()} activation.")
        if action == "explore":
            await ExploreButtons.startExplore(game, player, player_helper, interaction, "startExplore")
        elif action == "research":
            await ResearchButtons.startResearch(game, player, player_helper, interaction, True)
        elif action == "upgrade":
            await UpgradeButtons.startUpgrade(game, player, interaction, True, "dummy", "dum")
        elif action == "build":
            await BuildButtons.startBuild(game, player, interaction, "startBuild", player_helper)
        elif action == "move":
            await MoveButtons.startMove(game, player, interaction, "startMove", True)
        else:
            await InfluenceButtons.startInfluence(game, player, interaction)

    @staticmethod
    def gnatsBlocker(game: GamestateHelper, player, action: str):
        """Why the extra Gnats Build or Move cannot be taken now, or None when it can."""
        from Buttons.Move import MoveButtons
        from helpers.ShipHelper import PlayerShip
        if action == "move":
            if not MoveButtons.getListOfUnpinnedShipTiles(game, player, "int"):
                return "you have no Interceptor that can move"
            return None
        if player["ship_stock"][0] < 1:
            return "you have no Interceptor left in your ship stock"
        orbitals = [pos for pos in game.get_owned_tiles(player)
                    if f"{player['color']}-orb" in game.gamestate["board"][pos]["player_ships"]]
        if not orbitals:
            return "you have no sector with an Orbital to build in"
        if PlayerHelper.build_budget(player) < PlayerShip(player, "int", orbitals[0]).cost:
            return "you cannot afford an Interceptor"
        return None

    @staticmethod
    async def gnatsAction(player, game: GamestateHelper, interaction: discord.Interaction, customID: str,
                          player_helper: PlayerHelper):
        """Gnats: one extra Build or Move activation after a regular action, for an Interceptor only.

        It reuses the single free Pulsar build / discovery move, with the Interceptor filter in the flow."""
        from Buttons.Build import BuildButtons
        from Buttons.Move import MoveButtons
        action = customID.split("_")[1]
        if (not FactionData.has(player, "gnats") or player.get("passed") or player.get("gnatsUsed")
                or action not in ("build", "move")):
            await interaction.followup.send("The extra Gnats activation is not available.", ephemeral=True)
            return
        blocker = TurnButtons.gnatsBlocker(game, player, action)
        if blocker:
            await interaction.followup.send(f"No extra Gnats {action}: {blocker}.", ephemeral=True)
            return
        player_helper.stats["gnatsUsed"] = True
        player_helper.stats.pop("actionFinished", None)
        player_helper.stats["pulsarMove" if action == "move" else "pulsarBuild"] = True
        player_helper.stats["gnatsBuild"] = action == "build"
        game.update_player(player_helper)
        await interaction.message.delete()
        await interaction.channel.send(f"{player['player_name']} takes the extra Gnats {action} activation"
                                       " (Interceptors only).")
        if action == "build":
            await BuildButtons.startBuild(game, player, interaction, "startBuild2", player_helper)
        else:
            await MoveButtons.startMove(game, player, interaction, "startMove_8_int", False)

    @staticmethod
    async def undoLastTurn(player, game: GamestateHelper, interaction: discord.Interaction):
        view = View()
        await interaction.message.delete()
        view.add_item(Button(label="Undo Last Turn", style=discord.ButtonStyle.red, custom_id="restartTurn"))
        view.add_item(Button(label="Delete This Message", style=discord.ButtonStyle.gray, custom_id="deleteMsg"))
        await interaction.channel.send("Please confirm you want to undo the last turn. "
                                       "The person who took the last turn should be the one pressing this button",
                                       view=view)

    @staticmethod
    async def checkTraitor(game: GamestateHelper, player, interaction: discord.Interaction, player_helper: PlayerHelper):
        related = [tile.split("-")[2] for tile in player["reputation_track"]
                   if isinstance(tile, str) and "-" in tile and "minor" not in tile]
        # Alliance FAQ: aggression against a former Ally makes you the Traitor even without
        # Relations, but only once per former Ally, so it cannot later take the card back.
        former_allies = [p["color"] for p in game.gamestate["players"].values()
                         if game.isFormerAlly(player["color"], p["color"])
                         and p["color"] not in player.get("aggressedFormerAllies", [])]
        for destination in game.gamestate["board"]:
            sector_ships = game.gamestate["board"][destination].get("player_ships", [])
            player_present = _has_ship(player["color"], sector_ships)
            player_controls = destination in player["owned_tiles"]
            if not player_present and not player_controls:
                continue
            for color in list(dict.fromkeys(related + former_allies)):
                if game.areAllied(player["color"], color):
                    continue
                p2 = game.getPlayerObjectFromColor(color)
                other_present = _has_ship(color, sector_ships)
                former_ally = color in former_allies
                aggression = player_present and (destination in p2["owned_tiles"] or other_present)
                if not (aggression or (former_ally and player_controls and other_present)):
                    continue
                if color in related:
                    await DiplomaticRelationsButtons.breakRelationsWith(game, player, p2, interaction)
                    related.remove(color)
                if former_ally:
                    player_helper.stats.setdefault("aggressedFormerAllies", []).append(color)
                    former_allies.remove(color)
                game.makeEveryoneNotTraitor()
                player_helper.setTraitor(True)
                game.update_player(player_helper)
                await interaction.channel.send(f"{player['player_name']}, your Act of Aggression against "
                                               f"{p2['player_name']} makes you the Traitor.")

    @staticmethod
    async def finishAction(player, game: GamestateHelper, interaction: discord.Interaction,
                           player_helper: PlayerHelper):
        if await HiveButtons.blockPendingLocks(game, interaction, player):
            return
        if player.get("researchOwed", 0) > 0:
            await interaction.channel.send(f"{player['player_name']}, pay the remaining {player['researchOwed']}"
                                           " Science for this research before finishing the action.")
            return
        player_helper.stats.pop("pulsarBuild", None)
        player_helper.stats.pop("pulsarUpgrade", None)
        if interaction.message is not None:
            try:
                await interaction.message.delete()
            except discord.NotFound:
                print(f"Message {interaction.message.id} was already deleted.")
        if player.get("actionFinished"):
            await interaction.followup.send("That action has already finished. Use the End Turn prompt.",
                                            ephemeral=True)
            return
        if player_helper.stats.pop("upgradeUnpaid", False):
            # returning Ship Parts is an Upgrade Action too, even when no new part is placed
            player_helper.spend_influence_on_action("upgrade")
            player_helper.specifyDetailsOfAction("Only removed Ship Parts.")
        player_helper.stats["actionFinished"] = True
        player_helper.stats["upgradeActionActive"] = False
        player_helper.stats["moveActionActive"] = False
        player_helper.stats["allianceLeaveClosed"] = True
        player_helper.stats.pop("influenceActionActive", None)
        player_helper.stats.pop("influenceActionUsed", None)
        player_helper.stats.pop("influenceActionReturned", None)
        player_helper.stats.pop("influenceActionSectors", None)
        player_helper.stats.pop("influenceColonyShipsRefreshed", None)
        if FactionData.has(player, "phase_technology"):
            player_helper.stats.pop("phaseBuildsThisAction", None)
            player_helper.stats.pop("phaseSwappedThisAction", None)
        for key in ("midasBoost", "gnatsBuild", "infinitePossibilitiesUsed", "battleFocusUsed",
                    "armadaBuiltClasses", "armadaMoves", "adaptiveUndo", "upgradeUndo", "infiniteUpgradeReturn", "infiniteUpgradeAvailable",
                    "researchUpgrade", "researchOwed", "freeTechOffer", "exploreFinishMessage", "upgradeActionLimit"):
            player_helper.stats.pop(key, None)
        game.update_player(player_helper)
        await TurnButtons.checkTraitor(game, player, interaction, player_helper)
        view = View()
        view.add_item(Button(label="End Turn", style=discord.ButtonStyle.red,
                             custom_id=f"FCID{player['color']}_endTurn"))
        if FactionData.has(player, "gnats") and not player.get("passed") and not player.get("gnatsUsed"):
            for action in ("Build", "Move"):
                if TurnButtons.gnatsBlocker(game, player, action.lower()):
                    continue
                view.add_item(Button(label=f"Gnats: extra {action} (Interceptor)", style=discord.ButtonStyle.green,
                                     custom_id=f"FCID{player['color']}_gnatsAction_{action.lower()}"))
        if len(PopulationButtons.findEmptyPopulation(game, player)) > 0 and player["colony_ships"] > 0:
            view.add_item(Button(label="Put Down Population", style=discord.ButtonStyle.gray,
                                 custom_id=f"FCID{player['color']}_startPopDrop"))
        if player["colony_ships"] > 0 and FactionData.has(player, "colony_ship_resources"):
            emojiC = Emoji.getEmojiByName("colony_ship")
            view.add_item(Button(label="Get 1 Science", style=discord.ButtonStyle.red, emoji=emojiC,
                                 custom_id=f"FCID{player['color']}_magColShipForResource_science"))
            view.add_item(Button(label="Get 1 Money", style=discord.ButtonStyle.green, emoji=emojiC,
                                 custom_id=f"FCID{player['color']}_magColShipForResource_money"))
            view.add_item(Button(label="Get 1 Material", style=discord.ButtonStyle.blurple, emoji=emojiC,
                                 custom_id=f"FCID{player['color']}_magColShipForResource_materials"))
        if all([game.gamestate["player_count"] > 3,
                not player_helper.isTraitor(),
                len(DiplomaticRelationsButtons.getPlayersWithWhichDiplomatcRelationsCanBeFormed(game, player)) > 0]):
            view.add_item(Button(label="Initiate Diplomatic Relations", style=discord.ButtonStyle.gray,
                                 custom_id=f"FCID{player['color']}_startDiplomaticRelations"))
        if "minor_species" in game.gamestate:
            if all([not player_helper.isTraitor(), not FactionData.has(player, "pest"),
                    len(game.gamestate["minor_species"]) > 0]):
                view.add_item(Button(label="Minor Species Relations", style=discord.ButtonStyle.green,
                                     custom_id=f"FCID{player['color']}_startMinorRelations"))
        AllianceButtons.addAllianceButtons(view, game, player)
        view.add_item(Button(label="Restart Turn", style=discord.ButtonStyle.gray,
                             custom_id=f"FCID{player['color']}_restartTurn"))
        await interaction.channel.send(f"Colony ships available: {player['colony_ships']}\n"
                                       "Do any end of turn abilities and then end your turn.", view=view)
        game.initilizeKey("20MinReminder")
        game.addToKey("20MinReminder",player["color"])
