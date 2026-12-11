"""Epic free-games parsing from the public freeGamesPromotions payload.

The old Playwright scraper looked for a literal ``Free Now`` span on
/app/free-games. Christmas "mystery game" offers are vaulted/code-redemption
offers (``offerType == "OTHERS"``, price 0/0, no ``Free Now`` card), so they
were silently missed. The ``freeGamesPromotions`` JSON Epic itself serves
marks every currently-free offer with a 100% promotion
(``discountPercentage == 0``) and every upcoming one under
``upcomingPromotionalOffers`` -- including the mystery games.
"""

from __future__ import annotations

import datetime as dt
import html as _html
from urllib.parse import quote

PROMOTIONS_URL = (
    "https://store-site-backend-static-ipv4.ak.epicgames.com/freeGamesPromotions"
    "?locale=en-US&country=PL&allowCountries=PL"
)
STORE_BASE = "https://store.epicgames.com/en-US/p"


def _ts(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return int(dt.datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


def _free_offers(el: dict):
    """Yield (start_ts, end_ts) for every 100%-off window on an element."""
    promos = el.get("promotions") or {}
    for kind in ("promotionalOffers", "upcomingPromotionalOffers"):
        for group in promos.get(kind) or []:
            for offer in group.get("promotionalOffers") or []:
                setting = offer.get("discountSetting") or {}
                if setting.get("discountPercentage") == 0:
                    yield _ts(offer.get("startDate")), _ts(offer.get("endDate"))


def _slug(el: dict) -> str | None:
    for mapping in (el.get("catalogNs") or {}).get("mappings") or []:
        if mapping.get("pageType") == "productHome" and mapping.get("pageSlug"):
            return mapping["pageSlug"].removesuffix("/home")
    for mapping in el.get("offerMappings") or []:
        if mapping.get("pageSlug"):
            return mapping["pageSlug"].removesuffix("/home")
    slug = el.get("productSlug")
    if slug and slug != "[]":
        return slug.removesuffix("/home")
    if el.get("urlSlug") and "mystery" not in el["urlSlug"]:
        return el["urlSlug"]
    return None


def _image(el: dict) -> str | None:
    images = el.get("keyImages") or []
    for wanted in ("DieselStoreFrontWide", "OfferImageWide", "Thumbnail"):
        for img in images:
            if img.get("type") == wanted and img.get("url"):
                return img["url"]
    return None


def extract_free_games(payload: dict, *, now: int | None = None) -> list[list]:
    """Return ``[title, url, image, end_ts_or_None]`` for offers free *now*.

    An offer counts as free now when it has a 100%-off window that has
    started and not yet ended. Permanently-free games (price 0/0, no
    promotion window) and 100%-off does not apply (``discountPercentage``
    is the price *remaining*, 0 == free).
    """
    if now is None:
        now = int(dt.datetime.now(dt.timezone.utc).timestamp())
    elements = (
        payload.get("data", {}).get("Catalog", {}).get("searchStore", {}).get("elements")
        or []
    )
    free = []
    for el in elements:
        title = _html.unescape(el.get("title") or "").strip()
        if not title:
            continue
        slug = _slug(el)
        if not slug:
            continue
        for start, end in _free_offers(el):
            if start is not None and start > now:
                continue  # upcoming (e.g. next mystery game) -- not free yet
            if end is not None and end <= now:
                continue  # already expired
            free.append([title, f"{STORE_BASE}/{quote(slug)}", _image(el), end])
            break
    return free


async def fetch_free_games(now: int | None = None) -> list[list]:
    """Fetch freeGamesPromotions and return extract_free_games() for it."""
    import httpx  # deferred: parsing/tests stay stdlib-only

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
        ),
        "Accept": "application/json",
    }
    async with httpx.AsyncClient(timeout=30, headers=headers) as client:
        resp = await client.get(PROMOTIONS_URL)
        resp.raise_for_status()
        return extract_free_games(resp.json(), now=now)
