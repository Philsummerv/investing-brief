# QA Re-review: stories 5.2, 4.1, 5.6, 3.3, 3.5, 5.3, 3.2, 1.1 (2026-09-29)

> Quinn (BMAD QA, emulated). Branch `wip/qa-fixes-2026-09-16` at `29341d5`.
> Fix commits reviewed: `5e3a080` (chat: CHAT-TOOLS-001, SMS-002, SMS-003, KB-001, KB-003), `338159c` (research), `16a6eb3` (chat), `95690ac` (web; not re-reviewed), `29341d5` (docs).
> Method: each prior finding traced to code and tests, with checks for vacuous tests and regressions. Scratch probes (not committed) covered the SMS classifier (26 positives, 15 negatives) and KB ranking on the real corpus (6 queries × 4 focus values). The Claude API reference was checked for mid-conversation `role: "system"` support. No application code was modified. No Node tooling was run.
> Baseline: `docs/qa/assessments/qa-summary-2026-09-16.md`.

## Test runs (local venvs, Python 3.13; CI target 3.12)

- `services/research`: `pytest -q` → `179 passed in 11.90s`; `ruff check .` → `All checks passed!` (was 148)
- `services/chat`: `pytest -q` → `253 passed, 1 warning in 2.95s`; `ruff check .` → `All checks passed!` (was 170; the warning is a starlette/anyio deprecation)

## Gates (before → after)

| Story | Title | Before | After | Status | Why it isn't PASS |
|---|---|---|---|---|---|
| 5.2 | Chat tools | **FAIL** | **CONCERNS** | InProgress → **Review** | Lows only; waiting on G1 and 3.7 (the `get_brief` SQL on real Postgres, and a live guard retry) |
| 4.1 | Composer agent | CONCERNS | CONCERNS | Review | Lows only; waiting on G1 and 3.7 (live Batches, failed-brief rows on Postgres) |
| 5.6 | SMS inbound & keywords | CONCERNS | CONCERNS | Review | **SMS-007 (medium, new)**; migration `20260916030000` unrun (3.7) |
| 3.3 | Quiet-ticker shortcut | CONCERNS | CONCERNS | Review | Lows only; waiting on G1 and 3.7 |
| 3.5 | Macro agent | CONCERNS | CONCERNS | Review | Lows only; waiting on G1 and 3.7 (live web_search) |
| 5.3 | Knowledge base | CONCERNS | CONCERNS | Review | **KB-006 (medium, new)**; KB-002 (medium, 3.7) |
| 3.2 | Collectors | CONCERNS | CONCERNS | Review | Lows only; waiting on G1 and 3.7 |
| 1.1 | Monorepo scaffold | CONCERNS | CONCERNS | Review | Unchanged: SCAF-001 (medium) open, no fix attempted |
| 4.5 | Unsubscribe flow | CONCERNS | not re-reviewed | Review | Web-only. Code fixes landed in `95690ac` (and `5e3a080`: route tests, `unsubscribe-inspect`); **CI pending**. |
| 5.4 | Web chat UI | CONCERNS | not re-reviewed | Review | Web-only. Code fixes landed in `95690ac` (and the `/api/chat` route test in `5e3a080`); **CI pending**. |

**Result: 0 PASS, 10 CONCERNS, 0 FAIL.** No story is Done. Six of the eight re-reviewed stories are CONCERNS only because of G1 (green CI) and 3.7 (real Postgres and live model); their remaining findings are all low.

## Findings closed

