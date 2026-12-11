"""Epic + Steam free games (no browser needed).

Epic comes from epic.fetch_free_games; Steam from steam.fetch_free_games
(featuredcategories 100%-off titles, usually empty -- the SteamDB feed
forward in gamie.py remains the primary Steam source).

Each game is ``[title, url, image, end_ts_or_None, price_or_None, store]``
with ``store`` in {"epic", "steam"} for the claim-button emoji.
"""

import epic
import steam


def _with_store(games, store):
    return [list(game) + [store] for game in games]


async def get_free(country: str = "PL", locale: str = "en-US", wayback_fallback: bool = False,
                   steam_poll: bool = True, steam_locale: str = "pl"):
    """Epic free games for `country`, plus Steam 100%-off titles when enabled."""
    epic_games = await epic.fetch_free_games(
        country=country, locale=locale, wayback_fallback=wayback_fallback)
    free = _with_store(epic_games, "epic")
    if steam_poll:
        try:
            steam_games = await steam.fetch_free_games(country=country, locale=steam_locale)
        except Exception as exc:  # Steam endpoint hiccup must not lose Epic posts
            print(f"[!] Steam poll failed: {exc}")
            steam_games = []
        free += _with_store(steam_games, "steam")
    return free
