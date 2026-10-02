"""Claude sign-in mode: Workload Identity in Cloud Run, API key elsewhere. No network: the token endpoint and the
Messages API are mock transports, the Google identity token is a stub."""

import json
import logging

import anthropic
import httpx2
import pytest

from research.agents.claude_client import ClaudeClient, LazyClaudeClient, LLMError, LLMRequest
from research.claude_auth import GOOGLE_ID_TOKEN_AUDIENCE, ClaudeAuth, ClaudeAuthConfigError
from tests.helpers import make_settings

WIF = {
    "anthropic_federation_rule_id": "fdrl_test",
    "anthropic_organization_id": "00000000-0000-0000-0000-000000000000",
    "anthropic_service_account_id": "svac_test",
    "anthropic_workspace_id": "wrkspc_test",
}


def auth(**overrides) -> ClaudeAuth:
    values = {key.removeprefix("anthropic_"): value for key, value in WIF.items()}
    return ClaudeAuth(**{**values, **overrides})


class Identity:
    """Hands out a new fake Google token on every call, like the metadata server."""

    def __init__(self) -> None:
        self.calls = 0

    def __call__(self) -> str:
        self.calls += 1
        return f"google-id-token-{self.calls}"


def token_endpoint(exchanges: list[dict]) -> httpx2.MockTransport:
    def handler(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == "/v1/oauth/token"
        exchanges.append(json.loads(request.content))
        n = len(exchanges)
        return httpx2.Response(
            200, json={"access_token": f"sk-ant-oat01-{n}", "expires_in": 600, "token_type": "Bearer"}
        )

    return httpx2.MockTransport(handler)


def test_workload_identity_when_ids_set_and_no_key() -> None:
    a = auth(api_key=None)
    assert a.mode == "workload_identity"
    creds = a.client_kwargs(Identity())["credentials"]
    assert isinstance(creds, anthropic.WorkloadIdentityCredentials)


@pytest.mark.parametrize("key", ["sk-ant-test"])
def test_api_key_wins_over_workload_identity(key: str, caplog: pytest.LogCaptureFixture) -> None:
    a = auth(api_key=key)
    assert a.client_kwargs(Identity()) == {"api_key": key}
    with caplog.at_level(logging.WARNING):
        assert a.log_mode() == "api_key"
    assert "Workload Identity is ignored" in caplog.text
    assert key not in caplog.text


def test_empty_key_does_not_shadow_workload_identity() -> None:
    assert auth(api_key="").mode == "workload_identity"


def test_nothing_configured() -> None:
    a = ClaudeAuth()
    assert a.mode == "none"
    assert a.client_kwargs(Identity()) == {}


@pytest.mark.parametrize(
    "overrides",
    [
        {"federation_rule_id": None},
        {"organization_id": ""},
        {"service_account_id": None},
        {"federation_rule_id": None, "organization_id": None, "service_account_id": None},  # workspace alone
    ],
)
@pytest.mark.parametrize("key", [None, "sk-ant-test"])
def test_partial_workload_identity_fails_fast(overrides: dict, key: str | None) -> None:
    with pytest.raises(ClaudeAuthConfigError, match="partially configured"):
        _ = auth(api_key=key, **overrides).mode
    with pytest.raises(ClaudeAuthConfigError):
        LazyClaudeClient(
            make_settings(
                anthropic_api_key=key, **{**WIF, **{f"anthropic_{k}": v for k, v in overrides.items()}}
            )
        )


def test_workspace_is_optional() -> None:
    assert auth(workspace_id=None).mode == "workload_identity"


def test_identity_token_is_fetched_fresh_for_every_exchange() -> None:
    identity = Identity()
    exchanges: list[dict] = []
    creds = auth().client_kwargs(identity)["credentials"]
    creds._http_client = httpx2.Client(transport=token_endpoint(exchanges))

    assert creds().token == "sk-ant-oat01-1"
    assert creds().token == "sk-ant-oat01-2"
    assert identity.calls == 2
    assert [e["assertion"] for e in exchanges] == ["google-id-token-1", "google-id-token-2"]
    assert exchanges[0] | {"assertion": None} == {
        "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
        "assertion": None,
        "federation_rule_id": "fdrl_test",
        "organization_id": "00000000-0000-0000-0000-000000000000",
        "service_account_id": "svac_test",
        "workspace_id": "wrkspc_test",
    }


async def test_claude_client_sends_the_exchanged_token(monkeypatch: pytest.MonkeyPatch) -> None:
    """Through ClaudeClient's AsyncAnthropic: requests carry the minted bearer token and no API key."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    identity = Identity()
    exchanges: list[dict] = []
    seen: list[httpx2.Request] = []
    original = ClaudeAuth.client_kwargs
    monkeypatch.setattr(ClaudeAuth, "client_kwargs", lambda self: original(self, identity))

    def api(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, json={"input_tokens": 3})

    sdk = ClaudeClient(make_settings(anthropic_api_key=None, **WIF))._client
    sdk.credentials._http_client = httpx2.Client(transport=token_endpoint(exchanges))
    sdk = sdk.with_options(http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(api)))

    for _ in range(2):
        count = await sdk.messages.count_tokens(
            model="claude-sonnet-5", messages=[{"role": "user", "content": "hi"}]
        )
        assert count.input_tokens == 3
    assert [r.headers["authorization"] for r in seen] == ["Bearer sk-ant-oat01-1"] * 2
    assert all("x-api-key" not in r.headers for r in seen)
    # The ~10 minute Anthropic token is reused; Google is asked again only when it needs refreshing.
    assert identity.calls == 1 and len(exchanges) == 1


def test_lazy_client_without_credentials_raises_on_use() -> None:
    llm = LazyClaudeClient(make_settings(anthropic_api_key=None))
    with pytest.raises(LLMError, match="no Claude credentials"):
        llm._get()


def test_google_token_requested_for_anthropic_audience(monkeypatch: pytest.MonkeyPatch) -> None:
    import google.oauth2.id_token

    from research.claude_auth import fetch_google_identity_token

    calls: list[str] = []
    monkeypatch.setattr(
        google.oauth2.id_token, "fetch_id_token", lambda _req, audience: calls.append(audience) or "t"
    )
    assert fetch_google_identity_token() == "t"
    assert fetch_google_identity_token() == "t"
    assert calls == [GOOGLE_ID_TOKEN_AUDIENCE, GOOGLE_ID_TOKEN_AUDIENCE] == ["https://api.anthropic.com"] * 2


@pytest.fixture
def google_down(monkeypatch: pytest.MonkeyPatch) -> None:
    """The metadata server can't be reached, so no Google identity token can be minted."""
    import google.auth.exceptions
    import google.oauth2.id_token

    def fail(_request, _audience):
        raise google.auth.exceptions.TransportError("metadata server unreachable")

    monkeypatch.setattr(google.oauth2.id_token, "fetch_id_token", fail)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


@pytest.mark.usefixtures("google_down")
def test_google_failure_is_raised_as_workload_identity_error() -> None:
    from research.claude_auth import fetch_google_identity_token

    with pytest.raises(anthropic.WorkloadIdentityError, match="metadata server unreachable"):
        fetch_google_identity_token()


@pytest.mark.usefixtures("google_down")
async def test_failed_sign_in_is_an_llm_error_for_sync_and_batch_calls() -> None:
    client = ClaudeClient(make_settings(anthropic_api_key=None, **WIF))
    req = LLMRequest(model="claude-sonnet-5", system="s", user="u", max_tokens=10)

    with pytest.raises(LLMError, match="WorkloadIdentityError"):
        await client.complete(req, tag="t")

    # The batch can't be submitted; every request falls back to sync and comes back as an LLMError.
    out = await client.run_batch({"a": req, "b": req}, tag="batch")
    assert all(isinstance(r, LLMError) for r in out.values())
    assert "WorkloadIdentityError" in (client.reports[-1].batch_error or "")


@pytest.mark.usefixtures("google_down")
async def test_failed_sign_in_degrades_the_analyze_stage() -> None:
    from research.agents.digest_utils import DEGRADED_PREFIXES
    from research.agents.ticker_analyst import analyze
    from research.db import InMemoryStorage
    from research.models import NewsItem, Quote, RawTickerData
    from tests.helpers import REUTERS_URL, RUN_DATE

    storage = InMemoryStorage()
    storage.upsert_raw_ticker_data(
        RUN_DATE,
        RawTickerData(
            symbol="AAPL",
            name="Apple Inc.",
            quote=Quote(price=231.5, prev_close=226.4, change_pct=2.25, as_of=""),
            news=[NewsItem(headline="Apple shares rise", source="Reuters", url=REUTERS_URL)],
        ),
    )
    settings = make_settings(anthropic_api_key=None, **WIF)

    out = await analyze(storage, LazyClaudeClient(settings), settings, RUN_DATE, ["AAPL"])

    assert [i.headline for i in out["AAPL"].sections.company] == ["Apple shares rise"]
    assert storage.get_ticker_digests(RUN_DATE)["AAPL"].model.startswith(DEGRADED_PREFIXES)
