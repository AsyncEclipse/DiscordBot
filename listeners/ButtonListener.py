import asyncio
from datetime import datetime
import config
import discord
from discord.ext import commands
from Buttons.BlackHole import BlackHoleButtons
from Buttons.Build import BuildButtons
from Buttons.Alliance import AllianceButtons
from Buttons.DiplomaticRelations import DiplomaticRelationsButtons
from Buttons.DiscoveryTile import DiscoveryTileButtons
from Buttons.Draft import DraftButtons
from Buttons.Explore import ExploreButtons
from Buttons.FactionSheet import FactionSheet
from Buttons.Harvester import HarvesterButtons
from Buttons.Hive import HiveButtons
from Buttons.Influence import InfluenceButtons
from Buttons.Move import MoveButtons
from Buttons.Population import PopulationButtons
from Buttons.PreGame import PreGameButtons
from Buttons.Pulsar import PulsarButtons
from Buttons.Research import ResearchButtons
from Buttons.Shrine import ShrineButtons
from Buttons.Turn import TurnButtons
from Buttons.Upgrade import UpgradeButtons
from helpers import FactionData
from helpers.CombatHelper import Combat
from helpers.GameLock import game_lock
from helpers.Turtugan import Carapace
from helpers.GamestateHelper import GamestateHelper
import time
import logging
import traceback

from helpers.PlayerHelper import PlayerHelper


# Same button pressed again within this many seconds of the last press is treated as an accidental double click.
DOUBLE_PRESS_WINDOW = 3

# Buttons that answer a prompt: once one is pressed the rest of that message is stale. Prompts that stay
# open for several presses (population, build spending, upgrade menus, combat, turn menu) are absent.
ANSWER_BUTTONS = ("selectDiscTile", "exploreDiscoveryTile", "keepDiscForPoints", "usedDiscForAbility",
                  "exploreTile", "discardTile", "placeTile",
                  "getTech", "getFreeTech", "placeWarpPortal",
                  "offerRelationsTo", "acceptRelationsWith", "declineRelationsWith", "formMinorRelations",
                  "reducePopFor", "addCubeToTrack", "drawReputation", "dontDrawReputation",
                  "ancientsCube", "setupTech", "reservedTile", "carapaceDone", "carapaceMissile",
                  "wolfPack", "cheapestTech", "shiftPortDone", "phaseModuleDone", "phaseModuleNone", "phaseBombing", "nineLives", "gnatsSacrifice",
                  "lyraReroll", "lyraDecline",
                  "preGameOrbital", "midasNeutralPop", "declineSetupTech", "saveDiscoveryPart", "gain3resource",
                  "finishSetupResources", "placeHarvester", "harvesterResource", "declineFreeTech")


async def acknowledge(interaction):
    """Defer the press, tolerating the duplicate Discord answers when a retry landed first."""
    try:
        await interaction.response.defer(thinking=False)
    except discord.HTTPException as error:
        # 40060 means Discord already has this defer: the first attempt did reach it.
        if error.code != 40060:
            raise


