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


def _app_emoji(key):
    """Application emoji by config key ('Store Emojis'), or None if unset."""
    ids = config.get('Store Emojis') or {}
    emoji_id = ids.get(key)
    if emoji_id:
        return discord.PartialEmoji(name=key, id=int(emoji_id))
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

    def __init__(self, url, cover, ping, title, timestamp=None, price=None, store=None, rating=None):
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
                emoji=_app_emoji('star'),
            )
            self.add_item(discord.ui.Section(title_block, accessory=rating_button))
        else:
            self.add_item(title_block)

        self.add_item(discord.ui.ActionRow().add_item(
            discord.ui.Button(
                label='Odbierz grę',
                style=discord.ButtonStyle.link,
                url=url,
                emoji=_store_emoji(store),
            )
        ))


class gameView(discord.ui.LayoutView):
    def __init__(self, url, cover, ping, title, timestamp=None, price=None, store=None, rating=None):
        super().__init__()
        self.add_item(container(url, cover, ping, title, timestamp, price, store, rating))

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
            cheapshark_enrich=bool(config.get('CheapShark Enrich', False)),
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
            view = gameView(
                game[1], game[2], ping_text, game[0],
                game[3] if len(game) > 3 else None,
                game[4] if len(game) > 4 else None,
                game[5] if len(game) > 5 else 'epic',
                game[6] if len(game) > 6 else None,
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
        view = gameView(embed.url, cover, ping_text, title, unixTime, None, 'steam')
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
            view = gameView(embed.url, cover, ping_text, title, unixTime, None, 'steam')
            await channel.send(view=view, allowed_mentions=mentions)

@client.tree.command(name='status')
async def test(interaction: discord.Interaction):
    await interaction.response.send_message("Gamie działa (chyba).")

@client.event
async def on_ready():
    await client.tree.sync()
    if not check.is_running():
        # loop() runs the body immediately on start(); do not also call it.
        check.start()

if __name__ == '__main__':
    client.run(config['Token'])
