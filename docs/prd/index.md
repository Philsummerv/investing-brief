# Investing Brief PRD: Sharded Epics

> Re-sharded by the PO ("Sarah") on 2026-10-09 from `docs/prd.md` v0.7.5 (E11 re-synced from v0.7.6 and v0.7.7) for the Scrum Master (first sharded 2026-09-16 from v0.3).
> **`docs/prd.md` stays the source of truth.** Goals, settled decisions, FR/NFR text, UI goals, technical assumptions, and the PM checklist live only there. Edit the PRD, then re-shard.
> PO validation, follow-ups, and pending founder decisions: `docs/po-validation.md`.

## Precedence
Product-owner and founder decisions (PRD §1.3, §1.3.2 F1–F30) > adopted overrides O1–O6 (PRD §1.3.1, O1 amended by F1, O4 superseded by F8) > `docs/CONTRACTS.md` > PRD > `docs/architecture.md` > the plan.

## Epics

| Epic | File | Stories | Covers | Depends on |
|---|---|---|---|---|
| E1 Foundation & CI | [epic-1-foundation-ci.md](epic-1-foundation-ci.md) | 1.1–1.5 | NFR9, NFR10, NFR25 | Founder accounts |
| E2 Accounts, holdings & onboarding | [epic-2-accounts-onboarding.md](epic-2-accounts-onboarding.md) | 2.1–2.9 | FR1–FR10, NFR23–24 | E1; first invite via SQL (A1) |
| E3 Morning research pipeline | [epic-3-research-pipeline.md](epic-3-research-pipeline.md) | 3.1–3.11 | FR11–FR17, FR40, FR42–FR43 | E1; Anthropic, Finnhub, SEC UA |
| E4 Brief composition, review & delivery | [epic-4-brief-delivery.md](epic-4-brief-delivery.md) | 4.1–4.11 | FR18–FR28, FR39–FR45, NFR26 | E2, E3; Resend domain (delay-notice migration landed) |
| E5 Educational chat | [epic-5-educational-chat.md](epic-5-educational-chat.md) | 5.1–5.7 (5.5 removed by F8) | FR29–FR32, FR34–FR36 (FR33 removed) | E1 |
| E6 Launch readiness | [epic-6-launch-readiness.md](epic-6-launch-readiness.md) | 6.1–6.7 | FR37–FR38, NFR20–22 | E1–E5; counsel, license |
| E7 Post-MVP backlog | [epic-7-post-mvp-backlog.md](epic-7-post-mvp-backlog.md) | titles only | — | — |
| E8 Research history (post-MVP) | [epic-8-research-history.md](epic-8-research-history.md) | 8.1–8.3 | — | Built behind switches (F30); on for others after go-live (6.7) |
| E9 Bull/bear cards (post-MVP, counsel required) | [epic-9-bull-bear-cards.md](epic-9-bull-bear-cards.md) | 9.1–9.3 | — | 4.8–4.9, counsel (6.4) |
| E10 Sentiment & trends (post-MVP) | [epic-10-sentiment-trends.md](epic-10-sentiment-trends.md) | 10.1–10.3 | — | E3, go-live |
| E11 Differentiators & growth (post-MVP, v0.7) | [epic-11-differentiators-growth.md](epic-11-differentiators-growth.md) | 11.1–11.6 (11.3 points to 8.2) | — | Built behind switches (F30); on for others after go-live (6.7); 11.4 also 10DLC; 11.6 also license + counsel |

49 MVP stories (39 from the PM, plus 2.8 and 3.7 added by the SM and approved by the team lead, plus 3.8, 4.8, 4.9, and 4.10 added in PRD v0.4 from the founder decisions of 2026-09-29, plus 3.9, 3.10, and 4.11 added in PRD v0.5 from the founder decisions of 2026-09-30, plus 2.9 added in PRD v0.6 from the founder decision of 2026-10-02 (F20), minus 5.5, removed by F8). E8–E11 are post-MVP (E11 added in PRD v0.7 from the founder decisions of 2026-10-03, F23–F24). Every epic leaves production deployable (PRD §5). Plus 3.11 added in PRD v0.7.3 from founder decision F27 (2026-10-04).

