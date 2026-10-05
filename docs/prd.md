# Investing Brief: Product Requirements Document (PRD)

> BMAD PM output. Author: PM ("John"). Date: 2026-10-04. Status: v0.7.3, founder decisions F1–F7 (2026-09-29), F8–F9 (2026-09-30), F10–F14 (2026-10-01), F15–F20 (2026-10-02), F21–F25 (2026-10-03) and F26–F27 (2026-10-04) applied (§1.3.2); re-sharded by the PO ("Sarah").
> Inputs: `docs/brief.md` (Analyst), the approved plan (`~/.claude/plans/i-would-like-to-inherited-patterson.md`), `docs/CONTRACTS.md`, the product owner's decisions made after the brief, the founder's PRD review notes of 2026-09-29, the founder's decisions of 2026-09-30 (one-way email; four-section research with importance ratings), the founder's decisions of 2026-10-01 and 2026-10-02, the founder's growth and feature decisions of 2026-10-03 with the competitor research of the same date, and the founder's web-first decision of 2026-10-04 (relayed by the team lead).
> **Name:** "Investing Brief" is a working description of the product, not its brand name. The brand is undecided (F14), so nothing users or the public see should present "Investing Brief" as the brand.
> **Precedence when documents disagree:** product-owner decisions (§1.3, §1.3.2) > adopted overrides (§1.3.1) > `docs/CONTRACTS.md` > this PRD > the plan. Section 7.1 lists every known conflict.
> Items tagged **PM decision (default)** are my calls on open questions. §1.4 collects them in one table. The founder reviewed D1–D18 on 2026-09-29 (§1.3.2, F4) and D19–D21 on 2026-10-01 (F10–F12). D22–D23 are new in v0.7 (founder to confirm).
> **New reader? Start with §1.0**, a plain-English summary.
> **Sharded copy for the Scrum Master:** `docs/prd/` (one file per epic). This file stays the source; re-shard after edits. PO validation: `docs/po-validation.md`.

---

## 1. Goals and Background Context

### 1.0 Plain-English summary for the founder
*This section explains the PRD in everyday words. The formal sections below are the rules the team builds from. If this summary and a formal section ever disagree, the formal section wins; tell the PM so the summary can be fixed.*

**What the product does in the MVP**
- *(F26)* **The product is the website.** Every trading day, each user's brief about the stocks and funds they own is ready on the site: the dashboard, the full brief page, the archive of past briefs, and the chat. Email and text messages are optional ways to be told it's ready.
- Users can also get one short email each trading day. It is a teaser: a few sentences on what happened overnight and a link to the full brief on the website. The email can't be replied to (F8).
- On the website, the full brief covers each holding in the same four sections, always in this order: **Company** (company news and key figures such as P/E and earnings per share), **Sector & industry**, **Macro & policy** (the economy, the Fed and government policy, only with a stated link to the company), and **Market commentary** (what other publications and analysts said, always credited to them). A section with nothing new says "Nothing new". Every news item carries an "Importance 1–5" label that says how big the news is for the company, never whether the price will go up or down (F9). For now, Market commentary says "This part of the brief is coming soon." for everyone, you included, and nothing is gathered for it (F11).
- The email's links go straight to the website for now; counting clicks waits until click tracking is built (F15). The email has no "Report an issue" link until that page exists (F16).
- Every Sunday, users also get a short "week ahead" email. It lists the dates that matter this week: earnings, dividends, economic reports and Fed meetings. Users can turn it off.
- Users ask questions on the website's chat page (and later by text message, once texts are switched on). The chat teaches. It never tells anyone what to buy or sell.
- The beta is free and invite-only, for up to 25 people. Email is the first notification channel to launch; text messages are built but switched off.
- Before anything is sent, an automatic checker reads each brief for advice-like wording. If it looks risky, a second, separate checker looks again, using a small library of legal documents about what counts as advice. If either checker is unsure, the brief is held for you.

