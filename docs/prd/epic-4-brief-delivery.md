# Epic 4: Brief composition, compliance review & delivery

> Re-sharded by the PO ("Sarah") on 2026-10-05 from `docs/prd.md` v0.7.4 (first sharded 2026-09-16 from v0.3). **`docs/prd.md` stays the source of truth:** edit it, then re-shard. The story text and acceptance criteria below are copied verbatim; only the "Sharding notes" block is PO-added context for the Scrum Master.
> Precedence: product-owner and founder decisions (PRD §1.3, §1.3.2 F1–F29) > adopted overrides O1–O6 (PRD §1.3.1, O1 amended by F1, O4 superseded by F8) > `docs/CONTRACTS.md` > PRD > architecture > plan.

## Sharding notes (PO)
- **Covers:** FR18–FR28, FR39–FR41, NFR2, NFR5, NFR8, NFR14, NFR16, NFR19, NFR26.
- **Overrides in force:** **O1** (delay notice for unresolved flagged briefs), **O5** (holdings before the market overview), **O6** (deliverer every 15 min, all day), plus D13, D14, D16, D17.
- **v0.7.1 (2026-10-04, F26, web-first):** wording only, no story text changed. The website is the product and the email is an optional notification: FR45's link reads "Read your full brief online" and the footer adds "Your briefs live on the website" (see PRD §3, FR45, front-end-spec §1.2.1).
- **Depends on:** E3 (digests) and E2 (profiles, holdings, preferences).
  - Keys and setup: `RESEND_API_KEY`, a verified sending domain (SPF/DKIM/DMARC), `EMAIL_PHYSICAL_ADDRESS` (virtual mailbox, D14), `UNSUBSCRIBE_SIGNING_SECRET`, `LINK_SIGNING_SECRET`.
- **Suggested order:** 4.1 → 4.2 → 4.3 → 4.5 → 4.6 → **4.4 last among the email stories** → 4.7.
  - Every email links to unsubscribe (4.5) and to `/r/` links and the report form (moved into 4.6 by the PO). Turn sends on only once those routes exist.
  - Before 4.7 ships, flagged briefs are simply not sent; the delay notice still goes out.
- **Delay-notice storage (resolved):** migration `20260916020000_delay_notice.sql` adds the `delay_notices` table and `briefs.delay_notice_sent_at`.
  - Story 4.4 AC5 must claim before it sends: insert a `queued` row with `on conflict do nothing`, and skip if no row comes back. Then send, then mark the row `sent` or `failed`.
  - Notices are never written to `deliveries`.
  - P1 default: `reason='flagged'` only.
  - See CONTRACTS §brief-release and `docs/architecture.md` §16 row 17.
- **Load for dev:**
  - `docs/front-end-spec.md` §3.4, §3.6, §3.8, §4.5, §4.9, §4.10 (including 4.10.1), §11.4, and §12 gaps G1, G12, G13, G16, G17, G18, G32, G35.
  - CONTRACTS §brief, advice policy, cross-service conventions (unsubscribe), §brief-release, §engagement, §email-events.
  - `docs/architecture.md` §4, §5.4, §5.5, §8.6, §8.7, §9, and §16 rows 7, 10, 17.
- **Open founder item:** A2 (keep Message Batches with the deadline fallback, or go sync-only; affects Story 4.1 AC4 and NFR19).
- **v0.4 (2026-09-29): three new stories.**
  - **4.8 Compliance corpus & eval set** and **4.9 Compliance adjudicator** (F1, FR39, NFR26). Order: 4.2 → 4.8 → 4.9. O1 is amended: a brief is flagged only after the adjudicator does not return "clear" with a citation. Deterministic failures skip the adjudicator. 4.9 also owns the reviewer's `borderline` flag and the verdict display in `/admin` and the flag alert, so 4.2 and 4.7 are not reopened.
  - **4.10 Sunday week-ahead brief** (F2, FR40–FR41). After 3.8, 4.4, and 4.9. It owns the Settings switch (**default on, founder to confirm**), the dashboard's Sunday next-delivery, and the archive "Week ahead" label, so 2.5, 2.7, and 4.6 are not reopened.
  - **Waits on the Architect:** CONTRACTS entries for the adjudicator verdict, the `borderline` flag, and the week-ahead brief; schema for the corpus store, verdict log, and brief kind (PRD §4.4, §8.3). The corpus stays "draft pending counsel review" until Story 6.4.
  - **Models (F7):** `MODEL_COMPLIANCE_ADJUDICATOR` follows the founder-testing default `claude-sonnet-5` until the pre-invite model gate (6.7 AC5).
  - **Models (F7, amended 2026-10-04):** the composer and the reviewer's rewrite (`MODEL_COMPOSER`) default to `claude-haiku-4-5`; the reviewer verdict (`MODEL_REVIEWER`) stays on `claude-sonnet-5`.
