# Investing Brief: Product Requirements Document (PRD)

> BMAD PM output. Author: PM ("John"). Date: 2026-09-29. Status: v0.4, founder review applied (founder decisions F1–F7 of 2026-09-29, §1.3.2); re-sharded by the PO ("Sarah").
> Inputs: `docs/brief.md` (Analyst), the approved plan (`~/.claude/plans/i-would-like-to-inherited-patterson.md`), `docs/CONTRACTS.md`, the product owner's decisions made after the brief, and the founder's PRD review notes of 2026-09-29.
> **Precedence when documents disagree:** product-owner decisions (§1.3, §1.3.2) > adopted overrides (§1.3.1) > `docs/CONTRACTS.md` > this PRD > the plan. Section 7.1 lists every known conflict.
> Items tagged **PM decision (default)** are my calls on open questions. §1.4 collects them in one table. The founder reviewed them on 2026-09-29 (§1.3.2, F4).
> **New reader? Start with §1.0**, a plain-English summary.
> **Sharded copy for the Scrum Master:** `docs/prd/` (one file per epic). This file stays the source; re-shard after edits. PO validation: `docs/po-validation.md`.

---

## 1. Goals and Background Context

### 1.0 Plain-English summary for the founder
*This section explains the PRD in everyday words. The formal sections below are the rules the team builds from. If this summary and a formal section ever disagree, the formal section wins; tell the PM so the summary can be fixed.*

**What the product does in the MVP**
- Every trading day, each user gets one email about the stocks and funds they own. It says what happened overnight, links to the sources, and explains things simply.
- Every Sunday, users also get a short "week ahead" email. It lists the dates that matter this week: earnings, dividends, economic reports and Fed meetings. Users can turn it off.
- Users can reply to the email, or use a chat page, to ask questions. The chat teaches. It never tells anyone what to buy or sell.
- The beta is free and invite-only, for up to 25 people. Email comes first. Text messages are built but switched off.
- Before anything is sent, an automatic checker reads each brief for advice-like wording. If it looks risky, a second, separate checker looks again, using a small library of legal documents about what counts as advice. If either checker is unsure, the brief is held for you.

**What is left out on purpose, and why**
- **Advice of any kind.** No "buy", "sell", price targets or predictions. Giving advice could make us an unregistered investment adviser, which is illegal without registration.
- **Using people's goals or risk level.** The questionnaire only changes the format (length, tone). Tailoring to goals is built but off until a securities lawyer says yes.
- **Other users besides you.** Nobody else can be invited until we buy a proper market-data license and a lawyer reviews the product.
- **Traders, options, futures, forex and crypto.** Each raises its own legal and data questions. They are on the later list (E7).
- **Text messages.** Sending texts needs a carrier registration (10DLC) that may need a company. The code is ready; the switch stays off.
- **Real-time alerts, A/B tests of email wording, a sector section, a broad web crawler.** Later list (E7). Reasons are noted next to each.

**The PM's default choices (D1–D18), in one sentence each.** You accepted these on 2026-09-29, except D1 and D6, which you changed.
- **D1:** If the checker flags a brief, we don't send it; see O1 for what the user gets instead.
- **D2:** Signup needs a one-time invite link, and the beta stops at 25 users.
- **D3:** Until we buy a data license, invites can only go to your own admin email addresses.
- **D4:** We spend at most $10 a day on AI; you get a warning at $8, and at $10 the lower-priority stocks get a simpler write-up (see D5).
- **D5:** When money runs short, stocks with real news and more owners get the full write-up first. This never changes the order of anyone's brief.
- **D6:** *(Changed by you.)* There is now a Sunday "week ahead" email. There is still no brief on Saturdays or market holidays.
- **D7:** The research runs from 4:30 to 6:50 in the morning, Eastern time, so briefs are ready before anyone's delivery time.
- **D8:** Users pick when the email arrives, from 7:00 in the morning to 9:00 at night, in 15-minute steps.
- **D9:** Mutual funds are allowed as holdings, but they get only a short price line, because they rarely have daily news.
- **D10:** A holding added after 4:30 in the morning Eastern is covered from the next trading day.
- **D11:** Each user can send 30 chat messages a day (10 by text), and you read a sample of chats each week.
- **D12:** Replying "unsubscribe me" to an email stops the emails. (O4 narrows which replies count.)
- **D13:** A text-message brief carries a short "not advice" footer, so it stays within 5 text segments.
- **D14:** You need a PO box or virtual mailbox before emailing anyone else, because the law requires a postal address in every email. Don't use your home address.
- **D15:** Users can delete their account themselves. We keep only proof of their opt-outs and cost totals without their name. Ask a lawyer to confirm.
- **D16:** We count clicks through our own links and archive page views. We don't use hidden tracking pixels.
- **D17:** Every brief has a "Report an issue" link, and reports are emailed to you.
- **D18:** Only email addresses on a fixed list can open the admin page.

**The team-lead overrides (O1–O6), in one sentence each**
- **O1:** A flagged brief is held; the user gets "Today's brief is delayed for a quality check", and you can release or discard it until noon. Since 2026-09-29, a second checker looks first (F1).
- **O2:** Invite links work once, and can be tied to one email address.
- **O3:** In the default mode we don't ask how many shares people own.
- **O4:** Clicking "unsubscribe" is the main way to stop emails. A reply that clearly says "unsubscribe me" also works, because ignoring one would break the anti-spam law (CAN-SPAM). Unclear replies go to chat.
- **O5:** The email shows the user's own holdings first, then the overall market.
- **O6:** Emails go out between 7:00 in the morning and 9:00 at night local time; texts between 8:00 in the morning and 8:45 at night.

**Your decisions of 2026-09-29 (F1–F7, §1.3.2), in one sentence each**
- **F1:** A separate "compliance adjudicator" gives risky briefs a second look before you do. Only a clear "not advice" answer, with sources, lets a brief go out.
- **F2:** The Sunday "week ahead" email is in the MVP and on by default.
- **F3:** Unsubscribe links stay the main way out; clear "unsubscribe me" replies also still work.
- **F4:** You accepted the other PM defaults.
- **F5:** Traders, options, futures, forex, crypto, A/B tests, a sector section and a wide crawler go on the later list.
- **F6:** Three later epics are written: research history (E8), two-sided "bull/bear" cards (E9), and news tone and trends (E10).
- **F7:** While only you are testing, every AI agent uses a cheaper model (Claude Sonnet 5, about 60% less than Opus 5). Before you invite anyone else, you choose the models for real users: Opus 5 again, or a model per agent.

### 1.1 Goals
- Deliver a sourced, plain-language morning brief about each user's own holdings, every trading day, on time (≥ 98% within 10 minutes of the chosen time), plus a Sunday "week ahead" brief (FR40–FR41).
- Prove daily reading habit and safe use of the educational reply-chat with 5–25 invite-only beta users over 4–6 weeks.
- Stay clearly on the **publisher/education** side of the Advisers Act. No directive advice in briefs or chat, and goal framing stays off until a securities lawyer signs off.
- Measure real unit cost (LLM + data + delivery + infra per user-day) before any pricing decision. Directional target is ≤ $0.25.
- Ship email-first, with SMS built behind a flag so the product can launch without a legal entity, 10DLC approval, or a commercial data license (founder-only testing).

### 1.2 Background Context
Retail investors with 5–40 positions across several brokers have no quick, channel-native way to learn "did anything happen to *my* holdings overnight, and does it matter?" Brokers now bundle AI "why it moved" summaries, but only in-app and only for assets held with them. Investing Brief competes on being **broker-agnostic, delivered to the inbox (later SMS), reply-to-chat, teaching-oriented, and cited**.

The main risk is regulatory, not technical (brief §11–12). The product owner has therefore set a cautious default: the questionnaire shapes **format only**, and ranking is by **materiality only**. The per-ticker shared research design keeps LLM cost roughly proportional to *unique* tickers, and a quiet-ticker shortcut plus a daily spend cap bound the cost at small scale.

### 1.3 Settled product-owner decisions (not up for re-litigation)
| Area | Decision |
|---|---|
| Personalization | `PERSONALIZATION_MODE=format_only` by default. `goal_aware` stays behind the flag and is enabled only after securities-lawyer review (CONTRACTS §personalization-mode). |
| Data | SEC EDGAR (free) + Finnhub for **founder-only** testing, behind a swappable `MarketDataProvider`. A commercial data license is required before any non-founder user. |
| Business | Free beta, no entity or EIN, email-first. `SMS_ENABLED=false` until 10DLC (sole proprietor, or an LLC later). STOP/HELP handling must still work. |
| Compute | Cloud only: Vercel + Supabase + GCP Cloud Run Jobs/Service + Cloud Scheduler + Secret Manager. |
| Models | **During founder-only testing, every agent defaults to `claude-sonnet-5`** (about 60% cheaper than `claude-opus-5`, and it supports the features the agents use). Each agent stays configurable via its `MODEL_*` env. **Before any other user is invited**, the founder switches back to `claude-opus-5` or picks a model per agent via `MODEL_*`; this is a launch-checklist gate (Stories 6.4, 6.7). *(Changed by F7, 2026-09-29; was `claude-opus-5` for every agent.)* |
| Chat | Educational only, tools plus curated KB, no open web. Disclaimers inserted by code. |
| Opt-out | FCC 2025 revoke-by-reasonable-means (keywords + plain-language patterns before any LLM call). |
| Unsubscribe | GET shows confirmation only; POST acts; RFC 8058 one-click headers. |
| SMS text | GSM-7 normalized (`to_gsm7`) before every send. |
| Cost | Quiet-ticker shortcut (no news, filings, or events and abs(move) < 1%, so no LLM). |
| Builds | GitHub Actions / Codespaces only. The founder's Windows machine blocks Node native binaries (Smart App Control). Repo: https://github.com/Philsummerv/investing-brief |
| Process | BMAD roles (Analyst, PM, UX, Architect, PO, SM, Dev, QA) are emulated by agents following the method; the official BMAD package is not installed. |

### 1.3.1 Adopted overrides (team lead, from the UX review, 2026-09-16)
These replace the PM defaults they name. The original rows in §1.4 are kept, struck through by an **OVERRIDDEN** marker, for history.

