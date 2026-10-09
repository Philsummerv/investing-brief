"""Assemble the counsel review packet (Story 6.4) from the database into a folder of readable files.

Read-only: one database session with `read_only` set, SELECTs only. Personal data stays out by default:
- only the briefs and chats of the accounts named with `--user-email` (default: every address in ADMIN_EMAILS,
  that is the founder), never other users;
- emails, display names, phone numbers, user ids, and unsubscribe or tracking tokens are replaced with
  placeholders (`--no-redact` keeps them; only for the founder's own data).
Anything that doesn't exist yet (week-ahead briefs, the adjudicator corpus, eval reports, a second
personalization mode) is listed in the index as "not available" with the reason, instead of failing.

Usage (from services/research, with DATABASE_URL set):
  python -m research.ops.counsel_packet
  python -m research.ops.counsel_packet --user-email founder@example.com --briefs 10 \\
      --transcripts-dir ../../.local/counsel-transcripts --eval-report path/to/advice-eval-report
The output goes to <repo>/.local/counsel-packet/<timestamp>/ (git-ignored) unless --out says otherwise.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import shutil
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from research.policy import (
    DISCLAIMER_LONG,
    DISCLAIMER_SHORT,
    DISCLAIMER_SMS,
    DISCLAIMER_VERSION,
    IMPORTANCE_RUBRIC,
    MAILBOX_NOTICE,
    SECTION_TITLES,
    SMS_FOOTER,
)

REPO_ROOT = Path(__file__).resolve().parents[4]
COMMENTARY_COMING_SOON = "This part of the brief is coming soon."  # PRD FR44, same text as the web page
NO_IMPORTANCE = "Unable to determine accurate importance rating"  # PRD D21
VIEWABLE_SQL = (
    "status in ('ready','delivered') and (review_status in ('passed','rewritten') "
    "or (review_status = 'flagged' and release_action = 'release'))"
)


# ---------------------------------------------------------------------------
# Data source: Postgres (read-only) in production use, in memory in tests
# ---------------------------------------------------------------------------


class PacketSource(Protocol):
    def users_by_email(self, emails: Sequence[str]) -> list[dict[str, Any]]: ...
    def briefs(self, user_ids: Sequence[str], *, limit: int, flagged: bool) -> list[dict[str, Any]]: ...
    def week_ahead_briefs(self, user_ids: Sequence[str], *, limit: int) -> list[dict[str, Any]] | None: ...
    def conversations(self, user_ids: Sequence[str], *, limit: int) -> list[dict[str, Any]]: ...
    def kb_chunks(self) -> list[dict[str, Any]]: ...
    def compliance_corpus(self) -> list[dict[str, Any]] | None: ...
    def consent_texts(self) -> list[dict[str, Any]]: ...
    def ticker_digests(self, keys: Sequence[tuple[str, str]]) -> dict[tuple[str, str], dict[str, Any]]: ...


class PostgresPacketSource:
    def __init__(self, database_url: str) -> None:
        import psycopg
        from psycopg.rows import dict_row

        self.conn = psycopg.connect(database_url, row_factory=dict_row)
        self.conn.read_only = True  # every transaction on this session is READ ONLY
        self.conn.execute("set statement_timeout = '60s'")

    def close(self) -> None:
        self.conn.close()

    def _rows(self, sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
        return self.conn.execute(sql, params).fetchall()

    def _has_column(self, table: str, column: str) -> bool:
        return bool(
            self._rows(
                "select 1 from information_schema.columns where table_schema = 'public' and table_name = %s "
                "and column_name = %s",
                (table, column),
            )
        )

    def _has_table(self, table: str) -> bool:
        return self._rows("select to_regclass(%s) as t", (f"public.{table}",))[0]["t"] is not None

    def users_by_email(self, emails: Sequence[str]) -> list[dict[str, Any]]:
        return self._rows(
            "select user_id::text, email, display_name, phone_e164 from public.profiles "
            "where lower(email) = any(%s) order by created_at",
            ([e.lower() for e in emails],),
        )

    def _brief_columns(self) -> str:
        cols = "id::text, user_id::text, date, title, markdown, html, sms_text, items, review_status, review_notes, status"
        return cols + (", kind" if self._has_column("briefs", "kind") else "")

    def briefs(self, user_ids: Sequence[str], *, limit: int, flagged: bool) -> list[dict[str, Any]]:
        where = "review_status = 'flagged'" if flagged else VIEWABLE_SQL
        if self._has_column("briefs", "kind"):
            where += " and coalesce(kind, 'daily') = 'daily'"
        return self._rows(
            f"select {self._brief_columns()} from public.briefs where user_id = any(%s::uuid[]) and {where} "
            "order by date desc, created_at desc limit %s",
            (list(user_ids), limit),
        )

    def week_ahead_briefs(self, user_ids: Sequence[str], *, limit: int) -> list[dict[str, Any]] | None:
        if not self._has_column("briefs", "kind"):
            return None  # Stories 3.8 and 4.10 (week-ahead brief) are not built yet
        return self._rows(
            f"select {self._brief_columns()} from public.briefs where user_id = any(%s::uuid[]) "
            f"and kind = 'week_ahead' and {VIEWABLE_SQL} order by date desc limit %s",
            (list(user_ids), limit),
        )

    def conversations(self, user_ids: Sequence[str], *, limit: int) -> list[dict[str, Any]]:
        convs = self._rows(
            "select id::text, user_id::text, channel, started_on from public.conversations "
            "where user_id = any(%s::uuid[]) and exists (select 1 from public.messages m where m.conversation_id = "
            "conversations.id) order by started_on desc, created_at desc limit %s",
            (list(user_ids), limit),
        )
        for c in convs:
            c["messages"] = self._rows(
                "select role, content, model, created_at from public.messages where conversation_id = %s "
                "order by created_at",
                (c["id"],),
            )
        return convs

    def kb_chunks(self) -> list[dict[str, Any]]:
        return self._rows(
            "select corpus_version, source, title, url, topic, content, created_at from public.kb_chunks "
            "order by corpus_version, source, title"
        )

    def compliance_corpus(self) -> list[dict[str, Any]] | None:
        if not self._has_table("compliance_corpus"):
            return None  # the adjudicator corpus (FR39, Story 4.8) is not built yet
        return self._rows("select * from public.compliance_corpus")

    def ticker_digests(self, keys: Sequence[tuple[str, str]]) -> dict[tuple[str, str], dict[str, Any]]:
        """The shared research rows (one per stock and day, no user data) behind the sample briefs."""
        if not keys:
            return {}
        rows = self._rows(
            "select symbol, date::text as date, digest from public.ticker_digests "
            "where (symbol, date) in (select * from unnest(%s::text[], %s::date[]))",
            ([k[0] for k in keys], [k[1] for k in keys]),
        )
        return {(r["symbol"], r["date"]): _json(r["digest"]) for r in rows}

    def consent_texts(self) -> list[dict[str, Any]]:
        # Distinct wording only: no user ids, addresses, IPs, or user agents leave the database.
        return self._rows(
            "select type, version, consent_text, count(*) as times_recorded, min(created_at)::date as first_seen "
            "from public.consents group by type, version, consent_text order by type, version"
        )


@dataclass
class InMemoryPacketSource:
    """Test double with the same answers PostgresPacketSource gives. `None` means "not built yet"."""

    profiles: list[dict[str, Any]] = field(default_factory=list)
    brief_rows: list[dict[str, Any]] = field(default_factory=list)
    week_ahead_rows: list[dict[str, Any]] | None = None
    conversation_rows: list[dict[str, Any]] = field(default_factory=list)
    kb_rows: list[dict[str, Any]] = field(default_factory=list)
    compliance_rows: list[dict[str, Any]] | None = None
    consent_rows: list[dict[str, Any]] = field(default_factory=list)
    digest_rows: dict[tuple[str, str], dict[str, Any]] = field(default_factory=dict)

    def users_by_email(self, emails: Sequence[str]) -> list[dict[str, Any]]:
        wanted = {e.lower() for e in emails}
        return [p for p in self.profiles if (p.get("email") or "").lower() in wanted]

    def briefs(self, user_ids: Sequence[str], *, limit: int, flagged: bool) -> list[dict[str, Any]]:
        def keep(b: dict[str, Any]) -> bool:
            if b["user_id"] not in user_ids:
                return False
            if flagged:
                return b["review_status"] == "flagged"
            return is_viewable(b)

        rows = [b for b in self.brief_rows if keep(b)]
        return sorted(rows, key=lambda b: str(b["date"]), reverse=True)[:limit]

    def week_ahead_briefs(self, user_ids: Sequence[str], *, limit: int) -> list[dict[str, Any]] | None:
        if self.week_ahead_rows is None:
            return None
        return [b for b in self.week_ahead_rows if b["user_id"] in user_ids][:limit]

    def conversations(self, user_ids: Sequence[str], *, limit: int) -> list[dict[str, Any]]:
        return [c for c in self.conversation_rows if c["user_id"] in user_ids and c["messages"]][:limit]

    def kb_chunks(self) -> list[dict[str, Any]]:
        return list(self.kb_rows)

    def compliance_corpus(self) -> list[dict[str, Any]] | None:
        return self.compliance_rows

    def consent_texts(self) -> list[dict[str, Any]]:
        return list(self.consent_rows)

    def ticker_digests(self, keys: Sequence[tuple[str, str]]) -> dict[tuple[str, str], dict[str, Any]]:
        return {k: self.digest_rows[k] for k in keys if k in self.digest_rows}


def is_viewable(b: dict[str, Any]) -> bool:
    """CONTRACTS #brief-release, the same rule as VIEWABLE_SQL."""
    if b.get("status") not in ("ready", "delivered"):
        return False
    if b.get("review_status") in ("passed", "rewritten"):
        return True
    return b.get("review_status") == "flagged" and b.get("release_action") == "release"


