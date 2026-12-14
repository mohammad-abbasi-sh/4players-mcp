# 4players-mcp 🎮

mcp-name: io.github.mohammad-abbasi-sh/4players-mcp

Unofficial **read-only** MCP server for **[4P.de](https://www.4p.de)** (formerly 4Players) — the German video-game magazine (Funke Digital; rebranded from 4Players to 4P in May 2024; ~2.09M visits in Nov 2026, SEMrush via the 4players.de page) — via its official WordPress RSS feeds (no key, no login) and article pages, whose full text comes from the server-rendered `<article class="article-body">` block. Latest gaming news, tests/reviews and specials, pieces by category/tag and author, keyword search, the category directory, and full article text (paginated tests merged, score extracted). No key, no login.

> Built by Mohammad Abbasi as part of the "Germany MCP factory". Not affiliated with 4P.de.

## For AI agents

Add to your MCP client config (stdio):

```json
{
  "mcpServers": {
    "4players": {
      "command": "uvx",
      "args": ["4players-mcp==0.1.0"]
    }
  }
}
```

Or run locally: `python -m fourplayers_mcp.server` (needs `mcp<2`, `httpx`).

## Tools

| Tool | Description |
|------|-------------|
| `fourp_latest` | Latest 4P.de pieces (the official main RSS feed, 25 items), newest first — `limit` 1..25, optional `kind` filter: `news`, `test` (reviews) or `specials`. Every item carries a title, a per-article link, a teaser, the kind (from the link path), categories (section-ish first — News/Tests/Specials/Kolumnen — then platform/genre/game/company tags like PlayStation5, PC-CDROM, Rollenspiel, GTA 6), the author (dc:creator), an image URL (enclosure), the comment count and publish time |
| `fourp_by_category` | Latest 4P.de pieces in one category/tag, filtered over the main + news feeds (category/tag feeds 404 on 4p.de) — `category` (section "Tests", platform "PlayStation5", genre "Rollenspiel", game "GTA 6", company "Rockstar Games"; substring match, case-insensitive), `limit` 1..25 |
| `fourp_search` | Search 4P.de by keyword via the official WordPress search feed (`/?s=<query>&feed=rss2`, 25 items, loose relevance, feed order kept) — `query` (e.g. "GTA 6"), `limit` 1..25 |
| `fourp_by_author` | Latest 4P.de pieces by one author (the feeds' dc:creator field) over the main + news feeds (author feeds 404 on 4p.de) — `author` (e.g. "Sören Wetterau", substring match, case-insensitive), `limit` 1..25 |
| `fourp_categories` | The categories/tags currently on 4P.de with item counts, aggregated live from the main + news feeds (News, PlayStation5, PC-CDROM, Rollenspiel, GTA 6, …), most frequent first |
| `fourp_get_article` | Full text of one 4P.de article page (the server-rendered article-body block) — `url`: a 4p.de article URL (/news/<slug>/3442554, /test/<slug>/3443048, /specials/kolumne/<slug>/3442822). Long pieces are paginated (/<id>/2, /3 Fazit, /4 Pro & Kontra): all pages are fetched and merged. A test's score comes back as `ratings` ([{platform, score}] from the Wertungsbox SVG). Returns title, publish time, author, kind, section, categories, image URL, body text and word count. Feed URLs, the home page and off-site links are refused |
| `fourp_health` | Reachability probe (ok / blocked / error) — one polite request |

Example output (`fourp_latest`, `limit` 1):

```json
{"feed_title": "- 4P.de", "total_results": 25, "count": 1,
 "items": [
  {"title": "PlayStation 5: Comeback eines großen Open-World-Rollenspiel mit starker Chart-Platzierung – doch die Fans sind gefrustet",
   "link": "https://www.4p.de/news/playstation-5-open-world-rollenspiel-chart-thq-nordic-gfk-entertainment-fans/3442554",
   "description": "Jetzt ist er zurück, grad war er schon nochmal da, geschickt gemacht, dank Neuveröffentlichungen. Wahnsinn, was beim Namenlosen Helden geht!",
   "published": "2026-12-14T06:31:26+00:00",
   "kind": "news",
   "categories": ["News", "Action", "Gothic", "Info", "Piranha Bytes", "PlayStation5", "Rollenspiel"],
   "author": "Patrick Poti",
   "image_url": "https://www.4p.de/wp-content/uploads/sites/13/2026/10/gothic-3-screenshot-banner.jpg?w=1200&h=900&crop=1",
   "comments": 0, "id": "3442554"},
  ...]}
```

Notes:
- The server reads the official **RSS feeds** — main feed `https://www.4p.de/feed` (25 items, channel title "- 4P.de", verified live 2026-12-14), news feed `https://www.4p.de/news/feed` (25 items, all news) and the WordPress search feed `https://www.4p.de/?s=<query>&feed=rss2` (25 items, loose relevance). `https://www.4players.de/rss/` redirects to the main feed.
- **Category/tag/author feeds 404** on 4p.de (verified live 2026-12-14) — they are not exposed; `fourp_by_category` / `fourp_by_author` / `fourp_categories` filter and aggregate the main + news feeds client-side instead.
- **Feed items are rich:** multiple `<category>` tags (section-ish first, then platform/genre/game/company), a `dc:creator` author (on all 25 sampled main-feed items), an enclosure image, a teaser and a `slash:comments` count — but no `content:encoded`. The kind comes from the link path (/<kind>/<slug>/<numeric-id> — news 21, test 2, specials 2 in the sampled main feed); columns nest one level deeper (/specials/kolumne/<slug>/<id>).
- **Article text, honestly:** 4p.de pages carry a **JSON-LD @graph whose NewsArticle node** has headline, datePublished, keywords, articleSection, wordCount and thumbnailUrl — **NO articleBody, NO isAccessibleForFree**. Its author is an **@id reference to a Person node** in the same graph (resolved to the name); the teaser comes from the WebPage node's description. The body is read from the `<article class="article-body">` block (headings, paragraphs, list items in document order); embed-consent paragraphs, newsletter signup, the "bevorzugte Quelle" promo and "Lesetipp:" cross-links are filtered out. Image credits merged into a paragraph stay in the text.
- **Tests are paginated and scored:** a sampled review runs 4 pages (/<id>/2, /3 "Fazit", /4 "Pro & Kontra") — `fourp_get_article` follows the page-links and merges them (1,539 words, JSON-LD wordCount 1,520). The score is an SVG in the Wertungsbox (…/fd-wertung/…/6.5.svg, one box per platform) and comes back as `ratings: [{platform: "Nintendo Switch", score: 6.5}]`.
- **No paywall seen:** no `isAccessibleForFree`, no paywall markers on the sampled news/test pages. If a marker ever appears on a body-less page, the tool returns `paywalled: true` with the teaser only — never fabricated text.
- **Name note:** the package/repo is `4players-mcp` (the magazine's long-standing name; free on PyPI and npm, both 404; the official MCP registry and Glama list no 4P.de server; GitHub search finds no 4P.de MCP server — a totally free lane, checked 2026-12-14). The tool prefix is `fourp_`.
- Data: 4P.de's public RSS feeds and article pages — no key, no login, read-only.

## Development

```bash
python3 -m venv .venv && .venv/bin/pip install "mcp<2" httpx pytest
.venv/bin/pip install -e .
.venv/bin/python -m pytest tests/ -q
```

- `tests/test_domain.py` — offline, parses the real captured feeds (main 25 items, news 25, search 25) plus three real article pages (a news piece, a test's first page, its Fazit/Wertung page)
- `tests/test_live.py` — cautious live requests against 4p.de

Tests: 37/37 green (27 offline + 10 live, 2026-12-14).

## License

[PolyForm Noncommercial 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0/) — free for personal and non-commercial use; commercial use needs a separate license (see LICENSE).

---

Built by [Mohammad Abbasi](https://github.com/mohammad-abbasi-sh) — [Almanibama](https://almanibama.ir) · [mabbasi.ir](https://mabbasi.ir)
