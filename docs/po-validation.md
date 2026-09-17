# Investing Brief: PO Master Checklist Validation

> BMAD PO output. Author: Product Owner ("Sarah"). Date: 2026-09-16.
> **Project type:** greenfield, full-stack, with UI. BMAD roles are emulated, not the official package.
> **Reviewed:** `docs/brief.md`, `docs/prd.md` (v0.1 → v0.2), `docs/front-end-spec.md` (v0.1 → v0.2), `docs/architecture.md` (v0.1 → v0.1.1; shards re-extracted from v0.1.2), `docs/CONTRACTS.md`, `supabase/migrations/*`, `.env.example`. I spot-checked `.github/workflows/ci.yml`, `infra/deploy.sh`, `.gitignore`, and a few files in `apps/web` and `services/*` to confirm specific claims.
> **Precedence applied:** product-owner decisions > team-lead adopted overrides (now PRD §1.3.1, O1–O6) > CONTRACTS > PRD > architecture > plan.
> Dev agents were still finishing fix passes during this review. Every code observation below is a snapshot from 2026-09-16 and must be re-checked before anyone acts on it.

---

## 1. Recommendation: **CONDITIONAL GO** for story creation

The planning documents now agree with each other and with the settled decisions. Every FR maps to a story, and I found no FAIL-level gaps after the fixes in §3. The Scrum Master can draft all stories for E1–E6 now.

These conditions gate **approving specific stories for development** or **marking them done**. They do not block drafting.

