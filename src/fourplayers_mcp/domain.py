"""Domain logic: shape 4P.de's official WordPress RSS feeds and
article pages into compact dicts (stdlib only).

Data source: the official 4P.de (formerly 4Players, Funke
Digital) RSS feeds (no key, no login) — main feed
https://www.4p.de/feed (25 items, newest first, channel title
"- 4P.de"), news feed https://www.4p.de/news/feed (25 items,
channel title "Gaming-News: Aktuelle Spiele-Nachrichten für
Gamer - 4P.de") and the WordPress search feed
https://www.4p.de/?s=<query>&feed=rss2 (25 items, loose
relevance) — plus article pages, whose full text comes from
the server-rendered <article class="article-body"> block
(verified live 2026-12-14).

Honest limitations (verified live 2026-12-14):
- Category/tag/author feeds return HTTP 404 — they are NOT
  exposed. Category and author browsing filters the main +
  news feeds client-side instead.
- Feed items carry multiple <category> tags: the first is
  section-ish (News/Tests/Specials/Kolumnen), the rest are
  platform/genre/game/company tags (PlayStation5, PC-CDROM,
  Rollenspiel, GTA 6, ...). They also carry an author
  (dc:creator, on all 25 sampled main-feed items), an
  enclosure image, a teaser description and a slash:comments
  count. There is no content:encoded.
- The article kind comes from the link path
  (/<kind>/<slug>/<numeric-id> — news, test, specials seen
  in the sampled feeds).
- Article pages carry a JSON-LD @graph whose NewsArticle node
  has headline, datePublished, keywords, articleSection,
  wordCount and thumbnailUrl — NO articleBody and NO
  isAccessibleForFree. Its author is an @id reference to a
  Person node in the same graph; the name is resolved from
  that node. The body is read from the article-body block
  (h2/h3 headings, paragraphs and list items in document
  order), dropping the embed-consent paragraphs, the
  newsletter signup paragraphs, the "bevorzugte Quelle"
  promo and "Lesetipp:" cross-links. Image credits merged
  into a paragraph ("... Credit: ...") stay in the text.
- Long pieces (tests/reviews especially) are paginated:
  /<kind>/<slug>/<id>/2, /3 (Fazit), /4 (Pro & Kontra) —
  the page-links block lists them; fourp_get_article follows
  them (see page_links) so a test is never truncated.
- A test's score is an SVG image in the Wertungsbox
  (.../fd-wertung/.../6.5.svg, one box per platform) — it is
  extracted as ratings=[{platform, score}].
- No paywall signal was seen on the sampled news/test pages
  (no isAccessibleForFree, no paywall markers); paywalled is
  reported false unless a marker appears, and a marker page
  with no body returns the teaser only — never fabricated
  text.
"""
from __future__ import annotations

import html
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus, urlparse

BASE = "https://www.4p.de"
MAIN_FEED = f"{BASE}/feed"
NEWS_FEED = f"{BASE}/news/feed"
# Feeds merged by fourp_by_category / fourp_by_author /
# fourp_categories: main + news (the news feed is all-news,
# the main feed mixes news/test/specials).
BROWSE_FEEDS = (MAIN_FEED, NEWS_FEED)
# Kinds fourp_latest can filter by (link-path first segment).
KINDS = ("news", "test", "specials")
MAX_PAGES = 8


def validate_limit(limit: int) -> int:
    """Clamp/validate the page size (feeds carry 25 items)."""
    if not 1 <= limit <= 25:
        raise ValueError(f"limit out of range: {limit} (expected 1..25)")
    return limit


def validate_kind(kind: str) -> str:
    """Article kind, case-insensitively: news, test or specials
    (the kinds seen in the sampled feeds, 2026-12-14)."""
    key = (kind or "").strip().casefold()
    if key not in KINDS:
        raise ValueError(
            f"unknown kind: {kind!r} (expected one of {', '.join(KINDS)})"
        )
    return key


def search_feed_url(query: str) -> str:
    """The WordPress search feed URL for a free-text query."""
    q = (query or "").strip()
    if not q:
        raise ValueError("query must not be empty")
    return f"{BASE}/?s={quote_plus(q)}&feed=rss2"


_TAG_RE = re.compile(r"<[^>]+>")


