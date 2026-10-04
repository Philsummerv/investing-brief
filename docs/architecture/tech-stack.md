# Tech Stack

> Extracted verbatim from `docs/architecture.md` (v0.1.5, 2026-09-29) by the Architect for dev agents. **Do not edit here.** Edit `docs/architecture.md`, then re-extract. Cross-service shapes live in `docs/CONTRACTS.md`, which wins on conflict.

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
