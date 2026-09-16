# Epic 6: Launch readiness

> Sharded by the PO ("Sarah") on 2026-09-16 from `docs/prd.md` v0.2. **`docs/prd.md` stays the source of truth:** edit it, then re-shard. The story text and acceptance criteria below are copied verbatim; only the "Sharding notes" block is PO-added context for the Scrum Master.
> Precedence: product-owner decisions (PRD §1.3) > adopted overrides O1–O6 (PRD §1.3.1) > `docs/CONTRACTS.md` > PRD > architecture > plan.

## Sharding notes (PO)
- **Covers:** FR37, FR38, NFR3, NFR7, NFR13, NFR20–NFR22, and the launch gates: data license (D3), counsel, postal address (D14), 10DLC, soak.
- **Depends on:** E1–E5. Story 6.6 no longer builds the `/r/` redirect or the report form (moved to 4.6). It computes metrics and adds the weekly survey.
- **Suggested order:** 6.1 → 6.2 → 6.3 → 6.6 → 6.4 → 6.7.
  - Story 6.5 (SMS) waits on the business-entity and 10DLC decision. It isn't required for the email-only beta go-live.
- **External or founder work:**
  - Counsel engagement (6.4; A4/A5 retention).
  - Commercial data license (6.3).
  - Twilio + 10DLC (6.5, later).
  - Staging and prod projects (6.7; A6).
  - Sentry (optional, 6.1).
- **Load for dev:** `docs/architecture.md` §11, §12, §17, §18; CONTRACTS §pipeline-runs (alerts), §beta-access, §engagement; `docs/front-end-spec.md` §4.11.

### E6: Launch readiness
**Goal:** the founder can operate the beta reliably, and no user beyond the founder is invited until the data license, legal review, and on-time soak gates pass.

**Story 6.1: Monitoring & alerts**
As the founder, I want to be told when something breaks so that briefs still go out.
1. Logs are structured per NFR20. Sentry is wired into web, research, and chat behind `SENTRY_DSN` (optional; everything works with it unset).
2. Alerts per NFR21 (job failure, deadline miss, flag, budget, bounce spike, undelivered +10 min). A forced failure proves the email alert path.
3. The daily ops summary email is sent (NFR22).

**Story 6.2: Runbooks & kill switch**
As the founder, I want written procedures so that I can recover at 6:30am.
1. `docs/runbooks/` covers: rerun a stage/date/user, release or discard flagged briefs, pause the pipeline (Scheduler pause + `PIPELINE_ENABLED=false`), vendor outage, rotate secrets, handle a user data-deletion request, handle a factual-error report (correction in the next brief).
2. The kill switch is tested: disabled pipeline or delivery exits cleanly with an alert.

**Story 6.3: Data-license gate & provider swap proof**
As the founder, I want the license rule enforced in code so that I can't accidentally breach vendor terms.
1. While `DATA_LICENSE_CONFIRMED=false`, invite creation is refused unless the invite is email-bound to an `ADMIN_EMAILS` address; unbound and non-admin invites are refused (tested, O2).
2. A second `MarketDataProvider` adapter (stub or candidate vendor) passes the same contract tests, proving the swap.
3. The license checklist records vendor, plan, and written display/redistribution terms, and who signed.

**Story 6.4: Counsel review packet & launch checklist**
As the founder, I want a ready-to-send review packet so that lawyer review is fast and cheap.
1. `docs/launch-checklist.md` has sign-off items: securities counsel (publisher exclusion, both personalization modes), telecom/privacy counsel (TCPA, CAN-SPAM, CCPA), legal pages final, postal address (D14), data license (6.3), 10DLC approved (6.5), soak passed (6.7).
2. The packet includes 10 sample briefs (both modes), 20 chat transcripts including directive questions, eval results, questionnaire screenshots, and the disclaimers.
3. The procedure for flipping `goal_aware` is documented and gated on the signed item (NFR3).

**Story 6.5: SMS channel enablement (flag-gated) & 10DLC packet**
As a user who prefers text, I want to receive my brief by SMS once it's approved so that I don't need to open email.
1. With `SMS_ENABLED=true`: phone entry → OTP verification → SMS consent (exact text) → double opt-in confirmation text (FR37).
2. The deliverer sends brief SMS via Twilio at ≥ 08:00 local, applying skip rules, `to_gsm7`, and a segment count log.
3. The 10DLC registration packet (brand type, campaign description, sample messages, opt-in flow screenshots, privacy/terms URLs) is in `docs/`.
4. With the flag false, nothing SMS-outbound runs (tested). The E2E test covers both flag states.

**Story 6.6: Engagement metrics & feedback**
As the founder, I want the success metrics computed so that I can judge the beta.
1. Click-through is computed from the `link_clicks` rows written by the `/r/{token}` redirect (built in Story 4.6).
2. The weekly 1-question survey (GET shows, POST writes) stores responses; together with the Report-issue form from Story 4.6 they are viewable in `/admin` (FR38).
3. An admin metrics view covers on-time %, pipeline success %, click-through, reply rate, retention, flag rate, citation coverage, and cost per user-day (brief §5).
4. The citation link-checker job (HTTP status + allowed domain) runs daily on delivered briefs.

**Story 6.7: Staging soak & go-live gate**
As the founder, I want a full trading week of founder-only operation so that I invite users only once delivery is proven.
1. A staging and production pipeline runs 5 consecutive trading days for the founder account with Schedulers enabled.
2. Meets NFR14 (on-time, no manual rerun on ≥ 4 of 5 days), zero sent policy failures, and cost per user-day recorded.
3. The E2E manual script passes: invite link → signup → holdings → brief email → reply "should I sell NVDA?" (educational reframe + disclaimer + citations) → unsubscribe via POST.
4. Go-live requires every launch-checklist item to be signed. Only then are `DATA_LICENSE_CONFIRMED` and invites for others enabled.