| ID | Sev | Story | Evidence |
|---|---|---|---|
| CHAT-TOOLS-001 | **high** | 5.2 | `is_brief_viewable` (`chat/db.py:59-66`) is the web rule. It's applied in SQL (`db.py:284-297`), in-memory, and again in `get_todays_brief` (`tools.py:114-126`), which leaks no title or content. 13-state test, a leaky-storage test, and an SQL-shape test. The briefs RLS policy matches (migration `20260916030000`). |
| COMP-001 | med | 4.1 | Per-mode `ADVICE_POLICY_*`. The test now strips markdown and asserts that "goal" is absent from the whole format_only prompt (no longer vacuous). |
| COMP-002 | med | 4.1 | `learning_note_enabled()` = `chat_glossary or beginner`, enforced in `finalize_brief`; 5-case test. |
| COMP-003 | med | 4.1 | Batches lifecycle wrapped on `anthropic.APIError`, with best-effort cancel, sync fallback under the deadline, and `execute()` never raising. The fakes raise from create, retrieve, cancel, and mid-results. |
| SMS-001 | med | 5.6 | Nullable `user_hash` plus `consents_subject_check`; no-account STOP and START are recorded with `channel_address=From`; `sms_number_opted_out()` is used by the deliverer and web. Closed in code; the migration has never run (3.7). |
| SMS-002 | med | 5.6 | All 2026-09-16 probe phrasings are now STOP; 15 negatives stay clean. Residual phrasings split out as SMS-007. |
| SMS-003 | med | 5.6 | One retry, then 500 with no TwiML and `ALERT sms_*`; a timeout never confirms late; the Twilio fallback URL is documented. |
| SMS-004 | low | 5.6 | START from an unknown number now records `sms_opt_in`, so the confirmation is true. |
| QUIET-001 | med | 3.3 | `coverage_failure()` before the shortcut; prefixes match the collector labels; funds exempt; CONTRACTS and arch §12 updated. |
| MACRO-001 | med | 3.5 | `MarketNarrative` has no `indices`; the stored indices are always the collected quotes; the "+9.9%" replay test. |
| KB-001 | med | 5.3 | Multiplier removed; a better off-focus match wins. **Over-corrected**: see KB-006. |
| KB-003 | low | 5.3 | Latest `max(created_at)` version in both SQL paths and in-memory. |
| KB-005 | low | 5.3 | New test isolates the focus behavior. |
| COLL-001 | med | 3.2 | Retry-After (seconds or HTTP-date, 30 s cap), 4 jittered exponential attempts, stage-deadline guard; deterministic tests. |
| CHAT-TOOLS-004 | low | 5.2 | *Addressed in code, kept open until a live run.* A mid-conversation `system` message is sent only to `claude-opus-5` and `claude-opus-5-5`, which the API reference says support it (Sonnet 5 doesn't). Other models get a top-level system block. |

Partly done: QUIET-003 (counts test added; boundary cases not), MACRO-005 (fallback tested; deadline, themes, and skip/force not), COLL-005 (new tests deterministic; the old one still sleeps).

## New findings

| ID | Sev | Story | Finding | Location | Owner |
|---|---|---|---|---|---|
| SMS-007 | **med** | 5.6 | Plain opt-outs still unrecognized: "Stop it", "stop texts", "stop sms", "stop msgs", "stop the texts", "Stop sending", "stop pls thx", "quit texting me", "cancel subscription", "unsubscribe from texts", "remove my number". The code matches CONTRACTS, so the list itself is the gap. Blocks `SMS_ENABLED=true`, not the email-first beta. | `services/chat/chat/keywords.py:35-47,66-67`; `docs/CONTRACTS.md:176-187` | architect + chat-service |
| KB-006 | **med** | 5.3 | AC3 partial. `chat_focus` breaks exact RRF ties only, and those never occur with FTS alone (the default without a Voyage key). The probe showed identical rankings across all four focus values for 6 queries on the real corpus. There are still no real-corpus sample-query tests. In-memory FTS put "Expense ratios" first for "what is a P/E ratio" and "Dollar-cost averaging" first for "what does an 8-K mean". | `services/chat/chat/tools.py:193-217` | chat-service + PO (AC3 wording) |
| SMS-008 | low | 5.6 | Non-keyword replies check only `profile.sms_opted_out`. A number opted out at the number level still gets the automated notice (or a chat reply with SMS on), and its bare "YES" doesn't re-opt in. | `services/chat/chat/app.py:97-120`; `keywords.py:231-233` | chat-service |
| QUIET-004 | low | 3.3 | A stock-typed symbol with no CIK (an unseeded ETF via COLL-003, or foreign/OTC) shows "coverage unavailable" on every quiet day. | `research/agents/ticker_analyst.py:146-156`; `collect/collector.py:54-61` | research-service (1.3 seeding) |
| MACRO-006 | low | 3.5 | Free-text macro headline, summary, and themes can still state moves that aren't in the quotes; only the prompt forbids it, and the digest is shared across users. | `research/agents/macro.py:46-60` | research-service (or a 4.2 precheck) |

No regressions found. Both suites grew (148→179, 170→253) with no skipped or xfail tests added. The format_only composer now blanks `relevance_to_goals` (`composer.py:431`), consistent with COMP-001.

## Still open from 2026-09-16 (not re-fixed)

- **Medium:** KB-002 (Postgres KB SQL never run; 3.7), SCAF-001 (Supabase CLI; 1.1).
- **Low:** CHAT-TOOLS-002/003/004, COMP-004/005/006, SMS-005/006, QUIET-002/003, MACRO-002/003/004/005, KB-004, COLL-002/003/004/005, SCAF-002/003/004.

## What blocks merging `wip/qa-fixes-2026-09-16` to `main`

No high finding is open, and the only FAIL is cleared. The branch can merge **once CI is green**, on these conditions:

1. **G1: a full green CI run on this branch** (open a draft PR or use workflow_dispatch). That includes the `web` job (ESLint, Vitest, build) and e2e. No web code from `5e3a080` or `95690ac` has ever run: the route tests, `brief-state`, `sms-opt-out`, the delivery tests, and the `brief_day_states` rpc typing.
2. **Also run in CI:** `ruff format --check` for both services, and Python 3.12 (local runs are 3.13).
3. **Deployment coupling (not a merge blocker, a release rule):** migration `20260916030000_qa_fixes.sql` replaces the briefs RLS policy, so the old web code would see no held days. Apply it only together with the `95690ac` web deploy. `supabase/tests/rls.sql` isn't wired into CI yet (1.2/1.4).
4. Merging doesn't make anything Done: every story stays Review until G1 is green on `main` and the story-specific items above are closed.

## What blocks the founder-loop first real run (status brief §7 Step 2)

1. **3.7 Postgres integration** (Approved, not started). Both `PostgresStorage` classes, all four migrations (including `20260916030000`: nullable `user_hash`, `consents_subject_check`, `sms_number_opted_out`, `brief_day_states`, the new RLS policy), the KB FTS and vector SQL (KB-002), and the advisory locks have never touched a real database.
2. **3.6 LLM usage ledger and budget cap** (Draft). There's no spend record or cap before the first live Claude call.
3. **Live Claude checks in the 3.7 dry run:** structured outputs, the `fallbacks` beta header, `web_search_20260209` and pause_turn, the Batches lifecycle, and one chat guard retry (CHAT-TOOLS-004).
4. **4.2 reviewer** has code (`research/agents/reviewer.py`, now with per-mode prompts) but the story is Draft and hasn't been QA-reviewed. It's the second line for format_only framing (COMP-006) and a natural home for the MACRO-006 check, and every brief must pass it to become viewable or delivered. Review it before the first real run.
5. **Founder setup:** Supabase project with migrations, Vercel root dir, Resend and Postmark, and Anthropic, Finnhub, and SEC UA keys. Finnhub free is personal-use only, so it's acceptable for the founder loop only (`DATA_LICENSE_CONFIRMED` stays false).
6. **Not blocking the founder loop, but blocking any other user:** 5.7 advice eval, counsel review (KB-004, SMS copy), a commercial data license, SMS-007 before SMS is ever enabled, and KB-006 (PO decision).

## 2026-09-30 web addendum (4.5, 5.4)

> Quinn (BMAD QA, emulated). Branch `wip/qa-fixes-2026-09-16` at `f4c5a89` (PR #1 head). No application code modified; no Node tooling run locally.

**CI evidence:** run 36656213885 (workflow_dispatch, head `f4c5a89`). All five jobs passed: `changes`, `research`, `chat`, `web` and `e2e`.
- **web:** ESLint clean. Vitest ran 13 files and 189 tests, all passing, none skipped. That includes `app/api/chat/route.test.ts` (17), `app/api/unsubscribe/route.test.ts` (19), `lib/unsubscribe-inspect.test.ts` (11), `lib/unsubscribe.test.ts` (26), `brief-state` (14), `sms-opt-out` (4), `delivery` (27) and `proxy` (16). `next build` passed.
- **e2e:** `supabase start` (Postgres 17.6) applied all four migrations, including `20260916030000_qa_fixes.sql`, and the seed loaded 14 securities. Playwright ran 3 tests against the production build: 3 passed, 0 skipped (the onboarding and unsubscribe flow, "unsubscribe endpoints never act on GET", and the protected-route redirect).
- **research / chat:** Python 3.12; `ruff check` clean; 179 and 253 passed (same counts as the local 3.13 runs).
- Commits since `0800887`: the two e2e locator fixes (`8b25710`, `f4c5a89`) only add `exact: true`, so they tighten the tests. `4be4be4` adds `pull-requests: read` for paths-filter. None of them weakens a test.

| Story | Before | After | Status | Why |
|---|---|---|---|---|
| 4.5 | CONCERNS | **PASS** | Review → **Done** | UNSUB-001 and UNSUB-003 closed by tests that ran, including the E2E on real Postgres. Remaining: UNSUB-002, 004 and 005 (low) and **UNSUB-006 (low, new)**: the E2E consents-count helper ignores the query error, so a failing query would compare null with null and pass. |
| 5.4 | CONCERNS | CONCERNS | Review | AC1 is now covered (route test). **WCHAT-001 stays medium, narrowed:** AC2 and AC3 (banner, loading, error with draft restore, label and keyboard) have no executed test, and no E2E opens `/chat`. Fix: an E2E step with `page.route("/api/chat")` stubs, which needs no chat service. WCHAT-002 to 006 (low) unchanged. |

**Updated tally (all 10 re-reviewed stories): 1 PASS (4.5), 9 CONCERNS, 0 FAIL.**

**1.1 and G1:** **G1 is satisfied.** The branch head that PR #1 would merge has a fully green CI run, including the web and e2e jobs. So the "no web code has ever run" concern for `5e3a080` and `95690ac` is closed, and so is Python 3.12 (condition 2, second half). 1.1 itself stays **CONCERNS** because SCAF-001 (medium, the Supabase CLI in the devcontainer) is still open. CI gets around it with `supabase/setup-cli` plus `supabase init --force`, since `supabase/config.toml` still isn't committed. That proves the migrations apply cleanly, but it doesn't fix the dev environment. The G1 wait on the other stories is lifted, but their 3.7 dependencies (the Python `PostgresStorage` paths, live Claude) are unchanged. The e2e job applying `20260916030000` cleanly is a useful partial signal for 3.7, but it doesn't exercise the Python SQL.

**Merging PR #1 into `main`:** nothing blocks it. No high findings are open, and the only medium in these two stories (WCHAT-001) is a test gap, not a defect. Still open and non-blocking: `ruff format --check` isn't in CI; `supabase/tests/rls.sql` isn't wired into CI; the e2e job runs only on workflow_dispatch or `main`, so later PR pushes won't run it unless it's dispatched again; and the migration/web deploy coupling in item 3 above still applies. Item 4 above is relaxed for web-only stories. A green workflow_dispatch run on the exact commit being merged counts as G1, which is why 4.5 is Done before the merge. If a post-merge `main` run fails, reopen it.