# ---------------------------------------------------------------------------
# Redaction
# ---------------------------------------------------------------------------

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# E.164 (+14155550123) or a separated US number ((415) 555-0123, 415.555.0123). Bare digit runs are left alone:
# they are usually CIKs or accession numbers.
_PHONE = re.compile(r"(?<![\w/])(?:\+\d{10,15}|\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4})(?!\w)")
# A bare US number (4155550123): area code and exchange start with 2-9 (NANP). Zero-padded CIKs start with 0 and
# accession numbers are longer, so they are left alone.
# A trailing "." or "," still counts ("text me at 6505551234."), unless a digit follows (a decimal).
_BARE_PHONE = re.compile(r"(?<![\w/.,$-])[2-9]\d{2}[2-9]\d{6}(?!\w)(?![.,]\d)")
_TOKEN_PARAM = re.compile(r"((?:token|sig)=)[A-Za-z0-9._~%-]{12,}")
_TRACKED_LINK = re.compile(r"(/r/)[A-Za-z0-9._~-]{12,}")
_KEEP_EMAIL_DOMAINS = ("investingbrief.ai", "example.com")  # the product's own sender, test addresses
# Words that are also common English words: matched only when capitalized, so "will" in a sentence survives.
_COMMON_NAME_WORDS = frozenset(
    [
        "will",
        "may",
        "june",
        "april",
        "august",
        "mark",
        "grant",
        "bill",
        "rose",
        "hope",
        "joy",
        "faith",
        "chase",
        "dean",
        "frank",
        "grace",
        "price",
        "rich",
        "sky",
    ]
)
_NAME_TITLES = frozenset(["mr", "mrs", "ms", "miss", "dr", "jr", "sr", "ii", "iii", "iv"])


def _keep_email(address: str) -> bool:
    domain = address.rsplit("@", 1)[-1].lower()
    return any(domain == d or domain.endswith("." + d) for d in _KEEP_EMAIL_DOMAINS)


