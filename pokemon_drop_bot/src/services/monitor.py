from __future__ import annotations

import logging
from datetime import datetime, timezone

import discord
from discord.ext import tasks

from ..database import Database
from ..models import CheckResult, PageItem, Watch
from ..utils.text import (
    compact_snippet,
    content_hash,
    find_matching_lines,
    first_matching_keyword,
    split_keywords,
    stable_hash_lines,
)
from .alerter import Alerter
from .page_fetcher import FetchedPage, PageFetcher

logger = logging.getLogger(__name__)

WATCH_MODES = {
    "stock_status": "Stock status",
    "keyword_presence": "Keyword presence",
    "keyword_new_items": "Keyword new items",
}

STORE_PRESETS: dict[str, dict[str, str]] = {
    "pokemoncenter": {
        "in_stock_keywords": "add to cart|in stock|available now|ship it",
        "out_of_stock_keywords": "out of stock|unavailable|sold out",
    },
    "amazon": {
        "in_stock_keywords": "add to cart|buy now|prime one-day|prime two-day|in stock",
        "out_of_stock_keywords": "currently unavailable|temporarily out of stock|out of stock",
    },
    "target": {
        "in_stock_keywords": "add to cart|ship it|pickup|same day delivery|in stock",
        "out_of_stock_keywords": "out of stock|sold out|not available",
    },
    "walmart": {
        "in_stock_keywords": "add to cart|in stock|available",
        "out_of_stock_keywords": "out of stock|sold out|unavailable",
    },
    "bestbuy": {
        "in_stock_keywords": "add to cart|available today|get it by|pickup",
        "out_of_stock_keywords": "sold out|coming soon|unavailable nearby|out of stock",
    },
    "tcgplayer": {
        "in_stock_keywords": "add to cart|near mint|listings|available",
        "out_of_stock_keywords": "currently unavailable|sold out|out of stock",
    },
    "generic": {
        "in_stock_keywords": "add to cart|in stock|available",
        "out_of_stock_keywords": "out of stock|sold out|unavailable",
    },
}


