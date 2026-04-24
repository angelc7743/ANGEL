from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import aiosqlite

from .models import Watch

logger = logging.getLogger(__name__)


class Database:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    async def initialize(self) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("PRAGMA journal_mode=WAL;")
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS guild_settings (
                    guild_id INTEGER PRIMARY KEY,
                    alert_channel_id INTEGER
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS watches (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    url TEXT NOT NULL,
                    store TEXT NOT NULL,
                    watch_mode TEXT NOT NULL DEFAULT 'stock_status',
                    in_stock_keywords TEXT NOT NULL,
                    out_of_stock_keywords TEXT NOT NULL,
                    match_keywords TEXT NOT NULL DEFAULT '',
                    selector TEXT,
                    interval_seconds INTEGER NOT NULL,
                    channel_id INTEGER,
                    role_id INTEGER,
                    render_js INTEGER NOT NULL DEFAULT 0,
                    last_status TEXT NOT NULL DEFAULT 'unknown',
                    last_hash TEXT,
                    last_checked_at TEXT,
                    last_alerted_at TEXT,
                    last_error TEXT,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_by INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            await self._run_migrations(db)
            await db.commit()
            logger.info("Database initialized at %s", self.db_path)

    async def _run_migrations(self, db: aiosqlite.Connection) -> None:
        async with db.execute("PRAGMA table_info(watches)") as cursor:
            rows = await cursor.fetchall()
        columns = {row[1] for row in rows}
        migrations = {
            "watch_mode": "ALTER TABLE watches ADD COLUMN watch_mode TEXT NOT NULL DEFAULT 'stock_status'",
            "match_keywords": "ALTER TABLE watches ADD COLUMN match_keywords TEXT NOT NULL DEFAULT ''",
            "render_js": "ALTER TABLE watches ADD COLUMN render_js INTEGER NOT NULL DEFAULT 0",
        }
        for column, statement in migrations.items():
            if column not in columns:
                await db.execute(statement)
                logger.info("Applied migration for watches.%s", column)

    async def set_guild_alert_channel(self, guild_id: int, channel_id: int) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO guild_settings (guild_id, alert_channel_id)
                VALUES (?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET alert_channel_id=excluded.alert_channel_id
                """,
                (guild_id, channel_id),
            )
            await db.commit()

    async def get_guild_alert_channel(self, guild_id: int) -> int | None:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT alert_channel_id FROM guild_settings WHERE guild_id=?", (guild_id,)
            ) as cursor:
                row = await cursor.fetchone()
                return row[0] if row and row[0] else None

    async def create_watch(self, payload: dict[str, Any]) -> int:
        now = datetime.now(timezone.utc).isoformat()
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                INSERT INTO watches (
                    guild_id, name, url, store, watch_mode, in_stock_keywords, out_of_stock_keywords,
                    match_keywords, selector, interval_seconds, channel_id, role_id, render_js, created_by, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    payload["guild_id"],
                    payload["name"],
                    payload["url"],
                    payload["store"],
                    payload.get("watch_mode", "stock_status"),
                    payload["in_stock_keywords"],
                    payload["out_of_stock_keywords"],
                    payload.get("match_keywords", ""),
                    payload.get("selector"),
                    payload["interval_seconds"],
                    payload.get("channel_id"),
                    payload.get("role_id"),
                    1 if payload.get("render_js") else 0,
                    payload["created_by"],
                    now,
                ),
            )
            await db.commit()
            return cursor.lastrowid

    async def get_watch(self, watch_id: int) -> Watch | None:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM watches WHERE id=?", (watch_id,)) as cursor:
                row = await cursor.fetchone()
                return self._row_to_watch(row) if row else None

    async def get_guild_watches(self, guild_id: int) -> list[Watch]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM watches WHERE guild_id=? ORDER BY id DESC", (guild_id,)
            ) as cursor:
                rows = await cursor.fetchall()
                return [self._row_to_watch(row) for row in rows]

    async def get_due_watches(self) -> list[Watch]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM watches WHERE is_active=1 ORDER BY COALESCE(last_checked_at, '') ASC, id ASC"
            ) as cursor:
                rows = await cursor.fetchall()
        due: list[Watch] = []
        now = datetime.now(timezone.utc)
        for row in rows:
            watch = self._row_to_watch(row)
            if not watch.last_checked_at:
                due.append(watch)
                continue
            try:
                last_checked = datetime.fromisoformat(watch.last_checked_at)
            except ValueError:
                due.append(watch)
                continue
            elapsed = (now - last_checked).total_seconds()
            if elapsed >= watch.interval_seconds:
                due.append(watch)
        return due

    async def update_watch_status(
        self,
        watch_id: int,
        *,
        status: str,
        content_hash: str,
        checked_at: str,
        error: str | None,
        alerted: bool,
    ) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            if alerted:
                await db.execute(
                    """
                    UPDATE watches
                    SET last_status=?, last_hash=?, last_checked_at=?, last_error=?, last_alerted_at=?
                    WHERE id=?
                    """,
                    (status, content_hash, checked_at, error, checked_at, watch_id),
                )
            else:
                await db.execute(
                    """
                    UPDATE watches
                    SET last_status=?, last_hash=?, last_checked_at=?, last_error=?
                    WHERE id=?
                    """,
                    (status, content_hash, checked_at, error, watch_id),
                )
            await db.commit()

    async def set_watch_active(self, watch_id: int, active: bool) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("UPDATE watches SET is_active=? WHERE id=?", (1 if active else 0, watch_id))
            await db.commit()

    async def delete_watch(self, watch_id: int) -> None:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM watches WHERE id=?", (watch_id,))
            await db.commit()

    @staticmethod
    def _row_to_watch(row: aiosqlite.Row) -> Watch:
        return Watch(
            id=row["id"],
            guild_id=row["guild_id"],
            name=row["name"],
            url=row["url"],
            store=row["store"],
            watch_mode=row["watch_mode"],
            in_stock_keywords=row["in_stock_keywords"],
            out_of_stock_keywords=row["out_of_stock_keywords"],
            match_keywords=row["match_keywords"],
            selector=row["selector"],
            interval_seconds=row["interval_seconds"],
            channel_id=row["channel_id"],
            role_id=row["role_id"],
            render_js=bool(row["render_js"]),
            last_status=row["last_status"],
            last_hash=row["last_hash"],
            last_checked_at=row["last_checked_at"],
            last_alerted_at=row["last_alerted_at"],
            last_error=row["last_error"],
            is_active=bool(row["is_active"]),
            created_by=row["created_by"],
            created_at=row["created_at"],
        )
