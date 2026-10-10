"""Story 11.1: connect-the-dots themes, built by code (docs/CONTRACTS.md#themes).

A theme candidate is a story (one article or filing link) cited by items on 2 or more of the reader's holdings in
today's brief: the same shared sector item (FR16) attached to several stocks, or the same article on different holdings.
Market-wide stories (macro-only items, the day's shared macro items) and stories touching every holding of a reader with
4 or more are skipped: they would read as a statement about the whole portfolio (QA THM-005). Code finds and ranks the
candidates and writes each line from one fixed template; no model writes, picks, or re-words a theme. The words come
from the shared research (the shared item's headline, or the digest item's), never from the per-reader composer, so
everyone holding the same stocks sees the same line (the publisher exclusion: impersonal, PRD E11 compliance check).
"""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from research.agents.repeats import normalize_url
from research.agents.ticker_analyst import SharedContext
from research.models import SECTION_KEYS, BriefHolding, BriefSectionItem, BriefTheme
from research.policy import theme_problems

log = logging.getLogger(__name__)

MAX_THEMES = 2
THEME_MAX_CHARS = 160
# Symbols named in the line; the rest become "and N more" (`symbols` always lists them all).
MAX_NAMED_SYMBOLS = 4
# QA THM-004 (decided 2026-10-09): a soft, impersonal form that names the story and never says "your holdings".
THEME_TEMPLATE = "Today's story “{headline}” mentions {symbols}"
# A theme never covers every holding of a reader with at least this many (it would read as a portfolio-wide statement).
ALL_HOLDINGS_MIN = 4

# A path part that looks like one article: it has a digit or a hyphen ("2026", "apple-shares-rise").
_STORY_PART = re.compile(r"[\d-]")
# Pages about a company or a section, never one story, even with a query (EDGAR's company browse page).
_HUB_PATHS = ("/cgi-bin/browse-edgar",)
# QA THM-010: hub pages with hyphenated (or plain) section names. A path made only of these is a page of many stories.
_HUB_PARTS = frozenset(
    {"world-markets", "stock-market", "market-news", "latest-news", "stock-market-news", "market-activity",
     "markets", "news", "business", "finance", "economy", "technology", "tech", "world", "us", "investing"}
)  # fmt: skip
# A path with one of these parts is a hub, topic, live-blog, quote or tag page, never one story.
_HUB_MARKERS = frozenset(
    {"hub", "topic", "topics", "live", "quote", "quotes", "tag", "tags", "author", "category"}
)


def url_key(url: str) -> str | None:
    """How two citations are matched (CONTRACTS §themes): `repeats.normalize_url` (no scheme, `www.`/`m.`, `utm_*`,
    fragment or trailing slash; the rest of the query stays, since Finnhub's `?id=` names the story), with AMP copies
    (`amp.` host, `amp` path part) folded into the article. None, so it never links items, for a bare site, a section
    page (no query and no path part with a digit or hyphen outside _HUB_PARTS, e.g. /markets, /world/news or
    /stock-market-news), a hub, topic, live, quote or tag page (_HUB_MARKERS), and EDGAR company pages."""
    key = normalize_url(url).removeprefix("amp.")  # normalize_url lower-cases the host only
    host, _, rest = key.partition("/")
    path, _, query = rest.partition("?")
    parts = [p for p in path.split("/") if p and p != "amp"]
    path = "/" + "/".join(parts)
    if not host or not parts or path.startswith(_HUB_PATHS) or _HUB_MARKERS & {p.lower() for p in parts}:
        return None
    if not query and not any(_STORY_PART.search(p) and p.lower() not in _HUB_PARTS for p in parts):
        return None
    return host + path + (f"?{query}" if query else "")


@dataclass
class _Candidate:
    keys: set[str] = field(default_factory=set)
    urls: list[str] = field(default_factory=list)
    refs: list[str] = field(default_factory=list)
    items: list[BriefSectionItem] = field(default_factory=list)
    symbols: set[str] = field(default_factory=set)
    sections: set[str] = field(default_factory=set)

    @property
    def importance(self) -> int:
        return max((i.importance or 0 for i in self.items), default=0)


def _shared_headlines(shared: SharedContext | None) -> dict[str, tuple[int, str]]:
    """url key -> (importance, headline) of the shared sector or macro item citing it; the higher rated item wins."""
    out: dict[str, tuple[int, str]] = {}
    if shared is None:
        return out
    items = shared.macro_items + [i for sic in sorted(shared.sector_items) for i in shared.sector_items[sic]]
    for item in items:
        rated = (item.get("importance") or 0, item.get("headline") or "")
        for url in item.get("source_urls", []):
            key = url_key(url)
            if key and rated[1].strip() and (key not in out or rated[0] > out[key][0]):
                out[key] = rated
    return out


