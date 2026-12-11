# gamie

Discord bot that announces free games: Epic Games Store giveaways (polled
every 4h) and SteamDB `#free-promotions` posts forwarded from a feed channel.

## Run with Docker (GHCR image)

```bash
cp config.example.json config.json   # paste your token / channel / role IDs
docker compose up -d
```

Image: `ghcr.io/sagi-cha/gamie:latest` (published by CI on every push to
`main` and on version tags).

## Config (`config.json`, git-ignored)

| Key | Meaning |
|---|---|
| `Token` | Discord bot token |
| `Channel` | channel free games are announced in |
| `Ping` | role ID pinged on every announcement |
| `Admin` | user ID allowed to use `/resend` |
| `SteamDB Feed` | channel ID where SteamDB posts `#free-promotions` |
| `Title Game` / `Title DLC` | fallback labels for SteamDB posts (Epic posts show the real game title) |

No `config.json` in the image — it is mounted at runtime.

## Why not Playwright scraping?

The old scraper looked for a `Free Now` span on `/free-games`. Epic's
Christmas mystery games are vaulted offers (no such card, price 0/0), so
they were missed. `epic.py` now reads Epic's public
`freeGamesPromotions` JSON and takes every offer with an active 100%-off
window (`discountPercentage == 0`) — weekly games and mystery games alike.
Upcoming windows are ignored until they start.

## Local dev

```bash
pip install -r requirements.txt
python -m unittest discover -s tests -v
python gamie.py
```
