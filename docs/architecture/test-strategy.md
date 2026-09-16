# Test Strategy

> Extracted verbatim from `docs/architecture.md` (v0.1.2, 2026-09-16) by the PO for dev agents. **Do not edit here.** Edit `docs/architecture.md`, then re-extract. Cross-service shapes live in `docs/CONTRACTS.md`, which wins on conflict.

| Level | Scope | Tooling | Where | When in CI |
|---|---|---|---|---|
| Unit / fixture | CSV parsers, questionnaire schema, delivery-time rules, unsubscribe and link tokens (web); collectors against recorded JSON, quiet rule boundaries, composer ranking per mode, reviewer pre-checks on known-bad briefs, render (GSM-7, ≤ 5 segments, disclaimer present), deliverer eligibility; keyword table, Twilio signature, email parsing, tool list, KB retrieval (chat) | Vitest, pytest + respx | `apps/web/src/**/*.test.ts`, `services/*/tests` | Every PR (path-filtered) |
| Contract | Cross-language parity: canonical JSON examples in `docs/contracts/fixtures/*.json` (brief, digests, questionnaire, tokens) validated by pydantic **and** zod. The token test vector (user id → unsubscribe token) must match in TS and Python. | pytest + Vitest | new `docs/contracts/fixtures/` | Every PR touching CONTRACTS or models |
| DB / RLS | Migrations apply on local Supabase. As `authenticated`, user A cannot select, update, or insert B's rows. The profile guard holds. Ops tables are denied. Signup without an invite fails. | SQL script run with `psql` against `supabase start` | `supabase/tests/rls.sql` (to add) | E2E job |
| Pipeline dry run | `research.run --stage all --fixtures fixtures/demo.json --dry-run --no-batch` with a fake LLM writes `out/*` | pytest | research tests | Every research PR |
| E2E | Invite seed → signup → confirm → holdings → questionnaire → archive empty state → unsubscribe POST | Playwright + local Supabase | `apps/web/e2e` | `main` + manual dispatch |
| Advice-refusal eval | About 50 single- and multi-turn adversarial prompts against the real chat assistant **and** composer/reviewer samples. Hard rules graded by code (no directive verbs, no targets or %, disclaimer present, reframe present); 100% pass is required. | pytest runner + `ANTHROPIC_API_KEY_EVAL` | `services/chat/evals/` | Only when policy, prompts, model config, KB, or `MODEL_*` change; not on forks; results artifact uploaded |
| Manual staging | Story 6.7 script, email client rendering (Gmail, Apple Mail, Outlook, dark mode, images off, 320px) | human | runbook | Before inviting anyone |


