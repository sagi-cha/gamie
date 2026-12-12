import discord
from discord.ext import tasks
import scraper
import datetime
import json
from discord.components import MediaGalleryItem
from discord.ext import commands

intents = discord.Intents.default()
intents.dm_messages = True
intents.message_content = True
client = commands.Bot(command_prefix=f'gamie!', intents=intents)

with open('config.json', 'r', encoding='utf-8') as f:
    config = json.load(f)


_EMOJI_CACHE: dict = {}


def _store_png_bytes(key: str) -> bytes | None:
    """White store mark as PNG (e.g. /tmp/epicgames.png rendered earlier),
    or None. Discord rejects SVG emoji assets (Invalid Asset), so store
    marks must be rasterized PNGs."""
    import os

    slug = {'epic': 'epicgames'}.get(key, key)
    for path in (f'assets/{slug}.png', f'/app/assets/{slug}.png', f'/tmp/{slug}.png'):
        try:
            with open(path, 'rb') as f:
                return f.read()
        except Exception:
            continue
    # Fall back to fetching + rasterizing the Simple Icons SVG when possible.
    try:
        import urllib.request

        req = urllib.request.Request(
            f'https://cdn.simpleicons.org/{slug}/white',
            headers={'User-Agent': 'gamie'},
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            svg = resp.read()
        import cairosvg

        return cairosvg.svg2png(bytestring=svg, output_width=128, output_height=128, background_color='transparent')
    except Exception:
        return None


def _star_png_bytes() -> bytes | None:
    """Small white star PNG (drawn locally, no external asset needed)."""
    try:
        import io
        import math

        from PIL import Image, ImageDraw

        im = Image.new('RGBA', (128, 128), (0, 0, 0, 0))
        draw = ImageDraw.Draw(im)
        points = []
        for i in range(10):
            angle = math.radians(-90 + i * 36)
            radius = 56 if i % 2 == 0 else 23
            points.append((64 + radius * math.cos(angle), 64 + radius * math.sin(angle)))
        draw.polygon(points, fill=(255, 255, 255, 255))
        buf = io.BytesIO()
        im.save(buf, format='PNG')
        return buf.getvalue()
    except Exception:
        pass
    # Stdlib fallback: rasterize the same star into a minimal RGBA PNG.
    try:
        import math
        import struct
        import zlib

        size = 128
        cx = cy = size // 2
        outer, inner = 56, 23
        verts = []
        for i in range(10):
            ang = math.radians(-90 + i * 36)
            rad = outer if i % 2 == 0 else inner
            verts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))

        def _inside(x, y):
            inside = False
            j = len(verts) - 1
            for i in range(len(verts)):
                xi, yi = verts[i]
                xj, yj = verts[j]
                if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi) + xi):
                    inside = not inside
                j = i
            return inside

        def _chunk(tag, data):
            return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)

        raw = bytearray()
        for y in range(size):
            raw.append(0)
            for x in range(size):
                raw += bytes((255, 255, 255, 255)) if _inside(x, y) else bytes((0, 0, 0, 0))
        png = (b'\x89PNG\r\n\x1a\n'
               + _chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 6, 0, 0, 0))
               + _chunk(b'IDAT', zlib.compress(bytes(raw)))
               + _chunk(b'IEND', b''))
        return png
    except Exception:
        return None


