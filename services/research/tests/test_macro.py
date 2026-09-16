from datetime import datetime
from zoneinfo import ZoneInfo

from research.agents.macro import run_macro
from research.db import InMemoryStorage
from research.models import Quote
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
