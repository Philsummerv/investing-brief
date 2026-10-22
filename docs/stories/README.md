# Investing Brief: Story Index

> BMAD Scrum Master ("Bob"), 2026-09-16. Stories were drafted from the PRD v0.2 epic shards (`docs/prd/epic-*.md`), and statuses were set by reviewing commit `bc2ff34` on `main`.
> ACs are copied verbatim from the shards. `[Founder]` marks acceptance criteria and tasks only the founder can do (PO follow-up F12).
> Architecture §16 rows 1–17, the front-end-spec §12 UX gaps, and the PO follow-ups are placed as tasks inside the stories. The coverage map is below.

## Status legend and global gates
- **Review:** the code exists and appears to meet every AC. QA has gated it (`docs/qa/gates/*.yml`).
- **InProgress:** QA gate FAIL; fix work is underway.
- **Approved:** ready for development.
- **Draft:** work remains. Every unchecked task in the file is concrete and names the files to change.
- **Removed by F8 2026-09-30:** taken out of the MVP by a founder decision (PRD v0.5). Only its removal tasks remain; the old ACs are history. (Story 5.5.)
- **G1 gates every Done.** Nothing counts as verified until CI runs green on `main` (the push to `bc2ff34` happened, but no run result has been observed). Branch protection (F1) is also still pending. So no story is marked Done.
- **Founder decisions** A1–A6 and P1–P4 are pending. Their documented defaults apply, so none of them blocks a story by itself. Where a decision matters, the story says so in its Blocked-by note.

## Index

