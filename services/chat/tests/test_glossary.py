"""Story 11.2: the curated "learn as you read" glossary (chat/kb/glossary.md; docs/CONTRACTS.md#glossary)."""

from __future__ import annotations

import pytest

from chat.kb import glossary as g

GLOSSARY = g.load()


def test_the_glossary_is_valid() -> None:
    assert g.problems(GLOSSARY) == []


def test_the_web_copy_matches_the_markdown() -> None:
    """apps/web/src/lib/glossary-data.json is generated; regenerate with `python -m chat.kb.glossary --write`."""
    assert g.WEB_JSON_PATH.read_text(encoding="utf-8") == g.render_json(GLOSSARY)


def test_it_has_the_prd_example_terms() -> None:
    aliases = {a for t in GLOSSARY.terms for a in t.aliases}
    for term in ("P/E", "EPS", "revenue", "market cap", "guidance", "10-K", "10-Q", "8-K", "ex-dividend date",
                 "yield", "basis point", "ETF", "expense ratio", "CPI", "federal funds rate", "FOMC"):  # fmt: skip
        assert term in aliases, term


@pytest.mark.parametrize(("term", "level"), [(t, level) for t in GLOSSARY.terms for level in g.LEVELS])
def test_every_explanation_passes_the_chat_guard(term: g.Term, level: str) -> None:
    assert g.wording_problems(term.text[level]) == [], f"{term.id}.{level}"


def _replace(text: str, old: str, new: str) -> str:
    assert old in text
    return text.replace(old, new, 1)


SAMPLE = g.GLOSSARY_PATH.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        (
            "It is undefined when earnings are zero or negative.",
            "A high P/E means a stock is overvalued.",
            "'overvalued'",
        ),
        ("It is undefined when earnings are zero or negative.", "Investors should compare it.", "Investors should"),
        ("It is undefined when earnings are zero or negative.", "Check your P/E.", "'your'"),
        ("- source: https://www.investor.gov/introduction-investing/investing-basics/glossary\n- beginner: Price",
         "- source: https://example.com/pe\n- beginner: Price", "is not an https URL"),
        ("- kb: price-to-earnings-ratio\n", "- kb: no-such-note\n", "kb topic 'no-such-note'"),
        ("- figures: pe\n", "- figures: pe, made_up\n", "unknown figure id 'made_up'"),
        ("- aliases: forward P/E,", "- aliases: EPS, forward P/E,", "alias 'EPS' is also used by forward_pe"),
        ("glossary_version: 2026-10-10", "glossary_version: soon", "glossary_version must be YYYY-MM-DD"),
    ],
)  # fmt: skip
def test_problems_are_reported(old: str, new: str, problem: str) -> None:
    found = g.problems(g.parse(_replace(SAMPLE, old, new)))
    assert any(problem in line for line in found), found


def test_long_explanations_and_missing_levels_are_reported() -> None:
    long_text = " ".join(["word"] * (g.MAX_WORDS + 1))
    text = _replace(SAMPLE, "- beginner: Earnings per share:", f"- beginner: {long_text}. Earnings per share:")
    assert any("eps: beginner has" in line for line in g.problems(g.parse(text)))
    text = _replace(SAMPLE, "- advanced: A ratio of dividends to price", "- note: A ratio of dividends to price")
    assert "dividend_yield: missing advanced explanation" in g.problems(g.parse(text))


def test_a_figure_without_an_entry_and_too_few_terms_are_reported() -> None:
    text = _replace(SAMPLE, "- figures: rsi\n", "")
    found = g.problems(g.parse(text))
    assert "figure 'rsi' has no entry" in found
    head, _, _ = SAMPLE.partition("\n## Dividend\n")
    assert any("at least 60 terms" in line for line in g.problems(g.parse(head)))


def test_front_matter_approval_flag() -> None:
    assert g.parse(_replace(SAMPLE, "founder_approved: pending", "founder_approved: yes")).founder_approved


def test_main_checks_without_writing(capsys: pytest.CaptureFixture[str]) -> None:
    assert g.main(["--check"]) == 0
    assert f"{len(GLOSSARY.terms)} terms" in capsys.readouterr().out


def test_ask_in_chat_questions_read_naturally() -> None:
    """QA L5: compound headings get their own question; the rest "What does <term> mean?"."""
    by_id = {t.id: t for t in GLOSSARY.terms}
    assert by_id["merger"].question == "What is a merger or an acquisition?"
    assert by_id["rate_change"].question == "What are rate cuts and rate hikes?"
    assert by_id["beta"].question == "What does beta mean?"
    assert by_id["eps"].question == "What does EPS (earnings per share) mean?"
    assert by_id["form_4"].question == "What does Form 4 mean?"
    assert all(t.question.endswith("?") for t in GLOSSARY.terms)


def test_a_bad_ask_is_reported() -> None:
    text = _replace(SAMPLE, "- ask: What is a merger or an acquisition?", "- ask: You should ask about mergers")
    assert any("merger: ask must be a question" in line for line in g.problems(g.parse(text)))
