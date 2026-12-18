import json, os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import scraper, validate

REC = {"id": "t", "name": "Örnek Kafe", "district": "Sorgun", "address": "A", "lat": 39.8, "lng": 35.1,
       "rating": 4.0, "reviews": 3, "maps_url": "https://www.google.com/maps?cid=1", "last_updated": "2026-01-01"}
PLACE = {"id": "P", "displayName": {"text": "Örnek Kafe"}, "formattedAddress": "B", "rating": 4.5, "userRatingCount": 9,
         "location": {"latitude": 39.8, "longitude": 35.1}, "googleMapsUri": "https://maps.google.com/?cid=2"}


class ScraperTests(unittest.TestCase):
    def test_repo_data_is_valid(self):
        with open(os.path.join(ROOT, "reviews_database.json"), encoding="utf-8") as f:
            self.assertEqual(validate.validate(json.load(f)), [])

    def test_bad_record_rejected(self):
        self.assertTrue(validate.check_record({**REC, "reviews": 0, "address": "", "rating": "4"}))

    def test_far_or_differently_named_place_not_matched(self):
        self.assertIsNone(scraper.match(REC, [{**PLACE, "location": {"latitude": 40, "longitude": 35.1}}]))
        self.assertIsNone(scraper.match(REC, [{**PLACE, "displayName": {"text": "Başka Yer"}}]))
        self.assertIs(scraper.match(REC, [PLACE]), PLACE)

    def test_incomplete_api_result_keeps_old_record(self):
        self.assertEqual(scraper.apply(REC, {**PLACE, "userRatingCount": None}, None), REC)

    def test_no_reviews_no_analysis(self):
        new = scraper.apply(REC, PLACE, "anahtar-yok")
        self.assertEqual((new["reviews"], new["likes"], new["complaints"]), (9, [], []))

    def test_counts_come_from_cited_reviews(self):
        items = [{"title": "x", "review_ids": [0, 0, 7], "count": 500}, {"title": "y", "review_ids": []}]
        self.assertEqual(scraper.grounded(items, 2), [{"title": "x", "desc": "", "count": 1}])


if __name__ == "__main__":
    unittest.main()
