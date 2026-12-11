"""Epic free games, via epic.fetch_free_games (no browser needed)."""

import epic


async def get_free():
    """Return [[title, url, image, end_ts_or_None], ...] for games free now."""
    return await epic.fetch_free_games()