def _strip_tags(raw: str) -> str:
    text = _TAG_RE.sub("", raw)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _rfc822(date_text: str) -> str | None:
    if not date_text:
        return None
    try:
        dt = parsedate_to_datetime(date_text.strip())
        if dt is None:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError):
        return None


def _iso_datetime(date_text: str) -> str | None:
    """An ISO datetime such as '2026-12-14T06:31:26Z' (the
    JSON-LD datePublished form on 4p.de) -> UTC ISO string."""
    if not date_text:
        return None
    try:
        dt = datetime.fromisoformat(date_text.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def canonical_link(link: str) -> str:
    """Strip tracking query params from a feed link."""
    parsed = urlparse(link)
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}"


_SEGMENT_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def article_parts(url: str) -> tuple[str, str, str] | None:
    """(kind, slug, numeric id) of a 4p.de article URL
    (/<kind>/<slug>/<id>, optionally /<page>), else None.
    Some kinds nest one level deeper — columns live at
    /specials/kolumne/<slug>/<id> (seen in the main feed,
    2026-12-14) — so the slug is the segment before the id
    and the kind is always the first segment."""
    segments = [s for s in urlparse(url).path.split("/") if s]
    if len(segments) >= 4 and segments[-1].isdigit() \
            and segments[-2].isdigit():
        segments = segments[:-1]  # drop the /<page> suffix
    if len(segments) < 3 or not segments[-1].isdigit():
        return None
    if not all(_SEGMENT_RE.match(s) for s in segments[:-1]):
        return None
    return segments[0], segments[-2], segments[-1]


def _kind_from_link(link: str) -> str:
    parts = article_parts(link)
    return parts[0] if parts else ""


def compact_item(item: ET.Element) -> dict | None:
    """One RSS <item>: title, canonical link, teaser (the plain-
    text description), publish time, kind (from the link
    path), categories (all <category> tags, section-ish first),
    author (dc:creator, "" when absent), image_url (enclosure,
    "" when absent), comment count (slash:comments, None when
    absent) and the numeric article id.

    Returns None for off-site links and non-article links
    (none seen in the sampled feeds as of 2026-12-14 — all
    sampled links are www.4p.de article URLs — but the guard
    stays)."""
    link = ""
    for child in item:
        if _local(child.tag) == "link" and (child.text or "").strip():
            link = canonical_link(child.text.strip())
            break
    if not link.startswith("https://www.4p.de/"):
        return None
    parts = article_parts(link)
    if parts is None:
        return None
    title = ""
    description = ""
    published = None
    author = ""
    image_url = ""
    categories: list[str] = []
    comments = None
    for child in item:
        name = _local(child.tag)
        if name == "title":
            title = html.unescape((child.text or "").strip())
        elif name == "description":
            description = _strip_tags(child.text or "")
        elif name == "pubDate":
            published = _rfc822(child.text or "")
        elif name == "creator":
            author = html.unescape((child.text or "").strip())
        elif name == "category":
            cat = html.unescape((child.text or "").strip())
            if cat and cat not in categories:
                categories.append(cat)
        elif name == "enclosure":
            image_url = (child.get("url") or "").strip()
        elif name == "comments" and (child.text or "").strip().isdigit():
            # slash:comments carries the count; the plain RSS
            # <comments> element carries a #respond URL instead.
            comments = int(child.text.strip())
    if not title:
        title = description
    return {
        "title": title,
        "link": link,
        "description": description,
        "published": published,
        "kind": parts[0],
        "categories": categories,
        "author": author,
        "image_url": image_url,
        "comments": comments,
        "id": parts[2],
    }


