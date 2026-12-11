import unittest
from unittest.mock import patch

import cheapshark


def deal(title, normal='39.99', pct='67', text='Mixed', appid='2853730'):
    return {'title': title, 'normalPrice': normal, 'steamRatingPercent': pct,
            'steamRatingText': text, 'steamAppID': appid}


class CheapSharkParsing(unittest.TestCase):
    def test_exact_title_match_only(self):
        deals = [deal('Skull and Bones'), deal('Skull and Bones Deluxe Edition')]
        self.assertIs(cheapshark._exact_deal(deals, 'Skull and Bones Deluxe Edition'), deals[1])
        self.assertIsNone(cheapshark._exact_deal(deals, 'Skull and Bones Premium'))

    def test_epic_price_and_rating(self):
        with patch.object(cheapshark, '_fetch_deals', return_value=[deal('Game X', normal='19.99', pct='97', text='Overwhelmingly Positive')]):
            self.assertEqual(
                cheapshark.epic_price_and_rating('Game X'),
                ('$19.99', '★ 97% Overwhelmingly Positive'),
            )

    def test_epic_zero_prices_dropped(self):
        with patch.object(cheapshark, '_fetch_deals', return_value=[deal('Game X', normal='0.00', pct='0', text='')]):
            self.assertEqual(cheapshark.epic_price_and_rating('Game X'), (None, None))

    def test_steam_rating_appid_guard(self):
        with patch.object(cheapshark, '_fetch_deals', return_value=[deal('Ravenfield', pct='97', text='Overwhelmingly Positive', appid='636480')]):
            self.assertEqual(cheapshark.steam_rating('Ravenfield', 636480), '★ 97% Overwhelmingly Positive')
            self.assertIsNone(cheapshark.steam_rating('Ravenfield', 1))

    def test_lookup_failure_is_none(self):
        with patch.object(cheapshark, '_fetch_deals', side_effect=RuntimeError('down')):
            self.assertEqual(cheapshark.epic_price_and_rating('Game X'), (None, None))
            self.assertIsNone(cheapshark.steam_rating('Game X'))


if __name__ == '__main__':
    unittest.main()
