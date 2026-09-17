# Source Tree

> Extracted verbatim from `docs/architecture.md` (v0.1.3, 2026-09-16) by the PO for dev agents. **Do not edit here.** Edit `docs/architecture.md`, then re-extract. Cross-service shapes live in `docs/CONTRACTS.md`, which wins on conflict.

```text
investing-brief/
├── .devcontainer/             devcontainer.json, post-create.sh (Node 22, Py 3.12, docker-in-docker)
├── .github/workflows/ci.yml   paths-filtered web / research / chat jobs + e2e on main
├── apps/web/
│   ├── e2e/                   Playwright specs (onboarding.spec.ts)
│   └── src/
│       ├── app/               (auth)/login|signup, auth/confirm, onboarding/{holdings,questionnaire},
│       │                      dashboard, briefs/[date], chat, settings, legal/*, unsubscribe,
│       │                      unsubscribed, api/{chat,unsubscribe}
│       │                      planned: r/[token], briefs/[date]/report, feedback/weekly, admin/*
│       ├── components/        brief-view, disclaimer, holdings/*, questionnaire/*, ui
│       ├── lib/               actions/*, supabase/{client,server,admin,proxy}, flags, constants,
│       │                      delivery, csv, questionnaire, unsubscribe(+token), database.types.ts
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
│                              20260916020000_delay_notice.sql
├── infra/                     deploy.sh (apis…alerts, kb), cloudbuild.yaml, .gcloudignore
├── scripts/seed_securities.py SEC + Finnhub symbol seed (idempotent)
├── docker-compose.yml         local chat + research (Supabase via CLI)
├── docs/                      brief.md, prd.md, CONTRACTS.md, architecture.md, (front-end-spec.md)
└── .env.example
```
