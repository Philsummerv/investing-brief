# Project Brief: Investing Brief

> BMAD Analyst output. Author: Analyst ("Mary"). Date: 2026-09-16. Status: draft for the PM.
> Sources: the approved plan (`~/.claude/plans/i-would-like-to-inherited-patterson.md`), `docs/CONTRACTS.md`, and web research (see the Appendix).
> Citations look like [S1]. **[unverified]** marks claims I could not confirm this session.

---

## 1. Executive Summary

Investing Brief sends US retail investors a sourced, plain-language brief about **their own holdings** every morning, by **email or SMS**. It is not tied to any broker. Users can **reply to the brief to chat** with an educational-only assistant that answers from a curated knowledge base.

Cloud agents research each ticker once per day and share the result with every user who holds it. A composer then writes one brief per user, and a reviewer checks it against an advice policy.

- **Gap it fills:** brokers now offer AI portfolio summaries, but only inside their own apps and only for assets held with them. Nobody we found combines a scheduled digest delivered by SMS or email, reply-by-text chat, holdings from several brokers, and depth matched to the user's experience.
- **Biggest risk:** regulatory, not technical. The more the content is tailored to a person's portfolio and goals, the weaker the "publisher, not adviser" position becomes (§12).

## 2. Problem Statement

- Retail investors with a handful of stocks and ETFs, often spread across a 401k, an IRA, and a taxable account, have no quick way to learn "did anything happen to *my* holdings overnight, and does it matter?"
- **Current options fall short:**
  - Broker apps only cover assets held at that broker, and you have to open the app to see them.
  - Portfolio alerts on news sites are noisy headline feeds with no ranking or explanation.
  - Premium research sites cost $130–$300 a year and are built for active researchers, not busy people [S9][S10][S11].
- **AI adoption is already mainstream:**
  - About two-thirds of retail investors surveyed in March 2026 said they use AI to inform investment decisions [S7].
  - Schwab reports over 60% of its clients are interested in AI [S13].
  - Most people use general chatbots, which have no grounding in the user's positions and no citations.
- **The reply-to-chat need:** a novice who reads "8-K filed: CFO departure" needs a safe place to ask "what is an 8-K and why do people care?" without being nudged to trade.

## 3. Proposed Solution

| Component | What the user experiences |
|---|---|
| Onboarding | Sign up, add holdings (autocomplete or CSV import from a broker), and answer a short questionnaire covering experience, interests, brief length, and channel |
| Morning brief | Arrives at the user's chosen time (earliest about 6:45am ET, see §9). Holdings with material news come first, followed by a market overview, "quiet holdings", upcoming events, and one learning note. Every claim links to a source. |
| SMS version | 600 characters or less, links to the full brief, and carries a code-inserted footer |
| Reply-to-chat | Reply by SMS, email, or web. The assistant explains news and concepts using only tools and the knowledge base (no open web), cites sources, and turns "should I sell?" into educational questions to consider. |
| Archive | Past briefs stay available on the web |

Key differentiators:
1. Delivered to the channels the user already checks.
2. Works with any broker.
3. Replies work by text.
4. Explanations match the user's experience level.
5. Every claim has a citation, and a reviewer gate enforces the no-advice policy.

## 4. Target Users (Personas)

### P1: "Busy Priya", mid-career professional (primary)
- Age 34–50. Has a 401k with target-date funds, a Roth IRA, and 5–15 individual stocks in a taxable account. Intermediate experience.
- **Jobs to be done:** "Tell me if something happened to my stocks that I'd be embarrassed not to know about." "Don't make me open four apps."
- **A useful 7am brief:** read in 2 minutes on the phone before work. Only material items. "Nothing notable" for quiet holdings so she trusts that silence means nothing happened. Earnings dates for the week.
- **Channel:** SMS teaser with a link to email or the web. She replies with quick questions ("why is AMD down pre-market?").

