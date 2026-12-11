import unittest

import epic


def el(title="Skull and Bones Deluxe Edition", slug="skull-and-bones--deluxe-edition",
       active=None, upcoming=None, mappings=None, url_slug=None, images=None, price=None):
    def group(windows):
        return [{"promotionalOffers": [
            {"startDate": s, "endDate": e,
             "discountSetting": {"discountType": "PERCENTAGE", "discountPercentage": 0}}
            for s, e in windows or []
        ]}] if windows else []
    return {
        "title": title,
        "offerType": "OTHERS",
        "productSlug": "[]" if mappings == [] else (slug or "[]"),
        "urlSlug": url_slug or "holidaysale-mysterygame1-2026",
        "catalogNs": {"mappings": mappings if mappings is not None else
                      [{"pageSlug": slug, "pageType": "productHome"}]},
        "offerMappings": [],
        "keyImages": images or [{"type": "DieselStoreFrontWide", "url": "https://cdn.example/wide.jpg"}],
        "price": price if price is not None else {"totalPrice": {"originalPrice": 0, "discountPrice": 0}},
        "promotions": {"promotionalOffers": group(active),
                       "upcomingPromotionalOffers": group(upcoming)},
    }


def payload(*elements):
    return {"data": {"Catalog": {"searchStore": {"elements": list(elements), "paging": {}}}}}


NOW = 1796970000  # 2026-12-11 ~03:00 UTC -- inside the live mystery window


class ExtractFreeGames(unittest.TestCase):
    def test_christmas_mystery_game_now_free(self):
        # The live 2026 case: vaulted offer, price 0/0, 100%-off window active.
        p = payload(el(active=[("2026-12-10T16:00:00.000Z", "2026-12-17T16:00:00.000Z")]))
        free = epic.extract_free_games(p, now=NOW)
        self.assertEqual(len(free), 1)
        self.assertEqual(free[0][0], "Skull and Bones Deluxe Edition")
        self.assertEqual(free[0][1], "https://store.epicgames.com/en-US/p/skull-and-bones--deluxe-edition")
        self.assertEqual(free[0][2], "https://cdn.example/wide.jpg")
        self.assertEqual(free[0][3], 1797523200)  # 2026-12-17T16:00Z

    def test_upcoming_mystery_game_not_yet_free(self):
        p = payload(el(title="Mystery Game 2 - Holiday Sale 2026", mappings=[],
                       slug=None,
                       upcoming=[("2026-12-17T16:00:00.000Z", "2026-12-18T16:00:00.000Z")]))
        self.assertEqual(epic.extract_free_games(p, now=NOW), [])

    def test_discounted_not_free(self):
        e = el(active=None)
        e["promotions"] = {"promotionalOffers": [{"promotionalOffers": [
            {"startDate": "2026-12-10T16:00:00.000Z", "endDate": "2027-01-07T16:00:00.000Z",
             "discountSetting": {"discountType": "PERCENTAGE", "discountPercentage": 20}}]}],
            "upcomingPromotionalOffers": []}
        e["price"] = {"totalPrice": {"originalPrice": 8400, "discountPrice": 1680}}
        self.assertEqual(epic.extract_free_games(payload(e), now=NOW), [])

    def test_expired_window_skipped(self):
        p = payload(el(active=[("2026-12-01T16:00:00.000Z", "2026-12-08T16:00:00.000Z")]))
        self.assertEqual(epic.extract_free_games(p, now=NOW), [])

    def test_weekly_free_game_home_slug_and_image_fallback(self):
        e = el(title="Them's Fightin' Herds", slug="thems-fightin-herds/home",
               active=[("2026-12-10T16:00:00.000Z", "2026-12-17T16:00:00.000Z")],
               images=[{"type": "Thumbnail", "url": "https://cdn.example/thumb.jpg"}])
        free = epic.extract_free_games(payload(e), now=NOW)
        self.assertEqual(free[0][1], "https://store.epicgames.com/en-US/p/thems-fightin-herds")
        self.assertEqual(free[0][2], "https://cdn.example/thumb.jpg")

    def test_price_localized_and_vaulted_none(self):
        def priced(fmt, code, orig):
            return {"totalPrice": {"originalPrice": orig, "discountPrice": 0,
                    "currencyCode": code, "currencyInfo": {"decimals": 2},
                    "fmtPrice": {"originalPrice": fmt, "discountPrice": "0"}}}
        win = [("2026-12-10T16:00:00.000Z", "2026-12-17T16:00:00.000Z")]
        pl = epic.extract_free_games(payload(el(active=win, price=priced("PLN\u00a069.00", "PLN", 6900))), now=NOW)
        us = epic.extract_free_games(payload(el(active=win, price=priced("$19.99", "USD", 1999))), now=NOW)
        vaulted = epic.extract_free_games(payload(el(active=win)), now=NOW)
        self.assertEqual(pl[0][4], "PLN\u00a069.00 PLN")
        self.assertEqual(us[0][4], "$19.99 USD")
        self.assertIsNone(vaulted[0][4])

    def test_promotions_url_country(self):
        self.assertIn("country=PL&allowCountries=PL", epic.promotions_url("PL"))
        self.assertIn("country=US&allowCountries=US", epic.promotions_url("US"))
        self.assertIn("country=DE&allowCountries=DE", epic.promotions_url("de"))

    def test_empty_payload(self):
        self.assertEqual(epic.extract_free_games({}, now=NOW), [])
        self.assertEqual(epic.extract_free_games(payload(), now=NOW), [])


if __name__ == "__main__":
    unittest.main()
