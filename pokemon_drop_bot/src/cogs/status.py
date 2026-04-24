from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands


class StatusCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="watch_list", description="List all watches for this server.")
    async def watch_list(self, interaction: discord.Interaction) -> None:
        watches = await self.bot.db.get_guild_watches(interaction.guild_id)
        if not watches:
            await interaction.response.send_message("No watches configured yet.", ephemeral=True)
            return

        lines = []
        for watch in watches[:20]:
            lines.append(
                f"`{watch.id}` **{watch.name}** | `{watch.store}` | mode: `{watch.watch_mode}` | "
                f"status: `{watch.last_status}` | js: `{watch.render_js}` | interval: `{watch.interval_seconds}s` | active: `{watch.is_active}`"
            )
        await interaction.response.send_message("\n".join(lines), ephemeral=True)

    @app_commands.command(name="bot_status", description="Show basic bot health information.")
    async def bot_status(self, interaction: discord.Interaction) -> None:
        watches = await self.bot.db.get_guild_watches(interaction.guild_id)
        active = sum(1 for w in watches if w.is_active)
        js_watches = sum(1 for w in watches if w.render_js)
        keyword_watches = sum(1 for w in watches if w.watch_mode != "stock_status")
        embed = discord.Embed(title="Bot Status")
        embed.add_field(name="Guild", value=interaction.guild.name if interaction.guild else "Unknown")
        embed.add_field(name="Total watches", value=str(len(watches)))
        embed.add_field(name="Active watches", value=str(active))
        embed.add_field(name="JS watches", value=str(js_watches))
        embed.add_field(name="Keyword watches", value=str(keyword_watches))
        embed.add_field(name="Latency", value=f"{round(self.bot.latency * 1000)} ms")
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(StatusCog(bot))