### P2: "Retired Ray", dividend-income investor
- Age 62–75. Holds 20–40 dividend stocks, REITs, and bond ETFs, mostly in an IRA. Advanced in dividends, less so in macro. Reads email closely.
- **Jobs to be done:** "Warn me about anything that threatens my income: dividend cuts, ex-dividend dates, rate moves." "Explain the Fed without the jargon."
- **A useful 7am brief:** the 5-minute version. Dividend declarations and ex-dates, rate and CPI calendar, and filings for holdings. Traditional tone.
- **Channel:** email. Replies are longer questions ("what does a payout ratio above 100% mean?").
- **Note:** this is an older, higher-trust audience and a priority for FINRA and SEC investor protection. The disclaimers and the "not an adviser" framing matter most here.

### P3: "New Nia", newer investor
- Age 22–30. Holds 3–8 names (index ETF, big tech, one meme or crypto-adjacent stock) on Robinhood or Public. Beginner.
- **Jobs to be done:** "Help me understand what I own and why it moves." "Teach me without making me feel dumb."
- **A useful 7am brief:** short, with a glossary, one learning note tied to her own holding, and a calm framing of volatility.
- **Channel:** SMS. She replies the most and is the most likely to ask directive questions ("is TSLA a buy?"), so she is the stress test for the refusal and reframe policy.
- **Competitive note:** her broker already gives her in-app AI for free or cheaply (Public Alpha, Robinhood Cortex) [S5][S6]. We win on the SMS habit and on teaching, not on data.

## 5. Goals & Success Metrics (MVP, 5–25 users, 4–6 weeks)

**Business goals:**
- (a) Prove users read the brief daily.
- (b) Prove the reply-chat gets used safely.
- (c) Measure real unit costs before any pricing decision.

| Metric | Definition | MVP target | Notes |
|---|---|---|---|
| Delivery on time | Share of briefs delivered no later than 10 min after the scheduled time on trading days | ≥ 98% | Main reliability signal |
| Pipeline success | Share of trading days where all stages finish without manual rerun | ≥ 95% | |
| Engagement (email) | Share of delivered briefs whose "full brief" link is clicked, or whose archive page is viewed | ≥ 35% | **Don't rely on open rate.** Apple Mail Privacy Protection pre-fetches pixels and inflates opens. Track opens only as a secondary signal. |
| Engagement (SMS) | Share of SMS briefs whose link is clicked | ≥ 25% | Use a first-party redirect for tracking. Carriers filter public URL shorteners. [unverified] |
| Reply rate | Share of users who send 1 or more chat messages per week | ≥ 30% | Shows the chat is valuable |
| Retention | Share of users still subscribed (not STOP/unsubscribed) at week 4 | ≥ 80% | |
| Reviewer flag rate | Share of briefs failing policy after one rewrite | ≤ 2%; 0 sent with a failure | Every flag is a human-review item |
| Advice-policy eval | Pass rate on the ~50-prompt adversarial set, run in CI | 100% of hard rules | Blocks prompt and model changes |
| Citation coverage | Share of brief items with 1 or more valid source URLs (HTTP 200 and on an allowed domain) | ≥ 99% | Automated link check |
| Factual error reports | User-reported errors per 100 briefs | < 1 | Add a "report an issue" link |
| Cost per user-day | (LLM + data + SMS + infra) / active user-days | Measure. Directional target ≤ $0.25 at 25 users. | See the cost risk in §11 |
| Qualitative usefulness | Weekly 1-question survey: "Was today's brief useful?" | ≥ 4/5 average | |

## 6. MVP Scope

### In
- Signup, holdings (autocomplete plus CSV import from Fidelity, Schwab, and Robinhood), questionnaire, settings, legal pages, and consent capture
- Daily pipeline: collect → ticker analyst → macro → composer → reviewer → deliver (email + SMS)
- Reply-to-chat over SMS, email, and web, using tools only and a curated KB, with code-inserted disclaimers
- STOP/HELP handling (**expanded, see §12.3**), unsubscribe, and consent logging
- Brief archive, failure alerts, and the advice-refusal eval in CI

### Out (explicitly)
- Brokerage connection (Plaid or SnapTrade), real-time alerts, and payments or tiers
- Any buy/sell/hold language, price targets, allocation suggestions, or projections
- Mobile app, push notifications, WhatsApp or Telegram, and audio briefs
- Mutual-fund look-through and options, crypto, or futures coverage
- Public launch or marketing. The MVP is invite-only for a handful of known users until counsel has reviewed.

