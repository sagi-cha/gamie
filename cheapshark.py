"""CheapShark lookups for list prices and Steam review ratings.

CheapShark (https://www.cheapshark.com/api) is a free, keyless API.
It tracks Epic Games Store (storeID 25) and Steam (storeID 1) deals,
including Steam review summaries (percent + text + count).

Epic prices from CheapShark are USD. Steam deals carry the Steam
review rating for the game even when queried on the Epic store.
Queries are by title and must be exact-ish; anything ambiguous or
missing returns None rather than guessing.
"""

from __future__ import annotations

API = "https://www.cheapshark.com/api/1.0"
USER_AGENT = "gamie/1.0 (https://github.com/sagi-cha/gamie)"
EPIC_STORE_ID = "25"
STEAM_STORE_ID = "1"
# Approximate USD->PLN rate for displaying CheapShark (USD-only) prices in zł.
# Best-effort display conversion, not a billing quote; update occasionally.
USD_PLN_RATE = 4.0


def _usd_to_zl(usd: str) -> str | None:
    try:
        value = float(usd) * USD_PLN_RATE
    except (TypeError, ValueError):
        return None
    return f"{value:,.2f}".replace(",", " ").replace(".", ",") + " zł"


def _norm(title: str) -> str:
    return "".join(ch for ch in (title or "").lower() if ch.isalnum())


def _fetch_deals(title: str, store_id: str) -> list[dict]:
    import httpx  # deferred: parsing/tests stay stdlib-only

    with httpx.Client(timeout=20, headers={"User-Agent": USER_AGENT}) as client:
        resp = client.get(
            f"{API}/deals",
            params={"title": title, "storeID": store_id, "pageSize": 10},
        )
        resp.raise_for_status()
        data = resp.json()
    return data if isinstance(data, list) else []


def _exact_deal(deals: list[dict], title: str) -> dict | None:
    want = _norm(title)
    for deal in deals:
        if _norm(deal.get("title") or "") == want:
            return deal
    return None


def epic_price_and_rating(title: str) -> tuple[str | None, str | None]:
    """(price_zl, rating_pct) for an Epic title, e.g. ("159,96 zł", "67%").

    Rating text comes from the game's Steam reviews (CheapShark exposes
    steamRatingPercent on Epic deals too). Returns (None, None) on any
    miss/failure -- callers must treat both as optional.
    """
    try:
        deal = _exact_deal(_fetch_deals(title, EPIC_STORE_ID), title)
    except Exception:
        return None, None
    if not deal:
        return None, None
    # Prefer the plain edition's Steam rating when this edition has none
    # (e.g. Deluxe Edition deals carry no Steam reviews, base game does).
    if not (deal.get("steamRatingPercent") or "").strip() or (deal.get("steamRatingPercent") or "").strip() == "0":
        base_title = title
        for suffix in (" Deluxe Edition", " Premium Edition", " Ultimate Edition", " Complete Edition"):
            if base_title.lower().endswith(suffix.lower()):
                base_title = base_title[: -len(suffix)].strip()
                break
        if base_title != title:
            base_rating = steam_rating(base_title)
            if base_rating:
                normal = (deal.get("normalPrice") or "").strip()
                price = _usd_to_zl(normal) if normal and normal not in ("0", "0.00") else None
                return price, base_rating
    price = None
    normal = (deal.get("normalPrice") or "").strip()
    if normal and normal != "0" and normal != "0.00":
        price = _usd_to_zl(normal)
    rating = None
    pct = (deal.get("steamRatingPercent") or "").strip()
    if pct and pct != "0":
        rating = f"{pct}%"
    return price, rating


def steam_rating(title: str, appid: int | None = None) -> str | None:
    """Steam review percent, e.g. "97%"."""
    try:
        deal = _exact_deal(_fetch_deals(title, STEAM_STORE_ID), title)
    except Exception:
        return None
    if not deal:
        return None
    if appid is not None:
        try:
            if int(deal.get("steamAppID") or 0) != int(appid):
                return None
        except (TypeError, ValueError):
            return None
    pct = (deal.get("steamRatingPercent") or "").strip()
    text = (deal.get("steamRatingText") or "").strip()
    if pct and pct != "0":
        return f"{pct}%"
    return None
