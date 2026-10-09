from datetime import datetime

import httpx
import respx

from research.calendar_utils import MARKET_TZ, collection_window_start
from research.collect.edgar import EdgarClient, filter_filings
from tests.helpers import RUN_DATE, load_fixture


def test_filter_filings_since_last_run() -> None:
    submissions = load_fixture("edgar_submissions_aapl.json")
    filings = filter_filings(submissions, collection_window_start(RUN_DATE))

    # Kept: Form 4 at 18:02 and 8-K at 16:31 on Sep 15. Dropped: Form 4 accepted 03:30 (exactly the
    # window start, which is exclusive), SD (not a material form), 8-K from Sep 12, and the August 10-Q.
    assert [(f.form, f.filed_at) for f in filings] == [("4", "2026-09-15"), ("8-K", "2026-09-15")]
    eight_k = filings[1]
    assert eight_k.description == "Results of operations"
    assert (
        eight_k.url == "https://www.sec.gov/Archives/edgar/data/320193/000032019326000101/aapl-20260915.htm"
    )
    assert filings[0].description == "Insider transaction (Form 4)"


def test_filter_filings_boundary_is_exclusive() -> None:
    submissions = load_fixture("edgar_submissions_aapl.json")
    since = datetime(2026, 9, 15, 18, 2, 11, tzinfo=MARKET_TZ)
    assert filter_filings(submissions, since) == []


@respx.mock
async def test_client_maps_tickers_and_sends_user_agent() -> None:
    tickers = respx.get("https://www.sec.gov/files/company_tickers.json").mock(
        return_value=httpx.Response(200, json=load_fixture("edgar_company_tickers.json"))
    )
    submissions = respx.get("https://data.sec.gov/submissions/CIK0000320193.json").mock(
        return_value=httpx.Response(200, json=load_fixture("edgar_submissions_aapl.json"))
    )
    async with httpx.AsyncClient() as http:
        client = EdgarClient(http, "InvestingBriefTests/0.1 tests@example.com", min_interval=0)
        assert await client.cik_for("BRK.B") == "0001067983"
        assert await client.cik_for("aapl") == "0000320193"
        assert await client.cik_for("VTI") is None
        assert await client.cik_for("XYZ", known_cik="12345") == "0000012345"
        filings = await client.recent_filings("320193", collection_window_start(RUN_DATE))

    assert tickers.call_count == 1  # map is cached
    assert len(filings) == 2
    assert submissions.calls.last.request.headers["User-Agent"] == "InvestingBriefTests/0.1 tests@example.com"
