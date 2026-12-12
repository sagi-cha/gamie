"""Epic + Steam free games (no browser needed).

Epic comes from epic.fetch_free_games; Steam from steam.fetch_free_games
(featuredcategories 100%-off titles, usually empty -- the SteamDB feed
forward in gamie.py remains the primary Steam source).

Each game is ``[title, url, image, end_ts_or_None, price_or_None, store, rating_or_None]``
with ``store`` in {"epic", "steam"} for the claim-button emoji. Rating is a
Steam-review summary from CheapShark (None when unknown/unverified).
"""

import asyncio

import cheapshark
import epic
import steam


def _with_store(games, store):
    return [list(game) + [store, None] for game in games]


def _enrich_epic(game):
    """CheapShark: fill missing price (zł) and attach Steam rating percent."""
    price, rating = cheapshark.epic_price_and_rating(game[0])
    if not game[4] and price:
        game[4] = price
    game[6] = rating
    return game


def _enrich_steam(game):
    """CheapShark: attach Steam rating by title + appid from the URL."""
    appid = None
    parts = [p for p in game[1].split("/") if p.isdigit()]
    if parts:
        appid = int(parts[0])
    game[6] = cheapshark.steam_rating(game[0], appid)
    return game


async def get_free(country: str = "PL", locale: str = "pl-PL", wayback_fallback: bool = False,
                   steam_poll: bool = True, steam_locale: str = "pl", cheapshark_enrich: bool = False):
    """Epic free games for `country`, plus Steam 100%-off titles when enabled.

    With `cheapshark_enrich`, missing Epic prices are filled in USD and
    Steam review ratings attached (best-effort, never fatal).
    """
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
    if cheapshark_enrich:
        enriched = []
        for game in free:
            try:
                if game[5] == "steam":
                    game = await asyncio.to_thread(_enrich_steam, game)
                else:
                    game = await asyncio.to_thread(_enrich_epic, game)
            except Exception as exc:
                print(f"[!] CheapShark enrich failed for {game[0]}: {exc}")
            enriched.append(game)
        free = enriched
    return free
