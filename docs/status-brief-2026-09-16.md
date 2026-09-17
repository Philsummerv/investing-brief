# Investing Brief: status brief

**Date:** 2026-09-16 · **For:** the founder · **Checkpoint:** branch `wip/qa-fixes-2026-09-16` (unfinished work); `main` holds the last clean state

---

## 1. Where we are, in one paragraph

A working first version of all three services exists and is on GitHub:
- **Website:** Next.js on Vercel.
- **Morning research pipeline:** Python, to run on Google Cloud.
- **Chat assistant:** Python, to run on Google Cloud.
- **Database:** Supabase, with 3 migrations.

The full BMAD planning set is written, and QA has reviewed the first 10 stories. The QA fixes were partway done when the usage limit stopped every agent. Nothing has been deployed as a working product yet, and nothing has run against real Supabase, real Claude, or real email.

## 2. What's saved where

| Location | What it holds | State |
|---|---|---|
| `main` @ `369b539` | Initial MVP (`bc2ff34`) + CI e2e fixes | Clean. CI on `bc2ff34`: web ✅ research ✅ chat ✅ e2e ❌. The `369b539` fix hasn't been confirmed yet. |
| `wip/qa-fixes-2026-09-16` | All unfinished QA-fix work, story files, QA reports, 4th migration, this brief | **Not mergeable yet** (see §4) |

## 3. Test status at checkpoint (run locally on the WIP code)

| Service | Result | Notes |
|---|---|---|
| Chat | **237 passed**, lint clean | QA fixes 1–5 done |
| Research | **130 passed, 2 failed, 1 test file broken** | Stopped mid-refactor (renaming the fallback-digest tags) |
| Website | **Not run** | Not run on your PC because of Smart App Control. New tests are unrun, and the brief page was mid-edit. CI will check. |

## 4. Unfinished work (resume here)

| # | Owner | Task | State |
|---|---|---|---|
| 1 | Research | Finish the fallback-digest tag rename (`DEADLINE_MODEL_TAG` import error), then QA fixes COMP-001 (cautious-mode policy leak), QUIET-001/COLL-001, COMP-003, MACRO-001, COMP-002, and arch §16 row 21 | Partly done, tests failing |
| 2 | Website | Arch §16 row 19: archive/dashboard use `brief_day_states`; SMS re-consent. The brief detail page was mid-edit. | Partly done, unverified |
| 3 | Website | Get the new route tests (chat, unsubscribe) passing in CI | Written, unrun |
| 4 | Chat | Arch §16 row 20 (STOP from numbers with no account); make the guard-retry system message model-aware (Opus 5 only) | Not started |
| 5 | Architect | CONTRACTS note for the new SMS opt-out phrasing; re-extract `docs/architecture/` shards | Not started |
| 6 | PM | Write epics **E8 Research history, E9 Bull/bear cases, E10 Sentiment & trends** (approved by you) | Not started |
| 7 | QA | Re-review the stories after fixes; nothing is "Done" yet (9 CONCERNS, 1 FAIL) | Waiting |

**⚠️ Database:** don't apply `20260916030000_qa_fixes.sql` to Supabase until item 2 ships with it.

## 5. Decisions already made

- **Compliance posture:** educational only; not an investment adviser.
  - Personalization defaults to `format_only`. Goal-based mode is built but off until a securities lawyer approves it.
  - A waiver does **not** make paid tailored advice legal.
- **Beta:** free, invite-only (single-use links, max 25), email-first. SMS is off until 10DLC registration, which needs an entity.
- **Data:** SEC EDGAR + Finnhub for **your testing only**. A commercial data license is required before inviting anyone else.
- **Compute:** cloud only (Vercel + Supabase + Google Cloud Run). Claude `claude-opus-5` for all agents. AI budget **$10/day**.
- **Process:** BMAD roles, emulated with Claude agents. Builds and tests run in GitHub Actions, because Smart App Control blocks Node locally.

## 6. Decisions waiting on you

| ID | Question | Current default |
|---|---|---|
| A1 | First invite created with one SQL command | Yes |
| A2 | Keep batch processing (cheaper, more complex) vs. regular calls only | Keep batches |
| A3 | $10/day budget counts all AI use; only per-stock research degrades | Yes |
| A4/A5 | Data retention after account deletion | Ask a lawyer |
| A6 | Separate staging and production projects | Yes |
| P1 | "Brief delayed" notice also when a brief failed or wasn't reviewed? | Flagged only |
| P2 | Notice wording for delivery times after noon | Proposed wording |
| P3 | Email phrases that count as unsubscribe | List in CONTRACTS |
| P4 | Extra onboarding pages (`/onboarding/preferences`, `/holdings`) | Proposed |
| — | Research paid-tier options (partner with an RIA vs. register)? | Not started |

## 7. Recommended plan

**Step 1: Stabilize (next session, ~1–2 hours of agent time).** Run fewer agents at once to save usage.
1. Finish items 1–5 in §4, one service at a time.
2. Push the WIP branch, open a pull request, and get **all CI jobs green**, including e2e.
3. QA re-review, then merge to `main`. Turn on branch protection.

**Step 2: Founder loop (you + agents).** Goal: *you* get a real brief by email and can reply to it.
1. Supabase + Vercel setup (walkthrough in chat; only the first 3 migrations until Step 1 merges).
2. Buy a domain; set up Resend (sending) and Postmark (inbound replies); get a PO box / virtual mailbox address.
3. Google Cloud: deploy the chat service + research jobs with `infra/deploy.sh`, schedules **paused**.
4. Run the pipeline manually on your own holdings, with real Claude and real EDGAR/Finnhub.
5. Stories 3.6 (AI cost ledger) and 3.7 (real-database test) must land before the first real run.

**Step 3: Before inviting anyone else.**
- Commercial market-data license (`DATA_LICENSE_CONFIRMED=true`)
- Securities-lawyer review: legal pages, disclaimers, format_only posture, KB wording
- Advice-refusal eval passing (story 5.7); a week-long soak of daily briefs to yourself
- Spend limits on the Anthropic keys; monitoring alerts tested

**Step 4: Features.** In order: E8 research history (news timeline, filing changes, search past briefs), E9 bull/bear cards, then E10 sentiment/tone tracking. After that, the backlog: real-time alerts, portfolio X-ray, audio brief, brokerage sync.

**Step 5: Business (when ready).** Form an LLC/EIN, then SMS registration (~10–15 days). Only then consider a paid tier: an educational paid tier first, and RIA partnership or registration only if you want tailored advice.

## 8. Your to-do list (no agent usage needed)

- [ ] Vercel → Settings → Root Directory = `apps/web` → redeploy
- [ ] Supabase project + first 3 migrations + your invite (`select public.create_invite('you@…');`)
- [ ] Check CI for commit `369b539` (did e2e go green?)
- [ ] Optional: `winget install GitHub.cli`, then `gh auth login`, so agents can read CI logs directly
- [ ] Answer §6
- [ ] Start on: domain name, PO box, Anthropic spend limit

## 9. How to resume

Tell Claude: **"resume from the status brief"**. The session memory notes and this file point at the WIP branch and the task list in §4.

**Key docs:**
- `docs/brief.md`: market and regulatory research
- `docs/prd.md` + `docs/prd/`: requirements and epics
- `docs/architecture.md` + `docs/CONTRACTS.md`: design and shared contracts
- `docs/front-end-spec.md`: UX
- `docs/stories/README.md`: story index and next sprint
- `docs/qa/assessments/qa-summary-2026-09-16.md`: QA findings
- `docs/po-validation.md`: gates and the accounts checklist
