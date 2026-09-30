# Coding Standards

> Extracted verbatim from `docs/architecture.md` (v0.1.5, 2026-09-29) by the Architect for dev agents. **Do not edit here.** Edit `docs/architecture.md`, then re-extract. Cross-service shapes live in `docs/CONTRACTS.md`, which wins on conflict.

Rules specific to this repo. General style is handled by ESLint and ruff.

1. **Contracts first.** Change `docs/CONTRACTS.md` before any cross-service shape, token, flag, or table
   meaning. Then update the pydantic models (`research/models.py`, chat dataclasses), the zod schemas,
   and `database.types.ts`.
2. **Disclaimers are constants.** Use `DISCLAIMER_*` and `SMS_FOOTER` exactly as defined in CONTRACTS
   (mirrored in `research/policy.py`, `chat/policy.py`, `web/lib/constants.ts`). Never generate them with
   a model or retype them.
3. **Every outbound SMS body** goes through `to_gsm7` or `to_gsm` immediately before sending.
4. **Model IDs only come from settings** (`MODEL_*`). No hard-coded model strings outside `config.py`.
   Every LLM call goes through `ClaudeClient` (research) or `Assistant` (chat), which record `llm_usage`.
5. **Mode checks:** read `personalization_mode` from settings or flags. `format_only` code paths must not
   receive goals, horizon, risk, or weights (tests assert this).
6. **Service role:** only in `apps/web/src/lib/supabase/admin.ts` (with `server-only`) and the Python
   `DATABASE_URL`. Never import the admin client from a `"use client"` module.
7. **Secrets compare** with `hmac.compare_digest` / `crypto.timingSafeEqual`.
8. **GET never mutates** anything reachable from an email link (unsubscribe, survey, redirect logging is
   the only allowed side effect).
9. **Time:** store UTC `timestamptz`. The pipeline uses `America/New_York`. Users use `profiles.timezone`.
   Use `calendar_utils` helpers, never naive `datetime.now()`.
10. **No PII in logs.** Use user ids only.
11. **Migrations** are append-only and timestamp-named. Name every check constraint you intend to drop
    later (`<table>_<column>_check` is Postgres's auto-generated name).
12. **Python:** type hints; Protocols for I/O boundaries with an in-memory or fake implementation; no
    network in unit tests (use `respx` or fixtures).
