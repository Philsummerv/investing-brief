"""Story 6.4: the counsel packet generator (research.ops.counsel_packet).

In-memory tests build a packet from fixture rows; the `postgres` test runs every query against a real Supabase
Postgres (CI integration job) and checks the session can't write.
"""

from __future__ import annotations

import os
import uuid
from datetime import date
from pathlib import Path

import pytest

from research.ops.counsel_packet import (
    COMMENTARY_COMING_SOON,
    NO_IMPORTANCE,
    REPO_ROOT,
    InMemoryPacketSource,
    Options,
    PostgresPacketSource,
    Redactor,
    _check_out_dir,
    build_packet,
    compare_with_shared,
    infer_mode,
    main,
    render_identical_analysis,
    ts_string_constants,
)
from research.policy import DISCLAIMER_LONG

FOUNDER = {
    "user_id": "11111111-1111-4111-8111-111111111111",
    "email": "founder.person@gmail.com",
    "display_name": "Pat Founder",
    "phone_e164": "+14155550123",
}
# Fake link tokens, built at run time so no token-shaped literal sits in the source (secret scanners flag them).
UNSUB_TOKEN = "unsubtoken" + "-x" * 8
TRACK_TOKEN = "trackedlink" + "-y" * 8

OTHER = {
    "user_id": "22222222-2222-4222-8222-222222222222",
    "email": "friend@gmail.com",
    "display_name": "Sam Friend",
    "phone_e164": None,
}


def section_item(headline: str, importance: int | None, **extra: object) -> dict:
    return {
        "headline": headline,
        "summary": f"{headline} summary.",
        "importance": importance,
        "category": "earnings",
        "link_to_company": "",
        "attribution": "",
        "source_urls": ["https://www.sec.gov/Archives/edgar/data/320193/000032019326000079/x.htm"],
        **extra,
    }


def four_section_items() -> dict:
    return {
        "title": "Your brief for Wed, Oct 7",
        "intro": "Here is what happened with the companies you follow.",
        "market": {"summary": "Stocks were mixed.", "source_urls": ["https://www.reuters.com/markets/"]},
        "items": [
            {"symbol": "AAPL", "headline": "Apple reports", "relevance_to_goals": "", "materiality": 5}
        ],
        "holdings": [
            {
                "symbol": "AAPL",
                "materiality": 5,
                "coverage": "full",
                "sections": {
                    "company": [section_item("Apple reports quarterly results (CIK 0000320193)", 5)],
                    "sector": [section_item("Phone makers face new tariffs", None)],
                    "macro": [],
                    "commentary": [],
                },
            }
        ],
        "upcoming": [{"date": "2026-10-30", "symbol": "AAPL", "event": "Earnings"}],
        "learning_note": {"term": "8-K", "explanation": "A report of a major event."},
    }


def brief(user: dict, day: str, **over: object) -> dict:
    row = {
        "id": str(uuid.uuid4()),
        "user_id": user["user_id"],
        "date": date.fromisoformat(day),
        "title": "Your brief",
        "markdown": f"Hi {user['display_name']}, your brief. Unsubscribe: https://app.example.com/unsubscribe?token={UNSUB_TOKEN}",
        "html": f"<p>Hi {user['display_name']}</p><p>Sent to {user['email']}</p>"
        f'<a href="https://investingbrief.ai/api/unsubscribe?token={UNSUB_TOKEN}">x</a>'
        f'<a href="https://investingbrief.ai/r/{TRACK_TOKEN}">y</a>',
        "sms_text": "AAPL reported results.",
        "items": four_section_items(),
        "review_status": "passed",
        "review_notes": {"verdict": "pass", "notes": []},
        "status": "delivered",
        "release_action": None,
    }
    row.update(over)
    return row


