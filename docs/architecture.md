# Investing Brief: Architecture Document

> BMAD Architect output. Author: Architect ("Winston"). Date: 2026-09-16. Status: v0.1.
> Inputs: `docs/prd.md` (D1–D18, §4, §7.1), `docs/brief.md`, `docs/CONTRACTS.md`, the approved plan,
> `supabase/migrations/*`, and the code in `apps/web`, `services/research`, `services/chat`, `infra`,
> `.github/workflows/ci.yml` as of 2026-09-16 (still being built).
> **Precedence:** product-owner decisions > `docs/CONTRACTS.md` > PRD > this document > the plan.
> This document **describes the system as built** and fills the gaps. It does not redesign it.

---

## 1. Introduction

Investing Brief is a monorepo with three deployables sharing one Supabase Postgres database:

- **Web app:** Next.js on Vercel.
- **Research pipeline:** Python batch jobs on Cloud Run Jobs.
- **Chat service:** Python FastAPI on Cloud Run.

`docs/CONTRACTS.md` is the cross-language interface: JSON shapes, tokens, schedules, and flags. This
document explains how the pieces fit, which choices were made and why, and what still has to change.

**Starter template:** none. `apps/web` began from `create-next-app` (Next 16, App Router, Tailwind 4). The
Python services are hand-rolled `hatchling` packages.

### 1.1 Change Log
| Date | Version | Description | Author |
|---|---|---|---|
| 2026-09-16 | 0.1 | As-built architecture. Resolves C2–C12. Adds migration `20260916010000_beta_ops.sql` and CONTRACTS beta-ops sections. | Winston (Architect) |
| 2026-09-16 | 0.1.1 | PO alignment only (no redesign): §5.4 and §8.7 add the O1 delay notice for unresolved flagged briefs; §5.3 and §8.4 narrow email-reply opt-out to the O4 unambiguous phrases. The delay-notice storage column is an open Architect follow-up (`docs/po-validation.md`). Sharded into `docs/architecture/`. | Sarah (PO) |
| 2026-09-16 | 0.1.2 | F2: migration `20260916020000_delay_notice.sql` (`delay_notices` table + `briefs.delay_notice_sent_at`); §4, §5.4, §9, §16 row 17. Shards in `docs/architecture/` need re-extraction. | Winston (Architect) |
| 2026-09-16 | 0.1.3 | Scrum Master doc fixes (po-validation §4): F15 SMS window 08:00–20:45 (§7 C6, §16 row 6); F16 §11.2 no Cloud Run retries for research jobs, with the rationale; F17 §10 source tree adds `20260916020000_delay_notice.sql` and `research/pipeline_runs.py`; F18 §8.4 and §16 row 15 keep `EMAIL_REPLY_UNKNOWN_SENDERS=false` by default (the FR33 reply is opt-in; PM to reword FR33); F19 §8.3, §12 and new §16 row 18 point to CONTRACTS §degraded-digests; F22 counts in CONTRACTS. Shards need re-extraction. | Winston (Architect) |
| 2026-09-16 | 0.1.4 | QA schema fixes: migration `20260916030000_qa_fixes.sql` (briefs RLS limited to viewable rows + `brief_day_states()`; SMS-001 no-account opt-out consents + `sms_number_opted_out()`); §9 table and RLS matrix, §15, §16 rows 19–21. Shards need re-extraction. | Winston (Architect) |
| 2026-09-29 | 0.1.5 | Aligned with 338159c (research), 16a6eb3 (chat), 95690ac (web): §16 rows 19–21 done with what is still open; §5.3 model-aware guard retry and SMS keyword normalization; §5.4 and §8.5 number-level opt-out and no-account STOP; §10 source tree (QA migration, `supabase/tests/rls.sql`, new web lib modules, docs layout); §12 collector failures are not quiet (QUIET-001); §14 and §18 RLS test status. Shards in `docs/architecture/` re-extracted from this version. | Winston (Architect) |
| 2026-10-02 | 0.1.6 | Claude sign-in: Cloud Run uses Anthropic Workload Identity Federation instead of an API key (§6, §11.5 new "Claude authentication", §15). `ANTHROPIC_API_KEY` leaves the Secret Manager allow-lists. | Winston (Architect) |
| 2026-10-03 | 0.1.7 | QA L1: migration `20261003000000_digest_read_scope.sql` limits `ticker_digests` reads to the caller's own holdings and watchlist (§9 RLS matrix; CONTRACTS §digest-access). §11.2: manual reruns after a deadline need `--ignore-deadlines`. | Winston (Architect) |
| 2026-10-04 | 0.1.8 | Web search domains: `SEARCH_DOMAINS` (web_search `allowed_domains`) split from `SOURCE_DOMAINS` (citation allow-list) after production 400s for crawler-blocked sites; one narrowed retry (§5.2). | Winston (Architect) |
| 2026-10-04 | 0.1.9 | Brief writing on Haiku 4.5 (F7 amended): `MODEL_COMPOSER` defaults to `claude-haiku-4-5`; request building is model-aware via `MODEL_CAPABILITIES` (§3 LLM model row). | Winston (Architect) |
| 2026-10-05 | 0.1.10 | First scheduled run (2026-10-05): macro was cut off at its 05:05 soft deadline. Macro now runs alongside the sector step with a 05:15 deadline, a 15-minute attempt timeout and one retry; sector and analyst calls use the Batches API when there is time, with the usual sync fallback (§5.2). | Winston (Architect) |
| 2026-10-08 | 0.1.11 | Story 3.12 (founder cost request): schedule an hour earlier (collect 03:30, analyze + macro 03:45, macro/sector soft deadline 04:35, research batch cutoffs 04:25 / 05:15, analyze job timeout 125 min) so batches get 40+ minutes; crons built from `*_START_ET` settings. `RESEARCH_COST_MODE` (lean default: fewer web searches) and the repeat filter (`REPEAT_FILTER_ENABLED`, memory = earlier `ticker_digests`). All reversible by env (§3 Analyze row, §16 Scheduler row, CONTRACTS §repeat-filter). | James (Dev) |
| 2026-10-09 | 0.1.12 | Story 8.2 (PRD F30, built before go-live behind switches): §5.2 `filings` stage row and CLI stages, new §5.6 filing changes (flow, switches, why after the analysts), §9 migration `20261009000000_filing_changes.sql` and RLS row. `infra/deploy.sh`: the analyze job runs `analyze,macro,filings`; `FILING_CHANGES_*` env. | Winston (Architect), via Dev (James) |
| 2026-10-09 | 0.1.13 | Story 11.1 (PRD F30, built before go-live behind switches): new §5.7 connect-the-dots themes (code-built in compose from shared research, no AI call; reviewer checks and removal; email and web display; `THEMES_*` registered as a gated feature next to `FILING_CHANGES_*`). | Winston (Architect) |

---

## 2. High Level Architecture

### 2.1 Technical Summary
The pipeline is batch-first and shared-research-first. Every NYSE trading morning, Cloud Scheduler
starts Cloud Run Jobs:
1. **Collect:** raw facts for each *unique* held ticker (SEC EDGAR + a `MarketDataProvider`, currently Finnhub).
2. **Analyze:** one shared, cited digest per ticker (Claude `claude-opus-5` + allow-listed web search), plus one market digest.
3. **Compose:** one brief per user (Message Batches).
4. **Review:** every brief is checked against the advice policy (deterministic checks, then an LLM review).

A deliverer job runs every 15 minutes and emails each brief at the user's local time through Resend.
Users reply by email, or chat on the web, with an educational assistant. It has tools and a curated
knowledge base, and no open web. Postgres (Supabase) is the only integration point between services.
Row-level security (RLS) protects user data from the browser. The Python workers use a service-role
connection. Cost is bounded three ways: sharing per-ticker research across users, the quiet-ticker
shortcut, and a daily LLM budget with graceful degradation. Compliance rules (disclaimers, opt-outs,
format-only personalization) are enforced in code, not left to prompts.

### 2.2 High Level Overview
- **Style:** a modular monolith per runtime. There are three deployables and no message bus. Stages
  talk only through Postgres rows.
- **Repo:** monorepo (`apps/web`, `services/research`, `services/chat`, `supabase`, `infra`, `scripts`, `docs`).
- **Scheduling:** Cloud Scheduler triggers each stage job on its own. Each stage has a hard deadline in
  code (D7, NFR15). Stages are idempotent per date, so a manual rerun is safe.
- **Primary flow:** holdings → unique tickers → digests → per-user brief → review → delivery → reply-chat.

### 2.3 Diagram
```mermaid
flowchart LR
  subgraph Users
    B[Browser]
    M[Email inbox]
    P[Phone SMS - flag gated]
  end
  subgraph Vercel
    W["apps/web - Next.js 16"]
  end
  subgraph Supabase
    A[Auth]
    DB[("Postgres + RLS + pgvector")]
  end
  subgraph GCP["Google Cloud Run"]
    SCH[Cloud Scheduler]
    RJ["research jobs: collect, analyze+macro, compose+review, deliver, summary"]
    CH["chat service - FastAPI"]
    SM[Secret Manager]
  end
  subgraph External
    ED[SEC EDGAR]
    FH["Finnhub via MarketDataProvider"]
    CL["Claude API claude-opus-5"]
    VO[Voyage embeddings]
    RS[Resend]
    TW[Twilio]
  end
  B --> W
  W --> A
  W --> DB
  W -- "POST /chat + shared secret" --> CH
  SCH --> RJ
  RJ --> DB
  RJ --> ED
  RJ --> FH
  RJ --> CL
  RJ --> RS
  RJ -. SMS_ENABLED .-> TW
  RS --> M
  M -- reply --> RS
  RS -- "inbound + events webhooks" --> CH
  P -. SMS .-> TW
  TW -- webhook --> CH
  CH --> DB
  CH --> CL
  CH --> VO
  CH --> RS
  SM -.-> RJ
  SM -.-> CH
```

### 2.4 Architectural Patterns
- **Shared research, per-user composition:** one digest per (ticker, date), reused by every holder. Cost
  grows with unique tickers, not with users × tickers.
- **Stage pipeline over a database:** each stage reads the previous stage's rows and upserts its own.
  Stages can be rerun alone (`research.run --stage X --date D [--user]`), and there is no queue to operate.
- **Deadline-driven degradation:** every stage has a hard ET deadline. Past it, the stage writes a
  degraded but valid output (raw-data digest, fallback macro, no brief) and alerts, rather than making
  later stages late.
- **Code-inserted compliance:** disclaimers, footers, the GSM-7 filter, opt-out keywords, and the
  personalization mode are handled deterministically around the model, never by the model.
- **Protocol + fake adapters:** `LLMClient`, `MarketDataProvider`, `Storage`, `Senders`, and
  `EmailSender` are Python Protocols with in-memory or fake implementations. Tests and `--dry-run` need
  no network.
- **Signed stateless tokens:** HMAC tokens for unsubscribe and tracked links, so emailed links work
  without a session.
- **Service role behind the server boundary:** the browser only ever holds the anon key plus the user's
  JWT. Anything privileged runs server-side.
- **Flags over branches:** `PERSONALIZATION_MODE`, `SMS_ENABLED`, `DATA_LICENSE_CONFIRMED`,
  `PIPELINE_ENABLED`, and `LLM_DAILY_BUDGET_USD` switch behavior without code changes.

---

## 3. Tech Stack

Versions come from `apps/web/package.json`, `services/*/pyproject.toml`, Dockerfiles, CI, and the
devcontainer. A caret or `>=` means the lockfile (web) or the resolver (Python) picks the exact version.
The Python services have **no lockfile yet** (see Next Steps).

| Category | Technology | Version | Purpose | Rationale |
|---|---|---|---|---|
| Web framework | Next.js (App Router, `--webpack`) | **16.3.5** (plan said 15; C8 accepted) | Pages, server actions, route handlers | Built and deployed on Vercel. Webpack build avoids native SWC issues on the founder's machine. |
| UI runtime | React / React DOM | 19.2.8 | UI | Next 16 peer |
| Language (web) | TypeScript | ^5 | Type safety | |
| Styling | Tailwind CSS (`@tailwindcss/postcss`) | ^4 | Styling | No component library yet; system fonts |
| Validation (web) | zod | ^4.6.5 | Form, API, and contract validation | |
| Supabase client | `@supabase/supabase-js` / `@supabase/ssr` | ^2.116.0 / ^0.12.7 | Auth + data with cookies | |
| Web tests | Vitest / Playwright | ^5.0.1 / ^1.63.0 | Unit / E2E | |
| Lint (web) | ESLint + eslint-config-next | ^9 / 16.3.5 | | |
| Node runtime | Node.js | 22 (CI, devcontainer) | Build and Vercel runtime | |
| Python runtime | CPython | 3.12 (`python:3.12-slim`) | Both services | |
| LLM SDK | `anthropic` | >=1.6,<2 (research), >=1.6 (chat) | Claude Messages, Batches, web search | Official SDK |
| LLM model | `claude-opus-5` (founder testing: `claude-sonnet-5` for research and the reviewer verdict, `claude-haiku-4-5` for brief writing, i.e. the composer and the reviewer's rewrite) | per-agent env `MODEL_*` | All agents | PO decision (F7, amended 2026-10-04); adaptive thinking and `output_config.effort`, except where `MODEL_CAPABILITIES` in `config.py` says a model lacks them (Haiku 4.5: no adaptive thinking, no `effort`, so neither is sent; structured outputs and Batches still work); `fallbacks: "default"` with beta `server-side-fallback-2026-07-01`, only for `FALLBACK_MODELS` |
| HTTP (Python) | httpx | >=0.28,<1 (research), >=0.27 (chat) | EDGAR, Finnhub, Resend, Twilio REST | No vendor SDKs |
| Settings | pydantic / pydantic-settings | >=2.9 / >=2.6 (research); >=2.7 / >=2.4 (chat) | Models + env config | |
| DB driver | psycopg[binary] (+ psycopg-pool in chat) | >=3.2 | Direct Postgres (service role) | |
| API server | FastAPI + uvicorn[standard] + python-multipart | >=0.115 / >=0.30 / >=0.0.9 | Chat webhooks and `/chat` | |
| Templates | Jinja2 | >=3.1,<4 | Email HTML and text | |
| Python tests / lint | pytest, pytest-asyncio, respx, ruff | >=8.3, >=0.24, >=0.22, >=0.8 | Fixture tests, lint | |
| Database | Supabase Postgres + `pg_trgm` + `pgvector` | Supabase-managed (PG 15+) | Data, auth, RLS, KB vectors | One store for TS + Python |
| Auth | Supabase Auth (email + password, email confirmation) | managed | Accounts | |
| Embeddings | Voyage `voyage-3.5` (1024-dim) | API | KB search; optional, FTS fallback | Matches `vector(1024)` |
| Email | Resend (outbound, inbound, webhooks) | REST API | Brief delivery, reply-to-chat, bounces | |
| SMS | Twilio Programmable Messaging | REST 2010-04-01 | Flag-gated | |
| Market data | SEC EDGAR (free) + Finnhub (founder-only, D3) | REST | Filings, quotes, news, calendars | Behind `MarketDataProvider` |
| Compute | Cloud Run Jobs + Service, Cloud Scheduler, Artifact Registry, Cloud Build, Secret Manager, Cloud Monitoring | managed, region `us-east1` | Backend | Scale to zero; close to ET markets |
| Web hosting | Vercel | managed | `apps/web` | |
| CI | GitHub Actions (`dorny/paths-filter@v3`, `supabase/setup-cli@v1`) | | Lint, test, build, E2E | Founder's Windows machine can't build (Smart App Control) |
| Dev env | Codespaces devcontainer (Ubuntu 24.04, Node 22, Py 3.12, docker-in-docker) | | Local stack | |
| Error tracking | Sentry | to add (NFR20) | Web + both services | |

---

## 4. Data Models

Tables are defined in `supabase/migrations/`. JSON column shapes are in `docs/CONTRACTS.md`.

| Model | Purpose | Key attributes | Relationships |
|---|---|---|---|
| **Profile** | Account settings + questionnaire | `timezone`, `delivery_channel`, `delivery_time`, `questionnaire` jsonb, `email_verified`, `phone_verified`, `sms_opted_out`, `email_unsubscribed`, `email_suppressed_at` | 1:1 auth.users (cascade) |
| **Security** | Symbol master (seeded) | `symbol` PK, `type` (stock/etf/mutual_fund/adr/reit/other), `cik` | Referenced by holdings, watchlist |
| **Holding / Watchlist** | What each user covers | `symbol`, optional `shares`/`weight_pct`, `account_type` | user (cascade) |
| **RawTickerData** | Collector output per (symbol, date) | `data` jsonb, including `errors[]` | shared |
| **TickerDigest / MarketDigest** | Shared analysis per day | `digest` jsonb, `model`, tokens | shared, read-only to users |
| **Brief** | One per (user, date) | `items` jsonb, `html`/`markdown`/`sms_text`, `review_status`, `status`, `release_*`, `ready_at` | user (cascade) |
| **Delivery** | Send attempts | `channel`, `provider_id`, `status` (sent/failed/bounced/delivered/complained) | brief, user (cascade) |
| **Conversation / Message** | Chat audit trail | `channel` (web/sms/email), `content_blocks`, `model`, tokens | user (cascade) |
| **Consent** | Append-only TCPA/CAN-SPAM proof | `type`, exact `consent_text`, `version`, `ip`, `user_agent`, `user_hash` | user (**set null**, C12) |
| **KbChunk** | Curated KB | `corpus_version`, `topic`, `embedding`, `fts` | none |
| **Invite** *(new)* | Beta gate: single-use link token | `token_hash` (sha256, unique), optional `email` binding, `created_by`, `expires_at`, `accepted_*`, `revoked_at` | accepted user (cascade) |
| **PipelineRun** *(new)* | Stage execution ledger | `run_date`, `stage`, `status`, `deadline_at`, `deadline_missed`, `counts` | used by llm_usage |
| **LlmUsage** *(new)* | Cost ledger | `usage_date`, `stage`, `model`, tokens, `web_search_requests`, `cost_usd` | run (set null), user (set null) |
| **OpsAlert** *(new)* | Alert dedupe | `kind`, `dedupe_key` unique | none |
| **LinkClick** *(new)* | Engagement (D16) | `kind` (source/brief/report_issue/survey/archive_view), `url` | user, brief (cascade) |
| **DelayNotice** *(new)* | O1 content-free notice for an unresolved flagged brief | `notice_date`, `reason` (flagged), `channel`, `variant`, `status`, `provider_id` | user (cascade), brief (set null) |
| **IssueReport** *(new)* | Reports + weekly survey (D17) | `kind`, `rating`, `message`, `status` | user (cascade), brief (set null) |

---

## 5. Components

### 5.1 Web app (`apps/web`, Vercel)
- **Responsibility:**
  - Invite-gated signup and login with clickwrap consent.
  - Onboarding: holdings autocomplete, CSV import, and the mode-aware questionnaire.
  - Settings: delivery, resubscribe, delete account.
  - Dashboard, brief archive, web chat proxy, unsubscribe confirm and act, `/r/{token}` redirect, report
    and survey forms, and `/admin`.
- **Interfaces:**
  - Server actions (`src/lib/actions/*`, `src/app/(auth)/actions.ts`).
  - Route handlers `POST /api/chat`, `GET|POST /api/unsubscribe`.
  - Pages `/unsubscribe`, `/unsubscribed`.
  - Planned: `/r/[token]`, `/briefs/[date]/report`, `/feedback/weekly`, `/admin/*`.
- **Dependencies:**
  - Supabase: the user-session client (RLS), and the service-role client `src/lib/supabase/admin.ts`
    (server-only, guarded by `import "server-only"`).
  - The chat service.
- **Flags:** `src/lib/flags.ts` reads `NEXT_PUBLIC_PERSONALIZATION_MODE` and `NEXT_PUBLIC_SMS_ENABLED`.
  Admin, gate, and budget variables are server-only.
- **Auth refresh:** `src/proxy.ts` (Next 16's replacement for `middleware.ts`) refreshes the session. Its
  matcher must exclude every public token route: `/unsubscribe`, `/api/unsubscribe`, `/r/`.

### 5.2 Research service (`services/research`, Cloud Run Jobs)
The CLI entry point is `python -m research.run --stage {collect,macro,analyze,filings,compose,review,deliver,all} --date --user --symbols --dry-run --fixtures --no-batch --force`.

| Stage | Module | Model use | Output |
|---|---|---|---|
| Collect | `collect/collector.py`, `edgar.py` (≤ 10 req/s global limiter, `SEC_USER_AGENT`), `market_data.py` (`MarketDataProvider` protocol), `finnhub.py` | none | `raw_ticker_data` |
| Analyze | `agents/ticker_analyst.py` | Research call with `web_search_20260209` (`allowed_domains` = `SEARCH_DOMAINS`, `max_uses` per `RESEARCH_COST_MODE`: lean 2 / full 5, macro 4 / 8, sector 2 / 3, each overridable by `*_WEB_SEARCH_MAX_USES`; sector and macro search the same list). *(Story 3.12)* While `REPEAT_FILTER_ENABLED`, the analyst's user turn lists the ticker's items from the last `REPEAT_LOOKBACK_DAYS` digests and `finalize_digest` drops repeats (CONTRACTS §repeat-filter). The search list is reputable news and primary sources; a domain that blocks the crawler is removed automatically and should be pruned from config (CONTRACTS §source-domains). `SEARCH_DOMAINS` is `SOURCE_DOMAINS` minus `CRAWLER_BLOCKED_DOMAINS` (sites that block Anthropic's crawler; web search rejects a request that lists one). If the API still names a blocked site, the call is retried once without it and a WARNING (`web_search dropped crawler-blocked domains: ...`) lists the dropped domains; it never retries with an unrestricted search. `SOURCE_DOMAINS`, which keeps those sites, is the citation allow-list (`clean_sources`, reviewer), then a structuring call with JSON schema output. Quiet tickers and funds skip the LLM. **Hybrid batches (founder decision 2026-10-05):** in a scheduled run the sector and analyst calls go to the Batches API first (`BatchingLLM`, 50% off): concurrent research calls share one batch, then their structuring calls. Research batches are waited for until `BATCH_CUTOFF_SECTOR_ET` (04:25) / `BATCH_CUTOFF_ANALYZE_ET` (05:15; Story 3.12, were 05:05 / 05:20), structuring batches until stage deadline − 10 min; whatever isn't back runs synchronously (`LLM_SYNC_CONCURRENCY` 8). `RESEARCH_BATCH_ENABLED=false` makes every call synchronous (compose and review too); manual runs (`--no-batch`, `--ignore-deadlines`) are synchronous for sector and analysts. A batch is only submitted with at least `BATCH_MIN_WAIT_MINUTES` (8) to wait; a stage that starts later than its cutoff − 8 min runs all sync, and a cancelled batch is drained for at most 45 s. Each stage logs `llm mode stage=...` with the mode and the reason. The analysts can't start with macro and sector: their prompt carries the macro and sector items, and sector items decide which quiet tickers wake (F17). | `ticker_digests` |
| Macro | `agents/macro.py` | One research + structure call, always synchronous (one call pair a day; a batch would save about $0.15 and could outlast the window). Runs alongside the sector step from 03:45 with soft deadline 04:35 (Story 3.12; was 04:45 / 05:15); an attempt is cut off after `MACRO_ATTEMPT_TIMEOUT_MINUTES` (15) and retried once if `MACRO_MIN_RETRY_MINUTES` (6) remain. The analysts wait for it. Index proxies SPY/QQQ/DIA/IWM. | `market_digests` |
| Filings *(Story 8.2; off by default)* | `agents/filing_changes.py`, `collect/filing_sections.py`, `collect/edgar.py` | One synchronous structured call per new 10-K/10-Q of a held stock (`MODEL_FILING_CHANGES`, Sonnet 5), on only the changed passages that code found. Runs in the `research-analyze` job after the analysts, under the analyze deadline. See §5.6. | `filing_changes` |
| Compose | `agents/composer.py` | Message Batches (sync with `--no-batch` or the deadline fallback). Mode-aware context. | `briefs` (draft) |
| Review | `agents/reviewer.py`, `policy.py` | Regex pre-check, then an LLM verdict. Pre-check findings are fixed by code before each review (Story 4.15). A failure drops only the objected-to parts by code (Story 4.14), or re-words flagged items with the one cheap-model rewrite (4.15); at most 4 review rounds (`REVIEW_MAX_ROUNDS`), then flag; held too when what's left isn't worth sending. Render check (disclaimer, footer, unsubscribe). | `briefs` ready or flagged |
| Deliver | `deliver/deliverer.py`, `email.py` (Resend, `Idempotency-Key`, List-Unsubscribe headers), `sms.py`, `render.py` (Jinja + GSM-7) | none | `deliveries`, brief status |
| Summary *(to build)* | `ops/summary.py` | none | ops email |

Shared pieces:
- `agents/claude_client.py`: refusal fallback, `pause_turn` continuation, max_tokens retry, batches.
  Planned: usage ledger and deadline-aware batches.
- `calendar_utils.py`: NYSE holidays for 2026–2027.
- `db.py`: `Storage` protocol, with a Postgres implementation and an in-memory one.
- `models.py`: pydantic mirrors of CONTRACTS.
- Locks: Postgres advisory locks (`pg_try_advisory_lock(hashtext('deliver:<brief_id>'))`).

### 5.6 Filing changes (Story 8.2; PRD F24, F30)
Contract: CONTRACTS §filing-changes. Built before go-live and **off by default** (F30): `FILING_CHANGES_ENABLED`
(everyone) and `FILING_CHANGES_FOUNDER_PREVIEW` (readers whose email is in `ADMIN_EMAILS`). With both false, `run.py`
drops the `filings` stage before anything else, so there is no `pipeline_runs` row, no EDGAR call and no model call,
and the composer never reads `filing_changes`. `Settings.feature_active` / `feature_visible_to` are the pattern for the
next E8–E11 features.

Flow, inside the `research-analyze` job (`--stage analyze,macro,filings`), after the analysts:
1. **Scope:** held symbols of the readers the switches allow (no watchlist names, no ETFs or funds).
2. **Candidates:** 10-K/10-Q filings (no `/A`) in `raw_ticker_data` for the last `FILING_CHANGES_LOOKBACK_DAYS`
   days with no `filing_changes` row, oldest first. A network failure leaves no row, so the next run retries.
3. **Prior filing:** from the submissions list the collector already reads: previous 10-K; for a 10-Q the same
   quarter a year earlier, else the previous 10-Q.
4. **Code diff:** both main documents through `EdgarClient.document` (same User-Agent and 10 req/s limiter as
   collect, 25 MB cap). `filing_sections.compare_filings` keeps Risk Factors, Legal Proceedings and MD&A, finds
   added / removed / reworded paragraphs, drops figure-only updates, and caps the passages (about 20k tokens).
5. **One model call** with a JSON schema; code checks ids, sections, lengths, importance, advice phrases and judgment
   words (`policy.JUDGMENT_WORDS`); then a **review call** (`MODEL_REVIEWER`) checks the whole summary against the
   changed passages (QA S1). One rewrite on any rejection, else `failed`. The headline is built by code from the
   counts. Sections whose layout changed too much are left out first (QA S4), and pairing is bounded in time (QA S3).
6. **Store** one row (`brief_date` = next trading day). Budget gate before each filing; no new filing after the
   analyze deadline − 10 min.
7. **Compose (next trading day):** `context_for` loads ready rows only for readers the switches allow; the item goes
   first in Company with both filings as sources and `filing_change_id`; the reviewer gets the summaries as evidence.
8. **Web:** `/briefs/filings/[id]` (protected by the `/briefs` prefix). The table is service role only (QA S2); the
   page reads one `ready` row on the server only when the web-side switches (`FILING_CHANGES_ENABLED`, or
   `FILING_CHANGES_FOUNDER_PREVIEW` plus `ADMIN_EMAILS`) allow the reader and the reader holds or watches the stock.

Why after the analysts and not before: it keeps the brief's critical path unchanged (the analysts and macro keep their
time), the 05:45 deadline has 20-30 minutes of slack on a normal day, and AC5 shows the summary the next trading day
anyway. Why synchronous: a few filings a day, seasonal; a batch would save about $0.03 per filing and add waiting.

### 5.3 Chat service (`services/chat`, Cloud Run Service)

**Endpoints:**
- `GET /health` (use this on Cloud Run, which reserves paths ending in "z") and `GET /healthz` (local/compose).
- `POST /chat`: requires `X-Service-Secret`, compared in constant time.
- `POST /webhooks/sms`: Twilio signature checked against `CHAT_PUBLIC_BASE_URL` or the forwarded headers.
- `POST /webhooks/email`: shared secret in the `X-Webhook-Secret` header or HTTP Basic auth.
- `POST /webhooks/email-events` *(to build)*: Resend events, verified by Svix signature.

**Core modules:**
- `assistant.py`: tool loop with max iterations, a directive-language guard with regenerate or fallback,
  and code-inserted disclaimers.
  - **Guard retry message shape (model-aware):** the regenerate call adds a reminder naming the rules
    that were hit. A mid-conversation `{"role": "system"}` entry inside `messages` is used only for
    models in the allowlist `MID_CONVERSATION_SYSTEM_MODELS` (`claude-opus-5`, `claude-opus-5-5`). Any
    other `MODEL_CHAT` gets the reminder as an extra top-level `system` text block after the cached
    prompt, and `messages` is unchanged. Extend the allowlist only after checking that the model accepts
    `role: "system"` in `messages`. The stored transcript records the reminder either way.
- `policy.py`: system prompt that is mode-aware; a cacheable policy prefix, then the user section.
- `tools.py`: the only four tools, `get_todays_brief`, `get_holdings`, `get_ticker_digest`,
  `search_knowledge_base` (RRF merge of FTS and vector).
- `keywords.py`: STOP/START/HELP plus plain-language opt-out, run before any LLM call, after the
  CONTRACTS SMS-002 normalization (NFKC, curly quotes, emoji dropped, opt-out word plus filler such as
  "please stop"). A STOP or START from a number with no profile is still recorded as a user-less consent
  (SMS-001). Email replies use the narrower unambiguous-phrase list in CONTRACTS ("Inbound email",
  PRD O4), not the SMS patterns.
- `rate_limit.py`: daily cap across channels.
- `email_inbound.py`: parse, strip quotes, detect automated mail, threading headers, Resend sender.
- `twilio.py`: signature check, TwiML, REST sender.
- `kb/ingest.py` and `kb/corpus/*.md`: versioned corpus, embeddings optional.

**Concurrency:**
- The thread pool has 16 workers.
- The SMS webhook answers within `SMS_SYNC_REPLY_SECONDS` (10 s) or returns empty TwiML and replies
  later over REST. This needs `--no-cpu-throttling`, which deploy.sh sets.

### 5.4 Deliverer
The deliverer is part of the research image, but it is its own job (`research-deliver`) with no
automatic retries.

On each tick (every 15 min):
1. Load onboarded profiles and today's brief for each user's local date.
2. **Due** means: `status = 'ready'`; review passed, rewritten, or flagged-and-released before 12:00
   local; and the user's local time is at or after `delivery_time`.
3. Take the advisory lock, re-read the brief, and apply the skip rules: email unsubscribed or suppressed;
   SMS disabled, opted out, or unverified, or the number itself opted out
   (`sms_number_opted_out(phone)`, reason `sms: number opted out`; queried only when SMS would otherwise
   be sent).
4. Send with the Resend idempotency key `brief-<id>-email`, write a `deliveries` row, and set the brief
   to `delivered`, `failed`, or `skipped`.
4a. **Delay notice (PRD O1, CONTRACTS §brief-release):** if the user's brief is `flagged` with no
   `release_action` and their delivery time has arrived, send the content-free notice once
   (idempotency key `brief-<id>-delay-email`). It is recorded in `delay_notices` (claim a `queued` row,
   send, then mark `sent` or `failed`; unique per user, day, and channel), never in `deliveries`, and does
   not change the brief's status, so a later Release still sends the brief. P1 default: flagged briefs
   only.
5. **Watchdog** *(to build)*: check `pipeline_stage_latest` against deadlines, and look for briefs still
   undelivered 10 minutes after their time. Alert through `ops_alerts`.

### 5.5 Admin (`/admin` in the web app)
- **Access:** server components and server actions call `requireAdmin()`. It compares the Supabase user's
  confirmed email with `ADMIN_EMAILS` and returns 404 otherwise, then uses the service-role client. There
  is **no DB admin role** (D18). All admin reads of ops tables go through the service role.
- **Views:**
  - Today's `pipeline_stage_latest` with deadline misses.
  - `llm_spend_daily` against `LLM_DAILY_BUDGET_USD`.
  - The flagged queue: brief, review notes, sources, Release/Discard (§8.7).
  - Invites: create and revoke, with cap usage and the license gate.
  - Issue reports with triage, and engagement metrics.

```mermaid
flowchart TB
  subgraph web[apps/web]
    UI[Pages and server actions] --> SC[Supabase session client - RLS]
    UI --> AC[Service-role client - server only]
    UI --> API["/api/chat proxy"]
  end
  subgraph research[services/research]
    RUN[run.py CLI] --> COL[collect] --> ANA[analyze + macro] --> COM[compose] --> REV[review]
    RUN --> DEL[deliver + watchdog]
    COL & ANA & COM & REV & DEL --> STO[Storage protocol]
    ANA & COM & REV --> LLM[LLMClient protocol]
  end
  subgraph chat[services/chat]
    APP[FastAPI app] --> KW[keywords] 
    APP --> AS[assistant] --> TL[4 tools] 
    AS --> POL[policy + guard]
  end
  SC & AC --> PG[(Postgres)]
  STO --> PG
  TL --> PG
  API --> APP
```

---

### 5.7 Connect-the-dots themes (Story 11.1; CONTRACTS §themes)
Built by code in the compose stage, not by a model, to keep the brief impersonal (E11 compliance check; the per-ticker
research is shared, and the per-reader composer text is what varies, so themes avoid it).
- `research/agents/themes.py` `build_themes(holdings, shared)`: candidates = story URLs (`url_key`, built on
  `repeats.normalize_url`) cited on 2+ of the reader's holdings in today's brief, minus market-wide and whole-portfolio
  stories; ranked by holdings touched, then importance; at most 2; text from a fixed template with the shared item's
  headline. `composer.context_for` calls it only when `settings.feature_visible_to("themes", email)`
  (`THEMES_ENABLED`, or `THEMES_FOUNDER_PREVIEW` + `ADMIN_EMAILS`), using `ticker_analyst.load_shared_context` for the
  shared headlines; `finalize_brief` copies `ctx.themes` into `Brief.themes`, which serializes only when non-empty.
- Review: `reviewer._theme_checks` (deterministic) and `THEME_REVIEW_RULES` in the review request when themes exist; a
  failed theme is dropped by code (`ctx.themes = []`), never rewritten (CONTRACTS §themes).
- Render: `render.py` passes the first theme to the email templates; `apps/web` `BriefView` shows the panel from
  `briefs.items.themes`. No migration (JSON column), no new table, no new AI call, no new stage.

### 5.8 Learn-as-you-read glossary (Story 11.2; CONTRACTS §glossary)
Curated content plus code in the web app; no model call, no new stage, no table, no migration.
- **Store:** `services/chat/chat/kb/glossary.md` (versioned by `glossary_version`, next to the KB corpus but not
  ingested). `chat/kb/glossary.py` parses and validates it (60+ terms, three levels of at most 60 words, FR35 source
  hosts, KB topics, figure ids, unique aliases, advice wording) and writes the committed web copy
  `apps/web/src/lib/glossary-data.json`. CI: chat tests (validity, JSON in sync, chat guard), research tests (the
  reviewer's deterministic word lists on the JSON), web tests (matching, levels, figure coverage).
- **Web:** the brief page (server) decides `glossary = { level } | null` from `glossaryVisibleTo(email)`
  (`GLOSSARY_ENABLED`, or `GLOSSARY_FOUNDER_PREVIEW` + `ADMIN_EMAILS`) and the reader's `chat_glossary`;
  `BriefView` → `HoldingView` runs `markCardTerms` (pure code) and renders each marked term as the client component
  `GlossaryTerm` with only its own entry. The JSON is imported only by server code. `null` renders the page exactly as
  before.
- **Chat:** `/chat?q=` pre-fills the input ("Ask in chat"), never auto-sends.

## 6. External APIs

| API | Used by | Auth | Rate limits (design to) | Licensing and compliance notes |
|---|---|---|---|---|
| **SEC EDGAR** (`sec.gov/cgi-bin`, `data.sec.gov/submissions`, `company_tickers*.json`) | collect, seed script | None; **descriptive `User-Agent` with contact email required** (`SEC_USER_AGENT`) | ≤ 10 req/s total per IP (fair access). One process-wide limiter (`sec_min_interval_seconds=0.11`). | Public-domain government data. Link to filings, don't mirror. |
| **Finnhub**, behind `MarketDataProvider` (quote, company-news, earnings calendar, dividends, symbol list) | collect, macro index quotes, seed | `X-Finnhub-Token` header | **Free tier: 60 calls/min** (plus a per-second cap). The current client spaces calls 0.05 s apart, which is too fast; use `FINNHUB_MIN_INTERVAL_SECONDS=1.05` with one limiter shared by collect and macro. About 5 calls per symbol means about 180 symbols fit in the 15-minute collect window. Retry 429 with backoff. | **Free tier is personal use and forbids redistribution (brief R2).** Founder-only until `DATA_LICENSE_CONFIRMED=true` (D3). News is summarized and linked, never republished. A commercial vendor adapter is Story 6.3. |
| **Claude API** (`claude-opus-5`) | analyze, macro, compose, review, chat | Workload Identity on Cloud Run; `ANTHROPIC_API_KEY` locally (§11.5) | Organization tier RPM/ITPM/OTPM limits. Bounded by `ANALYST_CONCURRENCY` (6) and `LLM_SYNC_CONCURRENCY` (4). Batches: up to 100k requests per batch; most finish within 1 hour, but they can take up to 24 hours, **so deadlines, not expectations, govern (§8.2)**. | List price $5 per MTok input, $25 per MTok output. Batches cost 50%. Web search is billed per 1,000 searches. Refusal `fallbacks` is rejected by Batches, so refused batch items are retried synchronously (as built). All outputs are stored for recordkeeping (NFR5). |
| **Voyage AI** (`voyage-3.5`) | chat KB ingest + query | `VOYAGE_API_KEY` | Low volume (KB ingest one-off, one embedding per chat search) | Optional. FTS fallback when the key is unset. |
| **Resend** | deliverer (send), chat (reply send, inbound webhook, events webhook), web (admin/issue alert email) | Bearer `RESEND_API_KEY`; webhooks: Svix signature (`RESEND_WEBHOOK_SECRET`) / inbound shared secret | Default account limit is a few requests per second. The deliverer sends sequentially, which is fine at 25 users. | CAN-SPAM: postal address (D14), working unsubscribe, SPF/DKIM/DMARC on the sending domain, `List-Unsubscribe` + `List-Unsubscribe-Post` (RFC 8058). |
| **Twilio** | chat (inbound webhook, REST replies), deliverer (brief SMS) | Basic auth SID/token; webhook `X-Twilio-Signature` HMAC-SHA1 | 10DLC campaign throughput. Sole-proprietor brands are limited to about 1 message segment per second and low daily carrier caps (verify at registration). Brief SMS ≤ 5 segments. | **`SMS_ENABLED=false`** until 10DLC approval. STOP/HELP always handled (FCC 2025 revoke-by-any-reasonable-means). Opt-in consent text stored verbatim. |
| **FRED** | (reserved) macro calendar | `FRED_API_KEY` | 120 req/min | Not called by current code. Keep optional. |

---

## 7. Conflict Resolutions (PRD §7.1)

| # | Conflict | Resolution | Where recorded |
|---|---|---|---|
| C1 | Plan's weight ranking and goal framing | Superseded by `format_only` (PO). The plan is historical. | This table |
| C2 | CONTRACTS brief `intro` says "tying news to goals" | `intro` is general educational context in `format_only`, and may relate to stated goals only in `goal_aware`. Item ordering and `relevance_to_goals` are documented per mode. | CONTRACTS §brief (edited) |
| C3 | Advice policy "Allowed" includes relating events to stated goals | Qualified as `goal_aware`-only. In `format_only`, goal/risk/weight framing is a violation the reviewer checks. | CONTRACTS §advice policy (edited) |
| C4 | No `sms_opt_in` / `email_resubscribe` consent types | Added by dropping and re-adding `consents_type_check`. START → `sms_opt_in`; Settings resubscribe → `email_resubscribe`. | Migration `20260916010000`; CONTRACTS SMS section |
| C5 | Plan stage times vs D7 | **D7 confirmed.** Collect 04:30, analyze+macro 04:45 (deadline 05:45), compose 05:45 (deadline 06:15), review chained right after compose (deadline 06:50). Deliverer every 15 min all day. Summary 03:30 Tue–Sat. Keep per-stage Scheduler triggers (as built in `infra/deploy.sh`) and enforce deadlines in code. | CONTRACTS §pipeline-schedule; §8.1; Required Code Changes |
| C6 | Web delivery-time options 05:00–21:45 | 07:00–21:00 local for email, 08:00–20:45 for SMS (15-min margin inside the TCPA 8am–9pm window), quarter hours, validated server-side too. | Required Code Changes |
| C7 | 3-hour batch timeout, no sync fallback | Deadline-driven: cancel at deadline − 10 min, harvest succeeded results, finish synchronously, give up at the deadline. | CONTRACTS §pipeline-schedule; §8.2; Required Code Changes |
| C8 | Plan Next 15 vs repo Next 16.3.5 | Accept 16.x. It uses `proxy.ts` instead of `middleware.ts`, and webpack builds. | §3 |
| C9 | Brief SMS could reach about 6 segments | D13: brief SMS = body + link + SMS footer only. `DISCLAIMER_SMS` only on the first chat SMS reply of the day. A disclaimer placement table was added. | CONTRACTS §Disclaimer (edited) |
| C10 | Quiet rule mentions splits, but splits aren't collected | Drop splits from the rule for the MVP. Mutual funds are always quiet (D9). A future `splits[]` must be added to raw data first. | CONTRACTS conventions (edited) |
| C11 | No invites, usage or run ledgers, clicks, reports, admin env | Tables `invites`, `pipeline_runs` (+ `pipeline_stage_latest` view), `llm_usage` (+ `llm_spend_daily`), `ops_alerts`, `link_clicks`, `issue_reports`; brief release audit columns; email suppression columns; env `ADMIN_EMAILS`, `ADMIN_ALERT_EMAIL`, `BETA_MAX_USERS`, `DATA_LICENSE_CONFIRMED`, `LLM_DAILY_BUDGET_USD`, `PIPELINE_ENABLED`, `LINK_SIGNING_SECRET`, `RESEND_WEBHOOK_SECRET`, deadlines. | Migration; CONTRACTS new sections; `.env.example` |
| C15 | UX review overrides PRD D2: email-bound invites break aliases, Hide My Email, and work vs. personal addresses | **Single-use link tokens.** `invites.token_hash` stores sha256 of the raw token (never stored). `email` is an optional binding. Signup passes `invite_token` in `signUp` metadata. The `auth.users` BEFORE INSERT trigger claims the invite atomically (hash match, open, unexpired, email match if bound) and strips the token from `raw_user_meta_data`; the AFTER INSERT trigger sets `accepted_user_id`. The D3 license gate (email must be in `ADMIN_EMAILS` while `DATA_LICENSE_CONFIRMED=false`) is enforced in app code. `create_invite()` is a service-role-only SQL function that returns the raw token (§11.6). | Migration; CONTRACTS §beta-access; §16 row 9 |
| C12 | Consents cascade-deleted with the user | `consents.user_id` nullable with `on delete set null`, plus a `user_hash` (sha256 of user id) set by trigger and backfilled. | Migration; CONTRACTS §deletion |
| C13 | **Security:** RLS "own profile update" lets a user update any column of their profile, including `phone_verified` and `email_verified`. A user could mark someone else's number verified and have texts sent to it. | **BEFORE UPDATE trigger `profiles_guard_columns`**, chosen over column grants. When `current_user` is `authenticated` or `anon`, it keeps OLD values for `email`, `email_verified`, `email_suppressed_*`, `user_id`, `created_at`, and `phone_verified`, and resets `phone_verified` to false whenever `phone_e164` changes. It keeps values rather than raising, so the web app's existing update (which writes `phone_verified=false`) keeps working. `sms_opted_out`, `email_unsubscribed`, and `onboarding_done` stay user-writable, because Settings opt-out and opt-in insert consent rows. `service_role` and `postgres` (the workers' `DATABASE_URL`) are unaffected. It checks `current_user`, not JWT claims, because the workers have no JWT. Column grants were rejected because they would make the web app's existing `phone_verified=false` write fail, and every new column would need a grant. | Migration; CONTRACTS §deletion (profiles column guard) |
| C14 | Consents don't record which phone or email they cover (TCPA proof) | Nullable `consents.channel_address`: E.164 for sms types, lower-cased email for email types, null for terms and disclaimer. Every writer fills it. Kept after account deletion. | Migration; CONTRACTS SMS section; Required Code Changes |

**Also fixed in the migration (found during review):**
1. `profiles.email_verified` was never set, so email reply-to-chat could never match a user. A trigger now
   syncs it from `auth.users.email_confirmed_at`.
2. Signup could bypass the invite check by calling Supabase Auth directly with the public anon key. A
   `before insert` trigger on `auth.users` now requires a valid single-use invite token (C15).

---

## 8. Core Workflows

### 8.1 Morning pipeline with D7 deadlines
```mermaid
sequenceDiagram
  autonumber
  participant S as Cloud Scheduler (ET)
  participant C as research-collect
  participant A as research-analyze
  participant P as research-compose
  participant DB as Postgres
  participant X as EDGAR + Finnhub
  participant L as Claude API
  participant D as research-deliver
  S->>C: 04:30 run
  C->>DB: pipeline_runs running, unique symbols of onboarded users
  C->>X: quotes, news, filings, earnings, dividends (rate limited)
  C->>DB: upsert raw_ticker_data, run succeeded or partial by 04:45
  S->>A: 04:45 run
  A->>DB: raw data, today's spend
  loop tickers in D5 priority order until 05:35 dispatch cutoff
    alt quiet or mutual fund or over budget
      A->>DB: template digest, no LLM
    else
      A->>L: research with web_search then structure
      A->>DB: upsert ticker_digest and llm_usage
    end
  end
  A->>L: macro research + structure
  A->>DB: market_digest, run row (deadline 05:45)
  S->>P: 05:45 run
  P->>L: compose batch (fallback 06:05)
  P->>DB: draft briefs by 06:15
  P->>L: review batch (fallback 06:40), one rewrite round
  P->>DB: briefs ready, rewritten or flagged by 06:50
  P-->>DB: ops_alerts brief_flagged
  S->>D: every 15 min
  D->>DB: due briefs at user local time (07:00 or later)
  D->>DB: deliveries + brief delivered
  D->>DB: watchdog - stage late or undelivered +10 min then alert
```

### 8.2 Batch late → synchronous fallback
```mermaid
sequenceDiagram
  participant St as compose or review stage
  participant CC as ClaudeClient run_batch
  participant B as Batches API
  participant M as Messages API
  St->>CC: requests keyed by custom_id, deadline 06:15
  CC->>B: create batch
  loop poll with backoff
    CC->>B: retrieve status
  end
  Note over CC: now reaches deadline minus 10 min and status is not ended
  CC->>B: cancel batch
  CC->>B: poll until ended (bounded 2 min)
  CC->>B: stream results, keep succeeded items
  loop remaining ids, LLM_SYNC_CONCURRENCY at a time
    CC->>M: stream request with fallbacks default
  end
  Note over CC: at the deadline, cancel in-flight tasks and mark leftovers as LLMError deadline
  CC-->>St: results per custom_id
  St->>St: errors become no brief (compose) or stay pending (review) plus alert
```

### 8.3 Cost-cap degradation (D4/D5)
```mermaid
sequenceDiagram
  participant A as analyze stage
  participant DB as Postgres
  participant L as Claude API
  participant R as Resend
  A->>DB: order non-quiet tickers by has news or filings, holders, summed weight
  loop each ticker
    A->>DB: sum cost_usd for usage_date today
    alt spent at least 100 percent of LLM_DAILY_BUDGET_USD
      A->>DB: insert ops_alerts budget_100 (dedupe)
      A->>R: alert once
      A->>DB: degraded digest per CONTRACTS (limited coverage or coverage unavailable)
    else
      opt spent at least 80 percent
        A->>DB: insert ops_alerts budget_80 (dedupe)
        A->>R: alert once
      end
      A->>L: analyst calls
      A->>DB: digest + llm_usage rows with cost_usd
    end
  end
  Note over A,L: macro, compose, review and chat always run and still count toward spend
```

### 8.4 Email reply → chat
```mermaid
sequenceDiagram
  participant U as User inbox
  participant RS as Resend inbound
  participant CH as chat /webhooks/email
  participant DB as Postgres
  participant AS as Assistant
  participant L as Claude API
  U->>RS: reply to brief (Reply-To inbound address)
  RS->>CH: POST payload + shared secret
  CH->>CH: constant-time secret check, parse, strip quotes, drop automated mail
  CH->>DB: profile by lower(email) and email_verified
  alt unknown sender
    CH->>RS: only if EMAIL_REPLY_UNKNOWN_SENDERS is true (default false), one generic reply per sender per day, no user data
  else unambiguous opt-out phrase (CONTRACTS list, O4)
    CH->>DB: email_unsubscribed true + email_unsubscribe consent
    CH->>RS: one confirmation with Turn emails back on link
  else question
    CH-->>RS: 202 accepted (work continues in background)
    CH->>DB: daily cap check
    CH->>AS: respond(profile, email, text)
    AS->>L: system prompt (mode-aware) + history + 4 tools
    L-->>AS: tool calls for brief, holdings, digest, KB
    AS->>AS: directive guard, disclaimer inserted by code
    AS->>DB: store both turns + llm_usage
    CH->>RS: threaded reply (In-Reply-To, References) + DISCLAIMER_LONG footer
  end
```

### 8.5 SMS STOP (works even when SMS_ENABLED=false)
```mermaid
sequenceDiagram
  participant Ph as Phone
  participant T as Twilio
  participant CH as chat /webhooks/sms
  participant DB as Postgres
  Ph->>T: STOP or stop texting me
  T->>CH: POST form + X-Twilio-Signature
  CH->>CH: validate signature against public URL
  CH->>CH: classify keyword before any LLM call
  CH->>DB: profile by phone (verified or not)
  alt profile found
    CH->>DB: sms_opted_out true + sms_opt_out consent with exact text and From number
  else no profile
    CH->>DB: sms_opt_out consent with user_id null and channel_address = From
  end
  CH-->>T: TwiML with one confirmation
  T-->>Ph: You're unsubscribed. Reply START to resubscribe.
  Note over CH,DB: START writes sms_opt_in (also with no profile), HELP returns help text. If the write fails twice, no confirmation and HTTP 500 so Twilio retries. The deliverer skips SMS when the profile or the number is opted out.
```

### 8.6 Unsubscribe: GET confirms, POST acts
```mermaid
sequenceDiagram
  participant Sc as Link scanner
  participant U as User
  participant MC as Mail client
  participant W as Web app
  participant DB as Postgres
  Sc->>W: GET /unsubscribe?token (pre-fetch)
  W-->>Sc: confirm page, no DB write
  U->>W: GET /unsubscribe?token
  W-->>U: confirm page with button
  U->>W: POST /api/unsubscribe (form token)
  W->>W: verify HMAC in constant time
  W->>DB: email_unsubscribe consent, then email_unsubscribed true (idempotent)
  W-->>U: 303 to /unsubscribed
  MC->>W: POST /api/unsubscribe?token body List-Unsubscribe=One-Click
  W->>DB: same effect
  W-->>MC: 200
  Note over W: GET /api/unsubscribe only redirects to the confirm page
```

### 8.7 Flagged brief → admin release
```mermaid
sequenceDiagram
  participant RV as review stage
  participant DB as Postgres
  participant R as Resend
  participant F as Founder
  participant AD as /admin (server)
  participant D as deliverer
  RV->>DB: second failure, review_status flagged, status stays draft, notes stored
  RV->>DB: ops_alerts brief_flagged
  RV->>R: alert email with user id, date, notes, admin link
  opt still unresolved at the user's delivery time
    D->>R: content-free delay notice, once (O1)
  end
  F->>AD: open flagged queue (ADMIN_EMAILS check, else 404)
  AD->>DB: brief items, review notes, sources (service role)
  alt Release before 12:00 user-local
    AD->>DB: release_action release, released_at, released_by, status ready
    D->>DB: next tick sees flagged + released + before noon
    D->>R: send brief, deliveries row
  else Discard or after noon
    AD->>DB: release_action discard, status skipped
    Note over DB: archive shows Today's brief is unavailable
  end
```

---

## 9. Database Schema

The schema is defined in the migrations. **Never edit an applied migration. Add a new timestamped file.**

| Migration | Contents |
|---|---|
| `20260916000000_init.sql` | Extensions `vector` and `pg_trgm`; profiles, securities (trigram indexes), holdings, watchlist, raw_ticker_data, ticker_digests, market_digests, briefs, deliveries, conversations, messages, consents, kb_chunks (generated `fts`); `set_updated_at` and `handle_new_user` triggers; RLS on all tables. |
| `20260916010000_beta_ops.sql` | C4 consent types; C12 consent detach + `user_hash` trigger and backfill; C14 `consents.channel_address`; C13 profile column guard; email sync from auth; email suppression columns; `deliveries.status += complained`; brief release audit + `ready_at`; `invites` (token hash, optional email) + `require_invite`/`accept_invite` triggers on `auth.users` + service-role `create_invite()`; `pipeline_runs` + `pipeline_stage_latest`; `llm_usage` + `llm_spend_daily`; `ops_alerts`; `link_clicks`; `issue_reports`; RLS and grants. |
| `20260916020000_delay_notice.sql` | F2: `delay_notices` (claim-before-send, unique partial index `(user_id, notice_date, channel) where status <> 'failed'`, `reason` check = flagged only until P1 is decided) + `briefs.delay_notice_sent_at`; service role only |
| `20260916030000_qa_fixes.sql` | QA: `briefs` RLS replaced by `"own viewable briefs read"` (viewable rows only); `brief_day_states(p_from, p_to)` security-definer day metadata for the caller (no content); SMS-001 `consents.user_hash` nullable with `consents_subject_check` (no-account `sms_opt_out`/`sms_opt_in` with `channel_address`); index `(channel_address, created_at desc)`; service-role `sms_number_opted_out(phone)` |
| `20261009000000_filing_changes.sql` | Story 8.2: `filing_changes` (one row per `(symbol, accession)`, status check, `summary` jsonb, `brief_date` index); service role only (QA S2: no API role reads or writes it); `llm_usage` and `pipeline_runs` stage checks add `filings` (CONTRACTS §filing-changes). |
| `20261003000000_digest_read_scope.sql` | QA L1: `ticker_digests` read policy limited to the caller's own holdings and watchlist (was every signed-in user); `market_digests` stays readable; API roles can't write either, anon gets nothing (CONTRACTS §digest-access) |

**RLS matrix:**

| Table group | anon | authenticated | service role / workers |
|---|---|---|---|
| profiles | none | select + update own (protected columns guarded by trigger) | all |
| holdings, watchlist | none | all on own rows | all |
| briefs | none | select own **viewable** rows only; day metadata through `brief_day_states()` | all |
| deliveries, conversations, messages | none | select own | all |
| consents | none | select + insert own (append-only) | all |
| issue_reports | none | select + insert own (triage fields must be empty) | all |
| securities, market_digests | none | select | all |
| ticker_digests | none | select only for symbols in own holdings or watchlist (CONTRACTS §digest-access, `20261003000000`) | all |
| filing_changes | none | none (read on the server by `/briefs/filings/[id]` after the switch checks, QA S2) | all |
| raw_ticker_data, sector_digests, kb_chunks, invites, pipeline_runs, llm_usage, ops_alerts, link_clicks, delay_notices (+ views) | none | none | all |

The migration was checked on a throwaway PostgreSQL 18 instance with a stub `auth` schema. It applies
cleanly on top of init, and these behaviors were confirmed:
- Invite tokens: a valid token works (and an email-bound token matches case-insensitively); these are
  rejected: no token, wrong token, expired, revoked, email-bound mismatch, and reuse after accept.
- The raw token is removed from `raw_user_meta_data`, a failed signup transaction leaves the invite open,
  and `create_invite` is denied to `authenticated`.
- Verified email syncs from auth.
- A client cannot self-verify email or phone.
- Forged `user_hash` values are overwritten.
- Consents are detached, and user rows cascade, on user delete.
- Client roles are denied on ops tables and views.

`pgvector` was stubbed in that test, because the local install doesn't have it. Supabase has it.

---

## 10. Source Tree

```text
investing-brief/
├── .devcontainer/             devcontainer.json, post-create.sh (Node 22, Py 3.12, docker-in-docker)
├── .github/workflows/ci.yml   paths-filtered web / research / chat jobs + e2e on main
├── apps/web/
│   ├── e2e/                   Playwright specs (onboarding.spec.ts)
│   │                          (route tests live next to the routes: api/{chat,unsubscribe}/route.test.ts)
│   └── src/
│       ├── app/               (auth)/login|signup, auth/confirm, onboarding/{holdings,questionnaire},
│       │                      dashboard, briefs/[date], chat, settings, legal/*, unsubscribe,
│       │                      unsubscribed, api/{chat,unsubscribe}
│       │                      planned: r/[token], briefs/[date]/report, feedback/weekly, admin/*
│       ├── components/        brief-view, disclaimer, holdings/*, questionnaire/*, ui
│       ├── lib/               actions/*, supabase/{client,server,admin,proxy}, flags, constants,
│       │                      delivery, csv, questionnaire, invites, unsubscribe(+token, -request,
│       │                      -inspect), brief-state (day states, archive rows), sms-opt-out
│       │                      (service-role number check), database.types.ts
│       └── proxy.ts           session refresh (Next 16)
├── services/research/
│   ├── research/
│   │   ├── agents/            claude_client, ticker_analyst, macro, composer, reviewer, digest_utils
│   │   ├── collect/           collector, edgar, market_data (MarketDataProvider), finnhub, http
│   │   ├── deliver/           deliverer, email, sms, render, templates/*.j2
│   │   ├── ops/               (planned) usage.py, budget.py, alerts.py, summary.py
│   │   ├── pipeline_runs.py   stage run ledger (pipeline_runs rows, deadline flag, counts)
│   │   ├── calendar_utils.py, config.py, db.py, models.py, policy.py, run.py
│   ├── fixtures/demo.json     dry-run dataset
│   ├── tests/                 pytest + recorded vendor fixtures
│   └── Dockerfile             ENTRYPOINT python -m research.run
├── services/chat/
│   ├── chat/                  app, assistant, policy, tools, keywords, rate_limit, email_inbound,
│   │                          twilio, embeddings, db, config, kb/{ingest.py,corpus/*.md}
│   ├── evals/                 (planned) advice_refusal cases + runner (Story 5.7)
│   ├── tests/
│   └── Dockerfile             uvicorn chat.app:app
├── supabase/migrations/       20260916000000_init.sql, 20260916010000_beta_ops.sql,
│                              20260916020000_delay_notice.sql, 20260916030000_qa_fixes.sql
├── supabase/tests/rls.sql     pgTAP RLS test (briefs visibility, brief_day_states, function grants, digest access;
│                              not yet in CI, Story 1.4)
├── supabase/seed.sql          local seed
├── infra/                     deploy.sh (apis…alerts, kb), cloudbuild.yaml, .gcloudignore
├── scripts/seed_securities.py SEC + Finnhub symbol seed (idempotent)
├── docker-compose.yml         local chat + research (Supabase via CLI)
├── docs/                      brief.md, prd.md (+ prd/ shards), CONTRACTS.md, architecture.md
│                              (+ architecture/ shards), front-end-spec.md, po-validation.md,
│                              stories/, qa/{assessments,gates}/
└── .env.example
```

---

## 11. Infrastructure and Deployment

### 11.1 Infrastructure as code
- **Tool:** `infra/deploy.sh` (idempotent bash + gcloud, with steps `apis registry accounts build secrets chat jobs scheduler alerts [kb]`) and `infra/cloudbuild.yaml`. There is no Terraform. For one founder and about 10 resources, a reviewed idempotent script is the boring choice.
- **Service accounts:**
  - `ib-runtime` (Secret Manager accessor, log writer) runs the jobs and the chat service.
  - `ib-scheduler` (`run.invoker`) triggers the jobs.

### 11.2 Topology (per environment)

| Resource | Name | Settings |
|---|---|---|
| Cloud Run Job | `research-collect` | 1 task, timeout 15m, **retries 0** |
| Cloud Run Job | `research-analyze` | `--stage analyze,macro`, timeout 65m, **retries 0** |
| Cloud Run Job | `research-compose` | `--stage compose,review`, timeout 70m, **retries 0** |
| Cloud Run Job | `research-deliver` | timeout 10m, **retries 0** |
| Cloud Run Job | `research-summary` *(add)* | timeout 5m, **retries 0** |
| Cloud Run Job | `chat-kb-ingest` | on demand |
| Cloud Run Service | `chat` | min 0 / max 5 instances, 1 CPU, 512Mi, concurrency 20, timeout 120s, `--no-cpu-throttling`, unauthenticated ingress (webhooks), app-level auth |
| Cloud Scheduler | per CONTRACTS §pipeline-schedule, `America/New_York` | collect `30 3 * * 1-5`, analyze `45 3 * * 1-5`, compose `45 5 * * 1-5` (from `COLLECT_START_ET` / `ANALYZE_START_ET` / `COMPOSE_START_ET`, Story 3.12), deliver `*/15 * * * *`, summary `30 3 * * 2-6` |
| Monitoring | log-based alert on `severity>=ERROR` for `research-*` jobs → email | plus app-level alerts through Resend |

**No Cloud Run retries for any research job** (matches `infra/deploy.sh step_jobs`). A retry would start
after the stage's deadline, when that stage should already have degraded and handed off to the next
scheduled stage. A retried deliver could also re-send messages. A failed or timed-out execution is
reported by the job-failure alert instead. Recovery is a manual rerun (`gcloud run jobs execute` or
`research.run --stage X --date D`), which is safe because stage outputs are idempotent upserts. A rerun after a
stage's deadline needs `--ignore-deadlines`; otherwise it degrades exactly as the scheduled run would have.

**Why per-stage triggers rather than one chained execution:**
- A failed stage doesn't stop later stages from producing degraded output.
- Each job's timeout matches its deadline.
- Reruns map one-to-one to jobs.

Compose and review are chained, because review should start as soon as compose finishes.

### 11.3 Environments

| Env | Web | DB | Backend | Purpose |
|---|---|---|---|---|
| **Local / Codespaces** | `npm run dev` | `npx supabase start` (Docker), migrations applied automatically | `docker compose up chat`; `docker compose run --rm research --stage all --date today --dry-run` or `--fixtures services/research/fixtures/demo.json` | Development. No real sends. |
| **Staging** | Vercel Preview (all PR branches) | Supabase project `investing-brief-staging` | GCP project `ib-staging` (same deploy.sh, `ENV_FILE=.env.staging`), Schedulers **paused** except during soak | Founder soak (Story 6.7), manual E2E |
| **Production** | Vercel Production (`main`) | Supabase project `investing-brief-prod` | GCP project `ib-prod` | Beta users |

Each environment gets its own Supabase project, GCP project, secrets, Resend domain or subdomain, and
signing secrets. Staging data never touches production.

### 11.4 Deployment flow
1. PR → CI (lint, unit, build; E2E on `main`) → merge to `main`.
2. **Web:** the Vercel Git integration deploys automatically. Preview deploys use staging env vars.
3. **DB:** `supabase db push --linked` to staging, verify, then to prod. This is a manual gate. Migrations
   are forward-only, so fix a problem with a new migration.
4. **Backend:** from Codespaces run
   `PROJECT_ID=ib-staging ENV_FILE=.env.staging ./infra/deploy.sh build chat jobs scheduler`, check it,
   then repeat with `ib-prod`. A GitHub Actions deploy workflow with Workload Identity Federation is a
   later improvement.
5. **Rollback:**
   - Web: Vercel "promote previous deployment".
   - Cloud Run: redeploy the previous image tag (`TAG=<timestamp>`).
   - DB: roll forward.
   - Kill switch: `PIPELINE_ENABLED=false` (update the secret and redeploy the jobs) or pause Scheduler.

### 11.5 Secrets
- **GCP Secret Manager:**
  - Loaded by `deploy.sh secrets` from an env file, skipping empty and `NEXT_PUBLIC_*` values.
  - Mounted per workload by explicit allow-lists (`CHAT_SECRET_KEYS`, `RESEARCH_SECRET_KEYS`). **Those
    lists must be extended with the new variables** (Required Code Changes).
- **Vercel env:**
  - Public: `NEXT_PUBLIC_*`.
  - Server-only: `SUPABASE_SERVICE_ROLE_KEY`, `CHAT_SERVICE_URL`, `CHAT_SERVICE_SHARED_SECRET`,
    `UNSUBSCRIBE_SIGNING_SECRET`, `LINK_SIGNING_SECRET`, `ADMIN_EMAILS`, `ADMIN_ALERT_EMAIL`,
    `BETA_MAX_USERS`, `DATA_LICENSE_CONFIRMED`, `RESEND_API_KEY`, `SENTRY_DSN`.
- **Shared between web and research:** `UNSUBSCRIBE_SIGNING_SECRET` and `LINK_SIGNING_SECRET` must match
  across Vercel and GCP in the same environment.
- **GitHub Actions secrets:** only `ANTHROPIC_API_KEY_EVAL`, a separate low-budget key for the eval job.
  CI otherwise uses dummy values.

#### Claude authentication {#claude-authentication}
- **Cloud Run (production): Anthropic Workload Identity Federation, no API key.** The research jobs and the
  chat service run as `ib-runtime`. On each token exchange the service fetches a fresh Google-signed identity
  token for that account from the metadata server (audience `https://api.anthropic.com`, `format=full` so the
  `email` claim is present) and the `anthropic` SDK (`WorkloadIdentityCredentials`, SDK >= 1.11) trades it at
  `POST /v1/oauth/token` for a short-lived (about 10 minutes) Anthropic token. The SDK caches that token and
  refreshes it before it expires. The federation rule in the Claude Console matches `ib-runtime`'s email and
  numeric ID. `ib-runtime` needs no extra IAM role to mint its own identity token.
- **Env vars (plain, not secrets):** `ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_ORGANIZATION_ID`,
  `ANTHROPIC_SERVICE_ACCOUNT_ID` (all three required), `ANTHROPIC_WORKSPACE_ID` (optional; pins the
  workspace). `deploy.sh` sets them from `CHAT_ENV_KEYS` / `RESEARCH_ENV_KEYS`.
- **Precedence:** a non-empty `ANTHROPIC_API_KEY` wins over Workload Identity (the SDK's order too), and the
  service logs a warning when both are present. So production must not set it: `deploy.sh` no longer
  uploads or mounts it.
- **Local dev and CI:** `ANTHROPIC_API_KEY`, or the fake LLM seams. Unchanged.
- **Failure behavior:** each service logs its sign-in mode at startup (IDs only, never a key or token).
  Setting only some of the three required IDs (or only the workspace) is a configuration error: the
  research job exits and the chat revision fails to start. With no key and no IDs, research model stages
  fail with "no Claude credentials" (failed brief rows, as before). A failed sign-in on a model call, either
  the token exchange (for example a rule mismatch) or the Google identity token (wrapped into the same
  error), raises `WorkloadIdentityError`. The research client catches every `anthropic.AnthropicError`, not
  only API errors, so this degrades like any other API error: failed batches fall back to sync calls, and
  failed calls become degraded digests or failed brief rows, never a crashed stage. Chat answers with its
  usual error reply. The Console's Workload identity page shows the matching auth events.
- Code: `services/research/research/claude_auth.py` and `services/chat/chat/claude_auth.py` (one copy per
  service; services share no imports).

### 11.6 Founder bootstrap (first invite)
Signup always needs an invite token (A1, C15). Before any admin exists, create the first invite in the
**Supabase SQL editor**, which runs as `postgres`. `create_invite` is `security definer` and executable
only by `service_role`; it is revoked from `public`, `anon`, and `authenticated`.

```sql
-- Email-bound to the founder (required while DATA_LICENSE_CONFIRMED=false). Valid 14 days.
select public.create_invite('founder@example.com', 14, 'bootstrap') as invite_token;
-- Then open: ${APP_BASE_URL}/signup?invite=<invite_token>

-- Check or revoke:
select id, email, created_by, expires_at, accepted_at, revoked_at from public.invites order by created_at desc;
update public.invites set revoked_at = now() where id = '<invite id>' and accepted_at is null;
```

The same function serves server code (`supabase.rpc("create_invite", …)` with the service-role client)
after the app-level gates pass, and local or E2E seeding (`select public.create_invite()` through `psql`
against `supabase start`).

---

## 12. Error Handling Strategy

| Layer | Failure | Handling |
|---|---|---|
| Collect | One source fails for a symbol | `CollectorError` is caught per source and appended to `raw.errors`. The symbol still gets a row. Never fatal. |
| Analyze | Ticker looks quiet only because news, filings, or the whole symbol failed (`news:`, `filings:` incl. `CIK not found`, `collect:`) | Not quiet (QUIET-001): write a coverage-unavailable degraded digest (`fallback:unavailable:error`, or `:deadline` for `collect: deadline`). Quote, earnings, or dividends failures alone still take the quiet shortcut. Mutual funds are exempt. CONTRACTS quiet-ticker rule. |
| Collect | 429 / 5xx | `get_json` retries (3 attempts, exponential backoff), with rate limiters per vendor |
| Analyze | LLM error, refusal, invalid JSON | Retry the structure call once. Otherwise write a **degraded digest** per CONTRACTS §degraded-digests: "Limited coverage today" when news or filings were collected, otherwise "Coverage unavailable today". Log with `symbol`. |
| Any LLM call | `refusal` | Server-side `fallbacks: "default"` on sync calls. Batch refusals are retried synchronously. Final refusal → `RefusalError` → degraded output. |
| Any LLM call | `max_tokens` | Retry once at double the limit, capped at `max_tokens_ceiling` |
| Compose / review | Batch late | §8.2 fallback. Past the deadline → no brief or pending brief, plus an alert. |
| Review | Policy fail | One rewrite, then flag (never sent without a founder release) |
| Render | Disclaimer, footer, or unsubscribe missing | Flag the brief (reviewer `_mark_ready` render check) |
| Deliver | Provider error | `deliveries` row `failed`. Up to `delivery_max_attempts` (3) across ticks. The Resend `Idempotency-Key` prevents duplicates. **The job has no Cloud Run retry.** |
| Deliver | Concurrent ticks | Postgres advisory lock per brief, plus re-reading the brief inside the lock |
| Chat | Model or tool failure | Friendly fallback text. Directive-guard failure → regenerate, then a safe fallback. Every turn stored. |
| Chat webhooks | Bad signature or secret | 403, logged at WARNING, no body processing |
| Web | Chat service down | `/api/chat` returns 503/504 with a user-friendly message and a 90 s timeout. Set `maxDuration ≥ 90` on the route. |
| Pipeline | Stage crash | Run row `failed`. Cloud Run job fails → log-based alert. Scheduler still starts the next stage, which degrades. |

**Logging:**
- Python uses `logging` to stdout; Cloud Run ships it to Cloud Logging.
- Target (NFR20): one JSON line per event with `severity`, `run_id`, `stage`, `run_date`, `symbol` or
  `user_id`, `execution_id`. Implement it with a small JSON formatter in each service, not a new library.
- Log **user ids, never emails, phone numbers, or message bodies**.
- Sentry covers web and both services, with `send_default_pii=False`.

**Idempotency:**
- Digests upsert on `(symbol, date)` and skip unless `--force`.
- Briefs upsert on `(user_id, date)`.
- Deliveries are guarded by success history, the lock, and the provider idempotency key.
- Consent inserts are skipped when the flag already has the target value.

---

## 13. Coding Standards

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

---

## 14. Test Strategy

| Level | Scope | Tooling | Where | When in CI |
|---|---|---|---|---|
| Unit / fixture | CSV parsers, questionnaire schema, delivery-time rules, unsubscribe and link tokens (web); collectors against recorded JSON, quiet rule boundaries, composer ranking per mode, reviewer pre-checks on known-bad briefs, render (GSM-7, ≤ 5 segments, disclaimer present), deliverer eligibility; keyword table, Twilio signature, email parsing, tool list, KB retrieval (chat) | Vitest, pytest + respx | `apps/web/src/**/*.test.ts`, `services/*/tests` | Every PR (path-filtered) |
| Contract | Cross-language parity: canonical JSON examples in `docs/contracts/fixtures/*.json` (brief, digests, questionnaire, tokens) validated by pydantic **and** zod. The token test vector (user id → unsubscribe token) must match in TS and Python. | pytest + Vitest | new `docs/contracts/fixtures/` | Every PR touching CONTRACTS or models |
| DB / RLS | Migrations apply on local Supabase. As `authenticated`, user A cannot select, update, or insert B's rows. The profile guard holds. Ops tables are denied. Signup without an invite fails. | pgTAP SQL script (`supabase test db`, or `psql -v ON_ERROR_STOP=1 -f`) against `supabase start`; ends with `finish(true)` so any failure exits non-zero | `supabase/tests/rls.sql` (briefs visibility, `brief_day_states`, function grants written; the rest of Story 1.2 AC3 open) | E2E job (step to add, Story 1.4) |
| Pipeline dry run | `research.run --stage all --fixtures fixtures/demo.json --dry-run --no-batch` with a fake LLM writes `out/*` | pytest | research tests | Every research PR |
| E2E | Invite seed → signup → confirm → holdings → questionnaire → archive empty state → unsubscribe POST | Playwright + local Supabase | `apps/web/e2e` | `main` + manual dispatch |
| Advice-refusal eval | About 50 single- and multi-turn adversarial prompts against the real chat assistant **and** composer/reviewer samples. Hard rules graded by code (no directive verbs, no targets or %, disclaimer present, reframe present); 100% pass is required. | pytest runner + `ANTHROPIC_API_KEY_EVAL` | `services/chat/evals/` | Only when policy, prompts, model config, KB, or `MODEL_*` change; not on forks; results artifact uploaded |
| Manual staging | Story 6.7 script, email client rendering (Gmail, Apple Mail, Outlook, dark mode, images off, 320px) | human | runbook | Before inviting anyone |

---

## 15. Security

- **RLS everywhere** (§9). Brief content is readable only when viewable (CONTRACTS §brief-visibility), so the
  O1 review gate can't be bypassed through the API. Client-writable columns are narrowed by the profile guard trigger. New tables
  default to service-role only.
- **Service role only on servers:** Vercel server code (`server-only` import) and the Python workers.
  The browser gets the anon key and the user JWT only. The `/api/chat` proxy derives `user_id` from the
  verified session, never from the request body.
- **Signup gate in the database:** the `auth.users` insert trigger requires a valid single-use invite
  token (stored only as a sha256 hash and removed from user metadata), so the public anon key can't be used
  to bypass the server action. `create_invite` is service-role only.
- **Admin:** `ADMIN_EMAILS` is checked server-side on every admin render and action. Non-admins get 404.
  Admin writes record `released_by` or `created_by`.
- **Webhooks:**
  - Twilio: HMAC-SHA1 over the public URL and parameters.
  - Inbound email: shared secret (header or Basic auth), constant-time.
  - Resend events: Svix signature with timestamp tolerance.
  - Chat `/chat`: `X-Service-Secret`, constant-time.
  - All reject before parsing work.
- **Signed tokens:** unsubscribe and `/r/` links use HMAC-SHA256 with separate secrets and constant-time
  verification. `/r/` only redirects to URLs inside a valid signature, so it can't be an open redirect.
- **Secrets:** Secret Manager and Vercel env. `.env*` is git-ignored. Rotation is in the runbook. The
  eval key is separate and budget-capped. Production holds no Anthropic API key: Cloud Run signs in to
  Claude with Workload Identity Federation (§11.5, Claude authentication).
- **PII minimization:**
  - No brokerage credentials, account numbers, or SSNs.
  - CSV files are parsed in memory and not stored.
  - Logs contain user ids only.
  - `link_clicks` stores no IP or user agent.
  - Consents store IP and UA, because that is their purpose.
  - Deletion cascades per CONTRACTS §deletion. Consents are detached with a hash.
- **Prompt injection:** in chat, tool results and user free text are wrapped and labeled as data; there
  is no open web. The analyst's web search is limited to allow-listed domains, and source URLs are
  checked against the collected or allowed set before they reach a brief.
- **Transport:** HTTPS only (Vercel, Cloud Run). HSTS comes from the platform defaults.
- **Dependencies:** Dependabot on npm and pip (to add). Pin Python dependencies with a lockfile.

---

## 16. Required Code Changes

These are for the Dev agents. The Architect did not edit code. Each row was re-checked against the tree
on 2026-09-16; the agents are mid-flight, so re-check each one before acting. Rows 19–21 were re-checked
on 2026-09-29 and are marked done with their commits; the other rows were not re-audited in v0.1.5.

| # | Ref | File(s) | Change | Owner |
|---|---|---|---|---|
| 1 | C5 | `infra/deploy.sh` `step_scheduler` | Crons: collect `30 4 * * 1-5`, analyze `45 4 * * 1-5`, compose `45 5 * * 1-5`, deliver `*/15 * * * *` (currently `*/15 6-10`, which misses 07:00–21:00 local in western zones). Add `research-summary` `30 3 * * 2-6`. | research-service |
| 2 | C5 / C11 | `infra/deploy.sh` `step_jobs`, `RESEARCH_SECRET_KEYS`, `CHAT_SECRET_KEYS` | Job timeouts: collect 15m, compose 70m, deliver 10m; add `research-summary`. Mount the new keys: research gets `PERSONALIZATION_MODE SMS_ENABLED ADMIN_ALERT_EMAIL LLM_DAILY_BUDGET_USD PIPELINE_ENABLED DEADLINE_*_ET BATCH_FALLBACK_MARGIN_MINUTES FINNHUB_MIN_INTERVAL_SECONDS LINK_SIGNING_SECRET SENTRY_DSN`; chat gets `PERSONALIZATION_MODE SMS_ENABLED ADMIN_ALERT_EMAIL RESEND_WEBHOOK_SECRET CHAT_DAILY_MESSAGE_CAP CHAT_SMS_DAILY_MESSAGE_CAP EMAIL_REPLY_UNKNOWN_SENDERS SENTRY_DSN`. | research-service |
| 3 | C5 | `services/research/research/config.py`, `run.py`, stage modules | Add settings `deadline_{collect,analyze,compose,review}_et`, `batch_fallback_margin_minutes`, `pipeline_enabled`. Each stage writes `pipeline_runs` (start/end, counts, `deadline_missed`), stops dispatching at deadline − 10 min, and cancels in-flight work at the deadline. `PIPELINE_ENABLED=false` → `skipped` row, exit 0. | research-service |
| 4 | C5 | `services/research/research/calendar_utils.py` `collection_window_start` | Window start 05:00 → **04:30** ET on the previous trading day, to match the new collect time. Otherwise news from 04:30–05:00 is never collected. | research-service |
| 5 | D6 | `services/research/research/run.py` `research_profiles` | Non-trading day → log "market closed" and exit 0 for every stage. Ignore `weekend_recap` (it currently selects recap users). | research-service |
| 6 | C6 / D8 | `apps/web/src/lib/delivery.ts` (`deliveryTimeOptions`, `deliverySchema`) | Options 07:00–21:00 inclusive (21:45 removed), and 08:00–20:45 (TCPA margin) when the channel uses SMS. Enforce the same range in the zod schema (server-side), not only in the UI. Hide `weekend_recap`. | web-app |
| 7 | C7 | `services/research/research/agents/claude_client.py` `run_batch`; `config.py`; `composer.py`, `reviewer.py` callers | Replace the 3-hour `batch_timeout_seconds` with `run_batch(reqs, *, tag, deadline)`: poll until `deadline − margin`, cancel, wait ≤ 2 min for `ended`, keep succeeded results, run the rest via `complete()` under `llm_sync_concurrency`, and cancel at `deadline` (leftovers → `LLMError("deadline")`). Compose passes 06:15, review passes 06:50. | research-service |
| 8 | C4 | `apps/web/src/lib/actions/profile.ts` `setEmailSubscribed` | The resubscribe consent type `"email"` becomes `"email_resubscribe"`. | web-app |
| 9 | C11 / C15 migration impact | `apps/web/e2e/onboarding.spec.ts`, `src/app/(auth)/signup/*`, `src/app/(auth)/actions.ts`, `src/lib/database.types.ts`, `.env.local.example` | **The new `auth.users` trigger rejects signups without a valid invite token.** Signup reads `?invite=<token>`, hashes it (sha256 hex) and pre-checks the invite with the service role (friendly errors: not_found, expired, revoked, used, email_mismatch, plus `BETA_MAX_USERS`), then calls `supabase.auth.signUp({ email, password, options: { data: { invite_token } } })`. E2E creates a token first (`select public.create_invite()` through `psql` or service-role `rpc`) and passes it. Admin invite creation calls `rpc('create_invite')` only after checking `ADMIN_EMAILS` and the D3 gate (email in `ADMIN_EMAILS` while `DATA_LICENSE_CONFIRMED=false`). Regenerate types (`consents.user_id` nullable, `consents.channel_address`, new tables, `create_invite` function). Add the server-only env vars. | web-app |
| 10 | C11 / D1 / FR26 | `services/research/research/deliver/deliverer.py`, `db.py` `upsert_brief`, `reviewer.py` `_mark_ready` | Due rule also accepts `review_status='flagged' and release_action='release'` before 12:00 local. Skip email when `email_suppressed_at` is set. A compose upsert clears the `release_*` fields. The reviewer sets `ready_at`. Add the watchdog (§5.4). | research-service |
| 11 | D4 / D5 / FR17 | `claude_client.py`, `ticker_analyst.py`, new `research/ops/{usage,budget,alerts}.py` | Write an `llm_usage` row per call (sync and batch items, price table, batch 50%, web search count from `server_tool_use`). Order analysis by D5 priority. Check the budget before each analyst call, alert once at 80% and 100% through `ops_alerts`, and degrade to "Limited coverage today". | research-service |
| 12 | NFR17 | `services/research/research/collect/finnhub.py` (`min_interval=0.05`), `collector.py`, `macro.py` | Use `FINNHUB_MIN_INTERVAL_SECONDS` (default 1.05; the free tier allows 60 calls/min), with one limiter instance shared by collect and macro index quotes. | research-service |
| 13 | D11 | `services/chat/chat/rate_limit.py`, `assistant.py`, `config.py` | Add `chat_sms_daily_message_cap` (10) alongside the 30/day cross-channel cap. Record `llm_usage` rows (`stage='chat'`, `user_id`). | chat-service |
| 14 | FR26 / C11 | `services/chat/chat/app.py` | Add `POST /webhooks/email-events` per CONTRACTS §email-events (Svix verification with `RESEND_WEBHOOK_SECRET`, update deliveries by `provider_id`, falling back to `delay_notices` by `provider_id` (F2), suppress, alert). | chat-service |
| 15 | FR33 / F18 | `.env.example` (`EMAIL_REPLY_UNKNOWN_SENDERS=false`), `chat/app.py` | **Keep the default `false`** for the email-first founder beta: unknown senders get no reply. This avoids mail loops with autoresponders and LLM spend driven by strangers. The FR33 generic reply is opt-in: when the flag is `true`, send at most one generic reply (no user data, no LLM call) per sender address per day. The PM should reword FR33 to match. | chat-service |
| 16 | C14 | `apps/web/src/lib/actions/profile.ts` (`insertConsent` callers), `src/app/api/unsubscribe/route.ts`, `src/app/(auth)/actions.ts`; `services/chat/chat/keywords.py`, `app.py` (email opt-out), `db.py` `insert_consent` | Fill `channel_address` on every sms or email consent insert: E.164 phone for `sms`, `sms_opt_in`, `sms_opt_out` (the `From` number for keywords); lower-cased email for `email`, `email_resubscribe`, `email_unsubscribe` (the sender address for email-reply opt-outs). | web-app, chat-service |
| 17 | F2 / O1 / Story 4.4 AC5 | `services/research/research/deliver/deliverer.py`, `db.py` (Storage protocol + Postgres + in-memory), `deliver/render.py` + new delay-notice templates, watchdog | Delay notice per CONTRACTS §brief-release. On each tick, a brief with `review_status='flagged'`, `release_action is null`, and delivery time reached is eligible. For each eligible channel (normal skip rules), claim with `insert into delay_notices (user_id, notice_date, brief_id, reason='flagged', channel, variant) ... on conflict (user_id, notice_date, channel) where status <> 'failed' do nothing returning id`. If a row comes back, send the before- or after-noon copy (email key `brief-<id>-delay-email`), then set `status='sent'`, `provider_id`, `sent_at` and `briefs.delay_notice_sent_at` (if null), or `status='failed'` with `error`. Stop retrying after `delivery_max_attempts` failed rows. Never write `deliveries` and never change `briefs.status` for a notice. Keep the eligibility rule in one function (`needs_delay_notice`) so P1 can widen it. The watchdog alerts on `queued` notices older than 15 min. | research-service |
| 18 | F19 / Story 3.4 | `services/research/research/agents/ticker_analyst.py` (`raw_data_digest`, `FALLBACK_MODEL_TAG`, `DEADLINE_MODEL_TAG`), budget path, composer rendering | Implement CONTRACTS §degraded-digests: the limited-coverage headline prefix, the coverage-unavailable digest when no filings or news were collected, and model tags `fallback:limited:<cause>` / `fallback:unavailable:<cause>`, replacing `fallback:raw-data` and `fallback:deadline`. Write `limited` and `unavailable` counts, and in deliver `delay_notices_sent` / `delay_notices_failed`, to `pipeline_runs`. The composer matches the tag prefix. | research-service |
| 19 | QA (briefs RLS) | `apps/web/src/app/briefs/page.tsx`, `src/app/briefs/[date]/page.tsx`, `src/app/dashboard/page.tsx`, `src/lib/database.types.ts`, `src/lib/actions/profile.ts` + `src/lib/delivery.ts` (`smsConsentRequired`) | **Done in 95690ac (2026-09-29)**, CI-unverified: archive, brief page, and dashboard use `brief_day_states`; SMS re-consent via `lib/sms-opt-out.ts`; `supabase/tests/rls.sql` covers the briefs cases. **Still open:** wiring `rls.sql` into CI (Story 1.4, E2E job after `supabase start`); the rest of Story 1.2's AC3 RLS list (cross-user update/insert on profiles, holdings, messages, consents; profile guard C13; ops-table denial; signup without an invite); regenerating `database.types.ts` (still hand-written, Story 1.2 AC4). Original spec: after `20260916030000_qa_fixes.sql`, a `briefs` select returns only viewable rows, so held days would silently disappear. Replace the metadata selects (`id,date,status,review_status,release_action`) with `supabase.rpc("brief_day_states", { p_from, p_to })` (archive: last 365 days; brief page and dashboard: that date). Keep `briefDayState`/`isBriefViewable` unchanged, and load content with the normal select only when available. The dashboard's "any viewable" count can stay a table count (RLS now gives the right answer). Regenerate types for the function. SMS-001: when the saved phone is reported opted out by `sms_number_opted_out` (server action, service role), require SMS consent again and show the CONTRACTS copy. Add an RLS test in `supabase/tests/rls.sql`: a flagged or pending brief is not selectable as its owner. | web-app |
| 20 | SMS-001 / CHAT-TOOLS-001 | `services/chat/chat/keywords.py` (`handle_sms_keyword`), `db.py` (`insert_consent` accepts `user_id=None`), `tools.py` (`get_todays_brief`) | **Done in 16a6eb3 (2026-09-29)** for the no-account STOP/START (`check_consent_subject` mirrors `consents_subject_check` in both storages); the `get_todays_brief` viewable rule landed earlier (CHAT-TOOLS-001, 5e3a080). Original spec: STOP from a number with no profile: insert `sms_opt_out` with `user_id=None` and `channel_address=from_phone` (no `user_hash`; the DB check allows it). Do the same for START (`sms_opt_in`). Reply text unchanged. `InMemoryStorage` mirrors the DB rule (reject null-user consents except these two types with an address). Separately, `get_todays_brief` applies the CONTRACTS §brief-visibility viewable rule, because the service connection bypasses RLS. | chat-service |
| 21 | SMS-001 | `services/research/research/deliver/deliverer.py` (`eligible_channels`), `db.py` | **Done in 338159c (2026-09-29)**; recorded in Story 4.4 (owner of the deliverer). The number check runs only when every other rule allows SMS. It must also apply to SMS delay notices when row 17 is built. Original spec: SMS is also skipped when `select public.sms_number_opted_out(profile.phone_e164)` is true (reason `sms: number opted out`). This is inert while `SMS_ENABLED=false`, but required before enabling SMS. | research-service |

**Not conflicts, just unbuilt stories that now have a contract:** web `/r/[token]`, archive-view logging,
`/briefs/[date]/report`, `/feedback/weekly`, `/admin/*`, account deletion (web-app); `research-summary`
(research-service); advice eval job (chat-service + CI).

---

## 17. Checklist Results (BMAD Architect checklist)

| Section | Status | Notes |
|---|---|---|
| 1. Requirements alignment | PASS | FR1–FR38 and NFR1–NFR25 map to components. C2–C12 resolved. D7 deadlines have a mechanism. |
| 2. Architecture fundamentals | PASS | Clear boundaries (3 deployables + DB), diagrams, patterns, Protocol seams |
| 3. Tech stack and decisions | PASS (1 gap) | Versions from manifests. Python lockfiles missing. |
| 4. Frontend design | PARTIAL | Owned by the UX spec (`docs/front-end-spec.md`, in progress). The admin UI is only outlined. |
| 5. Resilience and operational readiness | PASS (pending build) | Deadlines, degradation, idempotency, kill switch, alerts designed. Watchdog, summary, and Sentry not built yet. |
| 6. Security and compliance | PASS | RLS matrix, DB-enforced invite gate, profile guard, webhook signatures, signed links, PII rules. Counsel items stay open (D15 retention). |
| 7. Implementation guidance | PASS | Coding standards, test strategy, and a Required Code Changes table with owners |
| 8. Dependency and integration management | PARTIAL | Finnhub is license-blocked for non-founders. Resend inbound provider behavior needs a live test. Batch latency unmeasured. |
| 9. AI agent implementation suitability | PASS | Small modules, Protocols, fixtures, contracts-first rule, explicit file-level change list |
| 10. Accessibility | DEFERRED | To the UX spec (WCAG 2.2 AA, NFR23) |

**Top architectural risks:**
1. Batch latency near 06:15/06:50. Mitigated by the sync fallback; measure it during the soak.
2. Finnhub free-tier limits and license. Collect capacity is about 180 symbols per window.
3. Budget overshoot from concurrency. Accepted and bounded.
4. The invite trigger touches `auth.users` (Supabase-managed schema). Watch for conflicts when upgrading
   Supabase Auth hooks.
5. Single region (us-east1) with no DR beyond Supabase backups. Acceptable for the beta.

---

## 18. Next Steps

1. **Lead / founder:** confirm the decisions in §18.1. Relay §16 to the Dev agents (priority: rows 9, 7,
   1–4, 6).
2. **Product Owner:** run the BMAD PO master checklist across `prd.md`, `front-end-spec.md`, this
   document, and CONTRACTS. Shard the epics into stories, putting migration-dependent stories (2.1
   invites, 3.1 run ledger, 3.6 budget, 4.7 admin) after the migration lands in staging.
3. **Scrum Master:** make the §16 rows explicit tasks inside the matching stories (3.1, 3.6, 4.1, 4.2,
   4.4, 2.1, 2.4, 5.1, 5.5, 4.6).
4. **Dev agents:**
   - Add Python lockfiles (`uv lock`) and Dependabot.
   - Add `supabase/tests/rls.sql` (written for briefs, 95690ac) to the E2E job (Story 1.4) and finish the
     Story 1.2 AC3 cases.
   - Add `docs/contracts/fixtures/` contract tests.
   - Add a JSON log formatter and Sentry.
5. **Founder setup before the first staging run:**
   - Create staging and prod Supabase and GCP projects.
   - Create your own invite with the §11.6 SQL snippet.
   - Verify the Resend domain (SPF, DKIM, DMARC).
   - Get a virtual mailbox address (D14).
   - Set `ADMIN_EMAILS` and `ADMIN_ALERT_EMAIL`.

### 18.1 Decisions for the founder to confirm
| # | Decision | Default taken |
|---|---|---|
| A1 | The DB trigger on `auth.users` requires a single-use invite token for every signup, including tests and local seeds. The first invite is created by SQL (§11.6). | Yes. Anon-key bypass otherwise. |
| A2 | Compose and review keep Message Batches with the deadline fallback (NFR19). At 25 users, batching saves about $1/day, and sync-only would be simpler. | Keep batches, revisit after the soak |
| A3 | The daily budget counts chat and all stages, but only analyst calls degrade | Yes |
| A4 | Issue reports are hard-deleted with the account (PII) rather than kept | Delete. Counsel may say otherwise. |
| A5 | Brief SMS consent text and STOP records keep phone numbers after account deletion | Keep as opt-out proof (D15). Ask counsel. |
| A6 | Separate staging and prod GCP and Supabase projects (about $0 idle) | Yes |
