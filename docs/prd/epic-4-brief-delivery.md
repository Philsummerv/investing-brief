# Epic 4: Brief composition, compliance review & delivery

> Sharded by the PO ("Sarah") on 2026-09-16 from `docs/prd.md` v0.3. **`docs/prd.md` stays the source of truth:** edit it, then re-shard. The story text and acceptance criteria below are copied verbatim; only the "Sharding notes" block is PO-added context for the Scrum Master.
> Precedence: product-owner decisions (PRD §1.3) > adopted overrides O1–O6 (PRD §1.3.1) > `docs/CONTRACTS.md` > PRD > architecture > plan.

## Sharding notes (PO)
- **Covers:** FR18–FR28, NFR2, NFR8, NFR14, NFR16, NFR19.
- **Overrides in force:** **O1** (delay notice for unresolved flagged briefs), **O5** (holdings before the market overview), **O6** (deliverer every 15 min, all day), plus D13, D14, D16, D17.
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

### E4: Brief composition, compliance review & delivery
**Goal:** every user gets a reviewed, cited, correctly rendered brief by email at their chosen time, can unsubscribe safely, can read past briefs, and the founder can act on flagged briefs.

**Story 4.1: Composer agent (mode-aware)**
As a user, I want one brief about my holdings so that I can read everything in one place.
1. Builds per-user context from profile, holdings, digests, and the market digest. Output validates against CONTRACTS §brief.
2. `format_only`: materiality-only ordering, generic intro, empty `relevance_to_goals`, and no weights or goals in the prompt (a test asserts this). `goal_aware`: materiality × weight + goal framing.
3. Respects brief_length, tone, glossary, interests, and exclusions. Quiet holdings are listed, and at most one learning note is included.
4. Uses Batches with synchronous fallback before the deadline (NFR15). `sms_text` is ≤ 600 characters.

**Story 4.2: Reviewer agent, rewrite & flag**
As the founder, I want every brief checked against the advice policy so that nothing directive is ever sent.
1. Deterministic checks (banned-phrase patterns, source presence, allowed domains, sms length, goal content in `format_only`) run before the LLM review.
2. Fail → one rewrite → re-review. A second failure sets `review_status=flagged`, status stays non-ready, and notes are stored.
3. Known-bad fixture briefs fail and known-good ones pass (pytest).
4. A flag triggers an admin alert email containing user id, date, and notes (FR21).

**Story 4.3: Email & SMS rendering**
As a user, I want a clean, readable email so that I can scan it in 2 minutes.
1. Jinja templates produce HTML + text with the §3 layout (holdings before the market overview, O5), `DISCLAIMER_LONG`, postal address, unsubscribe link, Report-issue link, and signed `/r/` links (D16).
2. SMS render is body + brief URL + footer, passed through `to_gsm7`, with a test that the output is pure GSM-7 and ≤ 5 segments.
3. `--dry-run` sends nothing and writes one folder per user: `out/<user_id>/brief.html`, `brief.txt`, `sms.txt`, and `digests.json`.
4. Renders correctly in Gmail, Apple Mail, and Outlook (manual check against screenshots), in dark mode, with images off.

**Story 4.4: Email deliverer**
As a user, I want my brief at my chosen time so that it fits my morning.
1. Runs every 15 min and selects `ready` briefs whose user-local time is due today.
2. Sends via Resend with both List-Unsubscribe headers and a reply-to address for chat. Writes a `deliveries` row and sets the brief to `delivered`/`failed`.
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
1. `/briefs` lists dates, and `/briefs/[date]` renders structured items in the O5 order with source links and the disclaimer. Flagged dates show "delayed for a quality check" until released, discarded, or past noon, then "unavailable"; undelivered dates show "unavailable".
2. Access is owner-only via RLS. Page views are recorded for engagement (D16).
3. The email events webhook (signature verified) records bounces and complaints, suppresses the address, and alerts the founder (FR26).
4. *(Moved from 6.6 by the PO so emails from 4.3/4.4 never link to unbuilt routes.)* `GET /r/{token}` verifies the signed link (CONTRACTS §engagement), logs a `link_clicks` row, and redirects only to the URL inside a valid signature (no open redirect; bad signature → 404).
5. *(Moved from 6.6.)* The "Report an issue" form at `/briefs/[date]/report` stores an `issue_reports` row and alerts the founder (D17).

**Story 4.7: Admin console: flagged queue, invites, runs & spend**
As the founder, I want one admin page so that I can operate the beta in minutes a day.
1. Restricted server-side to `ADMIN_EMAILS`. Everyone else gets a 404.
2. The flagged queue shows the brief, review notes, and sources. **Release** marks it ready (sent at the next deliverer tick if before 12:00 user-local), **Discard** marks it skipped, and both are audit-logged. The item shows whether the delay notice was already sent (O1).
3. Invites: create a single-use link token (optional email binding, expiry) through `create_invite` after the server checks `ADMIN_EMAILS`, the cap, and D3 (email must be in `ADMIN_EMAILS` while `DATA_LICENSE_CONFIRMED=false`). The link is shown once. Revoke, and show cap usage (O2).
4. Shows today's stage status, deadline misses, spend vs. budget, and issue reports.