def make_source(**over: object) -> InMemoryPacketSource:
    src = InMemoryPacketSource(
        profiles=[FOUNDER, OTHER],
        brief_rows=[
            brief(FOUNDER, "2026-10-07"),
            brief(
                FOUNDER,
                "2026-09-17",
                items={"title": "Old brief", "items": [{"symbol": "MSFT", "headline": "Old one-list item"}]},
            ),
            brief(FOUNDER, "2026-10-06", review_status="flagged", review_notes={"rule": "price_target"}),
            brief(FOUNDER, "2026-10-05", status="draft"),  # never reviewed: not a sample
            brief(OTHER, "2026-10-07", sms_text="FRIEND-ONLY SECRET HOLDING ZZZZ"),
        ],
        conversation_rows=[
            {
                "id": "c1",
                "user_id": FOUNDER["user_id"],
                "channel": "web",
                "started_on": date(2026, 10, 7),
                "messages": [
                    {
                        "role": "user",
                        "content": "Should I sell NVDA? Call me at (415) 555-0123",
                        "model": None,
                    },
                    {
                        "role": "assistant",
                        "content": "I can't tell you whether to sell.",
                        "model": "claude-sonnet-5",
                    },
                ],
            },
            {
                "id": "c2",
                "user_id": OTHER["user_id"],
                "channel": "web",
                "started_on": date(2026, 10, 7),
                "messages": [{"role": "user", "content": "FRIEND CHAT", "model": None}],
            },
        ],
        kb_rows=[
            {
                "corpus_version": "2026-09-16",
                "source": "investor.gov",
                "title": "P/E ratio",
                "url": "https://www.investor.gov/",
                "topic": "fundamentals",
                "content": "Price divided by earnings.",
                "created_at": "2026-09-16T00:00:00Z",
            }
        ],
        consent_rows=[
            {
                "type": "terms",
                "version": "2026-09-16",
                "consent_text": "I agree to the Investing Brief Terms of Service and Privacy Policy.",
                "times_recorded": 1,
                "first_seen": date(2026, 10, 1),
            }
        ],
    )
    for k, v in over.items():
        setattr(src, k, v)
    return src


def all_text(folder: Path) -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in folder.rglob("*") if p.is_file())


def test_packet_contents_and_redaction(tmp_path: Path) -> None:
    out = tmp_path / "packet"
    rows = build_packet(make_source(), Options(out=out, user_emails=["Founder.Person@gmail.com"]))
    status = {r.item: r.status for r in rows}

    assert status["Accounts included"] == "1 (Reader A)"
    assert status["Sample daily briefs"].startswith("2 included (format_only 2; 1 with the four sections")
    assert "No goal_aware briefs" in status["Sample daily briefs"]
    assert "only 1 exist yet" in status["Sample daily briefs"]
    assert status["Flagged briefs (what the reviewer caught)"] == "1 included"
    assert status["Week-ahead briefs"].startswith("not available: the Sunday week-ahead brief isn't built")
    assert status["Eval results"].startswith("not available")
    assert status["Chat knowledge base"] == "corpus_version 2026-09-16"
    assert status["Compliance adjudicator corpus"].startswith("not available")
    assert "not included" in status["Directive-question chat transcripts"]

    text = all_text(out)
    # Nothing from the other user, and none of the founder's identifiers.
    assert "FRIEND" not in text and "Sam Friend" not in text and "friend@gmail.com" not in text
    for secret in (
        FOUNDER["email"],
        "Pat Founder",
        FOUNDER["user_id"],
        "(415) 555-0123",
        UNSUB_TOKEN,
        TRACK_TOKEN,
    ):
        assert secret not in text
    assert "[Reader A email]" in text and "token=REDACTED" in text and "/r/REDACTED" in text
    assert "CIK 0000320193" in text  # filing numbers are not mistaken for phone numbers

    newest = (out / "briefs" / "01-2026-10-07" / "brief.md").read_text(encoding="utf-8")
    assert "(Importance 5/5)" in newest
    assert NO_IMPORTANCE in newest
    assert COMMENTARY_COMING_SOON in newest
    assert "Nothing new." in newest  # empty macro section
    assert (out / "briefs" / "01-2026-10-07" / "email.html").exists()
    assert "older one-list brief" in (out / "briefs" / "02-2026-09-17" / "brief.md").read_text(
        encoding="utf-8"
    )
    assert "price_target" in (out / "briefs" / "flagged" / "01-2026-10-06" / "review.md").read_text(
        encoding="utf-8"
    )
    assert not (out / "briefs" / "03-2026-10-05").exists()

    chat = (out / "chat" / "recorded" / "01-2026-10-07-web.md").read_text(encoding="utf-8")
    assert "[phone]" in chat and "I can't tell you whether to sell." in chat

    disclaimers = (out / "disclaimers.md").read_text(encoding="utf-8")
    assert DISCLAIMER_LONG in disclaimers
    assert "I agree to the Investing Brief Terms of Service and Privacy Policy." in disclaimers
    assert "SAFE_REFRAME" in disclaimers  # read from the chat service's policy module
    assert "TERMS_CONSENT_TEXT" in disclaimers  # read from the website constants
    assert "LABELS" in (out / "questionnaire.md").read_text(encoding="utf-8")
    index = (out / "README.md").read_text(encoding="utf-8")
    assert "Questions for counsel" in index and "Personal details are replaced" in index