- **v0.5 (2026-09-30), F8 one-way email and F9 four sections:**
  - **Story 4.11 (new):** composer builds per-holding four sections and `email_teaser`; the commentary gate (`COMMENTARY_SECTION_ENABLED`, default false; founder-only while false, hidden for others, D20); the web brief page `/briefs/[date]` becomes the full brief; the email becomes a teaser. After 3.10, 4.1, 4.3, and 4.6.
  - **Amended:** 4.1 AC5, 4.2 AC5 (importance, macro-link, commentary checks), 4.3 AC1 (teaser, no reply wording), 4.4 AC2 (**no-reply `EMAIL_FROM`, no Reply-To**), 4.6 AC1 (note), 4.10 AC5 (week-ahead email is a teaser too).
  - **Do first (small):** remove the Reply-To and "Reply to this email" lines from the current code (PRD §7.1 C17; tasks in 4.3 and 4.4). The email opt-out is the unsubscribe link plus one-click headers (4.5); there is no inbound email.
  - **Load for dev:** CONTRACTS §brief, §four-sections, §brief-email (v0.5).
- **v0.6 (2026-10-02):** F11 replaces D20: while `COMMENTARY_SECTION_ENABLED=false`, no one (admins included) gets commentary, and the page shows "This part of the brief is coming soon." (4.11 AC2). F12 wording in 4.11 AC3. F15/F16: until Story 4.6 ships, email links go straight to the site (`LINK_TRACKING_ENABLED=false`) and emails have no "Report an issue" link (4.3 AC1, 4.10 AC3, 4.11 AC4); new **4.6 AC6** turns both on when 4.6 lands.

### E4: Brief composition, compliance review & delivery
**Goal:** every user gets a reviewed, cited brief at their chosen time, as a one-way teaser email that links to the full four-section brief on the web (F8, F9; Story 4.11), can unsubscribe safely, can read past briefs, and the founder can act on flagged briefs. Questionable briefs get an isolated compliance second opinion before the founder sees them (4.8–4.9), and users get a Sunday week-ahead brief (4.10).

**Story 4.1: Composer agent (mode-aware)**
As a user, I want one brief about my holdings so that I can read everything in one place.
1. Builds per-user context from profile, holdings, digests, and the market digest. Output validates against CONTRACTS §brief.
2. `format_only`: materiality-only ordering, generic intro, empty `relevance_to_goals`, and no weights or goals in the prompt (a test asserts this). `goal_aware`: materiality × weight + goal framing.
3. Respects brief_length, tone, glossary, interests, and exclusions. Quiet holdings are listed, and at most one learning note is included.
4. Uses Batches with synchronous fallback before the deadline (NFR15). `sms_text` is ≤ 600 characters.
5. *(v0.5, F8/F9)* The brief follows the extended CONTRACTS §brief: per-holding four sections with importance ratings, holding order by highest visible importance (FR18), commentary only for allowed users (FR44), and an `email_teaser` (FR19). Built in Story 4.11.

