from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(slots=True)
class Settings:
    discord_token: str
    guild_id: int | None
    bot_owner_role_name: str
    default_alert_channel_id: int | None
    default_poll_interval_seconds: int
    request_timeout_seconds: int
    user_agent: str
    sqlite_path: Path
    log_level: str
    discord_webhook_url: str | None
    enable_playwright: bool
    playwright_timeout_seconds: int
    playwright_browser: str
    playwright_headless: bool
    max_tracked_items_per_watch: int


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def load_settings() -> Settings:
    load_dotenv()

    sqlite_path = Path(os.getenv("SQLITE_PATH", "data/bot.db"))
    sqlite_path.parent.mkdir(parents=True, exist_ok=True)

    token = os.getenv("DISCORD_TOKEN", "").strip()
    if not token:
        raise RuntimeError("DISCORD_TOKEN is required. Copy .env.example to .env and fill it in.")

    guild_id_raw = os.getenv("DISCORD_GUILD_ID", "").strip()
    channel_id_raw = os.getenv("DEFAULT_ALERT_CHANNEL_ID", "").strip()

    settings = Settings(
        discord_token=token,
        guild_id=int(guild_id_raw) if guild_id_raw else None,
        bot_owner_role_name=os.getenv("BOT_OWNER_ROLE_NAME", "Admin").strip() or "Admin",
        default_alert_channel_id=int(channel_id_raw) if channel_id_raw else None,
        default_poll_interval_seconds=max(30, int(os.getenv("DEFAULT_POLL_INTERVAL_SECONDS", "90"))),
        request_timeout_seconds=max(5, int(os.getenv("REQUEST_TIMEOUT_SECONDS", "20"))),
        user_agent=os.getenv(
            "USER_AGENT",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36",
        ),
        sqlite_path=sqlite_path,
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        discord_webhook_url=os.getenv("DISCORD_WEBHOOK_URL", "").strip() or None,
        enable_playwright=_as_bool(os.getenv("ENABLE_PLAYWRIGHT"), True),
        playwright_timeout_seconds=max(5, int(os.getenv("PLAYWRIGHT_TIMEOUT_SECONDS", "25"))),
        playwright_browser=os.getenv("PLAYWRIGHT_BROWSER", "chromium").strip() or "chromium",
        playwright_headless=_as_bool(os.getenv("PLAYWRIGHT_HEADLESS"), True),
        max_tracked_items_per_watch=max(5, int(os.getenv("MAX_TRACKED_ITEMS_PER_WATCH", "20"))),
    )
    configure_logging(settings.log_level)
    return settings


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )
