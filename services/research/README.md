# Investing Brief research pipeline

The morning batch job that researches each held ticker once, writes a personalized brief for each user, checks it against the advice policy, and delivers it by email or SMS. Everything it produces is educational content, never financial advice. The shared data shapes are defined in [`docs/CONTRACTS.md`](../../docs/CONTRACTS.md).

## Stages

| Stage | Module | What it does |
|---|---|---|
| `collect` | `research/collect/` | Gathers data for every unique symbol across holdings and watchlists: the quote, news, earnings date and dividends from the market data provider, plus SEC EDGAR filings since `COLLECT_START_ET` (03:30 ET) on the previous trading day. Results go to `raw_ticker_data`. If one source fails, the error is recorded in `errors` and the rest of the symbol still gets collected. |
| `analyze` | `research/agents/ticker_analyst.py` | Runs one agent per ticker, with a bounded number running at once. Tickers with no news, no filings, no earnings or ex-dividend date in the next 7 days, and a move under 1% (and all mutual funds) get a materiality-0 digest without calling the model. For the others, a web-search research call (limited to an allowlist of reputable domains) is followed by a structured-output call, and the result goes to `ticker_digests`. |
| `macro` | `research/agents/macro.py` | Builds one market digest per day from index ETF quotes and web search, and writes it to `market_digests`. |
| `compose` | `research/agents/composer.py` | Writes one brief per user through the Message Batches API. Item order depends on `PERSONALIZATION_MODE` (see below). Code controls the title, the item order, the quiet list, the upcoming events, which URLs are allowed, and the SMS length. |
| `review` | `research/agents/reviewer.py` | Runs a regex pre-check, then a structured LLM pass/fail. A brief that fails is rewritten once and reviewed again; if it still fails, it is `flagged` and is never delivered. Briefs that pass are rendered and marked `ready`. |
| `deliver` | `research/deliver/` | Sends `ready` briefs whose delivery time has passed in the user's time zone, by Resend email or Twilio SMS (SMS only when `SMS_ENABLED=true`). It follows the unsubscribe, opt-out, and phone-verification rules and writes rows to `deliveries`. Running it again does not send duplicates. |

Every stage reads and writes Postgres, so you can rerun any one of them on its own: `--stage X --date D`. `--stage` also takes a comma-separated list (`--stage analyze,macro`), which runs in pipeline order. On weekends and NYSE holidays every research stage logs "market closed", writes a `skipped` run row, and exits 0 (`weekend_recap` is ignored); `--force` overrides this. `deliver` runs every day.

## Setup

```bash
cd services/research
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[dev]"     # Windows
# or: uv sync --extra dev
```