**Story 4.2: Reviewer agent, rewrite & flag**
As the founder, I want every brief checked against the advice policy so that nothing directive is ever sent.
1. Deterministic checks (banned-phrase patterns, source presence, allowed domains, sms length, goal content in `format_only`) run before the LLM review.
2. Fail → one rewrite → re-review. A second failure sets `review_status=flagged`, status stays non-ready, and notes are stored.
3. Known-bad fixture briefs fail and known-good ones pass (pytest).
4. A flag triggers an admin alert email containing user id, date, and notes (FR21).
5. *(v0.5, F9)* The FR20 four-section checks run: importance is an integer 1–5, macro items have a stated link, commentary items name a source and URL, and no commentary reaches a user who isn't allowed to see it (deterministic); the LLM review flags ratings framed as price impact or advice, macro items that predict a stock effect, and commentary restated as our view. Known-bad fixtures for each case fail.

**Story 4.3: Email & SMS rendering**
As a user, I want a clean, readable email so that I can scan it in 2 minutes.
1. Jinja templates produce HTML + text with the §3 layout (holdings before the market overview, O5), `DISCLAIMER_LONG`, postal address, unsubscribe link, Report-issue link, and signed `/r/` links (D16). *(v0.5, F8)* The email is the FR45 teaser (§3 "Email brief layout"): no full item text and no "reply to this email" wording; the footer says the mailbox isn't monitored. *(v0.6, F15/F16)* Until Story 4.6 ships, links go straight to the site (signed `/r/` links only when `LINK_TRACKING_ENABLED=true` and `LINK_SIGNING_SECRET` is set), and there is no Report-issue link.
2. SMS render is body + brief URL + footer, passed through `to_gsm7`, with a test that the output is pure GSM-7 and ≤ 5 segments.
3. `--dry-run` sends nothing and writes one folder per user: `out/<user_id>/brief.html`, `brief.txt`, `sms.txt`, and `digests.json`.
4. Renders correctly in Gmail, Apple Mail, and Outlook (manual check against screenshots), in dark mode, with images off.

**Story 4.4: Email deliverer**
As a user, I want my brief at my chosen time so that it fits my morning.
1. Runs every 15 min and selects `ready` briefs whose user-local time is due today.
2. Sends via Resend from the no-reply `EMAIL_FROM` address with **no Reply-To header** (F8; was "a reply-to address for chat"), with both List-Unsubscribe headers. Writes a `deliveries` row and sets the brief to `delivered`/`failed`.
3. Idempotent: a concurrent or rerun job never double-sends (unique brief+channel send guard).
4. Skip rules per FR24. SPF, DKIM, and DMARC are verified on the sending domain.
5. Delay notice (O1): when a user's brief is `flagged` with no release decision at their delivery time, send the content-free "Today's brief is delayed for a quality check" notice exactly once (same skip rules and unsubscribe footer). It is not recorded as a brief delivery, so a later Release still sends the brief (subject marked "(delayed)"). Tests cover: notice once, release after notice sends the brief, discard after notice sends nothing.

**Story 4.5: Unsubscribe flow (GET confirm / POST act / one-click)**
As a user, I want unsubscribing to work reliably, and not be triggered by link scanners.
1. `GET /unsubscribe?token=` renders a confirm page and changes nothing (a test asserts no DB write).
2. `POST /api/unsubscribe` accepts a form or query token and the RFC 8058 body, uses constant-time HMAC verification, sets the flag, and inserts a consent row.
3. Invalid tokens return a neutral error page. Resubscribe is available in Settings.

**Story 4.6: Brief archive & email events webhook**
As a user, I want to reread past briefs so that I can look things up later.
1. `/briefs` lists dates, and `/briefs/[date]` renders structured items in the O5 order with source links and the disclaimer. *(v0.5: the four-section layout of this page is built in Story 4.11.)* Flagged dates show "delayed for a quality check" until released, discarded, or past noon, then "unavailable"; undelivered dates show "unavailable".
2. Access is owner-only via RLS. Page views are recorded for engagement (D16).
3. The email events webhook (signature verified) records bounces and complaints, suppresses the address, and alerts the founder (FR26).
4. *(Moved from 6.6 by the PO so emails from 4.3/4.4 never link to unbuilt routes.)* `GET /r/{token}` verifies the signed link (CONTRACTS §engagement), logs a `link_clicks` row, and redirects only to the URL inside a valid signature (no open redirect; bad signature → 404).
5. *(Moved from 6.6.)* The "Report an issue" form at `/briefs/[date]/report` stores an `issue_reports` row and alerts the founder (D17).
6. *(v0.6, F15/F16)* When AC4 and AC5 ship, brief emails switch to tracked `/r/` links (`LINK_TRACKING_ENABLED=true` with `LINK_SIGNING_SECRET` set) and the "Report an issue" link is added back to the email footer (FR22, FR45). Until then, emails link straight to the site and carry no report link.

