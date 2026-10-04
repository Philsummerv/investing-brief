# Epic 2: Accounts, holdings & onboarding

> Re-sharded by the PO ("Sarah") on 2026-10-04 from `docs/prd.md` v0.7.2 (first sharded 2026-09-16 from v0.3). **`docs/prd.md` stays the source of truth:** edit it, then re-shard. The story text and acceptance criteria below are copied verbatim; only the "Sharding notes" block is PO-added context for the Scrum Master.
> Precedence: product-owner and founder decisions (PRD §1.3, §1.3.2 F1–F26) > adopted overrides O1–O6 (PRD §1.3.1, O1 amended by F1, O4 superseded by F8) > `docs/CONTRACTS.md` > PRD > architecture > plan.

## Sharding notes (PO)
- **Covers:** FR1–FR10, NFR1, NFR3, NFR6, NFR12, NFR23, NFR24.
- **Overrides in force:** **O2** (invite link tokens), **O3** (no shares or weight in `format_only`), **O6** (delivery times), plus D6, D9, D10, D15.
- **Depends on:** E1 (migrations applied, including the `auth.users` invite trigger). The first invite comes from SQL (`docs/architecture.md` §11.6; founder confirmation A1 pending).
  - **Story 2.1 must land before any E2E signup test can pass**, because the trigger rejects signups without a token.
- **Suggested order:** 2.1 → 2.2 → 2.3 → 2.4 → 2.7 → 2.5 → 2.6 → 2.8.
  - Story 2.8 (added by the SM, approved by the team lead) is the accessibility and design-system pass over the finished screens. It can be split into 2.8a (forms/combobox) and 2.8b (chrome/tokens/chat). AC6's remaining-count needs a CONTRACTS change first (optional `remaining` in the web chat response) or the PM drops it. Full tasks: `docs/stories/2.8.story.md`. Make the compliance hotfix from `docs/front-end-spec.md` §13.2 (G1–G5, G9, G11, G12, G33) the first story of this epic, or run it alongside 2.1.
- **Load for dev:**
  - `docs/front-end-spec.md` §2, §3.1–3.3, §3.7, §3.9, §4.1–4.4, §4.7, §4.11, §5, §7, §11.2, §11.6, and §12 gaps G2–G10, G14, G15, G19–G24, G26–G29, G33, G34.
  - CONTRACTS §questionnaire, §personalization-mode, §beta-access, §deletion.
  - `docs/architecture.md` §5.1 and §16 rows 6, 8, 9, 16.
- **Open founder or counsel items:** A1 (first invite via SQL); A4/A5 (retention on deletion; Story 2.5 AC3 uses the defaults).
- **v0.4 (2026-09-29):** D6 is changed by F2. The "Sunday week-ahead email" switch in Settings (FR7, FR41) and the dashboard's Sunday next-delivery are built in **Story 4.10**, not by reopening 2.5 or 2.7. D9, D10, D15 were accepted by the founder (F4).
- **v0.6 (2026-10-02):** **new Story 2.9** (visual redesign, F20: dark-first, Geist and Geist Mono, one accent, green/red only for factual price moves, neutral importance pills, colour-coded section rules). It supersedes Story 2.8 AC4 (font part) and AC5 (PRD §7.1 C19); the rest of 2.8 stands. Being built now; the SM writes `docs/stories/2.9.story.md`. Story 2.6 gains AC5 (F14: "Investing Brief" is a working description, not the brand).

### E2: Accounts, holdings & onboarding
**Goal:** an invited user can create an account, accept terms, enter holdings, and set format preferences in ≤ 5 minutes, and can manage or delete everything later.