def parse_rss(xml_text: str) -> dict:
    """Parse a 4p.de RSS feed into {feed_title, count, items}.
    Raises ValueError on malformed XML or a non-RSS document."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as e:
        raise ValueError(f"invalid RSS XML: {e}") from e
    if _local(root.tag) != "rss":
        raise ValueError("unexpected feed shape: no <rss> element")
    channel = root.find("channel")
    if channel is None:
        raise ValueError("unexpected feed shape: no <channel> element")
    title_elem = channel.find("title")
    feed_title = (
        html.unescape((title_elem.text or "").strip())
        if title_elem is not None
        else ""
    )
    items = []
    for item in channel.findall("item"):
        compacted = compact_item(item)
        if compacted is not None:
            items.append(compacted)
    return {
        "feed_title": feed_title,
        "count": len(items),
        "items": items,
    }


_H1_RE = re.compile(r"<h1[^>]*>(.*?)</h1>", re.S | re.I)
_BODY_OPEN_RE = re.compile(
    r'<article[^>]*class="[^"]*article-body[^"]*"[^>]*>', re.S | re.I
)
_META_DESC_RE = re.compile(
    r'<meta[^>]*name="description"[^>]*content="([^"]*)"',
    re.S | re.I,
)
_META_DESC_RE2 = re.compile(
    r'<meta[^>]*content="([^"]*)"[^>]*name="description"',
    re.S | re.I,
)
_LD_JSON_RE = re.compile(
    r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>',
    re.S | re.I,
)
# Chrome paragraphs inside the article-body block (verified
# live 2026-12-14): embed-consent text, newsletter signup,
# the "bevorzugte Quelle" promo and Lesetipp cross-links.
_CHROME_PREFIXES = (
    "An dieser Stelle befindet sich ein externer Inhalt",
    "Ich bin damit einverstanden, dass mir dieser externe Inhalt",
    "Mehr dazu in unserer Datenschutzerklärung",
    "Ihr wollt mehr News, Tests und Guides von 4P.de?",
    "Erhaltet jede Woche die heißesten Gaming-News",
    "Mit meiner Anmeldung zum Newsletter",
    "Lesetipp:",
)
# Paywall markers (defensive — none seen on the sampled
# news/test pages, and the JSON-LD carries no
# isAccessibleForFree at all).
_PAYWALL_MARKERS = ('"isAccessibleForFree":false', "paywall", "Paywall")


def _body_block(html_text: str) -> str:
    """The <article class="article-body"> block, found by
    depth-counting <article> tags. Returns "" when absent."""
    m = _BODY_OPEN_RE.search(html_text)
    if not m:
        return ""
    start = m.start()
    depth = 0
    for mm in re.finditer(r"</?article\b", html_text[start:]):
        if mm.group(0) == "<article":
            depth += 1
        else:
            depth -= 1
            if depth == 0:
                return html_text[start:start + mm.end()]
    return html_text[start:]


def _ssr_body(html_text: str) -> str:
    """Body text from the article-body block: h2/h3 headings,
    paragraphs and list items in document order (the list
    items carry a test's Pro & Kontra page), chrome paragraphs
    dropped (see _CHROME_PREFIXES), duplicates removed.
    Raises ValueError when no usable text is found."""
    block = _body_block(html_text)
    if not block:
        raise ValueError(
            "no article text found on this page "
            "(no <article class=\"article-body\"> block)"
        )
    paras: list[str] = []
    seen: set[str] = set()
    for m in re.finditer(
        r"<(h2|h3|p|li)[^>]*>(.*?)</\1>", block, re.S | re.I
    ):
        text = _strip_tags(m.group(2))
        if not text:
            continue
        if any(text.startswith(p) for p in _CHROME_PREFIXES):
            continue
        if text in seen:
            continue
        seen.add(text)
        paras.append(text)
    body = "\n\n".join(paras).strip()
    if not body:
        raise ValueError(
            "no article text found on this page (the article-body "
            "block is empty after filtering)"
        )
    return body


def _meta_description(html_text: str) -> str:
    for rx in (_META_DESC_RE, _META_DESC_RE2):
        m = rx.search(html_text)
        if m:
            return html.unescape(m.group(1)).strip()
    return ""


def _json_ld_news(html_text: str) -> dict:
    """The NewsArticle data from the page's JSON-LD @graph.

    The author is an @id reference to a Person node in the
    same graph — resolved to that node's name. The teaser
    comes from the WebPage node's description. Returns {}
    when no usable NewsArticle node is found."""
    for m in _LD_JSON_RE.finditer(html_text):
        try:
            data = json.loads(m.group(1))
        except (ValueError, TypeError):
            continue
        if isinstance(data, dict):
            nodes = data.get("@graph") or [data]
        elif isinstance(data, list):
            nodes = data
        else:
            continue
        by_id = {}
        news = None
        webpage_desc = ""
        for node in nodes:
            if not isinstance(node, dict):
                continue
            if node.get("@id"):
                by_id[node["@id"]] = node
            if node.get("@type") in ("NewsArticle", "Article", "Review"):
                news = node
            elif node.get("@type") == "WebPage":
                webpage_desc = str(node.get("description") or "").strip()
        if news is None:
            continue
        author = news.get("author")
        name = ""
        entries = author if isinstance(author, list) else [author]
        for entry in entries:
            if isinstance(entry, str) and entry.strip():
                name = entry.strip()
                break
            if isinstance(entry, dict):
                if entry.get("name"):
                    name = str(entry["name"]).strip()
                    break
                ref = by_id.get(entry.get("@id") or "")
                if ref and ref.get("name"):
                    name = str(ref["name"]).strip()
                    break
        section = news.get("articleSection")
        if isinstance(section, list):
            section = str(section[0]) if section else ""
        keywords = news.get("keywords")
        if isinstance(keywords, str):
            keywords = [k.strip() for k in keywords.split(",") if k.strip()]
        elif isinstance(keywords, list):
            keywords = [str(k).strip() for k in keywords if str(k).strip()]
        else:
            keywords = []
        return {
            "headline": html.unescape(
                str(news.get("headline") or "").strip()
            ),
            "description": html.unescape(webpage_desc),
            "datePublished": str(news.get("datePublished") or "").strip(),
            "author": name,
            "section": str(section or "").strip(),
            "keywords": keywords,
            "thumbnailUrl": str(news.get("thumbnailUrl") or "").strip(),
            "isAccessibleForFree": news.get("isAccessibleForFree"),
        }
    return {}


_RATING_BOX_RE = re.compile(
    r'class="fd-wertungsbox".*?class="value">([^<]+)</div>'
    r'.*?fd-wertung[^"]*/(\d+(?:\.\d+)?)\.svg',
    re.S | re.I,
)


def extract_ratings(html_text: str) -> list:
    """A test's score(s) from the Wertungsbox: one box per
    platform, the score as an SVG filename (6.5.svg -> 6.5).
    Returns [{platform, score}], [] on non-test pages."""
    ratings = []
    for m in _RATING_BOX_RE.finditer(html_text):
        platform = html.unescape(m.group(1)).strip()
        try:
            score = float(m.group(2))
        except ValueError:
            continue
        entry = {"platform": platform, "score": score}
        if entry not in ratings:
            ratings.append(entry)
    return ratings


_PAGE_LINK_RE = re.compile(
    r'href="(https://www\.4p\.de/[^"]+)"[^>]*'
    r'class="[^"]*post-page-numbers[^"]*"'
    r'|class="[^"]*post-page-numbers[^"]*"[^>]*'
    r'href="(https://www\.4p\.de/[^"]+)"',
    re.I,
)


def page_links(html_text: str, url: str) -> list:
    """Continuation-page URLs of a paginated article
    (/<kind>/<slug>/<id>/2, /3, ... from the page-links
    block), sorted by page number, page 1 excluded, capped
    at MAX_PAGES pages in total."""
    base = article_parts(url)
    if base is None:
        return []
    found: dict[int, str] = {}
    for m in _PAGE_LINK_RE.finditer(html_text):
        href = m.group(1) or m.group(2) or ""
        parts = article_parts(href)
        segments = [s for s in urlparse(href).path.split("/") if s]
        if parts is None or parts != base:
            continue
        if len(segments) < 2 or not segments[-1].isdigit() \
                or not segments[-2].isdigit():
            continue
        page = int(segments[-1])
        if page >= 2:
            found[page] = canonical_link(href)
    return [found[p] for p in sorted(found)][:MAX_PAGES - 1]


def parse_article(html_text: str, url: str = "") -> dict:
    """Extract one page of a 4p.de article.

    The body comes from the article-body block (headings,
    paragraphs, list items; embed-consent / newsletter /
    promo / Lesetipp chrome filtered out); headline, teaser,
    date, author (resolved from the JSON-LD @graph Person
    node), section and keywords come from the JSON-LD
    NewsArticle, falling back to the <h1> and the meta
    description. Returns {title, description, body, author,
    published, kind, section, categories, image_url, ratings,
    word_count, teaser_only, paywalled, pages} where pages
    lists continuation-page URLs (the caller fetches and
    merges them). Raises ValueError when no usable text is
    found and the page shows no paywall signal; a marker page
    with no body returns paywalled=true with the teaser only,
    never fabricated text."""
    ld = _json_ld_news(html_text)
    free = ld.get("isAccessibleForFree")
    parts = article_parts(url)
    kind = parts[0] if parts else ""
    h1 = _H1_RE.search(html_text)
    title = ld.get("headline") or (_strip_tags(h1.group(1)) if h1 else "")
    if not title:
        title_match = re.search(
            r"<title[^>]*>(.*?)</title>", html_text, re.S | re.I
        )
        if title_match:
            title = _strip_tags(title_match.group(1))
            title = re.sub(r"\s*[-|]\s*4P\.de.*$", "", title)
    published = _iso_datetime(ld.get("datePublished") or "")
    description = ld.get("description") or _meta_description(html_text)
    common = {
        "title": title,
        "description": description,
        "author": ld.get("author") or "",
        "published": published,
        "kind": kind,
        "section": ld.get("section") or "",
        "categories": ld.get("keywords") or [],
        "image_url": ld.get("thumbnailUrl") or "",
        "ratings": extract_ratings(html_text),
        "pages": page_links(html_text, url),
    }
    try:
        body = _ssr_body(html_text)
    except ValueError:
        if free is False or any(mk in html_text for mk in _PAYWALL_MARKERS):
            return {
                **common,
                "body": "",
                "word_count": 0,
                "teaser_only": True,
                "paywalled": True,
            }
        raise
    if not description:
        common["description"] = body.split("\n\n", 1)[0]
    paywalled = free is False
    return {
        **common,
        "body": body,
        "word_count": len(body.split()),
        "teaser_only": paywalled,
        "paywalled": paywalled,
    }


def filter_by_kind(items: list, kind: str) -> list:
    key = validate_kind(kind)
    return [it for it in items if it.get("kind") == key]


def filter_by_category(items: list, category: str) -> list:
    """Case-insensitive substring match over an item's
    categories (section, platform, genre, game, company —
    e.g. "PlayStation", "Rollenspiel", "GTA 6", "Tests")."""
    q = (category or "").strip().casefold()
    if not q:
        raise ValueError("category must not be empty")
    return [
        it for it in items
        if any(q in cat.casefold() for cat in it.get("categories") or [])
    ]


def filter_by_author(items: list, author: str) -> list:
    """Case-insensitive substring match over the dc:creator
    author field."""
    q = (author or "").strip().casefold()
    if not q:
        raise ValueError("author must not be empty")
    return [
        it for it in items
        if q in (it.get("author") or "").casefold()
    ]


def search_items(items: list, query: str) -> list:
    """Case-insensitive substring match over title + teaser +
    kind + categories + author (offline helper; the live
    fourp_search uses the WordPress search feed)."""
    q = (query or "").strip().casefold()
    if not q:
        raise ValueError("query must not be empty")
    return [
        it for it in items
        if q in (it.get("title") or "").casefold()
        or q in (it.get("description") or "").casefold()
        or q in (it.get("kind") or "").casefold()
        or q in (it.get("author") or "").casefold()
        or any(q in c.casefold() for c in it.get("categories") or [])
    ]


def aggregate_categories(items: list) -> list:
    """[{category, count}] over the given items, most frequent
    first (ties alphabetical)."""
    counts: dict[str, int] = {}
    for it in items:
        for cat in it.get("categories") or []:
            counts[cat] = counts.get(cat, 0) + 1
    return [
        {"category": cat, "count": n}
        for cat, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]


def dedupe_sort(items: list) -> list:
    """De-duplicate by canonical link, newest first (empty
    publish time sorts last)."""
    seen: dict[str, dict] = {}
    order: list[dict] = []
    for it in items:
        if it["link"] not in seen:
            seen[it["link"]] = it
            order.append(it)
    order.sort(key=lambda it: it.get("published") or "", reverse=True)
    return order


def dedupe_keep_order(items: list) -> list:
    """De-duplicate by canonical link, keeping feed order
    (the search feed's relevance order)."""
    seen: set[str] = set()
    out: list[dict] = []
    for it in items:
        if it["link"] not in seen:
            seen.add(it["link"])
            out.append(it)
    return out
