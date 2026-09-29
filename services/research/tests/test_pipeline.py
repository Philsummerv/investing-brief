"""End-to-end dry run over fixtures/demo.json with mocked HTTP and a fake Claude client."""

import json
import re
from pathlib import Path

import httpx
import pytest
import respx

from research.agents import composer, macro, reviewer, ticker_analyst
from research.db import InMemoryStorage
from research.policy import DISCLAIMER_LONG, SMS_FOOTER
from research.run import parse_args, run_pipeline
from tests.helpers import REUTERS_URL, RUN_DATE, FakeLLM, load_fixture, make_settings

DEMO = Path(__file__).resolve().parents[1] / "fixtures" / "demo.json"
DEMO_USER = "11111111-1111-4111-8111-111111111111"
QUOTES = {"AAPL": 231.5, "MSFT": 510.0, "VTI": 320.0, "JNJ": 176.0, "O": 58.0}


def finnhub_quote(request: httpx.Request) -> httpx.Response:
    symbol = request.url.params["symbol"]
    price = QUOTES.get(symbol, 500.0)
    return httpx.Response(200, json={"c": price, "pc": price, "dp": 0.1, "t": 1789502400})


def finnhub_news(request: httpx.Request) -> httpx.Response:
    if request.url.params["symbol"] == "AAPL":
        return httpx.Response(200, json=load_fixture("finnhub_news_aapl.json"))
    return httpx.Response(200, json=[])