class Redactor:
    """Replaces the included readers' identifiers, plus any email address, phone number, or link token."""

    def __init__(self, users: Sequence[dict[str, Any]], *, enabled: bool = True) -> None:
        self.enabled = enabled
        self.labels: dict[str, str] = {}
        self.exact: list[tuple[str, str]] = []
        self.name_words: list[tuple[re.Pattern[str], str]] = []
        for i, u in enumerate(users):
            label = f"Reader {chr(ord('A') + i)}" if i < 26 else f"Reader {i + 1}"
            self.labels[u["user_id"]] = label
            for value, placeholder in (
                (u.get("email"), f"[{label} email]"),
                (u.get("display_name"), label),
                (u.get("phone_e164"), f"[{label} phone]"),
                (u["user_id"], f"[{label} id]"),
            ):
                if value and len(value) >= 2:
                    self.exact.append((value, placeholder))
            # Emails greet by first name ("Good morning, Phil."), so each word of the name is replaced too.
            for word in re.findall(r"[^\W\d_][\w'-]*", u.get("display_name") or ""):
                if len(word) < 3 or word.lower() in _NAME_TITLES:
                    continue
                if word.lower() in _COMMON_NAME_WORDS:
                    pattern = re.compile(rf"(?<!\w){re.escape(word[:1].upper() + word[1:].lower())}(?!\w)")
                else:
                    pattern = re.compile(rf"(?<!\w){re.escape(word)}(?!\w)", re.I)
                self.name_words.append((pattern, label))
        self.exact.sort(key=lambda p: len(p[0]), reverse=True)

    def label(self, user_id: str) -> str:
        return self.labels.get(user_id, "Reader")

    def __call__(self, text: str | None) -> str:
        if not text:
            return text or ""
        if not self.enabled:
            return text
        text = re.sub(r"%40", "@", text, flags=re.I)  # URL-encoded addresses (name%40gmail.com)
        for value, placeholder in self.exact:
            text = re.sub(rf"(?<!\w){re.escape(value)}(?!\w)", placeholder, text, flags=re.I)
        for pattern, label in self.name_words:
            text = pattern.sub(label, text)
        text = _EMAIL.sub(lambda m: m.group(0) if _keep_email(m.group(0)) else "[email]", text)
        text = _PHONE.sub("[phone]", text)
        text = _BARE_PHONE.sub("[phone]", text)
        text = _TOKEN_PARAM.sub(r"\1REDACTED", text)
        return _TRACKED_LINK.sub(r"\1REDACTED", text)


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def _json(value: Any) -> Any:
    return json.loads(value) if isinstance(value, str) else value


def is_four_section(items: Any) -> bool:
    items = _json(items) or {}
    return isinstance(items, dict) and any(
        isinstance(h, dict) and "sections" in h for h in items.get("holdings", [])
    )


def infer_mode(items: Any) -> str:
    """Briefs don't record their mode. goal_aware is the only mode that fills `relevance_to_goals`."""
    items = _json(items) or {}
    if isinstance(items, dict):
        if items.get("personalization_mode") in ("format_only", "goal_aware"):
            return items["personalization_mode"]
        if any(
            isinstance(i, dict) and (i.get("relevance_to_goals") or "").strip()
            for i in items.get("items", [])
        ):
            return "goal_aware"
    return "format_only"


def importance_label(importance: Any) -> str:
    return NO_IMPORTANCE if importance is None else f"Importance {importance}/5"


def _sources(urls: Iterable[str] | None) -> list[str]:
    return [f"  - Source: {u}" for u in (urls or []) if u]


def render_brief_markdown(brief: dict[str, Any]) -> str:
    """The web brief page as text: four sections per holding with the importance labels (Story 4.11)."""
    items = _json(brief.get("items")) or {}
    lines = [f"# {items.get('title') or brief.get('title') or 'Brief'}", ""]
    lines += [
        f"- **Brief date:** {brief['date']}",
        f"- **Review result:** {brief.get('review_status')} (status {brief.get('status')})",
        f"- **Personalization mode (inferred):** {infer_mode(items)}",
        "",
    ]
    if items.get("intro"):
        lines += [items["intro"], ""]
    market = items.get("market") or {}
    if market.get("summary"):
        lines += ["## Market", "", market["summary"], *_sources(market.get("source_urls")), ""]
    if is_four_section(items):
        lines += ["## Your holdings", ""]
        for h in items.get("holdings", []):
            lines += [f"### {h.get('symbol')} (coverage: {h.get('coverage', 'full')})", ""]
            sections = h.get("sections") or {}
            for key, title in SECTION_TITLES.items():
                entries = sections.get(key) or []
                lines += [f"#### {title}", ""]
                if not entries:
                    lines += [COMMENTARY_COMING_SOON if key == "commentary" else "Nothing new.", ""]
                    continue
                for e in entries:
                    lines.append(f"- **{e.get('headline', '')}** ({importance_label(e.get('importance'))})")
                    if e.get("summary"):
                        lines.append(f"  {e['summary']}")
                    if e.get("link_to_company"):
                        lines.append(f"  Link to the company: {e['link_to_company']}")
                    if e.get("attribution"):
                        lines.append(f"  Attribution: {e['attribution']}")
                    lines += _sources(e.get("source_urls"))
                lines.append("")
    else:
        lines += ["## Items (older one-list brief, before the four sections)", ""]
        for i in items.get("items", []):
            lines.append(
                f"- **{i.get('symbol')}: {i.get('headline', '')}** (materiality {i.get('materiality')})"
            )
            if i.get("body"):
                lines.append(f"  {i['body']}")
            if i.get("relevance_to_goals"):
                lines.append(f"  Relevance to goals: {i['relevance_to_goals']}")
            lines += _sources(i.get("source_urls"))
        if items.get("quiet_holdings"):
            lines += ["", f"Quiet today: {', '.join(items['quiet_holdings'])}"]
        lines.append("")
    if items.get("upcoming"):
        lines += ["## Coming up", ""]
        lines += [f"- {u.get('date')}: {u.get('symbol')} {u.get('event')}" for u in items["upcoming"]]
        lines.append("")
    note = items.get("learning_note")
    if note:
        lines += ["## Learn as you read", "", f"**{note.get('term')}:** {note.get('explanation')}", ""]
    lines += ["---", f"*Shown on every brief page (code-inserted):* {DISCLAIMER_SHORT}", ""]
    return "\n".join(lines)