def _macro_keys(shared: SharedContext | None) -> set[str]:
    """The day's shared macro and policy items are market-wide: the same for every stock (THM-005)."""
    if shared is None:
        return set()
    return {k for item in shared.macro_items for u in item.get("source_urls", []) if (k := url_key(u))}


def _candidates(holdings: Sequence[BriefHolding]) -> list[_Candidate]:
    """One candidate per cited story with items on 2+ holdings; stories tying the same holdings through the same items
    (one shared item with several sources) are merged into one."""
    by_key: dict[str, list[tuple[str, str, BriefSectionItem, str]]] = {}
    for h in holdings:
        if h.coverage not in ("full", "limited"):
            continue
        for key in SECTION_KEYS:
            for n, item in enumerate(h.sections.get(key, [])):
                for url in dict.fromkeys(item.source_urls):
                    if (k := url_key(url)) is not None:
                        by_key.setdefault(k, []).append((h.symbol, f"{h.symbol}.{key}.{n}", item, url))
    merged: dict[tuple[str, ...], _Candidate] = {}
    for k in sorted(by_key):
        hits = by_key[k]
        symbols = {s for s, _, _, _ in hits}
        if len(symbols) < 2:
            continue
        refs = sorted(dict.fromkeys(ref for _, ref, _, _ in hits))
        c = merged.setdefault(tuple(refs), _Candidate())
        c.keys.add(k)
        if hits[0][3] not in c.urls:
            c.urls.append(hits[0][3])
        if not c.refs:
            c.refs = refs
            seen: set[str] = set()
            for _, ref, item, _ in hits:
                if ref not in seen:
                    seen.add(ref)
                    c.items.append(item)
        c.symbols |= symbols
        c.sections |= {ref.split(".")[1] for ref in refs}
    return list(merged.values())


def _headline(c: _Candidate, shared: dict[str, tuple[int, str]]) -> str:
    rated = [shared[k] for k in sorted(c.keys) if k in shared]
    if rated:
        return max(rated, key=lambda r: r[0])[1]
    # No shared item: the highest rated item's digest headline (refs are in symbol order, so ties are stable).
    best = max(range(len(c.items)), key=lambda i: (c.items[i].importance or 0, -i))
    return c.items[best].headline


def _fit(headline: str, fixed_len: int) -> str:
    headline = " ".join(headline.split()).rstrip(" .")
    room = THEME_MAX_CHARS - fixed_len
    if len(headline) <= room:
        return headline
    cut = headline[: room - 3].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + "..."


def symbol_list(symbols: Sequence[str]) -> str:
    """ "AAPL and NVDA", "AAPL, NVDA and TSM", "A, B, C, D and 2 more"."""
    named = list(symbols[:MAX_NAMED_SYMBOLS])
    if len(symbols) > len(named):
        return ", ".join(named) + f" and {len(symbols) - len(named)} more"
    return ", ".join(named[:-1]) + " and " + named[-1] if len(named) > 1 else "".join(named)


def theme_text(symbols: Sequence[str], headline: str) -> str:
    listed = symbol_list(symbols)
    fixed = len(THEME_TEMPLATE.format(headline="", symbols=listed))
    return THEME_TEMPLATE.format(headline=_fit(headline, fixed), symbols=listed)


def build_themes(holdings: Sequence[BriefHolding], shared: SharedContext | None = None) -> list[BriefTheme]:
    """At most MAX_THEMES lines for this brief's holdings (Story 11.1 AC1-AC2). Ranked by the number of holdings
    touched, then the highest importance among the items (FR43), then the source; never by weights or goals. A line the
    policy check rejects is dropped and the next candidate is tried. No candidate, no theme: nothing is invented.

    Skipped (THM-005): stories whose items are all in Macro & policy or that cite one of the day's shared macro items
    (market-wide), and stories touching every holding when the reader has ALL_HOLDINGS_MIN or more."""
    shared_headlines = _shared_headlines(shared)
    macro = _macro_keys(shared)
    held = {h.symbol for h in holdings}
    ranked = [
        c
        for c in _candidates(holdings)
        if c.sections != {"macro"}
        and not c.keys & macro
        and not (len(held) >= ALL_HOLDINGS_MIN and c.symbols >= held)
    ]
    ranked.sort(key=lambda c: (-len(c.symbols), -c.importance, min(c.keys)))
    themes: list[BriefTheme] = []
    used_refs: set[str] = set()
    for c in ranked:
        if len(themes) == MAX_THEMES:
            break
        if used_refs & set(c.refs):
            continue  # the same item already carries a theme
        symbols = sorted(c.symbols)
        headline = _headline(c, shared_headlines)
        if not headline.strip():
            continue
        text = theme_text(symbols, headline)
        if problems := theme_problems(text):
            log.warning("themes: skipped a line for %s: %s", ",".join(symbols), [p.excerpt for p in problems])
            continue
        themes.append(BriefTheme(text=text, symbols=symbols, refs=c.refs, source_urls=c.urls))
        used_refs |= set(c.refs)
    return themes
