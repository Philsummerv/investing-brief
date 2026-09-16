# Epic 3: Morning research pipeline

> Sharded by the PO ("Sarah") on 2026-09-16 from `docs/prd.md` v0.2. **`docs/prd.md` stays the source of truth:** edit it, then re-shard. The story text and acceptance criteria below are copied verbatim; only the "Sharding notes" block is PO-added context for the Scrum Master.
> Precedence: product-owner decisions (PRD §1.3) > adopted overrides O1–O6 (PRD §1.3.1) > `docs/CONTRACTS.md` > PRD > architecture > plan.

## Sharding notes (PO)
- **Covers:** FR11–FR17, NFR5, NFR15–NFR18. Decisions: D4, D5, D6, D7, D9; SEC EDGAR + Finnhub founder-only, behind `MarketDataProvider`.
- **Depends on:** E1.
  - Keys: `ANTHROPIC_API_KEY`, `FINNHUB_API_KEY`, and `SEC_USER_AGENT` with a real contact email.
  - Non-empty output needs at least one onboarded user with holdings (E2 or seed data).
- **Suggested order:** 3.1 → 3.2 → 3.3 → **3.6 (usage ledger + budget) before or with 3.4** → 3.4 → 3.5. No real analyst calls should run without cost recording and the daily cap.
- **Load for dev:**
  - `docs/architecture.md` §5.2, §6, §8.1–8.3, §12, and §16 rows 3, 4, 5, 11, 12.
  - CONTRACTS §raw-ticker-data, §ticker-digest, §market-digest, §pipeline-schedule, §pipeline-runs, §llm-usage.
  - `docs/architecture/coding-standards.md`, `test-strategy.md`.
- **Open founder item:** A3 (the budget counts every call, but only the analyst degrades).

### E3: Morning research pipeline
**Goal:** every trading day by 05:45 ET, each unique held ticker has a shared digest and the market has one digest, within the daily LLM budget.

**Story 3.1: Pipeline runner, trading calendar & run ledger**
As the founder, I want a CLI and run log so that I can run, rerun, and inspect any stage.
1. `research.run --stage {collect,analyze,macro,compose,review,deliver,all} --date --user --dry-run`.
2. Non-trading days exit 0 with "market closed" logged (D6).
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
2. Output validates against CONTRACTS §ticker-digest. Invalid output is retried once, then a "coverage unavailable" digest is written.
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
3. Degraded digests are labeled "limited coverage today". Compose, review, and macro are never blocked.
4. `/admin` and the daily summary can read today's spend (the query is exposed for E4/E6).
