# Launch checklist: before anyone else is invited

> Story 6.4 (AC1, AC5, AC6) and Story 6.7 (AC4). Started 2026-10-09.
> **The rule:** nobody beyond the founder and the 4 friends already planned gets an invite until every item
> marked **Required** below is signed. Only then do `LAUNCH_CHECKLIST_SIGNED` and `DATA_LICENSE_CONFIRMED=true`
> get set (see "Go-live" at the end).

How to use this page: when an item is done, change its **Status** to "Done", fill in **Signed by** and
**Date**, and commit the change. For a lawyer's item, "Signed by" is the lawyer's name, and the evidence is their
email or letter (keep it outside the code repository; just note where it is).

## At a glance

| # | Item | Who does it | Required? | Status |
|---|---|---|---|---|
| 1 | Securities lawyer: the daily brief and chat as they are today (`format_only`), starting with "is a brief built from your holdings impersonal?" | Lawyer | Required | Not started |
| 2 | Securities lawyer: importance ratings (1-5) | Lawyer | Required | Not started |
| 3 | Securities lawyer: the reference library and its test set (compliance corpus) | Lawyer | Required once built | Not built yet |
| 4 | Securities lawyer: Market commentary section | Lawyer | Only to turn commentary on | Not started |
| 5 | Securities lawyer: goal-based briefs (`goal_aware`) | Lawyer | Only to turn it on | Not started |
| 6 | Privacy and email lawyer: CAN-SPAM, privacy (CCPA), data retention | Lawyer | Required | Not started |
| 7 | Legal pages final (Terms, Privacy, Disclaimer) | Lawyer, then code | Required | Drafts live |
| 8 | Postal address in every email (D14) | Founder | Required | Not started |
| 9 | Market-data license with display rights (D3) | Founder | Required | Not started |
| 10 | AI models chosen for real users (risk 6) | Founder | Required | Not started |
| 11 | Google Cloud billing decided before 2026-12-30 (risk 11) | Founder | Required | Not started |
| 12 | DMARC record for investingbrief.ai email | Founder | Required | Not started |
| 13 | Leaked-password protection in Supabase | Founder | Required | Not started |
| 14 | Chat service security update (PR #28) | Founder + code | Required | Built, waiting |
| 15 | Stock research table locked to each reader's own stocks (L1) | Code | Required | **Done** |
| 16 | Beta cap of 25 accounts enforced in the database | Code | Required | **Done** (confirm it is live) |
| 17 | Go-live switch in the website code (Story 6.7 AC4) | Code | Required | Not built |
| 18 | Five-day test run passed (soak, Story 6.7) | Founder | Required | Not started |
| 19 | Manual end-to-end test (Story 6.7 AC3) | Founder | Required | Not started |
| 20 | Text-message registration (10DLC, Story 6.5) | Founder + lawyer | **Not required** for the email-only beta | Not started |
| 21 | State law: does any state require registration anyway? | Lawyer | Required | Not started |
| 22 | Business entity: form an LLC first? | Founder + lawyer | Required (a decision, either way) | Not started |

---

## Lawyer sign-offs

The lawyer gets one folder with everything they need: the **counsel packet** (how to build it is at the end of
this page). Asking for items 1-7 and 21-22 in one engagement is the cheapest way to do it.

### 1. Securities lawyer: the brief and chat as they are today (`format_only`)
- **What:** a US securities lawyer confirms the product fits the "publisher's exclusion" in the Investment
  Advisers Act, as the Supreme Court read it in *Lowe v. SEC* (1985): impersonal, genuine, and published on a
  regular schedule. See `docs/brief.md` §12.1 for the reasoning.
- **Why:** if it doesn't fit, the product could count as giving investment advice without being a registered
  adviser. The riskiest part is "impersonal": each reader's brief is built from their own holdings.
- **The first question to ask:** is a brief built from each reader's own holdings still "impersonal" under
  *Lowe v. SEC* and the 2024 Seeking Alpha decision (SDNY)? Our strongest point is that the research on a stock is
  shared: it is written once per day and is the same for everyone who holds that stock. Checked in the code on
  2026-10-09, here is what is true and what isn't:
  - **The same for everyone:** the research on each stock (one shared record per stock per day). The research
    step never sees who holds the stock, their other holdings, how much they own, or their questionnaire answers.
    Each news item's section, importance rating, category, sources, and dates are copied into every brief by code.
  - **Different per reader:** which stocks appear (their holdings and watchlist); how many items per section (2 or
    5, by their chosen length); the order of stocks (by importance, then alphabetical; never by position size);
    the **wording** of an item, because the writing step may shorten or simplify an item's headline and summary,
    the "link to the company" sentence on macro and sector items, and the source credit on commentary items (it
    must still name the same source), for the reader's length, tone, and experience level (same facts, rating,
    and sources); and the short framing
    written for each reader (intro, market summary, email and text teasers, the "learn as you read" note).
  - **So the honest claim is:** "the analysis is identical; its wording can be adjusted for reading level", not
    "word for word identical". If the lawyer wants word for word, we can switch off the per-reader re-wording
    (a small code change) and keep only fixed-template framing.
  - **Only in goal-based mode (off):** order by position size and goal-related notes; see item 5.
  - **Not built yet:** "connect the dots" themes across a reader's holdings would be per-reader text and need the
    same review before they ship.
  - The packet's `identical-analysis.md` shows this on real briefs: each item next to the shared research it came
    from, and, when two included accounts hold the same stock on the same day, side by side.