**Story 4.7: Admin console: flagged queue, invites, runs & spend**
As the founder, I want one admin page so that I can operate the beta in minutes a day.
1. Restricted server-side to `ADMIN_EMAILS`. Everyone else gets a 404.
2. The flagged queue shows the brief, review notes, and sources. **Release** marks it ready (sent at the next deliverer tick if before 12:00 user-local), **Discard** marks it skipped, and both are audit-logged. The item shows whether the delay notice was already sent (O1).
3. Invites: create a single-use link token (optional email binding, expiry) through `create_invite` after the server checks `ADMIN_EMAILS`, the cap, and D3 (email must be in `ADMIN_EMAILS` while `DATA_LICENSE_CONFIRMED=false`). The link is shown once. Revoke, and show cap usage (O2).
4. Shows today's stage status, deadline misses, spend vs. budget, and issue reports.

**Story 4.8: Compliance corpus & adjudicator eval set** *(added in v0.4, F1; do after 4.2)*
As the founder, I want a curated, versioned library of what counts as investment advice, and a test set of borderline briefs, so that the second-opinion checker is grounded in real sources and can be tested.
1. A versioned corpus in the repo (markdown, one file per document, with source URL, date, and a short summary) covers: SEC material on the publisher exclusion and *Lowe v. SEC*, Advisers Act §202(a)(11), SEC and FINRA statements on AI-generated investment content, FINRA communications rules (as reference), and our advice policy with labeled good and bad example briefs. `corpus_version` is bumped on any change and recorded on every chunk.
2. Ingestion loads it into a compliance store that is separate from the chat KB (Story 5.3) and readable by the service role only. Retrieval works with full-text search alone (embeddings optional).
3. A labeled eval set of at least 30 borderline briefs (daily and week-ahead), each marked `clear`, `advice_like`, or `gray` with the reason, lives next to the corpus. Examples: "shares could rebound", "investors may want to consider trimming", "analysts see upside to $X", as well as neutral facts that only sound risky.
4. The corpus is marked "draft pending counsel review" until the Story 6.4 sign-off. It is plainly described as retrieval material, not training data.

**Story 4.9: Compliance adjudicator agent** *(added in v0.4, F1; after 4.8)*
As the founder, I want an isolated second-opinion agent to review questionable briefs before I do, so that false alarms don't pile up and real advice never goes out.
1. The reviewer's verdict gains a `borderline` flag on passes (FR20). The adjudicator runs exactly when FR39 says: a final LLM-judged fail with no deterministic-check failure, or a borderline pass. A clean pass skips it, and a deterministic failure is flagged directly (tests cover each path).
2. Isolated prompt and model (`MODEL_COMPLIANCE_ADJUDICATOR`). The only registered tool is compliance-corpus retrieval, with no web access, and a test asserts the tool list. The input is the brief text plus the questioned passages only (no profile, holdings, or reviewer reasoning).
3. Structured output `{verdict: clear|advice_like|gray, citations[], reason}` validates against a new CONTRACTS entry. **Only `clear` with ≥ 1 citation to an existing corpus chunk sets the brief `ready`.** `gray`, `advice_like`, a missing or invalid citation, invalid output, a refusal, an error, or a timeout leaves it `flagged`, and O1 then applies unchanged (alert, delay notice, Release/Discard).
4. Every run is logged for recordkeeping (NFR5): brief id, verdict, citations, reason, model, `corpus_version`, tokens, and cost. Its cost counts against the daily budget (FR17) but it is never skipped for budget, and it finishes inside the review deadline (NFR15) or the brief stays flagged.
5. The NFR26 eval runs in CI on the Story 4.8 set: 0 `advice_like` or `gray` cases may come back `clear`. It gates changes to the adjudicator prompt, corpus, eval set, or model config. `/admin` (4.7) and the flag alert (4.2) show the verdict and citations.

