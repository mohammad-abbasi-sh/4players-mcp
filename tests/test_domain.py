"""Offline tests — parse the recorded 4p.de fixtures only,
no network.

Run:  pytest tests/test_domain.py -v
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))

from fourplayers_mcp import domain as dom

FIX = pathlib.Path(__file__).resolve().parent / "fixtures"

NEWS_URL = (
    "https://www.4p.de/news/playstation-5-open-world-rollenspiel-"
    "chart-thq-nordic-gfk-entertainment-fans/3442554"
)
TEST_URL = (
    "https://www.4p.de/test/schroedingers-call-im-test-review-"
    "wertung-meinung-dieses-spiel-haelt-mich-leider-fuer-dumm/3443048"
)


def _read(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


class TestParseRss(unittest.TestCase):
    def setUp(self):
        self.feed = dom.parse_rss(_read("feed.xml"))
        self.items = self.feed["items"]

    def test_feed_shape(self):
        self.assertEqual(self.feed["count"], 25)
        self.assertEqual(len(self.items), 25)
        self.assertEqual(self.feed["feed_title"], "- 4P.de")

    def test_first_item_fields(self):
        first = self.items[0]
        self.assertTrue(first["title"].startswith("PlayStation 5: Comeback"))
        self.assertEqual(first["link"], NEWS_URL)
        self.assertTrue(first["description"].startswith("Jetzt ist er zurück"))
        self.assertEqual(first["published"], "2026-12-14T06:31:26+00:00")
        self.assertEqual(first["kind"], "news")
        self.assertEqual(
            first["categories"],
            ["News", "Action", "Gothic", "Info", "Piranha Bytes",
             "PlayStation5", "Rollenspiel"],
        )
        self.assertEqual(first["author"], "Patrick Poti")
        self.assertTrue(first["image_url"].startswith(
            "https://www.4p.de/wp-content/uploads/"))
        self.assertEqual(first["comments"], 0)
        self.assertEqual(first["id"], "3442554")

    def test_authors_images_comments(self):
        # dc:creator, enclosure image and slash:comments are on
        # all 25 sampled main-feed items.
        self.assertEqual(sum(1 for i in self.items if i["author"]), 25)
        self.assertEqual(sum(1 for i in self.items if i["image_url"]), 25)
        self.assertEqual(
            sum(1 for i in self.items if i["comments"] is not None), 25)

    def test_descriptions_never_empty(self):
        self.assertTrue(all(i["description"] for i in self.items))

    def test_kinds_from_link_path(self):
        counts = {}
        for i in self.items:
            counts[i["kind"]] = counts.get(i["kind"], 0) + 1
        self.assertEqual(counts, {"news": 21, "test": 2, "specials": 2})

    def test_nested_column_link(self):
        # Columns nest one level deeper:
        # /specials/kolumne/<slug>/<id> — kind stays "specials".
        kolumne = [i for i in self.items if "/kolumne/" in i["link"]]
        self.assertEqual(len(kolumne), 1)
        self.assertEqual(kolumne[0]["kind"], "specials")
        self.assertEqual(kolumne[0]["categories"][0], "Kolumnen")
        self.assertEqual(kolumne[0]["id"], "3442822")

    def test_no_offsite_links(self):
        self.assertTrue(all(
            i["link"].startswith("https://www.4p.de/")
            for i in self.items
        ))

    def test_dedupe_sort_newest_first(self):
        merged = dom.dedupe_sort(self.items * 2)
        self.assertEqual(len(merged), 25)
        pubs = [i["published"] for i in merged]
        self.assertEqual(pubs, sorted(pubs, reverse=True))

    def test_invalid_xml(self):
        with self.assertRaises(ValueError):
            dom.parse_rss("<not xml")


class TestOtherFeeds(unittest.TestCase):
    def test_news_feed(self):
        feed = dom.parse_rss(_read("feed-news.xml"))
        self.assertEqual(feed["count"], 25)
        self.assertEqual(
            feed["feed_title"],
            "Gaming-News: Aktuelle Spiele-Nachrichten für Gamer - 4P.de",
        )
        self.assertTrue(all(i["kind"] == "news" for i in feed["items"]))

    def test_search_feed(self):
        feed = dom.parse_rss(_read("feed-search.xml"))
        self.assertEqual(feed["count"], 25)
        self.assertEqual(feed["feed_title"], "Du hast nach GTA 6 gesucht - 4P.de")
        counts = {}
        for i in feed["items"]:
            counts[i["kind"]] = counts.get(i["kind"], 0) + 1
        self.assertEqual(counts, {"news": 21, "specials": 3, "test": 1})


class TestValidation(unittest.TestCase):
    def test_validate_limit(self):
        self.assertEqual(dom.validate_limit(10), 10)
        self.assertEqual(dom.validate_limit(25), 25)
        with self.assertRaises(ValueError):
            dom.validate_limit(0)
        with self.assertRaises(ValueError):
            dom.validate_limit(26)

    def test_validate_kind(self):
        self.assertEqual(dom.validate_kind("News"), "news")
        self.assertEqual(dom.validate_kind("TEST"), "test")
        self.assertEqual(dom.validate_kind("specials"), "specials")
        with self.assertRaises(ValueError):
            dom.validate_kind("kolumnen")
        with self.assertRaises(ValueError):
            dom.validate_kind("")

    def test_search_feed_url(self):
        self.assertEqual(
            dom.search_feed_url("GTA 6"),
            "https://www.4p.de/?s=GTA+6&feed=rss2",
        )
        with self.assertRaises(ValueError):
            dom.search_feed_url("  ")

    def test_article_parts(self):
        self.assertEqual(
            dom.article_parts(NEWS_URL),
            ("news",
             "playstation-5-open-world-rollenspiel-chart-thq-nordic-"
             "gfk-entertainment-fans",
             "3442554"),
        )
        self.assertEqual(
            dom.article_parts(TEST_URL + "/3")[0], "test")
        self.assertEqual(
            dom.article_parts(
                "https://www.4p.de/specials/kolumne/x-y/3442822"),
            ("specials", "x-y", "3442822"),
        )
        self.assertIsNone(dom.article_parts("https://www.4p.de/"))
        self.assertIsNone(dom.article_parts("https://www.4p.de/feed"))
        self.assertIsNone(dom.article_parts("https://www.4p.de/news/"))


class TestFilters(unittest.TestCase):
    def setUp(self):
        main = dom.parse_rss(_read("feed.xml"))["items"]
        news = dom.parse_rss(_read("feed-news.xml"))["items"]
        self.merged = dom.dedupe_sort(main + news)

    def test_merged_browse_set(self):
        self.assertEqual(len(self.merged), 29)

    def test_by_category(self):
        self.assertEqual(
            len(dom.filter_by_category(self.merged, "playstation")), 17)
        self.assertEqual(
            len(dom.filter_by_category(self.merged, "Tests")), 2)
        self.assertEqual(
            len(dom.filter_by_category(self.merged, "GTA 6")), 6)
        self.assertEqual(
            dom.filter_by_category(self.merged, "Gibtsnicht"), [])
        with self.assertRaises(ValueError):
            dom.filter_by_category(self.merged, "  ")

    def test_by_author(self):
        found = dom.filter_by_author(self.merged, "Wetterau")
        self.assertEqual(len(found), 12)
        self.assertTrue(all(
            "wetterau" in i["author"].casefold() for i in found))
        self.assertEqual(len(dom.filter_by_author(self.merged, "poti")), 8)
        self.assertEqual(dom.filter_by_author(self.merged, "Niemand"), [])
        with self.assertRaises(ValueError):
            dom.filter_by_author(self.merged, "  ")

    def test_by_kind(self):
        main = dom.parse_rss(_read("feed.xml"))["items"]
        self.assertEqual(len(dom.filter_by_kind(main, "test")), 2)
        self.assertEqual(len(dom.filter_by_kind(main, "specials")), 2)
        with self.assertRaises(ValueError):
            dom.filter_by_kind(main, "videos")

    def test_aggregate_categories(self):
        cats = dom.aggregate_categories(self.merged)
        self.assertEqual(cats[0], {"category": "News", "count": 25})
        self.assertEqual(cats[1], {"category": "PlayStation5", "count": 16})
        counts = [c["count"] for c in cats]
        self.assertEqual(counts, sorted(counts, reverse=True))

    def test_search_items(self):
        main = dom.parse_rss(_read("feed.xml"))["items"]
        self.assertEqual(len(dom.search_items(main, "Gothic")), 2)
        with self.assertRaises(ValueError):
            dom.search_items(main, "  ")


class TestJsonLd(unittest.TestCase):
    def test_news_article_graph_author_resolved(self):
        # author is an @id reference to a Person node in the
        # @graph — resolved to "Patrick Poti".
        ld = dom._json_ld_news(_read("article-news.html"))
        self.assertTrue(ld["headline"].startswith("PlayStation 5: Comeback"))
        self.assertEqual(ld["author"], "Patrick Poti")
        self.assertEqual(ld["datePublished"], "2026-12-14T06:31:26Z")
        self.assertEqual(ld["section"], "News")
        self.assertIn("Gothic", ld["keywords"])
        self.assertIsNone(ld["isAccessibleForFree"])

    def test_test_article_graph(self):
        ld = dom._json_ld_news(_read("article-test.html"))
        self.assertEqual(ld["author"], "Jonas Höger")
        self.assertEqual(ld["section"], "Tests")


class TestParseArticle(unittest.TestCase):
    def test_news_piece(self):
        art = dom.parse_article(_read("article-news.html"), NEWS_URL)
        self.assertTrue(art["title"].startswith("PlayStation 5: Comeback"))
        self.assertEqual(art["word_count"], 561)
        self.assertEqual(art["body"].count("\n\n") + 1, 9)
        self.assertTrue(art["body"].startswith("Es gibt ja Spiele"))
        self.assertIn("Gothic: Sie wollen euch einfach Stampfen sehen!",
                      art["body"])
        # Embed-consent, promo and Lesetipp chrome is filtered.
        self.assertNotIn("externer Inhalt", art["body"])
        self.assertNotIn("Datenschutzerklärung", art["body"])
        self.assertNotIn("bevorzugte Quelle", art["body"])
        self.assertNotIn("Lesetipp:", art["body"])
        self.assertEqual(art["author"], "Patrick Poti")
        self.assertEqual(art["kind"], "news")
        self.assertEqual(art["section"], "News")
        self.assertEqual(art["ratings"], [])
        self.assertEqual(art["pages"], [])
        self.assertFalse(art["teaser_only"])
        self.assertFalse(art["paywalled"])
        self.assertEqual(art["published"], "2026-12-14T06:31:26+00:00")

    def test_test_piece_first_page(self):
        art = dom.parse_article(_read("article-test.html"), TEST_URL)
        self.assertTrue(art["title"].startswith("Schrödinger’s Call im Test"))
        self.assertEqual(art["word_count"], 520)
        self.assertEqual(art["body"].count("\n\n") + 1, 8)
        self.assertNotIn("Newsletter", art["body"])
        self.assertEqual(art["author"], "Jonas Höger")
        self.assertEqual(art["kind"], "test")
        self.assertEqual(art["section"], "Tests")
        self.assertEqual(art["categories"],
                         ["Adventure", "PC-CDROM", "Switch"])
        # Paginated: /2, /3 (Fazit), /4 (Pro & Kontra).
        self.assertEqual(
            art["pages"], [TEST_URL + "/2", TEST_URL + "/3", TEST_URL + "/4"])

    def test_test_fazit_page_rating(self):
        # The score is an SVG in the Wertungsbox (6.5.svg).
        art = dom.parse_article(
            _read("article-test-fazit.html"), TEST_URL + "/3")
        self.assertEqual(
            art["ratings"],
            [{"platform": "Nintendo Switch", "score": 6.5}],
        )
        self.assertTrue(art["body"].startswith("Fazit"))
        self.assertIn("Wertung", art["body"])

    def test_no_body_no_marker_raises(self):
        with self.assertRaises(ValueError):
            dom.parse_article("<html><body>nothing here</body></html>")


if __name__ == "__main__":
    unittest.main()