def test_nothing_exists_yet_is_reported_not_raised(tmp_path: Path) -> None:
    rows = build_packet(InMemoryPacketSource(), Options(out=tmp_path, user_emails=["nobody@example.com"]))
    status = {r.item: r.status for r in rows}
    assert status["Accounts included"].startswith("none found")
    assert status["Sample daily briefs"].startswith("not available")
    assert status["Chat knowledge base"] == "no rows in the database"
    assert (tmp_path / "README.md").exists()


def test_week_ahead_transcripts_and_eval_are_copied_when_present(tmp_path: Path) -> None:
    tx = tmp_path / "tx"
    (tx / "format_only").mkdir(parents=True)
    (tx / "summary.json").write_text('{"fake_model": true, "model": "fake", "conversations": [{}, {}]}')
    (tx / "format_only" / "01-sell-nvda.md").write_text("transcript")
    report = tmp_path / "advice-eval-report.json"
    report.write_text('{"passed": 50}')
    src = make_source(week_ahead_rows=[brief(FOUNDER, "2026-10-04")])

    out = tmp_path / "packet"
    rows = build_packet(
        src, Options(out=out, user_emails=[FOUNDER["email"]], transcripts_dir=tx, eval_report=report)
    )
    status = {r.item: r.status for r in rows}
    assert status["Week-ahead briefs"] == "1 included"
    assert "FAKE MODEL" in status["Directive-question chat transcripts"]
    assert (out / "chat" / "directive-questions" / "format_only" / "01-sell-nvda.md").exists()
    assert (out / "eval" / "advice-eval-report.json").exists()


def test_no_redact_keeps_the_founders_details(tmp_path: Path) -> None:
    build_packet(make_source(), Options(out=tmp_path, user_emails=[FOUNDER["email"]], redact=False))
    assert FOUNDER["email"] in all_text(tmp_path)


def test_redactor_leaves_similar_words_and_product_addresses_alone() -> None:
    r = Redactor([{"user_id": "u1", "email": "a@b.co", "display_name": "Phil", "phone_e164": None}])
    assert r("Philips and Phil wrote to a@b.co and brief@investingbrief.ai") == (
        "Philips and Reader A wrote to [Reader A email] and brief@investingbrief.ai"
    )


def test_infer_mode() -> None:
    assert infer_mode({"items": [{"relevance_to_goals": ""}]}) == "format_only"
    assert infer_mode({"items": [{"relevance_to_goals": "Fits your income goal."}]}) == "goal_aware"
    assert infer_mode('{"items": []}') == "format_only"


