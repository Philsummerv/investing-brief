# Epic 3: Morning research pipeline

> Re-sharded by the PO ("Sarah") on 2026-10-05 from `docs/prd.md` v0.7.4 (first sharded 2026-09-16 from v0.3). **`docs/prd.md` stays the source of truth:** edit it, then re-shard. The story text and acceptance criteria below are copied verbatim; only the "Sharding notes" block is PO-added context for the Scrum Master.
> Precedence: product-owner and founder decisions (PRD §1.3, §1.3.2 F1–F30) > adopted overrides O1–O6 (PRD §1.3.1, O1 amended by F1, O4 superseded by F8) > `docs/CONTRACTS.md` > PRD > architecture > plan.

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
  - **Models (F7):** every research agent defaults to `claude-sonnet-5` during founder-only testing (brief writing uses `claude-haiku-4-5` since 2026-10-04, E4). `fallbacks="default"` is sent only to the Opus 5/5.5 and Fable 5/5.1 models. Code is on branch `feat/sonnet-test-models` (e48f094).
- **v0.5 (2026-09-30), F9 four-section research:**
  - **Story 3.9 (new):** collect adds the SEC SIC industry code, key figures (P/E, EPS, revenue, market cap) from the `MarketDataProvider`, and provider commentary items (analyst rating changes); shared sector items are gathered once per SIC industry. New error prefixes `industry:`, `fundamentals:`, `commentary:` never block the quiet shortcut. After 3.2 and 3.6.
  - **Story 3.10 (new):** the analyst fills four sections (`company`, `sector`, `macro`, `commentary`) with an importance rating 1–5 on every item (FR42–FR43; rubric in CONTRACTS §four-sections). `materiality` becomes the highest item importance. After 3.4, 3.5, and 3.9.
  - **Amended:** 3.4 AC5 (new digest shape), 3.5 AC4 (shared macro and policy items), 3.7 AC3/AC4 (no inbound email check; founder loop asks in web chat, F8). FR14 quiet rule: commentary items or a shared sector item wake a ticker, macro news alone doesn't (D19, founder to confirm).
  - **Load for dev:** CONTRACTS §raw-ticker-data, §ticker-digest, §four-sections, §degraded-digests (v0.5 changes). Code conflict: PRD §7.1 C18 (the analyst's move-based materiality rubric is replaced).
- **v0.6 (2026-10-02):** D19 confirmed (F10). F11: commentary is not collected or researched while `COMMENTARY_SECTION_ENABLED=false` (3.9 AC1, AC4; 3.10 AC4). F12: unrated items read "Unable to determine accurate importance rating". F17: only sector items rated ≥ `SECTOR_WAKE_MIN_IMPORTANCE` (default 3) wake a quiet ticker (3.9 AC3–AC4, 3.10 AC3). F18: macro runs first with a soft deadline of 05:05 ET, the sector step next with 05:15 ET (new 3.5 AC5, 3.9 AC3). F19: revenue derived as market cap ÷ price-to-sales on the free Finnhub plan (3.9 AC1). These are already in CONTRACTS and code (PRs #7, #8 and later QA fixes).
- **v0.7.3 (2026-10-04), F27:** **Story 3.11 (new):** more figures on the web stock card, all from data by code (extra `/stock/metric` figures, the quote's move and dollar change, a neutral 52-week range bar), price-history figures (50/200-day averages, 14-day RSI, volume vs 10-day average) computed in code behind `TECHNICALS_ENABLED` (off: no daily candles on Finnhub's free plan), and a plain explanation for every figure (first slice of Story 11.2). Trading-signal words are banned in prompts and brief text (`signal_language`). Load for dev: CONTRACTS §raw-ticker-data, §ticker-digest, §brief, §four-sections; front-end spec §14.3, §14.5.
- **v0.7.4 (2026-10-05), F29 (as built in PR #24):** inside the analyze job, macro runs alongside the sector step from 04:45 (soft deadline 05:15, `DEADLINE_MACRO_ET`; attempt timeout and one retry; always synchronous). Sector and analyst research are batch first, waited for until 05:05 and 05:20 (`BATCH_CUTOFF_SECTOR_ET`, `BATCH_CUTOFF_ANALYZE_ET`), then synchronous; no batch with less than 8 minutes to wait; `RESEARCH_BATCH_ENABLED=false` makes every call synchronous. Load for dev: CONTRACTS §pipeline-schedule.

### E3: Morning research pipeline
**Goal:** every trading day by 05:45 ET, each unique held ticker has a shared digest, organized in the four F9 sections with an importance rating on every item, and the market has one digest, within the daily LLM budget. Every Sunday, the coming week's calendar is collected for the week-ahead brief (Story 3.8).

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
5. *(v0.5, F9)* The digest shape now includes the four sections and per-item importance ratings (FR42–FR43, CONTRACTS §ticker-digest). The section and rating work is built in Story 3.10; this story's ACs 1–4 still apply to the reworked analyst.

**Story 3.5: Macro agent**
As a user, I want a short market overview so that I have context for my holdings.
1. One market digest per date, validating against CONTRACTS §market-digest.
2. Uses index ETF proxies, FRED/econ calendar, and Fed events. Themes cite sources.
3. On failure, writes a minimal digest (indices + calendar only), and the run continues.
4. *(v0.5, F9)* The macro stage also writes the shared, cited list of macro and policy items that ticker analysts attach to holdings with a stated link (FR16, Story 3.10). On failure the list is empty, and holdings' Macro & policy sections show "Nothing new" that day.
5. *(v0.6, F18)* Macro runs first in the analyze window (04:45 ET) with a soft deadline of 05:05 ET (`DEADLINE_MACRO_ET`): no new call after it, a call still running is cancelled, and the minimal digest of AC3 is written with an empty macro and policy list.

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
3. The chat service's `/chat` endpoint answers a seeded user through `PostgresStorage` with a fake model, storing `conversations` and `messages` rows. *(v0.5, F8: the inbound-email opt-out check is dropped with the inbound email path; unsubscribing is proven through `POST /api/unsubscribe` in Story 4.5.)*
4. A documented manual "founder loop" script runs in Codespaces with real keys (Claude, Finnhub, SEC UA; Resend optional): signup via invite → holdings → `research.run --stage all --dry-run` (from Postgres snapshot) → inspect `out/<user>/brief.html` (the teaser) and the full brief page → deliver to the founder's inbox (optional) → ask a question in the web chat → chat answer. The results are recorded in QA Results. *(v0.5, F8: was "reply → chat answer".)*

**Story 3.8: Week-ahead calendar collection (Sunday run)** *(added in v0.4, F2)*
As a user, I want the coming week's key dates gathered every Sunday so that my week-ahead brief is complete and correct.
1. A `week_ahead` stage runs every Sunday (FR40) at the D7 collect time. It gathers, for each unique held ticker, earnings, ex-dividend and pay dates, and other scheduled events for the coming Monday–Friday. For the market, it gathers the economic calendar, FOMC and scheduled Fed events, and NYSE holidays or early closes that week. Output validates against a new CONTRACTS entry (Architect to add).
2. **No per-ticker LLM call and no web search.** Data comes from the `MarketDataProvider`, FRED, and the trading calendar only. At most one shared LLM call per Sunday writes the market-week context, and its usage is recorded under stage `week_ahead` (FR17).
3. A failed source is recorded in `errors[]` and never fatal. A holding whose calendar fetch failed is shown as "dates unavailable this week", never as "nothing scheduled" (the NFR16 rule applied to calendars).
4. Fixture tests (no network) cover a normal week, a holiday Monday, a week with an FOMC meeting, and a fetch failure. It is idempotent per Sunday date and rerunnable with `--stage week_ahead --date`.

**Story 3.9: Four-section research inputs: industry codes, key figures, commentary, shared sector items** *(added in v0.5, F9; after 3.2 and 3.6)*
As the pipeline, I want each ticker's industry, key figures, and commentary collected, and sector news gathered once per industry, so that the analyst can fill all four sections from verified data.
1. Collect stores per ticker the SEC SIC code and description from EDGAR submissions (cached, refreshed at most daily, through the NFR17 limiter), key figures from the `MarketDataProvider` when the plan provides them (P/E, EPS, revenue, market cap; each nullable, with an as-of date), and provider commentary items such as analyst rating changes (headline, source, URL, date). Output validates against the extended CONTRACTS §raw-ticker-data. No licensed GICS data is used. *(v0.6)* Commentary is requested only while `COMMENTARY_SECTION_ENABLED=true` (F11). On Finnhub's free plan, revenue (TTM) is derived as market cap ÷ price-to-sales and is null when either is missing (F19).
2. Failures are recorded as `industry:`, `fundamentals:`, or `commentary:` errors, are never fatal, and do not block the quiet-ticker shortcut (FR12, FR14). The `MarketDataProvider` protocol gains the new methods, and the fake adapter and fixtures cover them (no network).
3. Shared sector and industry items are gathered once per unique SIC industry per day (not per ticker), with sources on the allowed-domain list. Their LLM usage is recorded under its own stage name and counts against the daily budget; past 100% of the budget, sector collection is skipped and analysts use only what they find (FR16, D4). *(v0.6, F17/F18)* Each sector item gets an industry-level importance rating (FR43 rubric). The sector step runs after macro, inside the analyze job, with a soft deadline of 05:15 ET (`DEADLINE_SECTOR_ET`); an industry not done by then gets an empty fallback digest.
4. The quiet-ticker rule is extended exactly as FR14 says (commentary items or a shared sector item for its industry wake a ticker; macro news alone does not, D19), with unit tests for each new boundary. *(v0.6)* Only sector items rated ≥ `SECTOR_WAKE_MIN_IMPORTANCE` (default 3) wake a ticker (F17; tests at 2 and 3), and commentary can wake one only while the commentary switch is on (F11).

**Story 3.10: Four-section ticker analyst with importance ratings** *(added in v0.5, F9; after 3.4, 3.5, and 3.9)*
As a user, I want every holding researched in the same four sections, with each item rated for importance, so that I can see at a glance what happened and how big it is for the company.
1. The analyst's output fills `sections.company`, `sections.sector`, `sections.macro`, and `sections.commentary` (CONTRACTS §ticker-digest). Every item has a headline, summary, `importance` (integer 1–5), and ≥ 1 source id; macro items have a non-empty stated link to the company; commentary items name their source. Output that breaks these rules is invalid and gets the one structure retry (Story 3.4 AC2).
2. The prompt carries the FR43 rubric word for word and defines importance as significance to the company, never price direction or a call to act. It carries the FR42 section definitions, including "never predict the effect on the stock" for macro items and "attribute, never endorse" for commentary.
3. Shared macro and sector items (Stories 3.5, 3.9) are attached to a ticker only with a stated link, rated for that ticker. *(v0.6, F17)* Sector items rated below the wake threshold still reach tickers that are analyzed for another reason. Key figures are copied into the digest by code from `raw_ticker_data`, never by the model. `materiality` = the highest item importance across the four sections (0 when all are empty); the deprecated `developments` list is filled by code from the sections for older readers (CONTRACTS).
4. Quiet digests have four empty sections. Limited-coverage degraded digests put their items in `sections.company` with `importance: null` (D21; shown as "Unable to determine accurate importance rating", F12). *(v0.6, F11)* While the commentary switch is off, `sections.commentary` is always empty and the analyst is not asked to research it. Fixture tests (fake LLM) cover: a normal day with all four sections, a ticker with only company news, a quiet ticker, a macro item without a link (rejected), a rating outside 1–5 (rejected), and a degraded digest.
5. The added cost per analyzed ticker is measured (FR17) and reported in the soak (Story 6.7) against the NFR18 target.


**Story 3.11: More figures on the stock card (price context, price-history figures, explanations)** *(added in v0.7.3, F27; after 3.9 and 4.11)*
As a reader, I want more numbers on each stock card, each with a plain explanation, so that I can see the company's situation at a glance and learn what the numbers mean.
1. Collect stores, per stock, the extra key figures the market-data provider gives (52-week high and low, beta, dividend yield, net profit margin, revenue growth and EPS growth over 12 months, debt to equity, forward P/E, 10-day average volume; each nullable) and the quote's dollar change. A field the plan doesn't give is null and shows "not available"; nothing is invented. CONTRACTS §raw-ticker-data.
2. While `TECHNICALS_ENABLED=true`, collect fetches daily prices and code computes the 50- and 200-day simple moving averages, the 14-day RSI (Wilder), and the latest volume vs the 10-day average. Off by default: Finnhub's free plan has no daily prices. A failure is recorded as `technicals:` and never blocks the quiet shortcut. Unit tests check the math against a published example.
3. Code copies the quote and the price-history figures into the digest and the brief (never the model; the analyst never sees the price-history figures). The web stock card shows the price and its move (price-change style), a neutral 52-week range bar, the main figures, and a "More figures" disclosure, following `docs/front-end-spec.md` §14.3.
4. Every figure has a one-line plain-English explanation that opens on tap, click or keyboard (not hover-only), is announced by screen readers, and describes without prescribing. This is the first slice of Story 11.2; the full glossary, experience levels and term underlines stay in 11.2.
5. Plain facts only (NFR1, FR20): neutral labels, no colour on figures other than the price move, and no trading-signal words in the UI, prompts or brief text; the reviewer's deterministic check fails such words (`signal_language`).