**Story 2.1: Invite-gated signup, login & clickwrap consent**
As an invited beta user, I want to create an account and accept the terms so that I can start onboarding.
1. Signup reads `?invite=<token>`, pre-checks it server-side with friendly errors (`not_found`, `expired`, `revoked`, `used`, `email_mismatch`, beta full), and passes it as `invite_token` in `signUp` metadata. It fails without a valid token (the DB trigger is the backstop) and blocks when accounts ≥ `BETA_MAX_USERS` (FR2, O2). The E2E test creates an invite first.
2. Email verification is required. Login, logout, and password reset work.
3. Terms and Disclaimer checkboxes are required, and two `consents` rows are written with the exact text, version, IP, and UA (FR3).
4. After verification, the user is routed to onboarding until `onboarding_done`.

**Story 2.2: Holdings editor with autocomplete**
As a user, I want to add my holdings by ticker so that my brief covers what I own.
1. Autocomplete searches symbol and name over active securities (≤ 300 ms p95 on seed data).
2. Users can add, edit, or remove a holding with an account type. Optional shares or weight % (0–100) render only in `goal_aware`; in `format_only` they are neither rendered nor accepted by the server action (O3, a test asserts this).
3. Duplicates of (symbol, account_type) are prevented with a clear message.
4. The page notes that coverage starts the next trading day (D10).

**Story 2.3: CSV import from brokers**
As a user with many positions, I want to import a broker CSV so that I don't type 30 tickers.
1. Parses Fidelity, Schwab, Robinhood, and generic formats, with parser unit tests on sample files.
2. The preview shows matched, unknown, and duplicate rows. Unknown symbols can be skipped.
3. Import is a single transaction and merges on (symbol, account_type).
4. The raw file is not stored, and no account numbers are persisted. In `format_only`, share quantities are not shown in the preview and not stored (O3).

**Story 2.4: Mode-aware preferences questionnaire**
As a user, I want to set my experience and brief format so that the brief suits me.
1. In `format_only`, only format fields render. There are no goal, horizon, or risk questions (FR6).
2. In `goal_aware`, the extra fields render and `risk_score` is computed client-side.
3. Output validates against CONTRACTS §questionnaire with `version: 1`, is stored in `profiles.questionnaire`, and sets `onboarding_done`.
4. Delivery time options are 07:00–21:00 local in quarter hours for email, and 08:00–20:45 when the channel includes SMS (D8, O6; TCPA margin), validated server-side as well. The timezone defaults from the browser if it is a US zone.

**Story 2.5: Settings & account deletion**
As a user, I want to change delivery and preferences, or delete my account, so that I stay in control.
1. Users can edit channel (SMS "coming soon" when disabled, FR8), time, timezone, and questionnaire.
2. An email subscription toggle resubscribes (with an `email_resubscribe` consent row) or links to the unsubscribe flow.
3. "Delete account" requires typing a confirmation and performs D15. The user is signed out.

**Story 2.6: Legal pages & footer**
As a user or regulator, I want clear terms, privacy, disclaimer, and SMS terms so that the service's nature is unambiguous.
1. `/legal/terms`, `/legal/privacy`, `/legal/disclaimer`, and `/legal/sms` are published with version dates, and the disclaimer text matches CONTRACTS.
2. The SMS terms include the program description, frequency, "Msg & data rates may apply", STOP/HELP, and sample messages.
3. The footer on all pages links to the legal pages, and there are no "advisor" or performance claims (NFR1).
4. Pages are marked "draft pending counsel review" until the Launch Checklist item is signed.
5. *(v0.6, F14)* The pages don't present "Investing Brief" as the brand name; the product name is written so it is easy to replace once the brand is chosen.

**Story 2.7: Dashboard**
As a user, I want a home page showing my status so that I know what to expect tomorrow.
1. It shows holdings count, the next delivery (local time, skipping weekends and holidays), and the latest brief link or unavailable state.
2. The empty state before the first brief says "Your first brief arrives on the next trading day at HH:MM."
3. It links to holdings, settings, archive, and chat.

