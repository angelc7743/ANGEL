from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from urllib.parse import urljoin

import aiohttp
from bs4 import BeautifulSoup

from ..config import Settings
from ..models import PageItem
from ..utils.text import normalize_space

logger = logging.getLogger(__name__)

PRICE_PATTERN = re.compile(r"\$(?:\d{1,4})(?:,\d{3})*(?:\.\d{2})?")

try:
    from playwright.async_api import Browser, BrowserContext, Page, Playwright, async_playwright
except Exception:  # pragma: no cover
    Browser = BrowserContext = Page = Playwright = None
    async_playwright = None


@dataclass(slots=True)
class FetchedPage:
    url: str
    final_url: str
    status_code: int | None
    html: str
    extracted_text: str
    title: str | None
    items: list[PageItem] = field(default_factory=list)
    rendered_with_browser: bool = False


class PageFetcher:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        timeout = aiohttp.ClientTimeout(total=settings.request_timeout_seconds)
        self.session = aiohttp.ClientSession(timeout=timeout, headers={"User-Agent": settings.user_agent})
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None

    async def close(self) -> None:
        await self.session.close()
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()

    async def fetch(self, url: str, selector: str | None = None, *, render_js: bool = False) -> FetchedPage:
        if render_js:
            try:
                return await self._fetch_with_playwright(url, selector=selector)
            except Exception as exc:
                logger.warning("Playwright fetch failed for %s: %s; falling back to HTTP", url, exc)
        return await self._fetch_with_http(url, selector=selector)

    async def _fetch_with_http(self, url: str, selector: str | None = None) -> FetchedPage:
        async with self.session.get(url, allow_redirects=True) as response:
            html = await response.text(errors="ignore")
            return self._parse_html(
                url=url,
                final_url=str(response.url),
                html=html,
                status_code=response.status,
                selector=selector,
                rendered_with_browser=False,
            )

    async def _ensure_browser(self) -> Browser:
        if not self.settings.enable_playwright:
            raise RuntimeError("Playwright is disabled in settings.")
        if async_playwright is None:
            raise RuntimeError(
                "Playwright is not installed. Run `pip install -r requirements.txt` and `playwright install chromium`."
            )
        if self._browser:
            return self._browser
        self._playwright = await async_playwright().start()
        browser_type = getattr(self._playwright, self.settings.playwright_browser, None)
        if browser_type is None:
            raise RuntimeError(f"Unsupported Playwright browser: {self.settings.playwright_browser}")
        self._browser = await browser_type.launch(headless=self.settings.playwright_headless)
        return self._browser

    async def _fetch_with_playwright(self, url: str, selector: str | None = None) -> FetchedPage:
        browser = await self._ensure_browser()
        context: BrowserContext = await browser.new_context(user_agent=self.settings.user_agent)
        page: Page = await context.new_page()
        try:
            response = await page.goto(url, wait_until="networkidle", timeout=self.settings.playwright_timeout_seconds * 1000)
            if selector:
                await page.locator(selector).first.wait_for(timeout=max(1500, self.settings.playwright_timeout_seconds * 250))
            html = await page.content()
            final_url = page.url
            status_code = response.status if response else None
            return self._parse_html(
                url=url,
                final_url=final_url,
                html=html,
                status_code=status_code,
                selector=selector,
                rendered_with_browser=True,
            )
        finally:
            await context.close()

    def _parse_html(
        self,
        *,
        url: str,
        final_url: str,
        html: str,
        status_code: int | None,
        selector: str | None,
        rendered_with_browser: bool,
    ) -> FetchedPage:
        soup = BeautifulSoup(html, "lxml")
        title = normalize_space(soup.title.get_text(" ", strip=True)) if soup.title else None
        extraction_root = soup
        if selector:
            selected = soup.select(selector)
            if selected:
                extraction_root = selected

        if isinstance(extraction_root, list):
            extracted = " ".join(el.get_text(" ", strip=True) for el in extraction_root)
            items = self._extract_items_from_elements(extraction_root, final_url)
        else:
            body = extraction_root.body.get_text(" ", strip=True) if getattr(extraction_root, "body", None) else extraction_root.get_text(" ", strip=True)
            extracted = body
            items = self._extract_items_from_soup(extraction_root, final_url)

        extracted_text = normalize_space(extracted)
        logger.debug("Fetched %s status=%s selector=%s browser=%s", final_url, status_code, selector, rendered_with_browser)
        return FetchedPage(
            url=url,
            final_url=final_url,
            status_code=status_code,
            html=html,
            extracted_text=extracted_text,
            title=title,
            items=items,
            rendered_with_browser=rendered_with_browser,
        )

    def _extract_items_from_elements(self, elements: list, base_url: str) -> list[PageItem]:
        items: list[PageItem] = []
        seen: set[tuple[str, str | None]] = set()
        for element in elements:
            for anchor in element.select("a[href]")[:100]:
                item = self._anchor_to_item(anchor, base_url)
                key = (item.text, item.href)
                if item.text and key not in seen:
                    items.append(item)
                    seen.add(key)
        return items[:200]

    def _extract_items_from_soup(self, soup: BeautifulSoup, base_url: str) -> list[PageItem]:
        items: list[PageItem] = []
        seen: set[tuple[str, str | None]] = set()
        for anchor in soup.select("a[href]")[:200]:
            item = self._anchor_to_item(anchor, base_url)
            key = (item.text, item.href)
            if item.text and key not in seen:
                items.append(item)
                seen.add(key)
        return items[:200]

    def _anchor_to_item(self, anchor, base_url: str) -> PageItem:
        text = normalize_space(anchor.get_text(" ", strip=True))
        if not text:
            text = normalize_space(anchor.get("aria-label") or anchor.get("title") or "")

        href = urljoin(base_url, anchor.get("href")) if anchor.get("href") else None

        container = anchor.find_parent("div") or anchor.parent
        container_text = normalize_space(container.get_text(" ", strip=True)) if container else ""
        price_match = PRICE_PATTERN.search(container_text)
        price = price_match.group(0) if price_match else None

        return PageItem(text=text, href=href, price=price)
