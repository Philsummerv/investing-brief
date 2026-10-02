"""How this service signs in to Claude (docs/architecture.md#claude-authentication).

Cloud Run uses Anthropic Workload Identity Federation: the runtime service account's Google-signed identity token
is exchanged for a short-lived Anthropic access token, so production holds no API key. Local dev and CI use
ANTHROPIC_API_KEY, which wins whenever it is set.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

import anthropic

log = logging.getLogger(__name__)

# The federation rule in the Claude Console expects Google tokens minted for this audience.
GOOGLE_ID_TOKEN_AUDIENCE = "https://api.anthropic.com"

AuthMode = Literal["api_key", "workload_identity", "none"]


class ClaudeAuthConfigError(ValueError):
    """Workload Identity is half-configured; refuse to start rather than fail on the first model call."""


def fetch_google_identity_token() -> str:
    """A fresh Google-signed identity token for the runtime service account.

    On Cloud Run google-auth reads the metadata server with `format=full`, so the token carries the `email`
    claim the federation rule matches. The SDK calls this on every token exchange; never cache the result.
    Google failures (no metadata server, refresh errors) are raised as `anthropic.WorkloadIdentityError`, so
    callers handle them like any other Claude API error.
    """
    import google.auth.exceptions
    import google.auth.transport.requests
    import google.oauth2.id_token

    try:
        return google.oauth2.id_token.fetch_id_token(
            google.auth.transport.requests.Request(), GOOGLE_ID_TOKEN_AUDIENCE
        )
    except google.auth.exceptions.GoogleAuthError as exc:
        raise anthropic.WorkloadIdentityError(f"Could not get a Google identity token: {exc}") from exc


@dataclass(frozen=True)
class ClaudeAuth:
    api_key: str | None = None
    federation_rule_id: str | None = None
    organization_id: str | None = None
    service_account_id: str | None = None
    workspace_id: str | None = None

    @property
    def mode(self) -> AuthMode:
        """API key beats Workload Identity (same order as the SDK). Raises if Workload Identity is partial."""
        required = {
            "ANTHROPIC_FEDERATION_RULE_ID": self.federation_rule_id,
            "ANTHROPIC_ORGANIZATION_ID": self.organization_id,
            "ANTHROPIC_SERVICE_ACCOUNT_ID": self.service_account_id,
        }
        workload_identity = all(required.values())
        if not workload_identity and (any(required.values()) or self.workspace_id):
            missing = ", ".join(name for name, value in required.items() if not value)
            raise ClaudeAuthConfigError(
                f"Workload Identity is partially configured (missing {missing}). "
                "Set all of ANTHROPIC_FEDERATION_RULE_ID, ANTHROPIC_ORGANIZATION_ID and "
                "ANTHROPIC_SERVICE_ACCOUNT_ID, or none of them."
            )
        if self.api_key:
            return "api_key"
        return "workload_identity" if workload_identity else "none"

    def log_mode(self) -> AuthMode:
        """Log which sign-in is active (IDs only, never a key or token) and return it."""
        mode = self.mode
        if mode == "workload_identity":
            log.info(
                "claude auth: workload identity (federation_rule=%s service_account=%s workspace=%s)",
                self.federation_rule_id, self.service_account_id, self.workspace_id or "rule default",
            )  # fmt: skip
        elif mode == "api_key" and self.federation_rule_id:
            log.warning(
                "claude auth: ANTHROPIC_API_KEY is set, so Workload Identity is ignored; unset it in Cloud Run"
            )
        elif mode == "api_key":
            log.info("claude auth: api key")
        else:
            log.warning(
                "claude auth: no ANTHROPIC_API_KEY and no Workload Identity IDs; model calls will fail"
            )
        return mode

    def client_kwargs(
        self, identity_token_provider: Callable[[], str] = fetch_google_identity_token
    ) -> dict[str, Any]:
        """Keyword arguments for `anthropic.Anthropic` / `anthropic.AsyncAnthropic`."""
        mode = self.mode
        if mode == "api_key":
            return {"api_key": self.api_key}
        if mode == "workload_identity":
            # The client wraps this in a TokenCache: the provider runs again only when the ~10 minute
            # Anthropic token needs refreshing, and each run fetches a new Google token.
            return {
                "credentials": anthropic.WorkloadIdentityCredentials(
                    identity_token_provider=identity_token_provider,
                    federation_rule_id=self.federation_rule_id or "",
                    organization_id=self.organization_id or "",
                    service_account_id=self.service_account_id,
                    workspace_id=self.workspace_id or None,
                )
            }
        return {}
