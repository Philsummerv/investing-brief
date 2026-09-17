# Investing Brief PRD: Sharded Epics

> Sharded by the PO ("Sarah") on 2026-09-16 from `docs/prd.md` v0.3 for the Scrum Master.
> **`docs/prd.md` stays the source of truth.** Goals, settled decisions, FR/NFR text, UI goals, technical assumptions, and the PM checklist live only there. Edit the PRD, then re-shard.
> PO validation, follow-ups, and pending founder decisions: `docs/po-validation.md`.

## Precedence
Product-owner decisions (PRD §1.3) > adopted overrides O1–O6 (PRD §1.3.1) > `docs/CONTRACTS.md` > PRD > `docs/architecture.md` > the plan.

## Epics

| Epic | File | Stories | Covers | Depends on |
|---|---|---|---|---|
| E1 Foundation & CI | [epic-1-foundation-ci.md](epic-1-foundation-ci.md) | 1.1–1.5 | NFR9, NFR10, NFR25 | Founder accounts |
| E2 Accounts, holdings & onboarding | [epic-2-accounts-onboarding.md](epic-2-accounts-onboarding.md) | 2.1–2.8 | FR1–FR10, NFR23–24 | E1; first invite via SQL (A1) |
| E3 Morning research pipeline | [epic-3-research-pipeline.md](epic-3-research-pipeline.md) | 3.1–3.7 | FR11–FR17 | E1; Anthropic, Finnhub, SEC UA |
| E4 Brief composition, review & delivery | [epic-4-brief-delivery.md](epic-4-brief-delivery.md) | 4.1–4.7 | FR18–FR28 | E2, E3; Resend domain (delay-notice migration landed) |
| E5 Educational chat | [epic-5-educational-chat.md](epic-5-educational-chat.md) | 5.1–5.7 | FR29–FR36 | E1 (5.5 needs 4.4) |
| E6 Launch readiness | [epic-6-launch-readiness.md](epic-6-launch-readiness.md) | 6.1–6.7 | FR37–FR38, NFR20–22 | E1–E5; counsel, license |
| E7 Post-MVP backlog | [epic-7-post-mvp-backlog.md](epic-7-post-mvp-backlog.md) | titles only | — | — |

41 MVP stories (39 from the PM, plus 2.8 and 3.7 added by the SM and approved by the team lead). Every epic leaves production deployable (PRD §5).

## Cross-cutting rules every story must respect
- **Adopted overrides (PRD §1.3.1):**
  - **O1:** a flagged brief is never sent. At the user's delivery time the user gets a content-free "Today's brief is delayed for a quality check" notice. The founder can Release or Discard until 12:00 local.
  - **O2:** invites are single-use link tokens with an optional email binding. While `DATA_LICENSE_CONFIRMED=false`, they must be bound to `ADMIN_EMAILS`.
  - **O3:** shares and weight % inputs only in `goal_aware`.
  - **O4:** an email reply unsubscribes only on the unambiguous phrases in CONTRACTS, and the confirmation links to "Turn emails back on".
  - **O5:** holdings come first, then the market overview.
  - **O6:** email 07:00–21:00 local, SMS 08:00–20:45 local; the deliverer runs every 15 min, all day.
- **Flags default safe:** `PERSONALIZATION_MODE=format_only`, `SMS_ENABLED=false`, `DATA_LICENSE_CONFIRMED=false`.
- **Compliance in code:** disclaimers are constants, GSM-7 normalization, GET never mutates, opt-outs before any LLM call.
- **Builds and tests** are verified only in GitHub Actions or Codespaces.

## Suggested cross-epic sequence
1. E1 (1.1, 1.2, 1.4), then the E2 compliance hotfix + 2.1 (invite tokens; unblocks E2E).
2. E3 with 3.6 before real analyst calls. E5.6 (STOP handling) early.
3. E2 remainder. E4 in the order 4.1 → 4.2 → 4.3 → 4.5 → 4.6 → 4.4 → 4.7.
4. E5 remainder, then E6. 6.5 (SMS) is not needed for the email-only beta.

## Architecture shards for dev agents
`docs/architecture/index.md`: coding standards, tech stack, source tree, test strategy, security.