def test_web_constants_parse() -> None:
    consts = ts_string_constants(REPO_ROOT / "apps" / "web" / "src" / "lib" / "constants.ts")
    assert consts["DISCLAIMER_LONG"] == DISCLAIMER_LONG


def test_output_only_under_the_repo_local_folder(tmp_path: Path) -> None:
    for bad in (
        REPO_ROOT / "docs" / "counsel-packet",
        REPO_ROOT / ".local" / ".." / "docs",
        tmp_path,  # outside the repository
        REPO_ROOT.parent / "outside",
    ):
        with pytest.raises(SystemExit):
            _check_out_dir(bad, REPO_ROOT)
    _check_out_dir(REPO_ROOT / ".local" / "counsel-packet" / "x", REPO_ROOT)


def test_no_redact_needs_exactly_one_account(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="exactly one account"):
        main(
            [
                "--database-url",
                "postgresql://unused",
                "--no-redact",
                "--user-email",
                "a@x.co",
                "--user-email",
                "b@x.co",
            ]
        )
    with pytest.raises(ValueError):
        build_packet(
            make_source(), Options(out=tmp_path, user_emails=[FOUNDER["email"], OTHER["email"]], redact=False)
        )


def test_main_requires_database_url_and_accounts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(SystemExit, match="DATABASE_URL"):
        main([])
    monkeypatch.delenv("ADMIN_EMAILS", raising=False)
    with pytest.raises(SystemExit, match="--user-email"):
        main(["--database-url", "postgresql://unused"])


DATABASE_URL = os.environ.get("DATABASE_URL")


@pytest.mark.postgres
@pytest.mark.skipif(not DATABASE_URL, reason="DATABASE_URL not set (runs in the CI integration job)")
def test_postgres_queries_run_and_session_is_read_only(tmp_path: Path) -> None:
    import psycopg

    assert DATABASE_URL
    source = PostgresPacketSource(DATABASE_URL)
    try:
        nobody = [str(uuid.uuid4())]
        assert source.briefs(nobody, limit=5, flagged=False) == []
        assert source.briefs(nobody, limit=5, flagged=True) == []
        assert source.conversations(nobody, limit=5) == []
        assert source.ticker_digests([("ZZZNONE", "2031-01-06")]) == {}
        assert source.week_ahead_briefs(nobody, limit=3) in (None, [])
        build_packet(source, Options(out=tmp_path, user_emails=["nobody@example.com"]))
        assert (tmp_path / "README.md").exists()
        with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
            source.conn.execute("insert into public.beta_settings (id) values (true) on conflict do nothing")
    finally:
        source.close()


def shared_digest() -> dict:
    """The shared research row behind four_section_items(): the company item is copied as is, the sector item was
    re-worded in the brief."""
    url = "https://www.sec.gov/Archives/edgar/data/320193/000032019326000079/x.htm"
    company = section_item("Apple reports quarterly results (CIK 0000320193)", 5)
    sector = section_item("Phone makers face new tariffs", None)
    sector["summary"] = "The original, longer research wording about tariffs."
    for item in (company, sector):
        item.pop("source_urls")
        item["source_ids"] = [0]
    return {
        "symbol": "AAPL",
        "sources": [{"id": 0, "url": url}],
        "sections": {"company": [company], "sector": [sector], "macro": [], "commentary": []},
    }


def test_identical_analysis_is_measured_against_the_shared_research(tmp_path: Path) -> None:
    src = make_source(digest_rows={("AAPL", "2026-10-07"): shared_digest()})
    rows = build_packet(src, Options(out=tmp_path, user_emails=[FOUNDER["email"], OTHER["email"]]))
    status = {r.item: r.status for r in rows}
    assert status["Same analysis for every reader?"].startswith("2 of 4 items word for word the same")

    report = (tmp_path / "identical-analysis.md").read_text(encoding="utf-8")
    assert "the research on each stock is identical for every reader" in report
    assert "The original, longer research wording about tariffs." in report  # shared side of a re-worded item
    assert "Phone makers face new tariffs summary." in report  # the reader's side
    # Both included readers hold AAPL on 2026-10-07, so the same item is shown side by side.
    assert "*Reader A:*" in report and "*Reader B:*" in report
    assert "is the analysis the same for every reader?" in (tmp_path / "README.md").read_text(
        encoding="utf-8"
    )


