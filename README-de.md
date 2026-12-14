# 4players-mcp 🎮

mcp-name: io.github.mohammad-abbasi-sh/4players-mcp

Inoffizieller **schreibgeschützter** MCP-Server für **[4P.de](https://www.4p.de)** (früher 4Players) — das deutsche Videospiele-Magazin (Funke Digital; im Mai 2024 von 4Players zu 4P umbenannt; ca. 2,09 Mio. Besuche im Nov. 2026, SEMrush über die 4players.de-Seite) — über die offiziellen WordPress-RSS-Feeds (kein Schlüssel, kein Login) und die Artikelseiten, deren Volltext aus dem serverseitig gerenderten `<article class="article-body">`-Block kommt. Neueste Gaming-News, Tests und Specials, Beiträge nach Kategorie/Tag und Autor, Stichwortsuche, das Kategorieverzeichnis und der volle Artikeltext (paginierte Tests zusammengeführt, Wertung extrahiert). Kein Schlüssel, kein Login.

> Gebaut von Mohammad Abbasi als Teil der „Germany MCP factory". Nicht mit 4P.de verbunden.

## Für KI-Agenten

In die Konfiguration des MCP-Clients aufnehmen (stdio):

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

Oder lokal ausführen: `python -m fourplayers_mcp.server` (braucht `mcp<2`, `httpx`).

## Werkzeuge

| Werkzeug | Beschreibung |
|----------|--------------|
| `fourp_latest` | Neueste Beiträge von 4P.de (offizieller Haupt-RSS-Feed, 25 Einträge), neueste zuerst — `limit` 1..25, optionaler `kind`-Filter: `news`, `test` oder `specials`. Jeder Eintrag trägt Titel, Artikel-Link, Teaser, Art (aus dem Linkpfad), Kategorien (zuerst ressortartig — News/Tests/Specials/Kolumnen — dann Plattform-/Genre-/Spiel-/Firmen-Tags wie PlayStation5, PC-CDROM, Rollenspiel, GTA 6), Autor (dc:creator), Bild-URL (Enclosure), Kommentarzahl und Veröffentlichungszeit |
| `fourp_by_category` | Neueste Beiträge von 4P.de in einer Kategorie/einem Tag, gefiltert über Haupt- und News-Feed (Kategorie-/Tag-Feeds liefern auf 4p.de 404) — `category` (Ressort „Tests", Plattform „PlayStation5", Genre „Rollenspiel", Spiel „GTA 6", Firma „Rockstar Games"; Teilstring, Groß-/Kleinschreibung egal), `limit` 1..25 |
| `fourp_search` | Suche auf 4P.de per Stichwort über den offiziellen WordPress-Such-Feed (`/?s=<query>&feed=rss2`, 25 Einträge, lockere Relevanz, Feed-Reihenfolge bleibt) — `query` (z. B. „GTA 6"), `limit` 1..25 |
| `fourp_by_author` | Neueste Beiträge von 4P.de von einem Autor (das dc:creator-Feld der Feeds) über Haupt- und News-Feed (Autoren-Feeds liefern auf 4p.de 404) — `author` (z. B. „Sören Wetterau", Teilstring, Groß-/Kleinschreibung egal), `limit` 1..25 |
| `fourp_categories` | Die aktuellen Kategorien/Tags auf 4P.de mit Eintragszahlen, live aus Haupt- und News-Feed aggregiert (News, PlayStation5, PC-CDROM, Rollenspiel, GTA 6, …), häufigste zuerst |
| `fourp_get_article` | Text eines Artikels von 4P.de (der serverseitig gerenderte article-body-Block) — `url`: eine 4p.de-Artikel-URL (/news/<slug>/3442554, /test/<slug>/3443048, /specials/kolumne/<slug>/3442822). Lange Beiträge sind paginiert (/<id>/2, /3 Fazit, /4 Pro & Kontra): alle Seiten werden geholt und zusammengeführt. Die Wertung eines Tests kommt als `ratings` zurück ([{platform, score}] aus dem Wertungsbox-SVG). Liefert Titel, Veröffentlichungszeit, Autor, Art, Ressort, Kategorien, Bild-URL, Text und Wortzahl. Feed-URLs, Startseite und externe Links werden abgelehnt |
| `fourp_health` | Erreichbarkeitsprüfung (ok / blocked / error) — eine höfliche Anfrage |

Hinweise:
- Der Server liest die offiziellen **RSS-Feeds** — Haupt-Feed `https://www.4p.de/feed` (25 Einträge, Kanaltitel „- 4P.de", live geprüft 2026-12-14), News-Feed `https://www.4p.de/news/feed` (25 Einträge, nur News) und den WordPress-Such-Feed `https://www.4p.de/?s=<query>&feed=rss2` (25 Einträge, lockere Relevanz). `https://www.4players.de/rss/` leitet auf den Haupt-Feed weiter.
- **Kategorie-/Tag-/Autoren-Feeds liefern 404** auf 4p.de (live geprüft 2026-12-14) — sie werden nicht angeboten; `fourp_by_category` / `fourp_by_author` / `fourp_categories` filtern und aggregieren stattdessen Haupt- und News-Feed clientseitig.
- **Feed-Einträge sind reichhaltig:** mehrere `<category>`-Tags (zuerst ressortartig, dann Plattform/Genre/Spiel/Firma), ein `dc:creator`-Autor (bei allen 25 geprüften Haupt-Feed-Einträgen), ein Enclosure-Bild, ein Teaser und eine `slash:comments`-Zahl — aber kein `content:encoded`. Die Art kommt aus dem Linkpfad (/<kind>/<slug>/<numerische-id> — news 21, test 2, specials 2 im geprüften Haupt-Feed); Kolumnen liegen eine Ebene tiefer (/specials/kolumne/<slug>/<id>).
- **Artikeltext, ehrlich:** 4p.de-Seiten tragen einen **JSON-LD-@graph, dessen NewsArticle-Knoten** headline, datePublished, keywords, articleSection, wordCount und thumbnailUrl hat — **KEIN articleBody, KEIN isAccessibleForFree**. Sein Autor ist eine **@id-Referenz auf einen Person-Knoten** im selben Graph (zum Namen aufgelöst); der Teaser kommt aus der description des WebPage-Knotens. Der Text wird aus dem `<article class="article-body">`-Block gelesen (Überschriften, Absätze, Listeneinträge in Dokumentreihenfolge); Embed-Consent-Absätze, Newsletter-Anmeldung, die „bevorzugte Quelle"-Promo und „Lesetipp:"-Querverweise werden herausgefiltert. In einen Absatz eingefügte Bildnachweise bleiben im Text.
- **Tests sind paginiert und bewertet:** Ein geprüfter Test läuft über 4 Seiten (/<id>/2, /3 „Fazit", /4 „Pro & Kontra") — `fourp_get_article` folgt den page-links und führt sie zusammen (1.539 Wörter, JSON-LD-wordCount 1.520). Die Wertung ist ein SVG in der Wertungsbox (…/fd-wertung/…/6.5.svg, eine Box pro Plattform) und kommt als `ratings: [{platform: "Nintendo Switch", score: 6.5}]` zurück.
- **Keine Paywall gesehen:** kein `isAccessibleForFree`, keine Paywall-Marker auf den geprüften News-/Test-Seiten. Taucht je ein Marker auf einer textlosen Seite auf, liefert das Werkzeug `paywalled: true` nur mit dem Teaser — nie erfundener Text.
- **Namenshinweis:** Paket/Repo heißt `4players-mcp` (der langjährige Name des Magazins; frei auf PyPI und npm, beide 404; das offizielle MCP-Registry und Glama listen keinen 4P.de-Server; GitHub-Suche findet keinen 4P.de-MCP-Server — eine völlig freie Spur, geprüft 2026-12-14). Das Werkzeug-Präfix ist `fourp_`.
- Daten: die öffentlichen RSS-Feeds und Artikelseiten von 4P.de — kein Schlüssel, kein Login, schreibgeschützt.

## Entwicklung

```bash
python3 -m venv .venv && .venv/bin/pip install "mcp<2" httpx pytest
.venv/bin/pip install -e .
.venv/bin/python -m pytest tests/ -q
```

- `tests/test_domain.py` — offline, parst die echten aufgezeichneten Feeds (Haupt 25 Einträge, News 25, Suche 25) plus drei echte Artikelseiten (ein News-Beitrag, die erste Seite eines Tests, seine Fazit-/Wertungs-Seite)
- `tests/test_live.py` — vorsichtige Live-Anfragen an 4p.de

Tests: 37/37 grün (27 offline + 10 live, 2026-12-14).

## Lizenz

[PolyForm Noncommercial 1.0.0](https://polyformproject.org/licenses/noncommercial/1.0.0/) — frei für persönliche und nicht-kommerzielle Nutzung; kommerzielle Nutzung braucht eine separate Lizenz (siehe LICENSE).

---

Built by [Mohammad Abbasi](https://github.com/mohammad-abbasi-sh) — [Almanibama](https://almanibama.ir) · [mabbasi.ir](https://mabbasi.ir)