Settings are read from the environment, or from `.env` / `../../.env` (see the repo root `.env.example`). The main ones are `PIPELINE_ENABLED`, `DEADLINE_*_ET`, `BATCH_FALLBACK_MARGIN_MINUTES`, `FINNHUB_MIN_INTERVAL_SECONDS`, `PERSONALIZATION_MODE`, `SMS_ENABLED`, `DATABASE_URL`, `ANTHROPIC_API_KEY` (local; Cloud Run uses the `ANTHROPIC_*` Workload Identity IDs instead, see docs/architecture.md#claude-authentication), `MODEL_*` (default `claude-sonnet-5` for founder testing; `fallbacks` is sent only to Opus 5/5.5 and Fable 5/5.1), `FINNHUB_API_KEY`, `SEC_USER_AGENT`, `RESEND_API_KEY`, `TWILIO_*`, `UNSUBSCRIBE_SIGNING_SECRET`, `EMAIL_PHYSICAL_ADDRESS`, and `APP_BASE_URL`. Tuning knobs such as concurrency, effort, and web-search `max_uses` live in `research/config.py`.

## Product flags

- **`PERSONALIZATION_MODE`** (default `format_only`; see `docs/CONTRACTS.md#personalization-mode`).
  - `format_only`: the composer prompt gets only experience, account types, interests, exclusions, length, and tone. Items are ranked by materiality alone, so holdings decide which tickers appear but not their order. `relevance_to_goals` is forced to `""`, and the reviewer flags any reference to the reader's goals, risk, or position sizes.
  - `goal_aware`: the prompt also gets goals, time horizon, risk answers, and position weights. Items are ranked by materiality × weight.
- **`SMS_ENABLED`** (default `false`): the deliverer skips SMS. Users whose only channel is SMS get their brief marked `skipped`.

## Market data licensing

`research/collect/market_data.py` defines a vendor-neutral `MarketDataProvider` protocol, and the collector and macro agent depend only on it. Finnhub (`research/collect/finnhub.py`) is the only implementation today, chosen with `MARKET_DATA_PROVIDER=finnhub`. **Finnhub's free and personal plans do not allow redistribution**, and sending quotes or vendor headlines to users counts as redistribution. Before launch, buy a license that allows display to end users, or add another provider class and point `build_provider` at it. SEC EDGAR data is public and is not affected.

## Running

```bash
python -m research.run --help
python -m research.run --stage all --fixtures fixtures/demo.json --dry-run --no-batch
python -m research.run --stage analyze --date 2026-09-16 --symbols AAPL --dry-run --no-batch
python -m research.run --stage deliver          # every 15 minutes in production
```

`--dry-run` works on an in-memory copy of the data, either from the fixture or a snapshot of Postgres. It writes `out/<user_id>/brief.html`, `brief.txt`, `sms.txt` and `digests.json`, and sends nothing. `--no-batch` calls the Messages API directly instead of the Batches API.

The SMS body is `to_gsm7(sms_text + "\n" + brief_url + "\n" + SMS_FOOTER)`. Twilio sends are passed through `to_gsm7` again right before sending, and the teaser is trimmed only if the message would go over 5 segments. The email footer links to the `/unsubscribe` confirmation page. The `List-Unsubscribe` header points at `/api/unsubscribe`, with `List-Unsubscribe-Post: List-Unsubscribe=One-Click`.

## Schedule, deadlines, and the run ledger

See `docs/CONTRACTS.md#pipeline-schedule` and `#pipeline-runs`. All times are America/New_York on the run date.

| Stage | Setting (env) | Default | At the deadline |
|---|---|---|---|
| collect | `DEADLINE_COLLECT_ET` | 03:45 | Unfinished symbols are canceled and stored with `errors: ["collect: deadline"]`. |
| analyze, macro | `DEADLINE_ANALYZE_ET` | 05:45 | No new model calls after deadline − margin; calls still running at the deadline are canceled. Those tickers get a degraded digest (model `fallback:limited:deadline` or `fallback:unavailable:deadline`, see CONTRACTS §degraded-digests), and macro falls back to index quotes. |
| compose | `DEADLINE_COMPOSE_ET` | 06:15 | Users without a brief get a `status='failed'` row (reason in `review_notes`); a rerun retries them. |
| review | `DEADLINE_REVIEW_ET` | 06:50 | Unreviewed briefs stay `draft` / `pending` and are never delivered. |

- **Batch fallback** (`ClaudeClient.run_batch(reqs, tag=, deadline=)`): polling stops at deadline − `BATCH_FALLBACK_MARGIN_MINUTES` (10). The batch is canceled (waiting up to 2 minutes for `ended`), results that already succeeded are kept, and the rest run as real-time calls with `fallbacks="default"`, limited by `LLM_SYNC_CONCURRENCY`. Anything unfinished at the deadline is canceled and returned as `LLMError("deadline")` (`DeadlineMissedError`). Each batch logs one `batch_summary` JSON line.
- **Run ledger:** every stage execution writes a `pipeline_runs` row. It is `running` at start, then ends as `succeeded`, `partial`, `failed`, or `skipped`, with counts, `deadline_at`, and `deadline_missed`. `trigger` is `scheduler` when `CLOUD_RUN_EXECUTION` is set, otherwise `manual`.
- **`PIPELINE_ENABLED=false`:** every requested stage (deliver included) writes a `skipped` row and the job exits 0.
- **Manual reruns:** deadlines are enforced for scheduled runs. `--ignore-deadlines`, `--dry-run`, and `--no-batch` turn them off.
- **Finnhub rate limit:** one provider (and one limiter at `FINNHUB_MIN_INTERVAL_SECONDS`, default 1.05) is shared by collect and the macro index quotes within a run.

## Claude API usage

- All calls use adaptive thinking. The stable system prompt comes first and is cached, and per-request data goes in the user turn.
- Real-time calls go through the beta Messages API with `fallbacks="default"` (beta `server-side-fallback-2026-07-01`). `stop_reason` is always checked: `pause_turn` continues the turn, `max_tokens` retries once with a bigger budget, and `refusal` raises an error.
- The Batches API rejects `fallbacks`, so batch items that come back refused, expired, or errored are retried through the real-time path with fallbacks on.
- Web search responses carry citations, and citations can't be combined with structured outputs. So the analyst and macro agents make two calls: research with `web_search_20260209`, then structuring with `output_config.format`. Sources are then checked against the URLs actually seen during research and the domain allowlist.

## Tests

```bash
pytest
ruff check .
```

Tests make no network calls. EDGAR and Finnhub responses are recorded fixtures in `tests/fixtures/` served through respx, and the agents run against a fake Claude client. `tests/test_pipeline.py` runs the whole demo dry run from start to finish.

## Docker

```bash
docker build -t investing-brief-research .
docker run --env-file ../../.env investing-brief-research --stage all
```
