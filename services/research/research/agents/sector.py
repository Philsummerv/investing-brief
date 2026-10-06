"""Shared sector and industry items, gathered once per SEC SIC industry per day (PRD FR16, Story 3.9).

Runs inside the analyze stage, before the ticker analysts. Two calls per industry, like the macro agent: a
web-search research pass, then a structured pass. An industry's items reach a holding only when its analyst
attaches them with a stated link (docs/CONTRACTS.md#four-sections "Shared items"). Usage is recorded under
stage `sector`. Past the daily budget the whole step is skipped, and analysts use only what they find (D4).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Iterable
from datetime import UTC, date, datetime, timedelta

from pydantic import BaseModel, ValidationError

from research.agents.claude_client import LLMClient, LLMError, LLMRequest, output_schema, web_search_tool
from research.agents.digest_utils import clean_event_date, clean_sources, remap_ids
from research.config import Settings
from research.db import Storage
from research.models import Industry, RawTickerData, SectorDigest, SharedItem, Source
from research.ops.budget import BudgetGate
from research.policy import ADVICE_POLICY_FORMAT_ONLY, EVENT_DATE_RULES, IMPORTANCE_RUBRIC

log = logging.getLogger(__name__)

FALLBACK_MODEL = "fallback"
MAX_SECTOR_ITEMS = 4

RESEARCH_SYSTEM = f"""\
You are the industry editor for investingbrief.ai, an educational morning news service for US retail \
investors. Each request names one industry by its SEC SIC code and description, and a date.

Find industry-wide developments since the previous trading session that matter to companies in this \
industry as a group: regulation or policy aimed at the industry, supply-chain news, scientific or technical \
discoveries, industry data releases, and large deals that reshape the industry. Skip news about a single \
company unless it clearly affects the whole industry. Skip anything older than the previous session.

If nothing new and industry-wide happened, say so plainly. An empty answer is a good answer.

Use web search, preferring primary sources and established newswires. Keep facts and interpretation \
separate, never state a forecast as fact, never say how any stock will move, and never recommend any action.

Output plain-text notes: for each development, the facts, the date the source says it happened or was \
announced (or "date not stated"; never guess), and the exact source URL(s).

Content policy:
{ADVICE_POLICY_FORMAT_ONLY}
"""

STRUCTURE_SYSTEM = f"""\
You convert industry research notes into investingbrief.ai's sector item JSON. The response format is \
enforced by a schema; fill it faithfully.

