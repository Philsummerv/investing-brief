# Epic 3: Morning research pipeline

> Re-sharded by the PO ("Sarah") on 2026-09-29 from `docs/prd.md` v0.4 (first sharded 2026-09-16 from v0.3). **`docs/prd.md` stays the source of truth:** edit it, then re-shard. The story text and acceptance criteria below are copied verbatim; only the "Sharding notes" block is PO-added context for the Scrum Master.
> Precedence: product-owner and founder decisions (PRD §1.3, §1.3.2 F1–F7) > adopted overrides O1–O6 (PRD §1.3.1, O1 amended by F1) > `docs/CONTRACTS.md` > PRD > architecture > plan.

## Sharding notes (PO)
- **Covers:** FR11–FR17, FR40 (Sunday collection), NFR5, NFR15–NFR18. Decisions: D4, D5, D6, D7, D9; SEC EDGAR + Finnhub founder-only, behind `MarketDataProvider`.
- **Depends on:** E1.
  - Keys: `ANTHROPIC_API_KEY`, `FINNHUB_API_KEY`, and `SEC_USER_AGENT` with a real contact email.
  - Non-empty output needs at least one onboarded user with holdings (E2 or seed data).
- **Suggested order:** 3.1 → 3.2 → 3.3 → **3.6 (usage ledger + budget) before or with 3.4** → 3.4 → 3.5 → 3.7. No real analyst calls should run without cost recording and the daily cap.
  - Story 3.7 (added by the SM, approved by the team lead) proves Postgres storage and the cross-service loop against local Supabase in CI. The research-service dev agent owns the research side; the chat-service dev agent owns the chat side and the CI wiring. Its CI part doesn't depend on 3.4/3.6, because it uses fakes; the live founder loop (AC4) is a `[Founder]` task. Full tasks: `docs/stories/3.7.story.md`.
- **Degraded digests:** Stories 3.4 (cause `error`) and 3.6 (cause `budget`) and the analyze deadline (cause `deadline`) all use CONTRACTS §degraded-digests. Consumers match on `ticker_digests.model` prefix `fallback:limited` / `fallback:unavailable`.
- **Load for dev:**
  - `docs/architecture.md` §5.2, §6, §8.1–8.3, §12, and §16 rows 3, 4, 5, 11, 12.
  - CONTRACTS §raw-ticker-data, §ticker-digest, §degraded-digests, §market-digest, §pipeline-schedule, §pipeline-runs, §llm-usage.
  - `docs/architecture/coding-standards.md`, `test-strategy.md`.
- **Open founder item:** A3 (the budget counts every call, but only the analyst degrades).
- **v0.4 (2026-09-29):**
  - **Story 3.8 (new, F2):** the Sunday `week_ahead` calendar collection (FR40). Story 3.1 AC2 now lets this one stage run on Sundays. Waits on the Architect's CONTRACTS entry for week-ahead raw data and the schedule change in CONTRACTS §pipeline-schedule. Do it after 3.1, 3.2, and 3.6.
  - **NFR16 clarified:** a failed `news:`, `filings:`, or `collect:` source gives "coverage unavailable", never quiet (CONTRACTS QUIET-001); mutual funds are the exception (D9). This matches Story 3.3's existing QA fix.
  - **Models (F7):** every agent defaults to `claude-sonnet-5` during founder-only testing. `fallbacks="default"` is sent only to the Opus 5/5.5 and Fable 5/5.1 models. Code is on branch `feat/sonnet-test-models` (e48f094).

### E3: Morning research pipeline
**Goal:** every trading day by 05:45 ET, each unique held ticker has a shared digest and the market has one digest, within the daily LLM budget. Every Sunday, the coming week's calendar is collected for the week-ahead brief (Story 3.8).

**Story 3.1: Pipeline runner, trading calendar & run ledger**
As the founder, I want a CLI and run log so that I can run, rerun, and inspect any stage.
1. `research.run --stage {collect,analyze,macro,compose,review,deliver,all} --date --user --dry-run`.
2. Non-trading days exit 0 with "market closed" logged (D6). The one exception is the Sunday `week_ahead` stage (FR40, Story 3.8), which runs every Sunday; every other stage still exits "market closed" on Sundays.
3. Each stage run records start/end, status, counts, and errors in a run ledger. Reruns upsert without duplicating.
4. Stage deadlines are configurable, and a missed deadline is logged as an alertable event (NFR15).

**Story 3.2: EDGAR + MarketDataProvider collectors**
As the pipeline, I want raw facts per unique ticker so that analysts start from verified data.
1. The unique ticker set comes from active users' holdings.
2. EDGAR: a single global limiter ≤ 10 req/s, declared UA, CIK map cached daily, material forms since the last run.
3. The `MarketDataProvider` protocol covers quote, news, earnings, and dividends, with a Finnhub adapter, 429 backoff, and a fake adapter for tests.
4. Output validates against CONTRACTS §raw-ticker-data. Partial failures go to `errors[]`, and fixture tests run with no network.

