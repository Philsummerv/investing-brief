"""Claude sign-in mode: Workload Identity in Cloud Run, API key elsewhere. No network: the token endpoint and the
Messages API are mock transports, the Google identity token is a stub."""

import json
import logging

import anthropic
import httpx2
import pytest
from fastapi.testclient import TestClient

from chat import app as app_module
from chat.app import claude_auth, create_app
from chat.claude_auth import GOOGLE_ID_TOKEN_AUDIENCE, ClaudeAuth, ClaudeAuthConfigError

WIF = {
    "anthropic_federation_rule_id": "fdrl_test",
    "anthropic_organization_id": "00000000-0000-0000-0000-000000000000",
    "anthropic_service_account_id": "svac_test",
    "anthropic_workspace_id": "wrkspc_test",
}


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
        return httpx2.Response(
            200, json={"access_token": f"sk-ant-oat01-{len(exchanges)}", "expires_in": 600, "token_type": "Bearer"}
        )

    return httpx2.MockTransport(handler)


def test_workload_identity_when_ids_set_and_no_key(settings) -> None:
    auth = claude_auth(settings.model_copy(update=WIF))
    assert auth.mode == "workload_identity"
    assert isinstance(auth.client_kwargs(Identity())["credentials"], anthropic.WorkloadIdentityCredentials)


def test_api_key_wins_over_workload_identity(settings, caplog: pytest.LogCaptureFixture) -> None:
    auth = claude_auth(settings.model_copy(update={**WIF, "anthropic_api_key": "sk-ant-test"}))
    assert auth.client_kwargs(Identity()) == {"api_key": "sk-ant-test"}
    with caplog.at_level(logging.WARNING):
        assert auth.log_mode() == "api_key"
    assert "Workload Identity is ignored" in caplog.text
    assert "sk-ant-test" not in caplog.text


def test_nothing_configured_keeps_todays_behavior(settings) -> None:
    auth = claude_auth(settings)
    assert auth.mode == "none"
    assert auth.client_kwargs(Identity()) == {}


@pytest.mark.parametrize(
    "missing",
    [
        ["anthropic_federation_rule_id"],
        ["anthropic_organization_id"],
        ["anthropic_service_account_id"],
        ["anthropic_federation_rule_id", "anthropic_organization_id", "anthropic_service_account_id"],
    ],
)
def test_partial_workload_identity_fails_fast(settings, missing: list[str]) -> None:
    partial = settings.model_copy(update={**WIF, **dict.fromkeys(missing, "")})
    with pytest.raises(ClaudeAuthConfigError, match="partially configured"):
        _ = claude_auth(partial).mode


def test_partial_workload_identity_stops_app_startup(settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        app_module, "get_settings", lambda: settings.model_copy(update={**WIF, "anthropic_organization_id": ""})
    )
    with pytest.raises(ClaudeAuthConfigError), TestClient(create_app()):
        pass


def test_identity_token_is_fetched_fresh_for_every_exchange() -> None:
    identity = Identity()
    exchanges: list[dict] = []
    creds = ClaudeAuth(
        federation_rule_id="fdrl_test", organization_id="org", service_account_id="svac_test"
    ).client_kwargs(identity)["credentials"]
    creds._http_client = httpx2.Client(transport=token_endpoint(exchanges))

    assert creds().token == "sk-ant-oat01-1"
    assert creds().token == "sk-ant-oat01-2"
    assert [e["assertion"] for e in exchanges] == ["google-id-token-1", "google-id-token-2"]
    assert "workspace_id" not in exchanges[0]


def test_sync_client_sends_the_exchanged_token(settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    identity = Identity()
    exchanges: list[dict] = []
    seen: list[httpx2.Request] = []

    def api(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, json={"input_tokens": 3})

    kwargs = claude_auth(settings.model_copy(update=WIF)).client_kwargs(identity)
    kwargs["credentials"]._http_client = httpx2.Client(transport=token_endpoint(exchanges))
    client = anthropic.Anthropic(**kwargs, http_client=httpx2.Client(transport=httpx2.MockTransport(api)))

    for _ in range(2):
        assert client.messages.count_tokens(model="m", messages=[{"role": "user", "content": "hi"}]).input_tokens == 3
    assert [r.headers["authorization"] for r in seen] == ["Bearer sk-ant-oat01-1"] * 2
    assert all("x-api-key" not in r.headers for r in seen)
    assert identity.calls == 1


def test_google_token_requested_for_anthropic_audience(monkeypatch: pytest.MonkeyPatch) -> None:
    import google.oauth2.id_token

    from chat.claude_auth import fetch_google_identity_token

    calls: list[str] = []
    monkeypatch.setattr(google.oauth2.id_token, "fetch_id_token", lambda _req, audience: calls.append(audience) or "t")
    assert fetch_google_identity_token() == "t"
    assert calls == [GOOGLE_ID_TOKEN_AUDIENCE] == ["https://api.anthropic.com"]


def test_google_failure_is_raised_as_workload_identity_error(monkeypatch: pytest.MonkeyPatch) -> None:
    import google.auth.exceptions
    import google.oauth2.id_token

    from chat.claude_auth import fetch_google_identity_token

    def fail(_request, _audience):
        raise google.auth.exceptions.RefreshError("metadata server unreachable")

    monkeypatch.setattr(google.oauth2.id_token, "fetch_id_token", fail)
    with pytest.raises(anthropic.WorkloadIdentityError, match="metadata server unreachable"):
        fetch_google_identity_token()
