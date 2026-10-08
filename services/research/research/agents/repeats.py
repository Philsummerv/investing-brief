"""Memory of already-reported items, so a ticker's digest doesn't repeat yesterday's story (Story 3.12).

The memory is the ticker's own earlier `ticker_digests` rows (no new table). The analyst is shown the past items in
its user turn (the first line of defence), and code is the backstop: it drops an item when every source URL was
cited in the window, or when it restates a past item's key numbers. Word overlap alone never drops an item: a new
analyst's downgrade or a confirmed deal reads much like yesterday's story. Switch: REPEAT_FILTER_ENABLED.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any
from urllib.parse import urlsplit

from research.agents.digest_utils import dumps
from research.db import Storage
from research.models import SECTION_KEYS, SectionItem, Sections, Source, TickerDigest

log = logging.getLogger(__name__)

# Tuned on the real TSLA digests of 2026-10-02..08 (tests/test_cost_lean.py): every rewording of the Q3 deliveries
# and credit-facility stories shares 2-5 key numbers (e.g. 486,532 delivered, 464,391 produced) with a word overlap
# of 0.28-0.47; unrelated Tesla items share none. QA's look-alike new stories (another bank's downgrade, a confirmed
# deal, an upgraded probe) share at most one key number, so they are kept.
KEY_NUMBER_MATCHES = 2
KEY_NUMBER_SIMILARITY = 0.2
# Only for choosing a new digest headline when the model's one described a dropped item (never for dropping).
HEADLINE_MATCH = 0.5

_STOPWORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "been",
        "by",
        "for",
        "from",
        "has",
        "have",
        "in",
        "into",
        "is",
        "it",
        "its",
        "of",
        "on",
        "or",
        "over",
        "says",
        "said",
        "than",
        "that",
        "the",
        "this",
        "to",
        "was",
        "were",
        "will",
        "with",
        "above",
        "about",
        "after",
        "ahead",
        "also",
        "more",
        "new",
        "reports",
        "reported",
        "report",
    ]
)
_TOKEN = re.compile(r"\$?\d[\d,]*(?:\.\d+)?%?|[a-z][a-z0-9&-]*")
# "October 21": the day of the month is part of a date, not a key number.
_MONTH_DAY = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2}\b(?!,\d)")


@dataclass(frozen=True)
class PastItem:
    """One item a reader was already shown for this ticker."""

    date: date
    headline: str
    summary: str
    urls: tuple[str, ...]


def normalize_url(url: str) -> str:
    """Comparable form: no scheme, `www.` or `m.` (mobile) host prefix, default port, fragment, trailing slash or
    `utm_*` tracking parameters; lower-case host; leading zeros dropped from number-only path parts (EDGAR writes the
    same CIK as 0001318605 and 1318605). Other query parameters stay (Finnhub's `?id=` is the story)."""
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").removeprefix("www.").removeprefix("m.")
    try:
        port = parts.port
    except ValueError:
        port = None
    if port not in (None, 80, 443):
        host += f":{port}"
    path = "/".join(p.lstrip("0") or "0" if p.isdigit() else p for p in parts.path.rstrip("/").split("/"))
    query = "&".join(q for q in parts.query.split("&") if q and not q.lower().startswith("utm_"))
    return f"{host}{path}" + (f"?{query}" if query else "")


def _stem(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _number(token: str) -> str | None:
    """Key-number form: first three significant digits, so "486,532" and "486,000" match. Years and small numbers
    (under 10) are ordinary words, not key numbers."""
    digits = token.strip("$%").replace(",", "")
    try:
        value = float(digits)
    except ValueError:
        return None
    if value < 10 or (value.is_integer() and 1900 <= value <= 2100 and "," not in token):
        return None
    return re.sub(r"\D", "", digits).lstrip("0")[:3] or None


def _features(text: str) -> tuple[frozenset[str], frozenset[str]]:
    """(words, key numbers) of a headline + summary."""
    words: set[str] = set()
    numbers: set[str] = set()
    text = text.lower().replace("'s ", " ").replace("’s ", " ")
    text = _MONTH_DAY.sub(lambda m: m.group(1), text)
    for token in _TOKEN.findall(text):
        if token[0].isdigit() or token[0] == "$":
            key = _number(token)
            if key is not None:
                numbers.add(key)
                words.add(f"#{key}")
            else:
                words.add(token.strip("$%").replace(",", ""))
        elif token not in _STOPWORDS:
            words.add(_stem(token))
    return frozenset(words), frozenset(numbers)


def similarity(a: str, b: str) -> tuple[float, int]:
    """(word Jaccard, shared key numbers) between two texts."""
    wa, na = _features(a)
    wb, nb = _features(b)
    union = wa | wb
    return (len(wa & wb) / len(union) if union else 0.0), len(na & nb)


def _text(headline: str, summary: str) -> str:
    return f"{headline}. {summary}"


def repeat_of(
    item: SectionItem, urls: Sequence[str], past: Sequence[PastItem], seen_urls: Collection[str]
) -> tuple[str, PastItem | None] | None:
    """Why `item` is a repeat (and of which past item), or None when it is new. An item with a key number the past
    item doesn't have (new results, a new amount) is a new development, never a near-duplicate."""
    if urls and all(normalize_url(u) in seen_urls for u in urls):
        mine = {normalize_url(u) for u in urls}
        cited = next((p for p in past if mine & {normalize_url(u) for u in p.urls}), None)
        return "every source was already cited", cited
    text = _text(item.headline, item.summary)
    numbers = _features(text)[1]
    for old in past:
        old_text = _text(old.headline, old.summary)
        if numbers - _features(old_text)[1]:
            continue
        score, shared = similarity(text, old_text)
        if shared >= KEY_NUMBER_MATCHES and score >= KEY_NUMBER_SIMILARITY:
            return f"near-duplicate (overlap {score:.2f}, {shared} key numbers)", old
    return None


def describes_any(headline: str, items: Sequence[SectionItem]) -> bool:
    """True when a digest headline is about one of `items`: the same headline, a shared key number, or a headline
    word overlap of at least HEADLINE_MATCH. Used to replace a model headline that described a dropped repeat."""
    numbers = _features(headline)[1]
    for item in items:
        if headline.strip().lower() == item.headline.strip().lower():
            return True
        if numbers & _features(_text(item.headline, item.summary))[1]:
            return True
        if similarity(headline, item.headline)[0] >= HEADLINE_MATCH:
            return True
    return False


def prune_sources(sections: Sections, sources: Sequence[Source]) -> tuple[Sections, list[Source]]:
    """Sources still cited by `sections`, renumbered from 0, and the sections with their `source_ids` remapped."""
    used = sorted({i for _key, item in sections.items() for i in item.source_ids})
    renumber = {old: new for new, old in enumerate(used)}
    by_id = {s.id: s for s in sources}
    kept = [by_id[old].model_copy(update={"id": renumber[old]}) for old in used if old in by_id]
    remapped = Sections(
        **{
            key: [
                item.model_copy(update={"source_ids": [renumber[i] for i in item.source_ids]})
                for item in getattr(sections, key)
            ]
            for key in SECTION_KEYS
        }
    )
    return remapped, kept


def past_items(digests: Iterable[tuple[date, TickerDigest]]) -> list[PastItem]:
    """Every item in earlier digests, newest first."""
    out: list[PastItem] = []
    for day, digest in sorted(digests, key=lambda pair: pair[0], reverse=True):
        by_id = {s.id: s.url for s in digest.sources}
        for _key, item in digest.sections.items():
            urls = tuple(by_id[i] for i in item.source_ids if i in by_id)
            out.append(PastItem(date=day, headline=item.headline, summary=item.summary, urls=urls))
    return out


def load_reported(
    storage: Storage, symbols: Sequence[str], run_date: date, lookback_days: int
) -> dict[str, list[PastItem]]:
    """Items reported for each symbol on the `lookback_days` calendar days before `run_date`."""
    if lookback_days <= 0 or not symbols:
        return {}
    history = storage.get_ticker_digest_history(symbols, run_date - timedelta(days=lookback_days), run_date)
    return {symbol: past_items(rows) for symbol, rows in history.items()}


def seen_urls(past: Iterable[PastItem]) -> frozenset[str]:
    return frozenset(normalize_url(u) for item in past for u in item.urls)


def drop_repeats(
    symbol: str, sections: Sections, sources: Sequence[Source], past: Sequence[PastItem]
) -> tuple[Sections, list[SectionItem]]:
    """(`sections` without items already reported in `past`, the dropped items). Each drop is logged."""
    if not past:
        return sections, []
    seen = seen_urls(past)
    by_id = {s.id: s.url for s in sources}
    kept: dict[str, list[SectionItem]] = {}
    dropped: list[SectionItem] = []
    for key in SECTION_KEYS:
        kept[key] = []
        for item in getattr(sections, key):
            why = repeat_of(item, [by_id[i] for i in item.source_ids if i in by_id], past, seen)
            if why is None:
                kept[key].append(item)
                continue
            reason, old = why
            log.info(
                "repeat filter %s: dropped %s item %r (%s%s)",
                symbol, key, item.headline, reason,
                f"; reported {old.date.isoformat()} as {old.headline!r}" if old else "",
            )  # fmt: skip
            dropped.append(item)
    return (Sections(**kept) if dropped else sections), dropped


def reported_prompt(past: Sequence[PastItem], lookback_days: int) -> str:
    """The analyst's user-turn block (never the cached system prompt)."""
    rows: list[dict[str, Any]] = [
        {
            "date": p.date.isoformat(),
            "headline": p.headline,
            "summary": p.summary,
            "source_urls": list(p.urls),
        }
        for p in past
    ]
    return (
        f"Already reported to readers in the last {lookback_days} days. Do not report these again unless there is "
        "a genuinely new development (new numbers, a new event, or official confirmation); if there is, say what "
        f"is new in the headline and summary:\n{dumps(rows)}"
    )
