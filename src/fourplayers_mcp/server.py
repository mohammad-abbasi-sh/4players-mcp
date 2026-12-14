"""MCP server: unofficial read-only access to 4P.de (formerly
4Players) — the German video-game magazine (Funke Digital,
rebranded from 4Players to 4P in May 2024) — via its official
WordPress RSS feeds (no key, no login) and article pages (full
text from the server-rendered article-body block)."""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone

from mcp.server.fastmcp import FastMCP

from . import domain as _dom
from . import http as _http

INSTRUCTIONS = """\
Unofficial read-only MCP server for 4P.de (formerly 4Players)
— the German video-game magazine (Funke Digital; rebranded
4Players -> 4P in May 2024; ~2.09M visits in Nov 2026,
SEMrush via the 4players.de page) — via its official
WordPress RSS feeds (no key, no login) and article pages.
The latest pieces (the main feed, 25 items, newest first,
optionally filtered by kind: news, test or specials),
pieces by category/tag (platform, genre, game, company —
PlayStation5, PC-CDROM, Rollenspiel, GTA 6 — filtered over
the main + news feeds, since category/tag/author feeds
404 on 4p.de), keyword search (the WordPress search feed,
25 items, loose relevance), pieces by author (the feeds'
dc:creator field), the category directory with counts
(aggregated from the main + news feeds), and full article
text (the server-rendered article-body block — headings,
paragraphs and list items, with embed-consent, newsletter
and promo chrome filtered out; headline, teaser, date,
section, keywords and the author — resolved from the
JSON-LD @graph Person node — come from the page's JSON-LD
NewsArticle, which carries no articleBody and no
isAccessibleForFree). Long pieces are paginated
(/<kind>/<slug>/<id>/2, /3 Fazit, /4 Pro & Kontra) and
fourp_get_article follows the pages; a test's score is
extracted from its Wertungsbox SVG as ratings. Feed items
carry categories (section-ish first, then platform/genre/
game/company tags), an author, an enclosure image and a
comment count. No paywall signal was seen on sampled
news/test pages. Built by Mohammad Abbasi \
(mohammad-abbasi-sh) — https://almanibama.ir · https://mabbasi.ir \
— Germany MCP factory.\
"""


_SOURCE = "4p.de"
_DISCLAIMER = "Unofficial read-only data from 4P.de's public RSS feeds and article pages; verify on the site before acting on it."


def _envelope() -> dict:
    return {
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "source": _SOURCE,
        "disclaimer": _DISCLAIMER,
    }


def _ok(payload: dict) -> str:
    return json.dumps({**_envelope(), **payload}, ensure_ascii=False)


def _err(e: Exception) -> str:
    return _ok({"error": str(e)})


mcp = FastMCP("4players-mcp", instructions=INSTRUCTIONS)


def _feed_items(url: str) -> dict:
    parsed = _dom.parse_rss(_http.fetch_feed(url))
    merged = _dom.dedupe_sort(parsed["items"])
    return {
        "feed_title": parsed["feed_title"],
        "total_results": len(merged),
        "items": merged,
    }


def _browse_items() -> list:
    """Main + news feed items, de-duplicated, newest first."""
    all_items: list = []
    for url in _dom.BROWSE_FEEDS:
        all_items.extend(_feed_items(url)["items"])
    return _dom.dedupe_sort(all_items)


def _page(items: list, limit: int) -> dict:
    return {
        "total_results": len(items),
        "count": min(limit, len(items)),
        "items": items[:limit],
    }


@mcp.tool()
def fourp_latest(limit: int = 10, kind: str = "") -> str:
    """Latest 4P.de pieces (the official main RSS feed, 25
    items), newest first. limit: 1..25 (default 10). kind:
    optional filter — "news", "test" (reviews) or "specials";
    empty means all kinds (the main feed is mostly news with
    a few tests/specials mixed in, so a kind filter can
    return fewer than limit). Every item carries a title, a
    per-article link for fourp_get_article, a teaser, the
    kind (from the link path), categories (section-ish first
    — News/Tests/Specials — then platform/genre/game/company
    tags like PlayStation5, Rollenspiel, GTA 6), the author
    (dc:creator), an image URL (enclosure), the comment
    count and publish time."""
    try:
        lim = _dom.validate_limit(limit)
        data = _feed_items(_dom.MAIN_FEED)
        items = data["items"]
        if (kind or "").strip():
            items = _dom.filter_by_kind(items, kind)
        out = {"feed_title": data["feed_title"], **_page(items, lim)}
        if (kind or "").strip():
            out["kind"] = _dom.validate_kind(kind)
    except (_http.FourPError, ValueError) as e:
        return _err(e)
    return _ok(out)


@mcp.tool()
def fourp_by_category(category: str, limit: int = 10) -> str:
    """Latest 4P.de pieces in one category/tag, filtered over
    the official main + news RSS feeds (category/tag feeds
    404 on 4p.de, so this is a client-side filter over the
    ~25+25 freshest items). category: free text matched as a
    case-insensitive substring of any item category — a
    section ("News", "Tests", "Specials"), a platform
    ("PlayStation5", "PC-CDROM", "XboxSeriesX", "Nintendo
    Switch 2"), a genre ("Rollenspiel", "Action-Adventure"),
    a game ("GTA 6", "Gothic") or a company ("Rockstar
    Games"). Use fourp_categories to see what is current.
    limit: 1..25 (default 10). Newest first, de-duplicated
    by link. Same item shape as fourp_latest."""
    try:
        if not (category or "").strip():
            return _ok({"error": "category must not be empty"})
        lim = _dom.validate_limit(limit)
        found = _dom.filter_by_category(_browse_items(), category.strip())
        out = {"category": category.strip(), **_page(found, lim)}
    except (_http.FourPError, ValueError) as e:
        return _err(e)
    return _ok(out)


