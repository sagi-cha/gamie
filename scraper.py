"""Epic free games, via epic.fetch_free_games (no browser needed)."""

import epic


async def get_free(country: str = "PL", locale: str = "en-US"):
    """Return [[title, url, image, end_ts_or_None, price_or_None], ...] for a country."""
    return await epic.fetch_free_games(country=country, locale=locale)