**Story 4.10: Sunday week-ahead brief** *(added in v0.4, F2; after 3.8, 4.4, and 4.9)*
As a user, I want a short Sunday email listing this week's important dates for my holdings and the market, so that I can plan my week.
1. The composer builds one week-ahead brief per user with ≥ 1 holding and the switch on (FR40), from Story 3.8 data and the §3 week-ahead layout. It uses the same mode rules as daily briefs (`format_only`: no goals or weights). It lists what is scheduled only, with no forecasts, and at most one learning note.
2. The brief goes through the reviewer, the adjudicator (4.9), and the O1 delay-notice path, with noon user-local on Sunday as the release cutoff.
3. Rendering reuses the daily templates' footer (disclaimer, postal address, unsubscribe, Report an issue, `/r/` links; *v0.6, F15/F16:* direct links and no Report-issue link until Story 4.6). The subject says "Week ahead". The deliverer sends it at the user's usual time with the normal skip rules and never double-sends.
4. Settings has a "Sunday week-ahead email" switch (FR41; **default on**, founder to confirm). The dashboard's next delivery shows Sunday when it is on, and the archive lists it labeled "Week ahead".
5. *(v0.5, F8)* The week-ahead email is a no-reply teaser (at most three key dates and a link to the full week-ahead page, FR41, FR45). `--dry-run` writes `out/<user_id>/week_ahead.html` and `.txt`. The cost per Sunday is logged and shown in the ops summary (NFR22). The founder loop (3.7 AC4) is repeated once on a Sunday date.

**Story 4.11: Four-section brief page, teaser email, and commentary gate** *(added in v0.5, F8/F9; after 3.10, 4.1, 4.3, and 4.6)*
As a user, I want a short email that points me to a full brief where every holding is laid out the same way, so that I can skim the email and read the detail on the web.
1. **Composer:** builds the extended CONTRACTS §brief from the four-section digests: per holding, the four sections in the fixed FR42 order, items sorted by importance (highest first, then newest), holding order by highest visible importance (FR18), and `email_teaser` (FR19). It may shorten or re-word items for length and tone, but never changes an item's section, rating, attribution, or sources (a test asserts this against the digest).
2. **Commentary gate (FR44):** `COMMENTARY_SECTION_ENABLED` defaults to `false`. *(v0.6, F11, replacing D20)* While false, no brief carries commentary items, for any user (admins included), and the page shows the section with "This part of the brief is coming soon.". Tests cover the flag off (the founder and another user both see "coming soon") and on (everyone sees the items). The flag's flip procedure is gated on the Story 6.4 sign-off. *(v0.5 text, kept for history: ~~while false, only users in `ADMIN_EMAILS` get commentary items; for everyone else the page hides the section.~~)*
3. **Web brief page (`/briefs/[date]`, FR27):** shows each holding's four sections with "Nothing new" for empty ones, "Importance n/5" labels in one neutral style for every value (no green/red, arrows, or icons), the Company section's "Key figures" line with its as-of date and source, each macro item's stated link, and each commentary item's source name. Quiet holdings are listed compactly. Degraded digests render per CONTRACTS §degraded-digests ("Unable to determine accurate importance rating", D21, F12). WCAG 2.2 AA (NFR23): the sections are headings in order, and the label is readable text, not colour alone.
4. **Teaser email (FR45):** the daily email follows the §3 teaser layout from the brief's `email_teaser` and the holdings list derived by code, with a signed "Read your full brief" link and an "Ask a question in chat" link (*v0.6, F15:* direct links until Story 4.6). It is sent from the no-reply address with no Reply-To (Story 4.4). `--dry-run` writes the teaser as `out/<user_id>/brief.html` and `brief.txt`, plus the full brief content in `digests.json`.
5. The reviewer (Story 4.2 AC5) reviews the teaser and the full four-section content together before the brief becomes `ready`.
