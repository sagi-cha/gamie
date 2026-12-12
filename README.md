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
| `Country` | Epic store country for prices (e.g. `PL` → PLN, `US` → USD, `DE` → EUR); default `PL` |
| `Locale` | Epic locale for the promotions payload; default `pl-PL` (Polish) |
| `Store Emojis` | application emoji IDs (`epic`/`steam`/`star`) shown on claim/rating buttons; auto-created on first run when empty |
| `Auto Create Emojis` | create missing `epic`/`steam`/`star` application emojis on startup and save their IDs to `config.json`; default `true` |
| `Wayback Price Fallback` | if `true`, vaulted offers with no price get a best-effort USD list price from the Wayback Machine (slow, USD-only); default `false` |
| `Steam Poll` / `Steam Locale` | poll Steam featured categories for 100%-off titles (usually empty; SteamDB feed stays primary). Locale e.g. `pl`/`en` |
| `CheapShark Enrich` | fill missing Epic prices (converted to zł) and attach Steam-review ratings via CheapShark (free, keyless); default `true` |

No `config.json` in the image — it is mounted at runtime.

## Why not Playwright scraping?

The old scraper looked for a `Free Now` span on `/free-games`. Epic's
Christmas mystery games are vaulted offers (no such card, price 0/0), so
they were missed. `epic.py` now reads Epic's public
`freeGamesPromotions` JSON and takes every offer with an active 100%-off
window (`discountPercentage == 0`) — weekly games and mystery games alike.
Upcoming windows are ignored until they start. Vaulted mystery offers
report price 0/0 in every region, so they show just **ZA DARMO** with no
strikethrough price; weekly free games show the localized pre-discount
price for `Country`, formatted natively (e.g. `69,00 zł` for `PL`).
Posts are Polish by default (`ZA DARMO`, `kończy się …`, `Odbierz grę`).

## Local dev

```bash
pip install -r requirements.txt
python -m unittest discover -s tests -v
python gamie.py
```