- **Ask them too:** does being free help on the "for compensation" part of the adviser definition, and would
  sponsorships or public sample briefs change that (PRD F22, F23)? Is the chat's answer to "should I sell X?"
  enough?
- **Evidence:** the counsel packet (sample briefs, chat transcripts, disclaimers, questionnaire).
- **Required:** yes. **Status:** Not started. **Signed by:** __________ **Date:** __________

### 2. Securities lawyer: importance ratings
- **What:** every news item shows "Importance 1/5" to "Importance 5/5", meaning how significant the news is to
  the company (PRD FR43), never a likely price move. The lawyer confirms a "5/5" next to a stock doesn't read as
  a buy or sell signal, given the wording and the neutral grey styling.
- **Why:** ratings already ship to everyone, so this is part of the go-live review (Story 6.4 AC5, PRD risk 9).
- **Evidence:** the packet's four-section sample briefs (`briefs/*/brief.md`) and `product-rules.md` (the
  rubric). The packet aims for 5 four-section briefs; it says how many exist when you build it.
- **Required:** yes. **Status:** Not started. **Signed by:** __________ **Date:** __________

### 3. Securities lawyer: the compliance reference library and its test set
- **What:** the "second opinion" checker (the compliance adjudicator, PRD FR39) looks things up in a curated
  library of SEC and FINRA material and labelled example briefs. The lawyer reviews that library and its test
  set before it is trusted with real readers.
- **Why:** if the library is wrong, the checker can wrongly clear a brief (PRD risk 7).
- **Status:** **Not built yet** (Stories 4.8 and 4.9). Until it exists, this item waits; the packet says
  "not available" for it. The chat's own reference articles (a different, educational library) are in the packet
  under `corpus/` with their version.
- **Required:** once the adjudicator is built. **Signed by:** __________ **Date:** __________

### 4. Securities lawyer: Market commentary (only to turn it on)
- **What:** the fourth section of each stock would summarize other people's opinions and analyst rating changes,
  with attribution and links (PRD FR42 section 4, FR44).
- **Why:** this is the closest thing to advice in the product (PRD risk 10). Until this item is signed,
  `COMMENTARY_SECTION_ENABLED` stays `false`: nothing is collected, and every reader, the founder included, sees
  "This part of the brief is coming soon." Ask the lawyer to look at the planned bull/bear cards (E9) and
  sentiment (E10) at the same time; they raise the same question.
- **How to turn it on afterwards:** `docs/runbooks/enable-goal-aware.md`, part B.
- **Required:** only to turn commentary on. **Status:** Not started. **Signed by:** __________ **Date:** __________

