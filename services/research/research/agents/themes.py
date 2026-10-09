"""Story 11.1: connect-the-dots themes, built by code (docs/CONTRACTS.md#themes).

A theme candidate is a source cited by items on 2 or more of the reader's holdings in today's brief: the same shared
sector or macro item (FR16) attached to several stocks, or the same article on different holdings. Code finds and ranks
the candidates and writes each line from one fixed template; no model writes, picks, or re-words a theme. The words come
from the shared research (the shared item's headline, or the digest item's), never from the per-reader composer, so
everyone holding the same stocks sees the same line (the publisher exclusion: impersonal, PRD E11 compliance check).
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from research.agents.ticker_analyst import SharedContext
from research.models import SECTION_KEYS, BriefHolding, BriefSectionItem, BriefTheme
from research.policy import theme_problems

log = logging.getLogger(__name__)

MAX_THEMES = 2
THEME_MAX_CHARS = 160
# Symbols named in the line; the rest become "and N more" (`symbols` always lists them all).
MAX_NAMED_SYMBOLS = 4
THEME_TEMPLATE = "{count} of your holdings ({symbols}) are linked to the same story today: {headline}"


def url_key(url: str) -> str | None:
    """How two citations are matched: scheme, host case, a leading www., the query, the fragment, and a trailing slash
    don't count. A bare site address (no path) never links items: it says nothing about one story."""
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower().removeprefix("www.")
    path = parts.path.rstrip("/")
    if not host or not path:
        return None
    return f"{host}{path}"


@dataclass
class _Candidate:
    keys: set[str] = field(default_factory=set)
    urls: list[str] = field(default_factory=list)
    refs: list[str] = field(default_factory=list)
    items: list[BriefSectionItem] = field(default_factory=list)
    symbols: set[str] = field(default_factory=set)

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


def _candidates(holdings: Sequence[BriefHolding]) -> list[_Candidate]:
    """One candidate per cited source with items on 2+ holdings; sources tying the same holdings through the same items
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
    return list(merged.values())


def _headline(c: _Candidate, shared: dict[str, tuple[int, str]]) -> str:
    rated = [shared[k] for k in sorted(c.keys) if k in shared]
    if rated:
        return max(rated, key=lambda r: r[0])[1]
    # No shared item: the highest rated item's digest headline (refs are in symbol order, so ties are stable).
    best = max(range(len(c.items)), key=lambda i: (c.items[i].importance or 0, -i))
    return c.items[best].headline


def _fit(headline: str, prefix_len: int) -> str:
    headline = " ".join(headline.split()).rstrip(" .")
    room = THEME_MAX_CHARS - prefix_len
    if len(headline) <= room:
        return headline
    cut = headline[: room - 3].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + "..."


def theme_text(symbols: Sequence[str], headline: str) -> str:
    named = list(symbols[:MAX_NAMED_SYMBOLS])
    listed = ", ".join(named) + (
        f" and {len(symbols) - len(named)} more" if len(symbols) > len(named) else ""
    )
    prefix = THEME_TEMPLATE.format(count=len(symbols), symbols=listed, headline="")
    return prefix + _fit(headline, len(prefix))


def build_themes(holdings: Sequence[BriefHolding], shared: SharedContext | None = None) -> list[BriefTheme]:
    """At most MAX_THEMES lines for this brief's holdings (Story 11.1 AC1-AC2). Ranked by the number of holdings
    touched, then the highest importance among the items (FR43), then the source; never by weights or goals. A line the
    policy check rejects is dropped and the next candidate is tried. No candidate, no theme: nothing is invented."""
    shared_headlines = _shared_headlines(shared)
    ranked = sorted(_candidates(holdings), key=lambda c: (-len(c.symbols), -c.importance, min(c.keys)))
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
