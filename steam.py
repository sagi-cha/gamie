"""Steam free-games poll from the public featuredcategories payload.

Steam rarely runs 100%-off promotions and featuredcategories only lists
the top items per category, so this usually returns [] -- the SteamDB
feed (forwarded in gamie.py) remains the primary Steam freebie source.
When a title *is* at 100% off a non-zero price, it is returned with its
localized pre-discount price for the requested ``cc``/``l``.
Permanently-free titles (no/original_price == 0) are excluded.
"""

from __future__ import annotations

FEATURED_URL = "https://store.steampowered.com/api/featuredcategories/"
STORE_BASE = "https://store.steampowered.com/app"
CATEGORIES = ("specials", "top_sellers", "new_releases")


def _money(cents: int, currency: str) -> str:
    value = cents / 100
    code = (currency or "").upper()
    if code == "PLN":
        return f"{value:,.2f}".replace(",", " ").replace(".", ",") + " zł"
    if code == "EUR":
        return f"{value:,.2f}".replace(",", " ").replace(".", ",") + " €"
    if code == "USD":
        return f"${value:,.2f}"
    return f"{value:,.2f} {code}".strip()


def extract_free_games(payload: dict, country: str = "PL") -> list[list]:
    """Return ``[title, url, image, end_ts_or_None, price_or_None]`` for 100%-off titles."""
    free: list[list] = []
    seen: set[int] = set()
    for cat in CATEGORIES:
        items = (payload.get(cat) or {}).get("items") or []
        for item in items:
            appid = item.get("id")
            original = item.get("original_price") or 0
            if not appid or appid in seen:
                continue
            if not original or item.get("discount_percent") != 100:
                continue
            if (item.get("final_price") or 0) != 0:
                continue
            seen.add(appid)
            title = (item.get("name") or "").strip()
            if not title:
                continue
            currency = item.get("currency") or country.upper()
            price = _money(original, currency)
            image = item.get("large_capsule_image") or item.get("header_image")
            end = item.get("discount_expiration") or None
            free.append([
                title,
                f"{STORE_BASE}/{appid}/",
                image,
                int(end) if end else None,
                price,
            ])
    return free


async def fetch_free_games(country: str = "PL", locale: str = "pl") -> list[list]:
    """Fetch featuredcategories for a country/locale and return 100%-off titles."""
    import httpx  # deferred: parsing/tests stay stdlib-only

    params = {"l": locale, "cc": (country or "PL").upper()}
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
        ),
        "Accept": "application/json",
    }
    async with httpx.AsyncClient(timeout=30, headers=headers) as client:
        resp = await client.get(FEATURED_URL, params=params)
        resp.raise_for_status()
        return extract_free_games(resp.json(), country=country)