| Story | Title | Owner | Status | QA gate | Blocked by | Size |
|---|---|---|---|---|---|---|
| [1.1](1.1.story.md) | Monorepo scaffold & Codespaces dev environment | infra (chat-service) | Review | [CONCERNS](../qa/gates/1.1-monorepo-scaffold-codespaces.yml) | none | S |
| [1.2](1.2.story.md) | Core schema, RLS & isolation test | web-app (+ infra for CI) | Draft | not reviewed | none | M |
| [1.3](1.3.story.md) | Securities seed with CIK mapping | research-service (+ infra) | Draft | not reviewed | AC3 Cloud Run Job: founder GCP staging project | M |
| [1.4](1.4.story.md) | CI pipeline | infra (chat-service) | Draft | not reviewed | G1 green run; F1 branch protection [Founder] | M |
| [1.5](1.5.story.md) | Deploy skeleton | infra (chat-service) | Draft | not reviewed | Founder accounts (po-validation §6 steps 1, 2, 4, 6); A6 default | M |
| [2.1](2.1.story.md) | Invite-gated signup, login & clickwrap consent | web-app | Draft | not reviewed | none (live staging email needs founder SMTP setup) | M |
| [2.2](2.2.story.md) | Holdings editor with autocomplete | web-app | Draft | not reviewed | none | M |
| [2.3](2.3.story.md) | CSV import from brokers | web-app | Draft | not reviewed | none | S |
| [2.4](2.4.story.md) | Mode-aware preferences questionnaire | web-app | Draft | not reviewed | none (P4 non-blocking) | S |
| [2.5](2.5.story.md) | Settings & account deletion | web-app | Draft | not reviewed | none (A4/A5 defaults apply) | M |
| [2.6](2.6.story.md) | Legal pages & footer | web-app | Draft | not reviewed | none (final text needs counsel, via 6.4) | S |
| [2.7](2.7.story.md) | Dashboard | web-app | Draft | not reviewed | none | S |
| [2.8](2.8.story.md) | Accessibility & design-system pass *(SM-added, approved)* | web-app | Approved | not reviewed | none (AC6 remaining count needs a CONTRACTS change) | L |
| [3.1](3.1.story.md) | Pipeline runner, trading calendar & run ledger | research-service | Draft | not reviewed | none | S |
| [3.2](3.2.story.md) | EDGAR + MarketDataProvider collectors | research-service | Review | [CONCERNS](../qa/gates/3.2-edgar-marketdata-collectors.yml) | none | M |
| [3.3](3.3.story.md) | Quiet-ticker shortcut & fund handling | research-service | Review | [CONCERNS](../qa/gates/3.3-quiet-ticker-shortcut.yml) | none | S |
| [3.4](3.4.story.md) | Ticker analyst agent | research-service | Draft | not reviewed | Real calls wait for 3.6 | M |
| [3.5](3.5.story.md) | Macro agent | research-service | Review | [CONCERNS](../qa/gates/3.5-macro-agent.yml) | none | S |
| [3.6](3.6.story.md) | LLM usage ledger & daily budget cap | research-service | Draft | not reviewed | none (A3 default applies) | M |
| [3.7](3.7.story.md) | Postgres integration & founder-loop dry run *(SM-added, approved)* | research-service (+ chat-service) | Approved | not reviewed | none for CI; live run needs founder keys | M |
| [3.9](3.9.story.md) | Four-section research inputs: industry codes, key figures, commentary, shared sector items *(v0.5, F9)* | research-service | Review | not reviewed | none for code; analyst-rating data needs a vendor plan with display rights [Founder] | M |
| [3.10](3.10.story.md) | Four-section ticker analyst with importance ratings *(v0.5, F9)* | research-service (+ chat-service) | Review | not reviewed | 3.9; D19/D21 defaults apply | L |
| [3.11](3.11.story.md) | More figures on the stock card: price context, price-history figures, explanations *(v0.7.3, F27)* | research-service + web-app | Review | not reviewed | price-history figures need a data plan with daily prices (`TECHNICALS_ENABLED` off) [Founder] | M |
| [3.12](3.12.story.md) | Lower research cost while testing: earlier schedule, no repeated news, lean research mode *(founder request 2026-10-08)* | research-service + infra | Done | PASS | founder reruns `infra/deploy.sh jobs scheduler` [Founder] | M |
| [4.1](4.1.story.md) | Composer agent (mode-aware) | research-service | Review | [CONCERNS](../qa/gates/4.1-composer-agent.yml) | none (A2 default applies) | M |
| [4.2](4.2.story.md) | Reviewer agent, rewrite & flag | research-service | Draft | not reviewed | none | M |
| [4.3](4.3.story.md) | Email & SMS rendering | research-service | Draft | not reviewed | Tracked links need 4.6 deployed; AC4 [Founder] Resend domain | L |
| [4.4](4.4.story.md) | Email deliverer | research-service | Draft | not reviewed | AC4 DNS [Founder]; real sends after 4.6; P1/P2 defaults apply | L |
| [4.5](4.5.story.md) | Unsubscribe flow (GET confirm / POST act / one-click) | web-app | Review | [CONCERNS](../qa/gates/4.5-unsubscribe-flow.yml) | none | S |
| [4.6](4.6.story.md) | Brief archive & email events webhook | web-app + chat-service | Draft | not reviewed | none for code; live webhook needs Resend setup [Founder] | L |
| [4.7](4.7.story.md) | Admin console: flagged queue, invites, runs & spend | web-app | Draft | not reviewed | none for code (spend view needs 3.6, reports need 4.6) | L |
| [4.11](4.11.story.md) | Four-section brief page, teaser email, and commentary gate *(v0.5, F8/F9)* | research-service + web-app | Review | not reviewed | 3.10; `/r/` links need 4.6 deployed; D20/D21 defaults apply | L |
| [4.12](4.12.story.md) | Dates and sources on every news item *(founder request 2026-10-05)* | research-service + web-app | Review | not reviewed | none | S |
| [4.13](4.13.story.md) | When it happened: event dates on news items *(founder request 2026-10-05)* | research-service + web-app | Review | not reviewed | none | S |
| [4.14](4.14.story.md) | Drop the flagged item instead of holding the whole brief *(founder decision 2026-10-13)* | research-service | Review | not reviewed | none | S |
| [4.15](4.15.story.md) | Fix the flagged parts with safer wording and send, instead of holding the brief *(founder request 2026-10-21)* | research-service | Review | not reviewed | 4.14 | M |
| [5.1](5.1.story.md) | Chat service core, policy & storage | chat-service | Draft | not reviewed | none | S |
| [5.2](5.2.story.md) | Chat tools | chat-service | Review | [CONCERNS](../qa/gates/5.2-chat-tools.yml) | none | S |
| [5.3](5.3.story.md) | Curated knowledge base & ingestion | chat-service | Review | [CONCERNS](../qa/gates/5.3-knowledge-base-ingestion.yml) | none | S |
| [5.4](5.4.story.md) | Web chat UI | web-app | Review | [CONCERNS](../qa/gates/5.4-web-chat-ui.yml) | none | S |
| [5.5](5.5.story.md) | Email reply-to-chat | chat-service | **Removed by F8 2026-09-30** (removal tasks only, PRD §7.1 C16) | not reviewed | none | S |
| [5.6](5.6.story.md) | SMS inbound webhook & opt-out keywords | chat-service | Review | [CONCERNS](../qa/gates/5.6-sms-inbound-keywords.yml) | none | S |
| [5.7](5.7.story.md) | Advice-policy eval in CI | chat-service | Draft | not reviewed | G1; GitHub secret `ANTHROPIC_API_KEY_EVAL` [Founder] | L |
| [6.1](6.1.story.md) | Monitoring & alerts | research-service (+ chat-service, web-app) | Draft | not reviewed | none for code; forced-failure proof needs staging [Founder] | L |
| [6.2](6.2.story.md) | Runbooks & kill switch | research-service (+ chat-service, web-app) | Draft | not reviewed | none | M |
| [6.3](6.3.story.md) | Data-license gate & provider swap proof | web-app + research-service | Draft | not reviewed | AC3: commercial data license [Founder] | M |
| [6.4](6.4.story.md) | Counsel review packet & launch checklist | research-service (+ chat-service, web-app) | InProgress (checklist, packet generator, transcripts built) | not reviewed | Counsel engagement [Founder]; 5.7 eval report | M |
| [6.5](6.5.story.md) | SMS channel enablement (flag-gated) & 10DLC packet | web-app + research-service + chat-service | Draft | not reviewed | Entity/10DLC decision + Twilio [Founder]; 2.6; not needed for email beta | L |
| [6.6](6.6.story.md) | Engagement metrics & feedback | web-app (+ research-service) | Draft | not reviewed | 4.6, 4.7; soak data | L |
| [6.7](6.7.story.md) | Staging soak & go-live gate | founder (+ research-service, web-app) | Draft | not reviewed | G1; founder accounts §6 steps 1–10; A6; 1.5, 2.1, 3.6, 4.2–4.4, 4.6, 6.1; 6.4 sign-offs | M |
| [8.2](8.2.story.md) | What changed in filings *(post-MVP, promoted by F24; built before go-live behind off-by-default switches, F30)* | research-service + web-app (+ infra) | Review | not reviewed | none for code; turning it on needs the migration + redeploy [Founder]; on for others only after 6.7, 6.4 and its measured cost [Founder] | M |
| [11.1](11.1.story.md) | Connect-the-dots themes *(post-MVP, F24; built before go-live behind off-by-default switches, F30)* | research-service + web-app (+ infra) | Review | not reviewed | none for code; founder preview needs `THEMES_FOUNDER_PREVIEW` + `ADMIN_EMAILS` and a research redeploy [Founder]; on for others only after 6.7 [Founder] | M |
| [11.2](11.2.story.md) | Learn as you read *(post-MVP, F24; built before go-live behind off-by-default switches, F30)* | web-app + chat-service (glossary content) | Review | not reviewed | none for code; founder preview needs `GLOSSARY_FOUNDER_PREVIEW=true` + `ADMIN_EMAILS` in Vercel and a web redeploy [Founder]; founder approves the glossary version; on for others only after 6.7 [Founder] | M |