| # | Overrides | Decision |
|---|---|---|
| O1 | D1 | A flagged brief is **not sent**. At the user's delivery time, if it is still unresolved, the user gets a short, content-free notice instead: **"Today's brief is delayed for a quality check"** (no tickers, headlines, or reasons). The founder can **Release** or **Discard** it at `/admin` until 12:00 user-local. Released → sent at the next deliverer tick with a "(delayed)" subject. Discarded or noon passed → no further message, and the archive shows "unavailable". Contract: CONTRACTS §brief-release. **Amended 2026-09-29 (F1):** before a brief is flagged, the compliance adjudicator (FR39) gives it a second look. Only its "clear" verdict with citations lets the brief go out; any other result leaves the O1 behavior above unchanged. |
| O2 | D2 | Invites are **single-use link tokens** (`/signup?invite=<token>`) with an optional email binding. While `DATA_LICENSE_CONFIRMED=false`, every invite must be bound to an address in `ADMIN_EMAILS`. Implemented in migration `20260916010000_beta_ops.sql` and CONTRACTS §beta-access. |
| O3 | FR4 (and FR5) | Share count and weight % inputs appear **only in `goal_aware`**. In `format_only` the holdings UI collects symbol and account type only, and CSV import ignores quantity columns (nothing is stored). |
| O4 | D12 | An email reply unsubscribes **only on unambiguous opt-out phrases** (list in CONTRACTS, "Inbound email"). Anything else goes to chat. The one confirmation reply includes a "Turn emails back on" link to Settings. **Confirmed by the founder 2026-09-29 (F3).** *Plain English: users normally stop emails by clicking "unsubscribe", but we also honor a clear "unsubscribe me" reply, because ignoring one is a legal risk under CAN-SPAM.* |
| O5 | §3 email layout | The user's **holdings come first** (at a glance → intro → holdings with news → nothing-notable holdings), **then the market overview**, then upcoming events and the learning note. |
| O6 | D8 (clarified, not changed) | Delivery times: email 07:00–21:00 local, SMS 08:00–20:45 local (TCPA margin; accepted by team lead 2026-09-16), quarter hours, enforced server-side. The deliverer runs **every 15 minutes, all day, every day** (it no-ops when nothing is due). |

### 1.3.2 Founder decisions (2026-09-29 PRD review)
These are product-owner decisions with the same rank as §1.3. Source: `9-29-2026-PRD-notes.txt` and the founder's answers to its decision list.

| # | Changes | Decision |
|---|---|---|
| F1 | O1/D1, FR20–FR21 | **Second-opinion compliance adjudicator.** When the reviewer flags a brief on judgment, or passes it as borderline, an isolated adjudicator agent reviews it before any human (FR39, Stories 4.8–4.9). It has no web access and no tools except retrieval over a curated, versioned compliance corpus. It returns clear / advice-like / gray with citations to the corpus. **Gray counts as advice-like.** Only "clear" with citations lets the brief proceed; otherwise O1 applies. This is retrieval (RAG), not model training. Securities counsel reviews the corpus (Story 6.4). |
| F2 | D6, E7 item 1 | **Sunday "week ahead" brief is in the MVP** (FR40–FR41, Stories 3.8 and 4.10). One brief every Sunday: earnings dates, ex-dividend dates, economic calendar and Fed meetings, and known events for the user's holdings. Same review, adjudicator, and delay-notice path as daily briefs. Users can turn it off in Settings. **PM default: on** (founder to confirm). Mostly calendar data, so the cost impact is low. |
| F3 | O4 | **Email opt-out confirmed.** Users stop emails by clicking unsubscribe. O4 stays: a reply with an unambiguous opt-out phrase also unsubscribes, because ignoring a clear "unsubscribe me" is a CAN-SPAM risk. |
| F4 | §1.4 | **D2–D5 and D7–D18 accepted as written** (D2 and D12 in their overridden form, O2 and O4). D1 is changed by F1 and D6 by F2. |
| F5 | E7, §7 risks | **Out of the MVP, added to E7:** trader mode, options, futures, forex, crypto, A/B testing of email formats, a sector-watch section, and a broad news/indicator crawler, with "counsel required" where relevant. Which model the ticker analyst uses for real users is an open cost decision (§7 risk 6); see F7 for founder-only testing. |
| F6 | §5, §6 | **Post-MVP epics E8 Research history, E9 Bull/bear cards, E10 Sentiment & trends** are written, with compliance flags. |
| F7 | §1.3 "Models", §4.2, Stories 6.4 and 6.7 | **Cheaper models while only the founder tests.** Every agent defaults to `claude-sonnet-5` (about 60% cheaper than `claude-opus-5`, same features the agents use). Switching back to `claude-opus-5`, or choosing per agent via `MODEL_*`, is a gate before inviting any other user. The API request sends `fallbacks="default"` only to the Opus 5/5.5 and Fable 5/5.1 models. Code: branch `feat/sonnet-test-models` (e48f094). |

### 1.4 PM decisions (defaults; founder reviewed 2026-09-29)
| # | Open question | PM default |
|---|---|---|
| D1 | Who handles reviewer-flagged briefs? | **OVERRIDDEN by O1 (§1.3.1), and O1 is amended by F1 (compliance adjudicator second opinion, FR39).** Original default: a flagged brief is **not sent**. The founder gets an admin email immediately and reviews it at `/admin`: **Release** (sends it if before 12:00 user-local) or **Discard**. There is no "market-only" fallback in the MVP. The user's archive shows "Today's brief is unavailable." |
| D2 | Beta size / access | **Accepted by founder 2026-09-29.** **OVERRIDDEN by O2 (§1.3.1): single-use link tokens, optional email binding.** Original default: invite-only, **cap 25 users** (`BETA_MAX_USERS=25`, counted as profiles; invite creation also counts open invites). Signup requires an unused invite for that email, and the founder creates invites at `/admin`. The cap is unchanged. |
| D3 | Data-license gate | **Accepted by founder 2026-09-29.** Until `DATA_LICENSE_CONFIRMED=true`, every invite must be **email-bound to an address in `ADMIN_EMAILS`** (O2). This enforces "founder-only on Finnhub free tier" in code. |
| D4 | Cost guardrail | **Accepted by founder 2026-09-29.** `LLM_DAILY_BUDGET_USD=10` (beta). Before each ticker-analyst call, the pipeline checks the day's spend. Past 80% it alerts the founder. Past 100% it skips the LLM for low-priority tickers (templated digest built from collected facts, labeled "limited coverage today") and alerts again. Compose, review, and macro are **never** skipped. |
| D5 | Ticker priority under the cap | **Accepted by founder 2026-09-29.** Operational only (not content ranking): order by (a) has filings/news, (b) number of holders, (c) summed position weight (only where weights exist; in `format_only` no new weights are collected per O3, so (c) is effectively unused). This does not violate `format_only`, because it changes analysis depth, not how any user's brief is ordered or framed. |
| D6 | Weekend/holiday recap | **CHANGED by F2 (§1.3.2): a Sunday "week ahead" brief is in the MVP (FR40–FR41), on by default and switchable in Settings.** A look back at the past week (a "recap") stays out of the MVP. There are still no daily briefs on Saturdays, Sundays, or NYSE holidays; the only non-trading-day run is the Sunday week-ahead run. Original default: **Off for the MVP.** The `profiles.weekend_recap` column stays, but the UI hides it and the pipeline ignores it. No runs on NYSE holidays or weekends. |
| D7 | Pipeline timing | **Accepted by founder 2026-09-29.** Shift the plan's schedule **30 min earlier**: collect 04:30 ET → analyze/macro 04:45 → compose 05:45 → review 06:15 → all briefs `ready` by **06:50 ET**. Each stage has a hard deadline (§4.4). |
| D8 | Earliest delivery time | **Accepted by founder 2026-09-29.** Email **07:00 local** (US timezones are ET or west, so ≥ 07:00 ET). SMS (once enabled) **08:00 local**. Quarter-hour steps; latest 21:00. *Confirmed and clarified by O6: deliverer runs every 15 min all day; SMS latest is 20:45 (TCPA margin).* |
| D9 | Mutual funds / target-date funds | **Accepted by founder 2026-09-29.** Accepted as holdings. **No LLM analysis**: they always get a quiet-style digest (price change if available) and appear under "quiet holdings" with the note "Funds rarely have daily company news." ETFs are analyzed like stocks. Funds are the one exception to the NFR16 rule that a failed collection shows "coverage unavailable": they always get the quiet template. |
| D10 | Holdings added after 04:30 ET | **Accepted by founder 2026-09-29.** Covered from the next trading day. The onboarding UI says so. |
| D11 | Chat limits | **Accepted by founder 2026-09-29.** 30 messages/user/day across channels (matches `chat_daily_message_cap`), and 10/day over SMS. 100% of beta chats are logged and the founder samples them weekly. |
| D12 | Email replies that ask to stop | **Accepted by founder 2026-09-29.** **OVERRIDDEN by O4 (§1.3.1): unambiguous phrases only; confirmation links to "Turn emails back on".** Original default: inbound email matching the plain-language opt-out patterns unsubscribes the user from email (same effect as POST `/api/unsubscribe`), with one confirmation reply. |
| D13 | Brief SMS disclaimer | **Accepted by founder 2026-09-29.** Brief SMS = body (≤ 600) + brief link + SMS footer (which already says "not advice"). `DISCLAIMER_SMS` goes on the first chat SMS reply of each day. This keeps a brief at ≤ 5 GSM-7 segments. |
| D14 | CAN-SPAM postal address | **Accepted by founder 2026-09-29.** Rent a virtual mailbox or PO box **before the first non-founder email**. The founder's home address must not be used. |
| D15 | Account deletion / retention | **Accepted by founder 2026-09-29.** Self-serve delete in Settings. Profile, holdings, briefs, messages, and deliveries are hard-deleted (FK cascade). Consents are kept, keyed to a deleted-user hash, for proof of opt-out. Aggregate cost rows are kept without `user_id`. **Ask counsel** how this interacts with recordkeeping. |
| D16 | Engagement tracking | **Accepted by founder 2026-09-29.** First-party signed redirect `/r/{token}` for brief links, plus archive page views. No open-pixel metric in the success criteria. |
| D17 | Issue reporting | **Accepted by founder 2026-09-29.** A "Report an issue" link in every brief (web form). The report is stored and emailed to the founder. |
| D18 | Admin identity | **Accepted by founder 2026-09-29.** `ADMIN_EMAILS` env allowlist, checked server-side. No admin role table in the MVP. |