**Story 3.3: Quiet-ticker shortcut & fund handling**
As the founder, I want quiet tickers to skip the LLM so that cost scales with news, not holdings.
1. The shortcut conditions exactly match CONTRACTS, and the template digest has `materiality: 0`.
2. Mutual funds always take the shortcut (D9).
3. The count of shortcut vs. analyzed tickers is logged per run. Unit tests cover each boundary (|0.99%|, 1.0%, event on day 7 vs 8).

**Story 3.4: Ticker analyst agent**
As a user, I want a cited digest per holding so that I can trust what the brief says.
1. One structured call per non-quiet ticker, with bounded concurrency, `web_search` limited to allowed domains, and `max_uses` from config.
2. Output validates against CONTRACTS §ticker-digest. Invalid output is retried once. After that, the analyst writes a degraded digest per CONTRACTS §degraded-digests (limited coverage when filings or news were collected, otherwise coverage unavailable), with `model` = `fallback:<shape>:error`.
3. Every development references existing source ids, and source URLs must be on allowed domains or the collected URLs.
4. The model comes from `MODEL_TICKER_ANALYST`, and usage is recorded (FR17).

**Story 3.5: Macro agent**
As a user, I want a short market overview so that I have context for my holdings.
1. One market digest per date, validating against CONTRACTS §market-digest.
2. Uses index ETF proxies, FRED/econ calendar, and Fed events. Themes cite sources.
3. On failure, writes a minimal digest (indices + calendar only), and the run continues.

**Story 3.6: LLM usage ledger & daily budget cap**
As the founder, I want spend tracked and capped so that a bad day can't cost hundreds of dollars.
1. Every LLM call writes a usage row with a USD estimate from a configurable price table (batch discount applied).
2. Before each analyst call, the budget is checked: alert at 80%, degrade low-priority tickers past 100% (D4, D5).
3. Over-budget tickers get degraded digests per CONTRACTS §degraded-digests (cause `budget`). Compose, review, and macro are never blocked.
4. `/admin` and the daily summary can read today's spend (the query is exposed for E4/E6).

**Story 3.7: Postgres integration & founder-loop dry run** *(added by the SM, approved by the team lead 2026-09-16; full tasks in `docs/stories/3.7.story.md`)*
As the founder, I want the pipeline, deliverer, and chat service proven against a real Supabase Postgres so that the first staging run doesn't fail on SQL, types, RLS grants, or migrations that were only ever tested in memory.
1. A CI job starts local Supabase (migrations applied), seeds an invite-created founder user with holdings and securities, and runs `python -m research.run --stage collect,analyze,macro,compose,review,deliver --date <fixed trading day> --no-batch --ignore-deadlines` against `DATABASE_URL`. It uses a fake LLM, a fake market data provider, and fake senders selected by env (no network). It asserts a `briefs` row `ready` then `delivered`, `deliveries` `sent`, and `pipeline_runs` rows for every stage.
2. Every public method of `services/research/research/db.py PostgresStorage` and `services/chat/chat/db.py PostgresStorage` is exercised at least once against that database by a pytest marked `postgres` (skipped when `DATABASE_URL` is unset). Their results match the in-memory implementation for the same inputs.
3. The chat service's `/chat` endpoint answers a seeded user through `PostgresStorage` with a fake model, storing `conversations` and `messages` rows. An inbound email opt-out writes `profiles.email_unsubscribed` and an `email_unsubscribe` consent in Postgres.
4. A documented manual "founder loop" script runs in Codespaces with real keys (Claude, Finnhub, SEC UA; Resend optional): signup via invite → holdings → `research.run --stage all --dry-run` (from Postgres snapshot) → inspect `out/<user>/brief.html` → deliver to the founder's inbox (optional) → reply → chat answer. The results are recorded in QA Results.

**Story 3.8: Week-ahead calendar collection (Sunday run)** *(added in v0.4, F2)*
As a user, I want the coming week's key dates gathered every Sunday so that my week-ahead brief is complete and correct.
1. A `week_ahead` stage runs every Sunday (FR40) at the D7 collect time. It gathers, for each unique held ticker, earnings, ex-dividend and pay dates, and other scheduled events for the coming Monday–Friday. For the market, it gathers the economic calendar, FOMC and scheduled Fed events, and NYSE holidays or early closes that week. Output validates against a new CONTRACTS entry (Architect to add).
2. **No per-ticker LLM call and no web search.** Data comes from the `MarketDataProvider`, FRED, and the trading calendar only. At most one shared LLM call per Sunday writes the market-week context, and its usage is recorded under stage `week_ahead` (FR17).
3. A failed source is recorded in `errors[]` and never fatal. A holding whose calendar fetch failed is shown as "dates unavailable this week", never as "nothing scheduled" (the NFR16 rule applied to calendars).
4. Fixture tests (no network) cover a normal week, a holiday Monday, a week with an FOMC meeting, and a fetch failure. It is idempotent per Sunday date and rerunnable with `--stage week_ahead --date`.
