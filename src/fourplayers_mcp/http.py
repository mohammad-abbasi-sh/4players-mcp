"""HTTP layer for fourplayers_mcp — plain httpx GETs against
4p.de.

Endpoints, all public, no key, no login:
- the official WordPress RSS feeds: https://www.4p.de/feed
  (main feed, 25 items), https://www.4p.de/news/feed
  (news feed, 25 items) and the search feed
  https://www.4p.de/?s=<query>&feed=rss2 (25 items).
  Category/tag/author feeds return HTTP 404 and are not
  fetched.
- article pages: https://www.4p.de/<kind>/<slug>/<numeric-id>
  (kind = news|test|specials|...), long pieces paginated as
  .../<id>/2, /3, /4 — the full text is read from the
  server-rendered <article class="article-body"> block (see
  domain.parse_article).

Only 4p.de is ever fetched. Feed items that link off-site
(none seen as of 2026-12-14) are never fetched: fetch_article
only accepts www.4p.de article URLs with a numeric id.
"""
from __future__ import annotations

import os
import ssl
import time
from urllib.parse import parse_qs, urlparse

import httpx

from . import domain as _dom

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
TIMEOUT = 25.0
ALLOWED_HOSTS = ("www.4p.de", "4p.de")
HEALTH_URL = "https://www.4p.de/feed"


class FourPError(RuntimeError):
    pass


def _verify():
    """TLS trust store: the OS bundle when present, else httpx/certifi.

    The OS bundle matters behind MITM egress proxies (their CA is in the
    system store, not in certifi) and is the right default on Linux
    anyway; on systems without it we fall back to certifi.
    """
    for path in (
        "/etc/ssl/certs/ca-certificates.crt",
        ssl.get_default_verify_paths().openssl_cafile,
    ):
        if path and os.path.exists(path):
            return ssl.create_default_context(cafile=path)
    return True


def _client(accept: str) -> httpx.Client:
    # NOTE: we read the proxy URL from the environment but never log it.
    # trust_env=False because httpx fails to parse bracketed IPv6 entries
    # (e.g. [::1]) that some environments put in no_proxy.
    proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
    return httpx.Client(
        headers={"User-Agent": UA, "Accept": accept},
        timeout=TIMEOUT,
        proxy=proxy or None,
        trust_env=False,
        verify=_verify(),
        follow_redirects=True,
    )


def _check_host(url: str) -> None:
    host = (urlparse(url).netloc or "").lower()
    if host not in ALLOWED_HOSTS:
        raise FourPError(
            f"only {', '.join(ALLOWED_HOSTS)} pages are fetched "
            f"(got {host or url!r})"
        )


def _get(url: str, accept: str) -> str:
    """GET with one retry on 429/5xx and on transient network errors."""
    _check_host(url)
    last_exc: Exception | None = None
    r: httpx.Response | None = None
    for attempt in range(2):
        try:
            with _client(accept) as c:
                r = c.get(url)
        except httpx.HTTPError as e:
            last_exc = e
            if attempt == 0:
                time.sleep(1.0)
                continue
            raise FourPError(f"network error fetching {url}: {e}") from e
        if r.status_code in (429, 500, 502, 503):
            if attempt == 0:
                time.sleep(1.0)
                continue
        break
    assert r is not None  # loop always assigns r or raises
    if r.status_code == 403:
        raise FourPError(
            f"4p.de returned HTTP 403 for {url} (bot wall) — try again later"
        )
    if r.status_code == 429:
        raise FourPError(
            "4p.de rate-limited the request (HTTP 429) — try again later"
        )
    if r.status_code != 200:
        raise FourPError(f"4p.de returned HTTP {r.status_code} for {url}")
    return r.text


def fetch_feed(url: str) -> str:
    """GET one of the official 4p.de RSS feeds; returns the raw
    XML text. Only /feed, /news/feed and the search feed
    (/?s=<query>&feed=rss2) are fetched — category/tag/author
    feeds 404 on 4p.de and are refused here too."""
    parsed = urlparse(url)
    host = (parsed.netloc or "").lower()
    path = parsed.path.rstrip("/") or "/"
    query = parse_qs(parsed.query)
    ok = host in ALLOWED_HOSTS and (
        path in ("/feed", "/news/feed")
        or (path == "/" and query.get("feed") == ["rss2"] and "s" in query)
    )
    if not ok:
        raise FourPError(
            f"only the 4p.de RSS feed URLs are fetched (got {url!r})"
        )
    return _get(url, "application/rss+xml, application/xml, text/xml, */*")


def fetch_article(url: str) -> str:
    """GET one 4p.de article page; returns the raw HTML.

    Article URLs look like /news/<slug>/3442554 or
    /test/<slug>/3443048 (long pieces paginate as
    .../<id>/2, /3, /4). Feed URLs, the home page and any
    other host are refused."""
    parsed = urlparse(url)
    if parsed.fragment:
        raise FourPError(
            f"URLs with a fragment are not articles (got {url!r})"
        )
    if _dom.article_parts(url) is None:
        raise FourPError(
            "only 4p.de article URLs (/<kind>/<slug>/<numeric-id>) "
            f"are fetched (got {url!r})"
        )
    return _get(url, "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8")


def health_check() -> dict:
    """One polite probe of the source feed.

    Returns {"status": "ok"|"blocked"|"error", "http_status": int|None,
    "url": ..., "detail": ...}. Used by the `fourp_health` tool
    and the daily smoke CI.
    """
    url = HEALTH_URL
    try:
        fetch_feed(url)
    except FourPError as e:
        msg = str(e)
        if "403" in msg:
            return {"status": "blocked", "http_status": 403, "url": url, "detail": msg}
        if "429" in msg:
            return {"status": "blocked", "http_status": 429, "url": url, "detail": msg}
        return {"status": "error", "http_status": None, "url": url, "detail": msg}
    return {"status": "ok", "http_status": 200, "url": url}
