# investingbrief.ai

A daily AI research brief for US retail investors.

1. Users sign up, add their holdings, and answer a short questionnaire about their goals, risk tolerance, experience, and preferences.
2. Every morning, AI agents in the cloud research news, SEC filings, and price moves for each held ticker. They research each ticker **once** and share the result across all users who hold it.
3. Each user then gets a personalized brief by **email or SMS**.
4. Brief emails are one-way (no-reply). Users ask questions in the **web chat** (and later by SMS), with an **educational-only** assistant. It answers from their brief, their holdings, the day's research digests, and a curated knowledge base, never from the open web.

> ## ⚠️ Compliance: educational information only
> investingbrief.ai is designed as an **educational publisher, not an investment adviser or broker-dealer**. Neither the brief nor the chat assistant tells anyone to buy, sell, or hold a security, gives price targets or allocations, or makes tax or legal determinations. Disclaimers are inserted by code (see [`docs/CONTRACTS.md`](docs/CONTRACTS.md)). SMS follows TCPA/CTIA opt-in and STOP/HELP rules, and email includes CAN-SPAM unsubscribe and address.
>
> **This is an MVP. Have a securities lawyer review the product, disclaimers, terms, and messaging flows before any public launch.**
>
> The beta is **email-first and impersonal by default**:
> - `SMS_ENABLED=false`: SMS registration is pending and there is no business entity yet. STOP and HELP still work.
> - `PERSONALIZATION_MODE=format_only`: briefs and chat don't use goals, risk answers, or position weights. Use `goal_aware` only after legal review.
>
> See [`docs/CONTRACTS.md`](docs/CONTRACTS.md#personalization-mode) and [`infra/README.md`](infra/README.md).

## Architecture

```
            ┌────────────── Vercel ──────────────┐
 Browser ──►│ apps/web  (Next.js 15, App Router) │── Supabase Auth
            │ signup · holdings · questionnaire  │
            │ brief archive · web chat · settings│
            └───────────────┬────────────────────┘
                            │ Postgres (Supabase, pgvector)
            ┌───────────────┴──────────────── Google Cloud Run ─────────────────┐
            │ services/research  (Cloud Run Jobs, triggered by Cloud Scheduler) │
            │   1 collect → 2 ticker analysts → 3 macro → 4 composer → 5 review │
            │   → deliver (Resend email / Twilio SMS)                           │
            │ services/chat  (FastAPI Cloud Run service)                        │
            │   web chat (/chat) and the Twilio SMS webhook                     │
            └───────────────────────────────────────────────────────────────────┘
 External data: SEC EDGAR (free), Finnhub or FMP (prices, news, earnings calendar,
                symbol list), FRED (macro), Claude API (claude-sonnet-5 for founder testing + web_search)
```

- **Research** (`services/research`): collectors are plain Python. The analyst, macro, composer, and reviewer agents use `claude-sonnet-5` during founder testing (switch to `claude-opus-5` via `MODEL_*` before inviting other users). Web search is limited to reputable domains, and the Batches API is used for composing and reviewing.
- **Chat** (`services/chat`): uses `claude-sonnet-5` during founder testing (`MODEL_CHAT`) with four read-only tools (today's brief, holdings, ticker digest, knowledge-base search) and no web access. It has a regex output guard, a per-user daily cap, and every message is stored for audit.
- **Shared contracts:** all three apps read and write the same Postgres tables. The JSON shapes, disclaimer text, and cross-service conventions are in [`docs/CONTRACTS.md`](docs/CONTRACTS.md).

## Repo layout

```
investing-brief/
  apps/web/                 Next.js + Tailwind: signup, onboarding, dashboard, briefs, chat, settings, legal
  services/research/        Python pipeline: research/collect, research/agents, research/deliver, research/run.py
    fixtures/demo.json      demo data for dry runs (maintained with the research service)
  services/chat/            FastAPI: /webhooks/sms, /chat, /health
    chat/policy.py          disclaimers, system prompt, output guard
    chat/tools.py           get_todays_brief, get_holdings, get_ticker_digest, search_knowledge_base
    chat/kb/                knowledge-base ingest + curated markdown corpus
  supabase/migrations/      SQL schema and row-level security
  scripts/seed_securities.py  seed the securities table (SEC + Finnhub)
  infra/                    deploy.sh (gcloud), cloudbuild.yaml, deployment guide
  docs/CONTRACTS.md         cross-service contracts
  docker-compose.yml        chat + research containers (Supabase runs via its CLI)
  .env.example              every environment variable
```

## Local development quickstart

Prerequisites: Node 20+, Python 3.12+, the [Supabase CLI](https://supabase.com/docs/guides/cli) (requires Docker), and optionally Docker Compose.

```bash
# 0. Configuration
cp .env.example .env            # fill in keys; `supabase start` prints the local anon + service role keys

# 1. Database: local Supabase (Postgres on :54322, API on :54321)
supabase init                   # only if supabase/config.toml doesn't exist yet (keep existing migrations)
supabase start
supabase db reset               # applies supabase/migrations/* to the local database

# 2. Seed the security master (any venv with httpx + psycopg, e.g. services/chat/.venv)
python scripts/seed_securities.py

# 3. Web app → http://localhost:3000
cd apps/web && npm install && npm run dev

# 4. Research pipeline: dry run against the demo fixtures, no database writes or sends
cd services/research
python -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
python -m research.run --stage all --fixtures fixtures/demo.json --dry-run   # writes out/<date>/...

# 5. Chat service → http://localhost:8080
cd services/chat
python -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
python -m chat.kb.ingest --corpus-version 2026-09-16    # load the knowledge base
uvicorn chat.app:app --reload --port 8080
```

On Windows, activate venvs with `.venv\Scripts\activate`.

Or run both Python services in containers against the local Supabase:

```bash
docker compose up chat
docker compose run --rm research --stage all --date today --dry-run
```

To test SMS chat locally:
1. Set `SMS_ENABLED=true`.
2. Expose port 8080 with a tunnel (e.g. `ngrok http 8080`).
3. Point a Twilio number's webhook at `https://<tunnel>/webhooks/sms`.
4. Set `CHAT_PUBLIC_BASE_URL` to the tunnel URL so signature checks match.

Tests:

```bash
cd services/chat && pytest && ruff check .
cd services/research && pytest
cd apps/web && npm run lint
```

## Deploying

See [`infra/README.md`](infra/README.md) for the step-by-step guide:
- Twilio A2P 10DLC or toll-free verification (**start on day 1**)
- Supabase and the Resend sending domain
- GCP Cloud Run, Jobs, Scheduler, Secret Manager, and alerts via `infra/deploy.sh`
- Vercel

## Documentation

- [`docs/CONTRACTS.md`](docs/CONTRACTS.md): shared JSON shapes, the disclaimer text, the advice policy, and web chat, unsubscribe, and STOP conventions
- [`infra/README.md`](infra/README.md): deployment
- [`services/chat/README.md`](services/chat/README.md): the chat assistant, endpoints, and knowledge base
