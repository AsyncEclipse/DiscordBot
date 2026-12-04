import asyncio
from datetime import datetime
import discord
import time
from commands.game_commands import GameCommands
from commands.tile_commands import TileCommands
import config
from discord import app_commands
from commands.setup_commands import SetupCommands
from commands.player_commands import PlayerCommands
from commands.search_commands import SearchCommands
from commands.luminary_commands import LuminaryCommands
# from helpers import ImageCache
from helpers import ImageCache
from helpers import DiscordRetry
from helpers.EmojiHelper import Emoji
from helpers.GameIds import list_active_game_ids
from helpers.GamestateHelper import GamestateHelper
from listeners.ButtonListener import ButtonListener
from discord.ext import commands
import logging
logging.basicConfig(level=logging.INFO)
# import threading


class DiscordBot(commands.Bot):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    async def on_ready(self):
        self.loop.create_task(self.start_timer())

    async def setup_hook(self) -> None:
        print("Bot is starting")
        DiscordRetry.install(self)
        await self.add_cog(SetupCommands(self))
        await self.add_cog(TileCommands(self))
        await self.add_cog(PlayerCommands(self))
        await self.add_cog(ButtonListener(self))
        await self.add_cog(GameCommands(self))
        await self.add_cog(SearchCommands(self))
        await self.add_cog(LuminaryCommands(self))
        await self.add_cog(AdminCommands(self))
        if config.guild_id:
            guild = discord.Object(id=config.guild_id)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
        else:
            await self.tree.sync()
        app_emojis = await self.fetch_application_emojis()
        app_emojis = await Emoji.upload_missing_tokens(self, app_emojis)
        Emoji.load(app_emojis)
        print(f"Loaded {len(app_emojis)} application emojis")
        start_time = time.perf_counter()
        print("Starting to load images")
        ImageCache.ImageCacheHelper("images/resources")
        end_time = time.perf_counter()
        elapsed_time = end_time - start_time
        print(f"Total elapsed time for image load: {elapsed_time:.2f} seconds")
        print("Bot is now ready.")

    async def start_timer(self):
        while True:
            await self.checkGameTimers()
            await asyncio.sleep(600 * 2)

    async def checkGameTimers(self):
        guild = bot.get_guild(1254475918873985094)
        start_time = time.perf_counter()
        if guild is None:
            return
        for gameName in list_active_game_ids():
            game = GamestateHelper(None, gameName)
            if len(game.gamestate.get("activePlayerColor", [])) > 0 and "lastPingTime" in game.gamestate:
                current_time_seconds = time.time()
                oldPingTime = game.gamestate["lastPingTime"]
                if current_time_seconds - oldPingTime > 3600 * 12:
                    actions_channel = discord.utils.get(guild.channels, name=f"{game.game_id}-actions")
                    if actions_channel is not None and isinstance(actions_channel, discord.TextChannel):
                        player = game.getPlayerObjectFromColor(game.gamestate["activePlayerColor"][0])
                        message = f"{player['player_name']}, this is a gentle reminder that it is your turn."
                        await actions_channel.send(message)
                        game.updatePingTime()
                else:
                    if "20MinReminder" in game.gamestate and len(game.gamestate["20MinReminder"]) > 0 and game.gamestate["activePlayerColor"][0] == game.gamestate["20MinReminder"][0]:
                        player = game.getPlayerObjectFromColor(game.gamestate["activePlayerColor"][0])
                        message = f"{player['player_name']}, this is a gentle reminder to end your turn."
                        actions_channel = discord.utils.get(guild.channels, name=f"{game.game_id}-actions")
                        if actions_channel is not None and isinstance(actions_channel, discord.TextChannel):
                            await actions_channel.send(message)
                            game.initilizeKey("20MinReminder")
        end_time = time.perf_counter()
        elapsed_time = end_time - start_time
        button_log_channel = discord.utils.get(guild.channels, name="button-log")
        if button_log_channel is not None and isinstance(button_log_channel, discord.TextChannel):
            asyncio.create_task(button_log_channel.send(f"Took {elapsed_time:.2f} seconds to run the auto-ping"))

    async def shutdown(self) -> None:
        await self.close()


class AdminCommands(commands.Cog):
    def __init__(self, bot: DiscordBot):
        self.bot = bot

    @app_commands.command(name='shutdown', description='Shuts down the bot.')
    async def shutdown_command(self, interaction: discord.Interaction):
        userID = str(interaction.user.id)

        if userID != "488681163146133504" and userID != "265561667293675521":
            await interaction.response.send_message("You are not authorised to use this command.")
            return
        await interaction.response.send_message("Shutting down the bot...")
        await self.bot.shutdown()


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

intents = discord.Intents.default()
intents.messages = True
intents.message_content = True
bot = DiscordBot(command_prefix="$", intents=discord.Intents.all())

if __name__ == "__main__":
    bot.run(config.token)
