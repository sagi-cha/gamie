"""Epic free-games parsing from the public freeGamesPromotions payload.

The old Playwright scraper looked for a literal ``Free Now`` span on
/app/free-games. Christmas "mystery game" offers are vaulted/code-redemption
offers (``offerType == "OTHERS"``, price 0/0, no ``Free Now`` card), so they
were silently missed. The ``freeGamesPromotions`` JSON Epic itself serves
marks every currently-free offer with a 100% promotion
(``discountPercentage == 0``) and every upcoming one under
``upcomingPromotionalOffers`` -- including the mystery games.

Prices are region-localized by Epic: pass ``country="PL"`` for PLN,
``"US"`` for USD, ``"DE"`` for EUR, etc. Vaulted/mystery offers report
0/0 in every region, so their price comes back as ``None``.
"""

from __future__ import annotations

import datetime as dt
import html as _html
from urllib.parse import quote

PROMOTIONS_HOST = "https://store-site-backend-static-ipv4.ak.epicgames.com/freeGamesPromotions"
STORE_BASE = "https://store.epicgames.com/pl-PL/p"


def promotions_url(country: str = "PL", locale: str = "pl-PL") -> str:
    country = (country or "PL").upper()
    return f"{PROMOTIONS_HOST}?locale={locale}&country={country}&allowCountries={country}"


# Backwards-compatible default (PL).
PROMOTIONS_URL = promotions_url("PL")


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


def _format_price(amount_minor: int, currency: str, decimals: int = 2) -> str:
    """Format minor units natively: PLN -> "69,00 zł", USD -> "$69.00", EUR -> "69,00 €"."""
    value = amount_minor / (10 ** decimals) if decimals else float(amount_minor)
    if currency.upper() == "PLN":
        return f"{value:,.2f}".replace(",", " ").replace(".", ",") + " zł"
    if currency.upper() == "EUR":
        return f"{value:,.2f}".replace(",", " ").replace(".", ",") + " €"
    if currency.upper() == "USD":
        return f"${value:,.2f}"
    symbol = {"GBP": "£"}.get(currency.upper(), currency.upper())
    return f"{value:,.2f} {symbol}".strip()


def _price(el: dict) -> str | None:
    """Formatted pre-discount price (e.g. "69,00 zł"), or None if unknown/free."""
    total = (el.get("price") or {}).get("totalPrice") or {}
    original = total.get("originalPrice") or 0
    if not original:
        return None
    decimals = (total.get("currencyInfo") or {}).get("decimals", 2)
    currency = total.get("currencyCode") or ""
    return _format_price(int(original), currency, int(decimals))


def _wayback_price(slug: str) -> str | None:
    """List price from an archived en-US product page, or None.

    Vaulted/mystery offers report 0/0 in freeGamesPromotions, but their
    store pages were archived while normally priced; the embedded
    catalogOffer JSON carries the USD list price (e.g. "$49.99").
    Best-effort only: caller decides whether to use it.
    """
    import re

    import httpx

    page = f"https://store.epicgames.com/pl-PL/p/{slug}"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    with httpx.Client(timeout=30, headers=headers, follow_redirects=True) as client:
        avail = client.get(f"https://archive.org/wayback/available?url={page}")
        snap = avail.json().get("archived_snapshots", {}).get("closest") or {}
        snap_url = snap.get("url")
        if not snap_url:
            return None
        html = client.get(snap_url.replace("/web/", "/web/").replace("https://store", "https://store"), timeout=45).text
        # snap_url is like http://web.archive.org/web/<ts>/https://store... ; raw form needs id_
        m = re.search(r"/web/(\d+)/", snap_url)
        if m:
            raw = f"https://web.archive.org/web/{m.group(1)}id_/{page}"
            html = client.get(raw, timeout=45).text
        i = html.find('"catalogOffer"')
        if i < 0:
            return None
        block = html[i:i + 12000]
        pm = re.search(
            r'"price":\{"totalPrice":\{"discountPrice":\d+,"originalPrice":(\d+).*?'
            r'"fmtPrice":\{"originalPrice":"([^"]+)"',
            block, re.S,
        )
        if pm and int(pm.group(1)) > 0:
            return pm.group(2)
        return None


def _image(el: dict) -> str | None:
    images = el.get("keyImages") or []
    for wanted in ("DieselStoreFrontWide", "OfferImageWide", "Thumbnail"):
        for img in images:
            if img.get("type") == wanted and img.get("url"):
                return img["url"]
    return None


def extract_free_games(payload: dict, *, now: int | None = None) -> list[list]:
    """Return ``[title, url, image, end_ts_or_None, price_or_None]`` for offers free *now*.

    An offer counts as free now when it has a 100%-off window that has
    started and not yet ended. Permanently-free games (price 0/0, no
    promotion window) are excluded; ``discountPercentage`` is the price
    *remaining*, so 0 == free.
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
            free.append([title, f"{STORE_BASE}/{quote(slug)}", _image(el), end, _price(el)])
            break
    return free


async def fetch_free_games(now: int | None = None, country: str = "PL", locale: str = "pl-PL", wayback_fallback: bool = False) -> list[list]:
    """Fetch freeGamesPromotions for a country and return extract_free_games() for it.

    With ``wayback_fallback``, offers whose localized price is still
    unknown (vaulted/mystery 0/0) get one best-effort Wayback lookup
    for their USD list price. Off by default: slow and USD-only.
    """
    import httpx  # deferred: parsing/tests stay stdlib-only

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
        ),
        "Accept": "application/json",
    }
    async with httpx.AsyncClient(timeout=30, headers=headers) as client:
        resp = await client.get(promotions_url(country, locale))
        resp.raise_for_status()
        free = extract_free_games(resp.json(), now=now)
    if wayback_fallback:
        import asyncio

        for game in free:
            if not game[4]:
                slug = game[1].rsplit("/", 1)[-1]
                try:
                    game[4] = await asyncio.to_thread(_wayback_price, slug)
                except Exception:
                    game[4] = None
    return free
