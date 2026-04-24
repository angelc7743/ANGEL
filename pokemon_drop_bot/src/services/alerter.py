from __future__ import annotations

import logging

import aiohttp
import discord

from ..config import Settings
from ..models import CheckResult, Watch
from .deals import assess_deal

logger = logging.getLogger(__name__)


def _format_product_line(name: str, price: str | None, url: str | None) -> str:
    trimmed_name = (name[:72] + "...") if len(name) > 75 else name
    assessment = assess_deal(name, price)
    price_text = price or "Price unavailable"

    if assessment.status == "good_deal":
        deal_label = f"🟢 Good deal (MSRP ${assessment.msrp:.2f})"
    elif assessment.status == "at_msrp":
        deal_label = f"🟡 At MSRP (${assessment.msrp:.2f})"
    elif assessment.status == "above_msrp":
        deal_label = f"🔴 Above MSRP (${assessment.msrp:.2f})"
    else:
        deal_label = "⚪ MSRP unknown"

    if url:
        return f"[{trimmed_name}]({url}) — **{price_text}** — {deal_label}"
    return f"{trimmed_name} — **{price_text}** — {deal_label}"


class Alerter:
    def __init__(self, bot: discord.Client, settings: Settings) -> None:
        self.bot = bot
        self.settings = settings
        self._webhook_session: aiohttp.ClientSession | None = None

    async def start(self) -> None:
        if self.settings.discord_webhook_url:
            self._webhook_session = aiohttp.ClientSession()

    async def close(self) -> None:
        if self._webhook_session and not self._webhook_session.closed:
            await self._webhook_session.close()

    async def send_alert(self, watch: Watch, result: CheckResult) -> None:
        guild = self.bot.get_guild(watch.guild_id)
        if guild is None:
            logger.warning("Guild %s unavailable for watch %s", watch.guild_id, watch.id)
            return

        channel = guild.get_channel(watch.channel_id) if watch.channel_id else None
        if channel is None and self.settings.default_alert_channel_id:
            channel = guild.get_channel(self.settings.default_alert_channel_id)
        if channel is None:
            logger.warning("No channel configured for watch %s", watch.id)
            return

        role_mention = ""
        if watch.role_id:
            role = guild.get_role(watch.role_id)
            if role:
                role_mention = role.mention

        embed = discord.Embed(
            title=f"Drop Alert: {watch.name}",
            description=(
                f"**Store:** {watch.store}\n"
                f"**Mode:** {watch.watch_mode}\n"
                f"**Status:** {result.status.replace('_', ' ').title()}\n"
                f"**Watch ID:** `{watch.id}`"
            ),
            url=result.source_url or watch.url,
        )
        if result.page_title:
            embed.add_field(name="Page title", value=result.page_title[:256], inline=False)
        embed.add_field(name="Matched keyword", value=result.matched_in_stock_keyword or "Unknown", inline=False)
        if result.matched_products:
            lines = [
                f"• {_format_product_line(product.text, product.price, product.href)}"
                for product in result.matched_products[:5]
            ]
            embed.add_field(name="Detected products", value="\n".join(lines)[:1024], inline=False)
        elif result.matched_items:
            preview = "\n".join(f"• {item[:180]}" for item in result.matched_items[:5])
            embed.add_field(name="Matched items", value=preview[:1024], inline=False)
        embed.add_field(name="Snippet", value=(result.snippet[:1021] + "...") if len(result.snippet) > 1024 else (result.snippet or "No snippet available."), inline=False)
        embed.add_field(name="Link", value=result.source_url or watch.url, inline=False)
        embed.set_footer(text="Pokemon Drop Bot")

        content = f"{role_mention} Product looks live.".strip()
        await channel.send(content=content or None, embed=embed)

        if self.settings.discord_webhook_url:
            await self._send_webhook_backup(content=content, embed=embed)

    async def send_test_message(self, channel: discord.abc.Messageable, message: str) -> None:
        embed = discord.Embed(title="Test Alert", description=message)
        await channel.send(embed=embed)

    async def _send_webhook_backup(self, *, content: str, embed: discord.Embed) -> None:
        if not self.settings.discord_webhook_url or not self._webhook_session:
            return
        payload = {
            "content": content or None,
            "embeds": [embed.to_dict()],
        }
        try:
            async with self._webhook_session.post(self.settings.discord_webhook_url, json=payload) as response:
                if response.status >= 400:
                    logger.warning("Webhook backup failed with status %s", response.status)
        except Exception as exc:
            logger.warning("Webhook backup failed: %s", exc)
