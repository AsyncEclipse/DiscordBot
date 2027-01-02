import asyncio
import discord
from helpers.GamestateHelper import GamestateHelper
from helpers import FactionData
from helpers.DrawHelper import DrawHelper
from helpers.Turtugan import Harvester
from discord.ui import View, Button


class PopulationButtons:
    @staticmethod
    def findEmptyPopulation(game: GamestateHelper, player):
        tiles = game.get_owned_tiles(player)
        tiles.sort()
        emptyPlanets = []
        for tile in tiles:
            # neutraladv
            tileState = game.gamestate["board"][tile]
            planetTypes = ["money", "science", "material", "neutral",
                           "moneyadv", "scienceadv", "materialadv", "neutraladv", "orbital"]
            for planetT in planetTypes:
                if "neutral" not in planetT and player.get(planetT.replace("adv", "") + "_pop_cubes", 0) < 2:
                    continue
                if f"{planetT}_pop" in tileState:
                    for i, val in enumerate(tileState[f"{planetT}_pop"]):
                        if val == 0:
                            emptyPlanets.append(f"{tile}_{planetT}_{str(i)}")
            if any("-orb" in s for s in tileState["player_ships"]):
                if tileState.get("orbital_pop", 0) == 0 or tileState["orbital_pop"] == [0]:
                    emptyPlanets.append(f"{tile}_orbital_0")
        allPlayerTechs = player["military_tech"] + player["grid_tech"] + player["nano_tech"]
        # Technology finds a Way: two colony ships reach an Advanced planet the techs do not unlock
        finds_a_way = FactionData.has(player, "finds_a_way") and player["colony_ships"] >= 2
        if "met" not in allPlayerTechs:
            if "adl" not in allPlayerTechs and not finds_a_way:
                emptyPlanets = [s for s in emptyPlanets if "scienceadv" not in s]
            if "adm" not in allPlayerTechs and not finds_a_way:
                emptyPlanets = [s for s in emptyPlanets if "materialadv" not in s]
            if "ade" not in allPlayerTechs and not finds_a_way:
                emptyPlanets = [s for s in emptyPlanets if "moneyadv" not in s]
            if ("adl" not in allPlayerTechs and "adm" not in allPlayerTechs and "ade" not in allPlayerTechs
                    and not finds_a_way):
                emptyPlanets = [s for s in emptyPlanets if "neutraladv" not in s]
        if any(other.get("harvester_placements") for other in game.gamestate["players"].values()):
            emptyPlanets = [square for square in emptyPlanets
                            if not Harvester.occupied(game, *square.split("_"))]
        return emptyPlanets

    @staticmethod
    def finds_a_way_gap(player, square):
        """Technology finds a Way: this Advanced square is one the techs do not unlock, so it costs a
        second colony ship (a coloured square still takes only its own resource)."""
        techs = player["military_tech"] + player["grid_tech"] + player["nano_tech"]
        unlocking = {"scienceadv": ["adl"], "materialadv": ["adm"], "moneyadv": ["ade"],
                     "neutraladv": ["adl", "adm", "ade"]}.get(square)
        return (FactionData.has(player, "finds_a_way") and unlocking is not None and "met" not in techs
                and not any(tech in techs for tech in unlocking))

    @staticmethod
    def findFullPopulation(game: GamestateHelper, tile: str):
        fullPlanets = []
        tileState = game.gamestate["board"][tile]
        planetTypes = ["money", "science", "material", "neutral",
                       "moneyadv", "scienceadv", "materialadv", "neutraladv", "orbital", "disc"]
        for planetT in planetTypes:
            if f"{planetT}_pop" in tileState:
                for i, val in enumerate(tileState[f"{planetT}_pop"]):
                    if val > 0:
                        for num in range(val):
                            fullPlanets.append(f"{planetT}")
        return fullPlanets

    @staticmethod
    def getPopButtons(game, player):
        view = View()
        for pop in PopulationButtons.findEmptyPopulation(game, player):
            tile = pop.split("_")[0]
            planetT = pop.split("_")[1]
            buttonID = f"FCID{player['color']}_fillPopulation_" + pop
            adv = "adv" in planetT
            planetT = planetT.replace("adv", "")
            label = planetT.capitalize()
            if adv:
                label = "Advanced " + label
            label += f" (tile {tile})"
            view.add_item(Button(label=label, style=discord.ButtonStyle.blurple, custom_id=buttonID))
        return view

    @staticmethod
    async def startPopDrop(game: GamestateHelper, player, interaction: discord.Interaction):
        view = PopulationButtons.getPopButtons(game, player)
        if len(view.children) < 25:  # a Discord view holds at most 25 buttons
            view.add_item(Button(label="Decline", style=discord.ButtonStyle.gray,
                                 custom_id=f"FCID{player['color']}_declinePopDrop"))
        if len(PopulationButtons.findEmptyPopulation(game, player)) > 0:
            await interaction.channel.send(f"{player['player_name']},"
                                           " choose which planet you would like to put a population cube on.",
                                           view=view)
        else:
            await interaction.channel.send(f"{player['player_name']},"
                                           " the bot cannot find any empty planets for you to put population on.",
                                           view=view)

    @staticmethod
    async def declinePopDrop(game: GamestateHelper, player, interaction: discord.Interaction):
        await interaction.message.delete()

    @staticmethod
    async def fillPopulation(game: GamestateHelper, player, interaction: discord.Interaction, buttonID: str):
        tile = buttonID.split("_")[1]
        typeOfPop = buttonID.split("_")[2]
        originalPop = buttonID.split("_")[2]
        num = buttonID.split("_")[3]
        if "neutral" in typeOfPop or "orbital" in typeOfPop:
            if len(buttonID.split("_")) < 5:
                allPlayerTechs = player["military_tech"] + player["grid_tech"] + player["nano_tech"]
                optionsForPop = ["money", "science", "material"]
                if "orbital" in typeOfPop:
                    optionsForPop = FactionData.orbital_cube_types(player)
                # a grey Advanced square reached by Technology finds a Way takes any cube type
                if "adv" in typeOfPop and not PopulationButtons.finds_a_way_gap(player, originalPop):
                    if "met" not in allPlayerTechs:
                        if "adl" not in allPlayerTechs:
                            optionsForPop.remove("science")
                        if "adm" not in allPlayerTechs:
                            optionsForPop.remove("material")
                        if "ade" not in allPlayerTechs:
                            optionsForPop.remove("money")
                optionsForPop2 = optionsForPop[:]
                for planetT in optionsForPop2:
                    if player[f"{planetT}_pop_cubes"] < 2:
                        optionsForPop.remove(planetT)
                if not optionsForPop:
                    await interaction.channel.send(f"{player['player_name']}, you have no cube left that this"
                                                   " planet accepts.")
                    return
                if len(optionsForPop) > 1:
                    view = View()
                    for typeP in optionsForPop:
                        view.add_item(Button(label=typeP.capitalize(), style=discord.ButtonStyle.blurple,
                                             custom_id=(f"FCID{player['color']}_fillPopulation_"
                                                        f"{tile}_{originalPop}_{num}_{typeP}")))
                    await interaction.channel.send(f"{player['player_name']},"
                                                   " choose which type of resource the population should be.",
                                                   view=view)
                    await interaction.message.delete()
                    return
                else:
                    typeOfPop = optionsForPop[0]
            else:
                typeOfPop = buttonID.split("_")[4]
                if "orbital" in originalPop and typeOfPop not in FactionData.orbital_cube_types(player):
                    await interaction.channel.send("Your Orbitals only accept gold.")
                    return
        tech_gap = PopulationButtons.finds_a_way_gap(player, originalPop)
        if not game.add_pop_specific(originalPop, typeOfPop, int(num), tile,
                                     game.get_player_from_color(player["color"]),
                                     2 if tech_gap else 1):
            await interaction.channel.send(f"Did not have enough colony ships so failed"
                                           f" to add {typeOfPop} pop to tile {tile}")
            return
        if len(PopulationButtons.findEmptyPopulation(game, player)) < 1:
            await interaction.message.delete()
        else:
            await interaction.message.edit(view=PopulationButtons.getPopButtons(game, player))
        drawing = DrawHelper(game.gamestate)
        resourceType = typeOfPop.replace('adv', '')
        income = FactionData.income_track(player, resourceType)[player[resourceType + "_pop_cubes"] - 1]
        ships = game.gamestate["players"][game.get_player_from_color(player["color"])]["colony_ships"]
        asyncio.create_task(interaction.channel.send(f"Successfully added a {resourceType} population to tile {tile}. "
                                                     f"You now have an income of {str(income)} {resourceType}. {ships}"
                                                     f" colony ship{'s' if ships == 1 else 's'} left unexhausted.",
                                                     file=await asyncio.to_thread(drawing.board_tile_image_file, tile)))

    @staticmethod
    async def offerAncientsCube(game: GamestateHelper, player, interaction: discord.Interaction, tile: str):
        """Remnants of Ra: Power of the Ancients puts a cube on the influence disc of an artifact sector."""
        tileState = game.gamestate["board"][tile]
        if not FactionData.has(player, "artifact_disc_pop") or not tileState.get("artifact"):
            return False
        if tileState.get("disc_pop", [0])[0] or player["colony_ships"] < 1:
            return False
        view = View()
        for pop in ["money", "science", "material"]:
            if player[f"{pop}_pop_cubes"] > 0:
                view.add_item(Button(label=pop.capitalize(), style=discord.ButtonStyle.blurple,
                                     custom_id=f"FCID{player['color']}_ancientsCube_{pop}_{tile}"))
        if len(view.children) == 0:
            return False
        await interaction.channel.send(f"{player['player_name']}, your Power of the Ancients places an additional"
                                       f" population cube on your influence disc in tile {tile}."
                                       " Spend one colony ship and choose which type of cube.", view=view)
        return True

    @staticmethod
    async def placeAncientsCube(game: GamestateHelper, player, interaction: discord.Interaction, buttonID: str):
        pop, tile = buttonID.split("_")[1:3]
        if not game.add_disc_pop(pop, tile, game.get_player_from_color(player["color"])):
            await interaction.followup.send("Could not place the cube: you need an unused colony ship,"
                                            f" an empty disc and a cube on your {pop} track.", ephemeral=True)
            return
        await interaction.message.edit(view=None)
        await interaction.channel.send(f"{player['player_name']} placed a {pop} population cube"
                                       " on the influence disc.",
                                       file=await asyncio.to_thread(
                                           DrawHelper(game.gamestate).board_tile_image_file, tile))
        return True
