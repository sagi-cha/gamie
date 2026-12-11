import unittest

import steam


def item(appid=1, name='Free Now Game', original=8299, final=0, percent=100,
         currency='PLN', end=1797530400, header='https://x/h.jpg', capsule='https://x/l.jpg'):
    return {'id': appid, 'name': name, 'original_price': original, 'final_price': final,
            'discount_percent': percent, 'currency': currency,
            'discount_expiration': end, 'header_image': header,
            'large_capsule_image': capsule}


def payload(*items):
    return {'specials': {'items': list(items)}, 'top_sellers': {'items': []}, 'new_releases': {'items': []}}


class ExtractFreeSteamGames(unittest.TestCase):
    def test_100_off_with_localized_price(self):
        self.assertEqual(
            steam.extract_free_games(payload(item())),
            [['Free Now Game', 'https://store.steampowered.com/app/1/',
              'https://x/l.jpg', 1797530400, '82.99 PLN']],
        )

    def test_usd_price(self):
        free = steam.extract_free_games(
            payload(item(original=1799, currency='USD')), country='US')
        self.assertEqual(free[0][4], '17.99 USD')

    def test_discounted_not_free(self):
        self.assertEqual(steam.extract_free_games(payload(item(final=3319, percent=60))), [])

    def test_permanently_free_excluded(self):
        self.assertEqual(steam.extract_free_games(payload(item(original=0))), [])
        self.assertEqual(steam.extract_free_games(payload(item(original=None))), [])

    def test_duplicate_appid_deduped(self):
        free = steam.extract_free_games(payload(item(), item(name='Dup')))
        self.assertEqual(len(free), 1)

    def test_empty_payload(self):
        self.assertEqual(steam.extract_free_games({}), [])
        self.assertEqual(steam.extract_free_games(payload()), [])


if __name__ == '__main__':
    unittest.main()