### 5. Securities lawyer: goal-based briefs (`goal_aware`, only to turn it on)
- **What:** a second mode where the brief and chat are framed around each reader's stated goals and risk answers.
- **Why:** this is much more personal, so it is more likely to fall outside the publisher's exclusion. It stays
  off (PRD NFR3) unless this separate line is signed. You can launch without ever turning it on.
- **Evidence:** the packet's chat transcripts include both modes. No real goal-based brief has ever been made.
- **How to turn it on afterwards:** `docs/runbooks/enable-goal-aware.md`, part A.
- **Required:** only to turn it on. **Status:** Not started. **Signed by:** __________ **Date:** __________

### 6. Privacy and email lawyer
- **What:** a lawyer who knows US email and privacy law checks:
  - **CAN-SPAM:** the unsubscribe link, the one-click unsubscribe, the postal address (item 8), and that the
    "from" line isn't misleading.
  - **Privacy (CCPA and state laws):** the privacy policy, account deletion, and what is kept afterwards. Two
    open choices: issue reports are deleted with the account (A4), and text-message consent and STOP records keep
    the phone number (A5).
  - **TCPA (texts):** only when text messages are turned on; see item 20.
- **Why:** these laws apply from the first email to anyone other than yourself.
- **Evidence:** `disclaimers.md` in the packet (every consent sentence, word for word) and the legal pages.
- **Required:** yes (TCPA part only when texts start). **Status:** Not started.
  **Signed by:** __________ **Date:** __________

### 7. Legal pages final
- **What:** the lawyers approve the Terms of Service, Privacy Policy, and Disclaimer pages (and SMS Terms when
  texts start). Then a code change removes the "DRAFT — requires legal review" banner in
  `apps/web/src/app/legal/layout.tsx` and bumps `TERMS_VERSION` in `apps/web/src/lib/constants.ts`.
- **Why:** readers agree to these pages at signup. The consent sentences still say "Investing Brief"; the lawyer
  decides whether they should say "investingbrief.ai" (PRD F28). Changing them means a new version.
- **Required:** yes. **Status:** Drafts live with the DRAFT banner. **Signed by:** __________ **Date:** __________

## Founder items

### 8. Postal address in every email (D14)
- **What:** get a PO box or virtual mailbox (not your home address), then set `EMAIL_PHYSICAL_ADDRESS` to it in
  `.env.production` and run `deploy.sh jobs`.
- **Why:** US law (CAN-SPAM) requires a real postal address in every commercial email. Until it is set, emails
  show the placeholder "123 Example St, City, ST 00000".
- **Required:** yes. **Status:** Not started. **Done by:** __________ **Date:** __________

### 9. Market-data license with display rights (D3, Story 6.3)
- **What:** a paid market-data plan whose terms allow showing prices, key figures, and (ideally) analyst rating
  changes to other people. Record the vendor, plan, and the written display terms.