class ButtonListener(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_interaction(self, interaction: discord.Interaction):
        if interaction.type == discord.InteractionType.component:
            if interaction.data.get("custom_id", "").startswith("community_sheet:"):
                await FactionSheet.answer(interaction)
                return
            start = datetime.now()
            start_time = time.perf_counter()
            logging.basicConfig(level=logging.INFO)
            logger = logging.getLogger(__name__)
            log_channel = discord.utils.get(interaction.guild.channels, name="bot-log")
            button_log_channel = discord.utils.get(interaction.guild.channels, name="button-log")
            customID = interaction.data["custom_id"]
            if button_log_channel is not None and isinstance(button_log_channel, discord.TextChannel):
                asyncio.create_task(button_log_channel.send(f"{start.strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]} {customID} pressed:"
                                              f" {interaction.message.jump_url} by {interaction.user.display_name}"))

            try:
                await acknowledge(interaction)
                if customID == "showGame":
                    await interaction.followup.send("Show game request received,"
                                                    " please wait 5-10 seconds for the map to generate",
                                                    ephemeral=True)

                # A second press waits its turn instead of racing this one's
                # read-modify-write of the save file.
                async with game_lock(interaction.channel.name.split("-")[0]):
                    await self.resolveButton(interaction)

                if button_log_channel is not None and isinstance(button_log_channel, discord.TextChannel):
                    end_time = time.perf_counter()
                    elapsed_time = end_time - start_time
                    print(f"Total elapsed time for {customID} button press in main thread:{elapsed_time:.2f} seconds")
            except Exception as error:
                if log_channel is not None and isinstance(log_channel, discord.TextChannel):
                    tb = traceback.format_exc()  # Get the traceback as a string

                # Enhanced error logging including traceback
                    log_message = (
                        f"## Error in button interaction:\n"
                        f"- User: {interaction.user} \n"
                        f"- Channel: {interaction.message.jump_url}\n"
                        f"- Component Custom ID: {interaction.data.get('custom_id', 'N/A')}\n"
                        f"- Traceback:"
                    )
                    try:
                        if isinstance(error, discord.HTTPException) and error.status == 404:
                            asyncio.create_task(log_channel.send(f"Unknown Interaction error on {customID}. "
                                                   f"Interaction was received at {start.strftime('%H:%M:%S')}"))
                            if button_log_channel is not None and isinstance(button_log_channel, discord.TextChannel):
                                await button_log_channel.send(f"{start.strftime('%H:%M:%S')}"
                                                              f" interaction errror hit on {customID}")
                        else:
                            await log_channel.send(log_message)
                            while tb:
                                if len(tb) < 1980:
                                    await log_channel.send("```python\n" + tb + "\n```")
                                    tb = ""
                                else:
                                    newline = tb.rfind("\n", 0, 1980)
                                    await log_channel.send("```python\n" + tb[:newline] + "\n```")
                                    tb = tb[newline + 1:]
                    except discord.Forbidden:
                        logger.warning("Cannot send messages to the log channel `#bot-log`. Check permissions.")
                    except discord.HTTPException as e:
                        logger.error(f'Failed to send message to log channel: {e}')
                if isinstance(error, discord.HTTPException) and error.status == 404:
                    await interaction.channel.send("The bot was busy handling another request. Try again")
                else:
                    await interaction.channel.send("This button press hit some sort of new error. "
                                                   "Devs will probably need to fix it later. "
                                                   "Please press this button no more than twice in the meantime.")

    async def resolveButton(self, interaction: discord.Interaction):
        customID = interaction.data["custom_id"]
        if customID.endswith("_targetSelect"):
            view = discord.ui.View.from_message(interaction.message)
            selection = next((item for item in view.children if item.custom_id == customID), None)
            selected = interaction.data["values"][0]
            if selection is None or not any(option.value == selected for option in selection.options):
                await interaction.followup.send("That target is no longer available.", ephemeral=True)
                return
            customID = selected
        start_time = time.perf_counter()
        game = GamestateHelper(interaction.channel)
        userID = interaction.user.id
        player = game.get_player(interaction.user.id,interaction)
        if player == None and game.gamestate.get("communityMode",False):
            member = interaction.guild.get_member(userID) 
            roles = member.roles
            role_names = [role.name for role in roles if role.name != "@everyone"]
            colors = ["blue", "red", "green", "yellow", "purple", "white", "pink", "brown", "teal"]
            for role_name in role_names:
                for color in colors:
                    if color in role_name.lower():
                        player = game.getPlayerObjectFromColor(color)
                        userID = game.get_player_from_color(color)
                        break
                if player != None:
                    break
        if config.dev_mode and config.is_tester(userID) and customID.startswith("FCID"):
            devColor = customID.split("_")[0].replace("FCID", "")
            if devColor != "dummy" and game.getPlayerObjectFromColor(devColor) is not None:
                player = game.getPlayerObjectFromColor(devColor)
                userID = game.get_player_from_color(devColor)
        if player is not None:
            # get_player can hand back another player's stats (dev-mode testers, or a
            # community-mode role match), so bind the helper to the seat those stats
            # live in; update_player writes stats back under this id.
            player_id = next(seat_id for seat_id, stats in game.gamestate["players"].items()
                             if stats is player)
            player_helper = PlayerHelper(player_id, player)
        else:
            player_helper = None
        # Click times come from Discord, so time spent waiting on the game lock doesn't count.
        pressed_at = interaction.created_at.timestamp()
        if (game.gamestate.get("lastButton") == customID
                and pressed_at - game.gamestate.get("lastButtonTime", 0) < DOUBLE_PRESS_WINDOW):
            # buildShip reuses the same id when you add a second ship of the same type,
            # so it cannot be guarded by id alone.
            if not any(substring in customID for substring in ["showGame", "AtRatio", "gain5",
                                                               "showReputation", "rollDice", "magColShip",
                                                               "rerollDie", "readyForUpkeep", "draftFaction",
                                                               "autoRollCombat", "buildShip", "wolfPack"]):
                await interaction.followup.send(f"{interaction.user.mention}, this button ({customID}) was pressed"
                                                " most recently, and we are attempting to prevent an accidental"
                                                " double press. Try hitting show reputation first and then hitting this"
                                                " button, if for some reason you need to press this button.",
                                                ephemeral=True)
                return

        # A prompt answers once: a queued second click must not resolve too.
        # shortcut: only the most recent press is kept, upgrade if a duplicate answer still slips through.
        if (any(button in game.gamestate.get("lastButton", "") for button in ANSWER_BUTTONS)
                and game.gamestate.get("lastButtonMessage") == interaction.message.id
                and pressed_at - game.gamestate.get("lastButtonTime", 0) < DOUBLE_PRESS_WINDOW):
            await interaction.followup.send(f"{interaction.user.mention}, that prompt was already answered.",
                                            ephemeral=True)
            return

        # If we want to prevent others from touching someone else's buttons,
        # we can attach FCID{color}_ to the start of the button ID as a check.
        # We then remove this check so it doesnt interfere with the rest of the resolution.
        if player is not None:
            if customID.startswith("FCID"):
                check = customID.split("_")[0]
                if player["color"] != check.replace("FCID", "") and "dummy" != check.replace("FCID", ""):
                    await interaction.followup.send(interaction.user.mention + ", these buttons are not for you.",
                                                    ephemeral=True)
                    return
                customID = customID.replace(check + "_", "")

        # Presses queue on the game lock, so a press behind the one that used up (deleted) this
        # message would replay a stale choice. Ephemeral messages can't be fetched; skip them.
        if not interaction.message.flags.ephemeral:
            try:
                await interaction.channel.fetch_message(interaction.message.id)
            except discord.NotFound:
                await interaction.followup.send(f"{interaction.user.mention}, these buttons were already used.",
                                                ephemeral=True)
                return

        if (customID == "deleteMsg" and player is not None
                and player.get("researchOwed", 0) > 0):
            await interaction.followup.send(f"{interaction.user.mention}, you still owe "
                                            f"{player['researchOwed']} Science for your research; pay it"
                                            " with the trade buttons first.", ephemeral=True)
            return
        # Save buttons already posted before the setup phase used the generic delete id.
        if customID == "deleteMsg" and any(
                getattr(button, "label", None) == "Save For Future Upgrade Action"
                for row in interaction.message.components for button in getattr(row, "children", [])):
            customID = "saveDiscoveryPart"
        if "deleteMsg" in customID:
            await interaction.message.delete()
        if customID == "showGame":
            await TurnButtons.showGame(game, interaction)
            return
        if customID.startswith("refreshCombatPrompt"):
            await Combat.refreshCombatPrompt(game, customID.split("_")[1], interaction.channel)
            return
        if customID.startswith("refreshImage"):
            await Combat.refreshImage(game, customID, interaction)
            return
        if player is None:
            return
        if interaction.message.id in game.gamestate.get("obsoleteDiscoveryPrompts", []):
            await interaction.followup.send("This discovery choice was already answered or re-sent."
                                            " Use the latest prompt.", ephemeral=True)
            return
        if not await PreGameButtons.canResolve(game, interaction, player, customID):
            return
        if (player.get("hiveLockPending") and customID.startswith((
                "startBuild", "startMove", "startUpgrade", "startExplore", "startResearch", "startInfluence",
                "build", "finishBuild", "finishSpendForBuild", "hiveConvert", "hiveHarvest",
                "moveFrom", "moveThisShip", "moveTo", "upgradeShip", "chooseUpgrade"))):
            if await HiveButtons.blockPendingLocks(game, interaction, player):
                return
        if player.get("hiveSymbiote") and not (customID.startswith("moveTo_")
                                               and customID.split("_")[4] == "0"):
            if customID != "showReputation":
                await MoveButtons.expireSymbiotes(game, player, interaction.channel)
        task_result = False
        # The guard above compares this against the raw custom id, FCID prefix included.
        game.saveLastButtonPressed(interaction.data["custom_id"], pressed_at, interaction.message.id)
        if customID.startswith("tradeAtRatio"):
            await TurnButtons.tradeAtRatio(game, player, player_helper, interaction, customID)
        elif customID == "showReputation":
            await TurnButtons.showReputation(game, interaction, player)
        elif customID == "passForRound":
            game.updateSaveFile()
            await TurnButtons.passForRound(player, game, interaction, player_helper)
        elif customID == "permanentlyPass":
            await TurnButtons.permanentlyPass(player, game, interaction, player_helper)
        elif customID == "endTurn":
            await TurnButtons.endTurn(player, game, interaction)
        elif customID == "restartTurn":
            await TurnButtons.restartTurn(player, game, interaction)
        elif customID == "undoLastTurn":
            await TurnButtons.undoLastTurn(player, game, interaction)
        elif customID == "readyForUpkeep":
            await TurnButtons.readyForUpkeep(game, player, interaction, player_helper)
        elif customID == "runUpkeep":
            game.createRoundNum()
            rnd = game.gamestate["roundNum"]
            await TurnButtons.runUpkeep(game, interaction)
            game.updateSaveFile()
            round2 = game.gamestate["roundNum"]
            if rnd != round2:
                await interaction.message.delete()
        elif customID.startswith("finishAction"):
            await TurnButtons.finishAction(player, game, interaction, player_helper)
        elif customID.startswith("herRaidBuild"):
            moveCount = customID.rsplit("_", 1)[1]
            await BuildButtons.startBuild(game, player, interaction, f"startBuild2_herRaidBuild_{moveCount}",
                                          player_helper)
        elif customID.startswith("herRegroupMove"):
            phase = customID.rsplit("_", 1)[1]
            await MoveButtons.startMove(game, player, interaction, f"startMove_1_herRegroup_{phase}", True)
        elif customID.startswith("herBackToMove"):
            moveCount = customID.rsplit("_", 1)[1]
            await interaction.message.delete()
            await MoveButtons.startMove(game, player, interaction, f"startMove_{moveCount}", False)
        elif customID.startswith("herBackToBuild"):
            await interaction.message.delete()
            await BuildButtons.startBuild(game, player, interaction, "startBuild2_herRegroupResume", player_helper)
        elif customID.startswith("magColShipForResource"):
            await TurnButtons.magColShipForResource(game, interaction, player, customID, player_helper)
        elif customID.startswith("magColShipForSpentResource"):
            await TurnButtons.magColShipForSpentResource(game, interaction, player, customID, player_helper)
        elif customID.startswith("startExplore"):
            if "2" not in customID:
                game.updateSaveFile()
            await ExploreButtons.startExplore(game, player, player_helper, interaction, customID)
        elif customID.startswith("reservedTile"):
            await ExploreButtons.reservedTile(game, player, interaction, customID)
        elif customID.startswith("exploreTile"):
            await ExploreButtons.exploreTile(game, player, interaction, customID)
        elif customID.startswith("placeTile"):
            await ExploreButtons.placeTile(game, interaction, player, customID, player_helper)
        elif customID.startswith("discardTile"):
            await ExploreButtons.discardTile(game, interaction, player, customID)
        elif customID.startswith("keepDiscForPoints"):
            await DiscoveryTileButtons.keepDiscForPoints(game, player_helper, interaction, customID)
            task_result = True
        elif customID.startswith("exploreDiscoveryTile"):
            await DiscoveryTileButtons.exploreDiscoveryTile(game, customID.split("_")[1], interaction, player)
        elif customID.startswith("selectDiscTile"):
            await DiscoveryTileButtons.selectDiscTile(game, interaction, customID, player)
        elif customID.startswith("usedDiscForAbility"):
            task_result = await DiscoveryTileButtons.usedDiscForAbility(game, player_helper, interaction, customID, player)
        elif customID.startswith("getFreeTech"):
            task_result = await DiscoveryTileButtons.getFreeTech(game, interaction, customID, player)
        elif customID in ("saveDiscoveryPart", "finishSetupResources"):
            await interaction.message.delete()
            task_result = True
        elif customID.startswith("startResearch"):
            game.updateSaveFile()
            await ResearchButtons.startResearch(game, player, player_helper, interaction, True)
        elif customID.startswith("getTech"):
            task_result = await ResearchButtons.getTech(game, player, player_helper, interaction, customID)
        elif customID.startswith("ancientInstinctUpgrade"):
            parts = customID.split("_")
            tech = parts[1]
            legacy = (len(parts) == 2 and "researchUpgrade" not in player
                      and FactionData.has(player, "upgrade_after_research") and tech in player_helper.getTechs())
            if not legacy and player.get("researchUpgrade") != tech:
                await interaction.followup.send("That free upgrade offer has expired.", ephemeral=True)
                return
            await interaction.message.delete()
            await UpgradeButtons.startUpgrade(game, player, interaction, False, tech, "dum")
        elif customID.startswith("setupTech"):
            # deleting the offer makes the pre-game purchase one technology
            await interaction.message.delete()
            await ResearchButtons.startResearch(game, player, player_helper, interaction, False, setup=True)
        elif customID.startswith("cheapestTech"):
            task_result = await ResearchButtons.cheapestTech(game, player, player_helper, interaction, customID)
        elif customID.startswith("declineSetupTech"):
            task_result = await PreGameButtons.declineSetupTech(game, player, interaction)
        elif customID == "declineFreeTech":
            player.pop("freeTechOffer", None)
            game.update_player(player_helper)
            await interaction.message.delete()
        elif customID.startswith("placeWarpPortal"):
            await ResearchButtons.placeWarpPortal(interaction, game, player, customID)
            task_result = True
        elif customID.startswith("payAtRatio"):
            await ResearchButtons.payAtRatio(game, player, player_helper, interaction, customID)
        elif customID.startswith("gain5resource"):
            await ResearchButtons.gain5resource(game, player, player_helper, interaction, customID)
        elif customID.startswith("gain3resource"):
            await ResearchButtons.gain3resource(game, player, player_helper, interaction, customID)
            if len(customID.split("_")) > 2:
                DiscoveryTileButtons.clearPendingResolution(game, customID.split("_")[2])
            task_result = True
        elif customID.startswith("startBuild"):
            if "2" not in customID:
                game.updateSaveFile()
            await BuildButtons.startBuild(game, player, interaction, customID, player_helper)
        elif customID.startswith("buildIn"):
            await BuildButtons.buildIn(game, player, interaction, customID)
        elif customID.startswith("buildShip"):
            await BuildButtons.buildShip(game, player, interaction, customID)
        elif customID.startswith("spendMaterial"):
            await BuildButtons.spendMaterial(game, player, interaction, customID)
        elif customID.startswith("convertResource"):
            await BuildButtons.convertResource(game, player, interaction, customID)
        elif customID.startswith("finishBuild"):
            await BuildButtons.finishBuild(game, player, interaction, customID)
        elif customID.startswith("finishSpendForBuild"):
            await BuildButtons.finishSpendForBuild(game, player, interaction, customID, player_helper)
        elif customID.startswith("phaseTechUpgrade"):
            await BuildButtons.phaseTechUpgrade(game, player, interaction, customID, player_helper)
        elif customID.startswith("phaseTechResume"):
            await BuildButtons.startBuild(game, player, interaction, "startBuild2_phaseResume", player_helper)
        elif customID.startswith("startUpgrade"):
            game.updateSaveFile()
            await UpgradeButtons.startUpgrade(game, player, interaction, True, "dummy","dum")
        elif customID.startswith("infiniteUpgrade"):
            if (not FactionData.has(player, "infinite_possibilities")
                    or player.get("infinitePossibilitiesUsed")):
                await interaction.followup.send("That extra Upgrade activation is not available.",
                                                ephemeral=True)
                return
            return_to = customID.split("_")[1] if "_" in customID else "finish"
            if return_to == "move":
                if player["influence_discs"] < 1:
                    await interaction.followup.send("You need an Influence Disc to take a Move action.",
                                                    ephemeral=True)
                    return
                player_helper.spend_influence_on_action("move")
                player["moveActionCharged"] = True
            player["infinitePossibilitiesUsed"] = True
            player["infiniteUpgradeReturn"] = return_to
            player["infiniteUpgradeAvailable"] = True
            game.update()
            if interaction.message is not None:
                await interaction.message.delete()
            await UpgradeButtons.startUpgrade(game, player, interaction, False, "free", "1")
        elif customID.startswith("finishInfiniteUpgrade"):
            await UpgradeButtons.finishInfiniteUpgrade(game, player, interaction, player_helper)
        elif customID.startswith("adaptiveStart"):
            await UpgradeButtons.adaptiveStart(game, player, interaction, customID)
        elif customID.startswith("adaptiveSector"):
            await UpgradeButtons.adaptiveSector(game, player, interaction, customID)
        elif customID.startswith("backToUpgrade"):
            await UpgradeButtons.backToUpgrade(game, player, interaction, customID)
        elif customID.startswith("adaptiveSwap"):
            await UpgradeButtons.adaptiveSwap(game, player, interaction, customID, player_helper)
        elif customID.startswith("undoAdaptive"):
            await UpgradeButtons.undoAdaptive(game, player, interaction, player_helper)
        elif customID.startswith("midasTouch"):
            await TurnButtons.midasTouch(player, game, interaction)
        elif customID.startswith("midasCancel"):
            await TurnButtons.midasCancel(player, game, interaction)
        elif customID.startswith("midasAction"):
            await TurnButtons.midasAction(player, game, interaction, customID)
        elif customID.startswith("chooseDifferentShip"):
            actions = customID.split("_")[1]
            discTile = customID.split("_")[2]
            await interaction.message.delete()
            await UpgradeButtons.startUpgrade(game, player, interaction, False, discTile,actions)
        elif customID.startswith("upgradeShip"):
            task_result = await UpgradeButtons.upgradeShip(game, player, interaction, customID, player_helper)
        elif customID.startswith("selectOldPart"):
            task_result = await UpgradeButtons.selectOldPart(game, player, interaction, customID, player_helper)
        elif customID.startswith("chooseUpgrade"):
            task_result = await UpgradeButtons.chooseUpgrade(game, player, interaction, customID, player_helper)
        elif customID.startswith("undoUpgrade"):
            await UpgradeButtons.undoUpgrade(game, player, interaction, customID, player_helper)
        elif customID.startswith("restartTechnoMagic"):
            await UpgradeButtons.restartTechnoMagic(game, player, interaction, customID.split("_")[1])
        elif customID.startswith("finishTechnoMagic"):
            await Combat.technoMagicDone(game, customID, player, interaction)
        elif customID.startswith("technoMagic"):
            await Combat.technoMagicUpgrade(game, customID, player, interaction, player_helper)
        elif customID.startswith("shiftPortOption"):
            await Combat.shiftPortOption(game, customID, interaction)
        elif customID.startswith("shiftPortDone"):
            await Combat.shiftPortDone(game, customID, interaction)
        elif customID.startswith("phaseModuleShip"):
            await Combat.phaseModuleShip(game, customID, interaction)
        elif customID.startswith("phaseModuleBack"):
            await Combat.phaseModuleBack(game, customID, interaction)
        elif customID.startswith("phaseModuleOption"):
            await Combat.phaseModuleOption(game, customID, interaction)
        elif customID.startswith("phaseBombing"):
            await Combat.phaseBombing(game, player, interaction, customID)
        elif customID.startswith("phaseModuleReset"):
            await Combat.phaseModuleReset(game, customID, interaction)
        elif customID.startswith("phaseModuleDone"):
            await Combat.phaseModuleDone(game, customID, interaction)
        elif customID.startswith("phaseModuleNone"):
            await Combat.phaseModuleDone(game, customID, interaction, True)
        elif customID.startswith("hiveConvertShip"):
            await BuildButtons.hiveConvertShip(game, player, interaction, customID, player_helper)
        elif customID.startswith("hiveConvert"):
            await BuildButtons.hiveConvert(game, player, interaction, customID)
        elif customID == "hiveHarvest":
            await HiveButtons.startHarvest(game, player, interaction)
        elif customID == "hiveRestartHarvest":
            await HiveButtons.restartHarvest(game, player, interaction)
        elif customID.startswith("hiveHarvestSector"):
            await HiveButtons.harvestSector(game, player, interaction, customID)
        elif customID.startswith("hiveHarvestDone"):
            await HiveButtons.finishHarvest(game, player, interaction)
        elif customID.startswith("hiveMenu"):
            await HiveButtons.backToMenu(game, player, interaction, customID)
        elif customID.startswith("hiveSquare"):
            await HiveButtons.chooseSquare(game, player, interaction, customID)
        elif customID.startswith("hivePut"):
            await HiveButtons.put(game, player, interaction, customID)
        elif customID.startswith("hiveUnlockMenu"):
            await HiveButtons.unlockMenu(game, player, interaction, customID)
        elif customID.startswith("hiveUnlock"):
            await HiveButtons.unlock(game, player, interaction, customID)
        elif customID.startswith("hiveUpgrade"):
            await HiveButtons.upgrade(game, player, interaction)
        elif customID.startswith("hiveLock"):
            await HiveButtons.lock(game, player, interaction, customID)
        elif customID.startswith("startPopDrop"):
            await PopulationButtons.startPopDrop(game, player, interaction)
        elif customID.startswith("declinePopDrop"):
            await PopulationButtons.declinePopDrop(game, player, interaction)
        elif customID.startswith("fillPopulation"):
            await PopulationButtons.fillPopulation(game, player, interaction, customID)
        elif customID.startswith("ancientsCube"):
            task_result = await PopulationButtons.placeAncientsCube(game, player, interaction, customID)
        elif customID.startswith("preGameOrbital"):
            task_result = await PreGameButtons.placeExilesOrbital(game, player, interaction, customID)
        elif customID.startswith("midasNeutralPop"):
            task_result = await PreGameButtons.placeMidasNeutralPlanet(game, player, interaction, customID)
        elif customID.startswith("startInfluence"):
            game.updateSaveFile()
            await InfluenceButtons.startInfluence(game, player, interaction)
        elif customID.startswith("addInfluenceStart"):
            await InfluenceButtons.addInfluenceStart(game, player, interaction)
        elif customID.startswith("eliminatePlayer"):
            await InfluenceButtons.eliminatePlayer(game, player, interaction,player_helper,True)
        elif customID.startswith("addInfluenceFinish"):
            await InfluenceButtons.addInfluenceFinish(game, player, interaction, customID)
        elif customID.startswith("declineInfluence"):
            await InfluenceButtons.declineInfluence(game, player, interaction, customID)
        elif customID.startswith("removeInfluenceStart"):
            await InfluenceButtons.removeInfluenceStart(game, player, interaction)
        elif customID.startswith("removeInfluenceFinish"):
            await InfluenceButtons.removeInfluenceFinish(game, interaction, customID, True, player)
        elif customID.startswith("addCubeToTrack"):
            await InfluenceButtons.addCubeToTrack(game, player, interaction, customID)
        elif customID.startswith("refreshPopShips"):
            await InfluenceButtons.refreshPopShips(game, player, interaction, customID)
        elif customID.startswith("finishInfluenceAction"):
            await InfluenceButtons.finishInfluenceAction(game, player, interaction, player_helper)
        elif customID.startswith("startDiplomaticRelations"):
            game.updateSaveFile()
            await DiplomaticRelationsButtons.startDiplomaticRelations(game, player, interaction)
        elif customID.startswith("startMinorRelations"):
            await DiplomaticRelationsButtons.startMinorRelations(game, player, interaction)
        elif customID.startswith("offerRelationsTo"):
            await DiplomaticRelationsButtons.offerRelationsTo(game, player, interaction, customID)
        elif customID.startswith("declineRelationsWith"):
            await DiplomaticRelationsButtons.declineRelationsWith(game, player, interaction, customID)
        elif customID.startswith("acceptRelationsWith"):
            await DiplomaticRelationsButtons.acceptRelationsWith(game, player, interaction, customID)
        elif customID.startswith("formMinorRelations"):
            await DiplomaticRelationsButtons.formMinorRelations(game, player, interaction, customID, player_helper)
        elif customID.startswith("reducePopFor"):
            await DiplomaticRelationsButtons.reducePopFor(game, player_helper, interaction, customID)
        elif customID.startswith("startAlliance"):
            game.updateSaveFile()
            await AllianceButtons.startAlliance(game, player, interaction)
        elif customID.startswith("offerAllianceTo"):
            await AllianceButtons.offerAllianceTo(game, player, interaction, customID)
        elif customID.startswith("declineAllianceWith"):
            await AllianceButtons.declineAllianceWith(game, player, interaction, customID)
        elif customID.startswith("acceptAllianceWith"):
            await AllianceButtons.acceptAllianceWith(game, player, interaction, customID)
        elif customID.startswith("offerJoinAlliance"):
            await AllianceButtons.offerJoinAlliance(game, player, interaction, customID)
        elif customID.startswith("agreeJoinAlliance"):
            await AllianceButtons.agreeJoinAlliance(game, player, interaction, customID)
        elif customID.startswith("leaveAlliance"):
            await AllianceButtons.leaveAlliance(game, player, interaction, customID)
        elif customID.startswith("startMoveHarvester"):
            await MoveButtons.startHarvesterMove(game, player, interaction)
        elif customID.startswith("startMove"):
            if customID == "startMove":
                game.updateSaveFile()
            await MoveButtons.startMove(game, player, interaction, customID, True)
        elif customID.startswith("startPlaceHarvester"):
            await HarvesterButtons.startPlace(game, player, interaction)
        elif customID.startswith("harvesterSector"):
            await HarvesterButtons.showSquares(game, player, interaction, customID)
        elif customID.startswith("placeHarvester"):
            task_result = await HarvesterButtons.place(game, player, interaction, customID)
        elif customID.startswith("harvesterResource"):
            task_result = await HarvesterButtons.placeResource(game, player, interaction, customID)
        elif customID.startswith("carapaceToggle"):
            await Carapace.toggle(game, player, interaction, customID)
        elif customID.startswith("carapaceDone"):
            await Carapace.done(game, player, interaction, customID)
        elif customID.startswith("carapaceMissile"):
            await Carapace.resolve_missile(game, player, interaction, customID)
        elif customID.startswith("moveFrom"):
            await MoveButtons.moveFrom(game, player, interaction, customID)
        elif customID.startswith("moveQueueAdd"):
            await MoveButtons.moveQueueAdd(game, player, interaction, customID)
        elif customID.startswith("moveQueueReset"):
            await MoveButtons.moveQueueReset(game, player, interaction, customID)
        elif customID.startswith("moveQueueDone"):
            await MoveButtons.moveQueueDone(game, player, interaction, customID)
        elif customID.startswith("moveQueueContinue"):
            await MoveButtons.moveQueueContinue(game, player, interaction, customID, player_helper)
        elif customID.startswith("moveThisShip"):
            await MoveButtons.moveThisShip(game, player, interaction, customID)
        elif customID.startswith("moveTo"):
            await MoveButtons.moveTo(game, player, interaction, customID, player_helper)
        elif customID.startswith("endGame"):
            await game.endGame(interaction)
        elif customID.startswith("declareWinner"):
            await game.declareWinner(interaction)
        elif customID.startswith("autoRollCombat"):
            await Combat.autoRollCombat(game, customID, interaction, player)
        elif customID.startswith("rollDice"):
            await Combat.rollDice(game, customID, interaction)
        elif customID.startswith("wolfPack"):
            await Combat.wolfPackChoice(game, customID, interaction)
        elif customID.startswith("rerollDie"):
            await Combat.rerollDie(game, customID, interaction, player, player_helper)
        elif customID.startswith("gnatsSacrifice_"):
            await Combat.resolveGnatSacrifice(game, interaction, customID)
        elif customID.startswith("gnatsAction_"):
            await TurnButtons.gnatsAction(player, game, interaction, customID, player_helper)
        elif customID.startswith("nineLives_"):
            await Combat.resolveNineLives(game, player_helper, interaction, customID)
        elif customID.startswith("lyraReroll_"):
            _, pos, token = customID.split("_")
            await Combat.resolveLyraReroll(game, interaction, pos, token)
        elif customID.startswith("lyraDecline_"):
            _, pos, token = customID.split("_")
            await Combat.declineLyraReroll(game, interaction, pos, token)
        elif customID.startswith("removeUnits"):
            await Combat.removeUnits(game, customID, player, interaction)
        elif customID.startswith("assignHitTo"):
            await Combat.assignHitTo(game, customID, interaction, True)
        elif customID.startswith("drawReputation"):
            await Combat.drawReputation(game, customID, interaction, player_helper)
        elif customID.startswith("resolveStalemate"):
            await Combat.resolveStalemate(game, customID, interaction)
        elif customID.startswith("dontDrawReputation"):
            await Combat.dontDrawReputation(game, customID, interaction, player_helper)
        elif customID.startswith("removeThisUnit"):
            await Combat.removeThisUnit(game, customID, player, interaction)
        elif customID.startswith("startToRetreatUnits"):
            await Combat.startToRetreatUnits(game, customID, interaction)
        elif customID.startswith("ghostsRetreatTo"):
            await Combat.ghostsRetreatTo(game, customID, interaction)
        elif customID.startswith("ghostsRetreat"):
            await Combat.ghostsRetreat(game, customID, interaction)
        elif customID.startswith("finishRetreatingUnits"):
            await Combat.finishRetreatingUnits(game, customID, interaction, player)
        elif customID.startswith("killPop"):
            await Combat.killPop(game, customID, interaction, player)
        elif customID.startswith("resolveLyraRiftRoll"):
            await Combat.resolveLyraRiftRoll(game, customID, interaction)
        elif customID.startswith("placeShrineInitial"):
            await ShrineButtons.placeShrineInitial(game, player, interaction, customID)
        elif customID.startswith("placeShrineFinal"):
            await ShrineButtons.placeShrineFinal(game, player, interaction, customID, player_helper)
        elif customID.startswith("draftFaction"):
            await DraftButtons.draftFaction(game, interaction, customID)
        elif customID.startswith("draftMore"):
            await DraftButtons.draftMore(game, interaction, customID)
        elif customID.startswith("pulsarAction"):
            game.updateSaveFile()
            await PulsarButtons.pulsarAction(game, player, interaction, player_helper, customID)
        elif customID.startswith("blackHoleReturnStart"):
            await BlackHoleButtons.blackHoleReturnStart(game, player, customID, player_helper, interaction)
        elif customID.startswith("blackHoleFinish"):
            await BlackHoleButtons.blackHoleFinish(game, player, customID, player_helper, interaction)
        if customID.startswith(("keepDiscForPoints", "usedDiscForAbility", "getFreeTech", "gain3resource")):
            await DiscoveryTileButtons.offerWaitingHomeTile(game, player, interaction)
        # a pre-game action may have been the last one the game was waiting for
        await PreGameButtons.completeTask(game, interaction, player, customID, task_result)
        end_time = time.perf_counter()
        elapsed_time = end_time - start_time
        if elapsed_time > 5:
            print(f"Total elapsed time for {customID} button press in side thread: {elapsed_time:.2f} seconds")
