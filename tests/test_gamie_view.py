import json
import os
import tempfile
import unittest

# gamie.py reads config.json at import; point it at a temp file first.
_TMP = tempfile.mkdtemp()
with open(os.path.join(_TMP, 'config.json'), 'w', encoding='utf-8') as f:
    json.dump({
        'Token': 'unused-in-tests', 'Channel': '1', 'Ping': '222', 'Admin': '3',
        'SteamDB Feed': '4', 'Title Game': 'Game', 'Title DLC': 'DLC',
        'Country': 'PL', 'Locale': 'pl-PL',
        'Store Emojis': {'epic': '111111111111111111', 'steam': '222222222222222222', 'star': '333333333333333333'},
    }, f)
os.chdir(_TMP)

import gamie  # noqa: E402


def _flatten(components):
    out = []
    for c in components or []:
        out.append(c)
        out.extend(_flatten(c.get('components')))
        for item in c.get('items') or []:
            out.append(item)
    return out


class GameViewLayout(unittest.TestCase):
    def test_epic_layout_j_o(self):
        view = gamie.gameView(
            'https://store.epicgames.com/pl-PL/p/x',
            'https://cdn.example/wide.jpg', '222', 'Some Game',
            1797523200, '69,00 zł', 'epic',
            store_emoji=gamie.discord.PartialEmoji(name='epic', id=111111111111111111),
        )
        comps = _flatten(view.to_components())
        self.assertEqual(comps[0]['type'], 17)
        self.assertIsNone(comps[0].get('accent_color'))  # no coloured border
        texts = [c.get('content', '') for c in comps if c.get('type') == 10]
        title_text = [t for t in texts if t.startswith('## ')][0]
        self.assertIn('<@&222>', texts)
        self.assertEqual(title_text, '## Some Game\n-# ~~69,00 zł~~ **ZA DARMO** • kończy się <t:1797523200:R>')
        buttons = [c for c in comps if c.get('type') == 2]
        self.assertEqual(len(buttons), 1)
        self.assertEqual(buttons[0]['label'], 'Odbierz grę')
        self.assertEqual(buttons[0]['emoji'], {'id': 111111111111111111, 'name': 'epic'})
        galleries = [c for c in comps if c.get('type') == 12]
        self.assertEqual(len(galleries), 1)  # full banner, no small thumbnail

    def test_rating_f1_accessory(self):
        view = gamie.gameView(
            'https://store.epicgames.com/pl-PL/p/x', None, '222', 'Rated Game',
            1797523200, '159,96 zł', 'epic', '67%',
            store_emoji=gamie.discord.PartialEmoji(name='epic', id=111111111111111111),
            star_emoji=gamie.discord.PartialEmoji(name='star', id=333333333333333333),
        )
        comps = _flatten(view.to_components())
        texts = [c.get('content', '') for c in comps if c.get('type') == 10]
        self.assertIn('<@&222>', texts)
        title_text = [t for t in texts if t.startswith('## ')][0]
        self.assertEqual(
            title_text,
            '## Rated Game\n-# ~~159,96 zł~~ **ZA DARMO** • kończy się <t:1797523200:R>',
        )
        self.assertNotIn('67%', title_text)  # percent lives on the button, not subtext
        sections = [c for c in comps if c.get('type') == 9]
        self.assertEqual(len(sections), 1)
        accessory = sections[0]['accessory']
        self.assertEqual(accessory['label'], '67%')
        self.assertTrue(accessory['disabled'])
        self.assertEqual(accessory['custom_id'], 'gamie-rating-static')
        self.assertEqual(accessory['emoji'], {'id': 333333333333333333, 'name': 'star'})

    def test_steam_layout_without_price(self):
        view = gamie.gameView(
            'https://store.steampowered.com/app/1/', None, '222', 'Steam Game',
            1797523200, None, 'steam',
            store_emoji=gamie.discord.PartialEmoji(name='steam', id=222222222222222222),
        )
        comps = _flatten(view.to_components())
        texts = [c.get('content', '') for c in comps if c.get('type') == 10]
        title_text = [t for t in texts if t.startswith('## ')][0]
        self.assertIn('<@&222>', texts)
        self.assertEqual(title_text, '## Steam Game\n-# **ZA DARMO** • kończy się <t:1797523200:R>')
        buttons = [c for c in comps if c.get('type') == 2]
        self.assertEqual(buttons[0]['emoji'], {'id': 222222222222222222, 'name': 'steam'})
        self.assertFalse([c for c in comps if c.get('type') == 12])  # no cover -> no gallery

    def test_ping_everyone_rendering(self):
        # guild-id ping == @everyone: must render literally, never @@everyone
        self.assertEqual(gamie._ping_text('1393611049411805264', 1393611049411805264), '@everyone')
        self.assertEqual(gamie._ping_text('@everyone', 1393611049411805264), '@everyone')
        self.assertEqual(gamie._ping_text('222', 1393611049411805264), '<@&222>')
        self.assertEqual(gamie._ping_text('<@&222>', 1393611049411805264), '<@&222>')
        self.assertIsNone(gamie._ping_text(None, 1393611049411805264))
        everyone = gamie._allowed_mentions('@everyone', 1393611049411805264)
        self.assertTrue(everyone.everyone)
        role = gamie._allowed_mentions('222', 1393611049411805264)
        self.assertFalse(role.everyone)

        # view built with pre-resolved @everyone shows it exactly once, no <@&...>
        view = gamie.gameView('https://example.com/g', None, '@everyone', 'Pingy', None, None, None)
        texts = [c.get('content', '') for c in _flatten(view.to_components()) if c.get('type') == 10]
        self.assertIn('@everyone', texts)
        self.assertFalse(any('<@&' in x for x in texts))

    def test_minimal_when_nothing_known(self):
        view = gamie.gameView('https://example.com/g', None, None, 'Bare', None, None, None)
        comps = _flatten(view.to_components())
        texts = [c.get('content', '') for c in comps if c.get('type') == 10]
        self.assertEqual(texts, ['## Bare\n-# **ZA DARMO**'])
        buttons = [c for c in comps if c.get('type') == 2]
        self.assertNotIn('emoji', buttons[0])


if __name__ == '__main__':
    unittest.main()