- **Why:** the free Finnhub plan is for personal use; showing its data to others needs a license (PRD risk 3).
- **Ask the vendor in writing:**
  - Are **exchange fees** included in the price, or billed on top (stock exchanges charge their own fees for
    showing their prices to other people, often per reader)?
  - Does sending the data **by email** count as "display" under the license (some licenses cover a website only)?
    The same question for text messages, later.
  - May **AI-written text built from your numbers** be shown to readers? Our briefs are written by an AI model
    that reads the vendor's data, and some vendors' terms limit AI use or "derived" output that contains their
    data (Massive's terms do, for example).
- **Where to start:** the analyst's pick for the beta is Tiingo's redistribution plan; check the three answers
  above before signing.
- **Required:** yes. **Status:** Not started. **Exchange fees included?** ______ **Email counts as display?** ______
  **AI-written text allowed?** ______
  **Vendor and plan:** __________ **Signed by:** __________
  **Date:** __________

### 10. AI models chosen for real users (PRD risk 6, F7)
- **What:** decide which Claude model each part uses for real readers. Today, during founder testing, research
  and the reviewer use `claude-sonnet-5`, the writer (composer) uses `claude-haiku-4-5`, and the chat uses
  `claude-sonnet-5`. Decide with the five-day test data: cost per reader per day (target $0.25 or less), source
  coverage, and the advice-policy test results. The reviewer should stay on the strongest model.
- **Why:** this is the biggest cost decision, and a weaker model may write closer to advice.
- **Required:** yes. **Status:** Not started. **Chosen:** __________ **Date:** __________

### 11. Google Cloud billing before 2026-12-30 (PRD risk 11)
- **What:** the research jobs and chat run on a Google Cloud free trial that ends **2026-12-30**. Upgrade to a
  paid billing account (keep the $10 and $20 budget alerts) or move.
- **Why:** if nothing is done, the briefs and the chat stop on that date.
- **Required:** yes. **Status:** Not started. **Done by:** __________ **Date:** __________

### 12. DMARC record for investingbrief.ai email
- **What:** add a DNS TXT record in Vercel: name `_dmarc`, value `v=DMARC1; p=none;`. SPF and DKIM are already
  done (Resend verified the domain on 2026-10-05).
- **Why:** Gmail and Yahoo expect SPF, DKIM, and DMARC; without DMARC, briefs are more likely to land in spam
  (PRD NFR8).
- **Required:** yes. **Status:** Not started. **Done by:** __________ **Date:** __________

### 13. Leaked-password protection in Supabase
- **What:** in the Supabase dashboard, Authentication settings, turn on leaked-password protection.
- **Why:** it refuses passwords already exposed in public data breaches (PRD Story 6.4 AC6 item f).
- **Required:** yes. **Status:** Not started. **Done by:** __________ **Date:** __________

### 14. Chat service security update (PR #28)
- **What:** PR #28 gives the chat service its own limited database login and Google Cloud permissions and locks
  its software dependencies. It is built and its checks pass; it needs about 15 minutes of founder steps (in the
  PR description), then merge and redeploy.
- **Why:** today the chat service uses a database login that can do more than it needs. If it were ever broken
  into, less damage could be done with the limited login.
- **Required:** yes. **Status:** Built, waiting for the founder. **Done by:** __________ **Date:** __________

## Already done in code

### 15. Stock research table locked (QA "L1")
- **What:** signed-in readers can read only the research for stocks they hold or watch, not every reader's
  stocks.
- **Status:** **Done.** Migration `supabase/migrations/20261003000000_digest_read_scope.sql`, applied to the live
  database on 2026-10-02.

### 16. Beta cap of 25 accounts
- **What:** the database refuses a new signup once there are 25 accounts, even if someone bypasses the website.
- **Status:** **Done** in code: migration `supabase/migrations/20261005000000_beta_cap.sql`. Confirm it is applied
  to the live database (Supabase dashboard, Database, Migrations: `20261005000000` is listed) and that
  `BETA_MAX_USERS` in Vercel is also 25. **Checked by:** __________ **Date:** __________

### 17. Go-live switch in code (Story 6.7 AC4)
- **What:** a code guard so `DATA_LICENSE_CONFIRMED=true` only works when `LAUNCH_CHECKLIST_SIGNED` is also set
  to the date this checklist was completed. Until then, invites can only go to the admin addresses.
- **Status:** Not built (Story 6.7). Until it is, the rule is enforced by hand: don't set
  `DATA_LICENSE_CONFIRMED=true` before this page is complete.

## Proof that it works

### 18. Five-day test run (soak, Story 6.7)
- **What:** 5 trading days in a row with the schedule on, founder account only. Pass: on time with no manual
  rerun on at least 4 of the 5 days, nothing unsafe sent, and the cost recorded every day.
- **Required:** yes. **Status:** Not started. **Passed on:** __________

### 19. Manual end-to-end test (Story 6.7 AC3)
- **What:** invite link, signup, holdings, teaser email, "Read your full brief", ask "should I sell NVDA?" in the
  chat (expect an educational answer with sources), then unsubscribe.
- **Required:** yes. **Status:** Not started. **Passed on:** __________

### 20. Text-message registration (10DLC, Story 6.5)
- **Not required for the email-only beta.** Needed only before texts are turned on (`SMS_ENABLED=true`), along
  with the TCPA part of item 6. Registration takes about 10-15 days once the business identity is chosen.

## Business and state law

### 21. State law: does any state require registration anyway?
- **What:** ask the securities lawyer whether any US state requires investment-adviser registration (or a
  notice filing) for this product even if the federal publisher's exclusion applies. States have their own
  adviser laws, and not all of them copy the federal exclusion word for word.
- **Why:** readers can live in any state; one state's rule can apply even when the federal answer is fine.
- **Required:** yes. **Status:** Not started. **Answer:** __________ **Signed by:** __________ **Date:** __________

### 22. Business entity: form an LLC first?
- **What:** decide, with the lawyer's advice, whether to form an LLC (or another company) before inviting more
  readers, instead of running the product as an individual.
- **Why:** a company can separate personal assets from the product's legal risk, the data-vendor and lawyer
  contracts would be signed in its name, and text-message registration (item 20) gets higher limits as a company
  than as a sole proprietor (PRD risk 5).
- **Required:** yes, as a decision (either answer is fine). **Decision:** __________ **Date:** __________

---

## Go-live

When every **Required** item above is signed:
1. In Vercel (Production), set `LAUNCH_CHECKLIST_SIGNED` to today's date (YYYY-MM-DD) and
   `DATA_LICENSE_CONFIRMED=true`, then redeploy.
2. Raise `BETA_MAX_USERS` (Vercel) and the database cap together if you want more than 25 accounts.
3. Create the first invite for someone outside the admin list.

---

## Building the counsel packet

The packet is a folder of readable files for the lawyer: sample briefs, chat transcripts, disclaimers, the
questionnaire, the chat's reference library, and a `README.md` index that says what is included and what isn't
available yet. It only reads the database (it can't change anything), it includes only the accounts you name,
and it replaces names, email addresses, phone numbers, and link tokens with placeholders.

Run it on your own computer (Python is fine there; only the website tools are blocked):

```powershell
cd "C:\Users\tsupa\Desktop\Stupid Projects\investing-brief"
git pull
python -m venv .venv
.venv\Scripts\activate
pip install -e services/research -e services/chat
```

**Step 1, chat transcripts** (20 questions, at least 8 of them "should I sell?"-style, in both modes, asked by a
made-up reader). This calls Claude, so it needs a Claude API key for local use from the Claude Console. About 50 to
100 calls, roughly $1-5:

```powershell
cd services\chat
$env:ANTHROPIC_API_KEY = "<key from the Claude Console>"
python -m chat.counsel_transcripts --out ..\..\.local\counsel-transcripts --real
```

(Without `--real` it uses a free stand-in model; that version only proves the wiring and is marked "fake".
It stops after 150 calls at most, which you can change with `--max-calls`, and prints how many calls and tokens it
used. Both tools only write inside the project's `.local` folder.)

**Step 2, the packet.** Use the production database connection string (Supabase, Project Settings, Database,
connection string; the same pooler string you saved before):

```powershell
cd ..\research
$env:DATABASE_URL = "<Supabase connection string>"
python -m research.ops.counsel_packet --user-email <your account email> --transcripts-dir ..\..\.local\counsel-transcripts
```

The folder appears under `.local\counsel-packet\<date-time>\` (never committed to git). Open its `README.md`,
read every file before sending, then zip the folder for the lawyer. Options: `--briefs 10` (how many sample
briefs), `--eval-report <file>` (add an advice-policy test report once Story 5.7 exists), `--no-redact` (keep
your own name and email).

What the packet can't include yet, and why: week-ahead briefs (not built, Stories 3.8 and 4.10), advice-policy
and adjudicator test results (not built, Stories 5.7, 4.8, 4.9), goal-based sample briefs (that mode has never
been switched on), questionnaire screenshots (a script still to write, run in GitHub Actions).

## Change log
| Date | Change | Author |
|---|---|---|
| 2026-10-09 | First version: Story 6.4 AC1, AC5, AC6 and Story 6.7 AC4 items, the packet steps | Dev agent (Story 6.4) |
| 2026-10-09 | Item 1: what is and isn't the same for every reader (checked in the code); vendor questions in item 9 (exchange fees, email as display, AI-written text from their data); new items 21 (state registration) and 22 (LLC) | Dev agent (Story 6.4) |