**Story 2.8: Accessibility & design-system pass** *(added by the SM, approved by the team lead 2026-09-16; full tasks in `docs/stories/2.8.story.md`)*
As a keyboard or screen-reader user on a phone, I want every web page to meet WCAG 2.2 AA and the calm design system so that I can onboard, read briefs, and chat without barriers (NFR23, NFR24).
1. axe (`@axe-core/playwright`) runs on every route visited by the E2E suite with zero serious or critical findings, and the CI e2e job fails otherwise (front-end-spec §7 "Testing").
2. Forms show an error summary that receives focus and lists every error with links to fields, plus inline messages with `aria-invalid` and `aria-describedby`. Questionnaire Next and Back move focus to the step heading (G22).
3. The ticker combobox follows APG 1.2 exactly as in spec §7 (roles, keys, separate `role=status` region, no non-option children in the listbox, no lost selection on blur, lookup-error state) (G19).
4. Site chrome has a skip link, `aria-current="page"`, a labelled "Menu" disclosure below 640px, a Holdings nav item, and an Admin item only for admins. Global CSS honors `prefers-reduced-motion`, uses the system font stack (no Geist), and placeholders have at least 4.5:1 contrast (G26, G28). *(v0.6: the font part is superseded by Story 2.9, F20, which uses Geist and Geist Mono; the rest stands.)*
5. The primary color uses the `accent` token (`#2F5D8A`), replacing `emerald-800` everywhere, and the tokens in spec §5.1 are defined as CSS variables. No green is left in the palette (G31). *(v0.6: superseded by Story 2.9, F20, which sets its own accent and tokens and allows green and red for factual price moves only.)*
6. Web chat uses `role="log"` for messages, a separate `role="status"` for pending ("Working on an answer…", then "Still working. Answers can take up to a minute." after 15 s), and `role="alert"` for errors. It shows the remaining count when 5 or fewer are left, keeps a draft in `sessionStorage` on 401, doesn't auto-scroll when the user has scrolled up, and doesn't smooth-scroll under reduced motion (G25, spec §3.5/§11.5).
7. Onboarding shows a 3-step outer stepper (Account ✓ · Holdings · Preferences) with inner "Step n of 3". `account_types` in the questionnaire is pre-filled from holdings (G23, G24).
8. The holdings editor uses a disclosure ("Import from a broker file") instead of `role="tab"` buttons, remove offers Undo, and every icon button's hit area is at least 24×24 px (G20 a11y parts).
9. Settings has in-page section navigation, and the sticky save bar never hides focused fields (`scroll-padding`) (G27).

**Story 2.9: Visual redesign: "modern finance app" look** *(added in v0.6, F20; after 2.8 where they overlap; being built now; full tasks in `docs/stories/2.9.story.md` when the SM writes it)*
As a user, I want the site to look like a modern finance app so that briefs are quick to scan and feel trustworthy.
1. The web app is dark-first, with a light theme as well (how it is chosen, by system setting or a switch, is for UX to specify). Colours are defined as design tokens (CSS variables) in one place, and every page uses them.
2. Type uses Geist for text and Geist Mono for numbers (prices, figures, importance labels, times), loaded without layout shift.
3. One accent colour is used for links, buttons, and focus. **Green and red are used only for factual price moves**, always next to the +/− number, never for importance, news, or any other meaning (§3, NFR1).
4. Importance labels ("Importance n/5" and "Unable to determine accurate importance rating") use **one neutral pill style for every value** (FR43, F12).
5. On the brief page, holdings are clearly separated from each other, and each of the four sections (FR42) is marked by a colour-coded rule (divider line) in a fixed colour per category, never a good/bad colour.
6. WCAG 2.2 AA still holds in both themes (NFR23): text and control contrast, visible focus, reduced motion, and the axe check from Story 2.8 AC1 with zero serious or critical findings. Mobile-first at 375px (NFR24).
7. No copy changes that present "Investing Brief" as a brand name (F14), and no directive or "advisor" wording (NFR1). `docs/front-end-spec.md` is updated by UX to match.
