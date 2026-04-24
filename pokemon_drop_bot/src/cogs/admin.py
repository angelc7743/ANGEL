from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

from ..services.monitor import STORE_PRESETS, WATCH_MODES, apply_store_preset


class AdminCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    def _is_admin(self, interaction: discord.Interaction) -> bool:
        perms = interaction.user.guild_permissions
        return perms.manage_guild or perms.administrator

    async def _ensure_admin(self, interaction: discord.Interaction) -> bool:
        if not interaction.guild_id:
            await interaction.response.send_message("This command can only be used in a server.", ephemeral=True)
            return False
        if not self._is_admin(interaction):
            await interaction.response.send_message("You need Manage Server or Administrator for this command.", ephemeral=True)
            return False
        return True

    @app_commands.command(name="set_alert_channel", description="Set the default alert channel for this server.")
    async def set_alert_channel(self, interaction: discord.Interaction, channel: discord.TextChannel) -> None:
        if not await self._ensure_admin(interaction):
            return
        await self.bot.db.set_guild_alert_channel(interaction.guild_id, channel.id)
        await interaction.response.send_message(f"Default alert channel set to {channel.mention}.", ephemeral=True)

    @app_commands.command(name="watch_add", description="Add a product watch.")
    @app_commands.describe(
        name="Friendly watch name",
        url="Product, collection, or search URL",
        store="Store preset",
        watch_mode="How the monitor decides to alert",
        interval_seconds="How often to check. Start around 90-180 seconds.",
        render_js="Use Playwright/Chromium rendering for JS-heavy pages",
        role="Optional role to ping",
        channel="Optional override channel",
        selector="Optional CSS selector to narrow the text extraction",
        in_stock_keywords="Pipe-separated keywords like add to cart|in stock",
        out_of_stock_keywords="Pipe-separated keywords like sold out|out of stock",
        match_keywords="Pipe-separated keywords for keyword modes, like prismatic|destined rivals",
    )
    async def watch_add(
        self,
        interaction: discord.Interaction,
        name: str,
        url: str,
        store: str,
        watch_mode: str = "stock_status",
        interval_seconds: app_commands.Range[int, 30, 3600] = 90,
        render_js: bool = False,
        role: discord.Role | None = None,
        channel: discord.TextChannel | None = None,
        selector: str | None = None,
        in_stock_keywords: str | None = None,
        out_of_stock_keywords: str | None = None,
        match_keywords: str | None = None,
    ) -> None:
        if not await self._ensure_admin(interaction):
            return

        store = store.strip().lower()
        watch_mode = watch_mode.strip().lower()
        if store not in STORE_PRESETS:
            await interaction.response.send_message(
                f"Unknown store preset `{store}`. Choose one of: {', '.join(STORE_PRESETS)}",
                ephemeral=True,
            )
            return
        if watch_mode not in WATCH_MODES:
            await interaction.response.send_message(
                f"Unknown watch mode `{watch_mode}`. Choose one of: {', '.join(WATCH_MODES)}",
                ephemeral=True,
            )
            return
        if watch_mode.startswith("keyword") and not (match_keywords or "").strip():
            await interaction.response.send_message(
                "`match_keywords` is required for keyword_presence and keyword_new_items watches.",
                ephemeral=True,
            )
            return

        final_in, final_out = apply_store_preset(
            store,
            in_stock_keywords=in_stock_keywords,
            out_of_stock_keywords=out_of_stock_keywords,
        )
        target_channel_id = channel.id if channel else await self.bot.db.get_guild_alert_channel(interaction.guild_id)
        watch_id = await self.bot.db.create_watch(
            {
                "guild_id": interaction.guild_id,
                "name": name,
                "url": url,
                "store": store,
                "watch_mode": watch_mode,
                "in_stock_keywords": final_in,
                "out_of_stock_keywords": final_out,
                "match_keywords": (match_keywords or "").strip(),
                "selector": selector,
                "interval_seconds": interval_seconds,
                "channel_id": target_channel_id,
                "role_id": role.id if role else None,
                "render_js": render_js,
                "created_by": interaction.user.id,
            }
        )
        await interaction.response.send_message(
            f"Watch created with ID `{watch_id}` for **{name}** using mode `{watch_mode}`. Use `/watch_check watch_id:{watch_id}` to test it.",
            ephemeral=True,
        )

    @watch_add.autocomplete("store")
    async def watch_add_store_autocomplete(self, _: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        return [
            app_commands.Choice(name=key, value=key)
            for key in STORE_PRESETS.keys()
            if current.lower() in key.lower()
        ][:25]

    @watch_add.autocomplete("watch_mode")
    async def watch_add_mode_autocomplete(self, _: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
        return [
            app_commands.Choice(name=f"{key} - {label}", value=key)
            for key, label in WATCH_MODES.items()
            if current.lower() in key.lower() or current.lower() in label.lower()
        ][:25]

    @app_commands.command(name="watch_remove", description="Delete a watch by ID.")
    async def watch_remove(self, interaction: discord.Interaction, watch_id: int) -> None:
        if not await self._ensure_admin(interaction):
            return
        await self.bot.db.delete_watch(watch_id)
        await interaction.response.send_message(f"Deleted watch `{watch_id}`.", ephemeral=True)

    @app_commands.command(name="watch_pause", description="Pause a watch.")
    async def watch_pause(self, interaction: discord.Interaction, watch_id: int) -> None:
        if not await self._ensure_admin(interaction):
            return
        await self.bot.db.set_watch_active(watch_id, False)
        await interaction.response.send_message(f"Paused watch `{watch_id}`.", ephemeral=True)

    @app_commands.command(name="watch_resume", description="Resume a paused watch.")
    async def watch_resume(self, interaction: discord.Interaction, watch_id: int) -> None:
        if not await self._ensure_admin(interaction):
            return
        await self.bot.db.set_watch_active(watch_id, True)
        await interaction.response.send_message(f"Resumed watch `{watch_id}`.", ephemeral=True)

    @app_commands.command(name="watch_check", description="Run a manual check for a watch right now.")
    async def watch_check(self, interaction: discord.Interaction, watch_id: int) -> None:
        if not await self._ensure_admin(interaction):
            return
        watch = await self.bot.db.get_watch(watch_id)
        if not watch:
            await interaction.response.send_message("Watch not found.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        result = await self.bot.monitor.check_watch(watch)
        matched_items_text = "\n".join(f"• {item}" for item in result.matched_items[:10]) or "none"
        await interaction.followup.send(
            (
                f"Watch `{watch.id}` checked.\n"
                f"**Mode:** {watch.watch_mode}\n"
                f"**Status:** {result.status}\n"
                f"**Matched in-stock:** {result.matched_in_stock_keyword or 'none'}\n"
                f"**Matched out-of-stock:** {result.matched_out_of_stock_keyword or 'none'}\n"
                f"**Matched items:**\n{matched_items_text[:1200]}\n"
                f"**Snippet:** {result.snippet[:900]}"
            ),
            ephemeral=True,
        )

    @app_commands.command(name="test_alert", description="Send a test alert into the current channel.")
    async def test_alert(self, interaction: discord.Interaction, message: str = "Manual test alert") -> None:
        if not await self._ensure_admin(interaction):
            return
        await self.bot.alerter.send_test_message(interaction.channel, message)
        await interaction.response.send_message("Test alert sent.", ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(AdminCog(bot))