async def _ensure_app_emoji(key: str) -> discord.PartialEmoji | None:
    """Return/readily-create one application emoji; cache id in config.json.

    Discord allows an app to own its emojis (up to 2000) usable in every
    guild the bot is in. First run creates epic/steam/star (white marks)
    and persists the ids under config["Store Emojis"], so an existing
    config.json needs no emoji setup at all.
    """
    if key in _EMOJI_CACHE:
        return _EMOJI_CACHE[key]
    ids = config.setdefault('Store Emojis', {})
    emoji_id = ids.get(key)
    if emoji_id:
        emoji = discord.PartialEmoji(name=key, id=int(emoji_id))
        _EMOJI_CACHE[key] = emoji
        return emoji
    if not config.get('Auto Create Emojis', True):
        return None
    try:
        # discord.py has no application-emoji helper; use REST directly.
        # POST /applications/{id}/emojis {name, image(data-uri)}.
        image = None
        if key == 'star':
            png = _star_png_bytes()
            if png:
                import base64

                image = 'data:image/png;base64,' + base64.b64encode(png).decode()
        else:
            png = _store_png_bytes(key)
            if png:
                import base64

                image = 'data:image/png;base64,' + base64.b64encode(png).decode()
        if not image:
            return None
        # Application id from the token itself (bot user id == app id);
        # avoids a gateway-bound application_info() call.
        try:
            import base64 as _b64

            token = str(config['Token'])
            app_id = int(_b64.urlsafe_b64decode(token.split('.')[0] + '==').decode().split(':')[0])
        except Exception:
            app_id = (await client.application_info()).id
        import aiohttp

        async with aiohttp.ClientSession() as session:
            async with session.post(
                f'https://discord.com/api/v10/applications/{app_id}/emojis',
                json={'name': key, 'image': image},
                headers={'Authorization': f"Bot {config['Token']}", 'Content-Type': 'application/json'},
            ) as resp:
                if resp.status >= 300:
                    raise RuntimeError(f'emoji create HTTP {resp.status}: {await resp.text()}')
                data = await resp.json()
        created = discord.PartialEmoji(name=data.get('name', key), id=int(data['id']))
        ids[key] = str(created.id)
        _EMOJI_CACHE[key] = created
        try:
            with open('config.json', 'w', encoding='utf-8') as f:
                json.dump(config, f, indent=2, ensure_ascii=False)
        except Exception as exc:
            print(f'[!] could not persist emoji id for {key}: {exc}')
        print(f'[+] created application emoji {key}:{created.id}')
        return created
    except Exception as exc:
        # Duplicate-name (emoji already on this app from a previous run/manual
        # setup) is not fatal: adopt the existing emoji by name if present.
        print(f'[!] auto-create emoji {key} failed: {exc}')
        try:
            # Re-derive app id (the except path may run before it was set).
            try:
                import base64 as _b64

                _token = str(config['Token'])
                _app_id = int(_b64.urlsafe_b64decode(_token.split('.')[0] + '==').decode().split(':')[0])
            except Exception:
                _app_id = app_id
            import aiohttp

            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f'https://discord.com/api/v10/applications/{_app_id}/emojis',
                    headers={'Authorization': f"Bot {config['Token']}"},
                ) as resp:
                    if resp.status < 300:
                        for item in (await resp.json()).get('items', []):
                            if item.get('name') == key:
                                adopted = discord.PartialEmoji(name=key, id=int(item['id']))
                                ids[key] = str(item['id'])
                                _EMOJI_CACHE[key] = adopted
                                try:
                                    with open('config.json', 'w', encoding='utf-8') as _f:
                                        json.dump(config, _f, indent=2, ensure_ascii=False)
                                except Exception:
                                    pass
                                return adopted
        except Exception:
            pass
        return None


def _app_emoji(key):
    """Cached application emoji (sync; call _ensure_app_emoji first)."""
    if key in _EMOJI_CACHE:
        return _EMOJI_CACHE[key]
    return None


def _store_emoji(store):
    """Application emoji for a store button, from config (ids are per-bot-app)."""
    return _app_emoji(store)


def _ping_text(ping, guild_id=None):
    """Text for the ping line. A guild-id ping means @everyone: render it
    literally (@everyone), never as <@&guild_id> -- Discord renders the
    latter as @@everyone because the @everyone role name starts with @."""
    if not ping:
        return None
    ping = str(ping).strip()
    if ping == '@everyone':
        return '@everyone'
    if guild_id is not None and ping == str(guild_id):
        return '@everyone'
    if ping.startswith('<@&') and ping.endswith('>'):
        return ping
    return f'<@&{ping}>'