**Counts:** 53 stories in this table (49 MVP-era plus 8.2, 11.1 and 11.2, the post-MVP stories built early by F30; the 2.9 story file has no row yet); the MVP stories are the PRD v0.5 stories that have files, plus 2 SM-added; 5.5 is removed and kept for its removal tasks. **Review: 21** (10 gated CONCERNS after the 2026-09-29 re-review; 3.9, 3.10, 4.11, 3.11, 4.12, 4.13, 4.14, 4.15 and 11.2 not yet gated; 8.2 and 11.1 QA PASS, waiting for merge). **InProgress: 1** (6.4). **Approved: 2** (2.8, 3.7). **Draft: 27.** **Removed: 1** (5.5). Done: 1 (3.12, QA PASS). The v0.4 story files 3.8, 4.8, 4.9, and 4.10 are still to be written (PRD §8.3).

## QA gate results (2026-09-16)
QA reviewed all 10 Review-status stories. Gate files are in `docs/qa/gates/`.

| Story | Gate | Medium or high findings |
|---|---|---|
| 1.1 | CONCERNS | SCAF-001 (Supabase CLI isn't installed; the README uses bare `supabase`) |
| 3.2 | CONCERNS | COLL-001 (429 retry ignores Retry-After and gives up after about 1.5 s) |
| 3.3 | CONCERNS | QUIET-001 (a collector failure looks like a quiet ticker) |
| 3.5 | CONCERNS | MACRO-001 (model-invented `indices` overwrite the collected ETF quotes) |
| 4.1 | CONCERNS | COMP-001 (the format_only prompt allows goal framing), COMP-002 (glossary not honored), COMP-003 (a batch APIError crashes the stage) |
| 4.5 | CONCERNS | none (5 low) |
| 5.2 | **FAIL** → InProgress | **CHAT-TOOLS-001 (high):** `get_todays_brief` returns flagged or unreviewed briefs to the model |
| 5.3 | CONCERNS | KB-001 (the focus boost overwhelms relevance), KB-002 (the Postgres retrieval SQL has never run) |
| 5.4 | CONCERNS | WCHAT-001 (no automated evidence for the ACs) |
| 5.6 | CONCERNS | SMS-001 (STOP from an unknown number writes no consent row; needs a migration), SMS-002 (common opt-out phrasings aren't recognized), SMS-003 (a storage error on STOP is swallowed) |

### QA re-review (2026-09-29, at `29341d5`)
Details: `docs/qa/assessments/qa-rereview-2026-09-29.md`. 4.5 and 5.4 are waiting for a CI run.

| Story | Gate | Open medium or high findings |
|---|---|---|
| 1.1 | CONCERNS (unchanged) | SCAF-001 |
| 3.2 | CONCERNS (lows only; waiting on G1/3.7) | none (COLL-001 closed) |
| 3.3 | CONCERNS (lows only; waiting on G1/3.7) | none (QUIET-001 closed) |
| 3.5 | CONCERNS (lows only; waiting on G1/3.7) | none (MACRO-001 closed) |
| 4.1 | CONCERNS (lows only; waiting on G1/3.7) | none (COMP-001/002/003 closed) |
| 5.2 | FAIL → **CONCERNS**, InProgress → Review (lows only; waiting on G1/3.7) | none (CHAT-TOOLS-001 closed) |
| 5.3 | CONCERNS | KB-006 (new: `chat_focus` is tie-break only, AC3 partial), KB-002 (via 3.7) |
| 5.6 | CONCERNS | SMS-007 (new: further opt-out phrasings; blocks enabling SMS) |

## Recommended next sprint: founder-only end-to-end loop
Goal: **signup → holdings → pipeline dry run against real Postgres → brief email to the founder → reply → chat answer**, with cost recorded and nothing unsafe sent. Stories are listed in dependency and risk order.

**First, the QA fixes (before any other work).** These are listed in priority order.

| # | QA item | Story | Owner | Fix |
|---|---|---|---|---|
| Q1 | **CHAT-TOOLS-001** (high, gate FAIL) | 5.2 | chat-service | `get_todays_brief` and `db.get_brief` apply the `isBriefViewable` rule (passed or rewritten, or flagged and released); otherwise return `available=false`. Add tests for flagged, pending, released, and failed briefs. |
| Q2 | **COMP-001** | 4.1 (mirror in 4.2) | research-service | Split `ADVICE_POLICY` per mode. `format_only` forbids goal, horizon, risk, and position framing. Fix the test to normalize the markdown. |
| Q3 | **SMS-003 / SMS-002** | 5.6 | chat-service | A storage failure on STOP or START returns 5xx or retries and alerts. Normalize opt-out phrasings (filler words, emoji, quotes, hyphens) with the negation guard kept, and extend the CONTRACTS list and tests. |
| Q4 | **SMS-001** | 5.6 (+ 4.4) | Architect (migration) → chat-service | Allow a consent row with no user (`user_hash` nullable when `channel_address` is set, or hash the phone). STOP from an unknown number inserts `sms_opt_out` with `channel_address=From`. The 4.4 deliverer suppresses SMS to such numbers. |
| Q5 | **QUIET-001 / COLL-001** | 3.3, 3.2 (with 3.4) | research-service | News or filings collector errors give a `fallback:unavailable:error` digest, not quiet (Architect adds this case to the quiet rule). 429 backoff honors Retry-After up to the stage deadline, with injectable sleeps and respx tests. |
| Q6 | **COMP-003** | 4.1 | research-service | Wrap the batch lifecycle (create, retrieve, cancel, results). On `APIError`, send unfinished requests to `_finish_sync` under the deadline. Add raising fakes. |
| Q7 | **MACRO-001** | 3.5 | research-service | Make `indices` code-owned (the collected `INDEX_PROXIES` quotes). Futures moves appear only in cited themes or the summary. Add a test. |

Once each fix lands, QA re-gates the story. Low-severity findings stay in the gate files as backlog.

**Then the founder-loop stories:**

| # | Story | Owner | Why now |
|---|---|---|---|
| 1 | **1.4** CI pipeline | infra (chat-service) + [Founder] | G1 blocks every Done. Adds `supabase/config.toml`, the RLS and seed steps, lockfiles, and the contract fixtures that everything else leans on. |
| 2 | **1.3** Securities seed | research-service | Autocomplete, and so signup-to-holdings, has no data without it. The fixture seed also unblocks E2E and 3.7. |
| 3 | **1.2** RLS isolation test + regenerated types | web-app | Proves NFR9 before real data. The types (`delay_notices`, `llm_spend_daily`) are needed by 4.4, 4.6, and 4.7. |
| 4 | **3.7** Postgres integration & founder-loop dry run *(SM-added, approved)* | research-service + chat-service | Highest risk: `PostgresStorage` in both services has never touched a real database. |
| 5 | **3.6** LLM usage ledger & budget | research-service | The PO rule is no real analyst calls without cost recording and the daily cap. |
| 6 | **3.4** Analyst retry and degradation + usage | research-service | Small. It finishes the analyst before live Claude runs. |
| 7 | **2.1** Password reset + onboarding gate + invite copy | web-app | The founder must be able to recover access. It also fixes routes reachable before onboarding. |
| 8 | **4.2** Reviewer prechecks + flag alert + `ready_at` | research-service | Nothing directive or goal-framed may reach the founder's inbox, and a flag must alert. |
| 9 | **4.4** Deliverer: suppression, release rule, delay notice | research-service | Makes real email delivery safe (O1) and idempotent with flagged briefs. |
| 10 | **1.5** Deploy skeleton (Schedulers paused) + founder staging deploy | infra (chat-service) + [Founder] | The first real email needs staging Supabase, GCP, and Resend. It also fixes paused-on-create. |

**Stretch, if capacity allows:**
- **5.5** (chat-service, S): *(changed 2026-09-30, PRD v0.5 F8)* the story is removed; the stretch item is now its removal tasks (delete the inbound email endpoint, settings, and tests; PRD §7.1 C16).
- **5.1** (chat-service, S): chat `llm_usage`.
- **4.7** (web-app, L): admin console. Until it lands, the founder releases, discards, and creates invites through the SQL in `docs/architecture.md` §11.6 and the Story 6.2 runbook.

Lanes: web-app has 1.2 and 2.1 (plus the 4.7 stretch). chat-service has 1.4, 1.5, and half of 3.7 (plus the 5.1 and 5.5 stretch). research-service has Q2, Q5, Q6, Q7, plus 1.3, 3.6, 3.4, 4.2, 4.4, and half of 3.7, which is very heavy. Chat-service takes Q1, Q3, and Q4 first. If it slips, 4.4's delay notice can move to the following sprint, provided flagged briefs simply aren't sent (PRD E4 shard: "Before 4.7 ships, flagged briefs are simply not sent").

**Founder actions this sprint:** confirm green CI and branch protection (F1); create the domain, Supabase staging, GCP `ib-staging`, Vercel, Anthropic, Finnhub, and Resend accounts, with SPF/DKIM/DMARC and SMTP for Supabase Auth (po-validation §6 steps 1–9); run the §11.6 bootstrap invite.

## Coverage map (architecture §16, UX gaps, PO follow-ups → stories)

| Item | Status in bc2ff34 | Story |
|---|---|---|
| §16 row 1: crons | done (summary cron pending) | 1.5 ✓ / 6.1 (summary) |
| §16 row 2: job timeouts, secret and env keys | done (summary job pending) | 1.5 ✓ / 6.1 |
| §16 rows 3, 4, 5: deadlines, window start, market closed | done | 3.1 ✓ |
| §16 row 6: delivery-time windows (SMS 20:45 accepted) | done | 2.4 ✓ |
| §16 row 7: batch deadline fallback | done | 4.1 ✓ |
| §16 row 8: `email_resubscribe` | done | 2.5 ✓ |
| §16 row 9: invite-token signup, types, env | signup done; types stale; admin invites open | 2.1 ✓, 1.2, 4.7 |
| §16 row 10: flagged release rule, suppression, compose clears release, `ready_at`, watchdog | open | 4.4, 4.2 (`ready_at`), 6.1 (watchdog) |
| §16 row 11: `llm_usage`, budget | open | 3.6, 3.4 |
| §16 row 18: degraded digests (`fallback:limited:<cause>` or `fallback:unavailable:<cause>`), `limited`/`unavailable` and `delay_notices_sent`/`delay_notices_failed` counts, composer prefix match | open | 3.4 (3.6 budget cause, 4.4 deliver counts) |
| §16 row 12: Finnhub limiter | done | 3.2 ✓ |
| §16 row 13: SMS sub-cap / chat `llm_usage` | sub-cap done; usage open | 5.1 |
| §16 row 14: `/webhooks/email-events` | open | 4.6 (chat-service) |
| §16 row 15: unknown-sender reply (opt-in, default false; once per sender per day) | open | 5.5 |
| §16 row 16: `channel_address` | done | 2.1 ✓, 2.5 ✓, 5.5 ✓, 5.6 ✓ |
| §16 row 17: delay notice | open | 4.4 |
| UX G1, G2, G3, G4, G5, G6, G7, G9, G11, G12, G15, G30, G32, G33, G34, G36 | done | 4.5, 2.4, 2.1, 2.2, 5.5, 2.8 |
| UX G8 password reset | open | 2.1 |
| UX G10 fund note, format_only copy, watchlist | partial | 2.2 |
| UX G13 delayed and unavailable states | partial | 2.7, 4.6 |
| UX G14 delete account | open | 2.5 |
| UX G16 admin | open | 4.7 |
| UX G17 and §4.10 email rules (At a glance, subjects, publisher `/r/` links, dark mode, 14px footer, stacked Coming up, Report an issue) | open | 4.3 |
| UX G18 report and ask links on brief detail | open | 4.6 |
| UX G19, G20 (a11y), G22–G28, G31 | open | 2.8 (SM-added) |
| UX G20 edit holding (FR4) | open | 2.2 |
| UX G21 CSV "Already added" | open | 2.3 |
| UX G29 SMS terms page | open | 2.6 |
| UX G35 delay notice | open | 4.4 |
| PO F1 push, CI, branch protection | pushed; CI unverified | 1.4 [Founder] |
| PO F2 delay-notice storage | resolved (migration) | n/a |
| PO F3 delay notice code | open | 4.4 |
| PO F4, F5 holdings-first order | resolved | 4.3 ✓, 4.6 ✓ |
| PO F6 email opt-out list | resolved | 5.5 ✓ |
| PO F7 delivery windows | resolved (20:45 accepted) | 2.4 ✓ |
| PO F8 invite-token signup | resolved | 2.1 ✓ |
| PO F9 `.gitignore` | resolved | 1.1 ✓ |
| PO F10 O3 hidden inputs | resolved (server-side test still open) | 2.2 |
| PO F11 proxy matcher | resolved | 4.5 ✓ |
| PO F12 SM tagging and §16 tasks | done in these files | this index |
| PO F13 `rls.sql`, eval job, axe, lockfiles, Dependabot | open | 1.2, 1.4, 5.7, 2.8 |
| PO F14 UX spec fidelity | non-blocking | n/a |
| Not in any PRD AC: Postgres storage and the loop never run for real | open | 3.7 (SM-added) |
| Not in any PRD AC: contract parity fixtures (test strategy) | open | 1.4 |
| Not in any PRD AC: web NYSE holiday calendar parity | open | 2.7 |

## SM-added stories (approved by the team lead, 2026-09-16)
- **2.8 Accessibility & design-system pass.** It collects the "should" and "could" UX gaps no AC covers, plus axe in CI (front-end-spec §13.2 proposed this chore).
- **3.7 Postgres integration & founder-loop dry run.** Nothing proves the Python `PostgresStorage` implementations or the cross-service loop against a real database.