def sec_submissions(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith("CIK0000320193.json"):
        return httpx.Response(200, json=load_fixture("edgar_submissions_aapl.json"))
    return httpx.Response(200, json={"cik": "1", "filings": {"recent": {"accessionNumber": []}}})


def llm_handler(req, tag):
    if req.system == ticker_analyst.RESEARCH_SYSTEM:
        return "DEVELOPMENTS: buyback expanded. " + REUTERS_URL
    if req.system == ticker_analyst.STRUCTURE_SYSTEM:
        symbol = re.search(r"Symbol: (\w+)", req.user).group(1)
        return {
            "symbol": symbol,
            "headline": "Apple expands buyback",
            "materiality": 3,
            "price_context": "",
            "developments": [
                {"title": "Buyback", "what_happened": "Board authorized more.", "why_it_matters": "Capital return.",
                 "category": "news", "source_ids": [0]}
            ],
            "upcoming": [],
            "sources": [{"id": 0, "title": "Apple shares rise", "url": REUTERS_URL, "publisher": "Reuters"}],
        }  # fmt: skip
    if req.system == macro.RESEARCH_SYSTEM:
        return "HEADLINE: Stocks steady."
    if req.system == macro.STRUCTURE_SYSTEM:
        return {"headline": "Stocks steady", "summary": "Index funds were little changed.", "indices": [],
                "calendar": [{"time": "08:30 ET", "event": "Retail sales (Aug)"}], "themes": [], "sources": []}  # fmt: skip
    if req.system in (composer.COMPOSER_SYSTEM_FORMAT_ONLY, composer.COMPOSER_SYSTEM_GOAL_AWARE):
        assert '"symbol": "AAPL"' in req.user
        goal_aware = req.system == composer.COMPOSER_SYSTEM_GOAL_AWARE
        assert ("Retirement" in req.user) is goal_aware
        assert ("weight_pct" in req.user) is goal_aware
        return {
            "title": "ignored",
            "intro": "Apple, one of your larger positions, expanded its buyback.",
            "market": {"summary": "Index funds were little changed.", "source_urls": []},
            "items": [{"symbol": "AAPL", "headline": "Apple expands buyback", "body": "The board authorized more repurchases.",
                       "relevance_to_goals": "Relates to your income and growth goals.", "materiality": 3,
                       "source_urls": [REUTERS_URL]}],
            "quiet_holdings": [], "upcoming": [],
            "learning_note": {"term": "Share buyback", "explanation": "When a company purchases its own shares."},
            "sms_text": "Apple expanded its buyback; the rest of your holdings were quiet.",
        }  # fmt: skip
    if req.system in (reviewer.REVIEWER_SYSTEM_FORMAT_ONLY, reviewer.REVIEWER_SYSTEM_GOAL_AWARE):
        return {"passed": True, "violations": [], "summary": "OK"}
    raise AssertionError(f"unexpected request {tag}")


@pytest.mark.parametrize("mode", ["format_only", "goal_aware"])
@pytest.mark.respx(assert_all_called=False)
async def test_demo_dry_run_writes_outputs(respx_mock: respx.MockRouter, tmp_path: Path, mode: str) -> None:
    respx_mock.get(host="finnhub.io", path="/api/v1/quote").mock(side_effect=finnhub_quote)
    respx_mock.get(host="finnhub.io", path="/api/v1/company-news").mock(side_effect=finnhub_news)
    respx_mock.get(host="finnhub.io", path="/api/v1/calendar/earnings").mock(
        return_value=httpx.Response(200, json={"earningsCalendar": []})
    )
    respx_mock.get(host="finnhub.io", path="/api/v1/stock/dividend").mock(
        return_value=httpx.Response(200, json=[])
    )
    respx_mock.get("https://www.sec.gov/files/company_tickers.json").mock(
        return_value=httpx.Response(200, json=load_fixture("edgar_company_tickers.json"))
    )
    respx_mock.get(host="data.sec.gov").mock(side_effect=sec_submissions)

    args = parse_args(
        [
            "--stage",
            "all",
            "--date",
            "2026-09-16",
            "--fixtures",
            str(DEMO),
            "--dry-run",
            "--no-batch",
            "--out",
            str(tmp_path),
        ]
    )
    storage = InMemoryStorage.from_fixture(DEMO)
    llm = FakeLLM(llm_handler)
    async with httpx.AsyncClient() as http:
        code = await run_pipeline(args, make_settings(personalization_mode=mode), storage, llm, http=http)

    assert code == 0
    assert llm.batches == []  # --no-batch
    analyst_tags = [t for t in llm.tags() if t.startswith("analyst:")]
    assert analyst_tags == ["analyst:AAPL:research", "analyst:AAPL:structure"]  # quiet tickers skip the model

    folder = tmp_path / DEMO_USER
    html = (folder / "brief.html").read_text(encoding="utf-8")
    sms = (folder / "sms.txt").read_text(encoding="utf-8")
    digests = json.loads((folder / "digests.json").read_text(encoding="utf-8"))
    text = (folder / "brief.txt").read_text(encoding="utf-8")
    assert DISCLAIMER_LONG in html and "/unsubscribe?token=" in html and "/api/unsubscribe" not in html
    assert "Apple expands buyback" in text
    assert ("Why it may matter to you" in text) is (mode == "goal_aware")
    assert sms.endswith(SMS_FOOTER)
    assert digests["review_status"] == "passed"
    assert set(digests["ticker_digests"]) == {"AAPL", "MSFT", "VTI", "JNJ", "O"}
    assert digests["weights"]["VTI"] == 35.0
    assert storage.deliveries == []
    runs = {r.stage: r for r in storage.list_pipeline_runs(RUN_DATE)}
    assert list(runs) == ["collect", "analyze", "macro", "compose", "review", "deliver"]
    assert {r.status for r in runs.values()} == {"succeeded"}
    assert runs["collect"].counts == {"symbols": 5, "collected": 5, "failed": 0}
    assert runs["analyze"].counts == {
        "symbols": 5, "quiet": 4, "analyzed": 1, "degraded": 0, "limited": 0, "unavailable": 0, "failed": 0,
    }  # fmt: skip
    assert runs["review"].counts["passed"] == 1
    assert all(r.deadline_at is None for r in runs.values())  # --dry-run never enforces deadlines
