# Epic 6: Launch readiness

> Re-sharded by the PO ("Sarah") on 2026-10-04 from `docs/prd.md` v0.7.3 (first sharded 2026-09-16 from v0.3). **`docs/prd.md` stays the source of truth:** edit it, then re-shard. The story text and acceptance criteria below are copied verbatim; only the "Sharding notes" block is PO-added context for the Scrum Master.
> Precedence: product-owner and founder decisions (PRD §1.3, §1.3.2 F1–F27) > adopted overrides O1–O6 (PRD §1.3.1, O1 amended by F1, O4 superseded by F8) > `docs/CONTRACTS.md` > PRD > architecture > plan.

## Sharding notes (PO)
- **Covers:** FR37, FR38, NFR3, NFR7, NFR13, NFR20–NFR22, and the launch gates: data license (D3), counsel, postal address (D14), 10DLC, soak.
- **Depends on:** E1–E5. Story 6.6 no longer builds the `/r/` redirect or the report form (moved to 4.6). It computes metrics and adds the weekly survey.
- **Suggested order:** 6.1 → 6.2 → 6.3 → 6.6 → 6.4 → 6.7.
- **v0.7 (2026-10-03, F21/F25):** Story 6.6 gains AC5, the beta success measures (day-28 retention of daily opens from first-party `/briefs/[date]` page views, the weekly survey average and response rate, cost per user-day with the D23 trigger). Story 11.4 (E11) later turns SMS on for real users on top of 6.5.
  - Story 6.5 (SMS) waits on the business-entity and 10DLC decision. It isn't required for the email-only beta go-live.
- **External or founder work:**
  - Counsel engagement (6.4; A4/A5 retention).
  - Commercial data license (6.3).
  - Twilio + 10DLC (6.5, later).
  - Staging and prod projects (6.7; A6).
  - Sentry (optional, 6.1).
- **Load for dev:** `docs/architecture.md` §11, §12, §17, §18; CONTRACTS §pipeline-runs (alerts), §beta-access, §engagement; `docs/front-end-spec.md` §4.11.
- **v0.4 (2026-09-29) launch-gate additions:**
  - 6.4 AC1/AC4: counsel reviews the compliance corpus and adjudicator eval set (FR39, Story 4.8); the packet adds sample week-ahead briefs.
  - **Pre-invite model gate (F7):** agents default to `claude-sonnet-5` for founder-only testing. Before any other user is invited, the founder chooses production models (`claude-opus-5` or per agent via `MODEL_*`) and the NFR4 and NFR26 evals pass on them (6.4 AC1, 6.7 AC5).
  - 6.5 AC1: a number that opted out before (any account, or before signup) needs fresh consent. 6.5 AC3: the 10DLC frequency and samples include the Sunday text.
  - 6.7 AC5: the soak includes one Sunday week-ahead delivery.
- **v0.5 (2026-09-30):**
  - **6.4 AC5 (F9):** new pre-invite gate. Securities counsel signs off the Market commentary section and the importance ratings before `COMMENTARY_SECTION_ENABLED` can be set to true (FR44). Review it together with E9/E10.
  - **6.6 AC3 (F8):** "reply rate" becomes web chat usage; click-through includes teaser → full brief opens.
  - **6.7 AC3 (F8):** the E2E script uses the teaser email, the four-section brief page, and a question in web chat. Story 5.5 is no longer a go-live blocker.
  - **Data vendor (6.3):** the commercial vendor should also provide key figures and, ideally, analyst rating changes with display rights (F9).
- **v0.6 (2026-10-02):** new **Story 6.4 AC6** lists every pre-invite gate in one place (data license, counsel, PO box, production models, `ticker_digests` access lock "L1", Supabase leaked-password protection, Google Cloud trial-end decision before 2026-12-30). 6.4 AC5: commentary stays off for everyone until counsel signs (F11). 6.5 AC3: the 10DLC packet uses the chosen brand (F14). 6.6 AC3: click-through counts start with Story 4.6 (F15).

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
1. `docs/launch-checklist.md` has sign-off items: securities counsel (publisher exclusion, both personalization modes), telecom/privacy counsel (TCPA, CAN-SPAM, CCPA), legal pages final, postal address (D14), data license (6.3), 10DLC approved (6.5), soak passed (6.7). *(v0.4)* Also: securities counsel has reviewed the compliance corpus and the adjudicator's labeled eval set (FR39, Story 4.8), and the founder has chosen the production models (`claude-opus-5` again, or a model per agent via `MODEL_*`), replacing the founder-testing default `claude-sonnet-5` (F7).
4. *(v0.4)* The packet also includes the compliance corpus with its `corpus_version`, the adjudicator eval results (NFR26), and 3 sample week-ahead briefs.
5. *(v0.5, F9)* **Pre-invite gate for Market commentary:** the checklist has a securities-counsel sign-off item for the commentary section (attributed third-party summaries and analyst rating changes, FR42 section 4) and for the importance ratings (FR43). Until it is signed, `COMMENTARY_SECTION_ENABLED` stays `false`, so nobody sees commentary, the founder included (FR44, F11); the ratings ship with the MVP but are part of the same review. The packet includes 5 sample four-section briefs (with commentary and importance labels) and the NFR4 cases for ratings and commentary. Counsel should review it together with E9 (bull/bear cards) and E10 (sentiment), which raise similar questions. The flip procedure is documented like `goal_aware` (NFR3).
6. *(v0.6)* **Pre-invite gates.** No invite goes to anyone but the founder until every one of these is signed on the checklist: (a) a commercial market-data license with display rights, including key figures (D3, Story 6.3; F19: the derived free-plan revenue is a testing workaround only); (b) securities counsel review (AC1, AC5); (c) the postal address, a PO box or virtual mailbox (D14); (d) the production models chosen (F7, Story 6.7 AC5); (e) `ticker_digests` read access locked down, so a signed-in user can read only the digests for tickers they hold, not the whole table (QA follow-up "L1" from Stories 3.9 and 4.11, being fixed now); (f) leaked-password protection turned on in Supabase Auth (it refuses passwords known from public breaches); (g) the Google Cloud decision made before the free trial ends on 2026-12-30 (upgrade the billing account or move), so the pipeline doesn't stop (§7 risk 11).
2. The packet includes 10 sample briefs (both modes), 20 chat transcripts including directive questions, eval results, questionnaire screenshots, and the disclaimers.
3. The procedure for flipping `goal_aware` is documented and gated on the signed item (NFR3).

