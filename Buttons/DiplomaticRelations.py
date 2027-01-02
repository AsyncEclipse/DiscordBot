import asyncio
import discord
from Buttons.Alliance import AllianceButtons
from helpers.EmojiHelper import Emoji
from helpers import FactionData
from helpers.GamestateHelper import GamestateHelper
from helpers.DrawHelper import DrawHelper
from discord.ui import View, Button
from jproperties import Properties

from helpers.PlayerHelper import PlayerHelper


class DiplomaticRelationsButtons:
    @staticmethod
    def getMinorSpeciesCost(minor_species: str):
        minor = minor_species.lower()
        if "cube" in minor:
            return 9
        if "monolith" in minor:
            return 6
        if "three" in minor or "reputation" in minor:
            return 8
        return 4

    @staticmethod
    async def startMinorRelations(game: GamestateHelper, player, interaction: discord.Interaction):
        if FactionData.has(player, "pest"):
            await interaction.channel.send(f"{player['player_name']}, Pest: Goblins may not take Minor Alliances.")
            return
        view = View()
        drawing = DrawHelper(game.gamestate)
        money = (player["money"] + player["science"] // FactionData.trade_value(player, "science")
                 + player["materials"] // player["trade_value"])
        if player["colony_ships"] > 0 and FactionData.has(player, "colony_ship_resources"):
            money += player["colony_ships"]
        for minor in game.gamestate["minor_species"]:
            buttonID = f"FCID{player['color']}_formMinorRelations_" + minor
            cost = DiplomaticRelationsButtons.getMinorSpeciesCost(minor)
            label = f"{minor} ({cost})"
            if cost <= money:
                view.add_item(Button(label=label, style=discord.ButtonStyle.blurple, custom_id=buttonID))
        await interaction.channel.send(f"{player['player_name']}, "
                                       "choose which minor species you would like to recruit.",
                                       view=view, file=await asyncio.to_thread(drawing.show_minor_species))

    @staticmethod
    async def formMinorRelations(game: GamestateHelper, player, interaction: discord.Interaction,
                                 buttonID: str, player_helper: PlayerHelper):
        await interaction.message.delete()
        if FactionData.has(player, "pest"):
            await interaction.channel.send(f"{player['player_name']}, Pest: Goblins may not take Minor Alliances.")
            return
        minor = buttonID.split("_")[1]
        if not game.formMinorSpeciesRelations(player, minor):
            await interaction.channel.send(f"{player['player_name']}, all your reputation slots are taken, so you"
                                           f" cannot take the {minor} ambassador.")
            return
        await interaction.channel.send(f"{player['player_name']} formed relations with the minor species"
                                       f" that gives the benefit of {minor}.")
        cost = DiplomaticRelationsButtons.getMinorSpeciesCost(minor)
        paid = min(player["money"], cost)
        await interaction.channel.send(player_helper.adjust_money(-paid))
        if paid < cost:
            view = View()
            val = paid
            for resource_type, button_style in [("materials", discord.ButtonStyle.gray),
                                                ("science", discord.ButtonStyle.blurple)]:
                ratio = FactionData.trade_value(player, resource_type)
                if player[resource_type] >= ratio:
                    val += player[resource_type] // ratio
                    view.add_item(Button(label=f"Pay {ratio} {resource_type.capitalize()}",
                                         style=button_style,
                                         custom_id=f"FCID{player['color']}_payAtRatio_{resource_type}"))
            if player["colony_ships"] > 0 and FactionData.has(player, "colony_ship_resources"):
                emojiC = Emoji.getEmojiByName("colony_ship")
                view.add_item(Button(label="Get 1 Money", style=discord.ButtonStyle.red, emoji=emojiC,
                                     custom_id=f"FCID{player['color']}_magColShipForSpentResource_money"))
            view.add_item(Button(label="Done Paying", style=discord.ButtonStyle.red,
                                 custom_id=f"FCID{player['color']}_deleteMsg"))
            await interaction.channel.send(f"Attempted to pay a cost of {str(cost)}.\n"
                                           "Please pay the rest of the cost by trading other resources"
                                           f" at your trade ratio ({FactionData.trade_ratio_text(player)}).", view=view)
        game.update_player(player_helper)
        if "Cube" in minor:
            view = View()
            p = player
            if p["material_pop_cubes"] > 0:
                view.add_item(Button(label="Material", style=discord.ButtonStyle.gray,
                                     custom_id=f"FCID{p['color']}_reducePopFor_material"))
            if p["science_pop_cubes"] > 0:
                view.add_item(Button(label="Science", style=discord.ButtonStyle.gray,
                                     custom_id=f"FCID{p['color']}_reducePopFor_science"))
            if p["money_pop_cubes"] > 0:
                view.add_item(Button(label="Money", style=discord.ButtonStyle.gray,
                                     custom_id=f"FCID{p['color']}_reducePopFor_money"))
            await interaction.channel.send(f"{p['player_name']} choose what type of cube to put on the ambassador",
                                           view=view)

    @staticmethod
    async def startDiplomaticRelations(game: GamestateHelper, player, interaction: discord.Interaction):
        view = View()
        for p2 in DiplomaticRelationsButtons.getPlayersWithWhichDiplomatcRelationsCanBeFormed(game, player):
            buttonID = f"FCID{player['color']}_offerRelationsTo_" + game.gamestate["players"][p2]["color"]
            label = f"{game.gamestate['players'][p2]['name']}"
            view.add_item(Button(label=label, style=discord.ButtonStyle.blurple, custom_id=buttonID))
        if len(view.children) == 0:
            await interaction.channel.send(f"{player['player_name']}, there is nobody you can form"
                                           " diplomatic relations with right now.")
            return
        await interaction.channel.send(f"{player['player_name']}, choose which player you would like to offer"
                                       " diplomatic relations to", view=view)

    @staticmethod
    def shipsForbidRelations(game: GamestateHelper, color1: str, color2: str):
        """Either player has a ship in a sector the other controls or has a ship in."""
        from helpers.CombatHelper import Combat
        for pos, tile in game.gamestate.get("board", {}).items():
            present = Combat.findPlayersInTile(game, pos)
            for ours, theirs in ((color1, color2), (color2, color1)):
                if ours in present and (theirs in present or tile.get("owner") == theirs):
                    return True
        return False

    @staticmethod
    def getPlayersWithWhichDiplomatcRelationsCanBeFormed(game: GamestateHelper, player):
        from Buttons.Influence import InfluenceButtons
        players = []
        if not game.canFormMoreRelations(player):
            return players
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
        for p2 in game.gamestate["players"]:
            if game.gamestate["players"][p2]["color"] == player["color"]:
                continue
            if game.gamestate["players"][p2].get("traitor"):
                continue
            allowable = False
            alreadyFriends = False
            for tile in game.gamestate["players"][p2]["owned_tiles"]:
                for tile2 in player["owned_tiles"]:
                    if InfluenceButtons.areTwoTilesAdjacent(game, tile, tile2, configs, False):
                        for rep in game.gamestate["players"][p2]["reputation_track"]:
                            if isinstance(rep, str) and player["color"] in rep:
                                alreadyFriends = True
                        allowable = True
            if (allowable and not alreadyFriends and not DiplomaticRelationsButtons.shipsForbidRelations(
                    game, player["color"], game.gamestate["players"][p2]["color"])):
                players.append(p2)

        return players

    @staticmethod
    async def offerRelationsTo(game: GamestateHelper, player, interaction: discord.Interaction, buttonID: str):
        view = View()
        p2 = buttonID.split("_")[1]
        pID = game.get_player_from_color(p2)
        buttonID1 = f"FCID{p2}_acceptRelationsWith_" + player["color"]
        buttonID2 = f"FCID{p2}_declineRelationsWith_" + player["color"]
        view.add_item(Button(label="Accept", style=discord.ButtonStyle.green, custom_id=buttonID1))
        view.add_item(Button(label="Decline", style=discord.ButtonStyle.red, custom_id=buttonID2))
        await interaction.channel.send(f"{game.gamestate['players'][pID]['player_name']}, choose whether"
                                       f" you will accept diplomatic relations from {interaction.user.mention}",
                                       view=view)
        await interaction.message.delete()

    @staticmethod
    async def declineRelationsWith(game: GamestateHelper, player, interaction: discord.Interaction, buttonID: str):
        p2 = buttonID.split("_")[1]
        pID = game.get_player_from_color(p2)
        await interaction.channel.send(f"{game.gamestate['players'][pID]['player_name']} your"
                                       f" relations have been refused by {player['player_name']}")
        await interaction.message.delete()

    @staticmethod
    async def acceptRelationsWith(game: GamestateHelper, player, interaction: discord.Interaction, buttonID: str):
        p2 = buttonID.split("_")[1]
        pID = game.get_player_from_color(p2)
        alreadyFriends = False
        for rep in game.gamestate["players"][pID]["reputation_track"]:
            if isinstance(rep, str) and player["color"] in rep:
                alreadyFriends = True
        if alreadyFriends:
            await interaction.followup.send(f"{game.gamestate['players'][pID]['player_name']} "
                                        f" already has relations with {player['player_name']}")
            if "dummy" not in buttonID:
                await interaction.message.delete()
            return
        p2 = game.gamestate["players"][pID]
        # ships may have moved since the offer was made
        if DiplomaticRelationsButtons.shipsForbidRelations(game, player["color"], p2["color"]):
            await interaction.followup.send(f"{interaction.user.mention}, relations cannot be formed while either"
                                            " of you has ships in a sector the other controls or has ships in.")
            return
        if not game.formRelationsBetween(player, p2):
            await interaction.followup.send(f"{interaction.user.mention}, one of you has no free ambassador"
                                            " left for this relation, or no free slot on their reputation track.")
            return
        await interaction.followup.send(f"{game.gamestate['players'][pID]['player_name']} your"
                                        f" relations have been accepted by {player['player_name']}")

        for p in [player, p2]:
            view = View()

            if p["material_pop_cubes"] > 0:
                view.add_item(Button(label="Material", style=discord.ButtonStyle.gray,
                                     custom_id=f"FCID{p['color']}_reducePopFor_material"))
            if p["science_pop_cubes"] > 0:
                view.add_item(Button(label="Science", style=discord.ButtonStyle.gray,
                                     custom_id=f"FCID{p['color']}_reducePopFor_science"))
            if p["money_pop_cubes"] > 0:
                view.add_item(Button(label="Money", style=discord.ButtonStyle.gray,
                                     custom_id=f"FCID{p['color']}_reducePopFor_money"))
            await interaction.channel.send(f"{p['player_name']} choose what type of cube to put on the ambassador",
                                           view=view)

        # New relations can unlock founding or joining an Alliance, so offer it to
        # whichever of the two is on turn now rather than waiting for the next menu.
        for p in [player, p2]:
            allianceView = View()
            AllianceButtons.addAllianceButtons(allianceView, game, p)
            if len(allianceView.children) > 0:
                await interaction.channel.send(f"{p['player_name']}, you may now form an Alliance.",
                                               view=allianceView)

        if "dummy" not in buttonID:
            await interaction.message.delete()

    @staticmethod
    async def breakRelationsWith(game: GamestateHelper, player, p2, interaction: discord.Interaction):

        await interaction.followup.send(f"{p2['player_name']}, your relations with"
                                        f" {player['player_name']} have been broken.")
        game.breakRelationsBetween(player, p2)
        for p in [player, p2]:
            view = View()
            planetTypes = ["money", "science", "material"]
            for planetT in planetTypes:
                if p[f"{planetT}_pop_cubes"] < 13:
                    view.add_item(Button(label=planetT.capitalize(), style=discord.ButtonStyle.blurple,
                                         custom_id=f"FCID{p['color']}_addCubeToTrack_" + planetT))
            await interaction.channel.send(f"{p['player_name']}, a cube with no set track was removed, "
                                           "please tell the bot what track you want it to go on.", view=view)

    @staticmethod
    async def reducePopFor(game: GamestateHelper, player_helper: PlayerHelper,
                           interaction: discord.Interaction, buttonID: str):
        resourceType = buttonID.split("_")[1]
        if resourceType == "money":
            player_helper.adjust_money_cube(-1)
        if resourceType == "science":
            player_helper.adjust_science_cube(-1)
        if resourceType == "material":
            player_helper.adjust_material_cube(-1)
        game.update_player(player_helper)
        await interaction.channel.send(f"{interaction.user.mention} put a {resourceType} cube down")
        await interaction.message.delete()
