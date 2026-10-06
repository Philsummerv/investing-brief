from datetime import datetime
from zoneinfo import ZoneInfo

from research.agents.claude_client import LLMError, LLMResult
from research.agents.macro import run_macro
from research.collect.http import CollectorError
from research.config import INDEX_PROXIES
from research.db import InMemoryStorage
from research.models import IndexMove, Quote
from tests.helpers import RUN_DATE, FakeLLM, make_settings

ET = ZoneInfo("America/New_York")


class IndexVendor:
    name = "fake"

    async def quote(self, symbol):
        return Quote(price=100.0, prev_close=100.0, change_pct=0.4, as_of="")


async def test_macro_past_cutoff_uses_index_fallback_without_model() -> None:
    storage = InMemoryStorage()
    llm = FakeLLM(lambda req, tag: (_ for _ in ()).throw(AssertionError("no macro call after cutoff")))
    digest = await run_macro(
        storage, llm, make_settings(), RUN_DATE, market=IndexVendor(),
        deadline=datetime(2026, 9, 16, 5, 45, tzinfo=ET), clock=lambda: datetime(2026, 9, 16, 5, 40, tzinfo=ET),
    )  # fmt: skip
    assert llm.calls == []
    assert len(digest.indices) == 4 and "+0.4%" in digest.summary
    assert storage.get_market_digest(RUN_DATE).model == "fallback"


async def test_macro_before_cutoff_calls_model() -> None:
    def handler(req, tag):
        if tag == "macro:research":
            return "HEADLINE: steady"
        return {
            "headline": "Steady",
            "summary": "Flat.",
            "indices": [],
            "calendar": [],
            "themes": [],
            "sources": [],
        }

    storage = InMemoryStorage()
    llm = FakeLLM(handler)
    digest = await run_macro(
        storage, llm, make_settings(), RUN_DATE, market=IndexVendor(),
        deadline=datetime(2026, 9, 16, 5, 45, tzinfo=ET), clock=lambda: datetime(2026, 9, 16, 5, 0, tzinfo=ET),
    )  # fmt: skip
    assert digest.headline == "Steady" and llm.tags() == ["macro:research", "macro:structure"]


class PartialVendor:
    """SPY +0.4%, QQQ -1.2%, DIA fails, IWM has no quote."""

    name = "fake"
    moves = {"SPY": 0.4, "QQQ": -1.2}

    async def quote(self, symbol):
        if symbol == "DIA":
            raise CollectorError("HTTP 429")
        if symbol not in self.moves:
            return None
        return Quote(price=100.0, prev_close=100.0, change_pct=self.moves[symbol], as_of="")


async def test_index_moves_are_code_owned_from_collected_quotes() -> None:
    """MACRO-001: an invented index move in the model output never reaches the stored digest."""
    reuters = "https://www.reuters.com/markets/us/futures-2026-09-16/"

    def handler(req, tag):
        if tag == "macro:research":
            return LLMResult(
                text="HEADLINE: futures steady. Source: " + reuters,
                stop_reason="end_turn",
                model="claude-opus-5",
                source_urls=[reuters],
            )
        assert "indices" not in req.output_schema.get("properties", {})  # the model is not asked for them
        assert '"change_pct": 0.4' in req.user and '"change_pct": -1.2' in req.user
        return {
            "headline": "Futures steady",
            "summary": "Futures were little changed.",
            "indices": [{"name": "S&P 500 futures", "change_pct": 9.9}],
            "calendar": [],
            "themes": [{"title": "Fed week", "detail": "The Fed meets.", "source_ids": [0]}],
            "sources": [{"id": 0, "title": "Futures", "url": reuters, "publisher": "Reuters"}],
        }

    storage = InMemoryStorage()
    digest = await run_macro(storage, FakeLLM(handler), make_settings(), RUN_DATE, market=PartialVendor())

    expected = [
        IndexMove(name=INDEX_PROXIES["SPY"], change_pct=0.4),
        IndexMove(name=INDEX_PROXIES["QQQ"], change_pct=-1.2),
    ]
    assert digest.indices == expected
    stored = storage.get_market_digest(RUN_DATE)
    assert stored.digest.indices == expected and stored.model == "claude-opus-5"
    assert all(m.change_pct != 9.9 for m in stored.digest.indices)
    assert [s.url for s in digest.sources] == [reuters]


async def test_macro_model_failure_falls_back_to_collected_indices() -> None:
    storage = InMemoryStorage()
    llm = FakeLLM(lambda req, tag: LLMError("refused"))
    digest = await run_macro(storage, llm, make_settings(), RUN_DATE, market=PartialVendor())
    assert [m.change_pct for m in digest.indices] == [0.4, -1.2]
    assert "+0.4%" in digest.summary and "-1.2%" in digest.summary
    assert storage.get_market_digest(RUN_DATE).model == "fallback"


def test_finalize_drops_importance_from_macro_items() -> None:
    """QA NIT: an economy-level rating must not anchor the per-company importance the analysts assign."""
    from research.agents.macro import finalize_market_digest
    from research.models import MarketDigest, SharedItem, Source

    url = "https://apnews.com/article/fed-holds-rates"
    digest = MarketDigest(
        headline="h", summary="s", indices=[], calendar=[], themes=[],
        sources=[Source(id=0, title="Fed", url=url, publisher="AP")],
        macro_items=[SharedItem(headline="Fed holds", summary="s", category="macro", source_ids=[0], importance=4)],
    )  # fmt: skip
    out = finalize_market_digest(digest, {url}, make_settings(), RUN_DATE)
    assert [i.importance for i in out.macro_items] == [None]