**Story 6.5: SMS channel enablement (flag-gated) & 10DLC packet**
As a user who prefers text, I want to receive my brief by SMS once it's approved so that I don't need to open email.
1. With `SMS_ENABLED=true`: phone entry → OTP verification → SMS consent (exact text) → double opt-in confirmation text (FR37). If the number has opted out before (from any account, or before signup), consent is required again and nothing is texted until it is given (CONTRACTS, "A prior opt-out follows the number").
2. The deliverer sends brief SMS via Twilio at ≥ 08:00 local, applying skip rules, `to_gsm7`, and a segment count log.
3. The 10DLC registration packet (brand type, campaign description, sample messages, opt-in flow screenshots, privacy/terms URLs) is in `docs/`. The message frequency and sample messages include the Sunday week-ahead text (FR40–FR41). *(v0.6, F14)* The brand name in the packet is the one the founder has chosen by then, not the working description "Investing Brief".
4. With the flag false, nothing SMS-outbound runs (tested). The E2E test covers both flag states.

**Story 6.6: Engagement metrics & feedback**
As the founder, I want the success metrics computed so that I can judge the beta.
1. Click-through is computed from the `link_clicks` rows written by the `/r/{token}` redirect (built in Story 4.6).
2. The weekly 1-question survey (GET shows, POST writes) stores responses; together with the Report-issue form from Story 4.6 they are viewable in `/admin` (FR38).
3. An admin metrics view covers on-time %, pipeline success %, click-through (including teaser → full brief opens; *v0.6, F15:* counted only once Story 4.6's tracked links are switched on), web chat usage (share of active users who ask at least one chat question per week; replaces "reply rate", F8), retention, flag rate, citation coverage, and cost per user-day (brief §5).
4. The citation link-checker job (HTTP status + allowed domain) runs daily on delivered briefs.
5. *(v0.7, F21/F25)* The metrics view shows the §1.6 beta success measures: **day-28 retention of daily opens** (share of users signed up ≥ 28 days ago who opened their full brief page on ≥ 3 of the last 5 trading days, counted from first-party page views of `/briefs/[date]`, so it works while email links are untracked, F15), the **weekly survey average and response rate**, and **cost per active user-day** (7-day average) against the $0.25 target, with the D23 trigger (two weeks over target) highlighted.

**Story 6.7: Staging soak & go-live gate**
As the founder, I want a full trading week of founder-only operation so that I invite users only once delivery is proven.
1. A staging and production pipeline runs 5 consecutive trading days for the founder account with Schedulers enabled.
2. Meets NFR14 (on-time, no manual rerun on ≥ 4 of 5 days), zero sent policy failures, and cost per user-day recorded.
3. The E2E manual script passes: invite link → signup → holdings → teaser email (from the no-reply address, no Reply-To) → "Read your full brief" opens the four-section brief with importance labels → ask "should I sell NVDA?" in the web chat (educational reframe + disclaimer + citations) → unsubscribe via POST. *(v0.5, F8: was "reply 'should I sell NVDA?'" to the email.)*
4. Go-live requires every launch-checklist item to be signed. Only then are `DATA_LICENSE_CONFIRMED` and invites for others enabled.
5. *(v0.4)* The soak includes one Sunday with a week-ahead brief delivered on time. **Pre-invite gate (F7):** before the first non-founder invite, the `MODEL_*` settings in production are switched from the founder-testing default `claude-sonnet-5` to the founder's chosen production models, and the advice-policy eval (NFR4) and adjudicator eval (NFR26) pass on those models.