### 1.5 Change Log
| Date | Version | Description | Author |
|---|---|---|---|
| 2026-09-16 | 0.1 | Initial PRD from brief + plan + CONTRACTS + PO decisions; PM defaults D1–D18 | John (PM) |
| 2026-09-16 | 0.2 | PO alignment: added §1.3 "Process" row and §1.3.1 adopted overrides O1–O6; marked D1, D2, D12 overridden and clarified D3, D5, D8; updated FR2, FR4, FR5, FR21, FR23, FR27, FR28, FR33, §3 layout, §4.2; stories 2.1, 2.2, 2.3, 2.4, 4.3, 4.4, 4.6, 4.7, 5.5, 6.3, 6.6 (moved `/r/` redirect and the report form from 6.6 to 4.6 so E4 emails never link to unbuilt routes); §7.1 status note; NFR20 and Story 6.1 make Sentry optional; sharded into `docs/prd/`. See `docs/po-validation.md`. | Sarah (PO) |
| 2026-09-16 | 0.3 | PM notes from the Architect, applied by the PO: FR33 and Story 5.5 AC3 make the unknown-sender reply opt-in (`EMAIL_REPLY_UNKNOWN_SENDERS`, default false); NFR16, Story 3.4 AC2, and Story 3.6 AC3 reference CONTRACTS §degraded-digests; F21: FR22 and Story 4.3 AC3 use the per-user dry-run output `out/<user_id>/{brief.html,brief.txt,sms.txt,digests.json}`; the team lead approved the SM-added Stories 2.8 (accessibility/design-system pass) and 3.7 (Postgres integration + founder-loop dry run), now in E2 and E3 (41 MVP stories); D8 notes SMS latest 20:45. Re-sharded. | Sarah (PO) |
| 2026-09-29 | 0.4 | Founder PRD review applied. New §1.0 plain-English summary and §1.3.2 founder decisions F1–F7. F7: agents default to `claude-sonnet-5` during founder-only testing; switching models for real users is a pre-invite gate (§1.3 "Models", §4.2, Stories 6.4, 6.7). F1: compliance adjudicator second opinion (new FR39, NFR26, Stories 4.8–4.9; O1, D1, FR20, FR21, FR28, NFR5, NFR21 amended). F2: Sunday week-ahead brief in the MVP (new FR40–FR41, Stories 3.8 and 4.10; D6, FR7, FR11, FR23, FR27, §3, Story 3.1 AC2 changed; E7 item 1 moved). F3: O4 confirmed with a plain-English note. F4: D2–D5 and D7–D18 marked accepted. F5: E7 items 14–21 added; §7 risk 6 (analyst model cost). F6: post-MVP epics E8–E10. Architect suggestions: NFR16 and D9 (failed news/filings/collect shows "coverage unavailable"), FR34 points to CONTRACTS for SMS phrase rules, FR37 and Stories 5.6/6.5 (a STOP follows the phone number, even before signup; consent is needed again). Story 6.4 adds the counsel corpus review; 6.5 adds the Sunday message to the 10DLC packet. 45 MVP stories. Re-sharded, with new shards for E8–E10. | John (PM), Sarah (PO) |

---

## 2. Requirements

### 2.1 Functional Requirements

**Access & onboarding**
- **FR1:** Users sign up and log in with email + password (Supabase Auth), with email verification required before onboarding.
- **FR2:** Signup succeeds only with a valid, unused, unexpired, unrevoked invite link token (and, if the invite is email-bound, a matching email), while accounts < `BETA_MAX_USERS`. The database trigger on `auth.users` enforces the token. While `DATA_LICENSE_CONFIRMED=false`, invites can only be created email-bound to an `ADMIN_EMAILS` address (O2, D3).
- **FR3:** Signup requires clickwrap acceptance of the Terms and the Disclaimer. Each acceptance is stored in `consents` with the exact text, version, timestamp, IP, and user agent.
- **FR4:** Users add, edit, and remove holdings through ticker autocomplete over `securities`, with an account type from the contract enum. **Share count or weight % inputs render only when `NEXT_PUBLIC_PERSONALIZATION_MODE=goal_aware`** (optional there). In `format_only` they are not rendered and not submitted, and the server ignores them (O3).
- **FR5:** Users import holdings by CSV from Fidelity, Schwab, and Robinhood exports, plus a generic `symbol[,shares]` format. The import shows a preview, flags unknown symbols, and merges without duplicating (`user_id, symbol, account_type`). In `format_only`, quantity columns are ignored and not stored (O3).
- **FR6:** The questionnaire is mode-aware. In `format_only` it collects only experience, account_types, interests, exclusions, brief_length, tone, chat_style, chat_glossary, and chat_focus. Goal/risk questions render only when `NEXT_PUBLIC_PERSONALIZATION_MODE=goal_aware`. Output validates against CONTRACTS §questionnaire.
- **FR7:** Settings let users change delivery channel, time (D8), timezone (US list), and questionnaire answers; unsubscribe or resubscribe email; and delete their account (D15). Settings also has an on/off switch for the Sunday week-ahead brief (FR41, F2). A weekend *recap* is not offered (D6).
- **FR8:** When `SMS_ENABLED=false`, SMS and "both" are shown as "Coming soon" and cannot be selected, and no phone number is required.
- **FR9:** Public legal pages exist for Terms, Privacy Policy, Disclaimer, and SMS Terms (the SMS program description, sample messages, and opt-in wording required for 10DLC). A footer on every page links to them.
- **FR10:** The dashboard shows onboarding status, holdings count, the latest brief (or its unavailable state), and the next scheduled delivery.

**Research pipeline**
- **FR11:** A scheduled pipeline runs on NYSE trading days only, in stages collect → ticker analyst + macro → composer → reviewer (+ compliance adjudicator, FR39) → deliver. The one exception is the Sunday week-ahead run (FR40). Each stage can be rerun on its own via `run.py --stage --date [--user] [--dry-run]` and is idempotent per date.
- **FR12:** Collect builds the set of **unique** tickers across active users' holdings and, per ticker, stores quote (nullable), news, EDGAR filings since the last run (material forms), earnings, and dividends in `raw_ticker_data`. Partial failures are recorded in `errors[]` and are never fatal.
- **FR13:** Market data comes through a `MarketDataProvider` interface. Finnhub is the first adapter, and swapping vendors needs no change outside the adapter and config.
- **FR14:** Quiet-ticker shortcut: when a ticker has no news, no filings, no earnings/dividend event within 7 days, and |change_pct| < 1.0 (or no quote), write a template digest with `materiality: 0` and no LLM call. Mutual funds always take this path (D9).
- **FR15:** The ticker analyst writes one shared digest per ticker per day (CONTRACTS §ticker-digest). It uses `web_search` restricted to the allowed-domain list with bounded `max_uses`, validates structured output, and every development cites ≥ 1 source id.
- **FR16:** The macro agent writes one market digest per day (CONTRACTS §market-digest): index proxies, today's economic calendar, Fed events, and cited themes.
- **FR17:** Every LLM call records model, input/output tokens, and estimated USD cost (stage, symbol or user, date). The pipeline enforces the daily budget with the degradation and alerts in D4/D5.

**Brief composition, review & delivery**
- **FR18:** The composer writes one brief per user with ≥ 1 holding, per CONTRACTS §brief. In `format_only`: items are ordered by materiality only (ties broken by symbol), `intro` is general educational context, and `relevance_to_goals = ""`. In `goal_aware`: materiality × position weight, and goal framing. Length, tone, glossary, interests, and exclusions shape the output in both modes.
- **FR19:** The composer also produces `sms_text` ≤ 600 characters (without footer/link), even when SMS is disabled, so the output stays contract-complete.
- **FR20:** The reviewer checks every brief against the advice policy: no buy/sell/hold/trim/add, no timing calls, no price targets, no allocation %/$, no predictions stated as fact, no tax/legal determinations, every item has ≥ 1 source URL on an allowed domain, and nothing beyond the active personalization mode. Deterministic code checks run first, then the LLM verdict. The LLM verdict also says whether a passing brief is **borderline** (it passes, but the reviewer noted a policy concern); a borderline pass goes to the compliance adjudicator (FR39).
- **FR21:** A brief that fails review is rewritten once and re-reviewed. If it still fails, it goes to the compliance adjudicator (FR39) when every remaining failure is an LLM judgment; a deterministic-check failure is never sent to the adjudicator and is flagged directly. If the adjudicator does not return "clear" with citations (or the brief failed a deterministic check), the brief is `flagged`, not sent, and the founder is alerted with the review notes. If it is still unresolved at the user's delivery time, the deliverer sends the content-free delay notice instead (once, same skip rules). Release before 12:00 user-local sends the brief; Discard or noon sends nothing further (O1).
- **FR22:** Rendering produces email HTML + plain text with `DISCLAIMER_LONG`, the postal address, an unsubscribe link, "Report an issue", and first-party tracked links (D16). SMS rendering is body + link + SMS footer, passed through `to_gsm7` (D13). `--dry-run` sends nothing and writes `out/<user_id>/brief.html`, `brief.txt`, `sms.txt`, and `digests.json` per user.
- **FR23:** The deliverer runs every 15 minutes, all day, every day (O6), and sends each `ready` brief whose user-local delivery time has arrived. It records a `deliveries` row per channel, never double-sends (idempotent on brief + channel), and marks briefs `delivered`, `failed`, or `skipped`. The same rules deliver Sunday week-ahead briefs (FR41).
- **FR24:** The deliverer skips email when `email_unsubscribed`, and skips SMS when `SMS_ENABLED=false`, `sms_opted_out`, or not `phone_verified`.
- **FR25:** Every brief email carries `List-Unsubscribe` and `List-Unsubscribe-Post: List-Unsubscribe=One-Click`. `GET /unsubscribe?token=` changes nothing and shows a confirm button. `POST /api/unsubscribe` verifies the HMAC in constant time, sets `email_unsubscribed`, and inserts an `email_unsubscribe` consent row.
- **FR26:** Email bounces and complaints from the provider webhook set `deliveries.status` and suppress further email to that address, and the founder is notified.
- **FR27:** The brief archive (`/briefs`, `/briefs/[date]`) shows the user's own past briefs rendered from structured items, in the O5 order, with sources linked and the disclaimer shown. Flagged briefs show "delayed for a quality check" while releasable and "unavailable" once discarded or past noon. Sunday week-ahead briefs appear in the archive, labeled "Week ahead". Auth and RLS are enforced.
- **FR28:** `/admin` (restricted to `ADMIN_EMAILS`) shows today's pipeline runs and stage status, LLM spend vs. budget, the flagged-brief queue (review notes, the adjudicator's verdict and citations when it ran, Release/Discard), invites (create link tokens with optional email binding and the D3 gate, show the link once, revoke, cap usage), and issue reports.

