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

class container(discord.ui.Container):
    def __init__(self, url, cover, ping, title, timestamp):
        super().__init__() 

        if cover:
            self.add_item(discord.ui.MediaGallery(
                MediaGalleryItem(media=cover)
            ))

        self.add_item(discord.ui.TextDisplay(f'<@&{ping}>'))
        self.add_item(discord.ui.TextDisplay(f'{title}'))

        if timestamp:
            self.add_item(discord.ui.TextDisplay(f'Odbierz do: <t:{timestamp}:F>'))

        self.add_item(discord.ui.ActionRow().add_item(
            discord.ui.Button(
                label='Odbierz grę',
                style=discord.ButtonStyle.link,
                url=url
            )
        ))


class gameView(discord.ui.LayoutView):
    def __init__(self, url, cover, ping, title, timestamp = None):
        super().__init__()
        self.add_item(container(url, cover, ping, title, timestamp))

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
        free = await scraper.get_free()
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
            view = gameView(game[1], game[2], config['Ping'], game[0], game[3] if len(game) > 3 else None)
            await channel.send(view=view)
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
        unixTime = int(embed.timestamp.timestamp())
        if '(Game)' in embed.description:
            view = gameView(embed.url, embed.thumbnail.url, config['Ping'], config['Title Game'], unixTime)
        else:
            view = gameView(embed.url, embed.thumbnail.url, config['Ping'], config['Title DLC'], unixTime)
        await channel.send(view=view)

@client.tree.command(name='resend')
async def parse_authors(interaction):
    if str(interaction.user.id) != config['Admin']:
        await interaction.response.send_message("You don't have permissions to do that.", ephemeral=True)
        return
    
    channel = client.get_channel(int(config['SteamDB Feed']))
    if not channel:
        await interaction.response.send_message('Channel not found', ephemeral=True)
        return

    await interaction.response.send_message('Parsing messages...', ephemeral=True)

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
                view = gameView(embed.url, embed.thumbnail.url, config['Ping'], config['Title Game'], unixTime)
            else:
                view = gameView(embed.url, embed.thumbnail.url, config['Ping'], config['Title DLC'], unixTime)
            await channel.send(view=view)

@client.tree.command(name='status')
async def test(interaction: discord.Interaction):
    await interaction.response.send_message("Gamie is working (probably).")

@client.event
async def on_ready():
    await client.tree.sync()
    if not check.is_running():
        # loop() runs the body immediately on start(); do not also call it.
        check.start()

client.run(config['Token'])
