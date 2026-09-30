"""Test seams for the CI integration job and local dry runs (Story 3.7). Never used in Cloud Run.

Selected by env: RESEARCH_FAKE_LLM=1, RESEARCH_FAKE_SENDERS=1, MARKET_DATA_PROVIDER=stub, SEC_FIXTURES_DIR.
"""

from __future__ import annotations

import os


class SeamNotAllowedError(RuntimeError):
    """A fake was requested where real systems must be used."""


def require_test_seams_allowed(what: str) -> None:
    """Refuse to activate a fake inside a Cloud Run Job (CLOUD_RUN_EXECUTION is set there)."""
    if os.environ.get("CLOUD_RUN_EXECUTION"):
        raise SeamNotAllowedError(
            f"{what} is a test seam and cannot run in Cloud Run (CLOUD_RUN_EXECUTION is set)"
        )