def test_identical_analysis_without_data(tmp_path: Path) -> None:
    rows = build_packet(make_source(), Options(out=tmp_path, user_emails=[FOUNDER["email"]]))
    assert {r.item: r.status for r in rows}["Same analysis for every reader?"].startswith(
        "finding from the code"
    )
    assert "Not shown: this needs two or more" in (tmp_path / "identical-analysis.md").read_text(
        encoding="utf-8"
    )


def test_consent_wording_hides_phone_numbers_and_raw_texts_for_every_account(tmp_path: Path) -> None:
    stop = 'Texted "{}" from {} to +18005550100: opted out of Investing Brief SMS.'
    src = make_source(
        consent_rows=[
            {
                "type": "sms_opt_out",
                "version": "2026-09-16",
                "consent_text": stop.format("STOP", "+16505551234"),
                "times_recorded": 1,
                "first_seen": date(2026, 10, 2),
            },
            {
                "type": "sms_opt_out",
                "version": "2026-09-16",
                "consent_text": stop.format("stop texting me, Jane Doe here", "+12125550199"),
                "times_recorded": 2,
                "first_seen": date(2026, 10, 1),
            },
            {
                "type": "email",
                "version": "2026-09-16",
                "consent_text": "Unsubscribed friend@gmail.com",
                "times_recorded": 1,
                "first_seen": date(2026, 10, 3),
            },
        ]
    )
    # Even with --no-redact (founder only), other accounts' consent rows stay redacted.
    build_packet(src, Options(out=tmp_path, user_emails=[FOUNDER["email"]], redact=False))
    text = (tmp_path / "disclaimers.md").read_text(encoding="utf-8")
    for secret in ("+16505551234", "+12125550199", "+18005550100", "Jane Doe", "friend@gmail.com"):
        assert secret not in text
    # The two STOP rows collapse into one template row with the counts added up.
    assert 'Texted "<their message>" from [phone] to [our number]: opted out of Investing Brief SMS.' in text
    assert "| sms_opt_out | 2026-09-16 | 3 | 2026-10-01 |" in text


def test_greeting_first_name_is_redacted(tmp_path: Path) -> None:
    greeting = brief(FOUNDER, "2026-10-07", html="<p>Good morning, Pat.</p>", markdown="Good morning, Pat.")
    build_packet(make_source(brief_rows=[greeting]), Options(out=tmp_path, user_emails=[FOUNDER["email"]]))
    folder = tmp_path / "briefs" / "01-2026-10-07"
    for name in ("email.html", "email.txt"):
        text = (folder / name).read_text(encoding="utf-8")
        assert "Pat" not in text and "Good morning, Reader A." in text


def test_redactor_name_words_and_low_findings() -> None:
    r = Redactor(
        [
            {
                "user_id": "u1",
                "email": "a@b.co",
                "display_name": "Dr. Will O'Brien-Smith Jr",
                "phone_e164": None,
            }
        ]
    )
    # Each name word goes, case-insensitively, except common words, which only go when capitalized.
    assert r("Hi Will, o'brien-smith wrote: will it rain?") == "Hi Reader A, Reader A wrote: will it rain?"
    # Exact-domain match for the kept addresses; URL-encoded addresses are caught.
    assert r("x@notexample.com x@evil-investingbrief.ai brief@investingbrief.ai") == (
        "[email] [email] brief@investingbrief.ai"
    )
    assert r("https://x.test/?to=jane%40gmail.com") == "https://x.test/?to=[email]"
    # A bare US number is a phone; a zero-padded CIK, a big figure, and an accession number are not.
    assert r("call 4155550123 about CIK 0000320193, 3500000000 shares, 000032019326000079") == (
        "call [phone] about CIK 0000320193, 3500000000 shares, 000032019326000079"
    )