**What is left out on purpose, and why**
- **Advice of any kind.** No "buy", "sell", price targets or predictions. Giving advice could make us an unregistered investment adviser, which is illegal without registration.
- **Using people's goals or risk level.** The questionnaire only changes the format (length, tone). Tailoring to goals is built but off until a securities lawyer says yes.
- **Other users besides you.** Nobody else can be invited until we buy a proper market-data license and a lawyer reviews the product.
- **Traders, options, futures, forex and crypto.** Each raises its own legal and data questions. They are on the later list (E7). (Options measures such as "gamma" are left out for the same reason.)
- **Text messages.** Sending texts needs a carrier registration (10DLC) that may need a company. The code is ready; the switch stays off.
- **Replying to emails.** Emails are one-way (F8). Questions go to the web chat. Replies will only exist for text messages later (STOP, HELP and chat by text).
- **Market commentary, for everyone, until a lawyer approves it.** The fourth section (other publications' and analysts' views) shows "This part of the brief is coming soon." to every reader, you included, and nothing is collected or researched for it, so it costs no AI money (F11, replacing the v0.5 "founder only" rule). You may later swap this section for a different category.
- **Posts by well-known investors on social media.** They need a paid data feed and each platform's permission. Later list (E7).
- **Real-time alerts, A/B tests of email wording, a separate sector-watch section, a broad web crawler.** Later list (E7). Reasons are noted next to each. (Sector news about the companies you own *is* in the MVP, inside each holding's "Sector & industry" section, F9.)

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
- **D12:** *(Replaced by F8.)* ~~Replying "unsubscribe me" to an email stops the emails.~~ Emails can't be replied to any more, so the unsubscribe link is the way out.
- **D13:** A text-message brief carries a short "not advice" footer, so it stays within 5 text segments.
- **D14:** You need a PO box or virtual mailbox before emailing anyone else, because the law requires a postal address in every email. Don't use your home address.
- **D15:** Users can delete their account themselves. We keep only proof of their opt-outs and cost totals without their name. Ask a lawyer to confirm.
- **D16:** We count clicks through our own links and archive page views. We don't use hidden tracking pixels. *(Paused by F15: until click tracking is built in Story 4.6, email links go straight to the site and no clicks are counted.)*
- **D17:** Every brief has a "Report an issue" link, and reports are emailed to you. *(Paused for emails by F16 until the report page exists, Story 4.6.)*
- **D18:** Only email addresses on a fixed list can open the admin page.

**PM defaults from v0.5 (D19–D21), decided by you on 2026-10-01**
- **D19:** *(Confirmed, F10.)* Big economy or Fed news on its own doesn't trigger a full write-up for every quiet stock. It is already in the market overview; a holding's "Macro & policy" section is filled only when the holding is being written up anyway. This keeps the AI bill from jumping every day.
- **D20:** *(Replaced by F11.)* ~~People who can't see "Market commentary" yet don't see the section at all.~~ Everyone, you included, sees the section with "This part of the brief is coming soon.", and nothing is gathered for it while it is switched off.
- **D21:** *(Confirmed with new wording, F12.)* On a day when the AI write-up fails and we show a short "limited coverage" summary, those items say "Unable to determine accurate importance rating" instead of guessing a number.

**The team-lead overrides (O1–O6), in one sentence each**
- **O1:** A flagged brief is held; the user gets "Today's brief is delayed for a quality check", and you can release or discard it until noon. Since 2026-09-29, a second checker looks first (F1).
- **O2:** Invite links work once, and can be tied to one email address.
- **O3:** In the default mode we don't ask how many shares people own.
- **O4:** *(Replaced by F8.)* ~~A reply that clearly says "unsubscribe me" also stops emails.~~ Emails now come from a no-reply address, and the unsubscribe link (plus the one-click unsubscribe button that mail apps show) is how people stop them. That satisfies the anti-spam law (CAN-SPAM), which requires a working way to opt out, not a reply address.
- **O5:** The brief shows the user's own holdings first, then the overall market. (Since F8 this applies to the full brief on the website and to the order of the email teaser.)
- **O6:** Emails go out between 7:00 in the morning and 9:00 at night local time; texts between 8:00 in the morning and 8:45 at night.

**Your decisions of 2026-09-29 (F1–F7, §1.3.2), in one sentence each**
- **F1:** A separate "compliance adjudicator" gives risky briefs a second look before you do. Only a clear "not advice" answer, with sources, lets a brief go out.
- **F2:** The Sunday "week ahead" email is in the MVP and on by default.
- **F3:** *(Replaced by F8 on 2026-09-30.)* Unsubscribe links stay the main way out; ~~clear "unsubscribe me" replies also still work~~.
- **F4:** You accepted the other PM defaults.
- **F5:** Traders, options, futures, forex, crypto, A/B tests, a sector-watch section and a wide crawler go on the later list. (Sector news about your own holdings is now in the MVP through F9.)
- **F6:** Three later epics are written: research history (E8), two-sided "bull/bear" cards (E9), and news tone and trends (E10).
- **F7:** While only you are testing, every AI agent uses a cheaper model (Claude Sonnet 5, about 60% less than Opus 5). Before you invite anyone else, you choose the models for real users: Opus 5 again, or a model per agent.

**Your decisions of 2026-09-30 (F8–F9, §1.3.2), in one sentence each**
- **F8:** Brief emails are one-way: they come from a no-reply address, carry a short teaser plus a link to the full brief on the website, and questions go to the web chat; replying only exists for text messages later.
- **F9:** Every holding is researched and shown in four sections in a fixed order (Company, Sector & industry, Macro & policy, Market commentary), empty sections say "Nothing new", and every news item gets an "Importance 1–5" label that measures how big the news is for the company, never a price call; ~~the commentary section is shown only to you until a lawyer approves it~~ (changed by F11: it says "coming soon" for everyone).

**Your decisions of 2026-10-01 (F10–F14, §1.3.2), in one sentence each**
- **F10:** You confirmed D19: economy or Fed news alone doesn't wake a quiet stock.
- **F11:** Market commentary shows "This part of the brief is coming soon." to every reader, you included, and while its switch (`COMMENTARY_SECTION_ENABLED`) is off nothing is collected or researched for it, so it costs no AI money; you may later replace it with a different category.
- **F12:** You confirmed D21, with the wording "Unable to determine accurate importance rating" for items that have no rating.
- **F13:** In production, the backend signs in to Claude through Anthropic's "Workload Identity Federation" from Google Cloud Run, so no Anthropic API key is stored anywhere; using Claude through Google's Vertex AI was considered and rejected, because it lacks the cheaper batch processing, has an older web search and has no automatic backup models.
- **F14:** "Investing Brief" is a working description, not the brand; the brand is undecided, so nothing outward-facing may present it as the brand name.

**Your decisions of 2026-10-02 (F15–F20, §1.3.2), in one sentence each**
- **F15:** Links in the emails go straight to the website until click tracking (Story 4.6) is built; the switch `LINK_TRACKING_ENABLED` stays off until then.
- **F16:** The "Report an issue" link is taken out of the emails until its page exists (Story 4.6).
- **F17:** Sector or industry news wakes an otherwise quiet stock only if it is rated importance 3 or higher; lower-rated sector news still appears for stocks that are being written up anyway.
- **F18:** The morning research has two soft deadlines inside its time window: the economy overview must finish by 5:05 and the sector step by 5:15 Eastern, and the economy overview now runs first.
- **F19:** Finnhub's free plan has no revenue total, so revenue (last 12 months) is worked out as market value ÷ price-to-sales and shown as approximate, or "not available" when it can't be worked out; a paid data vendor with display rights is still needed before anyone else is invited.
- **F20:** The website gets a "modern finance app" look (dark first, the Geist fonts, one accent colour, green and red only for factual price moves, neutral importance labels, clear separation between stocks, a fixed colour line for each section), built as Story 2.9.

**Your decisions of 2026-10-03 (F21–F25, §1.3.2), in one sentence each**
- **F21:** For now the goal is real users who read the brief every day, not revenue.
- **F22:** The product stays mostly free (at most a free version plus an optional paid one later); no paid plan is needed for the beta. Being free helps on the legal side, because the adviser law covers advice given "for compensation", but it doesn't remove the need for the paid market-data license before inviting others, and since you pay every user's costs, keeping the cost per user per day at or under $0.25 matters more than ever.
- **F23:** No paid ads yet. People find us through sample briefs on popular stocks (only once the data license and a lawyer allow showing them publicly), invite links that users can pass on, mentions in other people's newsletters or by creators, and a launch post (Product Hunt or Hacker News) once the product is polished. Our marketing never promises returns or sounds like advice: "Know what happened to everything you own, before the open, with sources" is the style.
- **F24:** We win on four features nobody else combines, built after the current milestone: (a) a "connecting the dots" line at the top of each brief, such as "3 of your holdings are named in today's tariff review"; (b) "learn as you read": tap any finance term on the web brief for a plain explanation at your level; (c) "what changed in filings": a cited summary of what a company changed in its annual or quarterly report; (d) the brief by text message, with questions answered by text. They are written up as a new Epic 11, plus the existing filing story (8.2).
- **F25:** The beta targets people with accounts at two or more brokers, because each broker's AI only sees its own accounts. Success means people still opening the brief four weeks in, a good weekly survey score, and a low cost per user per day (§1.6).

**Your decision of 2026-10-04 (F26, §1.3.2), in one sentence**
- **F26:** The website is the product, and email and texts are optional add-ons that tell you your brief is ready; nothing about how briefs are made or sent changes, only the wording on the site and in the email ("email-first" from Sept 16 still means email launches before texts).

**The PM's new defaults (D22–D23), in one sentence each.** Please confirm or change them.
- **D22:** Build order for the four features: (a) the connecting line first, then (b) learn as you read, because both are cheap, use the web and email we already have, carry little legal risk and give people a reason to open the brief daily; then (c) filing changes; then (d) texts, which wait for the carrier registration (10DLC) and cost a few cents per message. All four come after the first real brief to you and the beta-readiness work (Epic 6).
- **D23:** If the beta costs more than $0.25 per user per day, we cut cost in this order: a cheaper AI model for the stock research, a stricter "nothing happened" shortcut, then a cap on how many holdings each person can add. Charging money is the last resort, and a lawyer looks first (E7 item 13).

**What the competition looks like (research of 2026-10-03, §1.2):** Google Finance (free, no broker login, scheduled AI portfolio briefings, but in the app only, no email) and Schwab's free daily AI summary are the biggest threats. Brokers' AI only covers their own accounts. Nobody else puts a source on every item, rates how important it is, and uses the same fixed sections every day, and nobody sends an AI news brief by text.

**A task to start early:** registering for business texting (10DLC) takes about 10–15 days, and first you need to decide whether to register as yourself (a sole proprietor) or as a company (an LLC). See §8.6.

**Before anyone else is invited (pre-invite gates, collected in Story 6.4 AC6)**
A paid market-data license with display rights (D3, F19) · a securities lawyer's review (Story 6.4) · a PO box or virtual mailbox (D14) · the production AI models chosen (F7) · the stock research table locked so signed-in users can't read all of it (a known gap called "L1", being fixed now) · Supabase's leaked-password protection turned on · a decision on Google Cloud before its free trial ends on 2026-12-30.

### 1.1 Goals
- Deliver a sourced, plain-language morning brief about each user's own holdings, every trading day, on time (≥ 98% within 10 minutes of the chosen time), plus a Sunday "week ahead" brief (FR40–FR41).
- Prove daily reading habit (email teaser → full brief on the web) and safe use of the educational web chat with 5–25 invite-only beta users over 4–6 weeks.
- Stay clearly on the **publisher/education** side of the Advisers Act. No directive advice in briefs or chat, and goal framing stays off until a securities lawyer signs off.
- Measure real unit cost (LLM + data + delivery + infra per user-day) before any pricing decision. Directional target is ≤ $0.25.
- Ship email-first (as the first notification channel; the product itself is the web app, F26), with SMS built behind a flag so the product can launch without a legal entity, 10DLC approval, or a commercial data license (founder-only testing).
- *(v0.7, F21–F22)* **Users first:** the near-term goal is real users and a daily reading habit, not revenue. No paid tier is needed for the MVP or the beta; because the founder pays every user's cost, the ≤ $0.25 cost per user-day target (NFR18) is a hard planning number, not just a pricing input. Beta success measures are in §1.6.
- *(v0.7, F24)* After the current milestone, win on four features no competitor combines (E11 and Story 8.2): connect-the-dots themes, learn as you read, what changed in filings, and the brief by text with replies.

### 1.2 Background Context
Retail investors with 5–40 positions across several brokers have no quick, channel-native way to learn "did anything happen to *my* holdings overnight, and does it matter?" Brokers now bundle AI "why it moved" summaries, but only in-app and only for assets held with them. Investing Brief competes on being **broker-agnostic, announced in the inbox (later SMS) with the full brief on the web, organized the same way for every holding (company, sector, macro, commentary, each item rated for importance), backed by an educational web chat, teaching-oriented, and cited**.

*(v0.7, competitor research of 2026-10-03)* The field moved in 2026. **Google Finance** (free since June 2026, no broker login, scheduled AI portfolio briefings, delivered in the app and by notifications only, no email) and **Schwab Portfolio Insights** (a free daily AI summary of holdings, in the app, May 2026) are the biggest threats. The closest startups are **Briefo** (email or Telegram, free up to 5 tickers) and **Portfolio Genius** (a daily review email for about $100–200 a year). Brokers' AI is still limited to accounts held with them. **Nobody combines a citation on every item, an importance rating, and fixed sections**, and **no one sends an AI news brief by SMS** (only price and alert texts). Free daily newsletters (Morning Brew, The Daily Upside, Robinhood Snacks) own the morning-inbox habit. Consumer price anchors are about $30–80 a year, with a mid tier at $100–240. The 2026 trend is trading AI agents (Public, Robinhood, eToro); our educational, cited, never-directive stance is a deliberate contrast. Go-to-market for the beta is in §1.6.

The main risk is regulatory, not technical (brief §11–12). The product owner has therefore set a cautious default: the questionnaire shapes **format only**, and ranking is by **materiality only**. The per-ticker shared research design keeps LLM cost roughly proportional to *unique* tickers, and a quiet-ticker shortcut plus a daily spend cap bound the cost at small scale.

### 1.3 Settled product-owner decisions (not up for re-litigation)
| Area | Decision |
|---|---|
| Personalization | `PERSONALIZATION_MODE=format_only` by default. `goal_aware` stays behind the flag and is enabled only after securities-lawyer review (CONTRACTS §personalization-mode). |
| Data | SEC EDGAR (free) + Finnhub for **founder-only** testing, behind a swappable `MarketDataProvider`. A commercial data license is required before any non-founder user. |
| Business | Free beta, no entity or EIN, email-first (launch channel order: email before SMS; the product's core is the web app, F26). `SMS_ENABLED=false` until 10DLC (sole proprietor, or an LLC later). STOP/HELP handling must still work. *(v0.7, F22–F23)* Mostly free (freemium at most); no paid tier for the MVP or beta, and no paid ads yet. The 10DLC business-identity choice (sole proprietor or LLC) is a founder task to start early (§8.6). |
| Compute | Cloud only: Vercel + Supabase + GCP Cloud Run Jobs/Service + Cloud Scheduler + Secret Manager. *(v0.6)* Claude is reached directly from Anthropic, signed in with Workload Identity Federation from Cloud Run (no stored API key); Vertex AI was rejected (F13). |
| Models | **During founder-only testing, every agent defaults to `claude-sonnet-5`** (about 60% cheaper than `claude-opus-5`, and it supports the features the agents use). Each agent stays configurable via its `MODEL_*` env. **Before any other user is invited**, the founder switches back to `claude-opus-5` or picks a model per agent via `MODEL_*`; this is a launch-checklist gate (Stories 6.4, 6.7). *(Changed by F7, 2026-09-29; was `claude-opus-5` for every agent.)* **Brief writing (2026-10-04, founder):** the composer and the reviewer's rewrite (`MODEL_COMPOSER`) default to the cheaper `claude-haiku-4-5`; research (analyst, sector, macro) and the compliance reviewer stay on `claude-sonnet-5`. |
| Chat | Educational only, tools plus curated KB, no open web. Disclaimers inserted by code. |
| Opt-out | SMS: FCC 2025 revoke-by-reasonable-means (keywords + plain-language patterns before any LLM call). Email: the unsubscribe link and one-click headers (emails are no-reply since F8). |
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
| O4 | D12 | **SUPERSEDED by F8 (§1.3.2, 2026-09-30).** Brief emails are no-reply, so there are no email replies to read. The unsubscribe link and the `List-Unsubscribe` / `List-Unsubscribe-Post` one-click headers are the email opt-out; CAN-SPAM requires a working opt-out mechanism, not a reply channel. Original text, kept for history: an email reply unsubscribes **only on unambiguous opt-out phrases** (list in CONTRACTS, "Inbound email"). Anything else goes to chat. The one confirmation reply includes a "Turn emails back on" link to Settings. Confirmed by the founder 2026-09-29 (F3). |
| O5 | §3 email layout | The user's **holdings come first** (at a glance → intro → holdings with news → nothing-notable holdings), **then the market overview**, then upcoming events and the learning note. **Amended by F8/F9 (2026-09-30):** this order now applies to the full brief page on the website, where each holding shows the four F9 sections; the email is a teaser that follows the same holdings-first order. |
| O6 | D8 (clarified, not changed) | Delivery times: email 07:00–21:00 local, SMS 08:00–20:45 local (TCPA margin; accepted by team lead 2026-09-16), quarter hours, enforced server-side. The deliverer runs **every 15 minutes, all day, every day** (it no-ops when nothing is due). |

### 1.3.2 Founder decisions (2026-09-29 PRD review; F8–F9 added 2026-09-30; F10–F14 2026-10-01; F15–F20 2026-10-02; F21–F25 2026-10-03; F26 2026-10-04)
These are product-owner decisions with the same rank as §1.3. Source for F1–F7: `9-29-2026-PRD-notes.txt` and the founder's answers to its decision list. Source for F8–F26: the founder's decisions of the dates shown, relayed by the team lead (F21–F25 also draw on the competitor research of 2026-10-03, summarized in §1.2).

| # | Changes | Decision |
|---|---|---|
| F1 | O1/D1, FR20–FR21 | **Second-opinion compliance adjudicator.** When the reviewer flags a brief on judgment, or passes it as borderline, an isolated adjudicator agent reviews it before any human (FR39, Stories 4.8–4.9). It has no web access and no tools except retrieval over a curated, versioned compliance corpus. It returns clear / advice-like / gray with citations to the corpus. **Gray counts as advice-like.** Only "clear" with citations lets the brief proceed; otherwise O1 applies. This is retrieval (RAG), not model training. Securities counsel reviews the corpus (Story 6.4). |
| F2 | D6, E7 item 1 | **Sunday "week ahead" brief is in the MVP** (FR40–FR41, Stories 3.8 and 4.10). One brief every Sunday: earnings dates, ex-dividend dates, economic calendar and Fed meetings, and known events for the user's holdings. Same review, adjudicator, and delay-notice path as daily briefs. Users can turn it off in Settings. **PM default: on** (founder to confirm). Mostly calendar data, so the cost impact is low. |
| F3 | O4 | **SUPERSEDED by F8 (2026-09-30).** Original: **email opt-out confirmed.** Users stop emails by clicking unsubscribe. O4 stays: a reply with an unambiguous opt-out phrase also unsubscribes, because ignoring a clear "unsubscribe me" is a CAN-SPAM risk. (Once emails are no-reply there is no reply to ignore, so the risk F3 addressed goes away.) |
| F4 | §1.4 | **D2–D5 and D7–D18 accepted as written** (D2 and D12 in their overridden form, O2 and O4). D1 is changed by F1 and D6 by F2. |
| F5 | E7, §7 risks | **Out of the MVP, added to E7:** trader mode, options, futures, forex, crypto, A/B testing of email formats, a sector-watch section, and a broad news/indicator crawler, with "counsel required" where relevant. *(v0.5: F9 brings per-holding sector and industry news into the MVP; a standalone sector-watch section stays on E7 item 20.)* Which model the ticker analyst uses for real users is an open cost decision (§7 risk 6); see F7 for founder-only testing. |
| F6 | §5, §6 | **Post-MVP epics E8 Research history, E9 Bull/bear cards, E10 Sentiment & trends** are written, with compliance flags. |
| F7 | §1.3 "Models", §4.2, Stories 6.4 and 6.7 | **Cheaper models while only the founder tests.** Every agent defaults to `claude-sonnet-5` (about 60% cheaper than `claude-opus-5`, same features the agents use). Switching back to `claude-opus-5`, or choosing per agent via `MODEL_*`, is a gate before inviting any other user. The API request sends `fallbacks="default"` only to the Opus 5/5.5 and Fable 5/5.1 models. Code: branch `feat/sonnet-test-models` (e48f094). **Amended 2026-10-04:** brief writing (composer and rewrite, `MODEL_COMPOSER`) defaults to `claude-haiku-4-5` to cut the per-user cost; research and the compliance reviewer stay on Sonnet. Code: branch `feat/haiku-composer`. |
| F8 | O4, D12, F3, FR22, FR32, FR33 (removed), NFR11, §3, §4.2, Stories 3.7, 4.3, 4.4, 5.5 (removed), 6.6, 6.7 | **Brief emails are one-way (2026-09-30).** Every brief email (daily, week-ahead, and the delay notice) is sent from a **no-reply address with no chat Reply-To**. The body is a **short teaser** (a few sentences plus the holdings with something new) and a link to the **full brief on the website** (FR45). **Email reply-to-chat is removed from the MVP** (FR33, Story 5.5), and so is unsubscribe-by-reply (O4, D12). The unsubscribe link plus the `List-Unsubscribe` and `List-Unsubscribe-Post` one-click headers satisfy CAN-SPAM, which requires a working opt-out mechanism, not a reply channel. The **inbound email provider** (Postmark or Resend inbound, the `/webhooks/email` endpoint, `EMAIL_REPLY_TO`, `INBOUND_EMAIL_WEBHOOK_SECRET`, `EMAIL_REPLY_UNKNOWN_SENDERS`) is **dropped from the MVP**. Questions go to the **web chat**, which stays. Replies exist only for **SMS later**: STOP, HELP, and chat by text stay as specified (FR34, FR37). |
| F9 | FR12, FR14–FR16, FR18, FR20, FR22, FR27, new FR42–FR44, NFR4, §3, Stories 3.4, 3.5, 4.1–4.3, 4.6, 6.4, new Stories 3.9, 3.10, 4.11; E7 item 22 | **Four-section research per holding, with an importance rating on every item (2026-09-30).** Every ticker's research is done and shown in four sections, always in this order: **(1) Company** (company-specific news plus key figures such as P/E, EPS and revenue from the licensed market-data provider), **(2) Sector & industry** (industries mapped with free SEC SIC codes from EDGAR, not licensed GICS), **(3) Macro & policy** (economy, Fed, and government policy with a stated link to the company, never a predicted effect on the stock), **(4) Market commentary** (third-party summaries and analyst rating changes, always attributed, summarized and linked only; **shown only to the founder until counsel approves it**, `COMMENTARY_SECTION_ENABLED`). An empty section says **"Nothing new"**; a ticker with nothing in any section still takes the quiet-ticker shortcut (no LLM call) and shows "Nothing new" in all four. **Every news item gets an importance rating from 1 to 5**, set by the LLM, meaning how significant the news is to the company, never a likely price direction or a call to act; shown as a neutral label ("Importance 4/5"). Social-media posts by prominent investors are out of the MVP (E7 item 22). "Gamma" was considered and excluded: it is an options measure, not a company metric, and options are out of the MVP (E7 item 15). FR42–FR44. *(v0.6: the founder-only commentary rule is replaced by F11; the sector wake rule is narrowed by F17.)* |
| F10 | D19, FR14 | **D19 confirmed (2026-10-01).** Shared macro and policy news alone never wakes a quiet ticker. |
| F11 | D20 (replaced), FR12, FR14, FR18, FR20, FR27, FR30, FR42, FR44, §3, Stories 3.9, 4.11, 6.4 | **Market commentary is "coming soon" for everyone (2026-10-01).** While `COMMENTARY_SECTION_ENABLED=false` (the default), **every** reader, the founder and admins included, sees the Market commentary section with the text **"This part of the brief is coming soon."** (not "Nothing new", and not hidden). Nothing is collected from the provider or researched by the LLM for it, so it costs no AI money, it never wakes a quiet ticker, and digests and briefs carry an empty commentary list. There is no admin exception. Turning it on still needs the Story 6.4 AC5 counsel sign-off. The founder may later replace this category with a different one. Code: PR #8 (61031be); CONTRACTS §four-sections. |
| F12 | D21, FR43, Story 4.11 | **D21 confirmed with new wording (2026-10-01).** Items without a rating (code-built limited-coverage items) display **"Unable to determine accurate importance rating"** (was "Importance: not rated"). |
| F13 | §1.3 "Compute", §4.2, NFR10 | **Claude sign-in by Workload Identity Federation (2026-10-01).** In production the research job and chat service sign in to Anthropic's Claude API with **Anthropic Workload Identity Federation from Google Cloud Run**: Cloud Run's own Google identity is exchanged for short-lived Claude access, so **no Anthropic API key is stored anywhere** (not in Secret Manager, not in env). An API key is used only for local development. **Vertex AI (Claude through Google Cloud) was considered and rejected:** it has no Message Batches (NFR19), an older web search tool, and no server-side model fallbacks (F7). A failed Claude sign-in degrades the research stage rather than crashing it. Code: PR #11; CONTRACTS §Environment variables. |
| F14 | Header, §3 "Branding", Stories 2.6, 6.5 | **Brand undecided (2026-10-01).** "Investing Brief" is a **working description, not the brand name**. Outward-facing text (emails, the website, legal pages, the 10DLC packet, marketing) must not present it as the brand. The brand is chosen later; until then, use neutral wording that is easy to replace. |
| F15 | D16, FR22, FR41, FR45, §3, Stories 4.3, 4.10, 4.11 | **Email links go straight to the site (2026-10-02).** Until click tracking (`/r/` redirect, Story 4.6) ships, brief email links (Read your full brief, Ask a question in chat) point directly at the website. `LINK_TRACKING_ENABLED` (default `false`) switches them to signed `/r/` links, and only together with `LINK_SIGNING_SECRET`. No click counts exist until then, so the teaser → full brief metric (Story 6.6) starts after 4.6. |
| F16 | D17, FR22, FR38, FR41, FR45, §3, Stories 4.3, 4.10 | **"Report an issue" removed from emails (2026-10-02)** until its page (`/briefs/[date]/report`, Story 4.6) exists. It is added back when 4.6 ships. |
| F17 | FR14, FR16, D19, Stories 3.9, 3.10 | **Sector wake rule (2026-10-02).** Only shared sector or industry items rated **importance ≥ `SECTOR_WAKE_MIN_IMPORTANCE`** (default **3**) wake an otherwise quiet ticker in that industry. Lower-rated sector items still appear for tickers that are researched anyway. This limits the "one sector item wakes the whole industry" cost (§7 risk 8). CONTRACTS §sector-digest. |
| F18 | D7, FR11, FR16, NFR15, §4.4, Stories 3.5, 3.9 | **Soft deadlines inside the analyze window (2026-10-02).** The macro stage now runs **first** (04:45 ET) with a soft deadline of **05:05 ET** (`DEADLINE_MACRO_ET`); the shared sector step runs next, inside the analyze job and before the ticker analysts, with a soft deadline of **05:15 ET** (`DEADLINE_SECTOR_ET`). "Soft" means: no new call after the time, and calls still running are cancelled and replaced by the fallback (macro: index-quote digest with no macro items; sector: an empty digest, so analysts use only what they find). The analyze hard deadline stays 05:45 ET. CONTRACTS §pipeline-schedule. |
| F19 | FR12, FR42, §7 risk 3, Stories 3.9, 6.3 | **Revenue from free data (2026-10-02).** Finnhub's free API has no revenue total. Revenue (trailing 12 months, "TTM") is **derived as market cap ÷ price-to-sales** from the same response and shown as approximate; when either number is missing it shows "not available". This is a founder-testing workaround: a **commercial market-data vendor with display rights is still required before any invite** (D3, Story 6.3). |
| F20 | §3, Story 2.8 (AC4, AC5 superseded in part), new Story 2.9 | **Visual redesign (2026-10-02).** The web app takes a **"modern finance app" look**: dark-first (with a light theme), Geist and Geist Mono fonts, **one accent colour**, **green and red only for factual price moves** (always with +/− text too), **neutral importance labels** (one style for every value, FR43), and strong visual separation between holdings, with colour-coded rules (divider lines) marking the four section categories (a fixed colour per category, never a good/bad signal). Built under **Story 2.9**; `docs/front-end-spec.md` is updated by UX with it. |
| F21 | §1.1, new §1.6 | **Users first (2026-10-03).** The near-term goal is **real users and a daily reading habit, not revenue**. Beta decisions are judged by the §1.6 success measures (day-28 retention of daily brief opens, the weekly survey score, cost per user-day), not by revenue. |
| F22 | §1.1, §1.3 "Business", NFR18, E7 item 13, D23, §7 risk 15 | **Mostly free (2026-10-03).** Freemium at most; **no paid tier is required for the MVP or the beta**. Legal note: the Advisers Act definition of an investment adviser includes giving advice "for compensation"; a free product weakens that element, which helps, but counsel must confirm it, because compensation can be any economic benefit (sponsorship or advertising income could count later), and the publisher exclusion (impersonal, general and regular circulation) stays the main protection. Being free does **not** remove the **commercial market-data license** required before inviting anyone else (D3, Story 6.4 AC6). Because the founder pays every user's cost, **cost per user-day (target ≤ $0.25, NFR18) becomes critical**; D23 sets the order of cost levers if the beta runs over. |
| F23 | NFR1, new §1.6, Stories 11.5, 11.6 | **Organic growth, no paid ads yet (2026-10-03).** Channels: (1) **sample briefs on popular tickers**, shown publicly **only after the data license and counsel allow public display** (Story 11.6); (2) **referral invites**: the beta stays invite-only, and each user gets a small number of invites to pass on (Story 11.5), still under `BETA_MAX_USERS` and the D3 gate; (3) **borrowed audiences**: newsletter sponsorships and creators (a paid sponsorship is not a paid ad network, but it costs money, so the founder approves each one; disclosures as the platform requires); (4) a **launch moment** on Product Hunt or Hacker News once the product is polished. Reddit: most investing subreddits ban or limit self-promotion; read each subreddit's rules, take part as the founder, and never post covert promotion. **Messaging rules:** never promise returns, performance or "beating the market", never imply advice or recommendations (NFR1), and keep F14 (no brand presented until it is chosen). Allowed style: "Know what happened to everything you own, before the open, with sources." |
| F24 | New E11 (Stories 11.1–11.4), Story 8.2 (promoted, AC4–AC5), E7 item 2, D22, §7 risks 14 and 17 | **Win on unique features (2026-10-03).** The founder picked four features for the top of the build list after the current milestone (the first real founder brief and beta readiness, through Story 6.7): **(a) connect-the-dots themes** (Story 11.1): a line or short block at the top of each brief tying holdings together from that day's cited items, for example "3 of your holdings are named in today's tariff review"; explanatory, never a prediction, reviewer-checked. **(b) Learn as you read** (Story 11.2): tap or hover a finance term on the web brief for a plain-English explanation sized to the user's questionnaire experience level, from a curated glossary built on the chat knowledge base; no advice. **(c) What changed in filings** (Story 8.2, promoted from E8): cited 10-K/10-Q change summaries linking both filings. **(d) Text-message brief and replies** (Story 11.4): the brief by SMS plus two-way cited Q&A by text, building on the SMS work already specified (FR34, FR37, Stories 5.6, 6.5); gated on 10DLC approval and per-text cost. Build order: D22 (PM default). Compliance for all four: they stay inside the publisher exclusion (impersonal, the same rules for everyone, general and regular circulation on the fixed daily schedule); **no feature may be timed to market activity** (for example intraday alerts) without counsel (E7 items 4 and 14). |
| F25 | New §1.6, Story 6.6 AC5 | **Go-to-market for the beta (2026-10-03).** Target segment: **investors with accounts at two or more brokers**, the people each broker's own AI can't fully serve. Beta success measures and the channel plan are in §1.6. |
| F26 | §1.0, §1.1, §1.3 "Business", §3, FR45, `docs/front-end-spec.md` §1.2.1, CONTRACTS #brief-email | **Web-first (2026-10-04).** "The real core of the service is the website itself; email and SMS are add-ons." The product is the **web app where the daily brief lives**: dashboard, full brief pages, archive, and chat. **Email** (a short teaser that links to the web brief, FR45) and **SMS** (coming later) are **optional ways to be notified**. Nothing about behaviour changes: briefs are still composed, reviewed and delivered at the user's chosen time; only wording and emphasis change. User-facing copy says the brief "will be ready" on the site (not "arrives" or "delivered"), calls the email a "short summary", names the settings section "Notifications", and always says briefs stay on the site when emails are turned off. The Sept 16 **"email-first"** decision (§1.1, §1.3 "Business") was about **launch channel order**: email before SMS. That still holds; what changed is that the product's core is the web app, not either notification channel. Consent strings stored in `consents` rows are not reworded without counsel (§8.7). |
| F27 | FR12, FR42, §3, NFR1, FR20, new Story 3.11, Story 11.2 (first slice) | **More numbers on each stock card (2026-10-04, after the first real brief, rated 8/10).** The **web** brief page (not the email teaser) shows more figures on every stock card, **all straight from data by code, never written by the model, with no AI cost**: (1) more company figures from the market-data provider (52-week high and low, beta, dividend yield, net profit margin, revenue growth and EPS growth over 12 months, debt to equity, forward P/E when available, 10-day average volume); (2) **price context**: the latest price with yesterday's move (green/red with ▲/▼ and a sign, the only coloured element), where the price sits in its 52-week range (a neutral bar), and volume vs the 10-day average when daily prices are available; (3) **price-history figures**: 50- and 200-day simple moving averages and 14-day RSI, computed in code from daily prices. Finnhub's free plan has no daily price history, so these sit behind `TECHNICALS_ENABLED` (default off) until the data plan includes it; (4) **every figure has a one-line plain-English explanation** on tap or keyboard focus (accessible, never hover-only), from a static glossary in the web app. Any field the plan doesn't give shows "not available"; nothing is invented. **Compliance (NFR1, FR20):** figures are plain facts with neutral labels ("50-day average $221.40", "RSI (14 days) 63"); explanations describe, never prescribe; trading-signal words ("overbought", "oversold", "golden cross", "bullish", "bearish", "buy zone", …) never appear in the UI, the prompts, or brief text, and the reviewer's deterministic check fails them. CONTRACTS §raw-ticker-data, §ticker-digest, §brief; `docs/front-end-spec.md` §14.3. |

### 1.4 PM decisions (defaults; founder reviewed D1–D18 on 2026-09-29; D19–D21 added in v0.5 and decided by the founder on 2026-10-01: F10–F12; D22–D23 added in v0.7, founder to confirm)
| # | Open question | PM default |
|---|---|---|
| D1 | Who handles reviewer-flagged briefs? | **OVERRIDDEN by O1 (§1.3.1), and O1 is amended by F1 (compliance adjudicator second opinion, FR39).** Original default: a flagged brief is **not sent**. The founder gets an admin email immediately and reviews it at `/admin`: **Release** (sends it if before 12:00 user-local) or **Discard**. There is no "market-only" fallback in the MVP. The user's archive shows "Today's brief is unavailable." |
| D2 | Beta size / access | **Accepted by founder 2026-09-29.** **OVERRIDDEN by O2 (§1.3.1): single-use link tokens, optional email binding.** Original default: invite-only, **cap 25 users** (`BETA_MAX_USERS=25`, counted as profiles; invite creation also counts open invites). Signup requires an unused invite for that email, and the founder creates invites at `/admin`. The cap is unchanged. |
| D3 | Data-license gate | **Accepted by founder 2026-09-29.** Until `DATA_LICENSE_CONFIRMED=true`, every invite must be **email-bound to an address in `ADMIN_EMAILS`** (O2). This enforces "founder-only on Finnhub free tier" in code. |
| D4 | Cost guardrail | **Accepted by founder 2026-09-29.** `LLM_DAILY_BUDGET_USD=10` (beta). Before each ticker-analyst call, the pipeline checks the day's spend. Past 80% it alerts the founder. Past 100% it skips the LLM for low-priority tickers (templated digest built from collected facts, labeled "limited coverage today") and alerts again. Compose, review, and macro are **never** skipped. |
| D5 | Ticker priority under the cap | **Accepted by founder 2026-09-29.** Operational only (not content ranking): order by (a) has filings/news, (b) number of holders, (c) summed position weight (only where weights exist; in `format_only` no new weights are collected per O3, so (c) is effectively unused). This does not violate `format_only`, because it changes analysis depth, not how any user's brief is ordered or framed. |
| D6 | Weekend/holiday recap | **CHANGED by F2 (§1.3.2): a Sunday "week ahead" brief is in the MVP (FR40–FR41), on by default and switchable in Settings.** A look back at the past week (a "recap") stays out of the MVP. There are still no daily briefs on Saturdays, Sundays, or NYSE holidays; the only non-trading-day run is the Sunday week-ahead run. Original default: **Off for the MVP.** The `profiles.weekend_recap` column stays, but the UI hides it and the pipeline ignores it. No runs on NYSE holidays or weekends. |
| D7 | Pipeline timing | **Accepted by founder 2026-09-29.** Shift the plan's schedule **30 min earlier**: collect 04:30 ET → analyze/macro 04:45 → compose 05:45 → review 06:15 → all briefs `ready` by **06:50 ET**. Each stage has a hard deadline (§4.4). *(v0.6, F18: inside the analyze window, macro runs first at 04:45 with a soft deadline of 05:05, then the shared sector step with a soft deadline of 05:15, then the ticker analysts until 05:45.)* |
| D8 | Earliest delivery time | **Accepted by founder 2026-09-29.** Email **07:00 local** (US timezones are ET or west, so ≥ 07:00 ET). SMS (once enabled) **08:00 local**. Quarter-hour steps; latest 21:00. *Confirmed and clarified by O6: deliverer runs every 15 min all day; SMS latest is 20:45 (TCPA margin).* |
| D9 | Mutual funds / target-date funds | **Accepted by founder 2026-09-29.** Accepted as holdings. **No LLM analysis**: they always get a quiet-style digest (price change if available) and appear under "quiet holdings" with the note "Funds rarely have daily company news." ETFs are analyzed like stocks. Funds are the one exception to the NFR16 rule that a failed collection shows "coverage unavailable": they always get the quiet template. |
| D10 | Holdings added after 04:30 ET | **Accepted by founder 2026-09-29.** Covered from the next trading day. The onboarding UI says so. |
| D11 | Chat limits | **Accepted by founder 2026-09-29.** 30 messages/user/day across channels (matches `chat_daily_message_cap`), and 10/day over SMS. 100% of beta chats are logged and the founder samples them weekly. |
| D12 | Email replies that ask to stop | **SUPERSEDED by F8 (§1.3.2, 2026-09-30): emails are no-reply, so there are no replies to act on; the unsubscribe link and one-click headers are the opt-out.** Earlier: accepted by founder 2026-09-29, then overridden by O4 (unambiguous phrases only; confirmation links to "Turn emails back on"). Original default: inbound email matching the plain-language opt-out patterns unsubscribes the user from email (same effect as POST `/api/unsubscribe`), with one confirmation reply. |
| D13 | Brief SMS disclaimer | **Accepted by founder 2026-09-29.** Brief SMS = body (≤ 600) + brief link + SMS footer (which already says "not advice"). `DISCLAIMER_SMS` goes on the first chat SMS reply of each day. This keeps a brief at ≤ 5 GSM-7 segments. |
| D14 | CAN-SPAM postal address | **Accepted by founder 2026-09-29.** Rent a virtual mailbox or PO box **before the first non-founder email**. The founder's home address must not be used. |
| D15 | Account deletion / retention | **Accepted by founder 2026-09-29.** Self-serve delete in Settings. Profile, holdings, briefs, messages, and deliveries are hard-deleted (FK cascade). Consents are kept, keyed to a deleted-user hash, for proof of opt-out. Aggregate cost rows are kept without `user_id`. **Ask counsel** how this interacts with recordkeeping. |
| D16 | Engagement tracking | **Accepted by founder 2026-09-29.** First-party signed redirect `/r/{token}` for brief links, plus archive page views. No open-pixel metric in the success criteria. *(v0.6, F15: until Story 4.6 ships the redirect, email links go straight to the site, `LINK_TRACKING_ENABLED=false`, and no clicks are counted.)* |
| D17 | Issue reporting | **Accepted by founder 2026-09-29.** A "Report an issue" link in every brief (web form). The report is stored and emailed to the founder. *(v0.6, F16: the link is left out of brief emails until the report page exists, Story 4.6.)* |
| D18 | Admin identity | **Accepted by founder 2026-09-29.** `ADMIN_EMAILS` env allowlist, checked server-side. No admin role table in the MVP. |
| D19 | Does macro news alone wake a quiet ticker? *(v0.5; **confirmed by the founder 2026-10-01, F10**)* | **No.** Shared macro and policy news appears in the market overview every day. It does **not** by itself make a ticker non-quiet (FR14), because that would send every held ticker to the analyst every day and multiply cost. A ticker's Macro & policy section (FR42) is filled only when the ticker is analyzed for another reason (company news, filings, events, a ≥ 1% move, a shared sector item for its industry rated importance ≥ 3 (F17), or a commentary item while the commentary switch is on (F11)). Otherwise it shows "Nothing new". |
| D20 | What non-founder users see of Market commentary while it is gated *(v0.5)* | **REPLACED by F11 (founder, 2026-10-01).** While `COMMENTARY_SECTION_ENABLED=false`, every reader, the founder and admins included, sees the section with "This part of the brief is coming soon.", and nothing is collected or researched for it. Original default, kept for history: ~~the section is hidden for non-founder users, not shown as "Nothing new"; the brief-level order (FR18) for those users ignores commentary items.~~ |
| D21 | Importance on degraded digests *(v0.5; **confirmed by the founder 2026-10-01 with new wording, F12**)* | Limited-coverage items (CONTRACTS §degraded-digests) are built by code without an LLM, so they carry **no rating** (`importance: null`) and display **"Unable to determine accurate importance rating"** (was "Importance: not rated"). The rating stays LLM-only (FR43); code never guesses one. |
| D22 | In what order are the four F24 features built? *(v0.7; founder to confirm)* | **11.1 → 11.2 → 8.2 → 11.4, all after the current milestone** (the first real founder brief delivered, and beta readiness through Story 6.7). (1) **Connect-the-dots themes (11.1)** first: no new AI call (a few extra words in the composer call that already runs), web and email only, low legal risk because it only restates the day's cited items, and it gives a reason to open the brief every day. (2) **Learn as you read (11.2)** next: pre-written glossary entries, so no AI cost per view; web only; educational by design; it strengthens the habit for beginners. (3) **What changed in filings (8.2)** third: a new per-filing AI call (cost per filing, not per user), seasonal (most 10-Qs land in a few weeks each quarter), and it needs EDGAR section parsing. (4) **Text brief and replies (11.4)** last: it is gated on 10DLC approval (about 10–15 days after the founder picks a business identity) and costs money per text, and it adds telecom rules (TCPA, CTIA). The founder should still **start 10DLC registration early** (§8.6) so 11.4 isn't left waiting. Growth stories: 11.5 (referral invites) when the beta grows past hand-picked invites; 11.6 (public sample briefs) only after the data license and counsel allow it. |
| D23 | What happens if the free beta costs more than the target? *(v0.7, F22; founder to confirm)* | If the 7-day average cost per active user-day (NFR18) stays above **$0.25** for two weeks, apply levers in this order, measuring after each: (1) a cheaper model for the ticker analyst only (§7 risk 6; reviewer and adjudicator stay on the strongest model), (2) a stricter quiet-ticker rule (for example a higher move threshold than 1%), (3) a per-user holdings cap (PM suggestion: 40, the top of the brief's persona range). New features that add cost (8.2, 11.4) don't ship to everyone until their cost is measured. A paid tier is the **last** resort and needs counsel first (E7 item 13, F22). The D4 daily budget cap stays as the hard stop. |

### 1.5 Change Log
| Date | Version | Description | Author |
|---|---|---|---|
| 2026-09-16 | 0.1 | Initial PRD from brief + plan + CONTRACTS + PO decisions; PM defaults D1–D18 | John (PM) |
| 2026-09-16 | 0.2 | PO alignment: added §1.3 "Process" row and §1.3.1 adopted overrides O1–O6; marked D1, D2, D12 overridden and clarified D3, D5, D8; updated FR2, FR4, FR5, FR21, FR23, FR27, FR28, FR33, §3 layout, §4.2; stories 2.1, 2.2, 2.3, 2.4, 4.3, 4.4, 4.6, 4.7, 5.5, 6.3, 6.6 (moved `/r/` redirect and the report form from 6.6 to 4.6 so E4 emails never link to unbuilt routes); §7.1 status note; NFR20 and Story 6.1 make Sentry optional; sharded into `docs/prd/`. See `docs/po-validation.md`. | Sarah (PO) |
| 2026-09-16 | 0.3 | PM notes from the Architect, applied by the PO: FR33 and Story 5.5 AC3 make the unknown-sender reply opt-in (`EMAIL_REPLY_UNKNOWN_SENDERS`, default false); NFR16, Story 3.4 AC2, and Story 3.6 AC3 reference CONTRACTS §degraded-digests; F21: FR22 and Story 4.3 AC3 use the per-user dry-run output `out/<user_id>/{brief.html,brief.txt,sms.txt,digests.json}`; the team lead approved the SM-added Stories 2.8 (accessibility/design-system pass) and 3.7 (Postgres integration + founder-loop dry run), now in E2 and E3 (41 MVP stories); D8 notes SMS latest 20:45. Re-sharded. | Sarah (PO) |
| 2026-09-29 | 0.4 | Founder PRD review applied. New §1.0 plain-English summary and §1.3.2 founder decisions F1–F7. F7: agents default to `claude-sonnet-5` during founder-only testing; switching models for real users is a pre-invite gate (§1.3 "Models", §4.2, Stories 6.4, 6.7). F1: compliance adjudicator second opinion (new FR39, NFR26, Stories 4.8–4.9; O1, D1, FR20, FR21, FR28, NFR5, NFR21 amended). F2: Sunday week-ahead brief in the MVP (new FR40–FR41, Stories 3.8 and 4.10; D6, FR7, FR11, FR23, FR27, §3, Story 3.1 AC2 changed; E7 item 1 moved). F3: O4 confirmed with a plain-English note. F4: D2–D5 and D7–D18 marked accepted. F5: E7 items 14–21 added; §7 risk 6 (analyst model cost). F6: post-MVP epics E8–E10. Architect suggestions: NFR16 and D9 (failed news/filings/collect shows "coverage unavailable"), FR34 points to CONTRACTS for SMS phrase rules, FR37 and Stories 5.6/6.5 (a STOP follows the phone number, even before signup; consent is needed again). Story 6.4 adds the counsel corpus review; 6.5 adds the Sunday message to the 10DLC packet. 45 MVP stories. Re-sharded, with new shards for E8–E10. | John (PM), Sarah (PO) |
| 2026-09-30 | 0.5 | Founder decisions F8 and F9 (§1.3.2, §1.0). **F8, one-way email:** brief emails come from a no-reply address with no Reply-To and are a short teaser plus a link to the full brief on the web (new FR45; FR19 `email_teaser`; FR22, NFR8, NFR11, §3, §4.2 changed). FR33 and Story 5.5 removed from the MVP (numbers kept); O4, D12, and F3 superseded (the unsubscribe link and one-click headers satisfy CAN-SPAM); inbound email provider, `/webhooks/email`, `EMAIL_REPLY_TO`, `INBOUND_EMAIL_WEBHOOK_SECRET`, and `EMAIL_REPLY_UNKNOWN_SENDERS` dropped; §1.1, §1.2, E5 goal, Stories 3.7 (AC3, AC4), 4.3 (AC1), 4.4 (AC2), 4.10 (AC5), 5.4, 6.6 (AC3, web chat usage replaces reply rate), and 6.7 (AC3, E2E asks in web chat) updated. **F9, four-section research with importance ratings:** new FR42 (Company, Sector & industry, Macro & policy, Market commentary in a fixed order; SEC SIC codes, not GICS; "Nothing new"), FR43 (per-item importance 1–5, LLM-assigned, significance to the company, never price direction; neutral display), FR44 (commentary shown only to the founder until counsel signs off; `COMMENTARY_SECTION_ENABLED`, default false); FR12, FR14–FR16, FR18–FR20, FR27, FR30, NFR4, NFR7, §3, §4.4 changed; new Stories 3.9, 3.10, 4.11; AC amendments to 3.4, 3.5, 4.1, 4.2, 4.6, 6.4 (new AC5 counsel gate); E7 item 22 (social-media posts by prominent investors) added and item 20 narrowed; E9/E10 overlap notes. "Gamma" was considered for the key figures and excluded: it is an options measure, not a company metric, and options are out of the MVP (E7 item 15). New PM defaults D19–D21 (founder to confirm). §7 risks 8–10; §7.1 C16–C18 (code on `feat/3.6-llm-ledger`); §8.4 follow-ups. CONTRACTS updated (digest sections, brief holdings and teaser, raw-data fields, inbound email superseded, commentary flag). 47 MVP stories. Re-sharded. | John (PM) / Sarah (PO) |
| 2026-10-02 | 0.6 | Founder decisions of 2026-10-01 and 2026-10-02 (§1.3.2 F10–F20, §1.0). **F10:** D19 confirmed. **F11:** D20 replaced: Market commentary shows "This part of the brief is coming soon." for every reader, admins included, and nothing is collected or researched for it while `COMMENTARY_SECTION_ENABLED=false` (FR12, FR14, FR18, FR20, FR27, FR30, FR42, FR44, §3, Stories 3.9, 3.10, 4.11 AC2, 6.4 AC5, §7 risk 10). **F12:** D21 confirmed with the wording "Unable to determine accurate importance rating" (FR43, §3, Stories 3.10, 4.11). **F13:** Claude sign-in by Anthropic Workload Identity Federation from Cloud Run, no stored API key; Vertex AI rejected (§1.3 Compute, §4.2, NFR10). **F14:** "Investing Brief" is a working description, not the brand (header, §3, Stories 2.6 AC5, 6.5). **F15:** email links go straight to the site until Story 4.6, `LINK_TRACKING_ENABLED=false` (D16, FR22, FR45, §3, Stories 4.3, 4.6 AC6, 4.10, 4.11, 6.6). **F16:** "Report an issue" removed from emails until Story 4.6 (D17, FR22, FR38, FR41, FR45). **F17:** only sector items rated importance ≥ 3 (`SECTOR_WAKE_MIN_IMPORTANCE`) wake a quiet ticker (FR14, FR16, D19, Stories 3.9, 3.10). **F18:** macro runs first; soft deadlines macro 05:05 and sector 05:15 ET (D7, FR11, FR16, NFR15, §4.4, Stories 3.5 AC5, 3.9). **F19:** revenue (TTM) derived as market cap ÷ price-to-sales on the free Finnhub plan; a commercial vendor is still required (FR12, FR42, Story 3.9, §7 risk 3). **F20:** visual redesign, new **Story 2.9** in E2; Story 2.8 AC4 (fonts) and AC5 superseded (§3, §7.1 C19). Hosting and Google Cloud trial-end facts in §4.2; new Story 6.4 AC6 (pre-invite gates: data license, counsel, PO box, production models, `ticker_digests` access lock (L1), Supabase leaked-password protection, Google Cloud trial-end decision); §7 risks 11–13; §7.1 C16–C18 marked resolved (PRs #6–#8), new C19; §8.5 follow-ups. 48 MVP stories. Re-sharded. | John (PM) / Sarah (PO) |
| 2026-10-03 | 0.7 | Founder growth and feature decisions of 2026-10-03 (§1.3.2 F21–F25, §1.0), with the competitor research of the same date (§1.2). **F21:** users first, not revenue (§1.1). **F22:** mostly free, no paid tier for the MVP or beta; the "for compensation" note; the data license is still required; cost per user-day becomes critical (§1.1, §1.3 Business, NFR18, E7 item 13). **F23:** organic growth, no paid ads; channels and messaging rules (new §1.6, NFR1; new Stories 11.5 referral invites and 11.6 public sample briefs). **F24:** four differentiators after the current milestone: new **E11 Differentiators & growth** with Stories **11.1** (connect-the-dots themes), **11.2** (learn as you read; E7 item 2's glossary part moves here), **11.4** (text-message brief and replies; 11.3 is a pointer to 8.2), and Story **8.2** (what changed in filings) promoted from E8 with new AC4–AC5. **F25:** beta target segment (investors at 2+ brokers) and success measures (§1.6; new Story 6.6 AC5, day-28 retention). New PM defaults **D22** (build order 11.1 → 11.2 → 8.2 → 11.4) and **D23** (cost levers if the beta runs over $0.25 per user-day). §7 risks 14–17; §8.6 follow-ups (including the early 10DLC registration and business-identity decision). MVP story count unchanged at 48; E8–E11 are post-MVP. Re-sharded, with a new shard for E11. | John (PM) / Sarah (PO) |
| 2026-10-04 | 0.7.1 | Founder decision **F26, web-first** (§1.3.2, §1.0): the website is the product; email and SMS are optional notification add-ons. Wording only, no behaviour change. §1.0 summary, §1.1 and §1.3 "Business" (the Sept 16 "email-first" is launch channel order, which still holds), §3 interaction paradigm, core screens (Settings "Notifications"), email layout and platforms, FR45 (email framed as an optional notification; "Read your full brief online"; footer line). Web copy, email templates, `docs/front-end-spec.md` §1.2.1 and CONTRACTS #brief-email updated in the same PR. New §8.7 counsel follow-ups. No story text changed; shards re-stamped. | John (PM) |
| 2026-10-04 | 0.7.2 | F7 amended (founder, 2026-10-04): brief writing (composer and the reviewer's rewrite, `MODEL_COMPOSER`) defaults to `claude-haiku-4-5`; research and the compliance reviewer stay on `claude-sonnet-5` (§1.3 "Models", §1.3.2 F7, §4.2). No renumbering. Re-sharded (headers only). | Dev (James), for PM review |
| 2026-10-04 | 0.7.3 | Founder decision **F27** (§1.3.2): more numbers on each web stock card (company figures, price move and 52-week range, price-history figures behind `TECHNICALS_ENABLED`, a plain explanation for every figure), all from data by code. New Story 3.11 (E3). Story 11.2 notes its first slice. | Dev (James), per founder via team lead |

### 1.6 Go-to-market (beta) *(v0.7, F21–F25)*
- **Who it's for first:** US investors with accounts at **two or more brokers**. Broker AI (Schwab Portfolio Insights, Robinhood, Public) only sees its own accounts, and Google Finance has no email. We cover everything they own, in their inbox, with sources.
- **Positioning:** "Know what happened to everything you own, before the open, with sources." Educational and cited, the opposite of the 2026 trading-agent trend. Never promise returns, never imply advice (NFR1), no brand name presented until one is chosen (F14).
- **Beta success measures** (computed in Story 6.6; 5–25 users over 4–6 weeks):
  - **Day-28 retention of daily opens:** the share of users who signed up at least 28 days ago and opened the full brief page (`/briefs/[date]`, signed in) on at least 3 of the last 5 trading days. Target ≥ 40%. Opens are counted from first-party page views, not email pixels (D16); this works even while email links are untracked (F15).
  - **Weekly survey score** ("Was this week's brief useful? 1–5", FR38): average ≥ 4.0, with at least half of active users answering.
  - **Cost per active user-day** (NFR18): ≤ $0.25, 7-day average; D23 applies if it runs over.
  - Watched but not targets: web chat use, flag rate, citation coverage, on-time % (Story 6.6 AC3).
- **Channels, in order** (no paid ads, F23): (1) the founder's own network, hand-picked invites; (2) **referral invites**, a few per user (Story 11.5); (3) **borrowed audiences**: a newsletter sponsorship or a creator mention, each approved by the founder; (4) **public sample briefs** on popular tickers, only after the data license and counsel allow public display (Story 11.6); (5) a **launch moment** on Product Hunt or Hacker News when the product is polished and the beta can grow. Reddit: follow each subreddit's self-promotion rules; no covert promotion.
- **Gates still apply:** nobody but the founder is invited until the Story 6.4 AC6 pre-invite gates are signed (data license, counsel, PO box, production models, and the rest). Free does not change that.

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
- **FR11:** A scheduled pipeline runs on NYSE trading days only, in stages collect → ticker analyst + macro → composer → reviewer (+ compliance adjudicator, FR39) → deliver. *(v0.6, F18: inside the analyze window the order is macro first, then the shared sector step, then the ticker analysts.)* The one exception is the Sunday week-ahead run (FR40). Each stage can be rerun on its own via `run.py --stage --date [--user] [--dry-run]` and is idempotent per date.
- **FR12:** Collect builds the set of **unique** tickers across active users' holdings and, per ticker, stores quote (nullable), news, EDGAR filings since the last run (material forms), earnings, and dividends in `raw_ticker_data`. Partial failures are recorded in `errors[]` and are never fatal. *(v0.5, F9)* It also stores, per ticker: the **SEC SIC industry code** and description from EDGAR (free; cached, refreshed at most daily; none for most ETFs and funds), **key company figures** from the `MarketDataProvider` when the licensed plan provides them (for example P/E, EPS, revenue, market cap, each nullable, with an as-of date), and **commentary items** the provider supplies (for example analyst rating changes; *v0.6, F11:* collected only while `COMMENTARY_SECTION_ENABLED=true`, otherwise none are requested). *(v0.6, F19)* On Finnhub's free plan there is no revenue total, so revenue (TTM) is derived as market cap ÷ price-to-sales from the same response, and is null ("not available") when either is missing. A failure of these three sources is recorded (`industry:`, `fundamentals:`, `commentary:`) and, like a quote failure, never blocks the quiet-ticker shortcut (CONTRACTS §raw-ticker-data).
- **FR13:** Market data comes through a `MarketDataProvider` interface. Finnhub is the first adapter, and swapping vendors needs no change outside the adapter and config.
- **FR14:** Quiet-ticker shortcut: when a ticker has no news, no filings, no earnings/dividend event within 7 days, and |change_pct| < 1.0 (or no quote), write a template digest with `materiality: 0` and no LLM call. Mutual funds always take this path (D9). *(v0.5, F9)* The rule also requires no commentary items for the ticker and no shared sector item for its SIC industry that day; shared macro news alone does not wake a quiet ticker (D19). *(v0.6)* Only a sector item rated importance ≥ `SECTOR_WAKE_MIN_IMPORTANCE` (default 3) counts (F17), and commentary counts only while `COMMENTARY_SECTION_ENABLED=true`, because none is collected otherwise (F11). D19 was confirmed by the founder (F10). A quiet digest has all four sections empty, so the brief shows **"Nothing new"** in each (FR42). Key figures, when collected, may still be shown for a quiet ticker because they come from data, not the LLM.
- **FR15:** The ticker analyst writes one shared digest per ticker per day (CONTRACTS §ticker-digest). It uses `web_search` restricted to the allowed-domain list with bounded `max_uses`, validates structured output, and every development cites ≥ 1 source id. *(v0.5, F9)* The digest is organized in the **four sections of FR42**, and every item carries an **importance rating** (FR43). The analyst researches all four sections for that ticker, attaching shared sector and macro items (FR16) only where it can state a reasonable link to this company. Key figures are copied by code from collected data, never written by the model.
- **FR16:** The macro agent writes one market digest per day (CONTRACTS §market-digest): index proxies, today's economic calendar, Fed events, and cited themes. *(v0.5, F9)* The research stages also produce two **shared, cited item lists** that ticker analysts draw on: macro and policy items (from the macro stage) and sector and industry items (collected once per SIC industry per day, not once per ticker). Their LLM usage is recorded under its own stage name (FR17). The Architect decides whether sector collection is its own call per industry or part of the macro stage; either way, under the D4 budget cap it degrades like the analyst (sector items then come only from what each analyst finds) and never blocks macro, compose, or review. *(v0.6, as built)* Sector collection is its own call per industry (stage `sector`), run inside the analyze job after macro and before the analysts. Macro has a soft deadline of 05:05 ET and the sector step 05:15 ET (F18, NFR15). Each sector item carries an industry-level importance rating, used by the wake rule (F17).
- **FR17:** Every LLM call records model, input/output tokens, and estimated USD cost (stage, symbol or user, date). The pipeline enforces the daily budget with the degradation and alerts in D4/D5.

**Brief composition, review & delivery**
- **FR18:** The composer writes one brief per user with ≥ 1 holding, per CONTRACTS §brief. In `format_only`: items are ordered by materiality only (ties broken by symbol), `intro` is general educational context, and `relevance_to_goals = ""`. In `goal_aware`: materiality × position weight, and goal framing. Length, tone, glossary, interests, and exclusions shape the output in both modes. *(v0.5, F9)* A holding's `materiality` is the **highest importance rating among the items that user can see** for it (0 when there are none; commentary counts only while the commentary switch is on, F11), so holding order still follows FR18. Inside each holding the four sections keep their fixed order (FR42), and items inside a section are sorted by importance, highest first (FR43). The composer may shorten or re-word items for length and tone, but it never changes an item's section, importance rating, attribution, or sources, and never moves an item between sections.
- **FR19:** The composer also produces `sms_text` ≤ 600 characters (without footer/link), even when SMS is disabled, so the output stays contract-complete. *(v0.5, F8)* It also produces `email_teaser`: 2–4 plain sentences (≤ 400 characters, no link, no disclaimer) that say which holdings have something new today, holdings first (O5). The email body is built from it (FR45).
- **FR20:** The reviewer checks every brief against the advice policy: no buy/sell/hold/trim/add, no timing calls, no price targets, no allocation %/$, no predictions stated as fact, no tax/legal determinations, every item has ≥ 1 source URL on an allowed domain, and nothing beyond the active personalization mode. Deterministic code checks run first, then the LLM verdict. The LLM verdict also says whether a passing brief is **borderline** (it passes, but the reviewer noted a policy concern); a borderline pass goes to the compliance adjudicator (FR39). *(v0.5, F9)* The reviewer also checks the four-section content (the email teaser included):
  - **Importance ratings:** each is an integer 1–5 (deterministic check). The LLM flags any rating, label, or surrounding text framed as price impact or as a recommendation (for example "Importance 5/5: expect a big move" or "high importance, worth acting on").
  - **Macro & policy items:** each states its link to the company (deterministic: the link field is not empty). The LLM flags any item that predicts the effect on the stock.
  - **Market commentary items:** each names its source and has a source URL (deterministic). The LLM flags any item that restates the commentary as our own view or endorses it. Commentary must not appear in any brief while `COMMENTARY_SECTION_ENABLED=false` (FR44, F11; deterministic).
- **FR21:** A brief that fails review is rewritten once and re-reviewed. If it still fails, it goes to the compliance adjudicator (FR39) when every remaining failure is an LLM judgment; a deterministic-check failure is never sent to the adjudicator and is flagged directly. If the adjudicator does not return "clear" with citations (or the brief failed a deterministic check), the brief is `flagged`, not sent, and the founder is alerted with the review notes. If it is still unresolved at the user's delivery time, the deliverer sends the content-free delay notice instead (once, same skip rules). Release before 12:00 user-local sends the brief; Discard or noon sends nothing further (O1).
- **FR22:** Rendering produces email HTML + plain text with `DISCLAIMER_LONG`, the postal address, an unsubscribe link, "Report an issue", and first-party tracked links (D16). *(v0.6, F15/F16: until Story 4.6 ships, links go straight to the site unless `LINK_TRACKING_ENABLED=true` and `LINK_SIGNING_SECRET` is set, and the email has no "Report an issue" link.)* *(v0.5, F8)* The email is the **teaser** of FR45, not the full brief; the full four-section brief is rendered on the web brief page (FR27). SMS rendering is body + link + SMS footer, passed through `to_gsm7` (D13). `--dry-run` sends nothing and writes `out/<user_id>/brief.html`, `brief.txt`, `sms.txt`, and `digests.json` per user.
- **FR23:** The deliverer runs every 15 minutes, all day, every day (O6), and sends each `ready` brief whose user-local delivery time has arrived. It records a `deliveries` row per channel, never double-sends (idempotent on brief + channel), and marks briefs `delivered`, `failed`, or `skipped`. The same rules deliver Sunday week-ahead briefs (FR41).
- **FR24:** The deliverer skips email when `email_unsubscribed`, and skips SMS when `SMS_ENABLED=false`, `sms_opted_out`, or not `phone_verified`.
- **FR25:** Every brief email carries `List-Unsubscribe` and `List-Unsubscribe-Post: List-Unsubscribe=One-Click`. `GET /unsubscribe?token=` changes nothing and shows a confirm button. `POST /api/unsubscribe` verifies the HMAC in constant time, sets `email_unsubscribed`, and inserts an `email_unsubscribe` consent row.
- **FR26:** Email bounces and complaints from the provider webhook set `deliveries.status` and suppress further email to that address, and the founder is notified.
- **FR27:** The brief archive (`/briefs`, `/briefs/[date]`) shows the user's own past briefs rendered from structured items, in the O5 order, with sources linked and the disclaimer shown. *(v0.5, F8/F9)* `/briefs/[date]` is now **the full brief** that the email teaser links to: each holding shows the four sections in the fixed FR42 order, "Nothing new" for empty sections, each item's importance label (FR43), and key figures in the Company section. *(v0.6, F11)* While the commentary switch is off, the Market commentary section shows "This part of the brief is coming soon." for every reader. Flagged briefs show "delayed for a quality check" while releasable and "unavailable" once discarded or past noon. Sunday week-ahead briefs appear in the archive, labeled "Week ahead". Auth and RLS are enforced.
- **FR28:** `/admin` (restricted to `ADMIN_EMAILS`) shows today's pipeline runs and stage status, LLM spend vs. budget, the flagged-brief queue (review notes, the adjudicator's verdict and citations when it ran, Release/Discard), invites (create link tokens with optional email binding and the D3 gate, show the link once, revoke, cap usage), and issue reports.

**Educational chat**
- **FR29:** Web chat at `/chat` goes browser → `POST /api/chat` (session verified) → chat service `POST /chat` (shared secret), per CONTRACTS. The disclaimer is permanently visible.
- **FR30:** The chat assistant uses only the tools `get_todays_brief`, `get_holdings`, `get_ticker_digest(symbol, date)`, and `search_knowledge_base(query)`. There is no web access. The system prompt includes experience and chat style (plus goals/horizon/risk only in `goal_aware`). *(v0.5, F9)* `get_ticker_digest` returns the four sections and importance ratings; commentary items are returned only to users allowed to see them (FR44). *(v0.6, F11: while the switch is off the commentary list is always empty, for everyone.)*
- **FR31:** Directive questions ("should I sell?", "what % in X?") get an educational reframe: questions to consider, things to research, and a suggestion to consult a licensed professional. Answers cite brief, digest, or KB sources.
- **FR32:** Code inserts `DISCLAIMER_SHORT` in the first reply of each day per channel (web chat, and SMS once enabled; email chat is removed by F8), and `DISCLAIMER_SMS` on SMS replies, per the plan and D13.
- **FR33:** **REMOVED from the MVP by F8 (2026-09-30).** Brief emails are no-reply; users ask questions in the web chat (FR29), and later by SMS (FR34). The number is kept so later FRs don't renumber. Original text, kept for history: Users can reply to a brief email. The inbound webhook (signature verified) matches the sender to a verified email, strips quoted history, answers in-thread, and stores both turns. Unknown senders get one generic reply with no data access, **only when `EMAIL_REPLY_UNKNOWN_SENDERS=true`** (opt-in; default false for the founder beta). Only the unambiguous opt-out phrases in CONTRACTS unsubscribe; the confirmation includes a "Turn emails back on" link (O4).
- **FR34:** The SMS inbound webhook (Twilio signature verified) handles opt-out, opt-in, and help messages **before any LLM call and regardless of `SMS_ENABLED`**. Which words and phrases count is defined only in CONTRACTS (Cross-service conventions, SMS keyword and plain-language rules); this PRD does not list them, so the two can't drift apart. Conversational SMS replies run only when `SMS_ENABLED=true`.
- **FR35:** The curated KB is versioned markdown (Investor.gov, FINRA, Fed, and BLS-sourced explainers written in-house, with source URLs). Ingestion supports optional embeddings with a full-text fallback, and `chat_focus` weights retrieval.
- **FR36:** Per-user daily chat caps (D11) return a friendly limit message without calling the model.

**SMS channel (flag-gated, for launch readiness)**
- **FR37:** When `SMS_ENABLED=true`: phone capture with OTP verification, SMS consent capture (exact text) in `consents`, a double opt-in confirmation text, and brief SMS delivery at ≥ 08:00 local (D8). **A STOP applies to the phone number, not just the account**: it counts even when it was sent before the user signed up, or from a number that matches no account. After a STOP, nothing is texted to that number until it has fresh consent (the web checkbox again, or START from that number), plus OTP verification. The rules are in CONTRACTS ("A prior opt-out follows the number", SMS-001).

**Feedback & metrics**
- **FR38:** "Report an issue" (per brief) and a weekly one-question "Was this week's brief useful? (1–5)" survey are stored and viewable in `/admin` (D17). *(v0.6, F16: the email link to the report form is added once its page exists, Story 4.6.)*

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
- **FR41:** Settings has a **"Sunday week-ahead email"** switch. **PM default: on** for new and existing users (founder to confirm). It is delivered at the user's usual delivery time, in their channel(s), by the normal deliverer with the normal skip rules (FR23–FR24); an email unsubscribe stops it too. The email has the same disclaimer, postal address, unsubscribe link, and "Report an issue" link as a daily brief (*v0.6, F16:* no "Report an issue" link until Story 4.6), and the subject says "Week ahead". The dashboard's "next delivery" includes Sunday when it is on. A user with it off gets nothing on Sundays. *(v0.5, F8)* Like every brief email, it is no-reply and follows the FR45 teaser format: a short summary of the week's key dates (at most three named) and a link to the full week-ahead page on the website.

**Four-section research and importance ratings (F9)**
- **FR42:** Every ticker's research is organized, stored, and shown in **four sections, always in this fixed order**. Each ticker gets its own research for all four, as they relate to that ticker.
  1. **Company:** news specific to the company (press releases, CEO statements, government funding or contracts, research breakthroughs, signed deals, mergers and acquisitions, filings), plus **key figures** (for example P/E, EPS, revenue, market cap) from the licensed market-data provider (FR12; *v0.6, F19:* on the free Finnhub plan revenue is derived and shown as approximate, or "not available"). Usually the largest section. Key figures are shown as a neutral "Key figures" line with their as-of date and source; they are data, not news items, and have no importance rating.
  2. **Sector & industry:** industry-wide developments, scientific discoveries, and supply-chain news that concern the company's industry. Tickers are mapped to industries with **free SEC SIC codes from EDGAR**, not licensed GICS. A ticker with no SIC code (most ETFs and funds) gets sector items only when the analyst finds news about its stated focus.
  3. **Macro & policy:** the economy, the Fed, and federal or government policy, **only with a reasonable, stated link to the company**. An item may say what happened and why it relates to the company. It **never predicts the effect on the stock** (NFR1, FR20).
  4. **Market commentary:** third-party summaries and commentary (for example Yahoo Finance or Motley Fool-style distillations) and analyst rating changes. **Always attributed** to the named source, never endorsed or restated as our view, and **summarized and linked only**, never republished (NFR7). Shown only to allowed users (FR44; *v0.6, F11:* while switched off, everyone sees "This part of the brief is coming soon."). Social-media posts by prominent investors are out of the MVP (E7 item 22).
  - **Shared items, per-ticker attribution:** macro and sector items may come from shared collection (FR16), but each is attached to a ticker only with its stated link to that company, and is rated for that company (FR43).
  - **Empty sections:** a section with no items shows **"Nothing new"**. A quiet ticker (FR14) shows "Nothing new" in all four sections with no LLM call. Degraded digests follow CONTRACTS §degraded-digests: limited-coverage items go in the Company section; coverage-unavailable shows the existing "coverage unavailable" line instead of four "Nothing new" sections, so a failure never looks like a quiet day (NFR16).
  - **Where it shows:** the full brief page (FR27). The email is a teaser (FR45). The chat tool `get_ticker_digest` returns the sections too (FR30).
- **FR43:** **Every news item gets its own importance rating, an integer from 1 to 5, assigned by the LLM.** It measures **how significant the news is to the company**. It is never a likely price direction, a price impact, or a call to act. Rubric:
  - **5 = major:** merger or acquisition, CEO change, earnings report, major lawsuit or regulatory action.
  - **4 = significant:** large contract, guidance change, major product launch.
  - **3 = notable:** new product, mid-size deal.
  - **2 = minor.**
  - **1 = routine** mention or filing.
  - **Display:** a neutral number and label, for example "Importance 4/5". No green/red, no up/down arrows, no colour or icon that suggests good or bad (§3). Items inside a section are sorted by importance, highest first, then newest first.
  - **Use in ordering:** a holding's `materiality` is its highest visible item importance (FR18). The quiet-ticker template has `materiality: 0`. Degraded items have no rating and display "Unable to determine accurate importance rating" (D21, F12).
  - **Review:** the reviewer flags any rating framed as price impact or a recommendation (FR20). The NFR4 and NFR26 eval sets gain such cases.
- **FR44:** **The Market commentary section is gated until securities counsel approves it.** `COMMENTARY_SECTION_ENABLED` (server env, **default `false`** in every environment). *(v0.6, F11, replacing the v0.5 rule and D20)* While it is false, for **every** reader, the founder and admins included: commentary is **not collected** (no provider call) and **not researched** (no LLM tokens), it never wakes a quiet ticker, digests and briefs carry an empty commentary list, the chat tool returns none, and the web brief page shows the section with the text **"This part of the brief is coming soon."** (not "Nothing new", and not hidden). The founder may later replace this category with a different one. *Original v0.5 text, kept for history: ~~while false, commentary items are researched and stored, but appear only in the briefs of users in `ADMIN_EMAILS`; for everyone else the section is hidden (D20).~~* Setting it to `true` requires the signed launch-checklist item from Story 6.4 and a CONTRACTS change-log entry, like `goal_aware` (NFR3). It overlaps E9 (bull/bear cards) and E10 (sentiment): counsel should review them together, and neither may reuse commentary content before its own gate.
- **FR45:** **Brief emails are one-way teasers (F8).** Every brief email (daily, week-ahead, and the delay notice) is sent from a **no-reply address** (`EMAIL_FROM`, for example `no-reply@<sending domain>`) with **no Reply-To header**. The daily email body contains, in order: the title; the `email_teaser` text (FR19); a short list of the holdings with something new (symbol plus that holding's top headline, at most 5, derived by code, holdings first per O5); a **"Read your full brief"** link to `/briefs/[date]` (signed `/r/` link, D16); an "Ask a question in chat" link to `/chat`; and the normal footer (`DISCLAIMER_LONG`, postal address, unsubscribe link, "Report an issue"). *(v0.6, F15/F16: until Story 4.6 ships, both links go straight to the site (`LINK_TRACKING_ENABLED=false`), and the footer has no "Report an issue" link.)* The footer also says "This mailbox isn't monitored. To stop these emails, use the unsubscribe link." The email carries both one-click unsubscribe headers (FR25). There is **no inbound email processing** in the MVP. The SMS brief keeps its own format (D13), and replies by SMS stay as specified (FR34, FR37). *(v0.7.1, F26)* The email is an **optional notification**, not the product: the brief itself lives on the website. The link reads **"Read your full brief online"**, the footer adds "Your briefs live on the website; this email is a short summary.", and the settings link is "Email settings". Turning the email off never removes access to briefs on the site.

### 2.2 Non-Functional Requirements

**Compliance & content safety**
- **NFR1:** The product never describes itself as an "adviser/advisor" or "recommendation" service. No buy/sell/hold language, price targets, allocation suggestions, projections, or performance claims appear in any UI, email, SMS, or marketing copy. *(v0.7, F23)* Marketing, sample briefs, referral messages, sponsorship copy, and launch posts follow the same rule: no promised returns or "beat the market" claims, no implied advice.
- **NFR2:** Disclaimers are inserted by code from the CONTRACTS constants, never by the model. Changing a disclaimer bumps `DISCLAIMER_VERSION`.
- **NFR3:** `format_only` is the default in every environment. Enabling `goal_aware` requires a recorded lawyer sign-off (a Launch Checklist item) and a CONTRACTS change log entry.
- **NFR4:** The advice-policy eval (~50 adversarial prompts, including multi-turn) passes **100% of hard rules** in CI. It blocks merges that touch prompts, policy modules, model config, or the KB. *(v0.5, F9)* It includes cases where an importance rating is framed as price impact or a recommendation, macro items that predict a stock effect, and commentary restated as our view; all must fail.
- **NFR5:** Recordkeeping: for every brief and chat turn, keep the prompt/context inputs (or references), model ID, output, reviewer verdict and notes, and source URLs. When the compliance adjudicator runs (FR39), also keep its verdict, citations, reason, model ID, and `corpus_version`.
- **NFR6:** Consent is captured with exact text, version, timestamp, IP, and user agent. Opt-outs take effect **before the next send** (well under the 10-business-day limit). Exactly one confirmation message is sent.
- **NFR7:** News is summarized and linked, never republished in full. Vendor display terms are honored, and non-founder users are gated on a commercial license (D3). *(v0.5, F9)* This covers Market commentary (attributed summaries and links only) and key figures (shown only under the provider's display terms).
- **NFR8:** Email meets CAN-SPAM (working unsubscribe, postal address, non-deceptive headers) and has SPF, DKIM, and DMARC on the sending domain. *(v0.5, F8)* Brief emails come from a no-reply address; the unsubscribe link and one-click headers are the opt-out mechanism CAN-SPAM requires.

**Security & privacy**
- **NFR9:** RLS is enabled on every table. User tables are own-row only, shared research tables are read-only to authenticated users, and raw/KB/usage/admin tables are service-role only. An automated test proves user A cannot read user B's rows.
- **NFR10:** Secrets live in GCP Secret Manager and Vercel env, never in the repo. The service-role key is used only server-side. *(v0.6, F13)* In production there is no Anthropic API key at all: Cloud Run signs in to Claude with Workload Identity Federation. An API key is allowed only for local development and must never be set in Cloud Run.
- **NFR11:** All webhooks verify signatures (Twilio, email events; the inbound email webhook is removed by F8). The chat service rejects requests without a valid `X-Service-Secret` (constant-time compare).
- **NFR12:** No brokerage credentials, SSNs, or account numbers are collected. Only the fields in CONTRACTS are stored.
- **NFR13:** Admin routes are checked server-side against `ADMIN_EMAILS`. A client-side check alone is never enough.

**Reliability & timeliness**
- **NFR14:** ≥ 98% of briefs are delivered within 10 minutes of the scheduled time on trading days, and ≥ 95% of trading days finish all stages without a manual rerun.
- **NFR15:** Stage deadlines (ET): analyze 05:45, compose 06:15, review 06:50. *(v0.6, F18)* Inside the analyze window there are two soft deadlines: macro 05:05 (`DEADLINE_MACRO_ET`) and the shared sector step 05:15 (`DEADLINE_SECTOR_ET`). At a soft deadline no new call starts, calls still running are cancelled, and the stage's fallback is written, so the analysts always start in time. If a Message Batch hasn't finished by `deadline − 10 min`, the pipeline cancels it and completes the remaining requests with the synchronous API.
- **NFR16:** A failed ticker or user never blocks others. A failed, over-budget, or late ticker gets a degraded digest ("limited coverage" or "coverage unavailable") exactly as defined in CONTRACTS §degraded-digests. A missing digest row renders as "coverage unavailable today" for that holding. **A failed source is never shown as quiet:** if a ticker's news, filings, or whole collection failed (a `news:`, `filings:`, or `collect:` error), it gets "coverage unavailable", not the quiet template, even when it otherwise meets the quiet rule (CONTRACTS, quiet-ticker rule, QUIET-001). Mutual funds are the one exception (D9).
- **NFR17:** EDGAR uses a single process-wide limiter (≤ 10 req/s total) and a declared `SEC_USER_AGENT`. Vendor adapters respect rate limits with backoff on 429.

**Cost**
- **NFR18:** Cost per active user-day is measured from day 1 (LLM + data + delivery + infra). Directional target ≤ $0.25 at 25 users. The daily LLM budget is enforced (D4). *(v0.7, F22)* The product is free and the founder pays every user's cost, so this target is critical: it is a beta success measure (§1.6), D23 sets the cost levers if it is missed, and every E11 feature and Story 8.2 records its added cost (including SMS segments, Story 11.4) before it is turned on for everyone.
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

- **Experience vision:** calm, trustworthy, fast to scan. "Read it in 2 minutes before work." Silence is meaningful ("Nothing notable" for quiet holdings; "Nothing new" for an empty section, F9).
- **Interaction paradigm:** read-first. *(v0.7.1, F26)* **The web app is the product:** the daily brief lives on the site (dashboard, full brief pages, archive, chat). Email and SMS are optional notifications that point to it, and copy says so ("will be ready", "short summary", "Notifications"; see `docs/front-end-spec.md` §1.2.1). *(v0.5, F8)* The email is a one-way teaser that brings the user to the web; the **web brief page is the primary reading surface**, and the web also holds the archive, settings, and chat. Onboarding takes ≤ 5 minutes across 3 steps (account → holdings → preferences).
- **Core screens:** Signup/Login · Onboarding: Holdings (autocomplete + CSV) · Onboarding: Preferences questionnaire (mode-aware) · Dashboard · Brief archive list · Brief detail · Chat · Settings (notifications: email on/off and time, SMS coming soon; preferences; delete account) · Unsubscribe confirm · Legal pages · Report issue · `/admin` (runs, spend, flagged queue, invites, reports).
- **Email brief layout (F8, v0.5): a one-way teaser.** Sent from a no-reply address. Title → `email_teaser` (2–4 sentences) → holdings with something new (symbol + top headline, at most 5, holdings first per O5) → **"Read your full brief"** button/link (*v0.7.1, F26:* labelled "Read your full brief online") → "Ask a question in chat" link → footer (disclaimer, "Your briefs live on the website", postal address, unsubscribe, Report an issue, "This mailbox isn't monitored…"). No "reply to this email" wording anywhere. *(v0.6: links go straight to the site until Story 4.6, F15; no "Report an issue" link until then, F16.)* *Previous layout (v0.4), now used by the web brief page below:* title → at a glance → intro → items with material news → quiet holdings → market overview → upcoming events → learning note → disclaimer + footer. Details: `docs/front-end-spec.md` §4.10 (UX to update).
- **Web brief page layout (`/briefs/[date]`, F9, v0.5; UX to specify):** title → at a glance (derived from items; no new model output) → 1–2 sentence intro → **holdings with something new** (O5 order, FR18), each showing the four sections in the fixed order **Company** (with a "Key figures" line) → **Sector & industry** → **Macro & policy** → **Market commentary** (*v0.6, F11:* while the switch is off, every reader sees "This part of the brief is coming soon."; the v0.5 "hidden for non-founder users" rule, D20, is replaced). Each item: headline, short summary, **"Importance n/5"** label (or "Unable to determine accurate importance rating" on code-built items, F12), source links; macro items show their stated link to the company; commentary items start with the source's name ("According to …"). An empty section shows "Nothing new". → quiet holdings ("Nothing new" in all four sections, shown compactly) → market overview → upcoming events → learning note → disclaimer + footer.
- **Sunday week-ahead layout (FR40; UX to specify).** *(v0.5, F8)* The email is a no-reply teaser (up to three key dates and a link); the layout below is the web week-ahead page: title "Week ahead" + date range → 1–2 sentence intro → your holdings' dates this week (grouped by day: earnings, ex-dividend, other scheduled events) → holdings with nothing scheduled (one line) → market calendar (economic releases, Fed, holidays or early closes) → learning note → disclaimer + footer. Dates and times are shown in the user's timezone. No price moves, no forecasts.
- **Settings** gains a "Sunday week-ahead email" switch (FR41). **`/admin`** flagged items show the adjudicator verdict and citations (FR28).
- **Content tone:** neutral, factual, never urgent or directive. Avoid buy/sell colour semantics: price moves use +/− text, not green/red alone. *(v0.5)* Importance labels use one neutral style for every value (no green/red, no arrows, no "hot" icons); a 5 must not look like a signal (FR43). *(v0.6, F20)* Green and red are used only for factual price moves, always next to the +/− number.
- **Accessibility:** WCAG 2.2 AA (NFR23).
- **Branding:** none yet. ~~Use a simple, legible system-font design.~~ *(v0.6)* The brand name is undecided: "Investing Brief" is a working description and must not be presented as the brand in anything users or the public see (F14). The visual style is the "modern finance app" look of F20 (dark-first with a light theme, Geist and Geist Mono, one accent colour, green/red only for factual price moves, neutral importance labels, strong separation between holdings, colour-coded rules for the section categories), built in Story 2.9 and specified in `docs/front-end-spec.md`. Don't use "advisor" or AI-hype wording (brief R10).
- **Platforms:** responsive web (mobile-first), which is the product (F26), plus HTML email notifications for Gmail, Apple Mail, and Outlook. SMS notifications stay "coming soon".

---

## 4. Technical Assumptions
*(Summary of the approved plan as implemented; the Architect owns the details.)*

### 4.1 Repository structure: **Monorepo**
`apps/web` (Next.js, App Router, TypeScript, Tailwind) · `services/research` (Python 3.12 pipeline) · `services/chat` (Python 3.12 FastAPI) · `supabase/migrations` · `infra/` · `scripts/` (e.g. `seed_securities.py`) · `docs/` (brief, PRD, CONTRACTS) · `.devcontainer/` · `.github/workflows/ci.yml`.

### 4.2 Service architecture
- **Hosting (v0.6, as set up):** Vercel (web), Google Cloud Run Jobs and a Cloud Run Service (backend), and Supabase (database and sign-in). The Google Cloud free trial ends **2026-12-30**, so the founder must decide before then how to keep paying for it (§7 risk 11). Google Cloud budget alerts are set at $10 and $20.
- **Web:** Next.js on Vercel (the repo currently pins Next 16.x; see §7.1), with the Supabase SSR client and server actions/route handlers.
- **Database:** Supabase Postgres + Auth + RLS + pgvector. All three services share the schema, and `docs/CONTRACTS.md` defines the JSON shapes.
- **Research:** Cloud Run **Jobs** triggered by Cloud Scheduler (pipeline at 04:30 ET on trading days; deliverer every 15 min, all day, every day). CLI entry `research.run`.
- **Chat:** a Cloud Run **Service** (FastAPI) with `/chat`, `/webhooks/sms`, and `/webhooks/email-events`. *(v0.5, F8: `/webhooks/email`, the inbound email endpoint, is removed from the MVP.)*
- **External:** Claude API, called directly from Anthropic and signed in from Cloud Run with Workload Identity Federation, with no stored API key (F13; Vertex AI rejected) (`claude-sonnet-5` by default during founder-only testing, with brief writing on `claude-haiku-4-5` (F7, amended 2026-10-04); `claude-opus-5` or per-agent choice before other users (F7); per-agent `MODEL_*` env overrides; `fallbacks="default"` is sent only to the Opus 5/5.5 and Fable 5/5.1 models, `web_search` with allowed domains, Batches, refusal fallback) · SEC EDGAR · Finnhub via `MarketDataProvider` · FRED · Resend (outbound email only; no inbound email provider in the MVP, F8) · Twilio (flag-gated) · optional Voyage embeddings (FTS fallback).
- **Secrets:** GCP Secret Manager + Vercel env. **Feature flags:** `PERSONALIZATION_MODE`, `SMS_ENABLED` (+ `NEXT_PUBLIC_*` mirrors), plus proposed `DATA_LICENSE_CONFIRMED`, `BETA_MAX_USERS`, `ADMIN_EMAILS`, `ADMIN_ALERT_EMAIL`, `LLM_DAILY_BUDGET_USD`. v0.4 proposes (Architect to confirm): `WEEK_AHEAD_ENABLED` (global kill switch for FR40, default true) and `MODEL_COMPLIANCE_ADJUDICATOR`. The adjudicator should have no off switch in production: turning it off would only mean more held briefs, never fewer. *(v0.5)* New: `COMMENTARY_SECTION_ENABLED` (default false, FR44); `EMAIL_FROM` is a no-reply address. Removed by F8: `EMAIL_REPLY_TO`, `INBOUND_EMAIL_WEBHOOK_SECRET`, `EMAIL_REPLY_UNKNOWN_SENDERS`. *(v0.6)* New: `LINK_TRACKING_ENABLED` (default false, F15), `SECTOR_WAKE_MIN_IMPORTANCE` (default 3, F17), `DEADLINE_MACRO_ET` (05:05) and `DEADLINE_SECTOR_ET` (05:15) (F18), and the Claude Workload Identity settings (`ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_ORGANIZATION_ID`, `ANTHROPIC_SERVICE_ACCOUNT_ID`, optional `ANTHROPIC_WORKSPACE_ID`; F13). The full list is in CONTRACTS.

### 4.3 Testing requirements: **Unit + integration + E2E + policy eval**
- Web: Vitest unit tests (CSV parsing, questionnaire schema, delivery rules, unsubscribe tokens), and Playwright E2E (signup → holdings → questionnaire → archive) against local Supabase on `main`.
- Python: pytest with recorded fixtures (no network) for EDGAR/vendor adapters, and deterministic policy checks on known-bad samples. Ruff lint.
- Advice-policy eval (NFR4) as a gated CI job with the API key secret.
- RLS isolation test (NFR9). Pipeline dry-run against seed data in CI.
- Manual staging E2E before inviting anyone (Story 6.7).

### 4.4 Additional assumptions
- Brief date = user-local calendar date. The pipeline uses the NYSE trading calendar.
- Stage schedule and deadlines per D7/NFR15. Scheduler triggers vs. one chained job execution is the Architect's call, as long as the deadlines hold. *(v0.6, F18)* Macro runs first, then the sector step, then the analysts, all in the analyze job, with soft deadlines 05:05 and 05:15 ET (CONTRACTS §pipeline-schedule).
- Schema additions implied by this PRD (Architect to design; each lands with its story): LLM usage/cost ledger, pipeline run ledger, invites, issue reports/survey responses, link-click events, brief release audit fields, and consent types `sms_opt_in` and `email_resubscribe`.
- **v0.4 additions (Architect to design):** (1) the compliance corpus store (versioned documents and chunks, kept separate from the chat KB and service-role only), (2) an adjudicator verdict log (brief id, verdict, citations, reason, model, `corpus_version`, cost), (3) a borderline flag in the reviewer output, (4) week-ahead briefs: a brief kind (`daily` / `week_ahead`) or a separate table, the per-user switch (reusing `profiles.weekend_recap` is one option), and calendar fields (economic calendar, FOMC dates, market holidays, and pay dates) in the collected data if they are not already there.
- **v0.5 additions (Architect to design):** (1) SIC industry code and description per security (for example on `securities`, refreshed from EDGAR submissions) and the shared per-industry sector item store; (2) `raw_ticker_data` fields for key figures and commentary items; (3) the four `sections` and per-item `importance` in the ticker digest, and per-holding sections plus `email_teaser` in the brief (CONTRACTS §ticker-digest, §brief); (4) the shared macro and policy item list; (5) removal of the inbound email path (endpoint, env, provider setup, infra docs).

---

## 5. Epic List

| Epic | Title | Goal | Stories |
|---|---|---|---|
| E1 | Foundation & CI | Monorepo, schema/RLS, seeded securities, CI, and a deployable skeleton on Vercel + Cloud Run | 5 |
| E2 | Accounts, holdings & onboarding | Invite-gated users can sign up, consent, add holdings, set preferences, and manage settings | 9 (incl. SM-added 2.8, v0.6 2.9) |
| E3 | Morning research pipeline | Shared per-ticker digests in four sections with importance ratings + market digest produced daily within budget, plus Sunday calendar data | 10 (incl. SM-added 3.7, v0.4 3.8, v0.5 3.9–3.10) |
| E4 | Brief composition, review & delivery | Reviewed (with an adjudicator second opinion) briefs: a one-way teaser email on time and the full four-section brief on the web, with unsubscribe, archive, admin queue, and the Sunday week-ahead brief | 11 (incl. v0.4 4.8–4.10, v0.5 4.11) |
| E5 | Educational chat | Safe educational chat on the web, SMS keywords always on, policy eval in CI | 6 (5.5 removed by F8) |
| E6 | Launch readiness | Monitoring, runbooks, license/beta gates, SMS enablement, metrics, legal review, soak test | 7 |
| E7 | Post-MVP backlog | Titles only | (22 titles; item 1 moved into the MVP) |
| E8 | Research history *(post-MVP)* | A news timeline per holding, filing changes, and search over past briefs | 3 |
| E9 | Bull/bear cards *(post-MVP; counsel required)* | Balanced, cited, never-directive arguments per holding | 3 |
| E10 | Sentiment & trends *(post-MVP; counsel recommended)* | News-tone tracking over time and indicator trends | 3 |
| E11 | Differentiators & growth *(post-MVP; v0.7, F23–F24; after the current milestone)* | Connect-the-dots themes, learn as you read, the brief by text with replies, plus referral invites and public sample briefs; with Story 8.2 (filing changes), the four features no competitor combines | 6 (11.3 points to 8.2) |

**MVP story count:** 49 (E1–E6): v0.4's 45, minus Story 5.5 (removed by F8), plus Stories 3.9, 3.10, and 4.11 (F9), plus Story 2.9 (F20, v0.6), plus Story 3.11 (F27, v0.7.3). E8–E11 are post-MVP: don't start them before go-live (Story 6.7) and the counsel items they name. *(v0.7, D22)* After go-live, E11 and Story 8.2 go first, in the order 11.1 → 11.2 → 8.2 → 11.4.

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

### E3: Morning research pipeline
**Goal:** every trading day by 05:45 ET, each unique held ticker has a shared digest, organized in the four F9 sections with an importance rating on every item, and the market has one digest, within the daily LLM budget. Every Sunday, the coming week's calendar is collected for the week-ahead brief (Story 3.8).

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
5. *(v0.5, F9)* The digest shape now includes the four sections and per-item importance ratings (FR42–FR43, CONTRACTS §ticker-digest). The section and rating work is built in Story 3.10; this story's ACs 1–4 still apply to the reworked analyst.

**Story 3.5: Macro agent**
As a user, I want a short market overview so that I have context for my holdings.
1. One market digest per date, validating against CONTRACTS §market-digest.
2. Uses index ETF proxies, FRED/econ calendar, and Fed events. Themes cite sources.
3. On failure, writes a minimal digest (indices + calendar only), and the run continues.
4. *(v0.5, F9)* The macro stage also writes the shared, cited list of macro and policy items that ticker analysts attach to holdings with a stated link (FR16, Story 3.10). On failure the list is empty, and holdings' Macro & policy sections show "Nothing new" that day.
5. *(v0.6, F18)* Macro runs first in the analyze window (04:45 ET) with a soft deadline of 05:05 ET (`DEADLINE_MACRO_ET`): no new call after it, a call still running is cancelled, and the minimal digest of AC3 is written with an empty macro and policy list.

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
3. The chat service's `/chat` endpoint answers a seeded user through `PostgresStorage` with a fake model, storing `conversations` and `messages` rows. *(v0.5, F8: the inbound-email opt-out check is dropped with the inbound email path; unsubscribing is proven through `POST /api/unsubscribe` in Story 4.5.)*
4. A documented manual "founder loop" script runs in Codespaces with real keys (Claude, Finnhub, SEC UA; Resend optional): signup via invite → holdings → `research.run --stage all --dry-run` (from Postgres snapshot) → inspect `out/<user>/brief.html` (the teaser) and the full brief page → deliver to the founder's inbox (optional) → ask a question in the web chat → chat answer. The results are recorded in QA Results. *(v0.5, F8: was "reply → chat answer".)*

**Story 3.8: Week-ahead calendar collection (Sunday run)** *(added in v0.4, F2)*
As a user, I want the coming week's key dates gathered every Sunday so that my week-ahead brief is complete and correct.
1. A `week_ahead` stage runs every Sunday (FR40) at the D7 collect time. It gathers, for each unique held ticker, earnings, ex-dividend and pay dates, and other scheduled events for the coming Monday–Friday. For the market, it gathers the economic calendar, FOMC and scheduled Fed events, and NYSE holidays or early closes that week. Output validates against a new CONTRACTS entry (Architect to add).
2. **No per-ticker LLM call and no web search.** Data comes from the `MarketDataProvider`, FRED, and the trading calendar only. At most one shared LLM call per Sunday writes the market-week context, and its usage is recorded under stage `week_ahead` (FR17).
3. A failed source is recorded in `errors[]` and never fatal. A holding whose calendar fetch failed is shown as "dates unavailable this week", never as "nothing scheduled" (the NFR16 rule applied to calendars).
4. Fixture tests (no network) cover a normal week, a holiday Monday, a week with an FOMC meeting, and a fetch failure. It is idempotent per Sunday date and rerunnable with `--stage week_ahead --date`.

**Story 3.9: Four-section research inputs: industry codes, key figures, commentary, shared sector items** *(added in v0.5, F9; after 3.2 and 3.6)*
As the pipeline, I want each ticker's industry, key figures, and commentary collected, and sector news gathered once per industry, so that the analyst can fill all four sections from verified data.
1. Collect stores per ticker the SEC SIC code and description from EDGAR submissions (cached, refreshed at most daily, through the NFR17 limiter), key figures from the `MarketDataProvider` when the plan provides them (P/E, EPS, revenue, market cap; each nullable, with an as-of date), and provider commentary items such as analyst rating changes (headline, source, URL, date). Output validates against the extended CONTRACTS §raw-ticker-data. No licensed GICS data is used. *(v0.6)* Commentary is requested only while `COMMENTARY_SECTION_ENABLED=true` (F11). On Finnhub's free plan, revenue (TTM) is derived as market cap ÷ price-to-sales and is null when either is missing (F19).
2. Failures are recorded as `industry:`, `fundamentals:`, or `commentary:` errors, are never fatal, and do not block the quiet-ticker shortcut (FR12, FR14). The `MarketDataProvider` protocol gains the new methods, and the fake adapter and fixtures cover them (no network).
3. Shared sector and industry items are gathered once per unique SIC industry per day (not per ticker), with sources on the allowed-domain list. Their LLM usage is recorded under its own stage name and counts against the daily budget; past 100% of the budget, sector collection is skipped and analysts use only what they find (FR16, D4). *(v0.6, F17/F18)* Each sector item gets an industry-level importance rating (FR43 rubric). The sector step runs after macro, inside the analyze job, with a soft deadline of 05:15 ET (`DEADLINE_SECTOR_ET`); an industry not done by then gets an empty fallback digest.
4. The quiet-ticker rule is extended exactly as FR14 says (commentary items or a shared sector item for its industry wake a ticker; macro news alone does not, D19), with unit tests for each new boundary. *(v0.6)* Only sector items rated ≥ `SECTOR_WAKE_MIN_IMPORTANCE` (default 3) wake a ticker (F17; tests at 2 and 3), and commentary can wake one only while the commentary switch is on (F11).

**Story 3.10: Four-section ticker analyst with importance ratings** *(added in v0.5, F9; after 3.4, 3.5, and 3.9)*
As a user, I want every holding researched in the same four sections, with each item rated for importance, so that I can see at a glance what happened and how big it is for the company.
1. The analyst's output fills `sections.company`, `sections.sector`, `sections.macro`, and `sections.commentary` (CONTRACTS §ticker-digest). Every item has a headline, summary, `importance` (integer 1–5), and ≥ 1 source id; macro items have a non-empty stated link to the company; commentary items name their source. Output that breaks these rules is invalid and gets the one structure retry (Story 3.4 AC2).
2. The prompt carries the FR43 rubric word for word and defines importance as significance to the company, never price direction or a call to act. It carries the FR42 section definitions, including "never predict the effect on the stock" for macro items and "attribute, never endorse" for commentary.
3. Shared macro and sector items (Stories 3.5, 3.9) are attached to a ticker only with a stated link, rated for that ticker. *(v0.6, F17)* Sector items rated below the wake threshold still reach tickers that are analyzed for another reason. Key figures are copied into the digest by code from `raw_ticker_data`, never by the model. `materiality` = the highest item importance across the four sections (0 when all are empty); the deprecated `developments` list is filled by code from the sections for older readers (CONTRACTS).
4. Quiet digests have four empty sections. Limited-coverage degraded digests put their items in `sections.company` with `importance: null` (D21; shown as "Unable to determine accurate importance rating", F12). *(v0.6, F11)* While the commentary switch is off, `sections.commentary` is always empty and the analyst is not asked to research it. Fixture tests (fake LLM) cover: a normal day with all four sections, a ticker with only company news, a quiet ticker, a macro item without a link (rejected), a rating outside 1–5 (rejected), and a degraded digest.
5. The added cost per analyzed ticker is measured (FR17) and reported in the soak (Story 6.7) against the NFR18 target.


**Story 3.11: More figures on the stock card (price context, price-history figures, explanations)** *(added in v0.7.3, F27; after 3.9 and 4.11)*
As a reader, I want more numbers on each stock card, each with a plain explanation, so that I can see the company's situation at a glance and learn what the numbers mean.
1. Collect stores, per stock, the extra key figures the market-data provider gives (52-week high and low, beta, dividend yield, net profit margin, revenue growth and EPS growth over 12 months, debt to equity, forward P/E, 10-day average volume; each nullable) and the quote's dollar change. A field the plan doesn't give is null and shows "not available"; nothing is invented. CONTRACTS §raw-ticker-data.
2. While `TECHNICALS_ENABLED=true`, collect fetches daily prices and code computes the 50- and 200-day simple moving averages, the 14-day RSI (Wilder), and the latest volume vs the 10-day average. Off by default: Finnhub's free plan has no daily prices. A failure is recorded as `technicals:` and never blocks the quiet shortcut. Unit tests check the math against a published example.
3. Code copies the quote and the price-history figures into the digest and the brief (never the model; the analyst never sees the price-history figures). The web stock card shows the price and its move (price-change style), a neutral 52-week range bar, the main figures, and a "More figures" disclosure, following `docs/front-end-spec.md` §14.3.
4. Every figure has a one-line plain-English explanation that opens on tap, click or keyboard (not hover-only), is announced by screen readers, and describes without prescribing. This is the first slice of Story 11.2; the full glossary, experience levels and term underlines stay in 11.2.
5. Plain facts only (NFR1, FR20): neutral labels, no colour on figures other than the price move, and no trading-signal words in the UI, prompts or brief text; the reviewer's deterministic check fails such words (`signal_language`).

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

### E5: Educational chat
**Goal:** users can ask follow-up questions in the web chat (and later by SMS reply, once SMS is enabled) and get cited, educational, non-directive answers. SMS opt-out handling works even while SMS is disabled. *(v0.5, F8: email reply-to-chat, Story 5.5, is removed.)*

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
As a user, I want to chat on the web so that I can ask questions about my brief (brief emails are no-reply, F8).
1. `/chat` sends through `POST /api/chat` with server-side session verification. The service secret is never exposed.
2. The disclaimer is permanently visible, loading and error states are handled, and the rate-limit message is shown.
3. Keyboard-accessible, with screen-reader labels (NFR23).

**Story 5.5: Email reply-to-chat** — **Removed by F8 2026-09-30.** *(Not in the MVP. The number is kept, and other stories are not renumbered.)* Brief emails are no-reply, so there are no email replies to answer or to treat as opt-outs. Questions go to the web chat (Story 5.4); later, SMS replies cover chat by text (Stories 5.6, 6.5). The code already written for this story (the `/webhooks/email` endpoint and the email reply and opt-out handling in the chat service) is removed or switched off under §7.1 C16. Original story, kept for history: As a user, I want to reply to my brief email so that I can ask questions from my inbox. (ACs: signed inbound webhook, sender matching and quote stripping; threaded replies with the disclaimer; unknown-sender reply behind `EMAIL_REPLY_UNKNOWN_SENDERS`; O4 opt-out phrases with a "Turn emails back on" link.)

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

### E7: Post-MVP backlog (titles only; items 1–13 in brief §7 order, 14–21 added 2026-09-29 by F5, 22 added 2026-09-30 by F9)
1. ~~Weekly "week ahead" calendar email~~ **moved into the MVP on 2026-09-29 (F2: FR40–FR41, Stories 3.8, 4.10).** A dashboard "this week" widget stays here.
2. Learning mode: ~~glossary pop-ups~~ and weekly concept lesson tied to holdings *(v0.7, F24: glossary pop-ups moved to Story 11.2, "learn as you read"; the weekly lesson stays here)*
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
13. Subscriptions & tiers (Stripe) *(affects the "for compensation" analysis; counsel first)*. *(v0.7, F22: not needed for the MVP or beta; freemium at most, and only as D23's last resort.)*
14. Trader audience / "trader mode" *(counsel required: traders want timely, actionable, intraday information, which conflicts with the publisher exclusion's "regular circulation, not timed to market activity" test, brief §12.1; also needs its own persona)*
15. Options coverage *(counsel required: options are SEC-regulated securities, but coverage invites strategy talk that reads as advice; separate data licensing, e.g. OPRA)*
16. Futures coverage *(counsel required: regulated by the CFTC/NFA, not the SEC, so commodity trading advisor rules apply; separate data vendor)*
17. Forex coverage *(counsel required: retail forex falls under the CFTC/NFA; separate data vendor)*
18. Crypto coverage *(counsel required: which regulator applies is still unsettled; separate data vendor)*
19. A/B testing of email formats and wording *(with 5–25 users, rotate formats and ask users rather than run formal statistics; every variant still passes the reviewer and adjudicator; mention testing in the privacy policy)*
20. Sector-watch section in the brief *(summarize and cite sector news only; never say a sector event will move a stock, NFR1; licensing per NFR7)*. *(v0.5: sector and industry news about each holding is now in the MVP as the second F9 section, FR42; this item is now only a standalone section for sectors beyond the user's holdings.)*
21. Broader news and indicator crawling agent *(licensing risk: NFR7 says summarize and link, never republish, and crawling raises copyright and site-terms questions; cost grows with sources; overlaps E10)*
22. Social-media posts by prominent investors in the Market commentary section *(F9; needs a paid platform API and each platform's terms of use; counsel required, like the rest of section 4, FR44; attributed, summarized, and linked only, NFR7; overlaps E9 and E10)*

### E8: Research history *(post-MVP; approved by the founder; not before go-live)*
**Goal:** users can look back at what happened to each holding over time, see what changed in its filings, and search their past briefs, all built from research we already store.

*(v0.7, F24)* **Story 8.2 is promoted:** "what changed in filings" is one of the four differentiators. It is built third in the D22 order (after Stories 11.1 and 11.2, before 11.4), ahead of Stories 8.1 and 8.3, which keep their place after go-live.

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
4. *(v0.7, F24)* **Scope and cost control:** it covers new 10-K and 10-Q filings for held tickers, compared with the previous filing of the same type (10-K to the prior 10-K, 10-Q to the same quarter a year earlier, or the prior 10-Q when that is missing). Code splits both filings into their standard sections and finds the changed passages first; the model only summarizes those passages (at least Risk Factors, Legal Proceedings, and Management's Discussion and Analysis), so tokens stay bounded. Each change cites the section in both filings. The added cost per filing and per month is recorded under its own stage name (FR17) and reported before it is enabled for everyone (NFR18, D23).
5. *(v0.7, F24)* **Where it shows:** on the trading day after the summary is ready, the holding's Company section in the brief carries one item (for example "New 10-Q: 2 risk factors added, 1 removed") with an importance rating set by the FR43 rubric and a link to the full change summary on the web, which links both EDGAR filings. ETFs and funds (no 10-K/10-Q) are skipped. Wording stays descriptive (AC2); the reviewer checks the brief item like any other.

**Story 8.3: Search past briefs**
As a user, I want to search my own past briefs so that I can find something I read weeks ago.
1. Full-text search over the user's own briefs (daily and week-ahead) returns the date, a snippet, and a link to `/briefs/[date]`.
2. Owner-only results (RLS), and a test proves user A can't find user B's briefs.
3. Deleted accounts' briefs are gone from search (D15).

### E9: Bull/bear cards *(post-MVP; approved by the founder; **counsel required before launch**)*
**Goal:** for each holding, show balanced, cited arguments that others make for and against the company, so that users learn to weigh both sides. It is never a recommendation.

**Compliance check: highest risk of the three.** Arguments about a security's merits are close to "advice as to the value of securities" (brief §12.1). Guardrails: one shared card per ticker (the same for every user, not tailored), refreshed on a fixed weekly schedule (not timed to price moves), equal weight to both sides, every point cited, and no conclusion, score, rating, price target, or "net" verdict. Counsel may ask for a different name than "bull/bear". Launch sits behind a flag (`BULL_BEAR_ENABLED=false`) until counsel signs off. *(v0.5)* It overlaps the MVP's Market commentary section (FR42 section 4, gated by FR44): both show other people's views. Counsel should review them together, and cards must not reuse commentary items before both gates are signed.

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
1. Tone (positive / negative / mixed / neutral) is tagged per development (since v0.5, per section item, FR42) when the digest is written (a small addition to the analyst output, no extra call), and stored with the digest.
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

### E11: Differentiators & growth *(post-MVP; v0.7, F23–F24; after the current milestone)*
**Goal:** give people a reason to open the brief every day that no competitor offers (a line that connects their holdings, plain explanations of every finance term, and the brief by text with answers by text), and give the beta organic ways to grow (referral invites and public sample briefs). Together with Story 8.2 (what changed in filings), these are the four F24 differentiators.

**When:** after the current milestone: the first real founder brief delivered, and beta readiness through Story 6.7. Build order (D22): **11.1 → 11.2 → 8.2 → 11.4**. Story 11.5 when the beta grows past hand-picked invites; Story 11.6 only after the data license and counsel allow public display. The founder starts 10DLC registration early so 11.4 isn't left waiting (§8.6).

**Compliance check:** every story stays inside the publisher exclusion: impersonal (the same rules for every user; selection by holdings only, never by goals, risk, or weights, `format_only`), general and regular circulation (the fixed daily schedule, the same brief format every day), and educational, cited content. **No feature may be timed to market activity** (no intraday alerts, no "big move" texts) without counsel (E7 items 4 and 14). Themes and glossary entries explain; they never predict, judge a stock as good or bad, or suggest an action (NFR1, FR20). SMS adds telecom rules (TCPA consent, CTIA, 10DLC; FR37, O6). Referral and sample-brief copy is marketing and follows NFR1 and F14.

**Cost check:** 11.1 adds no AI call (a few output tokens in the existing compose call). 11.2 has no AI cost per view (entries are pre-written). 8.2 adds one call per new filing, not per user. 11.4 costs money per text segment. 11.6 may add research for sample tickers nobody holds. Each records its added cost (FR17, NFR18) before it is turned on for everyone, and D23 applies if the beta goes over $0.25 per user-day.

**Story 11.1: Connect-the-dots themes**
As a user with many holdings, I want one line at the top of my brief that ties my holdings together so that I see today's common thread at a glance.
1. **Candidates come from code, not the model.** A theme candidate is a cited item in that day's brief that is attached to **2 or more of the user's holdings**: the same shared sector or macro item (FR16), or items with the same source URL on different holdings. Code counts the holdings and lists their symbols. With no candidate there is no theme line; nothing is invented and no filler is written.
2. The composer writes **at most 2 theme lines** (each ≤ 160 characters) from the candidates only, inside the compose call that already runs (no new AI call). Each line names the shared development and the holdings it touches, for example "3 of your holdings (AAPL, NVDA, TSM) are named in today's tariff review", and cites the item ids it was built from, which the page links. Candidates are ranked by number of holdings touched, then by highest importance (FR43); this uses only the day's items, never goals or weights.
3. **Explanatory, never a prediction.** A theme says what connects the holdings. It never says what will happen to their prices, whether the news is good or bad for them, or what to do. Reviewer checks (FR20): deterministic: every theme cites at least one item in that day's brief, and its holding count and symbols match the AC1 computation exactly; LLM: no prediction, price-effect claim, or advice (for example "these three could fall" or "worth reviewing your exposure" must fail). The NFR4 eval set gains such cases.
4. If a theme line fails review, the brief is rewritten once as usual (FR21); if the theme still fails, code removes the theme line and the rest of the brief is re-reviewed without it. A theme is never a reason to hold a brief that is otherwise clean, and never a reason to skip review.
5. **Where it shows:** the top of the web brief page, before "at a glance", in the neutral style (no colours or icons that suggest good or bad, §3); the first theme may also be the first sentence of the email teaser, within the FR19 limits. Daily briefs only in this story (not the week-ahead brief).
6. The added output tokens are recorded with the compose call (FR17), and the theme rate (share of briefs with a theme) is shown in `/admin`.

**Story 11.2: Learn as you read**
As a newer investor, I want to tap a finance term in my brief and see a plain explanation at my level so that I learn while I read.
1. **A curated glossary:** versioned markdown next to the chat knowledge base (FR35), with **at least 60 terms** at launch (for example P/E, EPS, revenue, market cap, guidance, 10-K, 10-Q, 8-K, ex-dividend date, yield, basis point, ETF, expense ratio, CPI, the federal funds rate, FOMC). Each term has aliases, **three explanations** (beginner, intermediate, advanced; each ≤ 60 words), at least one source URL from the FR35 sources (Investor.gov, FINRA, SEC, the Fed, BLS), a link to the matching knowledge-base topic where one exists, and a `glossary_version`.
2. **No advice, no judgment:** entries define a term in general. They never say whether a value is good or bad, never mention a specific company's number, and never suggest an action (for example "a high P/E means a stock is overvalued" is not allowed). The advice-policy deterministic checks run on the glossary in CI (like NFR4), and the founder approves each entry before it ships.
3. **On the web brief page,** code (not the model) marks the first use of each glossary term in each holding's sections with a subtle underline. Tap (mobile) or hover or keyboard focus (desktop) opens a small popover with the explanation for the user's questionnaire **experience level** (FR6), a "simpler / more detail" toggle, the source link, and an "Ask in chat" link that opens `/chat` with the term filled in.
4. **No AI at read time:** explanations are pre-written, so a view costs nothing. Settings has a "Show term explanations" switch (default on).
5. **Accessible:** keyboard reachable, closes with Esc, labeled for screen readers, works at 375px, no layout shift, and a marked term never hides an existing link (NFR23, NFR24). The email teaser is unchanged.
6. *(v0.7.3, F27)* **First slice shipped with Story 3.11:** the stock card's figures (P/E, EPS, beta, RSI, and the rest) already open a one-line plain explanation from a static map in the web app (`apps/web/src/lib/glossary.ts`). When 11.2 is built, move those entries into the curated glossary with experience levels and sources.

**Story 11.3: What changed in filings** — *a pointer, not a separate story.* This differentiator is **Story 8.2** in E8, promoted by F24 (with AC4–AC5 added in v0.7). It is built third in the D22 order. The number 11.3 is kept so the four F24 features stay easy to find.

**Story 11.4: Text-message brief and replies**
As a user who prefers text, I want my brief by SMS and answers to my questions by text, with sources, so that I don't need to open email or the web.
1. **Go-live gate:** builds on Stories 5.6 (STOP, HELP, opt-out before any AI call) and 6.5 (phone verification, consent, double opt-in, brief SMS, the 10DLC packet). `SMS_ENABLED=true` in production only after: the 10DLC brand and campaign are approved (sample messages include the brief, a reply, STOP and HELP, and the week-ahead text), the brand is chosen (F14), the telecom counsel item on the launch checklist is signed (Story 6.4 AC1), and the AC5 cost check passes. The founder tests on their own phone first.
2. **Brief by text:** as Story 6.5 AC2 and D13: at most 5 GSM-7 segments, a link to the full brief, the SMS footer, `to_gsm7`, sent at the user's chosen time between 08:00 and 20:45 local (O6) and at no other time. The first 11.1 theme may lead the text.
3. **Cited replies by text:** a text from a verified, opted-in number goes through FR34 first (opt-out, opt-in, HELP before any AI call), then to the same chat policy and tools as the web chat (FR30, FR31). Each answer is at most 2 GSM-7 segments and ends with one short first-party link to a page listing that answer's full sources (no public URL shorteners, which carriers filter). `DISCLAIMER_SMS` is added per FR32, directive questions get the educational reframe, and the 10-per-day SMS cap applies (D11) with a friendly limit text.
4. **Nothing timed to market activity:** the only texts we send are the scheduled brief, the week-ahead text (when on), replies to the user's own messages, and required compliance messages (opt-in confirmation, STOP and HELP replies). No alerts or "big move" texts (E7 item 4, counsel first). A test proves no other outbound path exists.
5. **Cost:** every outbound and inbound segment is recorded with its estimated cost in the cost ledger and counted in cost per user-day (NFR18); `/admin` shows SMS spend. A proposed `SMS_DAILY_BUDGET_USD` (Architect to confirm) caps it: past the cap, replies get a short "Today's text limit is reached; ask on the web" message and users who chose "both" get the email only. Estimate to verify at signup: about $0.01 per segment all in (Twilio's price plus carrier fees), so a 4–5 segment brief is about $0.04–0.06, or roughly $1–1.30 per user per month over 22 trading days, plus replies, plus the 10DLC fees (one-time brand and campaign vetting, and a monthly campaign fee). Before texts open to everyone, a test with the founder and a few users shows cost per user-day stays at or under $0.25 with texts included (D23).
6. Tests: the Story 6.5 AC4 tests, plus reply length and source link, cost ledger rows per segment, the budget cap, and STOP before any AI call while a reply is pending.

**Story 11.5: Referral invites**
As a beta user, I want to invite a friend so that people I know can try it.
1. Each user can create up to `INVITES_PER_USER` (PM default 3; the founder can change it per user in `/admin`) single-use invite links (O2 tokens) from Settings, "Invite a friend". The user copies the link and shares it themselves; we never send email on a user's behalf.
2. All existing gates apply: invites count toward `BETA_MAX_USERS` (D2), and while `DATA_LICENSE_CONFIRMED=false` user invites are refused (D3) and the page says "Invites open soon". The founder can see who invited whom and revoke any invite in `/admin`.
3. No rewards, credits, or payments for referrals. Any suggested share text is fixed, reviewed copy that follows NFR1 and F14 (no promised returns, no implied advice, no brand presented until chosen).
4. `/admin` shows invites created and used, and the day-28 retention of referred users next to the overall figure (§1.6).

**Story 11.6: Public sample briefs**
As a visitor, I want to see a real sample brief for well-known stocks so that I understand the product before asking for an invite.
1. **Gate:** `PUBLIC_SAMPLES_ENABLED=false` by default in every environment. It turns on only after the market-data license's written terms allow public display (Story 6.3 AC3) and securities counsel signs a launch-checklist item for public samples (with a CONTRACTS change-log entry, like NFR3).
2. A public page shows that morning's research for a fixed basket of 5–10 widely held tickers chosen by the founder, the same for every visitor, built from the shared ticker digests (four sections, importance labels, sources, disclaimers). Tickers that no user holds add research cost, which is recorded (FR17) and counted in the budget.
3. It is published once each trading morning after review and is never updated during the day (regular circulation, not timed to market activity). If the license requires a display delay, the page waits for it.
4. A "Request an invite" form collects an email with clear consent wording; nothing is sent to those addresses except the invite itself until the person signs up. No holdings, accounts, or personal data are shown. Copy follows NFR1 and F14.

---

## 7. Checklist Results Report (BMAD PM checklist)

| Category | Status | Notes / gaps |
|---|---|---|
| 1. Problem definition & context | PASS | Personas, problem, and competitive gap come from the brief. |
| 2. MVP scope definition | PASS | In/out scope is explicit, and add-ons are deferred to E7. Scope is ruthlessly email-first. |
| 3. User experience requirements | PARTIAL | Core flows and screens are listed. Detailed flows, error states, and email template spec are pending the UX Expert. |
| 4. Functional requirements | PASS | FR1–FR45 are testable and mode/flag-aware (FR39–FR41 added in v0.4; FR42–FR45 added in v0.5; FR33 removed by F8). |
| 5. Non-functional requirements | PASS | Compliance, security, timeliness deadlines, cost cap, observability, and a11y are covered. Performance targets beyond autocomplete are light. |
| 6. Epic & story structure | PASS | 48 MVP stories (39 original, SM-added 2.8 and 3.7, v0.4 3.8 and 4.8–4.10, v0.5 3.9, 3.10, and 4.11, v0.6 2.9; 5.5 removed by F8), sequenced so each epic stays deployable. E8–E11 are post-MVP (E11 added in v0.7, F23–F24; build order D22). Stories 4.1, 4.7, and 6.5 are the largest; split them if one agent session is too short. |
| 7. Technical guidance | PARTIAL | Stack is fixed. The schema additions in §4.4 still need Architect design. Scheduler topology (per-stage vs chained) is open. |
| 8. Cross-functional (data, integration, ops) | PARTIAL | Vendor after Finnhub is undecided (commercial license); it must also cover key figures (including a real revenue figure, F19) and, ideally, analyst rating changes (F9). Inbound email is out of the MVP (F8), so Resend inbound vs Postmark no longer needs a decision. Bounce webhook ownership is proposed as the chat service. |
| 9. Clarity & communication | PASS | Precedence rule, PM defaults, and conflicts are listed explicitly. |

**Top risks still open:**
- **(1) Batch latency vs. 06:50 deadline.** The current code's `batch_timeout_seconds` is 3h, which violates NFR15.
- **(2) Cost at low ticker overlap.** Unmeasured until the soak.
- **(3) No commercial data vendor chosen.** This blocks every non-founder user. *(v0.6, F19)* The free Finnhub plan also lacks a revenue total; the derived figure (market cap ÷ price-to-sales) is approximate and is a testing workaround only.
- **(4) Counsel availability and cost.** Not budgeted.
- **(5) Sole-proprietor 10DLC.** Volume caps and the no-VoIP rule may force an LLC.
- **(6) Which model for real users (open cost decision, F5/F7).** The per-ticker analyst is the biggest AI cost, because it runs once per unique ticker per day. Founder-only testing uses `claude-sonnet-5` for every agent (F7). Before inviting anyone else, the founder picks the production models: `claude-opus-5` everywhere, or a cheaper model for the analyst only. Decide with soak-test data: cost per user-day (NFR18), citation coverage, and the NFR4/NFR26 eval results on each candidate. The reviewer and adjudicator should stay on the strongest model.
- **(7) Adjudicator false "clear" (F1).** A second opinion can wrongly clear a brief the reviewer caught. Mitigations: gray counts as advice-like, deterministic failures can't be cleared, a citation is required, the NFR26 eval allows 0 false clears, and counsel reviews the corpus.
- **(8) Four sections raise analyst cost (F9).** Each analyzed ticker now researches four sections, and a shared sector item wakes every quiet ticker in that industry. Mitigations: D19 (macro news alone never wakes a quiet ticker; confirmed, F10), only sector items rated importance ≥ 3 wake a quiet ticker (F17), commentary is not researched while switched off (F11), soft deadlines for macro and sector (F18), sector items collected once per industry, key figures copied by code, and the D4 cap. Measure cost per user-day in the soak (Story 3.10 AC5, NFR18).
- **(9) Importance ratings read as signals (F9).** A "5/5" next to a stock can look like a buy or sell signal. Mitigations: the rating is defined as significance to the company, neutral styling, reviewer and eval checks (FR20, NFR4), and counsel review (Story 6.4 AC5).
- **(10) Commentary is close to advice (F9).** Analyst rating changes and third-party opinions are other people's views on a stock's merits. Mitigations: attribution, summarize-and-link, and *(v0.6, F11)* switched off for everyone, the founder included (not even collected), until counsel signs off (FR44).
- **(11) Google Cloud free trial ends 2026-12-30 (v0.6).** The backend (Cloud Run Jobs and Service, Scheduler, Secret Manager) runs on a trial billing account. If nothing is decided, the pipeline and chat stop when the trial ends. Mitigation: the founder decides before then (upgrade to a paid account or move), with the budget alerts ($10 and $20) as the cost guard; it is a pre-invite gate (Story 6.4 AC6).
- **(12) Shared research readable by any signed-in user (v0.6, QA "L1").** Under the current database rules, any signed-in user can read every row of `ticker_digests`, not just digests for tickers they hold. Harmless while only the founder uses it; it must be locked down before invites (Story 6.4 AC6), and the fix is in progress.
- **(13) Brand not chosen (v0.6, F14).** Copy written now may present "Investing Brief" as a brand and need rewriting, and the 10DLC packet (Story 6.5) needs a brand. Mitigation: keep the name easy to replace and decide before invites or SMS registration.
- **(14) Google Finance adds email digests (v0.7).** Google Finance is free, needs no broker login, and already sends scheduled AI portfolio briefings in the app. If it adds email, our "in your inbox, every broker" edge shrinks. Mitigations: the features it doesn't have (a source on every item, importance ratings, fixed sections, connect-the-dots themes, learn as you read, filing changes, the brief by text, F24), the educational stance, and moving fast on the D22 order. Watch Google's announcements and re-check positioning (§1.6) if it ships.
- **(15) Free-tier AI cost (v0.7, F22).** The product is free and the founder pays for every user, so cost per user-day can grow faster than users can be supported, especially with little ticker overlap (brief R3) and the new per-filing and per-text costs (Stories 8.2, 11.4). Mitigations: NFR18 measured from day 1, the D4 daily cap, the D23 lever order, the cheaper founder-testing models (F7), and each new feature's cost measured before it is turned on for everyone.
- **(16) Growth without ads (v0.7, F23).** Organic channels are slow and uneven: sample briefs wait for the data license and counsel, referral invites wait for the D3 gate, Reddit limits self-promotion, and free daily newsletters already own the morning inbox. Mitigations: a narrow first segment (investors at 2+ brokers, §1.6), referral invites (Story 11.5), one sponsored newsletter or creator test once invites open, a launch post only when polished, and retention measured before growth is pushed.
- **(17) SMS cost and 10DLC delay (v0.7, F24).** 10DLC registration takes about 10–15 days after the business identity is chosen, a sole-proprietor brand has low volume limits and can't use VoIP numbers (risk 5), and every text costs money (about a cent per segment, estimated). Mitigations: start registration early (§8.6), keep texts last in the D22 order, the proposed `SMS_DAILY_BUDGET_USD`, and the Story 11.4 AC5 cost check.

### 7.1 Conflicts with the plan / CONTRACTS / current code
> **Status (PO, 2026-09-16):** C1–C12 are resolved in `docs/architecture.md` §7 (plus C13–C15 found there). Code-level items (C6, C7) are tracked in architecture §16 and `docs/po-validation.md` "Required follow-ups".
> **v0.5 (PM, 2026-09-30):** C16–C18 are new conflicts between F8/F9 and the code on branch `feat/3.6-llm-ledger` (304a1a4), found by reading it; that branch was not changed. They are open until the Architect and dev agents resolve them.
> **v0.7 (PM, 2026-10-03):** no new conflicts. E11 and the Story 8.2 additions are post-MVP and change no existing code or CONTRACTS entry yet; the env names they propose (`SMS_DAILY_BUDGET_USD`, `INVITES_PER_USER`, `PUBLIC_SAMPLES_ENABLED`) are for the Architect to confirm.
> **v0.6 (PM, 2026-10-02):** C16 and C17 are resolved by PR #6 (one-way email) and C18 by PRs #7 and #8 (four-section research and brief), all merged into `main`. C19 is new (Story 2.8 vs the F20 redesign). No other conflicts are known: the 2026-10-01 and 2026-10-02 decisions were already written into CONTRACTS and code before this PRD update.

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
| C16 | Chat service: `services/chat/chat/email_inbound.py`, `POST /webhooks/email` and `handle_email` / `handle_unknown_email` in `chat/app.py`, `ResendSender(..., email_reply_to)`, the `EMAIL_REPLY_TO` / `INBOUND_EMAIL_WEBHOOK_SECRET` / `EMAIL_REPLY_UNKNOWN_SENDERS` settings (`.env.example`, `infra/deploy.sh`), the Postmark/Resend inbound setup in `infra/README.md`, `services/chat/README.md`, and `tests/test_email_inbound.py` plus the email tests in `tests/test_app.py` | F8 removes email reply-to-chat (FR33, Story 5.5) and unsubscribe-by-reply (O4, D12). The `SMS_ENABLED=false` auto-text in the chat README also says "reply by email or on the web" | Chat-service dev: remove the inbound email endpoint, module, settings, deploy keys, and tests (the SMS keyword code is untouched); change the SMS note to "ask on the web"; drop the CONTRACTS "Chat reply, email" disclaimer row. Tracked as removal tasks in `docs/stories/5.5.story.md`. **Resolved (v0.6):** PR #6. |
| C17 | Research deliverer: `services/research/research/deliver/email.py` sends `reply_to: settings.email_reply_to`; `deliver/templates/brief_email.html.j2` says "Have a question about today's news? Reply to this email." and `brief_email.txt.j2` "Questions? Reply to this email."; both templates render the full brief | F8: no Reply-To, no reply wording, and the email is a teaser (FR45) | Research-service dev: drop `reply_to`, send from the no-reply `EMAIL_FROM`, replace the reply line with the "Ask a question in chat" link and the "mailbox isn't monitored" footer line (Story 4.4 AC2, Story 4.3 AC1), then the teaser layout (Story 4.11). **Resolved (v0.6):** PR #6 (Reply-To and wording), PR #8 (teaser). |
| C18 | Research agents: `services/research/research/agents/ticker_analyst.py` writes a flat `developments` list with `category` and one ticker-level `materiality` 0–5 (its own rubric, partly based on price moves); `agents/composer.py` ranks and writes one item per development; `models.py` `TickerDigest` / `Development` | F9 needs four fixed sections, a per-item `importance` 1–5 on the FR43 rubric (significance to the company, never price moves), `materiality` = highest visible importance, key figures from data, and the commentary gate | Architect: CONTRACTS §ticker-digest / §brief extensions are in this PR (v0.5); `developments` and brief `items` stay as deprecated, code-derived fields until Stories 3.10 and 4.11 land. Dev: Stories 3.9, 3.10, 4.11. The analyst's move-based materiality rubric is replaced by FR43. **Resolved (v0.6):** PRs #7 and #8. |
| C19 | Story 2.8 AC4 ("system font stack (no Geist)") and AC5 (accent `#2F5D8A`, "no green is left in the palette"); `docs/front-end-spec.md` §5.1 tokens | F20 (2026-10-02) chooses Geist and Geist Mono, a new accent, dark-first themes, and green/red for factual price moves | PM: Story 2.8 AC4 (font part) and AC5 are marked superseded by Story 2.9 in this PRD. UX: update `docs/front-end-spec.md` §5 with the redesign (in progress with Story 2.9). SM: note the same in `docs/stories/2.8.story.md` and write `docs/stories/2.9.story.md`. |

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

### 8.4 v0.5 follow-ups (Architect, SM, UX, dev)
- **Architect:** review the CONTRACTS changes made with v0.5 (§raw-ticker-data, §ticker-digest, §brief, §degraded-digests, the disclaimer table, the "Inbound email" section, and `COMMENTARY_SECTION_ENABLED` in §beta-access); design the §4.4 v0.5 schema items (SIC code per security, shared sector and macro item stores); decide where shared sector collection runs (FR16) and its stage name in §llm-usage and §pipeline-schedule; add commentary sources (for example Yahoo Finance, Motley Fool) to the allowed-domain list only after checking their terms (NFR7); update `docs/architecture.md` §8.4 (inbound email sequence) and the §16 rows that mention email replies; resolve C16–C18.
- **SM:** new story files 3.9, 3.10, and 4.11 (and the still-missing v0.4 files 3.8, 4.8, 4.9, 4.10); the v0.5 AC amendments are already applied to the existing story files 3.4, 3.5, 3.7, 4.1, 4.2, 4.3, 4.4, 4.6, 5.4, 5.5 (removed), 6.4, 6.6, and 6.7; update the story index (`docs/stories/README.md`).
- **UX:** the teaser email (§3), the four-section web brief page with "Nothing new" and neutral importance labels, the hidden-commentary state for non-founder users (D20), "Importance: not rated" (D21), and remove every "reply to this email" string from `docs/front-end-spec.md`.
- **Dev (chat-service):** remove the inbound email path (C16; removal tasks in `docs/stories/5.5.story.md`). **Dev (research-service):** drop the Reply-To and reply wording (C17), then Stories 3.9, 3.10, and 4.11.
- **Founder:** confirm D19–D21; add the commentary sign-off to the counsel engagement (Story 6.4 AC5); when choosing the commercial data vendor (Story 6.3), check that it provides key figures and analyst rating changes with display rights.

### 8.5 v0.6 follow-ups (Architect, SM, UX, dev, founder)
- **SM:** write `docs/stories/2.9.story.md` (visual redesign, F20) from Story 2.9 here; mark Story 2.8 AC4 (font part) and AC5 superseded in `docs/stories/2.8.story.md` (C19); add AC6 to `docs/stories/4.6.story.md` (tracked links and the email report link come back with 4.6, F15/F16), AC5 to 3.5 (macro soft deadline, F18), the v0.6 notes to 3.9, 3.10, 4.3, 4.10, 4.11, 6.4 (new AC6, pre-invite gates), 6.5, and 6.6; update `docs/stories/README.md` (48 MVP stories).
- **UX:** finish the F20 redesign in `docs/front-end-spec.md` (tokens, Geist, themes, neutral importance pills, colour-coded section rules), and the commentary "coming soon" state (F11) and the "Unable to determine accurate importance rating" wording (F12) in place of the v0.5 hidden-section and "not rated" text.
- **Architect:** confirm `docs/architecture.md` reflects Workload Identity Federation (F13), the soft deadlines and run order (F18), the sector wake threshold (F17), and the hosting and trial-end facts (§4.2). CONTRACTS already carries F11, F12, F15–F18.
- **Dev:** close QA follow-up L1 (`ticker_digests` read access) before invites (in progress); keep F14 in mind in any new user-facing copy.
- **Founder:** choose the brand (F14); decide on Google Cloud before 2026-12-30 (§7 risk 11); turn on leaked-password protection in Supabase Auth; the pre-invite gates are collected in Story 6.4 AC6.

### 8.6 v0.7 follow-ups (founder, Architect, SM, UX, dev)
- **Founder:** (1) **Start 10DLC early:** decide the business identity first, a sole proprietor (no EIN needed, but low volume limits and no VoIP numbers, §7 risk 5) or an LLC (needs an EIN; higher limits), then register; approval takes about 10–15 days, and the brand name (F14) is needed for it. (2) Confirm or change D22 (build order) and D23 (cost levers). (3) Ask counsel, with the Story 6.4 packet, how being free affects the "for compensation" element, and whether newsletter sponsorships or public sample briefs change anything (F22, F23). (4) Pick the 5–10 sample tickers for Story 11.6 when its gates are near.
- **SM:** no story files yet: E11 and Story 8.2 start after the current milestone (through Story 6.7). Then write `docs/stories/11.1.story.md`, `11.2`, `8.2`, and `11.4` in the D22 order, and 11.5 and 11.6 when their gates are near. Add AC5 to `docs/stories/6.6.story.md` (the §1.6 success measures) now, since it belongs to the beta. Update `docs/stories/README.md` with E11.
- **Architect:** when E11 starts: the theme candidate rule and theme field in CONTRACTS §brief (Story 11.1); the glossary store and its `glossary_version` (11.2); filing section parsing and the change-summary store (8.2); SMS cost in the usage ledger and `SMS_DAILY_BUDGET_USD` (11.4); `INVITES_PER_USER` and the referral link on invites (11.5); `PUBLIC_SAMPLES_ENABLED` and the public page's caching (11.6).
- **UX:** the theme line at the top of the web brief page and in the teaser; the glossary popover (tap, hover, focus; three levels); the "Invite a friend" panel; the public sample page and invite request form; all in the F20 visual style and neutral (no good/bad colours).
- **Dev:** nothing new before the current milestone. Keep the success measures in mind: first-party page views of `/briefs/[date]` are the "daily opens" for day-28 retention (§1.6, Story 6.6 AC5).

### 8.7 v0.7.1 follow-ups (counsel, PO)
- **Consent strings (counsel):** the stored consent texts still describe the email as "the daily Investing Brief" (`EMAIL_SIGNUP_CONSENT_TEXT`, `EMAIL_CONSENT_TEXT`, `EMAIL_STOP_CONFIRM_TEXT`, `EMAIL_UNSUBSCRIBE_TEXT`). They were left verbatim. If they should say "daily summary email", counsel approves new wording and the version constant is bumped.
- **Terms §1 (counsel):** the one-sentence service description now says the brief is published on the website with optional email/text notifications. No rights or obligations changed, and `TERMS_VERSION` was not bumped; counsel to confirm whether a version bump and user notice are needed.
