"""Story 11.2 AC2: every "learn as you read" explanation passes the advice-policy deterministic checks (like NFR4).

The glossary is curated in services/chat/chat/kb/glossary.md; the web app shows the generated copy checked here
(apps/web/src/lib/glossary-data.json), so this runs the reviewer's word lists on exactly what readers see. The chat
service's tests check the copy matches the markdown and run the chat guard (services/chat/tests/test_glossary.py).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from research.policy import JUDGMENT_WORDS, SIGNAL_WORDS, THEME_PROHIBITED, find_directive_phrases

GLOSSARY_JSON = Path(__file__).resolve().parents[3] / "apps" / "web" / "src" / "lib" / "glossary-data.json"
LEVELS = ("beginner", "intermediate", "advanced")


def _explanations() -> list[tuple[str, str]]:
    data = json.loads(GLOSSARY_JSON.read_text(encoding="utf-8"))
    return [(f"{t['id']}.{level}", t["text"][level]) for t in data["terms"] for level in LEVELS]


EXPLANATIONS = _explanations()


def _hits(text: str) -> list[str]:
    hits = [h.excerpt for h in find_directive_phrases(text, "glossary")]
    for pattern in (SIGNAL_WORDS, THEME_PROHIBITED, JUDGMENT_WORDS):
        hits += [m.group(0) for m in pattern.finditer(text)]
    return hits


def test_glossary_has_enough_entries() -> None:
    assert len(EXPLANATIONS) >= 60 * len(LEVELS)


@pytest.mark.parametrize(("where", "text"), EXPLANATIONS, ids=[w for w, _ in EXPLANATIONS])
def test_explanation_passes_the_policy_checks(where: str, text: str) -> None:
    assert _hits(text) == [], where


@pytest.mark.parametrize(
    "text",
    [
        "A high P/E means a stock is overvalued and you should sell.",  # PRD 11.2 AC2's own counterexample
        "A beta above 1 is a bullish sign.",
        "Rising guidance is good news for the stock.",
        "When RSI is above 70 the stock is overbought.",
        "A dividend cut could weigh on the shares.",
        "Consider reviewing your position before the ex-dividend date.",
    ],
)
def test_the_checks_catch_advice_in_a_definition(text: str) -> None:
    assert _hits(text), text