| # | Condition | Gates | Owner |
|---|---|---|---|
| G1 | **PARTIAL (2026-09-16):** the repo is committed and pushed (`bc2ff34` on `main`, https://github.com/Philsummerv/investing-brief). **Still open:** the founder confirms a green CI run and turns on branch protection for `main`. Until then, nothing has been "verified in GitHub Actions". | Marking any story Done; Story 1.4 | Founder |
| G2 | ~~Add a migration that stores the delay-notice send (F2).~~ **RESOLVED 2026-09-16:** migration `20260916020000_delay_notice.sql` adds the `delay_notices` table (claim before send, unique per user/day/channel) and `briefs.delay_notice_sent_at`. See CONTRACTS §brief-release and architecture v0.1.2 §16 row 17. | Approving Story 4.4 (AC5): unblocked | Architect |
| G3 | ~~Put the invite-token signup work (F8) first.~~ **RESOLVED 2026-09-16 (`bc2ff34`):** `/signup?invite=<token>` pre-checks the invite with the service role and calls `signUp` with `options.data.invite_token`, and the E2E spec seeds a token. Runtime verification depends on G1 (the CI e2e job). | Approving other E2 stories and the E2E job: unblocked (pending G1 run) | web-app |
| G4 | ~~Fix `.gitignore` so `.env.staging`/`.env.prod` can't be committed (F9).~~ **RESOLVED 2026-09-16:** the root `.gitignore` now ignores `.env.*` and keeps `!.env.example` and `!**/.env.local.example`. | Creating any staging or prod env file: unblocked | research-service (infra) |
| G5 | Founder confirms A1–A6, or accepts the defaults (§5). The defaults are already written into the docs, so this doesn't block. | Stories 2.1, 4.1, 3.6, 2.5, 6.7 (defaults apply meanwhile) | Founder |

---

## 2. Checklist results

**Summary:** 5 PASS, 5 PARTIAL, 0 FAIL (scored after the PO fixes; pre-fix scores are noted where they differed).

| # | Section | Status |
|---|---|---|
| 1 | Project setup & initialization | PARTIAL |
| 2 | Infrastructure & deployment sequencing | PARTIAL |
| 3 | External dependencies & integrations | PARTIAL |
| 4 | UI/UX | PASS (was PARTIAL) |
| 5 | User vs agent responsibility | PARTIAL |
| 6 | Feature sequencing & dependencies | PARTIAL (was FAIL) |
| 7 | Risk management | PASS |
| 8 | MVP scope alignment | PASS |
| 9 | Documentation & handoff | PASS (was PARTIAL) |
| 10 | Post-MVP considerations | PASS |

### 2.1 Project setup & initialization: PARTIAL
- **Pass evidence:**
  - PRD Story 1.1 defines the monorepo, devcontainer, `.env.example`, and README.
  - architecture §1 says there is no starter template (`create-next-app` plus hand-rolled Python packages). §10 gives the source tree, and §3 pins versions.
  - `.env.example` covers every CONTRACTS variable with safe defaults (`format_only`, `SMS_ENABLED=false`, `DATA_LICENSE_CONFIRMED=false`, `PIPELINE_ENABLED=true`).
  - architecture §11.3 shows how to run the local stack in Codespaces.
- **Gaps:**
  - The repo is pushed (`bc2ff34`), but a green CI run isn't confirmed yet (G1, partial).
  - `.gitignore` lists `.env`, `.env.local`, `.env.*.local`, but architecture §11.4 deploys from `ENV_FILE=.env.staging`. That file would be committable, which violates Story 1.1 AC4 (F9). *Resolved 2026-09-16 (G4).*
  - No Python lockfiles (architecture §3, §18).
  - No `supabase/config.toml` (CI runs `supabase init`).
  - Local build artifacts exist on the Windows machine (`apps/web/.next`, `services/chat/.venv` with CPython 3.13). They are git-ignored, but they don't count as verification: the target is Python 3.12 in CI.

### 2.2 Infrastructure & deployment sequencing: PARTIAL
- **Pass evidence:**
  - The schema lands before features: Story 1.2, `20260916000000_init.sql`, and `20260916010000_beta_ops.sql`, with RLS on every table (architecture §9 RLS matrix).
  - Deploy steps are scripted (`infra/deploy.sh`), and the Story 1.5 skeleton creates Schedulers paused.
  - Environments and rollback are defined (architecture §11.3–11.4).
  - Scheduler crons in `infra/deploy.sh` match D7/O6: collect `30 4 * * 1-5`, analyze `45 4`, compose `45 5`, deliver `*/15 * * * *`.
  - Migrations are forward-only (coding standard 11).
- **Gaps:**
  - The NFR9/Story 1.2 AC3 RLS isolation test doesn't exist (`supabase/tests/rls.sql` is marked "to add").
  - `ci.yml` has no RLS step, no advice-eval job (NFR4, Story 5.7), and no axe checks (front-end-spec §7).
  - Deploys are manual from Codespaces. That is acceptable for the beta and documented.
  - `research-summary` isn't deployed yet (Story 6.1).
  - Separate staging and prod projects are still pending confirmation (A6).

### 2.3 External dependencies & integrations: PARTIAL
- **Pass evidence:**
  - architecture §6 covers auth, rate limits, and licensing for EDGAR, Finnhub, Claude, Voyage, Resend, Twilio, and FRED.
  - The D3 license gate is enforced in code (CONTRACTS §beta-access).
  - Finnhub sits behind `MarketDataProvider`, and Story 6.3 AC2 proves the swap.
  - Twilio is flag-gated. Voyage is optional with an FTS fallback.
  - Resend was chosen over Postmark (architecture §3, §6).
- **Gaps:**
  - Before this review, no document had an ordered founder list of accounts and keys. It is now §6.
  - Owning a **domain** is a prerequisite (Resend SPF/DKIM/DMARC, inbound MX, `APP_BASE_URL`), but no document said so.
  - Supabase's built-in auth mailer is heavily rate-limited, so signup verification needs custom SMTP. That isn't mentioned (§6 step 3).
  - No commercial data vendor is chosen, which blocks every non-founder user (PRD §7 risk 3).
  - Resend inbound needs a live test (architecture §17, row 8).
  - Counsel is unbudgeted.

### 2.4 UI/UX: PASS (was PARTIAL)
- **Evidence:**
  - front-end-spec covers the IA (§2), 9 flows with edge cases (§3), wireframes including email at 320px (§4), tokens and components (§5), a WCAG 2.2 AA table (§7), responsive rules (§8), motion (§9), performance budgets (§10), and exact compliance copy (§11).
  - The gap table G1–G36 maps code to stories (§12–13).
- **Before the fix:** the spec conflicted with four adopted decisions (O1–O5) and with the CONTRACTS routes. See I1–I8 in §3.
- **Remaining:**
  - The route proposals (`/onboarding/preferences`, top-level `/holdings`) are unconfirmed. They are UX-owned and don't block.
  - axe isn't in CI yet.

### 2.5 User vs agent responsibility: PARTIAL
- **Pass evidence:**
  - Human-only work is named: D14 postal address, Story 4.3 AC4 manual client rendering, Stories 6.4 (counsel), 6.7 (soak), 1.4 AC3 (branch protection).
  - The architecture §18 item 5 founder setup list.
  - The architecture §16 table assigns code work to named dev agents.
- **Gaps:**
  - Several ACs mix founder actions with agent actions and don't label the owner: 1.4 AC3, 1.5 AC1 (projects), 4.4 AC4 (DNS), 6.3 AC3 (license signature), 6.5 AC3 (10DLC submission). **SM action:** tag these tasks `[Founder]`.
  - Agents can't create cloud accounts, billing, DNS records, or secrets. §6 is now the founder's ordered list.

### 2.6 Feature sequencing & dependencies: PARTIAL (was FAIL)
- **Pass evidence:**
  - PRD §5 keeps every epic deployable.
  - architecture §18 item 2 puts migration-dependent stories after the migration.
  - Stages talk only through Postgres rows, so the epics decouple cleanly.
- **Fixed (was FAIL):** the E4 emails (Story 4.3 AC1) link to `/r/{token}` and "Report an issue", but those routes were built in Story 6.6 (E6). Emails sent in E4 would have linked to 404s. I moved both into Story 4.6 (AC4, AC5).
- **Remaining ordering risks (documented in the shard notes):**
  - Story 4.4 turns on sends. It must follow 4.5 (unsubscribe) and 4.6 (redirect/report), even though the PRD lists 4.4 first.
  - Story 3.4 makes real LLM calls, so 3.6 (usage ledger and budget) should land before or with it.
  - Story 2.1 (invite token) must come first in E2, or signup and E2E stay broken (G3).
  - ~~Story 4.4 AC5 (delay notice) has no storage design yet (G2).~~ Resolved by the `delay_notices` migration (G2).
  - Story 5.5 depends on 4.4's reply-to address (cross-epic).

### 2.7 Risk management: PASS
- **Evidence:**
  - brief §11 lists R1–R10 with mitigations, and brief §12 covers the regulatory notes (Lowe, TCPA 2025, CAN-SPAM, 10DLC).
  - PRD §7 lists the top open risks. architecture §17 lists the architectural risks (batch latency, Finnhub capacity of about 180 symbols, budget overshoot, `auth.users` trigger, single region).
  - Flags act as mitigations: `format_only`, `SMS_ENABLED`, `DATA_LICENSE_CONFIRMED`, and the `PIPELINE_ENABLED` kill switch.
  - Deadline-driven degradation (CONTRACTS §pipeline-schedule), rollback (architecture §11.4), runbooks (Story 6.2), and the soak go-live gate (Story 6.7).
- **Notes:**
  - Batch latency is unmeasured until the soak (A2).
  - Counsel cost and timing are unbudgeted.
  - Sole-proprietor 10DLC caps may force an LLC before SMS.

### 2.8 MVP scope alignment: PASS
- **Evidence:**
  - Brief §6 In/Out matches PRD §1.1 and E1–E6.
  - FR1–FR38 all trace to stories: FR1–3 → 2.1; FR4 → 2.2; FR5 → 2.3; FR6 → 2.4; FR7–8 → 2.5/2.4; FR9 → 2.6; FR10 → 2.7; FR11 → 3.1; FR12–13 → 3.2/6.3; FR14 → 3.3; FR15 → 3.4; FR16 → 3.5; FR17 → 3.6; FR18–19 → 4.1; FR20–21 → 4.2/4.4/4.7; FR22 → 4.3; FR23–24 → 4.4; FR25 → 4.5; FR26–27 → 4.6; FR28 → 4.7; FR29 → 5.4; FR30–32, FR36 → 5.1/5.2; FR33 → 5.5; FR34 → 5.6; FR35 → 5.3; FR37 → 6.5; FR38 → 4.6/6.6.
  - All five Analyst scope adjustments were adopted (brief §6): format-only tailoring, the license gate, the quiet-ticker shortcut, SMS at 8am or later, and a GET-safe unsubscribe.
  - The email-first launch matches the product-owner decision.
- **Scope note:** NFR20 made Sentry mandatory, but the founder's account list treats it as optional. The PRD is now aligned (I14).

### 2.9 Documentation & handoff: PASS (was PARTIAL)
- **Evidence:**
  - CONTRACTS is a cross-language spec with a change log. architecture §13 sets coding standards and §16 lists required code changes with owners. The UX handoff is front-end-spec §13.
  - The docs are now sharded for the SM (`docs/prd/`) and the dev agents (`docs/architecture/`).
  - Change logs are updated in the PRD, front-end-spec, architecture, and CONTRACTS.
- **Pending (planned as stories, not doc gaps):**
  - `docs/runbooks/` (6.2)
  - `docs/launch-checklist.md` (6.4)
  - `docs/contracts/fixtures/` (architecture §14)

### 2.10 Post-MVP considerations: PASS
- **Evidence:**
  - E7 has 13 prioritized titles from brief §7, with counsel gates tagged.
  - `goal_aware` is already designed behind a flag with a sign-off procedure (NFR3, Story 6.4 AC3).
  - The vendor swap is proven by 6.3. The `watchlist` and `weekend_recap` columns stay reserved.
  - Metrics (6.6) feed the pricing decision.
- **Notes:** no scaling plan past about 25 users. Known ceilings are Finnhub free tier at about 180 symbols per collect window, sole-proprietor 10DLC throughput, and a single region.

---

## 3. Inconsistencies found and fixed

| # | Where | Inconsistency | Fix |
|---|---|---|---|
| I1 | PRD D1, FR21, Stories 4.4/4.6/4.7; CONTRACTS §brief-release; architecture §5.4, §8.7; spec §3.4, §3.8, §4.4, §11.4 | A flagged brief was silent to the user ("unavailable"), which contradicts adopted **O1** (content-free "delayed for a quality check" notice) | PRD: O1 added, D1 marked overridden, FR21 and FR27 updated, **new Story 4.4 AC5**, 4.6 AC1 and 4.7 AC2 updated. CONTRACTS: delay-notice spec (trigger, copy, once per brief, must not count as a delivery, proposed storage). Architecture: deliverer step 4a and diagram. Spec: delayed states, §4.10.1 notice email, admin "notice sent" status |
| I2 | PRD D2, FR2, Story 2.1, Story 6.3 AC1; spec §3.1, §3.9, §11.6 | Invites were matched by email, which contradicts **O2**, the migration, and CONTRACTS (single-use link tokens with optional binding) | PRD: O2, D2 overridden, D3 clarified, FR2/FR28/2.1/4.7/6.3/6.7 rewritten. Spec: token flows plus copy for each error code (`not_found`, `expired`, `revoked`, `used`, `email_mismatch`) and "link shown once" |
| I3 | PRD FR4, FR5, Stories 2.2, 2.3; spec §3.2, §4.2, §5.2 | Shares and weight % were optional in every mode, which contradicts **O3** | Inputs are `goal_aware`-only, and CSV quantities are ignored in `format_only`. PRD D5(c) clarified (I10). Wireframes updated |
| I4 | PRD D12, FR33, Story 5.5; CONTRACTS "Inbound email"; architecture §5.3, §8.4 | Email replies unsubscribed on the full SMS keyword and plain-language list, which contradicts **O4** | CONTRACTS now defines an email-specific unambiguous list (exact words and phrases, ≤ 60 chars, no `?`, negation guard), the confirmation copy with a "Turn emails back on" link, and an unsubscribe link in every email chat reply footer. PRD/architecture/spec aligned |
| I5 | PRD §3 layout; spec §4.10 "UX proposal (order)" | PRD put the market overview first, but **O5** puts holdings first | PRD §3, FR27, Story 4.3 AC1 updated. Spec proposal marked decided. The brief detail wireframe adds "Nothing notable" |
| I6 | PRD FR23, §4.2, Story 2.4 AC4 | The deliverer "every 15 min" didn't say all day. The delivery-time AC omitted the SMS 08:00–21:00 range (**O6**) | Updated. The spec delivery step notes the SMS range |
| I7 | Spec §2.1, §3.4 | The spec used routes `/report?date=` and `/survey?week=`, but CONTRACTS §engagement uses `/briefs/[date]/report` and `/feedback/weekly?rating=` | Spec aligned to CONTRACTS |
| I8 | Spec §3.9 | "Invite email with link": CONTRACTS returns the raw token once to the admin, and no invite email exists | Spec: the founder copies the link (shown once) and sends it |
| I9 | PRD Stories 4.3, 6.6 | Sequencing: E4 emails link to `/r/` and the report form, which were built in E6 | Moved to Story 4.6 AC4/AC5. 6.6 AC1/AC2 reworded |
| I10 | PRD D5 | Priority (c) "summed position weight" had no data in `format_only` after O3 | Clarified: applies only where weights exist |
| I11 | PRD D2, FR2 | PRD capped "active users", while CONTRACTS counts profiles, plus open invites at creation | PRD now says accounts and points to CONTRACTS |
| I12 | Spec §13.1, §13.4 | Listed as open decisions items that were already decided (order, invites, flagged silence, position size, email opt-out) | Marked resolved with pointers. Route proposals left open (UX-owned) |
| I13 | CONTRACTS delay notice (new) | Edge case: for users with a delivery time at or after 12:00 local, "arrives before noon" would be false, because release is no longer possible | After-noon copy variant added. Founder to confirm (P2) |
| I14 | PRD NFR20, Story 6.1 AC1 | Sentry was mandatory, but the founder's account list treats it as optional | Sentry is optional behind `SENTRY_DSN`. The NFR21 email and log alerts are the required path |
| I15 | PRD §7.1 | The conflict table had no status, although C1–C12 were already resolved in architecture §7 | Status note added |
| I16 | Spec §11.6 "Beta full" | "Your invitation stays valid" ignored the 14-day expiry | "…valid until it expires" |

Change-log entries were added to `docs/prd.md` (v0.2), `docs/front-end-spec.md` (v0.2), `docs/architecture.md` (v0.1.1), and `docs/CONTRACTS.md`. I didn't touch any migrations or code.

---

## 4. Required follow-ups

Architecture §16 rows 1–16 stay open unless a row below says otherwise. Re-check each one before acting, because the agents are mid-flight. The rows below are **new** from this review, or rows whose conflict I confirmed is still present in the tree on 2026-09-16.

| # | Owner | Item | Evidence | Blocks |
|---|---|---|---|---|
| F1 | **Founder** | **PARTIAL:** first commit pushed (`bc2ff34` on `main`, https://github.com/Philsummerv/investing-brief). **Remaining:** confirm the CI jobs pass, and turn on branch protection for `main` with the web, research, and chat checks required (Story 1.4 AC3). | `git log`: `bc2ff34`; CI result and branch protection not yet confirmed | G1; every story's Done |
| F2 | **Architect** | **RESOLVED** (migration `20260916020000_delay_notice.sql`, `delay_notices` + `briefs.delay_notice_sent_at`). Original: design storage for the O1 delay-notice send in a **new** migration (proposed `briefs.delay_notice_sent_at timestamptz`). Keep it out of the deliverer's `deliveries` "already sent" guard. Update architecture §9/§16 and, if the name changes, CONTRACTS §brief-release. | CONTRACTS §brief-release (PO edit) | G2; Story 4.4 AC5 |
| F3 | **research-service** | Implement the delay notice in `deliver/deliverer.py` and the templates (email + SMS copy, claim-before-send in `delay_notices`, skip rules, idempotency key `brief-<id>-delay-email`; architecture §16 row 17). F2 is done, so this is unblocked. | No notice code in `services/research` (G35) | Story 4.4 |
| F4 | **research-service** | `deliver/templates/brief_email.html.j2` (and `.txt.j2`) render **Markets before items**. Reorder per O5 (with G17). | Template lines 23–40 | Story 4.3 |
| F5 | **web-app** | `components/brief-view.tsx` renders the market section before holdings. Reorder per O5. | brief-view lines 50–59 | Story 4.6 |
| F6 | **chat-service** | `app.py` `_reply_to_email` uses `classify_keyword` (the full SMS list, including CANCEL/END/QUIT, "remove me", "take me off", "leave me alone"). Implement the CONTRACTS email-only unambiguous matcher. Add the "Turn emails back on" link to the confirmation, the unsubscribe link to email chat reply footers, and a phrase-table test with near-misses (G36). | `services/chat/chat/app.py` ~line 143 | Story 5.5 |
| F7 | **web-app** | `lib/delivery.ts`: options start at 05:00; email has no range check (`isAllowedDeliveryTime` returns true for any quarter hour); `SMS_LATEST_TIME = "20:45"` is correct (08:00–20:45 accepted by the team lead as a TCPA margin; see F15). Enforce 07:00–21:00 email and 08:00–20:45 SMS in the zod schema too (architecture §16 row 6, still open). | delivery.ts lines 50–65 | Story 2.4 |
| F8 | **web-app** | **RESOLVED** (`bc2ff34`; runtime check via G1 CI e2e). Original: signup doesn't read `?invite=` or pass `invite_token`, and the E2E spec creates no invite. With `20260916010000_beta_ops.sql` applied, **every signup fails** (architecture §16 row 9, G34). | `(auth)/actions.ts` `signUp` call; `e2e/onboarding.spec.ts` | G3; E2 and E2E |
| F9 | **research-service** (infra owner) | **RESOLVED** (root `.gitignore` ignores `.env.*` except the example files). Original: change `.gitignore` to `.env*` with `!.env.example` and `!apps/web/.env.local.example`, so `.env.staging`/`.env.prod` (read by `infra/deploy.sh`) can't be committed. | `.gitignore` | G4 |
| F10 | **web-app** | `components/holdings/holdings-editor.tsx` renders Shares / % of portfolio in `format_only`, and `csv-import.tsx` submits `shares`. Hide the inputs and have the server ignore them (O3, G33). | holdings-editor lines 163–178; csv-import line 108 | Stories 2.2, 2.3 |
| F11 | **web-app** | The `src/proxy.ts` matcher excludes only `api/unsubscribe`. Architecture §5.1 requires excluding `/unsubscribe` and `/r/` too. Confirm the GET confirm page never bounces to login. | proxy.ts line 11 | Stories 4.5, 4.6 |
| F12 | **Scrum Master** | Tag founder-only ACs `[Founder]` (§2.5). Turn each architecture §16 row into a task in its story. Apply the in-epic ordering from the shard notes. | §2.5, §2.6 | Story drafting |
| F13 | **Architect** → dev agents | Define `supabase/tests/rls.sql` and add it, the advice-eval job (5.7), and axe checks to `ci.yml`. Add Python lockfiles and Dependabot. | architecture §14, §18; `ci.yml` | Stories 1.2, 1.4, 5.7 |
| F14 | **UX Expert** | Add the O1 notice and O4 confirmation to the email template spec at the same fidelity as §4.10 if QA needs more than §4.10.1 and CONTRACTS provide. Confirm or drop the route proposals (P4). | spec §4.10.1, §13.1 | Non-blocking |

**Doc bugs found by the Scrum Master while drafting stories (2026-09-16, against commit bc2ff34).** F12 is done: see `docs/stories/README.md`.

| # | Owner | Item | Evidence | Blocks |
|---|---|---|---|---|
| F15 | **Architect**, **UX Expert** | **RESOLVED** (Architect, architecture v0.1.3; shards re-extracted). Original: The SMS delivery window is still "08:00–21:00" in some docs. The accepted value is **08:00–20:45** (TCPA margin; CONTRACTS, PRD Story 2.4 AC4, index O6, and code all say 20:45). | architecture.md §16 row 6; front-end-spec §3.3 flowchart F3 ("8:00 AM-9:00 PM"); this file's F7 text ("should be 21:00") | Non-blocking (Story 2.4 notes it) |
| F16 | **Architect** | **RESOLVED** (Architect, architecture v0.1.3; shards re-extracted). Original: architecture §11.2 gives retries 1 for `research-collect`, `research-analyze`, and `research-compose`. `infra/deploy.sh step_jobs` deliberately uses 0 for every job, because a retry would start past the stage deadline. Update §11.2 to 0 with that rationale. | architecture.md §11.2; `infra/deploy.sh` `step_jobs` comment | Non-blocking (Story 1.5) |
| F17 | **Architect** | **RESOLVED** (Architect, architecture v0.1.3; shards re-extracted). Original: The §10 source tree (and the `docs/architecture/source-tree.md` shard) lists only two migrations and omits `20260916020000_delay_notice.sql`. It plans `research/ops/runs.py`, but the ledger was built as `research/pipeline_runs.py`. | architecture.md §10; source-tree shard | Non-blocking |
| F18 | **Architect** | **RESOLVED** (Architect v0.1.3; PM side applied in PRD v0.3: FR33 and Story 5.5 AC3 make the reply opt-in, `EMAIL_REPLY_UNKNOWN_SENDERS` default false). Original: Unknown-sender email reply: §8.4 says "(if enabled)" and `.env.example` defaults `EMAIL_REPLY_UNKNOWN_SENDERS=false`, but §16 row 15 and FR33 say default true and at most once per sender per day. | architecture.md §8.4 vs §16 row 15; `.env.example` | Story 5.5 (follows FR33) |
| F19 | **Architect** → **PM** | **RESOLVED** (Architect v0.1.3: CONTRACTS §degraded-digests, architecture §16 row 18; PM side applied in PRD v0.3: NFR16, Stories 3.4 AC2 and 3.6 AC3). Original: Degraded ticker digests are specified three different ways. PRD Story 3.4 AC2 says a "coverage unavailable" digest after a retry. Architecture §12 says a "raw-data digest". CONTRACTS defines the `"Limited coverage today: "` prefix only for budget degradation. Story 3.4 proposes: raw facts present → raw-data digest with the limited-coverage prefix; no facts → a coverage-unavailable digest (materiality 0). Confirm, and add it to CONTRACTS. | prd Story 3.4; architecture §12; CONTRACTS "Budget degradation" | Story 3.4 (proposal applies meanwhile) |
| F20 | **PO** | **RESOLVED** (PO, 2026-09-16: epic-1 shard, G1, F1 updated; repo pushed as `bc2ff34`). Original: Stale as-built notes: the epic-1 shard says "The repo has **no commits yet**", but `bc2ff34` is pushed to origin/main. G1 and F1 should now read "confirm the CI run is green and turn on branch protection". | `docs/prd/epic-1-foundation-ci.md` sharding notes; this file §1 G1, §4 F1 | Non-blocking |
| F21 | **PM** | **RESOLVED** (PO for PM, PRD v0.3: FR22 and Story 4.3 AC3 now say `out/<user_id>/brief.html`, `brief.txt`, `sms.txt`, `digests.json`; epic-4 shard re-sharded). Original: Story 4.3 AC3 says `--dry-run` writes `out/brief.html` and `out/sms.txt`. The code writes one folder per user (`out/<user_id>/brief.html`, `brief.txt`, `sms.txt`, `digests.json`), which is needed with more than one user. Reword the AC. | prd Story 4.3 AC3; `services/research/research/run.py write_dry_run_outputs` | Non-blocking (QA to accept) |
| F22 | **Architect** | **RESOLVED** (Architect, architecture v0.1.3; shards re-extracted). Original: CONTRACTS §pipeline-runs `counts` has no key for delay notices sent by the deliver stage. Story 4.4 needs one (proposed `delay_notices_sent`). Coding standard 1 says contracts first. | CONTRACTS §pipeline-runs; §brief-release | Story 4.4 |

---

## 5. Pending founder decisions (listed, not decided)

**From the Architect (architecture §18.1). The docs currently apply the defaults.**

| # | Decision | Default in the docs |
|---|---|---|
| A1 | Every signup (including tests and seeds) needs an invite token. The **first invite is created by SQL** (`select public.create_invite('you@…', 14, 'bootstrap')`, architecture §11.6). | Yes |
| A2 | Keep **Message Batches with the deadline → sync fallback** for compose/review, or go **sync-only** (simpler; batching saves about $1/day at 25 users). | Keep batches; revisit after the soak |
| A3 | The daily budget **counts every Claude call** (chat, macro, compose, review), but **only the ticker analyst degrades**. | Yes |
| A4 | Issue reports are **hard-deleted** with the account (PII). | Delete; ask counsel |
| A5 | SMS consent and STOP records **keep phone numbers** after account deletion, as opt-out proof. | Keep; ask counsel |
| A6 | **Separate staging and prod** Supabase and GCP projects (about $0 idle). | Yes |

**New from this review. I haven't decided these; the founder needs to.**

| # | Question | Current doc behavior |
|---|---|---|
| P1 | Should the O1 notice also go out when a brief is **unreviewed at 06:50** or was **never composed** (pipeline failure), not only when it's flagged? | No notice. The archive and dashboard show "unavailable", and the founder is alerted |
| P2 | Users whose delivery time is **at or after 12:00 local** can't have a flagged brief released. Is the after-noon notice wording ("It won't arrive today…") acceptable, or should the release window extend to their delivery time? | After-noon variant copy (CONTRACTS §brief-release) |
| P3 | Sign-off on the **email opt-out phrase list** (CONTRACTS "Inbound email"). It's worth including in the counsel packet (Story 6.4) given CAN-SPAM. | PO-drafted list; extendable |
| P4 | UX route proposals: `/onboarding/preferences` and a top-level `/holdings` (front-end-spec §2.1). Low stakes. | Undecided; stories may adopt them with redirects |

---

## 6. Founder checklist: accounts & keys to create (in order)

Generate secrets in Codespaces (`openssl rand -hex 32`). Never paste them into chat or commit them. Store them in `.env.staging` / `.env.prod` in Codespaces (now git-ignored, F9 done), then load them with `infra/deploy.sh secrets` and the Vercel env UI. Use **separate values per environment**. `UNSUBSCRIBE_SIGNING_SECRET` and `LINK_SIGNING_SECRET` must match between Vercel and GCP **within** an environment.

| Step | Account / item | Why and when | Produces (env vars) | Notes |
|---|---|---|---|---|
| 0 | **GitHub** (exists) | First push and CI (F1), Codespaces, branch protection | — ; later Actions secret `ANTHROPIC_API_KEY_EVAL` (Story 5.7) | Do this first. All builds run here, not on Windows |
| 1 | **Domain name** (any registrar) | Needed for the email sender, inbound replies, and `APP_BASE_URL`. Must exist before Resend | `APP_BASE_URL`, `EMAIL_FROM`, `EMAIL_REPLY_TO`, `SUPPORT_EMAIL`, contact email in `SEC_USER_AGENT` | Not in the original list, but a hard prerequisite. Suggested: `brief@yourdomain`, inbound on a subdomain such as `reply.yourdomain` |
| 2 | **Supabase: staging** (`investing-brief-staging`) | Story 1.5 and all staging work | `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `DATABASE_URL` | Turn on email confirmation. Set the Site URL and redirect URLs. Apply migrations (`supabase db push`). Create your invite with the §11.6 SQL (A1). Set **custom SMTP (Resend) after step 7**, because the built-in mailer's rate limit is too low for signups |
| 3 | **Supabase: production** (`investing-brief-prod`) | Beta users (A6) | Same four variables | Same settings. Migrations go to prod only after staging is verified |
| 4 | **GCP: staging** (`ib-staging`) + billing account | Cloud Run Jobs/Service, Scheduler, Secret Manager (Story 1.5) | `PROJECT_ID`, `ALERT_EMAIL` for deploy.sh; `CHAT_SERVICE_URL` / `CHAT_PUBLIC_BASE_URL` after deploy | Needs a card. **Set a billing budget alert.** Region `us-east1`. Run `infra/deploy.sh apis registry accounts build secrets chat jobs scheduler alerts`. Schedulers stay paused until the soak |
| 5 | **GCP: production** (`ib-prod`) | Beta users (A6) | Same | Same budget alert |
| 6 | **Vercel** (Git integration, root `apps/web`) | Web hosting; previews per PR (Story 1.5) | Vercel env: the public `NEXT_PUBLIC_*` values, plus the server-only variables in architecture §11.5 | Preview → staging values; Production → prod values. `ADMIN_EMAILS`, `ADMIN_ALERT_EMAIL` = your address. Keep `DATA_LICENSE_CONFIRMED=false` |
| 7 | **Anthropic Console** | Every agent and chat (E3–E5) | `ANTHROPIC_API_KEY` (one per environment); a separate low-budget `ANTHROPIC_API_KEY_EVAL` for GitHub | Set spend limits in the Console **as well as** `LLM_DAILY_BUDGET_USD=10` |
| 8 | **Finnhub** (free tier) | Quotes, news, calendars for **founder-only testing** (E3) | `FINNHUB_API_KEY`; `FINNHUB_MIN_INTERVAL_SECONDS=1.05` | Free tier is personal use only. **Don't invite anyone else** until a commercial license is signed (D3, Story 6.3). EDGAR needs no account, only `SEC_USER_AGENT` with a real email |
| 9 | **Resend** (chosen; Postmark only if the inbound live test fails) | Brief email, reply-to-chat, bounces, and auth SMTP for Supabase (E4, E5) | `RESEND_API_KEY`, `RESEND_WEBHOOK_SECRET` (events webhook → chat `/webhooks/email-events`), `INBOUND_EMAIL_WEBHOOK_SECRET` (you generate it; inbound → chat `/webhooks/email`) | Verify the sending domain with **SPF, DKIM, DMARC** records at the registrar. Add the inbound MX on the reply subdomain. Plug Resend SMTP into both Supabase projects. Test an inbound reply before Story 5.5 |
| 10 | **PO box or virtual mailbox** | CAN-SPAM postal address (D14). The founder's home address must not be used | `EMAIL_PHYSICAL_ADDRESS` | Required **before the first non-founder email**; simplest to get before any real send. A USPS PO box or a registered commercial mailbox (PMB) |
| 11 | **Sentry** (optional) | Error tracking (NFR20, now optional) | `SENTRY_DSN`, `NEXT_PUBLIC_SENTRY_DSN`, `SENTRY_ENVIRONMENT` | One org, three projects (web, research, chat), `send_default_pii=False`. Email alerts work without it |
| 12 | **Voyage AI** (optional) | KB embeddings (Story 5.3) | `VOYAGE_API_KEY` | Full-text search fallback works without it |
| — | *(FRED, optional)* | Reserved for the macro calendar; not called by current code | `FRED_API_KEY` | Skip for now |
| 13 | **Twilio** (later) | SMS, Story 6.5, only after the entity/10DLC decision | `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER` | Keep `SMS_ENABLED=false`. Brand + campaign vetting takes about 10–15 days, and sole-proprietor brands have volume caps and a no-VoIP contact rule (brief §12.3). Legal pages including `/legal/sms` must be live first |
| 14 | **Later gates** (contracts, not accounts) | Before any non-founder user | `DATA_LICENSE_CONFIRMED=true` only after a signed license | (a) Commercial market-data license with written display and redistribution terms (Story 6.3). (b) Securities counsel and telecom/privacy counsel (Story 6.4; A4, A5, P3) |

**Secrets you generate yourself (no account needed), per environment:** `CHAT_SERVICE_SHARED_SECRET`, `UNSUBSCRIBE_SIGNING_SECRET`, `LINK_SIGNING_SECRET`, `INBOUND_EMAIL_WEBHOOK_SECRET`.

---

## 7. Sharded outputs for the next roles

- **Scrum Master:** `docs/prd/index.md` plus `epic-1-foundation-ci.md` … `epic-7-post-mvp-backlog.md`. The stories and ACs are verbatim from PRD v0.2. Each file adds PO sharding notes: coverage, dependencies, in-epic order, docs to load, and open decisions.
- **Dev agents:** `docs/architecture/index.md` plus `coding-standards.md`, `tech-stack.md`, `source-tree.md`, `test-strategy.md`, `security.md`, copied verbatim from architecture v0.1.1 §13, §3, §10, §14, §15.
- **Re-sharding rule:** the source docs are authoritative. After editing `docs/prd.md` or `docs/architecture.md`, regenerate the shards; never edit the shards directly.
