from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(slots=True)
class PageItem:
    text: str
    href: str | None = None
    price: str | None = None


@dataclass(slots=True)
class Watch:
    id: int
    guild_id: int
    name: str
    url: str
    store: str
    watch_mode: str
    in_stock_keywords: str
    out_of_stock_keywords: str
    match_keywords: str
    selector: str | None
    interval_seconds: int
    channel_id: int | None
    role_id: int | None
    render_js: bool
    last_status: str
    last_hash: str | None
    last_checked_at: str | None
    last_alerted_at: str | None
    last_error: str | None
    is_active: bool
    created_by: int
    created_at: str


@dataclass(slots=True)
class CheckResult:
    watch_id: int
    status: str
    snippet: str
    content_hash: str
    checked_at: datetime
    source_url: str
    http_status: int | None
    error: str | None = None
    matched_in_stock_keyword: str | None = None
    matched_out_of_stock_keyword: str | None = None
    matched_items: list[str] = field(default_factory=list)
    matched_products: list[PageItem] = field(default_factory=list)
    page_title: str | None = None
