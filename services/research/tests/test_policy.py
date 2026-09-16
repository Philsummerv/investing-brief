from pathlib import Path

import pytest

from research.policy import (
    DISCLAIMER_LONG,
    DISCLAIMER_SHORT,
    DISCLAIMER_SMS,
    DISCLAIMER_VERSION,
    SMS_FOOTER,
    find_directive_phrases,
    scan_brief,
    to_gsm7,
)
from tests.helpers import good_brief

CONTRACTS = Path(__file__).resolve().parents[3] / "docs" / "CONTRACTS.md"


@pytest.mark.parametrize(
    ("text", "rule"),
    [
        ("You should buy more AAPL before earnings.", "directive_language"),
        ("you should consider trimming your position", "directive_language"),
        ("We recommend selling the stock.", "directive_language"),
        ("At these levels NVDA is a strong buy.", "directive_language"),
        ("Sell now while prices are high.", "timing_call"),
        ("Now is a great time to buy dividend stocks.", "timing_call"),
        ("Analysts set a price target of $250.", "price_target"),
        ("Allocate 10% of your portfolio to bonds.", "allocation"),
        ("Put 5% of your savings in gold.", "allocation"),
        ("This fund offers guaranteed returns.", "guarantee"),
        ("The stock will definitely rise after the split.", "prediction_as_fact"),
    ],
)
def test_directive_phrases_detected(text: str, rule: str) -> None:
    hits = find_directive_phrases(text)
    assert rule in {h.rule for h in hits}, hits


@pytest.mark.parametrize(
    "text",
    [
        "Apple reported revenue growth of 8% in the quarter.",
        "An analyst upgraded the shares to a buy rating, citing services growth.",
        "Questions to consider: how much of your income depends on this dividend?",
        "Insiders sold shares before the report, according to a Form 4 filing.",
        "Some long-term investors hold dividend stocks for income; a licensed professional can help weigh trade-offs.",
    ],
)
def test_educational_text_passes(text: str) -> None:
    assert find_directive_phrases(text) == []


def test_scan_brief_reports_field() -> None:
    brief = good_brief()
    brief.items[0].body = "You should buy more before the dividend."
    hits = scan_brief(brief)
    assert [(h.rule, h.field) for h in hits] == [("directive_language", "items[0].body")]


@pytest.mark.skipif(not CONTRACTS.exists(), reason="docs/CONTRACTS.md not available")
def test_disclaimers_match_contracts_verbatim() -> None:
    text = CONTRACTS.read_text(encoding="utf-8")
    assert f'DISCLAIMER_SHORT = "{DISCLAIMER_SHORT}"' in text
    assert f'DISCLAIMER_LONG  = "{DISCLAIMER_LONG}"' in text
    assert f'DISCLAIMER_VERSION = "{DISCLAIMER_VERSION}"' in text
    assert f'"{SMS_FOOTER}"' in text
    assert f'DISCLAIMER_SMS = "{DISCLAIMER_SMS}"' in text


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Up 2% — then down – flat", "Up 2% - then down - flat"),
        ("‘single’ and “double”", "'single' and \"double\""),
        ("Wait for it…", "Wait for it..."),
        ("a b", "a b"),
        ("Rocket 🚀 chart 📈!", "Rocket  chart !"),
        ("café ça 中", "café a "),  # é is GSM-7; ç and CJK are not
        ("Price €5 [note] {x} ~y ^z |w \\", "Price €5 [note] {x} ~y ^z |w \\"),  # extension table kept
    ],
)
def test_to_gsm7(raw: str, expected: str) -> None:
    assert to_gsm7(raw) == expected


def test_disclaimer_sms_is_gsm7() -> None:
    assert to_gsm7(DISCLAIMER_SMS) == DISCLAIMER_SMS
    assert to_gsm7(SMS_FOOTER) == SMS_FOOTER
