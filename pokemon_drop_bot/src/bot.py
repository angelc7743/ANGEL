from __future__ import annotations

import asyncio
import logging

import discord
from discord.ext import commands

from .config import Settings, load_settings
from .database import Database
from .services.alerter import Alerter
from .services.monitor import MonitorService
from .services.page_fetcher import PageFetcher

logger = logging.getLogger(__name__)


class PokemonDropBot(commands.Bot):
    def __init__(self, settings: Settings) -> None:
        intents = discord.Intents.default()
        intents.guilds = True
        intents.members = True

        super().__init__(command_prefix="!", intents=intents)
        self.settings = settings
        self.db = Database(settings.sqlite_path)
        self.fetcher = PageFetcher(settings)
        self.alerter = Alerter(self, settings)
        self.monitor = MonitorService(
            bot=self,
            db=self.db,
            fetcher=self.fetcher,
            alerter=self.alerter,
            default_interval_seconds=settings.default_poll_interval_seconds,
        )

    async def setup_hook(self) -> None:
        await self.db.initialize()
        await self.alerter.start()

        for ext in ("src.cogs.admin", "src.cogs.roles", "src.cogs.status"):
            await self.load_extension(ext)

        if self.settings.guild_id:
            guild = discord.Object(id=self.settings.guild_id)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            logger.info("Synced commands to guild %s", self.settings.guild_id)
        else:
            await self.tree.sync()
            logger.info("Synced global commands")

        self.monitor.start()

    async def close(self) -> None:
        self.monitor.stop()
        await self.alerter.close()
        await self.fetcher.close()
        await super().close()

    async def on_ready(self) -> None:
        logger.info("Logged in as %s (%s)", self.user, self.user.id if self.user else "unknown")


def run() -> None:
    settings = load_settings()
    bot = PokemonDropBot(settings)
    try:
        bot.run(settings.discord_token, log_handler=None)
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
