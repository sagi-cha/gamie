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
        'Country': 'PL', 'Locale': 'en-US',
        'Store Emojis': {'epic': '1581087211674411028', 'steam': '1581087217382858832'},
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
            'https://store.epicgames.com/en-US/p/x',
            'https://cdn.example/wide.jpg', '222', 'Some Game',
            1797523200, 'PLN 69.00 PLN', 'epic',
        )
        comps = _flatten(view.to_components())
        self.assertEqual(comps[0]['type'], 17)
        self.assertIsNone(comps[0].get('accent_color'))  # no coloured border
        texts = [c.get('content', '') for c in comps if c.get('type') == 10]
        self.assertIn('<@&222>', texts)
        title_text = [t for t in texts if t.startswith('## ')][0]
        self.assertEqual(title_text, '## Some Game\n-# ~~PLN 69.00 PLN~~ **FREE** • ends <t:1797523200:R>')
        buttons = [c for c in comps if c.get('type') == 2]
        self.assertEqual(len(buttons), 1)
        self.assertEqual(buttons[0]['label'], 'Odbierz grę')
        self.assertEqual(buttons[0]['emoji'], {'id': 1581087211674411028, 'name': 'epic'})
        galleries = [c for c in comps if c.get('type') == 12]
        self.assertEqual(len(galleries), 1)  # full banner, no small thumbnail

    def test_steam_layout_without_price(self):
        view = gamie.gameView(
            'https://store.steampowered.com/app/1/', None, '222', 'Steam Game',
            1797523200, None, 'steam',
        )
        comps = _flatten(view.to_components())
        texts = [c.get('content', '') for c in comps if c.get('type') == 10]
        title_text = [t for t in texts if t.startswith('## ')][0]
        self.assertEqual(title_text, '## Steam Game\n-# **FREE** • ends <t:1797523200:R>')
        buttons = [c for c in comps if c.get('type') == 2]
        self.assertEqual(buttons[0]['emoji'], {'id': 1581087217382858832, 'name': 'steam'})
        self.assertFalse([c for c in comps if c.get('type') == 12])  # no cover -> no gallery

    def test_minimal_when_nothing_known(self):
        view = gamie.gameView('https://example.com/g', None, None, 'Bare', None, None, None)
        comps = _flatten(view.to_components())
        texts = [c.get('content', '') for c in comps if c.get('type') == 10]
        self.assertEqual(texts, ['## Bare\n-# **FREE**'])
        buttons = [c for c in comps if c.get('type') == 2]
        self.assertNotIn('emoji', buttons[0])


if __name__ == '__main__':
    unittest.main()