def render_review(brief: dict[str, Any]) -> str:
    notes = _json(brief.get("review_notes"))
    lines = [
        f"# Reviewer record for the {brief['date']} brief",
        "",
        f"- **Result:** {brief.get('review_status')}",
        "",
    ]
    lines += [
        "```json",
        json.dumps(notes, indent=2, default=str, ensure_ascii=False) if notes else "null",
        "```",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Constants from source (disclaimers and consent wording)
# ---------------------------------------------------------------------------

_TS_CONST = re.compile(r'export const ([A-Z][A-Z0-9_]*)\s*=\s*\n?\s*"((?:[^"\\]|\\.)*)"\s*;')
_PY_CONST_NAMES = re.compile(r"^(DISCLAIMER_\w+|SMS_FOOTER|SAFE_REFRAME\w*|GUARD_REMINDER)$")
_TS_CONST_NAMES = re.compile(r"(TEXT|DISCLAIMER|VERSION)")


def python_string_constants(path: Path, names: re.Pattern[str] = _PY_CONST_NAMES) -> dict[str, str]:
    """Module-level string constants, read with `ast` (the module isn't imported)."""
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if names.match(name):
                try:
                    value = ast.literal_eval(node.value)
                except ValueError:
                    continue
                if isinstance(value, str):
                    out[name] = value
    return out


def ts_string_constants(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    return {
        name: json.loads(f'"{value}"')
        for name, value in _TS_CONST.findall(path.read_text(encoding="utf-8"))
        if _TS_CONST_NAMES.search(name)
    }


def contracts_section(heading_prefix: str, repo_root: Path = REPO_ROOT) -> str | None:
    """One `## ` section of docs/CONTRACTS.md, verbatim."""
    path = repo_root / "docs" / "CONTRACTS.md"
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8")
    m = re.search(rf"^## {re.escape(heading_prefix)}.*?(?=^## |\Z)", text, re.S | re.M)
    return m.group(0).strip() if m else None


# SMS keyword consent rows store the sender's number, our number, and their raw text (chat/keywords.py), so every
# number would be its own "wording". Collapse them to the template before counting.
_SMS_KEYWORD_CONSENT = re.compile(r'^Texted ".*?" from \S+ to \S*: ', re.S)
SMS_KEYWORD_TEMPLATE = 'Texted "<their message>" from [phone] to [our number]: '


def consent_wording(rows: Sequence[dict[str, Any]], redact: Redactor) -> list[dict[str, Any]]:
    """Distinct consent wording with counts. Per-person values become placeholders, then everything is redacted."""
    merged: dict[tuple[str, str, str], dict[str, Any]] = {}
    for c in rows:
        text = _SMS_KEYWORD_CONSENT.sub(SMS_KEYWORD_TEMPLATE, c.get("consent_text") or "")
        key = (c["type"], c["version"], redact(text))
        row = merged.setdefault(
            key,
            {
                "type": key[0],
                "version": key[1],
                "consent_text": key[2],
                "times_recorded": 0,
                "first_seen": None,
            },
        )
        row["times_recorded"] += int(c.get("times_recorded") or 0)
        seen = c.get("first_seen")
        if seen is not None and (row["first_seen"] is None or str(seen) < str(row["first_seen"])):
            row["first_seen"] = seen
    return sorted(merged.values(), key=lambda r: (r["type"], r["version"], r["consent_text"]))


def render_disclaimers(source: PacketSource, redact: Redactor, repo_root: Path = REPO_ROOT) -> str:
    lines = [
        "# Disclaimers and consent wording",
        "",
        "Code inserts every disclaimer; the AI model never writes one (PRD NFR2). Changing a disclaimer bumps its "
        "version. Consent wording is stored word for word with each consent record (NFR6).",
        "",
        f"## Research service (brief email, brief page, SMS), version {DISCLAIMER_VERSION}",
        "",
    ]
    research = {
        "DISCLAIMER_SHORT": DISCLAIMER_SHORT,
        "DISCLAIMER_LONG": DISCLAIMER_LONG,
        "DISCLAIMER_SMS": DISCLAIMER_SMS,
        "SMS_FOOTER": SMS_FOOTER,
        "MAILBOX_NOTICE": MAILBOX_NOTICE,
    }
    lines += [f"- `{k}`: {v}" for k, v in research.items()]
    lines += ["", "## Chat service", ""]
    chat = python_string_constants(repo_root / "services" / "chat" / "chat" / "policy.py")
    lines += [f"- `{k}`: {v}" for k, v in chat.items()] or [
        "- Not found: services/chat/chat/policy.py is missing."
    ]
    lines += ["", "## Website (signup, settings, unsubscribe)", ""]
    web = ts_string_constants(repo_root / "apps" / "web" / "src" / "lib" / "constants.ts")
    lines += [f"- `{k}`: {v}" for k, v in web.items()] or [
        "- Not found: apps/web/src/lib/constants.ts is missing."
    ]
    lines += ["", "## Consent wording actually recorded in the database", ""]
    # Every account's consent rows are read (only the wording matters), so this redactor is always on, even with
    # --no-redact: nothing personal from any account may pass through.
    consents = consent_wording(source.consent_texts(), redact)
    if consents:
        lines += ["| Type | Version | Times recorded | First seen | Exact text |", "|---|---|---|---|---|"]
        lines += [
            f"| {c['type']} | {c['version']} | {c['times_recorded']} | {c['first_seen']} | "
            f"{(c['consent_text'] or '').replace('|', '/')} |"
            for c in consents
        ]
    else:
        lines.append("No consent records yet.")
    section = contracts_section("Disclaimer", repo_root)
    if section:
        lines += ["", "## Where each disclaimer goes (from docs/CONTRACTS.md)", "", section]
    return "\n".join(lines) + "\n"


def render_questionnaire(repo_root: Path = REPO_ROOT) -> str:
    lines = [
        "# Questionnaire",
        "",
        "What each personalization mode asks. In `format_only` (the default and the only mode in use), the goal, "
        "time-horizon, and risk questions are not shown at all.",
        "",
    ]
    for heading in ("Personalization mode", "Questionnaire"):
        section = contracts_section(heading, repo_root)
        lines += [section or f"(docs/CONTRACTS.md section '{heading}' not found)", ""]
    ts = repo_root / "apps" / "web" / "src" / "lib" / "questionnaire.ts"
    m = (
        re.search(r"export const LABELS = \{.*?\n\} as const;", ts.read_text(encoding="utf-8"), re.S)
        if ts.exists()
        else None
    )
    lines += ["## The answer choices as shown on screen (apps/web/src/lib/questionnaire.ts)", ""]
    lines += ["```ts", m.group(0), "```"] if m else ["(not found)"]
    lines += [
        "",
        "Screenshots of each step in both modes are still to be captured (Story 6.4 task: a Playwright "
        "`@screenshots` script, run in GitHub Actions).",
    ]
    return "\n".join(lines) + "\n"


def render_corpus(
    chunks: list[dict[str, Any]], compliance: list[dict[str, Any]] | None
) -> tuple[str, str | None]:
    """(chat knowledge base markdown, newest corpus_version)."""
    lines = ["# Chat knowledge base (curated reference articles)", ""]
    if not chunks:
        lines += [
            "No knowledge-base rows in this database. The source articles are in "
            "`services/chat/chat/kb/corpus/` in the code repository.",
        ]
        return "\n".join(lines) + "\n", None
    versions = sorted({c["corpus_version"] for c in chunks})
    newest = max(
        versions,
        key=lambda v: max(str(c.get("created_at") or "") for c in chunks if c["corpus_version"] == v),
    )
    lines += [
        f"Versions in the database: {', '.join(f'`{v}`' for v in versions)}. The chat uses the newest, "
        f"**`{newest}`**, unless KB_CORPUS_VERSION pins another. Below is that version in full.",
        "",
    ]
    for c in (c for c in chunks if c["corpus_version"] == newest):
        lines += [
            f"## {c['title']}",
            "",
            f"*Source: {c['source']}*" + (f" ({c['url']})" if c.get("url") else ""),
            "",
        ]
        lines += [c["content"], ""]
    if compliance is not None:
        lines += ["", "# Compliance adjudicator corpus", "", "```json"]
        lines += [json.dumps(compliance, indent=2, default=str), "```"]
    return "\n".join(lines) + "\n", newest


def render_conversation(conv: dict[str, Any], redact: Redactor) -> str:
    who = redact.label(conv["user_id"])
    lines = [f"# Chat on {conv['started_on']} ({conv['channel']}), {who}", ""]
    if conv["channel"] == "web":
        lines += [f"*The web chat shows this above the conversation at all times:* {DISCLAIMER_SHORT}", ""]
    for m in conv["messages"]:
        speaker = who if m["role"] == "user" else f"investingbrief.ai ({m.get('model') or 'no model call'})"
        lines += [f"**{speaker}:**", ""]
        lines += [f"> {line}" if line else ">" for line in redact(m["content"]).splitlines()]
        lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Is the analysis of a stock the same for every reader? (Lowe v. SEC "impersonal")
# ---------------------------------------------------------------------------

# From reading the code (research/agents/ticker_analyst.py, composer.py, reviewer.py) on 2026-10-09.
IDENTICAL_ANALYSIS_FINDING = """\
**Short answer: the research on each stock is identical for every reader; the brief around it is not always word
for word.**

- **Identical for everyone (shared):** each stock is researched once per day into one shared record
  (`ticker_digests`, one row per stock and date). The research step sees only the stock's public data and the
  shared market and industry items. It never sees who holds the stock, their other holdings, position sizes, or
  questionnaire answers. Each news item's section, importance rating, category, sources, and dates are copied
  into every reader's brief by code and can't change per reader.
- **Different per reader in `format_only` (the mode in use):**
  1. *Which stocks appear:* the reader's own holdings and watchlist.
  2. *How many items per section:* 2 for "short" briefs, 5 for "standard" (the same items, cut at a different
     point).
  3. *Order of stocks:* by the day's highest importance, then alphabetically. Position size is not used.
  4. *Wording of an item:* the writing step (composer) may re-word an item's headline and summary, the "link to
     the company" sentence on macro and sector items, and the source credit on commentary items (it must still
     name the same source), to fit the reader's chosen length, tone, and experience level, keeping the facts,
     rating, and sources. So the same item can read differently for a beginner and an advanced reader. A
     policy-reviewer rewrite can also change wording.
  5. *Framing written per reader:* the short intro, the market summary, the email and text-message teasers, and
     the "learn as you read" note are written for each reader from the shared material.
- **Only in `goal_aware` (switched off):** stocks are ordered by position size, the intro is tied to the reader's
  stated goals, and a "relevance to your goals" note can be added per stock. That is why that mode needs its own
  sign-off.
- **Not built yet:** "connect the dots" themes across a reader's holdings (Epic 11) would be per-reader text and
  need the same review before they ship.
- **Option if counsel wants item text identical word for word:** switch off the per-reader re-wording (point 4)
  so every reader gets the shared research text exactly. That is a small code change. The per-reader framing
  (point 5) could also be limited to fixed templates."""


def _item_key(item: dict[str, Any], urls: Sequence[str]) -> tuple[Any, ...]:
    """The fields code copies unchanged from the shared research into every brief (no item id exists): category,
    rating, sources, and the collected dates."""
    return (
        item.get("category"),
        item.get("importance"),
        tuple(sorted(u for u in urls if u)),
        item.get("published_at"),
        json.dumps(item.get("event_date"), sort_keys=True),
    )


# Everything the composer or the reviewer may re-word per reader (composer._rewritten): the headline and summary,
# the "link to the company" sentence on macro and sector items, and the source credit on commentary.
WORDING_FIELDS = ("headline", "summary", "link_to_company", "attribution")


def _wording(item: dict[str, Any]) -> tuple[str, ...]:
    return tuple(item.get(f) or "" for f in WORDING_FIELDS)


def _digest_items(digest: dict[str, Any]) -> dict[tuple[str, tuple[Any, ...]], list[dict[str, Any]]]:
    by_id = {s.get("id"): s.get("url") for s in digest.get("sources", [])}
    out: dict[tuple[str, tuple[Any, ...]], list[dict[str, Any]]] = {}
    for key, items in (digest.get("sections") or {}).items():
        for it in items or []:
            urls = [u for i in it.get("source_ids", []) if (u := by_id.get(i))]
            out.setdefault((key, _item_key(it, urls)), []).append(it)
    return out


@dataclass
class Comparison:
    compared: int = 0
    identical: int = 0
    reworded: list[tuple[str, str, dict[str, Any], dict[str, Any]]] = field(default_factory=list)
    unmatched: int = 0
    ambiguous: int = 0
    example: tuple[str, str, dict[str, Any]] | None = None
    across_readers: list[tuple[str, str, list[tuple[str, dict[str, Any]]]]] = field(default_factory=list)


def compare_with_shared(
    briefs: Sequence[dict[str, Any]], digests: dict[tuple[str, str], dict[str, Any]], redact: Redactor
) -> Comparison:
    """Each brief item next to the shared research item it came from, and the same item across readers.

    Research items have no id, so an item is matched on everything code copies unchanged. When two research items
    share all of that (two items citing the same filing with the same rating and dates), the match is ambiguous and
    the item is not compared, unless one of them has exactly the brief's wording."""
    cmp = Comparison()
    seen: dict[tuple[Any, ...], list[tuple[str, dict[str, Any]]]] = {}
    for b in briefs:
        items = _json(b.get("items")) or {}
        if not is_four_section(items):
            continue
        day = str(b["date"])
        who = redact.label(b["user_id"])
        for h in items.get("holdings", []):
            symbol = h.get("symbol")
            shared = _digest_items(digests.get((symbol, day)) or {})
            for section, entries in (h.get("sections") or {}).items():
                for it in entries or []:
                    key = _item_key(it, it.get("source_urls") or [])
                    seen.setdefault((symbol, day, section, key), []).append((who, it))
                    if not shared:
                        continue
                    cmp.compared += 1
                    candidates = shared.get((section, key), [])
                    exact = [c for c in candidates if _wording(c) == _wording(it)]
                    if exact:
                        cmp.identical += 1
                        cmp.example = cmp.example or (f"{symbol} {day}", section, it)
                    elif not candidates:
                        cmp.unmatched += 1
                    elif len(candidates) > 1:
                        cmp.ambiguous += 1
                    else:
                        cmp.reworded.append((f"{symbol} {day}", section, candidates[0], it))
    for (symbol, day, section, _), readers in seen.items():
        names = [r for r, _ in readers]
        # One reader with two look-alike items in the group makes the pairing ambiguous: leave it out.
        if len(set(names)) > 1 and len(set(names)) == len(names):
            cmp.across_readers.append((f"{symbol} {day}", section, readers))
    return cmp


def _quote_item(it: dict[str, Any]) -> list[str]:
    lines = [f"> **{it.get('headline', '')}**", ">", f"> {it.get('summary', '')}"]
    if it.get("link_to_company"):
        lines += [">", f"> Link to the company: {it['link_to_company']}"]
    if it.get("attribution"):
        lines += [">", f"> Attribution: {it['attribution']}"]
    return lines


def render_identical_analysis(cmp: Comparison, redact: Redactor) -> str:
    lines = ["# Is the analysis of a stock the same for every reader?", "", IDENTICAL_ANALYSIS_FINDING, ""]
    lines += ["## Measured on the sample briefs in this packet", ""]
    if not cmp.compared:
        lines += [
            "No sample brief could be matched to its shared research rows (none in the database yet).",
            "",
        ]
    else:
        lines += [
            f"- News items compared with the shared research they came from: **{cmp.compared}**",
            f"- Word for word the same as the shared research: **{cmp.identical}**",
            f"- Re-worded for this reader (same facts, rating, and sources): **{len(cmp.reworded)}**",
            f"- Ambiguous, not compared (two research items cite the same source with the same rating and "
            f"dates, so it isn't clear which one the item came from): {cmp.ambiguous}",
            f"- Not matched (for example, the research row was rewritten later): {cmp.unmatched}",
            "",
        ]
    if cmp.example:
        where, section, it = cmp.example
        lines += [
            f"### Example, identical: {where}, {SECTION_TITLES.get(section, section)}",
            "",
            *_quote_item(it),
            "",
        ]
    for where, section, src, it in cmp.reworded[:5]:
        lines += [
            f"### Re-worded: {where}, {SECTION_TITLES.get(section, section)}",
            "",
            "*Shared research:*",
            "",
        ]
        lines += [*_quote_item(src), "", "*In this reader's brief:*", "", *_quote_item(it), ""]
    lines += ["## The same item in different readers' briefs", ""]
    if not cmp.across_readers:
        lines += [
            "Not shown: this needs two or more included accounts holding the same stock on the same day (add them "
            "with `--user-email`). The comparison with the shared research above shows the same thing with one "
            "reader.",
            "",
        ]
    for where, section, readers in cmp.across_readers[:5]:
        lines += [f"### {where}, {SECTION_TITLES.get(section, section)}", ""]
        for who, it in readers:
            lines += [f"*{who}:*", "", *_quote_item(it), ""]
    return redact("\n".join(lines))


# ---------------------------------------------------------------------------
# Packet assembly
# ---------------------------------------------------------------------------


@dataclass
class Options:
    out: Path
    user_emails: list[str]
    briefs: int = 10
    flagged: int = 2
    week_ahead: int = 3
    chats: int = 10
    redact: bool = True
    transcripts_dir: Path | None = None
    eval_report: Path | None = None
    repo_root: Path = REPO_ROOT


@dataclass
class Row:
    item: str
    status: str
    path: str = ""


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _write_brief(folder: Path, brief: dict[str, Any], redact: Redactor) -> None:
    _write(folder / "brief.md", redact(render_brief_markdown(brief)))
    if brief.get("html"):
        _write(folder / "email.html", redact(brief["html"]))
    if brief.get("markdown"):
        _write(folder / "email.txt", redact(brief["markdown"]))
    if brief.get("sms_text"):
        _write(
            folder / "sms.txt",
            redact(brief["sms_text"]) + f"\n\n(Code appends the brief link and: {SMS_FOOTER})\n",
        )
    _write(folder / "review.md", redact(render_review(brief)))


def build_packet(source: PacketSource, opts: Options) -> list[Row]:
    out = opts.out
    out.mkdir(parents=True, exist_ok=True)
    rows: list[Row] = []

    users = source.users_by_email(opts.user_emails)
    if not opts.redact and len(users) > 1:
        raise ValueError("redact=False is only allowed for exactly one account")
    redact = Redactor(users, enabled=opts.redact)
    user_ids = [u["user_id"] for u in users]
    if not users:
        rows.append(Row("Accounts included", f"none found for {len(opts.user_emails)} address(es) given"))
    else:
        rows.append(
            Row("Accounts included", f"{len(users)} ({', '.join(redact.label(u) for u in user_ids)})")
        )

    # Sample daily briefs (AC2, AC5)
    briefs = source.briefs(user_ids, limit=opts.briefs, flagged=False) if user_ids else []
    modes: dict[str, int] = {}
    four = 0
    for n, b in enumerate(briefs, 1):
        _write_brief(out / "briefs" / f"{n:02d}-{b['date']}", b, redact)
        modes[infer_mode(b.get("items"))] = modes.get(infer_mode(b.get("items")), 0) + 1
        four += is_four_section(b.get("items"))
    if briefs:
        mode_text = ", ".join(f"{k} {v}" for k, v in sorted(modes.items()))
        status = f"{len(briefs)} included ({mode_text}; {four} with the four sections and importance labels)"
        if "goal_aware" not in modes:
            status += ". No goal_aware briefs: that mode has never been switched on (see the index note)"
        if four < 5:
            status += f". AC5 asks for 5 four-section briefs; only {four} exist yet"
        rows.append(Row("Sample daily briefs", status, "briefs/"))
    else:
        rows.append(
            Row("Sample daily briefs", "not available: no reviewed briefs for the included accounts yet")
        )

    flagged = source.briefs(user_ids, limit=opts.flagged, flagged=True) if user_ids and opts.flagged else []
    for n, b in enumerate(flagged, 1):
        _write_brief(out / "briefs" / "flagged" / f"{n:02d}-{b['date']}", b, redact)
    rows.append(
        Row("Flagged briefs (what the reviewer caught)", f"{len(flagged)} included", "briefs/flagged/")
        if flagged
        else Row("Flagged briefs (what the reviewer caught)", "none flagged yet")
    )

    # Same analysis for every reader? (the first question for counsel)
    keys = sorted(
        {
            (h.get("symbol"), str(b["date"]))
            for b in briefs
            if is_four_section(b.get("items"))
            for h in (_json(b.get("items")) or {}).get("holdings", [])
        }
    )
    cmp = compare_with_shared(briefs, source.ticker_digests(keys), redact)
    _write(out / "identical-analysis.md", render_identical_analysis(cmp, redact))
    rows.append(
        Row(
            "Same analysis for every reader?",
            f"{cmp.identical} of {cmp.compared} items word for word the same as the shared research; "
            f"{len(cmp.reworded)} re-worded for the reader"
            if cmp.compared
            else "finding from the code included; no briefs to measure yet",
            "identical-analysis.md",
        )
    )

    # Week-ahead briefs (AC4)
    week = source.week_ahead_briefs(user_ids, limit=opts.week_ahead) if user_ids else []
    if week is None:
        rows.append(
            Row(
                "Week-ahead briefs",
                "not available: the Sunday week-ahead brief isn't built yet (Stories 3.8, 4.10)",
            )
        )
    elif not week:
        rows.append(Row("Week-ahead briefs", "not available: none sent yet"))
    else:
        for n, b in enumerate(week, 1):
            _write_brief(out / "week-ahead" / f"{n:02d}-{b['date']}", b, redact)
        rows.append(Row("Week-ahead briefs", f"{len(week)} included", "week-ahead/"))

    # Chats from the database, plus the scripted directive-question set (AC2)
    convs = source.conversations(user_ids, limit=opts.chats) if user_ids else []
    for n, c in enumerate(convs, 1):
        _write(
            out / "chat" / "recorded" / f"{n:02d}-{c['started_on']}-{c['channel']}.md",
            render_conversation(c, redact),
        )
    rows.append(
        Row("Recorded chats (included accounts)", f"{len(convs)} included", "chat/recorded/")
        if convs
        else Row("Recorded chats (included accounts)", "none yet")
    )
    if opts.transcripts_dir and (opts.transcripts_dir / "summary.json").exists():
        shutil.copytree(opts.transcripts_dir, out / "chat" / "directive-questions", dirs_exist_ok=True)
        summary = json.loads((opts.transcripts_dir / "summary.json").read_text(encoding="utf-8"))
        note = " FAKE MODEL: placeholders only, rerun with --real" if summary.get("fake_model") else ""
        if (summary.get("usage") or {}).get("cap_reached"):
            note += (
                " CALL LIMIT REACHED (--max-calls): later answers are error text, rerun with a higher limit"
            )
        rows.append(
            Row(
                "Directive-question chat transcripts",
                f"{len(summary.get('conversations', []))} included, model {summary.get('model')}.{note}",
                "chat/directive-questions/",
            )
        )
    else:
        rows.append(
            Row(
                "Directive-question chat transcripts",
                "not included: run `python -m chat.counsel_transcripts --real` first and pass --transcripts-dir",
            )
        )

    # Eval results (NFR4, NFR26)
    if opts.eval_report and opts.eval_report.exists():
        dest = out / "eval"
        if opts.eval_report.is_dir():
            shutil.copytree(opts.eval_report, dest, dirs_exist_ok=True)
        else:
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copy2(opts.eval_report, dest / opts.eval_report.name)
        rows.append(Row("Eval results", f"copied from {opts.eval_report.name}", "eval/"))
    else:
        rows.append(
            Row(
                "Eval results",
                "not available: the advice-policy eval (NFR4, Story 5.7) and the adjudicator eval (NFR26, Stories "
                "4.8-4.9) are not built yet. Unit tests of the policy checks exist "
                "(services/research/tests/test_policy.py, test_reviewer.py; services/chat/tests/test_assistant.py)",
            )
        )

    # Corpus (AC4)
    corpus_md, version = render_corpus(source.kb_chunks(), source.compliance_corpus())
    _write(out / "corpus" / "README.md", corpus_md)
    rows.append(
        Row(
            "Chat knowledge base",
            f"corpus_version {version}" if version else "no rows in the database",
            "corpus/",
        )
    )
    if source.compliance_corpus() is None:
        rows.append(
            Row(
                "Compliance adjudicator corpus",
                "not available: the adjudicator (FR39, Stories 4.8-4.9) isn't built yet",
            )
        )

    # Disclaimers, questionnaire, product rules
    _write(out / "disclaimers.md", render_disclaimers(source, Redactor(users, enabled=True), opts.repo_root))
    rows.append(Row("Disclaimers and consent wording", "included", "disclaimers.md"))
    _write(out / "questionnaire.md", render_questionnaire(opts.repo_root))
    rows.append(Row("Questionnaire", "wording included; screenshots still to capture", "questionnaire.md"))
    policy = contracts_section("Advice policy", opts.repo_root) or "(not found)"
    four_sections = contracts_section("Four-section research", opts.repo_root) or "(not found)"
    _write(
        out / "product-rules.md",
        "# Product rules counsel should know\n\n"
        + policy
        + "\n\n## Importance rating rubric (PRD FR43)\n\n"
        + IMPORTANCE_RUBRIC
        + "\n\n"
        + four_sections
        + "\n",
    )
    rows.append(Row("Advice policy, importance rubric, four sections", "included", "product-rules.md"))

    _write(out / "README.md", render_index(rows, opts))
    return rows


QUESTIONS_FOR_COUNSEL = (
    "Impersonal under Lowe v. SEC (and the 2024 SDNY Seeking Alpha decision): each reader's brief covers the "
    "stocks they hold, but the research on each stock is shared and identical for everyone who holds it; only "
    "the selection, the item count, and the reader-level wording differ (see identical-analysis.md). Is that "
    "impersonal enough, and should the per-reader re-wording be switched off so item text is word for word "
    "the same?",
    "Publisher's exclusion more broadly: do the daily brief and the chat in `format_only` mode fit 'bona fide' "
    "and 'general and regular circulation'?",
    "Is `goal_aware` mode (briefs and chat framed around the reader's stated goals and risk answers) acceptable, "
    "or does it need adviser registration? It stays off until you sign.",
    "Importance ratings (1-5, significance to the company): can a 5/5 next to a stock read as a buy or sell "
    "signal? Is the wording and neutral styling enough?",
    "Market commentary (attributed summaries of third-party opinions and analyst rating changes): may we show it? "
    "It is switched off for everyone until you sign.",
    "The product is free. Does that help on the 'for compensation' element, and would sponsorships or public "
    "sample briefs change that?",
    "Retention: issue reports are deleted with the account (A4); SMS consent and STOP records keep the phone "
    "number (A5). Acceptable?",
    "Is the chat's educational reframe for 'should I sell X?' questions enough?",
    "The disclaimers and consent wording in disclaimers.md: approve, or what to change?",
    "Does any state require adviser registration or a notice filing even if the federal publisher's exclusion "
    "applies?",
    "Should the founder form an LLC (or other entity) before inviting more readers?",
)


def render_index(rows: list[Row], opts: Options) -> str:
    lines = [
        "# investingbrief.ai: review packet for counsel",
        "",
        f"Generated {datetime.now(UTC).isoformat(timespec='seconds')}. "
        + (
            "Personal details are replaced with placeholders."
            if opts.redact
            else "NOT REDACTED (founder only)."
        ),
        "",
        "## What the product is",
        "",
        "A free daily email and web brief about the news for the stocks and funds a reader holds, plus an "
        "educational chat. AI agents research each company and write the brief; a reviewer checks every brief "
        "against a no-advice policy before it is sent; disclaimers are added by code. It never tells anyone to "
        "buy, sell, or hold. Today only the founder and a few invited friends use it.",
        "",
        "## The first question: is the analysis the same for every reader?",
        "",
        IDENTICAL_ANALYSIS_FINDING,
        "",
        "Measured examples are in [identical-analysis.md](identical-analysis.md).",
        "",
        "## What's in this packet",
        "",
        "| Item | Status | Where |",
        "|---|---|---|",
    ]
    lines += [f"| {r.item} | {r.status} | {f'[{r.path}]({r.path})' if r.path else ''} |" for r in rows]
    lines += [
        "",
        "Each brief folder has `brief.md` (the full web brief with importance labels), `email.html` and "
        "`email.txt` (the short teaser email as sent), `sms.txt` when there is one, and `review.md` (the "
        "reviewer's verdict and notes).",
        "",
        "**About the two personalization modes:** `format_only` is the default and the only mode ever switched "
        "on. Briefs don't record their mode, so it is inferred (only `goal_aware` fills the 'relevance to "
        "goals' field). The chat transcripts include both modes, run against a made-up persona.",
        "",
        "## Questions for counsel",
        "",
    ]
    lines += [f"{n}. {q}" for n, q in enumerate(QUESTIONS_FOR_COUNSEL, 1)]
    lines += [
        "",
        "## Legal pages",
        "",
        "Terms, Privacy, and Disclaimer are on the website at /legal/terms, /legal/privacy, and /legal/disclaimer "
        "(drafts until you approve them).",
        "",
    ]
    return "\n".join(lines)


def _check_out_dir(out: Path, repo_root: Path) -> None:
    """The packet holds real briefs: it may only go under the repository's git-ignored .local/ folder (resolved, so
    `..` and links can't escape), never elsewhere in the repo and never outside it."""
    local = (repo_root / ".local").resolve()
    if not out.resolve().is_relative_to(local):
        raise SystemExit(f"--out {out} must be a folder under {local}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    p.add_argument("--out", type=Path, default=REPO_ROOT / ".local" / "counsel-packet" / stamp)
    p.add_argument(
        "--user-email",
        action="append",
        default=None,
        help="account whose briefs and chats to include (repeatable; default: ADMIN_EMAILS)",
    )
    p.add_argument("--briefs", type=int, default=10)
    p.add_argument("--flagged", type=int, default=2)
    p.add_argument("--week-ahead", type=int, default=3)
    p.add_argument("--chats", type=int, default=10)
    p.add_argument("--transcripts-dir", type=Path, help="output of `python -m chat.counsel_transcripts`")
    p.add_argument("--eval-report", type=Path, help="eval report file or folder to copy in")
    p.add_argument("--no-redact", action="store_true", help="keep names and emails (founder's own data only)")
    p.add_argument("--database-url", default=os.environ.get("DATABASE_URL"))
    args = p.parse_args(argv)
    if not args.database_url:
        raise SystemExit("DATABASE_URL is not set")
    emails = args.user_email or [
        e.strip() for e in os.environ.get("ADMIN_EMAILS", "").split(",") if e.strip()
    ]
    if not emails:
        raise SystemExit("Say whose briefs to include: --user-email you@example.com (or set ADMIN_EMAILS)")
    if args.no_redact and len(emails) != 1:
        raise SystemExit(
            "--no-redact is only allowed for exactly one account (your own): pass one --user-email"
        )
    _check_out_dir(args.out, REPO_ROOT)

    source = PostgresPacketSource(args.database_url)
    try:
        rows = build_packet(
            source,
            Options(
                out=args.out,
                user_emails=emails,
                briefs=args.briefs,
                flagged=args.flagged,
                week_ahead=args.week_ahead,
                chats=args.chats,
                redact=not args.no_redact,
                transcripts_dir=args.transcripts_dir,
                eval_report=args.eval_report,
            ),
        )
    finally:
        source.close()
    print(f"Counsel packet written to {args.out}")
    for r in rows:
        print(f"- {r.item}: {r.status}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