Rules:
- Use only facts in the notes. Do not add claims. Return an empty `items` list when the notes found \
nothing new and industry-wide.
- At most {MAX_SECTOR_ITEMS} items. `headline`: one neutral line. `summary`: 1-2 factual sentences, summarized \
in your own words, never copied. `category`: "sector". `published_at`: null (code fills it).
- `importance`: an integer 1-5 for how significant the development is to the industry as a whole, never a \
price direction or a call to act. Rubric (read "the company" as "the industry"):
{IMPORTANCE_RUBRIC}
- `event_date`: when the source says the development happened or was announced, from the notes only, or null. \
{EVENT_DATE_RULES}
- Every item cites at least one source by id. `sources`: every cited URL, numbered from 0. Only URLs that \
appear in the notes. Never invent a URL.
- Never predict a stock's move; no recommendations, price targets, or predictions stated as fact.
"""


class SectorNarrative(BaseModel):
    items: list[SharedItem]
    sources: list[Source]


def industries(raws: Iterable[RawTickerData]) -> dict[str, Industry]:
    """Unique SIC industries among the collected securities. Mutual funds are never analyzed (D9)."""
    out: dict[str, Industry] = {}
    for raw in raws:
        if raw.type != "mutual_fund" and raw.industry is not None and raw.industry.sic_code:
            out.setdefault(raw.industry.sic_code, raw.industry)
    return dict(sorted(out.items()))


def _rating(value: int | None) -> int | None:
    """An integer 1-5, or None (an invalid rating never wakes anything)."""
    return value if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 5 else None


def finalize_sector_digest(
    industry: Industry, narrative: SectorNarrative, known_urls: set[str], settings: Settings, run_date: date
) -> SectorDigest:
    sources, remap = clean_sources(
        narrative.sources, known_urls=known_urls, allowed_domains=settings.source_domains
    )
    items = [
        item.model_copy(
            # No collected data to date web-search results, so the model's date is dropped (QA L4).
            update={
                "category": "sector",
                "source_ids": ids,
                "importance": _rating(item.importance),
                "published_at": None,
                "event_date": clean_event_date(item.event_date, run_date),  # Story 4.13
            }
        )
        for item in narrative.items
        if (ids := remap_ids(item.source_ids, remap))
    ][:MAX_SECTOR_ITEMS]
    used = sorted({i for item in items for i in item.source_ids})
    renumber = {old: new for new, old in enumerate(used)}
    return SectorDigest(
        sic_code=industry.sic_code,
        sic_description=industry.sic_description,
        items=[
            item.model_copy(update={"source_ids": [renumber[i] for i in item.source_ids]}) for item in items
        ],
        sources=[sources[old].model_copy(update={"id": renumber[old]}) for old in used],
    )


async def research_industry(
    industry: Industry, run_date: date, llm: LLMClient, settings: Settings
) -> tuple[SectorDigest, str]:
    """Returns the digest and its model tag. Any failure gives an empty digest tagged `fallback`."""
    label = f"SIC {industry.sic_code} ({industry.sic_description or 'no description'})"
    try:
        research = await llm.complete(
            LLMRequest(
                model=settings.model_ticker_analyst,
                system=RESEARCH_SYSTEM,
                user=f"Date: {run_date.isoformat()} ({run_date.strftime('%A')})\nIndustry: {label}",
                max_tokens=settings.max_tokens_research,
                effort=settings.effort_research,
                tools=[web_search_tool(settings.sector_web_search_max_uses, settings.search_domains)],
            ),
            tag=f"sector:{industry.sic_code}:research",
        )
        structured = await llm.complete(
            LLMRequest(
                model=settings.model_ticker_analyst,
                system=STRUCTURE_SYSTEM,
                user=(
                    f"Date: {run_date.isoformat()}\nIndustry: {label}\n\n"
                    f"<research_notes>\n{research.text}\n</research_notes>\n\n"
                    "<urls_seen_during_research>\n"
                    + "\n".join(research.source_urls)
                    + "\n</urls_seen_during_research>"
                ),
                max_tokens=settings.max_tokens_structure,
                effort=settings.effort_structure,
                output_schema=output_schema(SectorNarrative),
            ),
            tag=f"sector:{industry.sic_code}:structure",
        )
        narrative = structured.parse(SectorNarrative)
    except (LLMError, ValidationError) as exc:
        log.error("sector %s failed; no shared sector items for it today: %s", label, exc)
        return SectorDigest(
            sic_code=industry.sic_code, sic_description=industry.sic_description
        ), FALLBACK_MODEL
    digest = finalize_sector_digest(industry, narrative, set(research.source_urls), settings, run_date)
    return digest, structured.model


async def run_sector(
    storage: Storage,
    llm: LLMClient,
    settings: Settings,
    run_date: date,
    raws: Iterable[RawTickerData],
    *,
    force: bool = False,
    budget: BudgetGate | None = None,
    deadline: datetime | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    dispatch_margin_minutes: float | None = None,
    concurrency: int | None = None,
) -> dict[str, SectorDigest]:
    """Shared sector digests by SIC code for `run_date`. Stored ones are reused unless `force`. Never raises for
    an LLM failure; past the budget or the dispatch cutoff it makes no new calls."""
    wanted = industries(raws)
    stored = storage.get_sector_digests(run_date)
    out = {
        sic: sd.digest
        for sic, sd in stored.items()
        if sic in wanted and not force and sd.model and sd.model != FALLBACK_MODEL
    }
    todo = [ind for sic, ind in wanted.items() if sic not in out]
    if not todo:
        return out
    if budget is not None and await budget.check() == "over":
        log.warning("sector: daily LLM budget reached; skipping %d industries", len(todo))
        return out
    margin = (
        settings.batch_fallback_margin_minutes if dispatch_margin_minutes is None else dispatch_margin_minutes
    )
    cutoff = deadline - timedelta(minutes=margin) if deadline else None
    if cutoff is not None and clock() >= cutoff:
        log.warning("sector: past dispatch cutoff %s; skipping %d industries", cutoff, len(todo))
        return out

    sem = asyncio.Semaphore(concurrency or settings.analyst_concurrency)

    async def one(industry: Industry) -> None:
        async with sem:
            if deadline is None:
                digest, model = await research_industry(industry, run_date, llm, settings)
            else:
                try:
                    digest, model = await asyncio.wait_for(
                        research_industry(industry, run_date, llm, settings),
                        timeout=max(0.0, (deadline - clock()).total_seconds()),
                    )
                except TimeoutError:
                    # Empty for today; a rerun retries it (fallback digests are never reused).
                    log.warning("sector SIC %s canceled at deadline %s", industry.sic_code, deadline)
                    digest = SectorDigest(
                        sic_code=industry.sic_code, sic_description=industry.sic_description
                    )
                    model = FALLBACK_MODEL
        storage.upsert_sector_digest(run_date, digest, model=model)
        out[industry.sic_code] = digest

    await asyncio.gather(*(one(ind) for ind in todo))
    log.info("sector: %d industries, %d with items", len(out), sum(1 for d in out.values() if d.items))
    return out