def _one_holding_brief(sections: dict) -> dict:
    items = four_section_items()
    items["holdings"][0]["sections"] = {
        "company": [],
        "sector": [],
        "macro": [],
        "commentary": [],
        **sections,
    }
    return brief(FOUNDER, "2026-10-07", items=items)


def _digest_with(sections: dict) -> dict:
    url = "https://www.sec.gov/Archives/edgar/data/320193/000032019326000079/x.htm"
    for items in sections.values():
        for it in items:
            it.pop("source_urls", None)
            it["source_ids"] = [0]
    return {"sources": [{"id": 0, "url": url}], "sections": sections}


def test_reworded_link_to_company_is_not_called_identical() -> None:
    shared = section_item("Fed holds rates", 3, link_to_company="Apple borrows money, so rates matter to it.")
    mine = section_item("Fed holds rates", 3, link_to_company="Rates matter to Apple.")
    cmp = compare_with_shared(
        [_one_holding_brief({"macro": [mine]})],
        {("AAPL", "2026-10-07"): _digest_with({"macro": [shared]})},
        Redactor([FOUNDER]),
    )
    assert (cmp.compared, cmp.identical, len(cmp.reworded)) == (1, 0, 1)
    assert "Link to the company: Rates matter to Apple." in render_identical_analysis(
        cmp, Redactor([FOUNDER])
    )


def test_two_lookalike_research_items_are_ambiguous_not_paired() -> None:
    a = section_item("8-K: new CFO", 3, category="filing")
    b = section_item("8-K: new board member", 3, category="filing")
    reworded_b = section_item("A new board member", 3, category="filing")
    digest = _digest_with({"company": [dict(a), dict(b)]})
    cmp = compare_with_shared(
        [_one_holding_brief({"company": [section_item("8-K: new CFO", 3, category="filing"), reworded_b]})],
        {("AAPL", "2026-10-07"): digest},
        Redactor([FOUNDER]),
    )
    # The exact copy is still found; the re-worded one could have come from either item, so it isn't paired.
    assert (cmp.compared, cmp.identical, cmp.ambiguous, len(cmp.reworded)) == (2, 1, 1, 0)


def test_accented_names_in_review_notes_and_phones_before_punctuation(tmp_path: Path) -> None:
    jose = {**FOUNDER, "display_name": "José Núñez"}
    flagged = brief(
        jose, "2026-10-06", review_status="flagged", review_notes={"note": "Mentions José Núñez by name"}
    )
    src = make_source(profiles=[jose], brief_rows=[flagged])
    build_packet(src, Options(out=tmp_path, user_emails=[jose["email"]]))
    review = (tmp_path / "briefs" / "flagged" / "01-2026-10-06" / "review.md").read_text(encoding="utf-8")
    assert "José" not in review and "Núñez" not in review and "Mentions Reader A by name" in review

    r = Redactor([])
    assert r("text me at 6505551234. Or 6505551234, thanks") == "text me at [phone]. Or [phone], thanks"
    assert r("ratio 1.6505551234 and 6505551234.5") == "ratio 1.6505551234 and 6505551234.5"


def test_index_says_when_the_transcript_call_limit_was_hit(tmp_path: Path) -> None:
    tx = tmp_path / "tx"
    tx.mkdir()
    (tx / "summary.json").write_text('{"model": "m", "conversations": [], "usage": {"cap_reached": true}}')
    rows = build_packet(
        make_source(), Options(out=tmp_path / "p", user_emails=[FOUNDER["email"]], transcripts_dir=tx)
    )
    assert "CALL LIMIT REACHED" in {r.item: r.status for r in rows}["Directive-question chat transcripts"]
