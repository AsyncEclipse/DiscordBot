import asyncio
import json
import discord
from Buttons.Upgrade import UpgradeButtons
from helpers.GamestateHelper import GamestateHelper
from helpers.PlayerHelper import PlayerHelper
from helpers import FactionData
from helpers.DrawHelper import DrawHelper
from discord.ui import View, Button


class DiscoveryTileButtons:
    @staticmethod
    def can_gain_tech(player, tech_details):
        tracks = (("military", "grid", "nano") if tech_details["track"] == "any"
                  else (tech_details["track"],))
        return any(FactionData.tech_count(player, track) < FactionData.tech_track_max(player)
                   for track in tracks)

    @staticmethod
    async def sendPendingPrompt(game: GamestateHelper, tile, channel, content, view, **kwargs):
        prompts = game.gamestate.setdefault("pendingDiscoveryPrompts", {})
        previous = prompts.get(tile, {})
        if previous.get("message_id"):
            game.gamestate.setdefault("obsoleteDiscoveryPrompts", []).append(previous["message_id"])
        prompts[tile] = {"content": content, "buttons": [
            {"label": button.label, "style": button.style.value, "custom_id": button.custom_id}
            for button in view.children]}
        game.update()
        message = await channel.send(content, view=view, **kwargs)
        prompts[tile]["message_id"] = message.id
        game.update()

    @staticmethod
    async def reofferPendingPrompts(game: GamestateHelper, channel, position=None):
        for tile, prompt in list(game.gamestate.get("pendingDiscoveryPrompts", {}).items()):
            if position is not None and tile != position:
                continue
            view = View()
            for button in prompt["buttons"]:
                view.add_item(Button(label=button["label"], style=discord.ButtonStyle(button["style"]),
                                     custom_id=button["custom_id"]))
            await DiscoveryTileButtons.sendPendingPrompt(game, tile, channel, prompt["content"], view)

    @staticmethod
    async def offerWaitingHomeTile(game: GamestateHelper, player, interaction):
        """A home tile placed while another home prompt was open (Magellan + Ancient Labs) waits for it."""
        home = game.getLocationFromID(player["home_planet"])
        if (home is not None and game.gamestate["board"][home].get("disctile")
                and home not in game.gamestate.get("pendingDiscoveryPrompts", {})):
            await DiscoveryTileButtons.exploreDiscoveryTile(game, home, interaction, player)

    @staticmethod
    def clearPendingResolution(game: GamestateHelper, tile):
        game.gamestate.get("pendingDiscoveryResolutions", {}).pop(tile, None)
        prompt = game.gamestate.get("pendingDiscoveryPrompts", {}).pop(tile, {})
        if prompt.get("message_id"):
            game.gamestate.setdefault("obsoleteDiscoveryPrompts", []).append(prompt["message_id"])
        game.update()

    @staticmethod
    def drawDiscoveryChoices(game: GamestateHelper, tile=None):
        """Draw two choices, discarding Material Gain and Ancient Cruiser."""
        game.replenishDiscTiles()
        choices = []
        is_nebula = game.gamestate["board"].get(tile, {}).get("type") == "nebula"
        while len(choices) < 2:
            if not game.gamestate["discTiles"]:
                excluded = ("mat", "cru", "orb", "mon") if is_nebula else ("mat", "cru")
                if not any(disc not in excluded for disc in game.gamestate.get("discTilesDiscard", [])):
                    break
                game.replenishDiscTiles()
            disc = game.gamestate["discTiles"].pop()
            if is_nebula and disc in ("orb", "mon"):
                game.gamestate["discTiles"].insert(0, disc)
                if not any(d not in ("orb", "mon") for d in game.gamestate["discTiles"]):
                    break
                continue
            if disc not in ("mat", "cru"):
                choices.append(disc)
            else:
                game.discardDiscTile(disc)
        game.update()
        return choices

    @staticmethod
    async def sendDiscoveryTileOptions(game: GamestateHelper, tile: str, interaction: discord.Interaction,
                                      player, disc: str):
        with open("data/discoverytiles.json") as f:
            discTile_data = json.load(f)
        discName = discTile_data[disc]["name"]
        game.gamestate.setdefault("pendingDiscoveryResolutions", {})[tile] = player["color"]
        game.update()
        drawing = DrawHelper(game.gamestate)
        file = await asyncio.to_thread(drawing.show_disc_tile, discName)
        msg = (f"{player['player_name']} you explored a discovery tile and found a {discName}. "
               "You may keep it for 2 points at the end of the game or use it for its ability.")

        view = View()
        board_tile = game.gamestate["board"][tile]
        # Something to place goes in the Starting Sector; without control of it the tile is worth 2 VP.
        if (discTile_data[disc]["spawn"] and board_tile["sector"] == str(player["home_planet"])
                and board_tile["owner"] != player["color"]):
            msg = (f"{player['player_name']} you explored a discovery tile and found a {discName}. "
                   "You do not control your Starting Sector to place it in, so you must keep it for 2 points.")
        elif discTile_data[disc]["spawn"] == "cruiser" and player["ship_stock"][1] < 1:
            msg = (f"{player['player_name']} you explored a discovery tile and found a {discName}. "
                   "You have no unbuilt Cruiser to place, so you must keep it for 2 points.")
        else:
            view.add_item(Button(label="Use it for its ability", style=discord.ButtonStyle.green,
                                 custom_id=f"FCID{player['color']}_usedDiscForAbility_{disc}_{tile}"))
        view.add_item(Button(label="Get 2 Points", style=discord.ButtonStyle.red, custom_id=f"FCID{player['color']}_keepDiscForPoints_{tile}"))
        await DiscoveryTileButtons.sendPendingPrompt(game, tile, interaction.channel, msg, view, file=file)

    @staticmethod
    async def exploreDiscoveryTile(game: GamestateHelper, tile: str, interaction: discord.Interaction, player):
        if tile in game.gamestate.get("pendingDiscoveryPrompts", {}):
            await DiscoveryTileButtons.reofferPendingPrompts(game, interaction.channel, tile)
            return True
        if game.gamestate["board"][tile]["disctile"] == 0:
            await interaction.followup.send("No discovery tile in tile " + tile)
            return False
        game.gamestate.get("discoveryOffers", {}).pop(tile, None)
        if FactionData.has(player, "two_discovery_choices"):
            drawn = DiscoveryTileButtons.drawDiscoveryChoices(game, tile)
            # identical draws collapse to one choice
            choices = list(dict.fromkeys(drawn))
            if not choices:
                # shortcut: the claim is freed when no tiles remain, revisit if a dry deck should award something.
                game.gamestate["board"][tile]["disctile"] = 0
                game.update()
                await interaction.channel.send("No eligible discovery tiles remain in the deck.")
                return False
            game.gamestate["board"][tile]["disctile"] = 0
            game.update()
            if len(drawn) > len(choices):
                game.discardDiscTile(choices[0])
            if len(choices) > 1:
                game.gamestate.setdefault("pendingDiscChoices", {})[tile] = choices
                game.update()
                view = View()
                with open("data/discoverytiles.json") as f:
                    discTile_data = json.load(f)
                drawing = DrawHelper(game.gamestate)
                files = []
                for choice, other in [(choices[0], choices[1]), (choices[1], choices[0])]:
                    choice_data = discTile_data[choice]
                    view.add_item(Button(label=choice_data["name"], style=discord.ButtonStyle.green,
                                         custom_id=f"FCID{player['color']}_selectDiscTile_{choice}_{other}_{tile}"))
                    files.append(await asyncio.to_thread(drawing.show_disc_tile, choice_data["name"]))
                await DiscoveryTileButtons.sendPendingPrompt(game, tile, interaction.channel,
                    f"{player['player_name']} drew two discovery tiles. Choose one to resolve;"
                    " the other is discarded.", view, files=files)
                return True
            disc = choices[0]
        else:
            disc = game.getNextDiscTile(tile)
            if game.gamestate["board"][tile].get("type", "") == "nebula":
                # Ancient Orbital and Monolith cannot be placed in Nebula Sectors: bury them and redraw
                while disc in ("orb", "mon") and any(d not in ("orb", "mon") for d in game.gamestate["discTiles"]):
                    game.gamestate["discTiles"].insert(0, disc)
                    disc = game.gamestate["discTiles"].pop()
                game.update()
        await DiscoveryTileButtons.sendDiscoveryTileOptions(game, tile, interaction, player, disc)
        return True

    @staticmethod
    def pendingDiscChoices(game: GamestateHelper):
        """Atlantians draws still waiting on the player to pick one of the two tiles."""
        return list(game.gamestate.get("pendingDiscChoices", {}))

    @staticmethod
    async def selectDiscTile(game: GamestateHelper, interaction: discord.Interaction, buttonID: str, player):
        parts = buttonID.split("_")
        disc, tile = parts[1], parts[-1]
        # Existing Discord prompts predate the unchosen tile in the button ID.
        if len(parts) == 4:
            game.discardDiscTile(parts[2])
        game.gamestate.get("pendingDiscChoices", {}).pop(tile, None)
        game.update()
        await interaction.message.edit(view=None)
        await DiscoveryTileButtons.sendDiscoveryTileOptions(game, tile, interaction, player, disc)

    @staticmethod
    async def keepDiscForPoints(game: GamestateHelper, player_helper: PlayerHelper, interaction: discord.Interaction, buttonID: str = "keepDiscForPoints"):
        player_helper.acquire_disc_tile_for_points()
        game.update_player(player_helper)
        if len(buttonID.split("_")) > 1:
            DiscoveryTileButtons.clearPendingResolution(game, buttonID.split("_")[1])
        await interaction.message.edit(view=None)
        await interaction.channel.send(f"{player_helper.stats['player_name']} chose to keep the tile for 2 points")

    @staticmethod
    async def usedDiscForAbility(game: GamestateHelper, player_helper: PlayerHelper,
                                 interaction: discord.Interaction, buttonID: str, player):
        disc = buttonID.split("_")[1]
        tile = buttonID.split("_")[2]
        with open("data/discoverytiles.json") as f:
            discTile_data = json.load(f)
        discName = discTile_data[disc]["name"]
        await interaction.message.edit(view=None)
        await interaction.channel.send(f"{player['player_name']} chose to use the '{discName}' ability")
        pending_task = True
        if disc == "rep" or disc == "art":
            if "discoveryTileBonusPointTiles" not in player_helper.stats:
                player_helper.stats["discoveryTileBonusPointTiles"] = []
            player_helper.stats["discoveryTileBonusPointTiles"].append(disc)
            game.update_player(player_helper)
        if discTile_data[disc]["part"] != "":
            player_helper.stats["ancient_parts"].append(discTile_data[disc]["part"])
            if "magPartPoints" in player_helper.stats:
                player_helper.stats["magPartPoints"] += 1
            game.update_player(player_helper)
            await UpgradeButtons.startUpgrade(game, player, interaction, False, str(discTile_data[disc]["part"]),"dum")
            pending_task = "discovery_upgrade"
        elif discTile_data[disc]["gain1"] != 0:
            techsAvailable = game.gamestate["available_techs"]
            with open("data/techs.json", "r") as f:
                tech_data = json.load(f)
            minCost = 20
            ownedTechs = player_helper.getTechs()
            for tech in techsAvailable:
                if tech in ownedTechs:
                    continue
                tech_details = tech_data.get(tech)
                # the tile gives a regular Tech, never a Rare one
                if tech_details["track"] == "any" or not DiscoveryTileButtons.can_gain_tech(player, tech_details):
                    continue
                minCost = min(minCost, tech_details["base_cost"])
            cheapestTechs = []
            for tech in techsAvailable:
                if tech in ownedTechs:
                    continue
                tech_details = tech_data.get(tech)
                if minCost == tech_details["base_cost"] and tech not in cheapestTechs \
                        and tech_details["track"] != "any" \
                        and DiscoveryTileButtons.can_gain_tech(player, tech_details):
                    cheapestTechs.append(tech)
            if not cheapestTechs:
                await interaction.channel.send("No unowned technology remains that fits this faction's trays.")
            elif len(cheapestTechs) > 1:
                view = View()
                for tech in cheapestTechs:
                    tech_details = tech_data.get(tech)
                    view.add_item(Button(label=tech_details["name"], style=discord.ButtonStyle.green,
                                         custom_id=f"FCID{player['color']}_getFreeTech_{tech}_tile-{tile}"))
                await DiscoveryTileButtons.sendPendingPrompt(
                    game, tile, interaction.channel, "Choose the tech you would like to gain", view)
                pending_task = "discovery_tech"
            else:
                pending_task = await DiscoveryTileButtons.getFreeTech(
                    game, interaction, "spoof_" + cheapestTechs[0] + "_tile-" + tile, player)
        elif discTile_data[disc]["spawn"] != 0:
            if discTile_data[disc]["spawn"] == "cruiser":
                game.add_units([player["color"] + "-cru"], tile)
            if discTile_data[disc]["spawn"] == "orbital":
                game.add_units([player["color"] + "-orb"], tile)
            if discTile_data[disc]["spawn"] == "monolith":
                game.add_units([player["color"] + "-mon"], tile)
            if discTile_data[disc]["spawn"] == "warp":
                game.add_warp(tile)
            await interaction.channel.send(f"{player['player_name']} added a"
                                           f" {discTile_data[disc]['spawn']} to tile {tile}.")
            if discTile_data[disc]["material"] != 0:
                await interaction.channel.send(player_helper.adjust_materials(discTile_data[disc]["material"]))
        else:
            if discTile_data[disc]["material"] != 0:
                await interaction.channel.send(player_helper.adjust_materials(discTile_data[disc]["material"]))
            if discTile_data[disc]["science"] != 0:
                await interaction.channel.send(player_helper.adjust_science(discTile_data[disc]["science"]))
            if discTile_data[disc]["money"] != 0:
                await interaction.channel.send(player_helper.adjust_money(discTile_data[disc]["money"]))
            if discTile_data[disc]["any"] != 0:
                view = View()
                for resource_type, button_style in [("materials", discord.ButtonStyle.gray),
                                                    ("money", discord.ButtonStyle.blurple),
                                                    ("science", discord.ButtonStyle.green)]:
                    view.add_item(Button(label=f"Gain 3 {resource_type.capitalize()}",
                                         style=button_style,
                                         custom_id=f"FCID{player_helper.stats['color']}_gain3resource_{resource_type}_{tile}"))
                await DiscoveryTileButtons.sendPendingPrompt(
                    game, tile, interaction.channel, "You may gain 3 of any type of resource.", view)
                pending_task = "discovery_resource"
        game.update_player(player_helper)
        if pending_task is True or pending_task == "discovery_upgrade":
            DiscoveryTileButtons.clearPendingResolution(game, tile)
        return pending_task

    @staticmethod
    async def getFreeTech(game: GamestateHelper, interaction: discord.Interaction, buttonID: str, player):
        tech = buttonID.split("_")[1]
        tile = next((part[5:] for part in buttonID.split("_") if part.startswith("tile-")), None)
        track = next((part for part in buttonID.split("_") if part in ("military", "grid", "nano")), None)
        with open("data/techs.json", "r") as f:
            tech_data = json.load(f)
        tech_details = tech_data[tech]
        tech_type = tech_details["track"]
        max_techs = FactionData.tech_track_max(player)
        if "spoof" not in buttonID:
            await interaction.message.delete()
        if tech_type == "any":
            if track and FactionData.tech_count(player, track) < max_techs:
                tech_type = track
            else:
                view = View()
                for track_name, label, style in (("military", "Military (Pink)", discord.ButtonStyle.red),
                                                 ("grid", "Grid (Green)", discord.ButtonStyle.green),
                                                 ("nano", "Nano (Yellow)", discord.ButtonStyle.gray)):
                    if FactionData.tech_count(player, track_name) >= max_techs:
                        continue
                    view.add_item(Button(label=label, style=style,
                                         custom_id=f"FCID{player['color']}_getFreeTech_{tech}_{track_name}"
                                                   + (f"_tile-{tile}" if tile else "")))
                if not view.children:
                    await interaction.channel.send("Every technology tray is full.")
                    DiscoveryTileButtons.clearPendingResolution(game, tile)
                    return True
                await DiscoveryTileButtons.sendPendingPrompt(
                    game, tile, interaction.channel,
                    f"{player['player_name']} please choose the track this ancient tech should go on.", view)
                return "discovery_tech"
        if FactionData.tech_count(player, tech_type) >= max_techs:
            await interaction.channel.send("That technology tray is full.")
            DiscoveryTileButtons.clearPendingResolution(game, tile)
            return True
        game.playerResearchTech(game.get_player_from_color(player["color"]), tech, tech_type)
        if tile:
            DiscoveryTileButtons.clearPendingResolution(game, tile)
        image = DrawHelper.show_tech_ref_image(tech_details["name"], tech_details['track'])
        await interaction.channel.send(f"{player['player_name']} acquired the tech {tech_details['name']}.",
                                        file=image)
        return True