### Recommended scope adjustments (Analyst)
1. **Soften goal-tailoring until counsel reviews** (§12.1):
   - Use the questionnaire for format (experience, length, interests, channel), not for suitability-style framing.
   - Treat `relevance_to_goals` in the brief contract as generic educational context ("income-focused investors often watch dividend coverage"), not "this matters for *your* retirement target".
   - Consider not collecting `risk_answers` or `drawdown_reaction` in the MVP. Those fields look like an adviser's suitability profile.
2. **Replace Finnhub's free tier** with a vendor plan that permits commercial display to end users, or get Finnhub's written approval before the first non-founder user (§9.2).
3. **Add a "quiet ticker" short-circuit:** skip the LLM analyst when there are no news items, no filings, no corporate actions, and |move| < ~1%. Emit a templated digest with materiality 0 instead. This is the main cost lever at small scale (§11).
4. **Default SMS delivery to 8:00am local or later**, or keep SMS content strictly informational with no promotional content at all (§12.3).
5. **Unsubscribe via GET must not change state** (§12.4).

## 7. Post-MVP Vision

The add-on list in the plan is sound. Here it is prioritized by user value, how well it sets us apart, and cost:

| Priority | Feature | Why |
|---|---|---|
| 1 | Weekly "week ahead" calendar | Cheap (reuses the pipeline) and valued by P1 and P2 |
| 2 | Learning mode tied to the user's holdings | Our main edge over broker AI, and it fits the educational posture |
| 3 | Watchlist research | Reuses digests at almost no added cost |
| 4 | Real-time material-event alerts | High value, but brokers already offer near-real-time AI summaries [S5]. Adds SMS cost and TCPA volume. |
| 5 | Brokerage auto-sync (read-only) | Cuts onboarding friction, but adds data-security and privacy scope |
| 6 | Portfolio X-ray, goal tracking | **Highest regulatory risk:** concentration analysis and goal projections move toward personalized advice. Needs counsel first. Morningstar already sells X-ray [S11]. |
| 7 | Subscriptions and tiers | Price anchors: Robinhood Gold $5/mo with Cortex Digests [S5]; Simply Wall St $15.99/mo [S10]; Morningstar $249/yr [S11]; Seeking Alpha $299/yr [S9]. Charging for the service also strengthens the "for compensation" element of the adviser definition (§12.1). |

## 8. Competitive Landscape

