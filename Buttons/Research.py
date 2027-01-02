import asyncio
import json
import discord
from Buttons.DiscoveryTile import DiscoveryTileButtons
from Buttons.Shrine import ShrineButtons
from helpers.DrawHelper import DrawHelper
from helpers.EmojiHelper import Emoji
from helpers import FactionData
from helpers.GamestateHelper import GamestateHelper
from helpers.PlayerHelper import PlayerHelper
from discord.ui import View, Button


class ResearchButtons:
    @staticmethod
    async def handle_wild_tech_selection(view: View, tech_details, tech, player, setup=False):
        for tech_type, button_style in [("military", discord.ButtonStyle.red),
                                        ("grid", discord.ButtonStyle.green),
                                        ("nano", discord.ButtonStyle.gray)]:
            cost = ResearchButtons.calculate_cost(tech_details, tech_type, player)
            if FactionData.tech_count(player, tech_type) >= FactionData.tech_track_max(player) \
                    or (setup and cost > player["science"]):
                continue
            view.add_item(Button(label=f"{tech_type.capitalize()} ({cost})",
                                 style=button_style,
                                 custom_id=f"FCID{player['color']}_getTech_{tech}_{tech_type}{'_setup' if setup else ''}"))
        if setup:
            view.add_item(Button(label="No thanks", style=discord.ButtonStyle.red,
                                 custom_id=f"FCID{player['color']}_declineSetupTech"))
        return view

    @staticmethod
    async def handle_specific_tech_selection(interaction: discord.Interaction, game: GamestateHelper,
                                             player, player_helper: PlayerHelper, tech_details, tech_type, tech,
                                             free=False):
        pending_task = True
        seat = game.get_player_from_color(player["color"])
        is_setup = any([seat, task] in game.preGameTasks() for task in ("setup_tech", "cheapest_tech"))
        cost = 0 if free else ResearchButtons.calculate_cost(tech_details, tech_type, player)
        surcharge = 0
        if (FactionData.has(player, "tech_masters") and tech_details["track"] != "any"
                and tech_type != tech_details["track"]):
            extra = FactionData.tech_masters_extra(player)
            surcharge = extra["first"] + extra["step"] * player.get("techMasterUses", 0)
        if not free and not is_setup and cost > ResearchButtons.getPlayerTotalAvailableScience(player, game):
            await interaction.followup.send("You do not have enough resources to research that technology.",
                                            ephemeral=True)
            return False
        game.playerResearchTech(game.get_player_from_color(player["color"]), tech, tech_type)
        if (FactionData.has(player, "tech_masters") and tech_details["track"] != "any"
                and tech_type != tech_details["track"]):
            player_helper.stats["techMasterUses"] = player_helper.stats.get("techMasterUses", 0) + 1
            game.update_player(player_helper)
        with open("data/techs.json", "r") as f:
            tech_data = json.load(f)
        tech_details = tech_data.get(tech)
        image = DrawHelper.show_tech_ref_image(tech_details["name"], tech_details['track'])
        pricing = (f" Tech Masters: {cost - surcharge} base + {surcharge} extra = {cost} science."
                   if surcharge else "")
        if isinstance(free, str):  # a named free tech (Buy 1 Get 1 Free)
            pricing = f" {free}: no science paid."
        await interaction.channel.send(f"{player['player_name']} acquired the tech {tech_details['name']}.{pricing}",
                                       file=image)
        player_helper.specifyDetailsOfAction(f"Researched {tech_details['name']}.")
        player_helper.stats.pop("researchOwed", None)
        if free:
            pass
        elif player["science"] >= cost:
            msg = player_helper.adjust_science(-cost)
            game.update_player(player_helper)
            await interaction.channel.send(msg)
        else:
            paid = min(cost, player["science"])
            view = View()
            trade_value = FactionData.science_trade_value(player)
            val = paid
            for resource_type, button_style in [("materials", discord.ButtonStyle.gray),
                                                ("money", discord.ButtonStyle.blurple)]:
                if player[resource_type] >= trade_value:
                    ratio = FactionData.of(player).get("money_trade_ratio", 1) if resource_type == "money" else 1
                    val += player[resource_type] // trade_value * ratio
                    view.add_item(Button(label=f"Pay {trade_value} {resource_type.capitalize()}",
                                         style=button_style,
                                         custom_id=f"FCID{player['color']}_payAtRatio_{resource_type}_{trade_value}_research"))
            if player["colony_ships"] > 0 and FactionData.has(player, "colony_ship_resources"):
                emojiC = Emoji.getEmojiByName("colony_ship")
                view.add_item(Button(label="Get 1 Science", style=discord.ButtonStyle.red, emoji=emojiC,
                                     custom_id=f"FCID{player['color']}_magColShipForSpentResource_science"))
            view.add_item(Button(label="Done Paying", style=discord.ButtonStyle.red,
                                 custom_id=f"FCID{player['color']}_deleteMsg"))
            if val < cost:
                view2 = View()
                view2.add_item(Button(label="Restart Turn", style=discord.ButtonStyle.gray,
                                      custom_id=f"FCID{player['color']}_restartTurn"))
                await interaction.channel.send(f"Attempted to pay a cost of {str(cost)} but you did not have enough. "
                                               "Please restart the turn or manually adjust resources"
                                               " if for some reason you should have more", view=view2)
                return
            owed = player.get("researchOwed", 0) + cost - paid
            player_helper.stats["researchOwed"] = owed
            msg = player_helper.adjust_science(-paid)
            game.update_player(player_helper)
            money_ratio = FactionData.of(player).get("money_trade_ratio", 1)
            owed_note = f" {owed} Science still owed for this research.\n"
            if money_ratio > 1:
                await interaction.channel.send(f"Attempted to pay a cost of {str(cost)}{msg}.\n{owed_note}"
                                               "Please pay the rest of the cost by trading other resources "
                                               f"at your materials ratio of {trade_value}:1 or your money"
                                               f" ratio of {trade_value}:{money_ratio}.")
            else:
                await interaction.channel.send(f"Attempted to pay a cost of {str(cost)}{msg}.\n{owed_note}"
                                               "Please pay the rest of the cost by trading other resources"
                                               f" at your trade ratio ({trade_value}:1).")
            await interaction.channel.send("Payment buttons", view=view)

        if tech_details["art_pt"] != 0:
            view = View()
            for resource_type, button_style in [("materials", discord.ButtonStyle.gray),
                                                ("money", discord.ButtonStyle.blurple),
                                                ("science", discord.ButtonStyle.green)]:
                view.add_item(Button(label=f"Gain 5 {resource_type.capitalize()}",
                                     style=button_style,
                                     custom_id=f"FCID{player['color']}_gain5resource_{resource_type}"))
            done_button = "finishSetupResources" if is_setup else "deleteMsg"
            view.add_item(Button(label="Done Gaining", style=discord.ButtonStyle.red,
                                 custom_id=f"FCID{player['color']}_{done_button}"))
            pending_task = "setup_resources"
            await interaction.channel.send("You may gain 5 of any type of resource for each artifact you have.",
                                           view=view)
        if tech_details["infdisc"] == 2:
            if player_helper.upkeepCosts() == 0:
                new_upkeep = "0"
            else:
                new_upkeep = f"-{player_helper.upkeepCosts()}"
            await interaction.channel.send(f"{interaction.user.mention}, after researching this tech your upkeep cost is now {new_upkeep}.")
        if tech == "wap":
            pending_task = "setup_warp"
            view = View()
            seenTiles = []
            for tile in player["owned_tiles"]:
                if tile not in seenTiles:
                    seenTiles.append(tile)
                    view.add_item(Button(label=tile, style=discord.ButtonStyle.blurple,
                                         custom_id=f"FCID{player['color']}_placeWarpPortal_{tile}"))
            await interaction.channel.send("Choose which tile you would like to place the warp tile in", view=view)
        if tech_details["dtile"] != 0:
            game.addDiscTile(game.getLocationFromID(player["home_planet"]))
            offered = await DiscoveryTileButtons.exploreDiscoveryTile(
                game, game.getLocationFromID(player["home_planet"]), interaction, player)
            if offered:
                pending_task = "discovery_tile"
        lenTech = len(player[f"{tech_type}_tech"])
        if lenTech == 4 and "magDiscTileUsed" in player and not player.get("magDiscTileUsed"):
            await interaction.channel.send(player["player_name"] + " due to researching your fourth tech"
                                           " for the first time this game as Magellan, you get a discovery tile")
            game.addDiscTile(game.getLocationFromID(player["home_planet"]))
            game.useMagDisc(game.get_player_from_color(player["color"]))
            offered = await DiscoveryTileButtons.exploreDiscoveryTile(
                game, game.getLocationFromID(player["home_planet"]), interaction, player)
            if offered:
                pending_task = "discovery_tile"
        if not free and not is_setup:
            await ResearchButtons.offerFreeSecondTech(game, player, interaction, tech_type, cost)
        await ResearchButtons.offerAncientInstinctUpgrade(game, player, interaction, tech, tech_details)
        return pending_task

    @staticmethod
    async def offerFreeSecondTech(game: GamestateHelper, player, interaction: discord.Interaction,
                                  first_tray: str, first_cost: int):
        """Buy 1 Get 1 Free: a second tech in a different tray costing no more than the first, for free."""
        if not FactionData.has(player, "buy_one_get_one"):
            return
        player.pop("freeTechOffer", None)
        with open("data/techs.json", "r") as f:
            tech_data = json.load(f)
        styles = {"military": discord.ButtonStyle.red, "grid": discord.ButtonStyle.green,
                  "nano": discord.ButtonStyle.blurple}
        buttons = []
        owned = player["military_tech"] + player["grid_tech"] + player["nano_tech"]
        for tech in dict.fromkeys(game.gamestate["available_techs"]):
            details = tech_data.get(tech)
            if not details or tech in owned:
                continue
            trays = ("military", "grid", "nano") if details["track"] == "any" else (details["track"],)
            for tray in trays:
                if tray == first_tray or len(player[f"{tray}_tech"]) >= FactionData.tech_track_max(player):
                    continue
                cost = ResearchButtons.calculate_cost(details, tray, player)
                if cost <= first_cost:
                    buttons.append((cost, Button(label=f"{details['name']} ({cost}) - {tray.capitalize()}",
                                                 style=styles[tray],
                                                 custom_id=f"FCID{player['color']}_getTech_{tech}_{tray}_free")))
        if buttons:
            player["freeTechOffer"] = {"tray": first_tray, "max_cost": first_cost}
        game.update_player(PlayerHelper(game.get_player_from_color(player["color"]), player))
        if not buttons:
            return
        buttons = [button for _cost, button in sorted(buttons, key=lambda entry: entry[0])]
        buttons.append(Button(label="Decline free tech", style=discord.ButtonStyle.red,
                              custom_id=f"FCID{player['color']}_declineFreeTech"))
        for start in range(0, len(buttons), 25):
            view = View()
            for button in buttons[start:start + 25]:
                view.add_item(button)
            await interaction.channel.send(
                f"{player['player_name']}, Buy 1 Get 1 Free: choose a second tech, in a different tray than"
                f" {first_tray}, costing at most {first_cost}, for free." if start == 0 else "More free techs:",
                view=view)

    @staticmethod
    async def offerSetupTech(game: GamestateHelper, player, interaction: discord.Interaction):
        """Techno-Mages may spend part of their initial science on one technology before the game begins."""
        if not FactionData.has(player, "setup_tech"):
            return False
        view = View()
        view.add_item(Button(label="Buy 1 Technology", style=discord.ButtonStyle.blurple,
                             custom_id=f"FCID{player['color']}_setupTech"))
        view.add_item(Button(label="No thanks", style=discord.ButtonStyle.red,
                             custom_id=f"FCID{player['color']}_declineSetupTech"))
        await interaction.channel.send(f"{player['player_name']}, you may spend part of your initial science to"
                                       " buy 1 technology before the game begins if you wish.", view=view)
        return True

    @staticmethod
    def cheapest_techs(game: GamestateHelper):
        """The available Tech Tiles with the lowest printed cost (ties are the player's choice)."""
        with open("data/techs.json", "r") as f:
            tech_data = json.load(f)
        available = [tech for tech in game.gamestate["available_techs"] if tech in tech_data]
        lowest = min((tech_data[tech]["base_cost"] for tech in available), default=None)
        cheapest = [tech for tech in available if tech_data[tech]["base_cost"] == lowest]
        # the deck holds several copies of a tile, but the choice is the tech, not the copy
        return list(dict.fromkeys(cheapest))

    @staticmethod
    async def offerCheapestTech(game: GamestateHelper, player, interaction: discord.Interaction):
        """The Spiral take a Tech Tile with the lowest printed cost for free when selected as the empire."""
        if not FactionData.has(player, "mind"):
            return False
        with open("data/techs.json", "r") as f:
            tech_data = json.load(f)
        view = View()
        for tech in ResearchButtons.cheapest_techs(game):
            view.add_item(Button(label=tech_data[tech]["name"], style=discord.ButtonStyle.blurple,
                                 custom_id=f"FCID{player['color']}_cheapestTech_{tech}"))
        if not view.children:
            return False
        await interaction.channel.send(f"{player['player_name']}, take one Tech Tile with the lowest printed cost"
                                       " for free.", view=view)
        return True

    @staticmethod
    async def cheapestTech(game: GamestateHelper, player, player_helper: PlayerHelper,
                           interaction: discord.Interaction, buttonID: str):
        tech = buttonID.split("_")[1]
        if tech not in ResearchButtons.cheapest_techs(game):
            await interaction.followup.send("That is not one of the cheapest available technologies.",
                                            ephemeral=True)
            return False
        with open("data/techs.json", "r") as f:
            tech_details = json.load(f)[tech]
        # one shared line: the tray only matters for where a wild tile is filed
        tech_type = "military" if tech_details["track"] == "any" else tech_details["track"]
        message = interaction.message
        result = await ResearchButtons.handle_specific_tech_selection(
            interaction, game, player, player_helper, tech_details, tech_type, tech, free=True)
        if result is not False:
            await message.delete()
        return result

    @staticmethod
    async def offerAncientInstinctUpgrade(game: GamestateHelper, player, interaction: discord.Interaction,
                                         tech: str, tech_details):
        if not (FactionData.has(player, "upgrade_after_research")
                or FactionData.has(player, "organic_tech")):
            return
        with open("data/parts.json", "r") as f:
            if tech not in json.load(f):
                return
        ability = "Ancient Instinct" if FactionData.has(player, "upgrade_after_research") else "Organic Tech"
        player["researchUpgrade"] = tech
        game.update_player(PlayerHelper(game.get_player_from_color(player["color"]), player))
        view = View()
        view.add_item(Button(label="Perform Upgrade 1", style=discord.ButtonStyle.blurple,
                             custom_id=f"FCID{player['color']}_ancientInstinctUpgrade_{tech}_offer"))
        await interaction.channel.send(f"{player['player_name']}, {ability} lets you perform one "
                                       f"free upgrade using {tech_details['name']}.", view=view)

    @staticmethod
    async def placeWarpPortal(interaction: discord.Interaction, game: GamestateHelper, player, customID):
        loc = customID.split("_")[1]
        game.addWarpPortal(loc)
        await interaction.channel.send(interaction.user.mention + " added a warp portal to tile " + loc)
        await interaction.message.delete()

    @staticmethod
    def calculate_cost(tech_details, tech_type, player):
        max_techs = FactionData.tech_track_max(player)
        wrong_tray = (FactionData.has(player, "tech_masters") and tech_details["track"] != "any"
                      and tech_type != tech_details["track"])
        # like a Rare Tech, the discount follows the tray the tile goes into
        discount_track = tech_type
        prev_tech_count = 0
        if discount_track != "any":
            prev_tech_count = min(FactionData.tech_count(player, discount_track), max_techs - 1)
        else:
            for track in ("nano", "grid", "military"):
                if FactionData.tech_count(player, track) < max_techs:
                    prev_tech_count = max(FactionData.tech_count(player, track), prev_tech_count)
        track = FactionData.tech_track(player)
        discount = track[max_techs - 1 - prev_tech_count]
        for rep in player["reputation_track"]:
            if isinstance(rep, str):
                rep = rep.lower()
                if "tech discount" in rep:
                    discount -= 1
        cost = max(tech_details["base_cost"] + discount, tech_details["min_cost"])
        if wrong_tray:
            # Tech Masters: placing a Tech in the wrong tray costs extra, never discounted.
            extra = FactionData.tech_masters_extra(player)
            cost += extra["first"] + extra["step"] * player.get("techMasterUses", 0)
        return cost

    @staticmethod
    def getPlayerTotalAvailableScience(player, game):
        extra = 0
        if player.get("colony_ships", 0) > 0 and FactionData.has(player, "colony_ship_resources"):
            extra += player["colony_ships"]
        trade_value = FactionData.science_trade_value(player)
        money_value = player["money"] // trade_value
        money_value *= FactionData.of(player).get("money_trade_ratio", 1)

        return player["science"] + money_value + (player["materials"] // trade_value) + extra

    @staticmethod
    async def startResearch(game: GamestateHelper, player, player_helper: PlayerHelper,
                            interaction: discord.Interaction, buttonCommand: bool, setup: bool = False):
        if not setup:
            await interaction.channel.send(f"{player['player_name']} is using their turn to research")
        if buttonCommand:
            player_helper.stats.pop("researchOwed", None)
            player_helper.spend_influence_on_action("research")
            game.update_player(player_helper)
        drawing = DrawHelper(game.gamestate)
        view = View()
        view2 = View()
        techsAvailable = game.gamestate["available_techs"]
        with open("data/techs.json", "r") as f:
            tech_data = json.load(f)

        tech_groups = {
            "military": [],
            "grid": [],
            "nano": [],
            "any": []
        }
        # Group techs by type and calculate their costs
        for tech in techsAvailable:
            tech_details = tech_data.get(tech)
            if tech_details:
                tech_type = tech_details["track"]
                if not setup and FactionData.has(player, "tech_masters") and tech_type != "any":
                    costs = [ResearchButtons.calculate_cost(tech_details, track, player)
                             for track in ("military", "grid", "nano")
                             if FactionData.tech_count(player, track) < FactionData.tech_track_max(player)]
                    if not costs:
                        continue
                    cost = min(costs)
                else:
                    max_techs = FactionData.tech_track_max(player)
                    if tech_type != "any" and FactionData.tech_count(player, tech_type) >= max_techs:
                        continue
                    cost = ResearchButtons.calculate_cost(tech_details, tech_type, player)
                tech_groups[tech_type].append((tech, tech_details["name"], cost))
        displayedTechs = []
        researchedTech = player_helper.getTechs()
        for tech in researchedTech:
            displayedTechs.append(tech)
        buttonCount = 1
        # the pre-game purchase spends initial science only, no trading
        avalScience = player["science"] if setup else ResearchButtons.getPlayerTotalAvailableScience(player, game)
        for tech_type in tech_groups:
            sorted_techs = sorted(tech_groups[tech_type], key=lambda x: x[2])  # Sort by cost
            for tech, tech_name, cost in sorted_techs:
                if cost > avalScience:
                    continue
                tech_details = tech_data.get(tech)
                techName = "tech_" + tech_details["name"].lower().replace(" ", "_") if tech_details else tech
                buttonStyle = discord.ButtonStyle.red
                if tech_type == "grid":
                    buttonStyle = discord.ButtonStyle.green
                elif tech_type == "nano":
                    buttonStyle = discord.ButtonStyle.blurple
                elif tech_type == "any":
                    buttonStyle = discord.ButtonStyle.gray
                if tech not in displayedTechs:
                    displayedTechs.append(tech)
                    if buttonCount < 26:
                        view.add_item(Button(label=f"{tech_name} ({cost})", style=buttonStyle,
                                             emoji=Emoji.getEmojiByName(techName),
                                             custom_id=f"FCID{player['color']}_getTech_{tech}_{tech_type}{'_setup' if setup else ''}"))
                    else:
                        view2.add_item(Button(label=f"{tech_name} ({cost})", style=buttonStyle,
                                              emoji=Emoji.getEmojiByName(techName),
                                              custom_id=f"FCID{player['color']}_getTech_{tech}_{tech_type}{'_setup' if setup else ''}"))
                    buttonCount += 1
        if setup:
            # the pre-game purchase is optional, so the menu has to be able to be declined
            decline = Button(label="No thanks", style=discord.ButtonStyle.red,
                             custom_id=f"FCID{player['color']}_declineSetupTech")
            if len(view.children) < 25:
                view.add_item(decline)
            else:
                view2.add_item(decline)
        money_ratio = FactionData.of(player).get("money_trade_ratio", 1)
        if setup:
            await interaction.channel.send(f"{player['player_name']}, choose one technology to buy using only"
                                           f" your {player['science']} initial science, or decline."
                                           " The discounted cost is in parentheses.", view=view)
        elif money_ratio > 1:
            await interaction.channel.send(f"{player['player_name']}, select the tech you would like to acquire. "
                                           "The discounted cost is in parentheses. You currently have "
                                           f"{str(player['science'])} science, and can trade materials at a "
                                           f"{FactionData.science_trade_value(player)}:1 ratio or money at "
                                           f"{FactionData.science_trade_value(player)}:{money_ratio} ratio.",
                                           view=view)
        else:
            await interaction.channel.send(f"{player['player_name']}, select the tech you would like to acquire. "
                                           "The discounted cost is in parentheses. "
                                           f"You currently have {str(player['science'])} science,"
                                           " and can trade other resources for science"
                                           f" at a {FactionData.science_trade_value(player)}:1 ratio", view=view)
        if not setup and not view.children and not view2.children:
            await interaction.channel.send("No available technology fits an open Tech Tray and your resources,"
                                           " including trades. Finish the action or restart your turn.")
        if view2.children:
            await interaction.channel.send(view=view2)
        await interaction.followup.send(file=await asyncio.to_thread(drawing.show_available_techs), ephemeral=True)
        if "shrine_in_storage" in player and len(ShrineButtons.getInitialShrineButtons(game, player).children) > 1:
            await interaction.channel.send(f"{player['player_name']} you can put down a shrine"
                                           " with this research action by paying its cost",
                                           view=ShrineButtons.getInitialShrineButtons(game, player))
        if buttonCommand:
            if FactionData.action_apt(player, "research") > 1:
                if buttonCount < 25:
                    view.add_item(Button(label="Decline 2nd Tech", style=discord.ButtonStyle.red,
                                         custom_id=f"FCID{player['color']}_deleteMsg"))
                else:
                    view2.add_item(Button(label="Decline 2nd Tech", style=discord.ButtonStyle.red,
                                          custom_id=f"FCID{player['color']}_deleteMsg"))
                await interaction.channel.send(f"{player['player_name']}, select the second tech"
                                               " you would like to acquire. The discounted cost is in parentheses.",
                                               view=view)
                if buttonCount > 24:
                    await interaction.channel.send(view=view2)
            view = View()
            view.add_item(Button(label="Finish Action", style=discord.ButtonStyle.red,
                                 custom_id=f"FCID{player['color']}_finishAction"))
            view.add_item(Button(label="Restart Turn", style=discord.ButtonStyle.gray,
                                 custom_id=f"FCID{player['color']}_restartTurn"))
            await interaction.channel.send(f"{player['player_name']} when finished you may resolve your action "
                                           f"with this button.", view=view)
            await interaction.message.delete()

    @staticmethod
    async def getTech(game: GamestateHelper, player, player_helper: PlayerHelper,
                      interaction: discord.Interaction, buttonID: str):
        tech, tech_type = buttonID.split("_")[1:3]
        is_setup = [game.get_player_from_color(player["color"]), "setup_tech"] in game.preGameTasks()
        with open("data/techs.json", "r") as f:
            tech_data = json.load(f)
        tech_details = tech_data.get(tech)
        if buttonID.endswith("_setup") and not is_setup:
            await interaction.followup.send("That pre-game purchase is already finished.", ephemeral=True)
            return False
        if not is_setup and (tech not in game.gamestate["available_techs"] or tech in player_helper.getTechs()):
            # A Tech Masters menu left open by an earlier press can name a tile that press already took.
            await interaction.followup.send("That technology is no longer available. Use the latest prompt.",
                                            ephemeral=True)
            return False
        if buttonID.endswith("_free"):
            offer = player.get("freeTechOffer")
            if (not offer or tech not in game.gamestate["available_techs"] or tech_type == offer["tray"]
                    or tech_details["track"] not in ("any", tech_type)
                    or len(player[f"{tech_type}_tech"]) >= FactionData.tech_track_max(player)
                    or ResearchButtons.calculate_cost(tech_details, tech_type, player) > offer["max_cost"]):
                await interaction.followup.send("That free technology is not available.", ephemeral=True)
                return False
            player.pop("freeTechOffer")
            game.update_player(player_helper)
            await interaction.message.delete()
            return await ResearchButtons.handle_specific_tech_selection(
                interaction, game, player, player_helper, tech_details, tech_type, tech, free="Buy 1 Get 1 Free")
        if is_setup:
            if (tech not in game.gamestate["available_techs"] or tech in player_helper.getTechs()
                    or tech_type not in ("any", "military", "grid", "nano")
                    or (tech_details["track"] != "any" and tech_type != tech_details["track"])
                    or ResearchButtons.calculate_cost(tech_details, tech_type, player) > player["science"]
                    or (tech_type != "any"
                        and FactionData.tech_count(player, tech_type) >= FactionData.tech_track_max(player))):
                await interaction.followup.send("That technology is unavailable or costs more than your initial science.",
                                                ephemeral=True)
                return False
        if (not is_setup and FactionData.has(player, "tech_masters")
                and not buttonID.endswith("_tm") and tech_details["track"] != "any"):
            max_techs = FactionData.tech_track_max(player)
            view = View()
            unavailable = []
            for track in ("military", "grid", "nano"):
                if FactionData.tech_count(player, track) >= max_techs:
                    unavailable.append(f"{track.capitalize()} is full")
                    continue
                cost = ResearchButtons.calculate_cost(tech_details, track, player)
                if cost > ResearchButtons.getPlayerTotalAvailableScience(player, game):
                    unavailable.append(f"{track.capitalize()} costs {cost} science and is unaffordable")
                    continue
                extra_cost = 0
                if track != tech_details["track"]:
                    extra = FactionData.tech_masters_extra(player)
                    extra_cost = extra["first"] + extra["step"] * player.get("techMasterUses", 0)
                label = (f"{track.capitalize()} ({cost - extra_cost} + {extra_cost} = {cost})"
                         if extra_cost else f"{track.capitalize()} ({cost})")
                view.add_item(Button(label=label, style=discord.ButtonStyle.blurple,
                                     custom_id=f"FCID{player['color']}_getTech_{tech}_{track}_tm"))
            explanation = " The extra surcharge is added after discounts and cannot be discounted."
            if unavailable:
                explanation += " Unavailable: " + "; ".join(unavailable) + "."
            if view.children:
                await interaction.message.delete()
                await interaction.channel.send(f"{interaction.user.mention}, Tech Masters: choose which Tech Tray"
                                               f" to place this technology in.{explanation}", view=view)
                return False
            await interaction.followup.send(f"No eligible Tech Tray.{explanation}", ephemeral=True)
            return False
        if (not is_setup and tech_type in ("military", "grid", "nano")
                and FactionData.tech_count(player, tech_type) >= FactionData.tech_track_max(player)):
            await interaction.followup.send("That Tech Tray is full.", ephemeral=True)
            return False
        await interaction.message.delete()
        if tech_type == "any":
            view = await ResearchButtons.handle_wild_tech_selection(View(), tech_details, tech, player, is_setup)
            await interaction.channel.send(f"{interaction.user.mention}, select the row of tech you would like to place"
                                           " this wild tech in. The discounted cost is in parentheses.", view=view)
            return False
        return await ResearchButtons.handle_specific_tech_selection(interaction, game, player, player_helper,
                                                                     tech_details, tech_type, tech)

    @staticmethod
    async def payAtRatio(game: GamestateHelper, player, player_helper: PlayerHelper,
                         interaction: discord.Interaction,  buttonID: str):
        parts = buttonID.split("_")
        resource_type = parts[1]
        # the ratio rides in the id (Goblins pay 6 for Science); ids posted before it existed carry none
        trade_value = int(parts[2]) if len(parts) > 2 else FactionData.trade_value(player, resource_type)
        # older two-part ids predate the _research suffix and are research when a cost is owed
        research = ((len(parts) == 2 and "researchOwed" in player)
                    or (len(parts) > 3 and parts[3] == "research"))
        if research:
            if "researchOwed" not in player:
                await interaction.followup.send("That research payment is no longer available.", ephemeral=True)
                return
            if int(player["researchOwed"]) <= 0:
                await interaction.followup.send("That research cost is already fully paid.", ephemeral=True)
                return
        if trade_value > player[resource_type]:
            await interaction.channel.send(f"{player['player_name']} does not have enough {resource_type} to trade.")
            return
        msg = player_helper.adjust_resource(resource_type, -trade_value)
        if research:
            owed = int(player["researchOwed"])
            covered = FactionData.of(player).get("money_trade_ratio", 1) if resource_type == "money" else 1
            if covered > owed:
                msg += player_helper.adjust_science(covered - owed)
                owed = 0
            else:
                owed -= covered
            player_helper.stats["researchOwed"] = owed
        game.update_player(player_helper)
        await interaction.channel.send(msg)
        if research:
            await interaction.channel.send(
                "Research cost paid in full." if owed == 0
                else f"Research payment recorded: 1 Science paid; {owed} Science still owed.")

    @staticmethod
    async def gain5resource(game: GamestateHelper, player, player_helper: PlayerHelper,
                            interaction: discord.Interaction, buttonID: str):
        resource_type = buttonID.split("_")[1]
        amount = FactionData.discovery_science(player, 5) if resource_type == "science" else 5
        msg = player_helper.adjust_resource(resource_type, amount)
        game.update_player(player_helper)
        await interaction.channel.send(msg)

    @staticmethod
    async def gain3resource(game: GamestateHelper, player, player_helper: PlayerHelper,
                            interaction: discord.Interaction, buttonID: str):
        resource_type = buttonID.split("_")[1]
        amount = FactionData.discovery_science(player, 3) if resource_type == "science" else 3
        msg = player_helper.adjust_resource(resource_type, amount)
        game.update_player(player_helper)
        await interaction.channel.send(msg)
        await interaction.message.delete()