class MonitorService:
    def __init__(
        self,
        bot: discord.Client,
        db: Database,
        fetcher: PageFetcher,
        alerter: Alerter,
        default_interval_seconds: int,
    ) -> None:
        self.bot = bot
        self.db = db
        self.fetcher = fetcher
        self.alerter = alerter
        self.default_interval_seconds = default_interval_seconds

    def start(self) -> None:
        if not self.poll_watches.is_running():
            self.poll_watches.start()

    def stop(self) -> None:
        if self.poll_watches.is_running():
            self.poll_watches.cancel()

    @tasks.loop(seconds=30)
    async def poll_watches(self) -> None:
        due = await self.db.get_due_watches()
        if not due:
            return
        logger.info("Checking %s due watches", len(due))
        for watch in due:
            try:
                await self.check_watch(watch)
            except Exception as exc:
                logger.exception("Watch %s failed: %s", watch.id, exc)
                await self.db.update_watch_status(
                    watch.id,
                    status="error",
                    content_hash=watch.last_hash or "",
                    checked_at=datetime.now(timezone.utc).isoformat(),
                    error=str(exc)[:500],
                    alerted=False,
                )

    @poll_watches.before_loop
    async def before_poll(self) -> None:
        await self.bot.wait_until_ready()

    async def check_watch(self, watch: Watch) -> CheckResult:
        page = await self.fetcher.fetch(watch.url, selector=watch.selector, render_js=watch.render_js)
        result = self.evaluate_page(watch, page)

        should_alert = self._should_alert(watch, result)

        await self.db.update_watch_status(
            watch.id,
            status=result.status,
            content_hash=result.content_hash,
            checked_at=result.checked_at.isoformat(),
            error=result.error,
            alerted=should_alert,
        )

        if should_alert:
            await self.alerter.send_alert(watch, result)
            logger.info("Alert sent for watch %s", watch.id)
        else:
            logger.info("Checked watch %s => %s", watch.id, result.status)
        return result

    def _should_alert(self, watch: Watch, result: CheckResult) -> bool:
        if watch.watch_mode == "keyword_new_items":
            return result.status == "in_stock" and result.content_hash != (watch.last_hash or "")
        return (
            result.status == "in_stock"
            and watch.last_status != "in_stock"
            and watch.last_hash != result.content_hash
        )

    def evaluate_page(self, watch: Watch, page: FetchedPage) -> CheckResult:
        if watch.watch_mode == "keyword_presence":
            return self._evaluate_keyword_presence(watch, page)
        if watch.watch_mode == "keyword_new_items":
            return self._evaluate_keyword_new_items(watch, page)
        return self._evaluate_stock_status(watch, page)

    def _evaluate_stock_status(self, watch: Watch, page: FetchedPage) -> CheckResult:
        extracted_text = page.extracted_text
        in_keywords = split_keywords(watch.in_stock_keywords)
        out_keywords = split_keywords(watch.out_of_stock_keywords)

        matched_in = first_matching_keyword(extracted_text, in_keywords)
        matched_out = first_matching_keyword(extracted_text, out_keywords)

        status = "unknown"
        if matched_in and not matched_out:
            status = "in_stock"
        elif matched_out and not matched_in:
            status = "out_of_stock"
        elif matched_in and matched_out:
            in_index = extracted_text.lower().find(matched_in)
            out_index = extracted_text.lower().find(matched_out)
            status = "in_stock" if in_index <= out_index else "out_of_stock"

        return CheckResult(
            watch_id=watch.id,
            status=status,
            snippet=compact_snippet(extracted_text),
            content_hash=content_hash(extracted_text),
            checked_at=datetime.now(timezone.utc),
            source_url=page.final_url,
            http_status=page.status_code,
            matched_in_stock_keyword=matched_in,
            matched_out_of_stock_keyword=matched_out,
            matched_items=[],
            matched_products=[],
            page_title=page.title,
        )

    def _evaluate_keyword_presence(self, watch: Watch, page: FetchedPage) -> CheckResult:
        keywords = split_keywords(watch.match_keywords)
        matched = find_matching_lines(page.extracted_text, keywords, max_items=10)
        status = "in_stock" if matched else "out_of_stock"
        snippet_source = matched[0] if matched else page.extracted_text
        return CheckResult(
            watch_id=watch.id,
            status=status,
            snippet=compact_snippet(snippet_source),
            content_hash=stable_hash_lines(matched) if matched else content_hash(page.extracted_text),
            checked_at=datetime.now(timezone.utc),
            source_url=page.final_url,
            http_status=page.status_code,
            matched_in_stock_keyword=first_matching_keyword(page.extracted_text, keywords),
            matched_out_of_stock_keyword=None,
            matched_items=matched,
            matched_products=[],
            page_title=page.title,
        )

    def _evaluate_keyword_new_items(self, watch: Watch, page: FetchedPage) -> CheckResult:
        keywords = split_keywords(watch.match_keywords)
        matched_products: list[PageItem] = []
        matched_items: list[str] = []

        for item in page.items:
            lower = item.text.lower()
            if any(keyword in lower for keyword in keywords):
                matched_products.append(item)
                price_text = f" ({item.price})" if item.price else ""
                entry = f"{item.text}{price_text}"
                if item.href:
                    entry = f"{entry} | {item.href}"
                matched_items.append(entry)

        if not matched_items:
            matched_items = find_matching_lines(page.extracted_text, keywords, max_items=20)

        matched_items = matched_items[:20]
        matched_products = matched_products[:10]
        status = "in_stock" if matched_items else "out_of_stock"
        snippet_source = matched_items[0] if matched_items else page.extracted_text

        if matched_products:
            product_fingerprint = [f"{p.text}|{p.price or ''}|{p.href or ''}" for p in matched_products]
            page_hash = stable_hash_lines(product_fingerprint)
        else:
            page_hash = stable_hash_lines(matched_items) if matched_items else content_hash(page.extracted_text)

        return CheckResult(
            watch_id=watch.id,
            status=status,
            snippet=compact_snippet(snippet_source),
            content_hash=page_hash,
            checked_at=datetime.now(timezone.utc),
            source_url=page.final_url,
            http_status=page.status_code,
            matched_in_stock_keyword=first_matching_keyword(page.extracted_text, keywords),
            matched_out_of_stock_keyword=None,
            matched_items=matched_items,
            matched_products=matched_products,
            page_title=page.title,
        )


def apply_store_preset(
    store: str,
    *,
    in_stock_keywords: str | None,
    out_of_stock_keywords: str | None,
) -> tuple[str, str]:
    preset = STORE_PRESETS.get(store.lower(), STORE_PRESETS["generic"])
    final_in = in_stock_keywords.strip() if in_stock_keywords else preset["in_stock_keywords"]
    final_out = out_of_stock_keywords.strip() if out_of_stock_keywords else preset["out_of_stock_keywords"]
    return final_in, final_out