| Product | What it does | Price | Channels | Replies over SMS? | Broker-agnostic? |
|---|---|---|---|---|---|
| **Robinhood Cortex Digests** | AI summaries of why your stocks, ETFs, and crypto moved; near real-time | Robinhood Gold, $5/mo (30-day trial) [S5] | In-app | No | No (RH assets) |
| **Public: Alpha + AI Agents** | Alpha: free AI chat over filings, transcripts, news, and holdings. Agents (announced Mar 31, 2026, waitlist) execute trading strategies from prompts. [S6][S14] | Alpha free; Agents' price not disclosed | In-app | No | No |
| **Schwab Portfolio Insights** | GenAI summaries for up to 5 of the biggest movers since the prior day, plus curated research; a client assistant planned for June 2026 [S13][S15] | Free for clients | Web/app account summary | No | No |
| **Seeking Alpha Premium** | News, quant ratings, transcripts, portfolio email alerts | $299/yr; Alpha Picks $499/yr [S9] | Web, app, email | No | Yes (manual/linked) |
| **Simply Wall St** | Visual "Snowflake" analysis, portfolio tracking, valuation and risk alerts, broker connect | $15.99/mo or $131.40/yr [S10] | Web, app, email | No | Yes |
| **Morningstar Investor** | Analyst reports, screeners, Portfolio X-ray | $249/yr [S11] | Web, email | No | Yes |
| **PortfolioPilot** | AI "financial advisor" giving personalized suggestions across goals, taxes, risk | Freemium [unverified] | Web, app | No | Yes |
| **Yahoo Finance** | Free portfolios, news feed, price alerts | Free; Plus tier [unverified] | Web, app, email/push | No | Yes (manual) |
| **TextMyStocks and similar SMS tools** | Text a ticker, get a quote; rule-based SMS alerts [S16] | Low-cost subscriptions | SMS | Keyword only, no AI chat | Yes |
| **DIY / open source** | Self-hosted "AI morning digest by email" projects [S8] | Free (user's own API keys) | Email | No | Yes |

**Takeaways**
- **The gap:** a scheduled, cited digest delivered by SMS and email, covering holdings at any broker, with conversational follow-up over SMS and depth matched to the user's experience. No competitor we found offers two-way AI chat over SMS.
- **Threat:** brokers are commoditizing "why did my stock move" and bundling it free or at $5/mo. Our defensible edges are (1) multi-broker coverage, (2) channels, (3) teaching and learning, and (4) trust (citations, reviewer gate).
- **Positioning contrast:** PortfolioPilot openly gives personalized advice, and its operator is understood to be SEC-registered [unverified]. Investing Brief must stay clearly on the education and news side, or pursue registration deliberately (§12.1).

## 9. Technical Considerations (summary only; the architecture stays the Architect's call)

- **Stack as approved:**
  - Next.js on Vercel and Supabase (Postgres, RLS, pgvector).
  - Python Cloud Run Jobs triggered by Cloud Scheduler.
  - FastAPI chat service.
  - `claude-opus-5` for all agents, with batch for the composer and reviewer.
  - Resend for email and Twilio for SMS.
- **Per-ticker sharing** is the core cost design. It only pays off once holdings overlap, which will be small with a handful of users.

### 9.1 SEC EDGAR [S17][S18]
- Limit: **10 requests per second in total across all machines.** Going over gets the IP throttled.
- A **declared User-Agent** with contact details (for example `InvestingBrief admin@yourdomain`) is required. Requests with default library UAs get 403s and a temporary block.
- **Pipeline impact:**
  - Use a single process-wide rate limiter, not one per asyncio task.
  - Map tickers to CIKs from SEC's ticker file, cached daily.
  - Make one `submissions` JSON call per CIK.
  - ETFs and mutual funds file differently (N-PORT, 497), so expect few 8-Ks for them.
  - This fits easily in the 5:00 window for hundreds of tickers.

### 9.2 Finnhub [S19][S20][S21]
- **Free tier:** 60 calls per minute plus 30 per second. Going over returns 429s.
- **Licensing is the blocker.** The ToS says all listed plans are "strictly for personal use unless explicitly stated otherwise." They also forbid redistributing "data or derived results from the data… with anyone or any 3rd party without written approval." Our AI digests are derived results shown to other people.
- **Plan change:**
  - Budget for a vendor and plan that explicitly licenses display to end users (Finnhub commercial or enterprise terms, FMP, or others). Confirm the display and redistribution terms **in writing** before onboarding anyone besides the founder.
  - Keep the `market_data.py` and `news.py` adapters vendor-neutral.
- **Throughput:** 60/min is about 900 calls in a 15-minute window. Four per-ticker endpoints limit it to about 200 unique tickers. Use date-range bulk endpoints (earnings calendar, dividends) where available.
- **Pre-market quotes:** at 5:00 ET they may be missing or stale on low tiers [unverified]. The contract already allows `quote: null`, so the composer must handle it.

### 9.3 Other technical considerations
- **SMS encoding:**
  - A 600-character GSM-7 message is about 4 concatenated segments (153 characters each).
  - **A single em dash or curly quote switches the whole message to UCS-2** (67 characters per segment), which makes it about 9–10 segments and more than doubles the cost.
  - `DISCLAIMER_SHORT` in CONTRACTS contains an em dash. Normalize `sms_text` to GSM-7 in code before sending. (The SMS footer is already ASCII.)
- **Delivery timing:** composing starts at 6:00 and review at 6:30 ET, so the earliest reliable delivery is about 6:45 ET. A 7:00 ET brief has no slack for a rerun. Consider starting 30–60 minutes earlier, or add a fallback "partial brief" path.
- **Recordkeeping:** keep prompts, model IDs, outputs, reviewer verdicts, and sources for every brief and chat turn. The plan already stores messages; add brief and reviewer artifacts. This matches FINRA's GenAI supervision expectations, which we follow as best practice even though FINRA does not regulate us [S4].

## 10. Constraints & Assumptions

**Constraints**
- Cloud compute only. Solo or small team. MVP for a handful of invite-only users.
- Educational-only chat with no open web. Disclaimers are inserted by code.
- US users, US-listed securities, and English only.
- No brokerage credentials, SSNs, or account numbers collected.
- 10DLC or toll-free SMS registration must be approved before *any* production SMS. Twilio blocks unregistered 10DLC traffic [unverified for current enforcement details].

**Assumptions to validate**
- Users will enter holdings by hand or by CSV. Onboarding friction is acceptable for early adopters.
- A daily cadence is enough, and users don't expect intraday alerts in the MVP.
- Claude with `web_search` restricted to allowed domains yields accurate, citable digests. The reviewer catches the rest.
- Costs drop per user as holdings overlap. **Untested at our scale.**
- A 2–5 minute read is the right length. SMS users will click through for detail.

## 11. Risks & Open Questions

| # | Risk | Likelihood / Impact | Mitigation |
|---|---|---|---|
| R1 | **Adviser status.** Personalized, portfolio-attuned content may fall outside the publisher exclusion, especially if we charge (§12.1). | Med / **High** | Counsel review before public launch. Soften goal-tailoring in the MVP. Keep content factual and sourced. Consider the internet-adviser registration path if personalization is core to the product. |
| R2 | **Data license breach.** Finnhub's free tier is personal-use only and forbids redistribution (§9.2). | **High** / High | Pick a licensed vendor now and keep adapters vendor-neutral |
| R3 | **Cost per user at small scale.** At 5 users × 15 holdings with little overlap (~60 unique tickers), the plan's $0.10–0.20/ticker is **$6–12/day**, or about $1.20–2.40 per user-day plus about $0.05 to compose. That is roughly $40–75/user-month, against $5–25/mo consumer anchors. | **High** / Med | Quiet-ticker short-circuit. Cap `web_search` `max_uses`. Batch the analyst stage when timing allows. Consider a cheaper model for collection and triage. Measure from day 1. |
| R4 | **Hallucination or misattribution** in a brief, e.g. the wrong company, a wrong number, or a stale event presented as news | Med / High | Structured digests with source IDs. Reviewer checks claims against sources. Automated link check. "Report an issue" link. Post a correction in the next brief. |
| R5 | **Directive-advice leakage in chat**, especially multi-turn jailbreaks and P3-style questions | Med / High | Rules in code plus the prompt. CI eval with multi-turn cases. Log and sample-review 100% of MVP chats. |
| R6 | **SMS registration delay or rejection.** Campaign review is currently 10–15 days [S3]. Financial content may draw extra scrutiny [unverified]. | Med / Med | Submit on day 1. Launch email-first if SMS isn't ready. Describe the use case accurately (informational account updates). Use our own domain for links. |
| R7 | **TCPA exposure** from natural-language opt-outs that don't match exact keywords, 7am sends, or promotional content in SMS (§12.3) | Med / High (statutory damages) | Expand opt-out detection. Default to 8am. No marketing in SMS. |
| R8 | **Link-scanner auto-unsubscribes** when the GET unsubscribe endpoint changes state (§12.4) | **High** / Med | Show a confirmation page on GET. Change state on POST, including RFC 8058 one-click. |
| R9 | **Broker commoditization.** Robinhood, Public, and Schwab offer AI summaries in-app for free or $5 [S5][S6][S13]. | High / Med (long-term) | Focus on multi-broker coverage, SMS, and learning. Don't compete on real-time data. |
| R10 | **"AI-washing" claims in marketing.** The SEC has brought AI-washing cases, and FINRA flags overstated AI claims [S4]. | Low / Med | Describe the AI accurately. No performance claims. Nothing like "agents that beat the market". |

**Open questions for the PM and product owner**
1. Will the MVP be free? Does it stay free? This affects "for compensation" and the choice of vendor license.
2. Is "framed around your goals" core to the product, or can the MVP work with experience- and interest-based depth only? This drives R1.
3. Which data vendor and budget? Who signs the license?
4. Is SMS required on day 1, or is launching email-first acceptable while 10DLC is pending?
5. Business entity and EIN? 10DLC sole-proprietor brands can't use VoIP numbers and are capped at low volumes [S2]. A standard brand needs an EIN.
6. Mutual funds and target-date funds in 401ks: what does the brief say about them when there's no per-fund news?
7. Who reviews reviewer-flagged briefs before 7am, and what is the fallback if nobody is available? Hold the brief, or send a "market only" version?

## 12. Regulatory Notes

> **NOT LEGAL ADVICE.** This is an analyst's research summary to help frame questions for counsel. Investing Brief needs review by a qualified US securities lawyer (Advisers Act and state adviser law) and a telecom/privacy lawyer (TCPA, CAN-SPAM, state privacy) **before any public launch or any paid offering.**

### 12.1 Investment Advisers Act: publisher exclusion (*Lowe v. SEC*, 1985) [S22][S23]
- The Act excludes "the publisher of any bona fide newspaper, news magazine or business or financial publication of general and regular circulation." In *Lowe*, the Supreme Court read that exclusion to cover publications that are:
  1. **Impersonal.** They don't offer "individualized advice attuned to any specific portfolio or to any client's particular needs." Congress aimed at person-to-person, fiduciary-type relationships.
  2. **Bona fide.** Genuine, disinterested commentary, not promotional material or touting.
  3. **Of general and regular circulation.** Published on a regular schedule, not sporadically or timed to specific market activity.
- **Where Investing Brief is exposed:**
  - **Impersonal: high risk.** Each brief is built from the user's holdings and position weights, ranked for them, and "framed around the user's goals" (`relevance_to_goals`). The chat explains trade-offs "in light of the user's stated goals". A risk-tolerance and drawdown questionnaire is a hallmark of a suitability profile. This is the criterion most likely to fail.
  - **General circulation: medium risk.** Every user gets a unique document. The daily schedule helps, but real-time alerts later would be "timed to market activity".
  - **Bona fide: low risk** if we never promote securities and have no conflicts. We must never get paid by issuers or take affiliate or broker referral fees tied to securities.
- **Mitigating factors to raise with counsel:**
  - Content limited to factual, sourced news (what happened) may not be "advice as to the value of securities or the advisability of investing" at all.
  - The no-directive policy and reviewer gate.
  - Educational framing.
  - No compensation during the MVP. "Compensation" is read broadly, though.
- **Alternatives if personalization is essential:**
  - Register as an adviser. The SEC's **internet adviser exemption** (Rule 203A-2(e)) allows SEC registration for advisers that serve clients only through an interactive website. It was amended in 2024 [unverified details].
  - Registration brings Form ADV, fiduciary duty, the marketing rule, books and records, and a compliance program. That is a major cost and scope decision.
  - State adviser and "investment adviser representative" rules also apply below SEC thresholds.

### 12.2 SEC/FINRA on AI-generated investment content
- **SEC "Predictive Data Analytics" conflicts rule (proposed Aug 2023):** formally **withdrawn on June 12, 2025** along with 13 other proposals [S1][S24]. There is no AI-specific SEC rule in force. Any new rule would need a fresh proposal. Existing antifraud standards and AI-washing enforcement still apply.
- **FINRA 2026 Regulatory Oversight Report (Dec 9, 2025):**
  - Has a standalone GenAI section covering governance, hallucination and bias testing, supervision, and recordkeeping. It addresses AI agents for the first time.
  - Warns that AI claims in communications must be accurate and not overstated [S4].
  - FINRA only regulates member broker-dealers, but these are reasonable best practices, and a future broker partner would expect them.
- **Model provider terms:** check the Claude usage policy's requirements for financial-guidance use cases (e.g., disclosing AI use, human review) [unverified; confirm against the current policy].

### 12.3 SMS: TCPA, A2P 10DLC, CTIA
- **Consent:**
  - Automated texts need prior express consent. Marketing content needs **prior express written consent**. Keep SMS briefs purely informational and requested by the user.
  - Log the exact consent text, the timestamp, and the IP address. The plan already has a `consents` table.
  - The FCC's 2023 "one-to-one consent" rule was **vacated** by the 11th Circuit on Jan 24, 2025 [S25].
- **Revocation (plan change):**
  - Since April 11, 2025, consumers may revoke consent by **any reasonable means**. Keywords such as STOP, QUIT, END, REVOKE, OPT OUT, CANCEL, and UNSUBSCRIBE, as well as plain-language replies ("stop texting me"), must be honored within 10 business days. One confirmation text is permitted.
  - The broader "revoke-all" rule (an opt-out applies to all message types) is delayed to **January 31, 2027** [S25][S26][S27].
  - **CONTRACTS currently specifies only STOP, START, and HELP.** Expand keyword matching, and add an LLM-independent intent check for plain-language opt-outs *before* the model is called.
- **Time of day:**
  - Federal TCPA calling-hour limits (8am–9pm local) apply to telephone *solicitations*.
  - Several state "mini-TCPA" laws set tighter windows for commercial texts [unverified per state].
  - A 7am brief is defensible only if it is purely informational. Safer default: SMS at 8am local or later, with users allowed to choose earlier.
- **A2P 10DLC:**
  - Registration requires a brand and a campaign. **Campaign vetting currently takes 10–15 days** [S3][S2].
  - Fees: a $15 vetting fee per campaign. Sole-proprietor brands pay $4 once plus $2/month, can't use VoIP or Twilio numbers as the contact number, and have tight volume caps [S2].
  - Registration requires a public privacy policy and terms that describe SMS use, sample messages, and opt-in wording.
  - Alternative: a verified toll-free number.
  - **Start on day 1.**

### 12.4 Email: CAN-SPAM and mailbox-provider rules
- Include a working unsubscribe, honored within 10 business days, and a valid physical postal address. No deceptive headers or subjects.
- **Plan change:**
  - Corporate link scanners and mail-security tools pre-fetch links. The current `GET /api/unsubscribe?token=` changes state on GET, so it will **silently unsubscribe users**.
  - Show a confirmation page on GET and change state on POST.
  - Add `List-Unsubscribe` and `List-Unsubscribe-Post` headers (RFC 8058 one-click), plus SPF, DKIM, and DMARC on the sending domain. Gmail and Yahoo require these for bulk senders; they are good practice at any volume [unverified thresholds].

### 12.5 Privacy
- Holdings combined with a questionnaire count as sensitive financial profile data.
- Needs: a privacy policy (CCPA/CPRA and other state laws), data minimization, deletion on request, and RLS (already planned).
- Whether GLBA applies to a non-adviser publisher needs counsel's view.

---

## Appendix: Sources

| ID | Source |
|---|---|
| S1 | Dechert, "SEC Withdraws Significant Number of Rule Proposals" (Jun 2025): https://www.dechert.com/knowledge/onpoint/2025/6/sec-withdraws-significant-number-of-rule-proposals.html |
| S2 | Twilio, A2P 10DLC Sole Proprietor Brands FAQ: https://support.twilio.com/hc/en-us/articles/9550596959643-A2P-10DLC-Sole-Proprietor-Brands-FAQ ; Direct Sole Proprietor overview: https://www.twilio.com/docs/messaging/compliance/a2p-10dlc/direct-sole-proprietor-registration-overview |
| S3 | Twilio, A2P 10DLC Campaign Vetting FAQ: https://support.twilio.com/hc/en-us/articles/11587910480155-A2P-10DLC-Campaign-Vetting-FAQ ; Onboarding guide: https://support.twilio.com/hc/en-us/articles/11847054539547-A2P-10DLC-Campaign-Onboarding-Guide |
| S4 | FINRA 2026 Oversight Report, GenAI: https://www.finra.org/rules-guidance/guidance/reports/2026-finra-annual-regulatory-oversight-report/gen-ai ; Debevoise summary: https://www.debevoise.com/insights/publications/2025/12/finras-2026-regulatory-oversight-report-continued |
| S5 | Robinhood, Cortex Digests support article: https://www.robinhood.com/us/en/support/articles/cortex-digests ; Robinhood on X (Gold $5/mo): https://x.com/RobinhoodApp/status/2031731957252448633 |
| S6 | Public Help Center, "What is Alpha": https://help.public.com/en/articles/9354354-what-is-alpha |
| S7 | Investing.com, "How Retail Investors Are Using AI in 2026": https://www.investing.com/blog/how-retail-investors-are-using-ai-in-2026-339 |
| S8 | GitHub, Chinopun/Investment-App (AI morning digest by email): https://github.com/Chinopun/Investment-App |
| S9 | Seeking Alpha pricing review (2026): https://traderhq.com/seeking-alpha-premium-review-detailed-analysis-benefits-cost-features/ ; plans compared: https://www.matchmybroker.com/articles/seeking-alpha-subscriptions-compared |
| S10 | Simply Wall St review/pricing (2026): https://stockunlock.com/simply-wall-st-review.html ; portfolio features: https://simplywall.st/features/portfolio |
| S11 | Morningstar Investor cost (2026): https://topratedfirms.com/learn/morningstar/morningstar-cost.aspx ; https://www.wallstreetsurvivor.com/is-morningstar-worth-it/ |
| S12 | PortfolioPilot: https://portfoliopilot.com/ |
| S13 | Schwab press release, AI Portfolio Insights (2026): https://pressroom.aboutschwab.com/press-releases/press-release/2026/Charles-Schwab-Launches-AI-Powered-Capability-That-Helps-Investors-Understand-Portfolio-Performance-and-Market-Activity/default.aspx |
| S14 | PR Newswire, "Public Becomes the First Brokerage To Introduce AI Agents for Your Portfolio" (Mar 31, 2026): https://www.prnewswire.com/news-releases/public-becomes-the-first-brokerage-to-introduce-ai-agents-for-your-portfolio-302729050.html |
| S15 | WealthManagement.com, Schwab client-facing AI agents (June): https://www.wealthmanagement.com/ria-news/schwab-makes-ai-push-with-client-facing-agents-to-roll-out-in-june |
| S16 | TextMyStocks: https://textmystocks.com/ |
| S17 | SEC, Accessing EDGAR Data (fair access): https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data |
| S18 | SEC, new rate control limits: https://www.sec.gov/filergroup/announcements-old/new-rate-control-limits |
| S19 | Finnhub Terms of Service: https://finnhub.io/terms-of-service |
| S20 | Finnhub rate limit docs: https://finnhub.io/docs/api/rate-limit |
| S21 | Finnhub free tier summary: https://apicostcalc.com/finnhub.html |
| S22 | *Lowe v. SEC*, 472 U.S. 181 (1985), Justia: https://supreme.justia.com/cases/federal/us/472/181/ ; FindLaw: https://caselaw.findlaw.com/court/us-supreme-court/472/181.html |
| S23 | First Amendment Encyclopedia, *Lowe v. SEC*: https://firstamendment.mtsu.edu/article/lowe-v-securities-and-exchange-commission/ |
| S24 | Federal Register, Withdrawal of Proposed Regulatory Actions (Jun 17, 2025): https://www.federalregister.gov/documents/2025/06/17/2025-11110/withdrawal-of-proposed-regulatory-actions ; SEC S7-12-23: https://www.sec.gov/rules-regulations/2025/06/s7-12-23 |
| S25 | ComplianceHub, "TCPA 2026: one-to-one consent rule vacated": https://compliancehub.wiki/tcpa-2026-consent-revocation-one-to-one-rule-vacated-compliance/ |
| S26 | Consumer Financial Services Law Monitor, FCC extends "revoke-all" to Jan 31, 2027: https://www.consumerfinancialserviceslawmonitor.com/2026/01/fcc-further-extends-effective-date-for-tcpa-revoke-all-rule/ |
| S27 | Nixon Peabody, FCC partially delays TCPA consent revocation rules: https://www.nixonpeabody.com/insights/alerts/2025/04/11/fcc-partially-delays-new-tcpa-consent-revocation-rules |