def _allowed_mentions(ping, guild_id=None):
    """AllowedMentions for a send: let the configured ping through, nothing else."""
    if not ping:
        return discord.AllowedMentions.none()
    ping = str(ping).strip()
    if ping == '@everyone' or ping == str(guild_id):
        return discord.AllowedMentions(everyone=True, roles=False, users=False, replied_user=False)
    role_id = ping.removeprefix('<@&').removesuffix('>')
    return discord.AllowedMentions(everyone=False, roles=[discord.Object(id=int(role_id))], users=False, replied_user=False)


def _resolve_ping(ping, channel):
    """(ping_text, allowed_mentions) resolving @everyone against the target channel's guild."""
    guild_id = getattr(getattr(channel, 'guild', None), 'id', None)
    return _ping_text(ping, guild_id), _allowed_mentions(ping, guild_id)


class container(discord.ui.Container):
    """F1 layout: banner, ping on its own line, title block with a disabled
    rating button (star application emoji + percent) as the Section accessory
    on the right, then the claim button. No accent colour/border, no
    thumbnail art. Missing fields are omitted so posts stay minimal.
    """

    def __init__(self, url, cover, ping, title, timestamp=None, price=None, store=None, rating=None, store_emoji=None, star_emoji=None):
        super().__init__()

        if cover:
            self.add_item(discord.ui.MediaGallery(
                MediaGalleryItem(media=cover, description=title)
            ))

        if ping:
            # ping may be pre-rendered ('@everyone' / '<@&id>' via _resolve_ping)
            # or a bare role id; @everyone stays literal, never <@&guild_id>.
            ping_text = ping if str(ping).startswith(('@', '<@&')) else f'<@&{ping}>'
            self.add_item(discord.ui.TextDisplay(ping_text))

        bits = []
        if price:
            bits.append(f'~~{price}~~ **ZA DARMO**')
        else:
            bits.append('**ZA DARMO**')
        if timestamp:
            bits.append(f'kończy się <t:{timestamp}:R>')

        title_block = discord.ui.TextDisplay(f'## {title}\n-# ' + ' • '.join(bits))
        if rating:
            rating_button = discord.ui.Button(
                label=rating,
                style=discord.ButtonStyle.secondary,
                disabled=True,
                custom_id='gamie-rating-static',
                emoji=star_emoji,
            )
            self.add_item(discord.ui.Section(title_block, accessory=rating_button))
        else:
            self.add_item(title_block)

        self.add_item(discord.ui.ActionRow().add_item(
            discord.ui.Button(
                label='Odbierz grę',
                style=discord.ButtonStyle.link,
                url=url,
                emoji=store_emoji,
            )
        ))


class gameView(discord.ui.LayoutView):
    def __init__(self, url, cover, ping, title, timestamp=None, price=None, store=None, rating=None, store_emoji=None, star_emoji=None):
        super().__init__()
        self.add_item(container(url, cover, ping, title, timestamp, price, store, rating, store_emoji, star_emoji))

# ? Freebies task
import asyncio
_check_running = asyncio.Lock()

@tasks.loop(hours=4)
async def check(bypass = False):
    # on_ready() used to both start() this loop and await check(True) directly,
    # so the first pass ran twice concurrently: both copies scanned history
    # before either posted, so neither saw the other's message and the game
    # was sent twice. The lock makes overlapping passes harmless.
    if _check_running.locked():
        print('check already running, skipping')
        return
    async with _check_running:
        print('checking')
        channel = client.get_channel(int(config["Channel"]))
        free = await scraper.get_free(
            country=config.get('Country', 'PL'),
            locale=config.get('Locale', 'pl-PL'),
            wayback_fallback=bool(config.get('Wayback Price Fallback', False)),
            steam_poll=bool(config.get('Steam Poll', True)),
            steam_locale=config.get('Steam Locale', 'pl'),
            cheapshark_enrich=bool(config.get('CheapShark Enrich', True)),
        )
        posted = set()
        # Only the last 30 days count as "already posted": a game that was
        # free months ago may legitimately be free again, and scanning the
        # channel's entire history every 4h gets slower forever.
        since = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30)
        async for msg in channel.history(limit=None, after=since):
            for component in _iter_components(msg.components):
                url = getattr(component, 'url', None)
                if url:
                    posted.add(url.rstrip('/'))
        for game in free:
            print('GAME: ', game[1])
            key = game[1].rstrip('/')
            if key in posted:
                continue
            posted.add(key)
            ping_text, mentions = _resolve_ping(config['Ping'], channel)
            store = game[5] if len(game) > 5 else 'epic'
            store_emoji = await _ensure_app_emoji(store)
            star_emoji = await _ensure_app_emoji('star') if (len(game) > 6 and game[6]) else None
            view = gameView(
                game[1], game[2], ping_text, game[0],
                game[3] if len(game) > 3 else None,
                game[4] if len(game) > 4 else None,
                store,
                game[6] if len(game) > 6 else None,
                store_emoji=store_emoji,
                star_emoji=star_emoji,
            )
            await channel.send(view=view, allowed_mentions=mentions)
        print('checked')

