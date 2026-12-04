import re

import discord
from discord import app_commands
from discord.ext import commands

from helpers.GamestateHelper import GamestateHelper
from helpers.Luminary import (antimatter_splitter, battle_url, npc_fleet,
                              npc_name, player_fleet)

NPC_ALIASES = {"ancient": "anc", "anc": "anc", "guardian": "grd",
               "grd": "grd", "gcds": "gcds"}
NPC_CHOICES = [app_commands.Choice(name="Ancient", value="anc"),
               app_commands.Choice(name="Guardian", value="grd"),
               app_commands.Choice(name="GCDS", value="gcds")]


def find_player(game, value):
    """Match a mention, id or username to a seated player."""
    players = game.gamestate.get("players", {})
    match = re.search(r"\d{5,}", value)
    if match and match.group() in players:
        return players[match.group()]
    wanted = value.strip().lower()
    for player in players.values():
        if wanted == (player.get("username") or "").lower():
            return player
    return None


class LuminaryCommands(commands.GroupCog, name="luminary"):
    def __init__(self, bot):
        self.bot = bot

    async def adversary_autocomplete(self, interaction: discord.Interaction, current: str):
        current = (current or "").lower()
        choices = list(NPC_CHOICES)
        try:
            game = GamestateHelper(interaction.channel)
        except OSError:
            return [choice for choice in choices if current in choice.name.lower()]
        for player_id, player in game.gamestate.get("players", {}).items():
            if player_id == str(interaction.user.id):
                continue
            name = player.get("username") or player.get("name")
            choices.append(app_commands.Choice(
                name=f"{name} ({player['name']})"[:100], value=player_id))
        return [choice for choice in choices
                if current in choice.name.lower() or current in choice.value][:25]

    @app_commands.command(name="compute", description="Open a Luminary battle link preloaded with your fleet")
    @app_commands.describe(adversary="Ancient, Guardian, GCDS or a player in this game")
    @app_commands.autocomplete(adversary=adversary_autocomplete)
    async def compute(self, interaction: discord.Interaction, adversary: str):
        game = GamestateHelper(interaction.channel)
        me = game.get_player(interaction.user.id, interaction)
        if me is None:
            await interaction.response.send_message(
                "You are not a player in this game.", ephemeral=True)
            return
        my_fleet = player_fleet(game.gamestate, me)
        if not my_fleet:
            await interaction.response.send_message(
                "You have no ships on the board.", ephemeral=True)
            return

        npc = NPC_ALIASES.get(adversary.strip().lower())
        if npc:
            opponent_fleet = npc_fleet(game.gamestate, npc)
            opponent_name = npc_name(game.gamestate, npc)
            opponent_splitter = False
        else:
            opponent = find_player(game, adversary)
            if opponent is None:
                await interaction.response.send_message(
                    "I could not find that opponent. Pick Ancient, Guardian, GCDS "
                    "or a player in this game.", ephemeral=True)
                return
            if opponent["color"] == me["color"]:
                await interaction.response.send_message(
                    "Pick an opponent other than yourself.", ephemeral=True)
                return
            opponent_fleet = player_fleet(game.gamestate, opponent)
            if not opponent_fleet:
                await interaction.response.send_message(
                    f"{opponent.get('username') or opponent['name']} has no ships on the board.",
                    ephemeral=True)
                return
            opponent_name = opponent.get("username") or opponent["name"]
            opponent_splitter = antimatter_splitter(opponent)

        my_name = me.get("username") or me["name"]
        url = battle_url(opponent_fleet, my_fleet,
                         opponent_splitter, antimatter_splitter(me))
        await interaction.response.send_message(
            f"**{my_name} vs {opponent_name}**\n{url}", ephemeral=True)
