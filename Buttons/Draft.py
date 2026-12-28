import random
import config
import discord
from Buttons.PreGame import PreGameButtons
from helpers.EmojiHelper import Emoji
from helpers import FactionData
from helpers.GamestateHelper import GamestateHelper
from helpers.Turtugan import DeepSpace
from discord.ui import View, Button


class DraftButtons:
    @staticmethod
    async def startDraft(game: GamestateHelper, player_list, interaction: discord.Interaction, channel, tournament:bool):
        random.shuffle(player_list)
        message = []
        message.append("The drafting order is as follows:")
        factionsAvailable = [("Hydran Progress", "hyd"),
                             ("Eridani Empire", "eri"),
                             ("Orion Hegemony", "ori"),
                             ("Descendants of Draco", "dra"),
                             ("Mechanema", "mec"),
                             ("Planta", "pla"),
                             ("Wardens of Magellan", "mag"),
                             ("Enlightened of Lyra", "lyr"),
                             ("Rho Indi Syndicate", "rho"),
                             ("The Exiles", "exl")]
        game.initilizeKey("draftedFactions")
        game.initilizeKey("draftingPlayers")
        game.initilizeKey("draftMessages")
        for x, player in enumerate(player_list):
            member = interaction.guild.get_member(player[0])
            message.append(f"{x + 1}. {member.mention if member else player[1]}")
            game.addToKey("draftingPlayers", player[0])
        if not tournament:
            factionNames = ["Hydran Progress", "Eridani Empire", "Orion Hegemony",
                            "Descendants of Draco", "Mechanema", "Planta",
                            "Wardens of Magellan", "Enlightened of Lyra",
                            "Rho Indi Syndicate", "The Exiles"]
            if game.gamestate.get("community_factions", False):
                factionNames += [faction["name"] for faction in FactionData.FACTIONS.values()
                                 if faction.get("community") and faction["name"] != FactionData.FACTIONS["heg"]["name"]]
            message.append(f"For your reference, the factions currently available in the bot are the following "
                           f"{len(factionNames)}, plus the 6 Terran equivalents. First-timers are encouraged to use"
                           " the Terran factions, which are all the same and don't have as many quirks"
                           " (the quirks are tame compared to TI4 asymmetry though).")
            message.extend(f"{i}. {name}" for i, name in enumerate(factionNames, 1))
        await channel.send("\n".join(message))
        game.initilizeKey("bannedFactions")
        game.addToKey("bannedFactions", "heg")  # ponytail: Hegemony hidden from draft; delete this line to re-enable
        if tournament:
            msg2 = "The following factions have been banned:"
            for i in range(1, 10-len(player_list)):
                random_number = random.randint(0, len(factionsAvailable)-1)
                faction, key = factionsAvailable.pop(random_number)
                game.addToKey("bannedFactions",key)
                msg2 += "\n"+faction
            await channel.send(msg2)
        playerID = game.gamestate["draftingPlayers"][0]
        member = interaction.guild.get_member(playerID)
        await DraftButtons.sendDraftOptions(
            game, channel,
            f"{member.mention if member else game.get_player(playerID)['player_name']},"
            " please draft a faction from those available.")

    @staticmethod
    async def sendDraftOptions(game: GamestateHelper, channel, prompt: str):
        factions = DraftButtons.getOfferedFactions(game)
        for start in range(0, len(factions), 25):
            message = await channel.send(
                prompt if start == 0 else "More factions:",
                view=DraftButtons.getDraftButtons(game, start))
            game.addToKey("draftMessages", message.id)

    @staticmethod
    async def clearDraftOptions(game: GamestateHelper, channel):
        for message_id in game.gamestate.get("draftMessages", []):
            try:
                message = await channel.fetch_message(message_id)
            except discord.NotFound:
                continue
            await message.delete()
        game.initilizeKey("draftMessages")

    @staticmethod
    def getOfferedFactions(game: GamestateHelper):
        factionsAvailable = [("Hydran Progress", "hyd"),
                             ("Eridani Empire", "eri"),
                             ("Orion Hegemony", "ori"),
                             ("Descendants of Draco", "dra"),
                             ("Mechanema", "mec"),
                             ("Planta", "pla"),
                             ("Wardens of Magellan", "mag"),
                             ("Enlightened of Lyra", "lyr"),
                             ("Rho Indi Syndicate", "rho"),
                             ("The Exiles", "exl"),
                             ("Terran Alliance (Orion)", "ter1"),
                             ("Terran Conglomerate (Mech)", "ter2"),
                             ("Terran Directorate (Eridani)", "ter3"),
                             ("Terran Federation (Hydran)", "ter4"),
                             ("Terran Republic (Draco)", "ter5"),
                             ("Terran Union (Planta)", "ter6")]
        communityFactions = [(faction["name"], key) for key, faction in FactionData.FACTIONS.items()
                             if faction.get("community")]
        communityFactionKeys = {key for faction, key in communityFactions}
        if game.gamestate.get("community_factions", False):
            factionsAvailable.extend(communityFactions)
        bannedFactions = game.gamestate["bannedFactions"]
        draftedFactionKeys = {key for playerID, key in game.gamestate["draftedFactions"]}
        colorsAlreadyChosen = {DraftButtons.getColor(key) for key in draftedFactionKeys
                               if key not in communityFactionKeys}
        return [(faction, key) for faction, key in factionsAvailable
                if key not in draftedFactionKeys
                and (key in communityFactionKeys or DraftButtons.getColor(key) not in colorsAlreadyChosen)
                and key not in bannedFactions]

    @staticmethod
    def getDraftButtons(game: GamestateHelper, start: int = 0):
        view = View()
        offered = DraftButtons.getOfferedFactions(game)
        for faction, key in offered[start:start + 25]:
            shorterName = faction
            if "(" in faction:
                shorterName = shorterName[:(faction.find("(")-1)]
            shortFaction = FactionData.artwork_name(shorterName)
            emoji = Emoji.getEmojiByName(Emoji.token_name(shortFaction))
            view.add_item(Button(label=f"{faction}", emoji=emoji, style=discord.ButtonStyle.gray,
                                 custom_id=f"draftFaction_{key}_{faction}"))
        return view

    @staticmethod
    async def draftMore(game: GamestateHelper, interaction: discord.Interaction, customID: str):
        start = int(customID.split("_")[1])
        await interaction.message.delete()
        message = await interaction.channel.send("More factions:", view=DraftButtons.getDraftButtons(game, start))
        game.addToKey("draftMessages", message.id)

    @staticmethod
    async def draftFaction(game: GamestateHelper, interaction: discord.Interaction, customID: str):
        if not game.gamestate["draftingPlayers"]:
            await interaction.followup.send("This draft is already complete", ephemeral=True)
            return
        playerID = game.gamestate["draftingPlayers"][0]
        if interaction.user.id != playerID and not (config.dev_mode and config.is_tester(interaction.user.id)):
            await interaction.followup.send("These buttons are not for you", ephemeral=True)
            return
        factionKey = customID.split("_")[1]
        factionName = customID.split("_")[2]
        await interaction.channel.send(f"{interaction.user.mention} drafted {factionName}.")
        if factionKey == "exl":
            await interaction.followup.send(f"REMINDER {interaction.user.mention}: You start with one extra colony "
                                            f"ship to be used to populate your starting orbital before the game "
                                            f"begins.")
        await DraftButtons.clearDraftOptions(game, interaction.channel)
        game.removeFromKey("draftingPlayers", playerID)
        game.addToKey("draftedFactions", (playerID, factionKey))
        if len(game.gamestate["draftingPlayers"]) > 0:
            playerID = game.gamestate["draftingPlayers"][0]
            member = interaction.guild.get_member(playerID)
            await DraftButtons.sendDraftOptions(
                game, interaction.channel,
                f"{member.mention if member else game.get_player(playerID)['player_name']},"
                " please draft a faction from those available.")
        else:
            factionsList = []
            playerIDList = []
            for player, faction in game.gamestate["draftedFactions"]:
                playerIDList.insert(0, player)
                factionsList.insert(0, faction)
            await DraftButtons.generalSetup(interaction, game, playerIDList, factionsList)

    @staticmethod
    def getColor(faction: str):
        return FactionData.FACTIONS.get(faction, {}).get("setup_color", "green")

    @staticmethod
    async def generalSetup(interaction: discord.Interaction, game: GamestateHelper,
                           temp_player_list, temp_faction_list):
        is_initial_setup = game.gamestate["setup_finished"] != 1
        colors = ["blue", "red", "green", "yellow", "purple", "white", "pink", "brown", "teal"]
        count = 0
        listPlayerHomes = []
        x = -1
        for i in temp_player_list:
            x += 1
            if i is not None and temp_faction_list[x] is not None:
                player = i
                faction = temp_faction_list[x]
                player_color = DraftButtons.getColor(faction)
                if player_color in colors:
                    colors.remove(player_color)
                else:
                    player_color = colors.pop(0)
                game.player_setup(player, faction, player_color, interaction)
                home = game.get_player(player)["home_planet"]
                listPlayerHomes.append([home, player_color])
                count += 1

        listOfTilesPos = ["201", "207", "205", "211", "203", "209"]
        tile_mapping = {
            3: ["201", "205", "209", "211", "203", "207"],
            4: ["201", "205", "207", "211", "203", "209"],
            5: ["201", "203", "205", "209", "211", "207"],
            6: ["201", "203", "205", "207", "209", "211"],
            7: ["302","304","308","310","312","314","318","316","306"],
            8: ["302","304","308","310","312","314","316","318","306"],
            9: ["302","304","306","308","310","312","314","316","318"]
        }
        if count in tile_mapping:
            listOfTilesPos = tile_mapping[count]
        hyperlane5 = False
        if game.gamestate.get("5playerhyperlane"):
            hyperlane5 = True
        if count == 4 and hyperlane5:
            listOfTilesPos =["203", "205", "209", "211", "207", "201"]
        listDefended = ["271", "272", "273", "274"]
        random.shuffle(listDefended)
        listDefended.append("271")  # only a solo game needs a fifth
        game.add_tile("000", 0, "001")
        for i in range(count):
            rotDet = (180 - 30 * (int(listOfTilesPos[i]) - 201)) % 360
            if count > 6: 
                rotDet = 0
            game.add_tile(listOfTilesPos[i], rotDet, listPlayerHomes[i][0], listPlayerHomes[i][1])
        if not hyperlane5:
            for i in range(len(listOfTilesPos) - count):
                rotDet = (180 - 30 * (int(listOfTilesPos[5 - i]) - 201)) % 360
                if count > 6: 
                    rotDet = 0
                game.add_tile(listOfTilesPos[len(listOfTilesPos)-1 - i], rotDet, listDefended[i])
        for i in range(101, 107):
            if hyperlane5 and i == 104:
                continue
            if hyperlane5 and count == 4 and i == 101:
                continue
            game.add_tile(str(i), 0, "sector1back")
        for i in range(201, 213):
            if hyperlane5 and (i == 206 or i == 207):
                continue
            if hyperlane5 and count == 4 and (i == 211 or i == 212):
                continue
            if str(i) not in listOfTilesPos:
                game.add_tile(str(i), 0, "sector2back")
        for i in range(301, 319):
            if hyperlane5 and (i == 309 or i == 310 or i == 311):
                continue
            if hyperlane5 and count == 4 and (i == 301 or i == 302 or i ==318):
                continue
            if str(i) not in listOfTilesPos:
                game.add_tile(str(i), 0, "sector3back")
        if count > 6:
            for i in range(401,425):
                game.add_tile(str(i), 0, "sector3back")
        if game.gamestate["setup_finished"] != 1:
            game.setup_finished()
        # game.fillInDiscTiles()
        await interaction.channel.send("Done With Setup!")
        for player_id in temp_player_list:
            player = game.get_player(player_id, interaction)
            if player is not None and FactionData.has(player, "battle_focus"):
                await interaction.channel.send(f"{player['player_name']} is ready: Neutron Bombs and Nanorobots,"
                                               " a four-slot Tech Track, and reduced ship Initiative."
                                               " Battle Focus upgrades must use different ship classes.")

        if is_initial_setup:
            for player_id in temp_player_list:
                player = game.get_player(player_id, interaction)
                if player is not None:
                    await DeepSpace.post_reserve(game, player, interaction.channel)
            await PreGameButtons.startPreGame(game, interaction, temp_player_list)
        elif not game.preGameTasks():
            await PreGameButtons.startGame(game, interaction, temp_player_list[0])
