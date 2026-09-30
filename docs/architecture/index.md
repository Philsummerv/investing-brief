# Investing Brief Architecture: Dev Agent Shards

> Extracted from `docs/architecture.md` v0.1.5 by the Architect ("Winston") on 2026-09-29 (first extracted by the PO, "Sarah", on 2026-09-16; re-extracted after the QA fixes in v0.1.4 and the 2026-09-29 code alignment). The shards are verbatim copies. **Do not edit them.** Edit `docs/architecture.md`, then re-extract.
> Cross-service JSON shapes, tokens, flags, schedules, and copy constants live in `docs/CONTRACTS.md`, which takes precedence over the architecture.

## Always load (every dev story)
| File | Source section | Use |
|---|---|---|
| [coding-standards.md](coding-standards.md) | §13 | Repo-specific rules: contracts first, disclaimer constants, `to_gsm7`, model IDs, mode checks, service role, GET never mutates, time, no PII in logs, migrations |
| [tech-stack.md](tech-stack.md) | §3 | Versions and libraries. Don't add a dependency without an Architect note |
| [source-tree.md](source-tree.md) | §10 | Where code goes, including planned modules |
| [test-strategy.md](test-strategy.md) | §14 | Test levels, tooling, and when each runs in CI |
| [security.md](security.md) | §15 | RLS, service role, invite gate, admin, webhooks, signed tokens, PII |

## Load when the story needs it (not sharded; read from `docs/architecture.md`)
| Section | When |
|---|---|
| §2 High-level architecture, §5 Components | Any story touching more than one module |
| §4 Data models, §9 Database schema + RLS matrix | Schema, RLS, or data access work (four migrations, including `20260916020000_delay_notice.sql` and `20260916030000_qa_fixes.sql`: briefs RLS limited to viewable rows, `brief_day_states()`, no-account SMS consents, `sms_number_opted_out()`). Migrations are append-only |
| §6 External APIs | EDGAR, Finnhub, Claude, Voyage, Resend, Twilio integrations (rate limits, licensing) |
| §7 Conflict resolutions (C1–C15) | When something in the plan or old code seems to contradict the docs |
| §8 Core workflows | Pipeline deadlines, batch fallback, budget, email reply, STOP (including numbers with no account), unsubscribe, flagged release + delay notice |
| §11 Infrastructure and deployment | Deploy, Scheduler, secrets, environments, founder bootstrap invite (§11.6) |
| §12 Error handling | Degradation (including collector failures that are not quiet, QUIET-001), retries, logging, idempotency |
| §16 Required code changes | The Scrum Master turns each row into tasks inside the matching story (row 17 = delay notice, Story 4.4 AC5; row 18 = degraded digests, Story 3.4, CONTRACTS §degraded-digests; rows 19–21 done on 2026-09-29, with the rls.sql CI step (Story 1.4) and the rest of Story 1.2 AC3 still open) |
| §18.1 Decisions A1–A6 | Pending founder confirmation (see `docs/po-validation.md`) |