## Cross-cutting rules every story must respect
- **Adopted overrides (PRD §1.3.1):**
  - **O1:** a flagged brief is never sent. At the user's delivery time the user gets a content-free "Today's brief is delayed for a quality check" notice. The founder can Release or Discard until 12:00 local. **Amended by F1:** before a brief is flagged, the compliance adjudicator (FR39, Stories 4.8–4.9) gives a second opinion; only "clear" with a corpus citation lets it proceed, and gray counts as advice-like.
  - **O2:** invites are single-use link tokens with an optional email binding. While `DATA_LICENSE_CONFIRMED=false`, they must be bound to `ADMIN_EMAILS`.
  - **O3:** shares and weight % inputs only in `goal_aware`.
  - **O4:** *superseded by F8 (2026-09-30).* Brief emails are no-reply, so there is no unsubscribe-by-reply. The unsubscribe link plus the one-click headers are the email opt-out.
  - **O5:** holdings come first, then the market overview (since F8/F9: on the full web brief page, and in the order of the email teaser).
  - **O6:** email 07:00–21:00 local, SMS 08:00–20:45 local; the deliverer runs every 15 min, all day.
- **Flags default safe:** `PERSONALIZATION_MODE=format_only`, `SMS_ENABLED=false`, `DATA_LICENSE_CONFIRMED=false`.
- **Compliance in code:** disclaimers are constants, GSM-7 normalization, GET never mutates, opt-outs before any LLM call.
- **Builds and tests** are verified only in GitHub Actions or Codespaces.
- **Founder decisions of 2026-09-29 (PRD §1.3.2):**
  - **F2:** a Sunday week-ahead brief is in the MVP (3.8, 4.10). It is the only non-trading-day run; the switch defaults to on (founder to confirm).
  - **F4:** D2–D5 and D7–D18 are accepted.
  - **F7:** every agent defaults to `claude-sonnet-5` during founder-only testing. Choosing production models is a pre-invite gate (6.4, 6.7). `fallbacks="default"` goes only to the Opus 5/5.5 and Fable 5/5.1 models.
  - **SMS:** a STOP follows the phone number, even when it came before signup, and consent is needed again after it (FR37; phrase rules only in CONTRACTS, FR34).
  - **NFR16:** a failed news, filings, or collect source is "coverage unavailable", never quiet (funds excepted).
- **Founder decisions of 2026-09-30 (PRD §1.3.2):**
  - **F8, one-way email:** every brief email comes from a no-reply address with no Reply-To and is a short teaser with a link to the full brief on the web (FR45). No inbound email, no email chat (FR33 and Story 5.5 removed). Questions go to the web chat. SMS replies (STOP, HELP, chat by text) stay as specified.
  - **F9, four sections:** every holding is researched and shown in four sections in a fixed order: Company (with key figures), Sector & industry (SEC SIC codes), Macro & policy (stated link, never a predicted stock effect), Market commentary (attributed, summarized and linked; founder-only until counsel signs off, `COMMENTARY_SECTION_ENABLED=false`). Empty sections say "Nothing new". Every item has an importance rating 1–5 meaning significance to the company, never price direction, shown in neutral style (FR42–FR44; CONTRACTS §four-sections).
  - **PM defaults D19–D21:** decided by the founder on 2026-10-01 (F10–F12, below).
- **Founder decisions of 2026-10-01 (PRD §1.3.2):**
  - **F10:** D19 confirmed: macro news alone never wakes a quiet ticker.
  - **F11 (replaces D20):** while `COMMENTARY_SECTION_ENABLED=false`, every reader, admins included, sees Market commentary as "This part of the brief is coming soon."; nothing is collected or researched for it, and it never wakes a quiet ticker.
  - **F12:** D21 confirmed; unrated (code-built) items read "Unable to determine accurate importance rating".
  - **F13:** production signs in to Claude with Anthropic Workload Identity Federation from Cloud Run; no Anthropic API key is stored anywhere (API key for local development only). Vertex AI was rejected.
  - **F14:** *(superseded by F28: the brand is investingbrief.ai)* "Investing Brief" is a working description, not the brand; outward-facing text must not present it as the brand.
- **Founder decisions of 2026-10-02 (PRD §1.3.2):**
  - **F15/F16:** until Story 4.6 ships, email links go straight to the site (`LINK_TRACKING_ENABLED=false`) and emails have no "Report an issue" link.
  - **F17:** only sector items rated importance ≥ `SECTOR_WAKE_MIN_IMPORTANCE` (default 3) wake a quiet ticker.
  - **F18:** macro runs first (soft deadline 05:05 ET, `DEADLINE_MACRO_ET`), then the sector step (soft deadline 05:15 ET, `DEADLINE_SECTOR_ET`), then the analysts. *(Amended by F29: macro and sector run side by side, both by 05:15.)*
  - **F19:** on the free Finnhub plan, revenue (TTM) = market cap ÷ price-to-sales, shown as approximate or "not available"; a commercial data vendor is still required before invites.
  - **F20:** visual redesign ("modern finance app" look) in new Story 2.9; it supersedes Story 2.8 AC4 (fonts) and AC5.
