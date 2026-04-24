from __future__ import annotations

import re
from dataclasses import dataclass

PRICE_RE = re.compile(r"\$(\d+(?:,\d{3})*(?:\.\d{2})?)")


@dataclass(frozen=True, slots=True)
class DealAssessment:
    current_price: float | None
    msrp: float | None
    status: str


# Pokémon TCG rough MSRP anchors (USD).
MSRP_KEYWORDS: tuple[tuple[str, float], ...] = (
    ("elite trainer box", 49.99),
    ("etb", 49.99),
    ("booster bundle", 26.94),
    ("booster box", 161.64),
    ("collection box", 29.99),
    ("premium collection", 49.99),
    ("mini tin", 9.99),
    ("tin", 24.99),
    ("blister", 14.99),
    ("sleeved booster", 4.49),
    ("booster pack", 4.49),
)


def parse_price(price_text: str | None) -> float | None:
    if not price_text:
        return None
    match = PRICE_RE.search(price_text)
    if not match:
        return None
    return float(match.group(1).replace(",", ""))


def estimate_msrp(product_name: str) -> float | None:
    normalized = product_name.lower()
    for keyword, msrp in MSRP_KEYWORDS:
        if keyword in normalized:
            return msrp
    return None


def assess_deal(product_name: str, price_text: str | None) -> DealAssessment:
    price = parse_price(price_text)
    msrp = estimate_msrp(product_name)

    if price is None:
        return DealAssessment(current_price=None, msrp=msrp, status="price_unknown")
    if msrp is None:
        return DealAssessment(current_price=price, msrp=None, status="msrp_unknown")

    # Consider "at MSRP" within ±3% for noisy scraped prices.
    tolerance = msrp * 0.03
    if abs(price - msrp) <= tolerance:
        return DealAssessment(current_price=price, msrp=msrp, status="at_msrp")
    if price < msrp:
        return DealAssessment(current_price=price, msrp=msrp, status="good_deal")
    return DealAssessment(current_price=price, msrp=msrp, status="above_msrp")