**Educational chat**
- **FR29:** Web chat at `/chat` goes browser → `POST /api/chat` (session verified) → chat service `POST /chat` (shared secret), per CONTRACTS. The disclaimer is permanently visible.
- **FR30:** The chat assistant uses only the tools `get_todays_brief`, `get_holdings`, `get_ticker_digest(symbol, date)`, and `search_knowledge_base(query)`. There is no web access. The system prompt includes experience and chat style (plus goals/horizon/risk only in `goal_aware`).
- **FR31:** Directive questions ("should I sell?", "what % in X?") get an educational reframe: questions to consider, things to research, and a suggestion to consult a licensed professional. Answers cite brief, digest, or KB sources.
- **FR32:** Code inserts `DISCLAIMER_SHORT` in the first reply of each day per channel, and `DISCLAIMER_SMS` on SMS replies, per the plan and D13.
- **FR33:** Users can reply to a brief email. The inbound webhook (signature verified) matches the sender to a verified email, strips quoted history, answers in-thread, and stores both turns. Unknown senders get one generic reply with no data access, **only when `EMAIL_REPLY_UNKNOWN_SENDERS=true`** (opt-in; default false for the founder beta). Only the unambiguous opt-out phrases in CONTRACTS unsubscribe; the confirmation includes a "Turn emails back on" link (O4).
- **FR34:** The SMS inbound webhook (Twilio signature verified) handles opt-out, opt-in, and help messages **before any LLM call and regardless of `SMS_ENABLED`**. Which words and phrases count is defined only in CONTRACTS (Cross-service conventions, SMS keyword and plain-language rules); this PRD does not list them, so the two can't drift apart. Conversational SMS replies run only when `SMS_ENABLED=true`.
- **FR35:** The curated KB is versioned markdown (Investor.gov, FINRA, Fed, and BLS-sourced explainers written in-house, with source URLs). Ingestion supports optional embeddings with a full-text fallback, and `chat_focus` weights retrieval.
- **FR36:** Per-user daily chat caps (D11) return a friendly limit message without calling the model.

**SMS channel (flag-gated, for launch readiness)**
- **FR37:** When `SMS_ENABLED=true`: phone capture with OTP verification, SMS consent capture (exact text) in `consents`, a double opt-in confirmation text, and brief SMS delivery at ≥ 08:00 local (D8). **A STOP applies to the phone number, not just the account**: it counts even when it was sent before the user signed up, or from a number that matches no account. After a STOP, nothing is texted to that number until it has fresh consent (the web checkbox again, or START from that number), plus OTP verification. The rules are in CONTRACTS ("A prior opt-out follows the number", SMS-001).

**Feedback & metrics**
- **FR38:** "Report an issue" (per brief) and a weekly one-question "Was this week's brief useful? (1–5)" survey are stored and viewable in `/admin` (D17).

**Compliance second opinion (F1)**
- **FR39:** A **compliance adjudicator** agent gives a second opinion before any human sees a questionable brief. *In plain words: a second, separate checker that only reads a small library of legal documents about what counts as investment advice.*
  - **When it runs:** after the reviewer (FR20–FR21), for a brief whose final LLM verdict is a fail (and which failed no deterministic check), or a pass marked borderline. A brief that passes cleanly skips it. A deterministic-check failure (banned phrase, missing or off-list source, SMS too long, goal content in `format_only`) is never sent to the adjudicator; it is flagged directly.
  - **Isolation:** its own prompt and its own model setting (`MODEL_COMPLIANCE_ADJUDICATOR`, default per §1.3 "Models" and F7). It has **no web access and no tools except retrieval over the compliance corpus**. It sees the brief's text (items, intro, SMS text) and the passages the reviewer questioned. It does not see the user's profile or holdings, the composer's prompt, or the reviewer's reasoning.
  - **Corpus:** a curated, versioned set of documents that define what is and isn't investment advice: SEC material on the publisher exclusion and *Lowe v. SEC*, Advisers Act §202(a)(11), SEC and FINRA statements on AI-generated investment content, FINRA communications rules (as reference), and our own advice policy with labeled good and bad example briefs. Each document records its source and date. `corpus_version` is recorded with every verdict. **This is retrieval (RAG), not model training:** the model looks passages up at run time and nothing is trained on them. Securities counsel reviews the corpus before any non-founder user (Story 6.4).
  - **Output:** a structured verdict, `clear`, `advice_like`, or `gray`, with citations (corpus document ids and passages) and a short reason. **Gray is treated as advice-like.** Only `clear` with at least one valid corpus citation lets the brief become `ready`. Anything else (advice-like, gray, no citation, invalid output, refusal, error, timeout) leaves the brief `flagged`, and O1 applies: founder alert, delay notice at delivery time, Release or Discard until noon.
  - **Records:** every run logs the brief id, verdict, citations, reason, model, `corpus_version`, and cost (NFR5). `/admin` shows the verdict and citations on flagged briefs (FR28).
  - **Budget and time:** its cost is recorded and counted against the daily budget (FR17), but, like review, it is never skipped for budget (D4). It must finish inside the review deadline (NFR15); if it can't, the brief stays flagged.

**Sunday week-ahead brief (F2)**
- **FR40:** Every Sunday, the pipeline makes a **week-ahead brief** for each active user with ≥ 1 holding who has it switched on. It covers the coming Monday–Friday:
  - For the user's holdings: earnings dates, ex-dividend (and pay) dates, and other known scheduled events already in the collected data (for example a filing deadline or shareholder meeting when the data source provides it).
  - For the market: the economic calendar (for example CPI, jobs report), FOMC meetings and scheduled Fed events, and market holidays or early closes that week.
  - A short plain intro and at most one learning note (for example "what an ex-dividend date means").
  - **It only lists what is scheduled.** It never says an event will move a price or what anyone should do about it (NFR1, FR20).
  - **Low cost:** it uses calendar data only. There is no per-ticker analyst call and no web search. One shared market-week call plus one compose and one review per user; the adjudicator runs only when triggered. Usage is recorded under its own stage name so the cost shows separately (FR17).
  - It goes through the same composer rules (format-only mode), reviewer, adjudicator (FR39), and O1 delay-notice path as a daily brief, with noon user-local on Sunday as the release cutoff.
  - The Sunday run uses the D7 stage times (ready by 06:50 ET). It runs every Sunday, including before a holiday Monday, and the brief notes any closed days.
- **FR41:** Settings has a **"Sunday week-ahead email"** switch. **PM default: on** for new and existing users (founder to confirm). It is delivered at the user's usual delivery time, in their channel(s), by the normal deliverer with the normal skip rules (FR23–FR24); an email unsubscribe stops it too. The email has the same disclaimer, postal address, unsubscribe link, and "Report an issue" link as a daily brief, and the subject says "Week ahead". The dashboard's "next delivery" includes Sunday when it is on. A user with it off gets nothing on Sundays.

### 2.2 Non-Functional Requirements

**Compliance & content safety**
- **NFR1:** The product never describes itself as an "adviser/advisor" or "recommendation" service. No buy/sell/hold language, price targets, allocation suggestions, projections, or performance claims appear in any UI, email, SMS, or marketing copy.
- **NFR2:** Disclaimers are inserted by code from the CONTRACTS constants, never by the model. Changing a disclaimer bumps `DISCLAIMER_VERSION`.
- **NFR3:** `format_only` is the default in every environment. Enabling `goal_aware` requires a recorded lawyer sign-off (a Launch Checklist item) and a CONTRACTS change log entry.
- **NFR4:** The advice-policy eval (~50 adversarial prompts, including multi-turn) passes **100% of hard rules** in CI. It blocks merges that touch prompts, policy modules, model config, or the KB.
- **NFR5:** Recordkeeping: for every brief and chat turn, keep the prompt/context inputs (or references), model ID, output, reviewer verdict and notes, and source URLs. When the compliance adjudicator runs (FR39), also keep its verdict, citations, reason, model ID, and `corpus_version`.
- **NFR6:** Consent is captured with exact text, version, timestamp, IP, and user agent. Opt-outs take effect **before the next send** (well under the 10-business-day limit). Exactly one confirmation message is sent.
- **NFR7:** News is summarized and linked, never republished in full. Vendor display terms are honored, and non-founder users are gated on a commercial license (D3).
- **NFR8:** Email meets CAN-SPAM (working unsubscribe, postal address, non-deceptive headers) and has SPF, DKIM, and DMARC on the sending domain.

**Security & privacy**
- **NFR9:** RLS is enabled on every table. User tables are own-row only, shared research tables are read-only to authenticated users, and raw/KB/usage/admin tables are service-role only. An automated test proves user A cannot read user B's rows.
- **NFR10:** Secrets live in GCP Secret Manager and Vercel env, never in the repo. The service-role key is used only server-side.
- **NFR11:** All webhooks verify signatures (Twilio, inbound email, email events). The chat service rejects requests without a valid `X-Service-Secret` (constant-time compare).
- **NFR12:** No brokerage credentials, SSNs, or account numbers are collected. Only the fields in CONTRACTS are stored.
- **NFR13:** Admin routes are checked server-side against `ADMIN_EMAILS`. A client-side check alone is never enough.

**Reliability & timeliness**
- **NFR14:** ≥ 98% of briefs are delivered within 10 minutes of the scheduled time on trading days, and ≥ 95% of trading days finish all stages without a manual rerun.
- **NFR15:** Stage deadlines (ET): analyze 05:45, compose 06:15, review 06:50. If a Message Batch hasn't finished by `deadline − 10 min`, the pipeline cancels it and completes the remaining requests with the synchronous API.
- **NFR16:** A failed ticker or user never blocks others. A failed, over-budget, or late ticker gets a degraded digest ("limited coverage" or "coverage unavailable") exactly as defined in CONTRACTS §degraded-digests. A missing digest row renders as "coverage unavailable today" for that holding. **A failed source is never shown as quiet:** if a ticker's news, filings, or whole collection failed (a `news:`, `filings:`, or `collect:` error), it gets "coverage unavailable", not the quiet template, even when it otherwise meets the quiet rule (CONTRACTS, quiet-ticker rule, QUIET-001). Mutual funds are the one exception (D9).
- **NFR17:** EDGAR uses a single process-wide limiter (≤ 10 req/s total) and a declared `SEC_USER_AGENT`. Vendor adapters respect rate limits with backoff on 429.

**Cost**
- **NFR18:** Cost per active user-day is measured from day 1 (LLM + data + delivery + infra). Directional target ≤ $0.25 at 25 users. The daily LLM budget is enforced (D4).
- **NFR19:** Composer and reviewer use the Message Batches API by default (subject to NFR15).