- **Founder decisions of 2026-10-03 (PRD §1.3.2):**
  - **F21/F22:** users first, not revenue; mostly free (no paid tier for the MVP or beta). The data license is still required before invites, and cost per user-day (≤ $0.25, NFR18) is critical because the founder pays it (D23 cost levers).
  - **F23:** organic growth, no paid ads; marketing never promises returns or implies advice (NFR1).
  - **F24:** four differentiators after the current milestone: themes (11.1), learn as you read (11.2), filing changes (8.2, promoted), text brief and replies (11.4). Build order D22: 11.1 → 11.2 → 8.2 → 11.4. Nothing timed to market activity without counsel.
  - **F25:** beta target is investors at 2+ brokers; success measures in PRD §1.6 (Story 6.6 AC5).
- **Founder decisions of 2026-10-04 (PRD §1.3.2):**
  - **F26:** web-first: the website is the product; email and SMS are optional notifications (wording only, no behaviour change).
  - **F27:** more figures on each web stock card, all from data by code with a plain explanation each (Story 3.11); price-history figures behind `TECHNICALS_ENABLED` (off on the free plan); no trading-signal words anywhere.
- **Founder decisions of 2026-10-05 (PRD §1.3.2):**
  - **F28:** the brand is **investingbrief.ai** (lowercase); email sender "investingbrief.ai <brief@investingbrief.ai>" on the verified Resend domain; supersedes F14. Consent sentences and legal-page body text keep "Investing Brief" until counsel approves a versioned change.
  - **F29:** hybrid batching: macro runs alongside the sector step from 04:45 (soft deadline 05:15, attempt timeout + one retry, always synchronous); sector and analyst research batch first (cutoffs 05:05 and 05:20, `BATCH_MIN_WAIT_MINUTES` 8), then synchronous; `RESEARCH_BATCH_ENABLED` switches batching off; amends F18.
- **Founder decision of 2026-10-09 (PRD §1.3.2):**
  - **F30:** the E8–E11 features are built before go-live, each behind its own switch that is off by default (`<FEATURE>_ENABLED` for everyone, `<FEATURE>_FOUNDER_PREVIEW` for readers in `ADMIN_EMAILS`); on for others only after go-live (6.7) and the counsel items it names. Order: 8.2 → 11.1 → 11.2 → 11.4 (replaces D22).
- **Pre-invite gates (Story 6.4 AC6):** data license, securities counsel, PO box (D14), production models (F7), `ticker_digests` access lock (QA "L1"), Supabase leaked-password protection, Google Cloud decision before the trial ends 2026-12-30.

## Suggested cross-epic sequence
1. E1 (1.1, 1.2, 1.4), then the E2 compliance hotfix + 2.1 (invite tokens; unblocks E2E).
2. E3 with 3.6 before real analyst calls. E5.6 (STOP handling) early.
3. E2 remainder. E4 in the order 4.1 → 4.2 → 4.3 → 4.5 → 4.6 → 4.4 → 4.7, then 4.8 → 4.9, then 3.8 → 4.10 (all after the Architect's v0.4 CONTRACTS entries). *(v0.5)* The F8 Reply-To removal (PRD §7.1 C16, C17) is small and can go first; then 3.9 → 3.10 → 4.11 after the Architect reviews the v0.5 CONTRACTS changes.
4. E5 remainder, then E6. 6.5 (SMS) is not needed for the email-only beta.
5. E8–E11 only after go-live (6.7); E9 also needs counsel. *(v0.7, D22)* First after go-live: 11.1 → 11.2 → 8.2 → 11.4 (start 10DLC registration early); 11.5 when the beta grows; 11.6 after the license and counsel allow public display. *(v0.7.5, F30: replaced. E8–E11 may be built now, each behind an off-by-default switch, in the order 8.2 → 11.1 → 11.2 → 11.4; turned on for anyone but the founder only after go-live (6.7) and the counsel items each names.)*

## Architecture shards for dev agents
`docs/architecture/index.md`: coding standards, tech stack, source tree, test strategy, security.