@mcp.tool()
def fourp_search(query: str, limit: int = 10) -> str:
    """Search 4P.de by keyword via the official WordPress
    search feed (/?s=<query>&feed=rss2, 25 items). query:
    free text, e.g. "GTA 6" or "Gothic Remake". Relevance is
    loose (WordPress full-text search) — results keep the
    feed's order. limit: 1..25 (default 10). Same item shape
    as fourp_latest."""
    try:
        if not (query or "").strip():
            return _ok({"error": "query must not be empty"})
        lim = _dom.validate_limit(limit)
        parsed = _dom.parse_rss(
            _http.fetch_feed(_dom.search_feed_url(query.strip()))
        )
        found = _dom.dedupe_keep_order(parsed["items"])
        out = {
            "query": query.strip(),
            "feed_title": parsed["feed_title"],
            **_page(found, lim),
        }
    except (_http.FourPError, ValueError) as e:
        return _err(e)
    return _ok(out)


@mcp.tool()
def fourp_by_author(author: str, limit: int = 10) -> str:
    """Latest 4P.de pieces by one author (the feeds'
    dc:creator field), filtered over the official main +
    news RSS feeds (author feeds 404 on 4p.de). author: free
    text, e.g. "Sören Wetterau" or "Patrick Poti" (substring
    match, case-insensitive). limit: 1..25 (default 10).
    Newest first, de-duplicated by link. Same item shape as
    fourp_latest."""
    try:
        if not (author or "").strip():
            return _ok({"error": "author must not be empty"})
        lim = _dom.validate_limit(limit)
        found = _dom.filter_by_author(_browse_items(), author.strip())
        out = {"author": author.strip(), **_page(found, lim)}
    except (_http.FourPError, ValueError) as e:
        return _err(e)
    return _ok(out)


@mcp.tool()
def fourp_categories() -> str:
    """The categories/tags currently on 4P.de with item
    counts, aggregated live from the official main + news
    RSS feeds (section, platform, genre, game and company
    tags — News, PlayStation5, PC-CDROM, Rollenspiel, GTA 6,
    ...), most frequent first. Use a category name with
    fourp_by_category. (Category feeds 404 on 4p.de, so
    this directory is derived from the freshest ~50 items,
    not a full taxonomy.)"""
    try:
        cats = _dom.aggregate_categories(_browse_items())
    except (_http.FourPError, ValueError) as e:
        return _err(e)
    return _ok({
        "total_results": len(cats),
        "count": len(cats),
        "categories": cats,
    })


@mcp.tool()
def fourp_get_article(url: str) -> str:
    """Full text of one 4P.de article page (the
    server-rendered article-body block — headings,
    paragraphs and list items, with embed-consent,
    newsletter and promo chrome filtered out; headline,
    teaser, date, section, keywords and the author —
    resolved from the JSON-LD @graph Person node — come from
    the page's JSON-LD NewsArticle). url: a 4p.de article
    URL, e.g. from fourp_latest (/news/<slug>/3442554,
    /test/<slug>/3443048). Long pieces are paginated
    (/<id>/2, /3 Fazit, /4 Pro & Kontra): all pages are
    fetched and merged, so a test is never truncated. A
    test's score comes back as ratings ([{platform, score}]
    from the Wertungsbox SVG). Returns title, publish time,
    author, kind, section, categories, image URL, body text
    and its word count. 4p.de pages carry no JSON-LD
    articleBody and no isAccessibleForFree; no paywall was
    seen on sampled pieces. Feed URLs, the home page and
    off-site links are refused. Nothing is ever fabricated."""
    try:
        if not (url or "").strip():
            return _ok({"error": "url must not be empty"})
        url = url.strip()
        article = _dom.parse_article(_http.fetch_article(url), url)
        bodies = [article["body"]] if article["body"] else []
        ratings = list(article["ratings"])
        pages_fetched = 1
        for page_url in article["pages"]:
            time.sleep(0.5)  # polite between page fetches
            extra = _dom.parse_article(
                _http.fetch_article(page_url), page_url
            )
            pages_fetched += 1
            if extra["body"] and extra["body"] not in bodies:
                bodies.append(extra["body"])
            for rating in extra["ratings"]:
                if rating not in ratings:
                    ratings.append(rating)
        body = "\n\n".join(bodies)
        note = ""
        if article["paywalled"]:
            note = (
                "This article appears to be behind a 4P.de "
                "paywall: only the teaser is available, the "
                "full text is not."
                if not body
                else "This article appears to be behind a "
                "4P.de paywall: the body below is the "
                "published sample."
            )
        out = {
            "url": url,
            "title": article["title"],
            "author": article["author"],
            "published": article["published"],
            "kind": article["kind"],
            "section": article["section"],
            "categories": article["categories"],
            "image_url": article["image_url"],
            "ratings": ratings,
            "pages": pages_fetched,
            "teaser_only": article["teaser_only"],
            "paywalled": article["paywalled"],
            "word_count": len(body.split()),
            "body": body,
            "description": article["description"],
            "note": note,
        }
    except (_http.FourPError, ValueError) as e:
        return _err(e)
    return _ok(out)


@mcp.tool()
def fourp_health() -> str:
    """Check whether the 4P.de RSS feed is reachable right now.

    Returns status ok (HTTP 200), blocked (HTTP 403/429 — bot wall
    or rate limit) or error, plus the HTTP status and the probed
    URL. One polite request; it does not fetch any listings."""
    return _ok(_http.health_check())


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    sys.exit(main())
