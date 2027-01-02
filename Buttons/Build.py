import asyncio
import discord
from Buttons.Upgrade import UpgradeButtons
from helpers import FactionData, Hive
from helpers.DrawHelper import DrawHelper
from helpers.EmojiHelper import Emoji
from helpers.GamestateHelper import GamestateHelper
from helpers.PlayerHelper import PlayerHelper
from discord.ui import View, Button


SHIP_CLASSES = ("int", "cru", "drd", "sb")


class BuildButtons:

    @staticmethod
    def raidSuffix(buttonID: str):
        """The trailing marker that keeps a nested Raid build inside its Move action."""
        if "herRaid_" not in buttonID:
            return ""
        return "_herRaid_" + buttonID.rsplit("_", 1)[1]

    @staticmethod
    def buildsLeft(player, build_apt):
        """Build units a Build action may still place, across every system it visits."""
        return max(0, build_apt - player.get("buildsThisAction", 0))

    @staticmethod
    def buildLimit(player, suffix=""):
        """Units this build may still place in the current system."""
        if suffix or player.get("pulsarBuild"):
            return 1
        if player.get("passed"):
            # Mobile Monasteries' extra Starbase unit may go in another sector
            return max(0, 1 + FactionData.starbase_react_bonus(player) - player.get("buildsThisAction", 0))
        return BuildButtons.buildsLeft(player, FactionData.action_apt(player, "build"))

    @staticmethod
    def armadaClasses(player, build):
        """Armada Orders: ship classes used by the first 3 build activations of this action."""
        if not FactionData.has(player, "armada_orders"):
            return []
        used = list(player.get("armadaBuiltClasses", []))
        remaining = max(0, 3 - player.get("buildsThisAction", len(used)))
        built = [s.split("-")[1] for s in build if s][:remaining]
        return used + [c for c in built if c in SHIP_CLASSES]

    @staticmethod
    def hiveBlocks(game, player, loc, ships, pending=()):
        """Larval Hive: ships go only where an orbital already stands. Gnats: the extra activation is an Interceptor."""
        classes = [ship.split("-")[1] if "-" in ship else ship for ship in ships if ship]
        if player.get("gnatsBuild") and any(ship != "int" for ship in classes):
            return True  # the extra Gnats build is an Interceptor, never an Orbital or Monolith
        classes = [ship for ship in classes if ship in SHIP_CLASSES]
        no_orbital = (f"{player['color']}-orb" not in game.gamestate["board"][loc]["player_ships"]
                      and not any(item.split("-")[-1] == "orb" for item in pending if item))  # same-action Orbital counts
        return bool(classes) and FactionData.has(player, "larval_hive") and no_orbital

    @staticmethod
    async def startBuild(game: GamestateHelper, player, interaction: discord.Interaction,
                         buttonID: str, player_helper: PlayerHelper):
        tiles = game.get_owned_tiles(player)
        if player.get("gnatsBuild") and FactionData.has(player, "larval_hive"):
            # Larval Hive: the Gnats Interceptor can only go where an Orbital stands
            tiles = [t for t in tiles if f"{player['color']}-orb" in game.gamestate["board"][t]["player_ships"]]
        tiles.sort()
        view = View()
        nested_raid = "herRaidBuild" in buttonID
        resume_build = "herRegroupResume" in buttonID or "phaseResume" in buttonID
        resume_after_move = "herRegroupResumeAfter" in buttonID
        if not nested_raid and not resume_build:
            await interaction.channel.send(f"{player['player_name']} is using their turn to build")
        if buttonID == "startBuild":
            player_helper.stats.pop("infinitePossibilitiesUsed", None)
        if "2" not in buttonID:
            player_helper.spend_influence_on_action("build")
            player_helper.stats["buildsThisAction"] = 0
            player_helper.stats.pop("reactNeedsStarbase", None)
            player_helper.stats.pop("armadaBuiltClasses", None)
            # a Pulsar build finished without building never cleared its one-unit limit
            player_helper.stats.pop("pulsarBuild", None)
            if FactionData.has(player, "phase_technology"):
                player_helper.stats["phaseBuildsThisAction"] = 0
                player_helper.stats["phaseSwappedThisAction"] = False
            game.update_player(player_helper)
            await interaction.message.delete()
        if buttonID == "startBuild" and (FactionData.has(player, "raid")
                                         or FactionData.has(player, "regroup")):
            player_helper.stats["herCrossUsed"] = False
            player_helper.stats["herRaidCharged"] = False
            game.update_player(player_helper)
        if nested_raid:
            await interaction.message.delete()
            moveCount = buttonID.rsplit("_", 1)[1]
            suffix = f"_herRaid_{moveCount}"
        else:
            suffix = ""
        for tile in tiles:
            view.add_item(Button(label=tile, style=discord.ButtonStyle.blurple,
                                 custom_id=f"FCID{player['color']}_buildIn_{tile}{suffix}"))
        if nested_raid:
            view.add_item(Button(label="Back to Move", style=discord.ButtonStyle.gray,
                                 custom_id=f"FCID{player['color']}_herBackToMove_{moveCount}"))
        elif (not player.get("passed") and FactionData.has(player, "regroup")
              and not player.get("herCrossUsed")
              and (buttonID == "startBuild" or resume_build)):
            view.add_item(Button(label="Move Activation (1)", style=discord.ButtonStyle.green,
                                 custom_id=f"FCID{player['color']}_herRegroupMove_before"))
        if buttonID == "startBuild":
            UpgradeButtons.addInfinitePossibilitiesButton(view, game, player, "build")
        if resume_after_move:
            view.add_item(Button(label="Finish Action", style=discord.ButtonStyle.red,
                                 custom_id=f"FCID{player['color']}_finishAction"))
        view.add_item(Button(label="Restart Turn", style=discord.ButtonStyle.gray,
                             custom_id=f"FCID{player['color']}_restartTurn"))
        message = f"{player['player_name']}, choose which tile you would like to build in."
        if (not player.get("passed") and FactionData.has(player, "regroup")
                and not player.get("herCrossUsed")
                and (buttonID == "startBuild" or resume_build)):
            message += " Regroup: this Build action also includes one Move activation."
        await interaction.channel.send(message, view=view)
        drawing = DrawHelper(game.gamestate)
        if len(tiles) > 0:
            asyncio.create_task(interaction.followup.send(file=await asyncio.to_thread(drawing.mergeLocationsFile,
                                                                                       tiles), ephemeral=True))

    @staticmethod
    async def buildIn(game: GamestateHelper, player, interaction: discord.Interaction, buttonID: str):
        loc = buttonID.split("_")[1]
        suffix = BuildButtons.raidSuffix(buttonID)
        view = View()
        view = BuildButtons.buildBuildButtonsView(interaction, "", 0, loc, view, player, game, suffix)
        await interaction.message.delete()
        buildApt = BuildButtons.buildLimit(player, suffix)
        await interaction.channel.send(f"{player['player_name']}, you have {player['materials']} materials to "
                                       f"spend on up to {str(buildApt)} units in this system.", view=view)

    @staticmethod
    async def buildShip(game: GamestateHelper, player, interaction: discord.Interaction, buttonID: str):
        build = buttonID.split("_")[1].replace("none", "").split(";")
        if "" in build:
            build.remove("")
        cost = int(buttonID.split("_")[2])
        loc = buttonID.split("_")[3]
        ship = str(buttonID.split("_")[4])
        suffix = BuildButtons.raidSuffix(buttonID)
        buildApt = BuildButtons.buildLimit(player, suffix)
        if len(build) >= buildApt or (
                FactionData.starbase_react_bonus(player) and ship != "Starbase"
                and (player.get("reactNeedsStarbase") or any(not unit.endswith("-sb") for unit in build))):
            await interaction.message.edit(content=(f"You cannot build any more units. Current build is:\n"
                                                    f"{build} for {cost} materials."))
            return
        short = GamestateHelper.getShipShortName(ship)
        if BuildButtons.hiveBlocks(game, player, loc, [short], build):
            await interaction.message.edit(content="You cannot build that ship here: ships need an Orbital in"
                                                   " the sector (Larval Hive), and the extra Gnats build is an"
                                                   " Interceptor.")
            return
        classes = BuildButtons.armadaClasses(player, build)
        built = player.get("buildsThisAction", len(player.get("armadaBuiltClasses", []))) + len(build)
        if built < 3 and short in classes:
            await interaction.message.edit(content="Armada Orders: each of the first 3 builds must be a "
                                                   "different ship class. Reset the build and pick another.")
            return
        build.append(f"{player['color']}-{GamestateHelper.getShipShortName(ship)}")
        cost += PlayerHelper.get_ship_cost(player, game.getShipShortName(ship))
        view = View()
        view = BuildButtons.buildBuildButtonsView(interaction, ";".join(build), cost, loc, view, player, game, suffix)
        await interaction.message.edit(content=f"Total cost so far of {cost}", view=view)

    @staticmethod
    async def hiveConvert(game: GamestateHelper, player, interaction: discord.Interaction, buttonID: str):
        """The Hive: pick which ship in this sector becomes the new Queen."""
        build, cost, loc = buttonID.split("_")[1:4]
        suffix = BuildButtons.raidSuffix(buttonID)
        view = View()
        for short in ("int", "cru", "drd"):
            if f"{player['color']}-{short}" in game.gamestate["board"][loc]["player_ships"]:
                price = Hive.CONVERSION_BASE - PlayerHelper.get_ship_cost(player, short)
                view.add_item(Button(label=f"{Hive.SHIP_NAMES[short]} ({price})", style=discord.ButtonStyle.blurple,
                                     emoji=Emoji.getEmojiByName(player["color"] + short),
                                     custom_id=f"FCID{player['color']}_hiveConvertShip_{build}_{cost}_{loc}_{short}{suffix}"))
        view.add_item(Button(label="Reset Build", style=discord.ButtonStyle.gray,
                             custom_id=f"FCID{player['color']}_buildIn_{loc}{suffix}"))
        await interaction.message.edit(content="Queen: choose the ship to convert. You pay the difference between"
                                               " its cost and 10 Materials, and it takes the whole Build action.",
                                       view=view)

    @staticmethod
    async def hiveConvertShip(game: GamestateHelper, player, interaction: discord.Interaction, buttonID: str,
                              player_helper: PlayerHelper):
        build, cost, loc, short = buttonID.split("_")[1:5]
        suffix = BuildButtons.raidSuffix(buttonID)
        if (not Hive.has_queen(player) or player["ship_stock"][3] < 1 or short not in ("int", "cru", "drd")
                or f"{player['color']}-{short}" not in game.gamestate["board"][loc]["player_ships"]):
            await interaction.followup.send("That ship cannot become the Queen.", ephemeral=True)
            return
        player_helper.stats["hiveConvert"] = {"loc": loc, "ship": short}
        game.update_player(player_helper)
        cost = int(cost) + Hive.CONVERSION_BASE - PlayerHelper.get_ship_cost(player, short)
        view = BuildButtons.buildBuildButtonsView(interaction, f"{player['color']}-sb", cost, loc, View(), player,
                                                  game, suffix)
        await interaction.message.edit(content=f"Total cost so far of {cost}", view=view)

    @staticmethod
    def buildBuildButtonsView(interaction: discord.Interaction, build: str, cost, build_loc, view: View, player,
                              game: GamestateHelper, suffix: str = ""):
        ships = ["Interceptor", "Cruiser", "Dreadnought", "Starbase", "Orbital", "Monolith"]
        if build == "":
            build = "none"
        shipsShort = ["int", "cru", "drd", "sb"]

        if "stb" not in player["military_tech"] or not player.get("starbase_parts") or Hive.has_queen(player):
            ships.remove("Starbase")  # the Hive have no Starbases; the Queen comes from "Queen (convert)"
        converting = Hive.has_queen(player) and f"{player['color']}-sb" in build.split(";")
        if "orb" not in player["nano_tech"] or "orb" in build:
            ships.remove("Orbital")
        if "mon" not in player["nano_tech"] or "mon" in build:
            ships.remove("Monolith")
        if converting:
            ships.clear()  # a conversion is the whole Build action
        player_ships = game.gamestate["board"][build_loc]["player_ships"]
        for shipInTile in player_ships:
            if "orb" in shipInTile and "Orbital" in ships:
                ships.remove("Orbital")
            if "mon" in shipInTile and "Monolith" in ships:
                ships.remove("Monolith")
        queued = [ship for ship in build.split(";") if ship not in ("", "none")]
        used = BuildButtons.armadaClasses(player, queued)
        built = player.get("buildsThisAction", len(player.get("armadaBuiltClasses", [])))
        if built + len(queued) >= 3:
            used = []
        if len(queued) >= BuildButtons.buildLimit(player, suffix):
            ships.clear()  # build limit reached: only the finish button is left
        # same trades the spend step offers: science and money convert to materials
        budget = PlayerHelper.build_budget(player)
        # a react's non-Starbase unit leaves only the Starbase-only bonus activation (see buildShip)
        starbase_only = FactionData.starbase_react_bonus(player) and (
            player.get("reactNeedsStarbase") or any(not unit.endswith("-sb") for unit in queued))
        for counter, ship in enumerate(ships):
            if starbase_only and ship != "Starbase":
                continue
            ship_short = game.getShipShortName(ship)
            if ship_short in used or BuildButtons.hiveBlocks(game, player, build_loc, [ship_short],
                                                                           build.replace("none", "").split(";")):
                continue
            remaining = 10
            if counter < len(player["ship_stock"]) and "Orb" not in ship and "Mon" not in ship:
                remaining = player["ship_stock"][counter]
                if shipsShort[counter] in build:
                    remaining -= build.count(shipsShort[counter])
            ship_cost = PlayerHelper.get_ship_cost(player, ship_short)
            buttonElements = [f"FCID{player['color']}", "buildShip", build, str(cost), build_loc, ship]
            if remaining > 0 and int(cost) + ship_cost <= budget:
                if ship != "Monolith":
                    shipEmoji = Emoji.getEmojiByName(player['color'] + game.getShipShortName(ship))
                    if ship == "Orbital":
                        shipEmoji = Emoji.getEmojiByName("orb")
                    view.add_item(Button(label=f"{ship} ({ship_cost})", emoji=shipEmoji,
                                         style=discord.ButtonStyle.blurple,
                                         custom_id="_".join(buttonElements) + suffix))
                else:
                    view.add_item(Button(label=f"{ship} ({ship_cost})",
                                         style=discord.ButtonStyle.blurple,
                                         custom_id="_".join(buttonElements) + suffix))
        if (Hive.has_queen(player) and build == "none" and player["ship_stock"][3] >= 1
                and player.get("buildsThisAction", 0) == 0
                and any(f"{player['color']}-{short}" in player_ships for short in ("int", "cru", "drd"))):
            view.add_item(Button(label="Queen (convert)", style=discord.ButtonStyle.green,
                                 custom_id=f"FCID{player['color']}_hiveConvert_{build}_{cost}_{build_loc}{suffix}"))
        buttonElements = [f"FCID{player['color']}", "finishBuild", build, str(cost), build_loc]
        if build != "none":
            view.add_item(Button(label="Finished In This System", style=discord.ButtonStyle.red,
                                 custom_id="_".join(buttonElements) + suffix))
        elif not suffix:  # a Raid build returns via Back to Move; finishing here could skip the Move disc
            view.add_item(Button(label="Finish Action", style=discord.ButtonStyle.red,
                                 custom_id=f"FCID{player['color']}_finishAction"))
        view.add_item(Button(label="Reset Build", style=discord.ButtonStyle.gray,
                             custom_id=f"FCID{player['color']}_buildIn_{build_loc}" + suffix))
        if suffix:
            view.add_item(Button(label="Back to Move", style=discord.ButtonStyle.gray,
                                 custom_id=f"FCID{player['color']}_herBackToMove_{suffix.rsplit('_', 1)[1]}"))
        view.add_item(Button(label="Restart Turn", style=discord.ButtonStyle.gray,
                             custom_id=f"FCID{player['color']}_restartTurn"))
        return view

    @staticmethod
    async def finishBuild(game: GamestateHelper, player, interaction: discord.Interaction, buttonID: str):
        build = buttonID.split("_")[1].replace("none", "").split(";")
        cost = buttonID.split("_")[2]
        loc = buttonID.split("_")[3]
        suffix = BuildButtons.raidSuffix(buttonID)
        view = View()
        view = BuildButtons.buildBuildSpendButtonsView(game, interaction, player, ";".join(build),
                                                       cost, loc, view, str(player['materials']),
                                                       str(player['science']), str(player['money']), "0", suffix)
        player["buildSpendOpen"] = True
        game.update()
        await interaction.message.delete()
        await interaction.channel.send(f"Total cost: {cost}\n"
                                       f"Available resources: Materials-{player['materials']}"
                                       f" Science-{player['science']} Money-{player['money']}", view=view)

    @staticmethod
    async def spendMaterial(game: GamestateHelper, player, interaction: discord.Interaction, buttonID: str):
        build = buttonID.split("_")[1]
        cost = buttonID.split("_")[2]
        loc = buttonID.split("_")[3]
        material = int(buttonID.split("_")[4])
        science = buttonID.split("_")[5]
        money = buttonID.split("_")[6]
        spent = int(buttonID.split("_")[7])
        matSpent = int(buttonID.split("_")[8])
        suffix = BuildButtons.raidSuffix(buttonID)
        material -= matSpent
        spent += matSpent
        material = str(material)
        spent = str(spent)
        view = View()
        view = BuildButtons.buildBuildSpendButtonsView(game, interaction, player, build, cost,
                                                       loc, view, material, science, money, spent, suffix)
        await interaction.message.edit(content=f"Total cost: {cost}"
                                       f"\nAvailable resources: Materials-{material} Science-{science} Money-{money}"
                                       f"\nResources spent: {spent}", view=view)

    async def convertResource(game: GamestateHelper, player, interaction: discord.Interaction, buttonID: str):
        build = buttonID.split("_")[1]
        cost = buttonID.split("_")[2]
        loc = buttonID.split("_")[3]
        material = buttonID.split("_")[4]
        science = int(buttonID.split("_")[5])
        money = int(buttonID.split("_")[6])
        spent = int(buttonID.split("_")[7])
        resource = buttonID.split("_")[8]
        suffix = BuildButtons.raidSuffix(buttonID)
        ratio = FactionData.of(player).get("money_trade_ratio", 1) if resource == "Money" else 1
        spent += ratio
        if resource == "Science":
            science -= FactionData.trade_value(player, "science")
        else:
            money -= player["trade_value"]
        # the 3:2 trade buys two materials, so an odd cost leaves one of them with the player
        if spent > int(cost):
            material = str(int(material) + spent - int(cost))
            spent = int(cost)
        science = str(science)
        money = str(money)
        spent = str(spent)
        view = View()
        view = BuildButtons.buildBuildSpendButtonsView(game, interaction, player, build, cost,
                                                       loc, view, material, science, money, spent, suffix)
        await interaction.message.edit(content=f"Total cost: {cost}"
                                       f"\nAvailable resources: Materials-{material} Science-{science} Money-{money}"
                                       f"\nResources spent: {spent}", view=view)

    @staticmethod
    def buildBuildSpendButtonsView(game: GamestateHelper, interaction: discord.Interaction, player,
                                   build: str, cost: str, build_loc: str, view: View,
                                   material: str, science: str, money: str, spent: str, suffix: str = ""):
        num = min(max(0, int(cost) - int(spent)), int(material))
        buttonElements = [f"FCID{player['color']}", "spendMaterial", build, str(cost),
                          build_loc, material, science, money, spent, str(num)]
        if num > 0 and int(spent) < int(cost):
            view.add_item(Button(label=f"Materials ({str(num)})", style=discord.ButtonStyle.blurple,
                                 custom_id="_".join(buttonElements) + suffix))

        elements = ["Science", "Money"]
        for resource in elements:
            tradeVal = FactionData.trade_value(player, resource.lower())
            buttonElements = [f"FCID{player['color']}", "convertResource", build, str(cost),
                              build_loc, material, science, money, spent, resource]
            if resource == "Science":
                if int(science) >= tradeVal and int(spent) < int(cost):
                    view.add_item(Button(label=f"{resource} ({str(tradeVal)}:1)", style=discord.ButtonStyle.gray,
                                         custom_id="_".join(buttonElements) + suffix))
            if resource == "Money":
                if int(money) >= tradeVal and int(spent) < int(cost):
                    ratio = FactionData.of(player).get("money_trade_ratio", 1)
                    view.add_item(Button(label=f"{resource} ({str(tradeVal)}:{ratio})", style=discord.ButtonStyle.gray,
                                         custom_id="_".join(buttonElements) + suffix))

        buttonElements = [f"FCID{player['color']}", "finishSpendForBuild", build, build_loc, material, science, money]
        if int(spent) >= int(cost):
            view.add_item(Button(label="Finish Build In This System", style=discord.ButtonStyle.red,
                                 custom_id="_".join(buttonElements) + suffix))
        if suffix:
            view.add_item(Button(label="Back to Move", style=discord.ButtonStyle.gray,
                                 custom_id=f"FCID{player['color']}_herBackToMove_{suffix.rsplit('_', 1)[1]}"))
        view.add_item(Button(label="Restart Turn", style=discord.ButtonStyle.gray,
                             custom_id=f"FCID{player['color']}_restartTurn"))
        return view

    @staticmethod
    async def finishSpendForBuild(game: GamestateHelper, player, interaction: discord.Interaction,
                                  buttonID: str, player_helper: PlayerHelper):
        build = buttonID.split("_")[1].replace("none", "").split(";")
        loc = buttonID.split("_")[2]
        material = int(buttonID.split("_")[3])
        science = int(buttonID.split("_")[4])
        money = int(buttonID.split("_")[5])
        suffix = BuildButtons.raidSuffix(buttonID)
        moveCount = int(suffix.rsplit("_", 1)[1]) if suffix else 0
        if player.get("actionFinished"):
            await interaction.channel.send("That action has already finished. Nothing was built.")
            return
        if player.get("buildSpendOpen") is False:
            await interaction.channel.send("That build spend was already finished. Nothing was built.")
            return
        if BuildButtons.buildLimit(player_helper.stats, suffix) < len(build):
            await interaction.channel.send("You cannot build any more units. Nothing was built.")
            return
        if BuildButtons.hiveBlocks(game, player, loc, build, build):
            await interaction.channel.send("Larval Hive: ships can only be built in a sector with an Orbital"
                                           " (the extra Gnats build is an Interceptor). Nothing was built.")
            return
        classes = BuildButtons.armadaClasses(player, build)
        if len(set(classes)) < len(classes):  # stale or repeated Spend button
            await interaction.channel.send("Armada Orders: each of the first 3 builds must be a different "
                                           "ship class. Nothing was built.")
            return
        queen = f"{player['color']}-sb"
        if Hive.has_queen(player) and queen in build:
            converted = player_helper.stats.pop("hiveConvert", None)
            old = f"{player['color']}-{converted['ship']}" if converted else None
            if (player["ship_stock"][3] < 1 or len(build) != 1 or not converted or converted["loc"] != loc
                    or old not in game.gamestate["board"][loc]["player_ships"]):
                await interaction.followup.send("The ship to convert is no longer there. Reset the build.",
                                                ephemeral=True)
                return
            game.remove_units([old], loc)
        game.add_units(build, loc)
        game.fixshipsOrder(loc)
        summary = ""
        textSum = ""
        for ship in build:

            shortName = ship.split("-")[1]
            if shortName != "mon" and shortName != "orb":
                shipEmoji = Emoji.getEmojiByName(player['color'] + shortName)
                textSum += shipEmoji + " "
            summary += " " + Hive.ship_label(player, game.getShipFullName(shortName))
            textSum += Hive.ship_label(player, game.getShipFullName(shortName)).capitalize() + "\n"
        if suffix and moveCount == 1 and not player.get("herRaidCharged"):
            # Raid's build before the first move spends the Move action's disc now;
            # moveTo then skips it so the action still uses exactly one disc.
            player_helper.spend_influence_on_action("move")
            player_helper.stats["herRaidCharged"] = True
        player_helper.specifyDetailsOfAction("Built " + summary + " in " + loc + ".")
        player_helper.stats["science"] = science
        player_helper.stats["materials"] = material
        player_helper.stats["money"] = money
        if player.get("buildSpendOpen") is True:
            player_helper.stats["buildSpendOpen"] = False
        if suffix:
            player_helper.stats["herCrossUsed"] = True
        player_helper.stats["buildsThisAction"] = player_helper.stats.get("buildsThisAction", 0) + len(build)
        if classes:
            player_helper.stats["armadaBuiltClasses"] = classes
        # a react's non-Starbase unit leaves only the Starbase-only bonus activation, in any sector
        player_helper.stats["reactNeedsStarbase"] = bool(
            FactionData.starbase_react_bonus(player) and not any(u.endswith("-sb") for u in build))
        if Hive.has_queen(player) and queen in build:  # converting a ship into the Queen takes a full Build action
            player_helper.stats["buildsThisAction"] = max(FactionData.action_apt(player, "build"),
                                                           player_helper.stats["buildsThisAction"])
        game.update_player(player_helper)
        drawing = DrawHelper(game.gamestate)
        await interaction.channel.send("This is what the tile looks like after the build. They built the following:\n"
                                       + textSum,
                                       file=await asyncio.to_thread(drawing.board_tile_image_file, loc))
        if suffix:
            if moveCount <= FactionData.action_apt(player, "move"):
                await interaction.message.delete()
                from Buttons.Move import MoveButtons
                await MoveButtons.startMove(game, player, interaction,
                                            f"startMove_{moveCount}_herRaidResume", False)
            else:
                from Buttons.Turn import TurnButtons
                await TurnButtons.finishAction(player, game, interaction, player_helper)
            return
        buildApt = FactionData.action_apt(player, "build")
        pulsar_build = player.get("pulsarBuild")
        if player.get("passed") or pulsar_build:
            buildApt = 1
            if pulsar_build:
                player_helper.stats["pulsarBuild"] = False
                game.update_player(player_helper)
        view2 = View()
        if not pulsar_build and BuildButtons.buildLimit(player_helper.stats) > 0:
            view2.add_item(Button(label="Build Somewhere Else", style=discord.ButtonStyle.red,
                                  custom_id="startBuild2_deleteMsg"))
        if (FactionData.has(player, "regroup") and not player.get("passed")
                and not pulsar_build and not player.get("herCrossUsed")):
            view2.add_item(Button(label="Move Activation (1)", style=discord.ButtonStyle.green,
                                  custom_id=f"FCID{player['color']}_herRegroupMove_after"))
        # a Pulsar build is not a Build action, so it earns no extra upgrade activation
        if not pulsar_build:
            # first or LAST activation only: taking it after a build ends the action
            UpgradeButtons.addInfinitePossibilitiesButton(view2, game, player, "finish")
        if FactionData.has(player, "phase_technology"):
            player_helper.stats["phaseBuildsThisAction"] = (
                player_helper.stats.get("phaseBuildsThisAction", 0) + len(build))
            game.update_player(player_helper)
            if (not player_helper.stats.get("phaseSwappedThisAction", False)
                    and player_helper.stats["phaseBuildsThisAction"] < buildApt):
                view2.add_item(Button(label="Swap for Upgrade", style=discord.ButtonStyle.green,
                                      custom_id=f"FCID{player['color']}_phaseTechUpgrade"))
        view2.add_item(Button(label="Finish Action", style=discord.ButtonStyle.red,
                              custom_id=f"FCID{player['color']}_finishAction"))
        await interaction.channel.send(f"{player['player_name']} use buttons to finish the action or"
                                       " potentially build somewhere else.", view=view2)
        await interaction.message.delete()

    @staticmethod
    async def phaseTechUpgrade(game: GamestateHelper, player, interaction: discord.Interaction,
                               buttonID: str, player_helper: PlayerHelper):
        """Phase Technology: spend the remaining Build activation as an Upgrade 1 activation."""
        from Buttons.Upgrade import UpgradeButtons
        buildApt = FactionData.action_apt(player, "build")
        if player.get("passed") or player.get("pulsarBuild"):
            buildApt = 1
        if not FactionData.has(player, "phase_technology"):
            await interaction.followup.send("Your faction cannot swap a Build activation for an Upgrade.",
                                            ephemeral=True)
            return
        if player_helper.stats.get("phaseSwappedThisAction", False):
            await interaction.followup.send("You already swapped a Build activation this action.", ephemeral=True)
            return
        if player_helper.stats.get("phaseBuildsThisAction", 0) < 1:
            await interaction.followup.send("Phase Technology swaps a later Build activation, not the first.",
                                            ephemeral=True)
            return
        if player_helper.stats.get("phaseBuildsThisAction", 0) >= buildApt:
            await interaction.followup.send("This action has no Build activation left to swap.", ephemeral=True)
            return
        player_helper.stats["phaseSwappedThisAction"] = True
        player_helper.stats["phaseBuildsThisAction"] += 1
        # the swap spends one Build activation, so it also counts against the units left
        player_helper.stats["buildsThisAction"] = player_helper.stats.get("buildsThisAction", 0) + 1
        game.update_player(player_helper)
        await UpgradeButtons.startUpgrade(game, player, interaction, True, "phase", "1")