def _iter_components(components):
    """Recursively yield all leaf components."""
    for component in components:
        if hasattr(component, 'children'):
            yield from _iter_components(component.children)
        else:
            yield component

@client.event
async def on_message(message):
    if str(message.channel.id) != config['SteamDB Feed']:
        return
    
    if message.author.name != 'SteamDB #free-promotions':
        return

    for embed in message.embeds:
        channel = client.get_channel(int(config["Channel"]))
        unixTime = int(embed.timestamp.timestamp()) if embed.timestamp else None
        if embed.description and '(Game)' in embed.description:
            title = embed.title or config.get('Title Game') or 'Gra'
        else:
            title = embed.title or config.get('Title DLC') or 'DLC'
        cover = None
        if embed.thumbnail and embed.thumbnail.url:
            cover = embed.thumbnail.url
        ping_text, mentions = _resolve_ping(config['Ping'], channel)
        view = gameView(embed.url, cover, ping_text, title, unixTime, None, 'steam',
                        store_emoji=await _ensure_app_emoji('steam'))
        await channel.send(view=view, allowed_mentions=mentions)

@client.tree.command(name='resend')
async def parse_authors(interaction):
    if str(interaction.user.id) != config['Admin']:
        await interaction.response.send_message("Nie masz do tego uprawnień.", ephemeral=True)
        return
    
    channel = client.get_channel(int(config['SteamDB Feed']))
    if not channel:
        await interaction.response.send_message('Nie znaleziono kanału', ephemeral=True)
        return

    await interaction.response.send_message('Parsowanie wiadomości...', ephemeral=True)

    async for msg in channel.history(limit=None):
        if msg.author.name != 'SteamDB #free-promotions':
            return
        
        found = False

        for reaction in msg.reactions:
            if str(reaction.emoji) == '⭐':
                found = True

        if not found:
            continue

        for embed in msg.embeds:
            channel = client.get_channel(int(config["Channel"]))
            if embed.timestamp:
                unixTime = int(embed.timestamp.timestamp())
            else:
                unixTime = None
            if '(Game)' in embed.description:
                title = embed.title or config.get('Title Game') or 'Gra'
            else:
                title = embed.title or config.get('Title DLC') or 'DLC'
            cover = None
            if embed.thumbnail and embed.thumbnail.url:
                cover = embed.thumbnail.url
            ping_text, mentions = _resolve_ping(config['Ping'], channel)
            view = gameView(embed.url, cover, ping_text, title, unixTime, None, 'steam',
                            store_emoji=await _ensure_app_emoji('steam'))
            await channel.send(view=view, allowed_mentions=mentions)

@client.tree.command(name='status')
async def test(interaction: discord.Interaction):
    await interaction.response.send_message("Gamie działa (chyba).")

@client.event
async def on_ready():
    # Pre-create/cache store+star application emojis (persisted to config.json).
    for _key in ('epic', 'steam', 'star'):
        await _ensure_app_emoji(_key)
    await client.tree.sync()
    if not check.is_running():
        # loop() runs the body immediately on start(); do not also call it.
        check.start()

if __name__ == '__main__':
    client.run(config['Token'])
