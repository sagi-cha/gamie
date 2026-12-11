"""Epic free games, via epic.fetch_free_games (no browser needed)."""

import epic


async def get_free(country: str = "PL", locale: str = "en-US", wayback_fallback: bool = False):
    """Return [[title, url, image, end_ts_or_None, price_or_None], ...] for a country."""
    return await epic.fetch_free_games(country=country, locale=locale, wayback_fallback=wayback_fallback)
