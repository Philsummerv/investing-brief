# Epic 1: Foundation & CI

> Re-sharded by the PO ("Sarah") on 2026-10-04 from `docs/prd.md` v0.7.1 (first sharded 2026-09-16 from v0.3). **`docs/prd.md` stays the source of truth:** edit it, then re-shard. The story text and acceptance criteria below are copied verbatim; only the "Sharding notes" block is PO-added context for the Scrum Master.
> Precedence: product-owner and founder decisions (PRD §1.3, §1.3.2 F1–F26) > adopted overrides O1–O6 (PRD §1.3.1, O1 amended by F1, O4 superseded by F8) > `docs/CONTRACTS.md` > PRD > architecture > plan.

## Sharding notes (PO)
- **Covers:** NFR9, NFR10, NFR25. Story 1.4 also hosts the NFR4 eval gate, which Story 5.7 builds.
- **Depends on:** founder accounts (`docs/po-validation.md` §6: GitHub push, Supabase ×2, GCP ×2, Vercel). No code dependency.
- **Suggested order:** 1.1 → 1.2 → 1.4 → 1.3 → 1.5.
- **Load for dev:** `docs/architecture/tech-stack.md`, `source-tree.md`, `test-strategy.md` (DB/RLS row), `security.md`; `docs/architecture.md` §9 (schema), §11 (infra and deployment), §16 rows 1–2.
- **As-built state (2026-09-16):** most scaffolding exists, but:
  - The repo is committed and pushed (`bc2ff34` on `main`, https://github.com/Philsummerv/investing-brief). **The founder still has to confirm a green CI run and turn on branch protection** (AC 1.4.3).
  - ~~`.gitignore` doesn't cover `.env.staging` or `.env.prod`~~ Resolved: the root `.gitignore` ignores `.env.*` except the example files (AC 1.1.4).
  - There is no `supabase/tests/rls.sql` (AC 1.2.3) and no `supabase/config.toml` (CI runs `supabase init`).
  - `database.types.ts` predates migration `20260916010000_beta_ops.sql` (AC 1.2.4).
  - See `docs/po-validation.md` "Required follow-ups".

### E1: Foundation & CI
**Goal:** a reproducible monorepo that builds and tests entirely in the cloud, with the shared schema, RLS, and seeded securities in place and a skeleton deployed to every target, so later stories only add features.

**Story 1.1: Monorepo scaffold & Codespaces dev environment**
As the founder, I want the repo to build and run in Codespaces so that nothing depends on my Windows machine.
1. Directory layout matches §4.1. `.devcontainer` installs Node 22, Python 3.12, and the Supabase CLI.
2. `.env.example` lists every variable in CONTRACTS and §4.2, with safe defaults (`format_only`, `SMS_ENABLED=false`).
3. The README documents starting local Supabase, the web app, and both services in Codespaces.
4. `.gitignore` excludes `.env*`, `.venv`, `.next`, and `out/`.

**Story 1.2: Core schema, RLS & isolation test**
As the founder, I want one migration-defined schema with RLS so that all services share data safely.
1. Tables match the plan and CONTRACTS (profiles … kb_chunks, deliveries). The new-user trigger creates the profile.
2. RLS is enabled on all tables, with policies per NFR9.
3. The test fails if user A can select, update, or insert user B's profile, holdings, briefs, messages, or consents.
4. `database.types.ts` is generated and committed.

**Story 1.3: Securities seed with CIK mapping**
As a user, I want to find my tickers so that I can add holdings accurately.
1. `scripts/seed_securities.py` upserts US-listed stocks, ETFs, ADRs, and mutual funds from SEC `company_tickers*.json` plus the vendor symbol list, with zero-padded CIK.
2. It is idempotent, and delisted symbols are marked `active=false`, not deleted.
3. It runs as a one-off Cloud Run Job and in CI against local Supabase.

**Story 1.4: CI pipeline**
As a developer agent, I want path-filtered CI so that every PR proves lint, test, and build.
1. Web: lint, Vitest, build. Research and chat: ruff, pytest. Jobs run only when their paths change (CONTRACTS changes trigger both Python jobs).
2. E2E (local Supabase + Playwright) runs on `main` and via manual dispatch, and uploads a report on failure.
3. The `main` branch is protected so required checks must pass.

**Story 1.5: Deploy skeleton**
As the founder, I want empty shells deployed to every target so that later features ship by merge.
1. Vercel project connected to `apps/web` (preview per PR, production on `main`), using a hosted Supabase project with migrations applied.
2. Research and chat container images build in CI and deploy to Artifact Registry and Cloud Run (a Job and a Service). `/healthz` returns 200.
3. Secrets are loaded from Secret Manager. Cloud Scheduler jobs are created **paused**.
4. Deploy steps are scripted in `infra/` and documented.
