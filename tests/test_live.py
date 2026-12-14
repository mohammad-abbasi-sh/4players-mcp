"""Live tests — cautious requests against the real 4p.de
feeds and article pages. Marked `live`; run explicitly:

    pytest tests/test_live.py -v -m live
"""
import json
import pathlib
import sys
import unittest

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))

from fourplayers_mcp import server as srv


def _call(fn, *args, **kwargs):
    return json.loads(fn(*args, **kwargs))


@pytest.mark.live
class TestLive(unittest.TestCase):
    def test_latest_live(self):
        out = _call(srv.fourp_latest, limit=5)
        self.assertNotIn("error", out)
        self.assertEqual(out["count"], 5)
        self.assertGreaterEqual(out["total_results"], 20)
        first = out["items"][0]
        self.assertTrue(first["link"].startswith("https://www.4p.de/"))
        self.assertTrue(first["title"])
        self.assertTrue(first["categories"])

    def test_latest_kind_live(self):
        out = _call(srv.fourp_latest, limit=5, kind="news")
        self.assertNotIn("error", out)
        self.assertTrue(all(i["kind"] == "news" for i in out["items"]))

    def test_latest_kind_invalid_live(self):
        out = _call(srv.fourp_latest, kind="kolumnen")
        self.assertIn("error", out)

    def test_by_category_live(self):
        out = _call(srv.fourp_by_category, "PlayStation", limit=5)
        self.assertNotIn("error", out)
        self.assertGreaterEqual(out["total_results"], 1)
        self.assertTrue(all(
            any("playstation" in c.casefold() for c in i["categories"])
            for i in out["items"]))

    def test_search_live(self):
        out = _call(srv.fourp_search, "GTA 6", limit=5)
        self.assertNotIn("error", out)
        self.assertGreaterEqual(out["total_results"], 1)

    def test_by_author_live(self):
        latest = _call(srv.fourp_latest, limit=25)
        authors = [i["author"] for i in latest["items"] if i["author"]]
        self.assertTrue(authors)
        out = _call(srv.fourp_by_author, authors[0], limit=5)
        self.assertNotIn("error", out)
        self.assertGreaterEqual(out["total_results"], 1)

    def test_categories_live(self):
        out = _call(srv.fourp_categories)
        self.assertNotIn("error", out)
        self.assertGreaterEqual(out["count"], 10)
        names = [c["category"] for c in out["categories"]]
        self.assertIn("News", names)

    def test_get_article_live(self):
        latest = _call(srv.fourp_latest, limit=10)
        url = latest["items"][0]["link"]
        out = _call(srv.fourp_get_article, url)
        self.assertNotIn("error", out)
        self.assertTrue(out["title"])
        if not out["paywalled"]:
            self.assertGreater(out["word_count"], 50)
        self.assertNotIn("externer Inhalt", out["body"])

    def test_get_article_refuses_feed_live(self):
        out = _call(srv.fourp_get_article, "https://www.4p.de/feed")
        self.assertIn("error", out)

    def test_health_live(self):
        out = _call(srv.fourp_health)
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["http_status"], 200)


if __name__ == "__main__":
    unittest.main()