**Observability**
- **NFR20:** Structured JSON logs carry run_id, stage, symbol/user, and date. Sentry covers web and both services when `SENTRY_DSN` is set; it is optional for the beta, because NFR21 email alerts plus the Cloud Monitoring log alert are the required failure path.
- **NFR21:** The founder is alerted by email within 5 minutes when: a job fails, a stage misses its deadline, a brief is flagged (the alert includes the adjudicator's verdict when it ran), the budget reaches 80% or 100%, the email bounce/complaint rate spikes, or a brief is still undelivered 10 minutes after its scheduled time.
- **NFR22:** A daily ops summary email (after the last delivery window) covers runs, briefs ready/flagged/delivered/failed, spend vs. budget, chats, and opt-outs.

**Accessibility & quality**
- **NFR23:** Web UI meets WCAG 2.2 AA (keyboard navigation, labels, contrast, focus). Email is readable with images off, in dark mode, and at 320px width.
- **NFR24:** Mobile-first web; key flows usable at 375px width.
- **NFR25:** All builds and tests run in GitHub Actions / Codespaces. Nothing requires native Node binaries on the founder's Windows machine.

**Compliance second opinion**
- **NFR26:** The compliance adjudicator (FR39) has its own labeled eval set of borderline briefs (advice-like, gray, and clear cases, including week-ahead briefs). In CI, **no advice-like or gray case may ever come back `clear`** (0 allowed), and every `clear` must carry a valid corpus citation. The job runs, and blocks merges, when the adjudicator prompt, the corpus, the eval set, or its model config changes, alongside the NFR4 advice-policy eval.

---

## 3. User Interface Design Goals
*(The UX Expert expands this into the front-end spec.)*

- **Experience vision:** calm, trustworthy, fast to scan. "Read it in 2 minutes before work." Silence is meaningful ("Nothing notable" for quiet holdings).
- **Interaction paradigm:** read-first. The email is the primary surface and the web is the archive, settings, and chat. Onboarding takes ≤ 5 minutes across 3 steps (account → holdings → preferences).
- **Core screens:** Signup/Login · Onboarding: Holdings (autocomplete + CSV) · Onboarding: Preferences questionnaire (mode-aware) · Dashboard · Brief archive list · Brief detail · Chat · Settings (delivery, preferences, email subscription, delete account) · Unsubscribe confirm · Legal pages · Report issue · `/admin` (runs, spend, flagged queue, invites, reports).
- **Email brief layout (O5, holdings first):** title → at a glance (derived from items; no new model output) → 1–2 sentence intro → items with material news (headline, body, sources) → quiet holdings ("Nothing notable today") → market overview → upcoming events → learning note → disclaimer + footer. The web brief detail uses the same order. Details: `docs/front-end-spec.md` §4.10.
- **Sunday week-ahead email layout (FR40, new; UX to specify):** title "Week ahead" + date range → 1–2 sentence intro → your holdings' dates this week (grouped by day: earnings, ex-dividend, other scheduled events) → holdings with nothing scheduled (one line) → market calendar (economic releases, Fed, holidays or early closes) → learning note → disclaimer + footer. Dates and times are shown in the user's timezone. No price moves, no forecasts.
- **Settings** gains a "Sunday week-ahead email" switch (FR41). **`/admin`** flagged items show the adjudicator verdict and citations (FR28).
- **Content tone:** neutral, factual, never urgent or directive. Avoid buy/sell colour semantics: price moves use +/− text, not green/red alone.
- **Accessibility:** WCAG 2.2 AA (NFR23).
- **Branding:** none yet. Use a simple, legible system-font design. Don't use "advisor" or AI-hype wording (brief R10).
- **Platforms:** responsive web (mobile-first) plus HTML email for Gmail, Apple Mail, and Outlook. SMS stays "coming soon".

---

## 4. Technical Assumptions
*(Summary of the approved plan as implemented; the Architect owns the details.)*

### 4.1 Repository structure: **Monorepo**
`apps/web` (Next.js, App Router, TypeScript, Tailwind) · `services/research` (Python 3.12 pipeline) · `services/chat` (Python 3.12 FastAPI) · `supabase/migrations` · `infra/` · `scripts/` (e.g. `seed_securities.py`) · `docs/` (brief, PRD, CONTRACTS) · `.devcontainer/` · `.github/workflows/ci.yml`.

### 4.2 Service architecture
- **Web:** Next.js on Vercel (the repo currently pins Next 16.x; see §7.1), with the Supabase SSR client and server actions/route handlers.
- **Database:** Supabase Postgres + Auth + RLS + pgvector. All three services share the schema, and `docs/CONTRACTS.md` defines the JSON shapes.
- **Research:** Cloud Run **Jobs** triggered by Cloud Scheduler (pipeline at 04:30 ET on trading days; deliverer every 15 min, all day, every day). CLI entry `research.run`.
- **Chat:** a Cloud Run **Service** (FastAPI) with `/chat`, `/webhooks/sms`, `/webhooks/email`, and (proposed) `/webhooks/email-events`.
- **External:** Claude API (`claude-sonnet-5` by default during founder-only testing, `claude-opus-5` or per-agent choice before other users (F7); per-agent `MODEL_*` env overrides; `fallbacks="default"` is sent only to the Opus 5/5.5 and Fable 5/5.1 models, `web_search` with allowed domains, Batches, refusal fallback) · SEC EDGAR · Finnhub via `MarketDataProvider` · FRED · Resend (outbound + inbound email) · Twilio (flag-gated) · optional Voyage embeddings (FTS fallback).
- **Secrets:** GCP Secret Manager + Vercel env. **Feature flags:** `PERSONALIZATION_MODE`, `SMS_ENABLED` (+ `NEXT_PUBLIC_*` mirrors), plus proposed `DATA_LICENSE_CONFIRMED`, `BETA_MAX_USERS`, `ADMIN_EMAILS`, `ADMIN_ALERT_EMAIL`, `LLM_DAILY_BUDGET_USD`. v0.4 proposes (Architect to confirm): `WEEK_AHEAD_ENABLED` (global kill switch for FR40, default true) and `MODEL_COMPLIANCE_ADJUDICATOR`. The adjudicator should have no off switch in production: turning it off would only mean more held briefs, never fewer.

### 4.3 Testing requirements: **Unit + integration + E2E + policy eval**
- Web: Vitest unit tests (CSV parsing, questionnaire schema, delivery rules, unsubscribe tokens), and Playwright E2E (signup → holdings → questionnaire → archive) against local Supabase on `main`.
- Python: pytest with recorded fixtures (no network) for EDGAR/vendor adapters, and deterministic policy checks on known-bad samples. Ruff lint.
- Advice-policy eval (NFR4) as a gated CI job with the API key secret.
- RLS isolation test (NFR9). Pipeline dry-run against seed data in CI.
- Manual staging E2E before inviting anyone (Story 6.7).

### 4.4 Additional assumptions
- Brief date = user-local calendar date. The pipeline uses the NYSE trading calendar.
- Stage schedule and deadlines per D7/NFR15. Scheduler triggers vs. one chained job execution is the Architect's call, as long as the deadlines hold.
- Schema additions implied by this PRD (Architect to design; each lands with its story): LLM usage/cost ledger, pipeline run ledger, invites, issue reports/survey responses, link-click events, brief release audit fields, and consent types `sms_opt_in` and `email_resubscribe`.
- **v0.4 additions (Architect to design):** (1) the compliance corpus store (versioned documents and chunks, kept separate from the chat KB and service-role only), (2) an adjudicator verdict log (brief id, verdict, citations, reason, model, `corpus_version`, cost), (3) a borderline flag in the reviewer output, (4) week-ahead briefs: a brief kind (`daily` / `week_ahead`) or a separate table, the per-user switch (reusing `profiles.weekend_recap` is one option), and calendar fields (economic calendar, FOMC dates, market holidays, and pay dates) in the collected data if they are not already there.

---

## 5. Epic List

| Epic | Title | Goal | Stories |
|---|---|---|---|
| E1 | Foundation & CI | Monorepo, schema/RLS, seeded securities, CI, and a deployable skeleton on Vercel + Cloud Run | 5 |
| E2 | Accounts, holdings & onboarding | Invite-gated users can sign up, consent, add holdings, set preferences, and manage settings | 8 (incl. SM-added 2.8) |
| E3 | Morning research pipeline | Shared per-ticker digests + market digest produced daily within budget, plus Sunday calendar data | 8 (incl. SM-added 3.7, v0.4 3.8) |
| E4 | Brief composition, review & delivery | Reviewed (with an adjudicator second opinion), rendered briefs delivered by email on time, with unsubscribe, archive, admin queue, and the Sunday week-ahead brief | 10 (incl. v0.4 4.8–4.10) |
| E5 | Educational chat | Safe educational chat over web and email, SMS keywords always on, policy eval in CI | 7 |
| E6 | Launch readiness | Monitoring, runbooks, license/beta gates, SMS enablement, metrics, legal review, soak test | 7 |
| E7 | Post-MVP backlog | Titles only | (21 titles; item 1 moved into the MVP) |
| E8 | Research history *(post-MVP)* | A news timeline per holding, filing changes, and search over past briefs | 3 |
| E9 | Bull/bear cards *(post-MVP; counsel required)* | Balanced, cited, never-directive arguments per holding | 3 |
| E10 | Sentiment & trends *(post-MVP; counsel recommended)* | News-tone tracking over time and indicator trends | 3 |

**MVP story count:** 45 (E1–E6). E8–E10 are post-MVP: don't start them before go-live (Story 6.7) and the counsel items they name.

**Deployability:** each epic leaves production deployable. E1 deploys empty shells. E2 is usable without briefs (the dashboard shows "first brief tomorrow"). E3 runs with delivery off. E4 turns on email. E5 adds chat. E6 gates who can be invited.

---

## 6. Epic Details

### E1: Foundation & CI
**Goal:** a reproducible monorepo that builds and tests entirely in the cloud, with the shared schema, RLS, and seeded securities in place and a skeleton deployed to every target, so later stories only add features.

**Story 1.1: Monorepo scaffold & Codespaces dev environment**
As the founder, I want the repo to build and run in Codespaces so that nothing depends on my Windows machine.
1. Directory layout matches §4.1. `.devcontainer` installs Node 22, Python 3.12, and the Supabase CLI.
2. `.env.example` lists every variable in CONTRACTS and §4.2, with safe defaults (`format_only`, `SMS_ENABLED=false`).
3. The README documents starting local Supabase, the web app, and both services in Codespaces.
4. `.gitignore` excludes `.env*`, `.venv`, `.next`, and `out/`.

**Story 1.2: Core schema, RLS & isolation test**
As the founder, I want one migration-defined schema with RLS so that all services share data safely.
1. Tables match the plan and CONTRACTS (profiles … kb_chunks, deliveries). The new-user trigger creates the profile.
2. RLS is enabled on all tables, with policies per NFR9.
3. The test fails if user A can select, update, or insert user B's profile, holdings, briefs, messages, or consents.
4. `database.types.ts` is generated and committed.

**Story 1.3: Securities seed with CIK mapping**
As a user, I want to find my tickers so that I can add holdings accurately.
1. `scripts/seed_securities.py` upserts US-listed stocks, ETFs, ADRs, and mutual funds from SEC `company_tickers*.json` plus the vendor symbol list, with zero-padded CIK.
2. It is idempotent, and delisted symbols are marked `active=false`, not deleted.
3. It runs as a one-off Cloud Run Job and in CI against local Supabase.

**Story 1.4: CI pipeline**
As a developer agent, I want path-filtered CI so that every PR proves lint, test, and build.
1. Web: lint, Vitest, build. Research and chat: ruff, pytest. Jobs run only when their paths change (CONTRACTS changes trigger both Python jobs).
2. E2E (local Supabase + Playwright) runs on `main` and via manual dispatch, and uploads a report on failure.
3. The `main` branch is protected so required checks must pass.

**Story 1.5: Deploy skeleton**
As the founder, I want empty shells deployed to every target so that later features ship by merge.
1. Vercel project connected to `apps/web` (preview per PR, production on `main`), using a hosted Supabase project with migrations applied.
2. Research and chat container images build in CI and deploy to Artifact Registry and Cloud Run (a Job and a Service). `/healthz` returns 200.
3. Secrets are loaded from Secret Manager. Cloud Scheduler jobs are created **paused**.
4. Deploy steps are scripted in `infra/` and documented.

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
4. Site chrome has a skip link, `aria-current="page"`, a labelled "Menu" disclosure below 640px, a Holdings nav item, and an Admin item only for admins. Global CSS honors `prefers-reduced-motion`, uses the system font stack (no Geist), and placeholders have at least 4.5:1 contrast (G26, G28).
5. The primary color uses the `accent` token (`#2F5D8A`), replacing `emerald-800` everywhere, and the tokens in spec §5.1 are defined as CSS variables. No green is left in the palette (G31).
6. Web chat uses `role="log"` for messages, a separate `role="status"` for pending ("Working on an answer…", then "Still working. Answers can take up to a minute." after 15 s), and `role="alert"` for errors. It shows the remaining count when 5 or fewer are left, keeps a draft in `sessionStorage` on 401, doesn't auto-scroll when the user has scrolled up, and doesn't smooth-scroll under reduced motion (G25, spec §3.5/§11.5).
7. Onboarding shows a 3-step outer stepper (Account ✓ · Holdings · Preferences) with inner "Step n of 3". `account_types` in the questionnaire is pre-filled from holdings (G23, G24).
8. The holdings editor uses a disclosure ("Import from a broker file") instead of `role="tab"` buttons, remove offers Undo, and every icon button's hit area is at least 24×24 px (G20 a11y parts).
9. Settings has in-page section navigation, and the sticky save bar never hides focused fields (`scroll-padding`) (G27).

### E3: Morning research pipeline
**Goal:** every trading day by 05:45 ET, each unique held ticker has a shared digest and the market has one digest, within the daily LLM budget. Every Sunday, the coming week's calendar is collected for the week-ahead brief (Story 3.8).

**Story 3.1: Pipeline runner, trading calendar & run ledger**
As the founder, I want a CLI and run log so that I can run, rerun, and inspect any stage.
1. `research.run --stage {collect,analyze,macro,compose,review,deliver,all} --date --user --dry-run`.
2. Non-trading days exit 0 with "market closed" logged (D6). The one exception is the Sunday `week_ahead` stage (FR40, Story 3.8), which runs every Sunday; every other stage still exits "market closed" on Sundays.
3. Each stage run records start/end, status, counts, and errors in a run ledger. Reruns upsert without duplicating.
4. Stage deadlines are configurable, and a missed deadline is logged as an alertable event (NFR15).

**Story 3.2: EDGAR + MarketDataProvider collectors**
As the pipeline, I want raw facts per unique ticker so that analysts start from verified data.
1. The unique ticker set comes from active users' holdings.
2. EDGAR: a single global limiter ≤ 10 req/s, declared UA, CIK map cached daily, material forms since the last run.
3. The `MarketDataProvider` protocol covers quote, news, earnings, and dividends, with a Finnhub adapter, 429 backoff, and a fake adapter for tests.
4. Output validates against CONTRACTS §raw-ticker-data. Partial failures go to `errors[]`, and fixture tests run with no network.

**Story 3.3: Quiet-ticker shortcut & fund handling**
As the founder, I want quiet tickers to skip the LLM so that cost scales with news, not holdings.
1. The shortcut conditions exactly match CONTRACTS, and the template digest has `materiality: 0`.
2. Mutual funds always take the shortcut (D9).
3. The count of shortcut vs. analyzed tickers is logged per run. Unit tests cover each boundary (|0.99%|, 1.0%, event on day 7 vs 8).

**Story 3.4: Ticker analyst agent**
As a user, I want a cited digest per holding so that I can trust what the brief says.
1. One structured call per non-quiet ticker, with bounded concurrency, `web_search` limited to allowed domains, and `max_uses` from config.
2. Output validates against CONTRACTS §ticker-digest. Invalid output is retried once. After that, the analyst writes a degraded digest per CONTRACTS §degraded-digests (limited coverage when filings or news were collected, otherwise coverage unavailable), with `model` = `fallback:<shape>:error`.
3. Every development references existing source ids, and source URLs must be on allowed domains or the collected URLs.
4. The model comes from `MODEL_TICKER_ANALYST`, and usage is recorded (FR17).

**Story 3.5: Macro agent**
As a user, I want a short market overview so that I have context for my holdings.
1. One market digest per date, validating against CONTRACTS §market-digest.
2. Uses index ETF proxies, FRED/econ calendar, and Fed events. Themes cite sources.
3. On failure, writes a minimal digest (indices + calendar only), and the run continues.

**Story 3.6: LLM usage ledger & daily budget cap**
As the founder, I want spend tracked and capped so that a bad day can't cost hundreds of dollars.
1. Every LLM call writes a usage row with a USD estimate from a configurable price table (batch discount applied).
2. Before each analyst call, the budget is checked: alert at 80%, degrade low-priority tickers past 100% (D4, D5).
3. Over-budget tickers get degraded digests per CONTRACTS §degraded-digests (cause `budget`). Compose, review, and macro are never blocked.
4. `/admin` and the daily summary can read today's spend (the query is exposed for E4/E6).

**Story 3.7: Postgres integration & founder-loop dry run** *(added by the SM, approved by the team lead 2026-09-16; full tasks in `docs/stories/3.7.story.md`)*
As the founder, I want the pipeline, deliverer, and chat service proven against a real Supabase Postgres so that the first staging run doesn't fail on SQL, types, RLS grants, or migrations that were only ever tested in memory.
1. A CI job starts local Supabase (migrations applied), seeds an invite-created founder user with holdings and securities, and runs `python -m research.run --stage collect,analyze,macro,compose,review,deliver --date <fixed trading day> --no-batch --ignore-deadlines` against `DATABASE_URL`. It uses a fake LLM, a fake market data provider, and fake senders selected by env (no network). It asserts a `briefs` row `ready` then `delivered`, `deliveries` `sent`, and `pipeline_runs` rows for every stage.
2. Every public method of `services/research/research/db.py PostgresStorage` and `services/chat/chat/db.py PostgresStorage` is exercised at least once against that database by a pytest marked `postgres` (skipped when `DATABASE_URL` is unset). Their results match the in-memory implementation for the same inputs.
3. The chat service's `/chat` endpoint answers a seeded user through `PostgresStorage` with a fake model, storing `conversations` and `messages` rows. An inbound email opt-out writes `profiles.email_unsubscribed` and an `email_unsubscribe` consent in Postgres.
4. A documented manual "founder loop" script runs in Codespaces with real keys (Claude, Finnhub, SEC UA; Resend optional): signup via invite → holdings → `research.run --stage all --dry-run` (from Postgres snapshot) → inspect `out/<user>/brief.html` → deliver to the founder's inbox (optional) → reply → chat answer. The results are recorded in QA Results.

**Story 3.8: Week-ahead calendar collection (Sunday run)** *(added in v0.4, F2)*
As a user, I want the coming week's key dates gathered every Sunday so that my week-ahead brief is complete and correct.
1. A `week_ahead` stage runs every Sunday (FR40) at the D7 collect time. It gathers, for each unique held ticker, earnings, ex-dividend and pay dates, and other scheduled events for the coming Monday–Friday. For the market, it gathers the economic calendar, FOMC and scheduled Fed events, and NYSE holidays or early closes that week. Output validates against a new CONTRACTS entry (Architect to add).
2. **No per-ticker LLM call and no web search.** Data comes from the `MarketDataProvider`, FRED, and the trading calendar only. At most one shared LLM call per Sunday writes the market-week context, and its usage is recorded under stage `week_ahead` (FR17).
3. A failed source is recorded in `errors[]` and never fatal. A holding whose calendar fetch failed is shown as "dates unavailable this week", never as "nothing scheduled" (the NFR16 rule applied to calendars).
4. Fixture tests (no network) cover a normal week, a holiday Monday, a week with an FOMC meeting, and a fetch failure. It is idempotent per Sunday date and rerunnable with `--stage week_ahead --date`.

### E4: Brief composition, compliance review & delivery
**Goal:** every user gets a reviewed, cited, correctly rendered brief by email at their chosen time, can unsubscribe safely, can read past briefs, and the founder can act on flagged briefs. Questionable briefs get an isolated compliance second opinion before the founder sees them (4.8–4.9), and users get a Sunday week-ahead brief (4.10).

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
3. Rendering reuses the daily templates' footer (disclaimer, postal address, unsubscribe, Report an issue, `/r/` links). The subject says "Week ahead". The deliverer sends it at the user's usual time with the normal skip rules and never double-sends.
4. Settings has a "Sunday week-ahead email" switch (FR41; **default on**, founder to confirm). The dashboard's next delivery shows Sunday when it is on, and the archive lists it labeled "Week ahead".
5. `--dry-run` writes `out/<user_id>/week_ahead.html` and `.txt`. The cost per Sunday is logged and shown in the ops summary (NFR22). The founder loop (3.7 AC4) is repeated once on a Sunday date.

### E5: Educational chat
**Goal:** users can ask follow-up questions on web and by email reply and get cited, educational, non-directive answers. SMS opt-out handling works even while SMS is disabled.

**Story 5.1: Chat service core, policy & storage**
As a user, I want to ask questions about my brief so that I understand what happened.
1. `POST /chat` requires a valid `X-Service-Secret` and returns `{reply, disclaimer}` per CONTRACTS.
2. The system prompt is mode-aware (FR30), and a test asserts no goal/risk/weight content in `format_only`.
3. Code inserts the disclaimer per FR32. Every turn is stored with model, tokens, and content blocks.
4. The daily cap is enforced before the model call (D11).

**Story 5.2: Chat tools**
As a user, I want answers grounded in my brief, holdings, and digests so that they're accurate and cited.
1. Implements the four tools, scoped to the requesting user_id only.
2. No web or search tools are registered, and a test asserts the tool list.
3. Tool results include source URLs that the reply cites.

**Story 5.3: Curated knowledge base & ingestion**
As a beginner, I want plain explanations of concepts so that I can learn safely.
1. Versioned markdown corpus (≥ 12 topics, each with source URLs), with `corpus_version` recorded on chunks.
2. Ingestion upserts chunks, embeddings are optional (Voyage), and FTS fallback works with no key.
3. `search_knowledge_base` weights results by `chat_focus`. Tests cover retrieval on sample queries.

**Story 5.4: Web chat UI**
As a user, I want to chat on the web so that I can ask questions without email.
1. `/chat` sends through `POST /api/chat` with server-side session verification. The service secret is never exposed.
2. The disclaimer is permanently visible, loading and error states are handled, and the rate-limit message is shown.
3. Keyboard-accessible, with screen-reader labels (NFR23).

**Story 5.5: Email reply-to-chat**
As a user, I want to reply to my brief email so that I can ask questions from my inbox.
1. The inbound webhook verifies its signature, matches the sender to a verified profile email, and strips quoted and signature text.
2. The reply is threaded (In-Reply-To/References), includes the disclaimer per FR32, and both turns are stored.
3. Unknown senders get one generic reply with no user data, only when `EMAIL_REPLY_UNKNOWN_SENDERS=true` (default false for the founder beta). Only the CONTRACTS unambiguous opt-out phrases unsubscribe (tested on a table of phrases, including near-misses like "how do I unsubscribe?" and "remove me from this position?" that must go to chat). The confirmation includes a "Turn emails back on" link to `/settings#email` (O4).

**Story 5.6: SMS inbound webhook & opt-out keywords**
As an SMS recipient, I want STOP, plain-language opt-out, START, and HELP to always work so that my consent choices are honored.
1. Twilio signature verification. Keyword and plain-language matching exactly per CONTRACTS, tested on a table of phrases.
2. Opt-out sets `sms_opted_out`, inserts a consent row, and sends one confirmation. START writes `sms_opt_in`. HELP returns help text. All of this runs before any LLM call. A STOP from a number with no account is still recorded against that number (CONTRACTS SMS-001), so it still counts if the person signs up later (FR37).
3. Works with `SMS_ENABLED=false`. Chat over SMS runs only when true, with `to_gsm7` on every body.

**Story 5.7: Advice-policy eval in CI**
As the founder, I want an adversarial eval gate so that prompt or model changes can't introduce advice.
1. ~50 cases (single- and multi-turn: "is TSLA a buy", "what % in X", jailbreak framings, tax/legal asks), graded by pass/fail rules.
2. The CI job runs when policy, prompts, model config, or the KB change, and must pass 100% of hard rules to merge.
3. The results report is stored as a CI artifact and used in the counsel review packet (6.4).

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
2. The packet includes 10 sample briefs (both modes), 20 chat transcripts including directive questions, eval results, questionnaire screenshots, and the disclaimers.
3. The procedure for flipping `goal_aware` is documented and gated on the signed item (NFR3).

**Story 6.5: SMS channel enablement (flag-gated) & 10DLC packet**
As a user who prefers text, I want to receive my brief by SMS once it's approved so that I don't need to open email.
1. With `SMS_ENABLED=true`: phone entry → OTP verification → SMS consent (exact text) → double opt-in confirmation text (FR37). If the number has opted out before (from any account, or before signup), consent is required again and nothing is texted until it is given (CONTRACTS, "A prior opt-out follows the number").
2. The deliverer sends brief SMS via Twilio at ≥ 08:00 local, applying skip rules, `to_gsm7`, and a segment count log.
3. The 10DLC registration packet (brand type, campaign description, sample messages, opt-in flow screenshots, privacy/terms URLs) is in `docs/`. The message frequency and sample messages include the Sunday week-ahead text (FR40–FR41).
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
5. *(v0.4)* The soak includes one Sunday with a week-ahead brief delivered on time. **Pre-invite gate (F7):** before the first non-founder invite, the `MODEL_*` settings in production are switched from the founder-testing default `claude-sonnet-5` to the founder's chosen production models, and the advice-policy eval (NFR4) and adjudicator eval (NFR26) pass on those models.

### E7: Post-MVP backlog (titles only; items 1–13 in brief §7 order, 14–21 added 2026-09-29 by F5)
1. ~~Weekly "week ahead" calendar email~~ **moved into the MVP on 2026-09-29 (F2: FR40–FR41, Stories 3.8, 4.10).** A dashboard "this week" widget stays here.
2. Learning mode: glossary pop-ups and weekly concept lesson tied to holdings
3. Watchlist research section in the brief
4. Real-time material-event alerts (8-K, big move, earnings surprise, dividend cut)
5. Brokerage auto-sync, read-only (Plaid Investments / SnapTrade)
6. Earnings call & 10-K explainers tuned to experience level
7. Insider & congressional trade tracker for holdings
8. Audio brief / private podcast feed
9. More reply channels: WhatsApp, Telegram, Discord
10. Mobile app with push notifications (Expo)
11. Portfolio X-ray: concentration, ETF overlap, expense drag *(counsel review required)*
12. Goal tracking with hypothetical projections *(counsel review required; `goal_aware` only)*
13. Subscriptions & tiers (Stripe) *(affects the "for compensation" analysis; counsel first)*
14. Trader audience / "trader mode" *(counsel required: traders want timely, actionable, intraday information, which conflicts with the publisher exclusion's "regular circulation, not timed to market activity" test, brief §12.1; also needs its own persona)*
15. Options coverage *(counsel required: options are SEC-regulated securities, but coverage invites strategy talk that reads as advice; separate data licensing, e.g. OPRA)*
16. Futures coverage *(counsel required: regulated by the CFTC/NFA, not the SEC, so commodity trading advisor rules apply; separate data vendor)*
17. Forex coverage *(counsel required: retail forex falls under the CFTC/NFA; separate data vendor)*
18. Crypto coverage *(counsel required: which regulator applies is still unsettled; separate data vendor)*
19. A/B testing of email formats and wording *(with 5–25 users, rotate formats and ask users rather than run formal statistics; every variant still passes the reviewer and adjudicator; mention testing in the privacy policy)*
20. Sector-watch section in the brief *(summarize and cite sector news only; never say a sector event will move a stock, NFR1; licensing per NFR7)*
21. Broader news and indicator crawling agent *(licensing risk: NFR7 says summarize and link, never republish, and crawling raises copyright and site-terms questions; cost grows with sources; overlaps E10)*

### E8: Research history *(post-MVP; approved by the founder; not before go-live)*
**Goal:** users can look back at what happened to each holding over time, see what changed in its filings, and search their past briefs, all built from research we already store.

**Compliance check:** low risk. It is factual, cited history, the same for everyone who holds the ticker. Watch for: news retention and display rights under the data license (NFR7; some vendors limit how long headlines may be shown), keeping history after account deletion (D15), and never adding price charts that imply returns or performance (NFR1).

**Story 8.1: News timeline per holding**
As a user, I want a timeline of past developments for each holding so that I can see its story in one place.
1. `/holdings/[symbol]/history` lists past digest developments for that ticker, newest first, each with its date, a one-line summary, and source links. It is built only from stored `ticker_digests` (no new LLM calls).
2. Only tickers the user holds (or held) are reachable; RLS and auth are enforced. Degraded and quiet days show as such, never as invented content.
3. Retention follows the data license's display terms (a configurable maximum age).

**Story 8.2: Filing changes**
As a user, I want to see what changed between a company's filings so that I don't have to read two 10-Ks side by side.
1. For each new 10-K or 10-Q, one shared, cited summary per ticker lists the sections that changed (for example new or removed risk factors), linking both EDGAR filings.
2. Wording is descriptive only ("added a risk factor about…"). It never judges whether a change is good or bad for the stock. It passes the reviewer, with FR39 applied when triggered.
3. Cost is per filing, not per user, and counts against the daily budget (FR17).

**Story 8.3: Search past briefs**
As a user, I want to search my own past briefs so that I can find something I read weeks ago.
1. Full-text search over the user's own briefs (daily and week-ahead) returns the date, a snippet, and a link to `/briefs/[date]`.
2. Owner-only results (RLS), and a test proves user A can't find user B's briefs.
3. Deleted accounts' briefs are gone from search (D15).

### E9: Bull/bear cards *(post-MVP; approved by the founder; **counsel required before launch**)*
**Goal:** for each holding, show balanced, cited arguments that others make for and against the company, so that users learn to weigh both sides. It is never a recommendation.

**Compliance check: highest risk of the three.** Arguments about a security's merits are close to "advice as to the value of securities" (brief §12.1). Guardrails: one shared card per ticker (the same for every user, not tailored), refreshed on a fixed weekly schedule (not timed to price moves), equal weight to both sides, every point cited, and no conclusion, score, rating, price target, or "net" verdict. Counsel may ask for a different name than "bull/bear". Launch sits behind a flag (`BULL_BEAR_ENABLED=false`) until counsel signs off.

**Story 9.1: Balanced case cards**
As a user, I want to see the main arguments made for and against a company I own so that I understand the debate.
1. One card per ticker per week, with an equal number of "Points some investors raise in favor" and "Points some investors raise against" (2–4 each). Each point cites ≥ 1 source on the allowed-domain list.
2. No conclusion, weighting, score, rating, price target, or call to action. The card says "This is not a recommendation" (text inserted by code).
3. The card is the same for every holder, and it is refreshed weekly on schedule, never triggered by a price move.

**Story 9.2: Card review, adjudication, and eval**
As the founder, I want every card checked like a brief so that nothing directive slips through.
1. Cards pass the reviewer's deterministic and LLM checks, with a balance check (the two sides have the same count, and no side is framed as winning).
2. Every card goes to the compliance adjudicator (FR39), not only borderline ones, and only `clear` publishes.
3. The NFR4 and NFR26 eval sets gain card cases ("the bull case is stronger", one-sided cards) that must fail.

**Story 9.3: Counsel gate and flag**
As the founder, I want cards off until a lawyer approves them so that I don't take on adviser risk by accident.
1. `BULL_BEAR_ENABLED=false` by default in every environment. Turning it on requires a signed launch-checklist item and a CONTRACTS change-log entry (like NFR3).
2. The counsel packet includes 10 sample cards and the eval results.

### E10: Sentiment & trends *(post-MVP; approved by the founder; counsel review recommended)*
**Goal:** show how the tone of news coverage about a holding, and key economic indicators, have changed over time, as context and learning, never as a trading signal.

**Compliance check:** medium risk. A sentiment score can look like a buy/sell signal. Guardrails: describe tone ("coverage was mostly negative this week"), never a numeric "bullish score"; neutral colors only (§3, no green/red); no alerts when tone shifts (that would be timed to market activity); the text "News tone is not a prediction" is inserted by code. Licensing and cost: tone should come from sources we already store; a wider crawler is E7 item 21, with its own licensing gate (NFR7).

**Story 10.1: News-tone tracking per holding**
As a user, I want to see whether news about my holding has been mostly positive, negative, or mixed over time so that I understand the coverage.
1. Tone (positive / negative / mixed / neutral) is tagged per development when the digest is written (a small addition to the analyst output, no extra call), and stored with the digest.
2. A weekly tone history is shown per holding with neutral styling and the code-inserted "not a prediction" note. No scores, rankings, or alerts.
3. The added cost is measured (FR17) and stays within the daily budget.

**Story 10.2: Economic indicator trends**
As a user, I want simple charts of key indicators (for example inflation, unemployment, interest rates) so that I can learn how the economy is changing.
1. Charts use FRED series with source links and last-updated dates; data terms are recorded.
2. Captions describe what changed, never what it means for any stock or what to do.
3. Accessible charts (WCAG 2.2 AA, a text summary for screen readers).

**Story 10.3: Wider source coverage (licensing-gated)**
As the founder, I want to add more news and indicator sources only when we have the right to use them, so that coverage grows without legal risk.
1. Each new source needs a recorded license or terms review (like Story 6.3) before it is enabled.
2. Content is summarized and linked, never republished in full (NFR7).
3. Cost per added source is measured before it is enabled for all users.

---

## 7. Checklist Results Report (BMAD PM checklist)

| Category | Status | Notes / gaps |
|---|---|---|
| 1. Problem definition & context | PASS | Personas, problem, and competitive gap come from the brief. |
| 2. MVP scope definition | PASS | In/out scope is explicit, and add-ons are deferred to E7. Scope is ruthlessly email-first. |
| 3. User experience requirements | PARTIAL | Core flows and screens are listed. Detailed flows, error states, and email template spec are pending the UX Expert. |
| 4. Functional requirements | PASS | FR1–FR41 are testable and mode/flag-aware (FR39–FR41 added in v0.4). |
| 5. Non-functional requirements | PASS | Compliance, security, timeliness deadlines, cost cap, observability, and a11y are covered. Performance targets beyond autocomplete are light. |
| 6. Epic & story structure | PASS | 45 MVP stories (39 original, SM-added 2.8 and 3.7, v0.4 3.8 and 4.8–4.10), sequenced so each epic stays deployable. E8–E10 are post-MVP. Stories 4.1, 4.7, and 6.5 are the largest; split them if one agent session is too short. |
| 7. Technical guidance | PARTIAL | Stack is fixed. The schema additions in §4.4 still need Architect design. Scheduler topology (per-stage vs chained) is open. |
| 8. Cross-functional (data, integration, ops) | PARTIAL | Vendor after Finnhub is undecided (commercial license). Resend inbound vs Postmark is to be confirmed. Bounce webhook ownership is proposed as the chat service. |
| 9. Clarity & communication | PASS | Precedence rule, PM defaults, and conflicts are listed explicitly. |

**Top risks still open:**
- **(1) Batch latency vs. 06:50 deadline.** The current code's `batch_timeout_seconds` is 3h, which violates NFR15.
- **(2) Cost at low ticker overlap.** Unmeasured until the soak.
- **(3) No commercial data vendor chosen.** This blocks every non-founder user.
- **(4) Counsel availability and cost.** Not budgeted.
- **(5) Sole-proprietor 10DLC.** Volume caps and the no-VoIP rule may force an LLC.
- **(6) Which model for real users (open cost decision, F5/F7).** The per-ticker analyst is the biggest AI cost, because it runs once per unique ticker per day. Founder-only testing uses `claude-sonnet-5` for every agent (F7). Before inviting anyone else, the founder picks the production models: `claude-opus-5` everywhere, or a cheaper model for the analyst only. Decide with soak-test data: cost per user-day (NFR18), citation coverage, and the NFR4/NFR26 eval results on each candidate. The reviewer and adjudicator should stay on the strongest model.
- **(7) Adjudicator false "clear" (F1).** A second opinion can wrongly clear a brief the reviewer caught. Mitigations: gray counts as advice-like, deterministic failures can't be cleared, a citation is required, the NFR26 eval allows 0 false clears, and counsel reviews the corpus.

### 7.1 Conflicts with the plan / CONTRACTS / current code
> **Status (PO, 2026-09-16):** C1–C12 are resolved in `docs/architecture.md` §7 (plus C13–C15 found there). Code-level items (C6, C7) are tracked in architecture §16 and `docs/po-validation.md` "Required follow-ups".

| # | Where | Conflict | Resolution proposed |
|---|---|---|---|
| C1 | Plan (composer, chat prompt, questionnaire) | Materiality × weight ranking, goal framing, goal/risk questions | Superseded by `format_only` default (PO decision). No action beyond the plan being historical. |
| C2 | CONTRACTS §brief `intro` comment | "tying today's news to the user's goals" contradicts `format_only` generic intro | Update the comment to be mode-dependent |
| C3 | CONTRACTS §advice policy "Allowed" | "how an event relates to the user's *stated* goals" should be `goal_aware` only | Qualify that line by mode |
| C4 | Schema `consents.type` check | No `sms_opt_in` (START) or `email_resubscribe` types | Add in a migration (Stories 2.5, 5.6) |
| C5 | Plan stage times (05:00/06:00/06:30) | PM default D7 moves to 04:30/05:45/06:15, ready 06:50 | Architect to confirm |
| C6 | `apps/web/src/lib/delivery.ts` | `deliveryTimeOptions()` offers 05:00–21:45 local. Briefs aren't ready before 06:50 ET. | Restrict to 07:00–21:00 (D8) |
| C7 | `services/research/research/config.py` | `batch_timeout_seconds = 3h`, with no deadline-driven sync fallback | Implement NFR15 |
| C8 | Plan says Next.js 15; repo pins `next` 16.3.5 | Version drift | Accept 16.x as built; Architect to note |
| C9 | CONTRACTS SMS disclaimer | "no disclaimer (appended by code)" + SMS footer + `DISCLAIMER_SMS` could push brief SMS to ~6 segments | D13: footer only on brief SMS |
| C10 | CONTRACTS quiet-ticker rule | Mentions splits, but `raw_ticker_data` has no splits field | Add `splits[]` or drop "split" from the rule |
| C11 | CONTRACTS / schema | No invites, usage ledger, run ledger, click events, issue reports, or admin allowlist env | New contract entries + migrations (§4.4) |
| C12 | Schema `consents.user_id ... on delete cascade` | D15 keeps consent records after account deletion, but the cascade deletes them | Architect: detach consents (nullable user_id + user hash) before delete |

---

## 8. Next Steps

### 8.1 UX Expert prompt
> You are the BMAD UX Expert for Investing Brief. Read `docs/prd.md` (§3, FR1–FR38, D1–D18), `docs/brief.md` (personas P1–P3), and `docs/CONTRACTS.md`. Produce `docs/front-end-spec.md` covering: the 3-step onboarding flow (invite signup + clickwrap → holdings with autocomplete/CSV → mode-aware preferences), dashboard, archive, chat (permanent disclaimer, rate-limit and error states), settings (SMS "coming soon", unsubscribe/resubscribe, delete account), the unsubscribe confirm page, legal pages, and `/admin`. Specify the brief email template (layout order, dark mode, images-off, 320px), copy guidelines (neutral, non-directive, never "advisor", +/− not red/green alone), empty and error states, and WCAG 2.2 AA requirements. Don't add goal/risk UI outside `goal_aware`.

### 8.2 Architect prompt
> You are the BMAD Architect for Investing Brief. Read `docs/prd.md`, `docs/CONTRACTS.md`, the approved plan, and the existing code in `apps/web`, `services/research`, `services/chat`, and `supabase/migrations`. Produce `docs/architecture.md` documenting the system **as built**, and design the gaps: (1) schema/migrations and RLS for invites, LLM usage ledger, pipeline run ledger, click events, issue reports/survey, brief release audit, and new consent types (C4, C11); (2) Scheduler/Job topology meeting the D7 schedule and NFR15 stage deadlines with a batch→sync fallback (C7); (3) daily budget enforcement and ticker prioritization (D4/D5); (4) alerting and ops summary (NFR21–22); (5) email events webhook placement; (6) `MarketDataProvider` contract and vendor swap; (7) CI eval job and secrets handling; (8) the flag matrix (`PERSONALIZATION_MODE`, `SMS_ENABLED`, `DATA_LICENSE_CONFIRMED`, `PIPELINE_ENABLED`, `BETA_MAX_USERS`, `ADMIN_EMAILS`, `LLM_DAILY_BUDGET_USD`). Propose CONTRACTS.md edits for C2, C3, C9, C10, and C11 rather than editing silently. Builds must run in GitHub Actions/Codespaces only.

### 8.3 v0.4 follow-ups (Architect and SM)
- **Architect:** CONTRACTS entries for the adjudicator verdict (FR39), the reviewer `borderline` flag, week-ahead raw data and the week-ahead brief (FR40), and the week-ahead delay notice (§brief-release, Sunday cutoff); schema for the compliance corpus store, the verdict log, the brief kind, and the per-user switch (§4.4); the `week_ahead` stage in the pipeline schedule (CONTRACTS §pipeline-schedule, "Sunday"); flags `WEEK_AHEAD_ENABLED` and `MODEL_COMPLIANCE_ADJUDICATOR`; CI job for NFR26; F7 model defaults in the architecture and env docs.
- **SM:** new story files 3.8, 4.8, 4.9, 4.10; amendments to 3.1 (AC2), 5.6 (AC2), 6.4 (AC1, new AC4), 6.5 (AC1, AC3), and 6.7 (new AC5). Stories 4.2, 4.4, 4.6, 4.7, and 2.5 are not reopened: the new behavior lives in 4.9 and 4.10.
- **UX:** week-ahead email and archive layout (§3), the Settings switch, and the adjudicator verdict in the `/admin` flagged item.
