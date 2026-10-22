# Shared contracts

The web app (TypeScript), the research service (Python) and the chat service (Python) all read
and write the same Postgres tables (`supabase/migrations/`). The JSON shapes below are the
contract between them. Change them here first.

## Disclaimer (verbatim, code-inserted — never left to the model)

```
DISCLAIMER_SHORT = "Educational information only — not investment, tax, or legal advice."
DISCLAIMER_LONG  = "Investing Brief provides general educational information and news summaries. It is not a registered investment adviser or broker-dealer, and nothing it sends is a recommendation to buy, sell, or hold any security. Information may be incomplete or delayed. Consider consulting a licensed financial professional before making investment decisions."
DISCLAIMER_VERSION = "2026-09-16"
```

SMS footer: `"Info only, not advice. Reply STOP to opt out, HELP for help."`

Where each disclaimer goes (PRD D13, C9):

| Surface | Disclaimer inserted by code |
|---|---|
| Brief email (HTML + text) | `DISCLAIMER_LONG` in the footer (plus postal address and unsubscribe link). Since PRD F8 the email is a no-reply teaser (see [Brief email](#brief-email)); the same footer applies. |
| Brief SMS | **SMS footer only.** Body is `to_gsm7(sms_text + "\n" + brief_url + "\n" + SMS_FOOTER)`. No `DISCLAIMER_SMS`: the footer already says "not advice", and the brief stays at ≤ 5 GSM-7 segments. |
| Chat reply, SMS | `DISCLAIMER_SMS` on the first SMS reply of the user's local day; SMS footer rules per the chat service |
| ~~Chat reply, email~~ | **Removed by PRD F8 (2026-09-30):** there is no email chat. (Was: `DISCLAIMER_SHORT` on the first email reply of the day; `DISCLAIMER_LONG` in every reply footer.) |
| Web chat / brief archive | `DISCLAIMER_SHORT` shown permanently in the UI |

### SMS encoding (GSM-7)

Every outbound SMS body (brief SMS and chat replies) must pass through `to_gsm7(text)` right before
sending. A single non-GSM-7 character (em dash, curly quotes, emoji) switches the whole message to UCS-2
and roughly doubles the segment count. Replacements: `— –` → `-`, `‘ ’` → `'`, `“ ”` → `"`, `…` → `...`,
non-breaking space → space; drop any remaining non-GSM-7 characters. SMS-safe short disclaimer:
`DISCLAIMER_SMS = "Educational info only - not investment, tax, or legal advice."`

## Personalization mode {#personalization-mode}

Decided by the product owner on 2026-09-16: build both modes, and default to the cautious one until a
securities lawyer approves goal framing. Background: under Lowe v. SEC, the publisher's exclusion covers
only content that is *impersonal*.

`PERSONALIZATION_MODE` (server env) and `NEXT_PUBLIC_PERSONALIZATION_MODE` (web) take one of two values:

| | `format_only` (**default**) | `goal_aware` |
|---|---|---|
| Questionnaire collects | experience, account_types, interests, exclusions, brief_length, tone, chat_* | all of those, plus goals, specific_target, time_horizon, risk_answers, risk_score, drawdown_reaction |
| Brief item ranking | materiality only; holdings decide *which* tickers appear, not their order | materiality × position weight |
| `intro` / `relevance_to_goals` | general educational context ("why this kind of news can matter to long-term investors"); `relevance_to_goals` = "" | framed around the user's stated goals |
| Chat system prompt | experience + chat style only; no goals/risk/weights | also includes goals, horizon, risk |

Every consumer must tolerate goal/risk fields being absent. Fields already stored stay in the database
but are ignored in `format_only`.

`SMS_ENABLED` (server) / `NEXT_PUBLIC_SMS_ENABLED` (web) defaults to `false`: this is an email-first
beta. SMS registration is pending, and there is no business entity yet. When false, the web app shows
SMS as "coming soon" and doesn't let users pick it, and the deliverer skips SMS.

## Questionnaire (`profiles.questionnaire`) {#questionnaire}

```jsonc
{
  "version": 1,
  "goals": ["growth" | "income" | "preservation" | "specific_target"],   // 1+ values
  "specific_target": { "description": "Down payment", "year": 2030 } | null,
  "time_horizon": "lt_3y" | "3_10y" | "gt_10y",
  "risk_answers": [1-5, 1-5, 1-5, 1-5, 1-5],          // 5 Likert answers
  "risk_score": 1-5,                                    // rounded mean, computed client-side
  "drawdown_reaction": "sell_all" | "sell_some" | "hold" | "buy_more",
  "experience": "beginner" | "intermediate" | "advanced",
  "account_types": ["taxable","ira","roth_ira","401k","hsa","other"],
  "interests": ["esg","dividends","tech","healthcare","energy","financials","real_estate","international","small_caps"],
  "exclusions": "free text, topics to skip",
  "brief_length": "short" | "standard",                 // ~2 min vs ~5 min read
  "tone": "plain" | "detailed",
  "chat_style": "simple" | "balanced" | "technical",
  "chat_glossary": true,
  "chat_focus": "fundamentals" | "macro" | "dividends" | "general"
}
```

## Raw ticker data (`raw_ticker_data.data`) {#raw-ticker-data}

```jsonc
{
  "symbol": "AAPL", "name": "Apple Inc.", "type": "stock",
  "quote": { "price": 0, "prev_close": 0, "change_pct": 0, "change": 0 | null, "as_of": "ISO8601" } | null,   // change: dollars (PRD F27)
  "news": [ { "headline": "", "summary": "", "source": "", "url": "", "published_at": "ISO8601" } ],
  "filings": [ { "form": "8-K", "filed_at": "YYYY-MM-DD", "description": "", "url": "" } ],
  "earnings": { "date": "YYYY-MM-DD", "eps_estimate": 0, "time": "bmo|amc|unknown" } | null,
  "dividends": [ { "ex_date": "YYYY-MM-DD", "amount": 0 } ],
  // PRD v0.5 (F9, FR12). All three are optional; older rows without them stay valid.
  "industry": { "sic_code": "3674", "sic_description": "Semiconductors & Related Devices" } | null,   // SEC EDGAR submissions; null for most ETFs/funds
  "fundamentals": {                                      // key figures from the MarketDataProvider; every number nullable
    "pe_ratio": 0, "eps_ttm": 0, "revenue_ttm": 0, "market_cap": 0, "currency": "USD",
    // PRD F27 (2026-10-04). Finnhub /stock/metric field in brackets; null when the plan doesn't give it (never invented).
    "high_52w": 0, "low_52w": 0,             // [52WeekHigh], [52WeekLow]
    "beta": 0,                               // [beta]
    "dividend_yield_pct": 0,                 // [dividendYieldIndicatedAnnual], else [currentDividendYieldTTM]; percent
    "net_margin_pct": 0,                     // [netProfitMarginTTM]; percent
    "revenue_growth_pct": 0,                 // [revenueGrowthTTMYoy]; percent
    "eps_growth_pct": 0,                     // [epsGrowthTTMYoy]; percent
    "debt_to_equity": 0,                     // [totalDebt/totalEquityQuarterly], else [...Annual]; a ratio
    "forward_pe": 0,                         // [forwardPE] when present; usually null on the free plan
    "avg_volume_10d": 0,                     // [10DayAverageTradingVolume] x 1,000,000; shares per day
    "as_of": "YYYY-MM-DD", "source": "finnhub", "url": ""
  } | null,
  // PRD F27, Story 3.11: computed in code from daily candles (research/technicals.py), only while TECHNICALS_ENABLED
  // is true. Finnhub's daily candles are not on the free plan, so this is null by default. Error prefix `technicals:`
  // (never blocks the quiet shortcut). Never shown to the model.
  "technicals": {
    "sma_50": 0, "sma_200": 0,               // simple moving averages of the closes
    "rsi_14": 0,                             // Wilder RSI, 14 days, 0-100
    "last_volume": 0, "volume_vs_10d": 0,    // latest volume / average of the 10 sessions before it
    "as_of": "YYYY-MM-DD", "source": "finnhub"
  } | null,
  "commentary": [                                        // provider-supplied third-party commentary, e.g. analyst rating changes;
                                                         // collected only while COMMENTARY_SECTION_ENABLED is true (else [])
    { "kind": "analyst_rating|commentary", "headline": "", "summary": "", "source": "", "url": "", "published_at": "ISO8601" }
  ],
  "errors": [ "news: timeout" ]                          // partial failures are recorded, not fatal
}
```

Error prefixes for the v0.5 fields are `industry:`, `fundamentals:`, and `commentary:`. Like `quote:`, they never block
the quiet-ticker shortcut. Industries use free SEC SIC codes only, never licensed GICS. "Gamma" and other options
measures are not collected (options are out of the MVP, PRD E7 item 15).

## Ticker digest (`ticker_digests.digest`) {#ticker-digest}

```jsonc
{
  "symbol": "AAPL",
  "headline": "One-line summary of what changed",
  "materiality": 0-5,          // v0.5: = the highest `importance` across all four sections (0 when all are empty).
                               // Degraded digests keep their own rule (#degraded-digests).
  "price_context": "Up 2.1% pre-market after ...",
  "developments": [            // DEPRECATED (v0.5): filled by code from `sections` for older readers
                               // (headline -> title, summary -> what_happened), highest importance first.
                               // Removed once Stories 3.10 and 4.11 have landed. New code reads `sections`.
    { "title": "", "what_happened": "", "why_it_matters": "", "category": "earnings|filing|news|analyst|dividend|macro|other", "source_ids": [0] }
  ],
  "upcoming": [ { "date": "YYYY-MM-DD", "event": "Q3 earnings after close" } ],
  "sources": [ { "id": 0, "title": "", "url": "", "publisher": "" } ],

  // PRD v0.5 (F9, FR42-FR43). Always these four keys, always rendered in this order:
  // company, sector, macro, commentary. An empty list renders as "Nothing new".
  "sections": {
    "company":    [ SectionItem ],   // company-specific news: releases, CEO statements, contracts, deals, M&A, filings
    "sector":     [ SectionItem ],   // industry-wide news for the ticker's SIC industry
    "macro":      [ SectionItem ],   // economy / Fed / government policy; `link_to_company` required
    "commentary": [ SectionItem ]    // third-party commentary and analyst rating changes; `attribution` required.
                                     // Empty while COMMENTARY_SECTION_ENABLED is false (#four-sections).
  },
  "industry": { "sic_code": "3674", "sic_description": "" } | null,   // copied by code from raw data
  "fundamentals": { ... } | null,                                      // copied by code from raw data (#raw-ticker-data); never model-written
  "quote": { ... } | null,                                             // PRD F27: copied by code from raw data
  "technicals": { ... } | null                                         // PRD F27: copied by code from raw data
}

// SectionItem
{
  "headline": "",               // one neutral line
  "summary": "",                // 1-3 sentences, factual; summarized, never republished (NFR7)
  "why_it_matters": "",         // optional; relevance to a long-term holder, never an action or a price call
  "importance": 1-5 | null,     // integer, LLM-assigned (rubric in #four-sections). null only in degraded digests (PRD D21)
  "category": "earnings|filing|news|analyst|dividend|macro|policy|sector|other",
  "link_to_company": "",        // required (non-empty) in `macro`; recommended in `sector`; "" elsewhere
  "attribution": "",            // required (non-empty) in `commentary`: the named source, e.g. "Yahoo Finance"; "" elsewhere
  "published_at": "ISO8601" | null,   // set by code from collected data by source URL, never the model (Story 4.12)
  "event_date": EventDate | null,     // Story 4.13: when the company says it happened or was announced; null if not stated
  "source_ids": [0]             // >= 1; ids in this digest's `sources` (same convention as developments)
}

// EventDate (Story 4.13). The model takes it from the source text or a filing's date, never guesses; code checks it.
{
  "value": "2026-09-24" | "2026-09" | "2026-Q3",   // matches `precision`
  "precision": "day|month|quarter",
  "kind": "announced|occurred|reported|scheduled"  // reported = results or figures for that period
}
// Code (digest_utils.clean_event_date) normalizes the value ("2026-9-4" -> "2026-09-04", "Q3 2026" -> "2026-Q3"; a
// time is dropped; when the value and the precision disagree the coarser one wins) and drops it (null) when it is
// malformed, starts after the run date (except kind "scheduled"), is a scheduled date that has passed, or is more than
// about two years (730 days) from the run date. Limited-coverage filing items get the filing date as "announced", set
// by code.
```

## Market digest (`market_digests.digest`) {#market-digest}

```jsonc
{
  "headline": "",
  "summary": "2-4 sentences",
  "indices": [ { "name": "S&P 500 futures", "change_pct": 0 } ],
  "calendar": [ { "time": "08:30 ET", "event": "CPI (Aug)" } ],
  "themes": [ { "title": "", "detail": "", "source_ids": [0] } ],
  "sources": [ { "id": 0, "title": "", "url": "", "publisher": "" } ],
  // PRD v0.5 (FR16, Story 3.5 AC4). Optional; [] in the fallback digest and in rows written before v0.5.
  "macro_items": [ SharedItem ]    // shared economy / Fed / policy items, category "macro" or "policy"
}

// SharedItem (macro_items here, and items in #sector-digest)
{
  "headline": "", "summary": "",          // neutral, factual, summarized
  "category": "macro|policy|sector",
  "published_at": null,                    // always null: never model-written, nothing collected dates these (Story 4.12)
  "event_date": EventDate | null,          // Story 4.13: from the source text, checked by code (see #ticker-digest)
  "source_ids": [0],                       // >= 1; ids in the same digest's `sources`
  "importance": 1-5 | null                 // sector items: significance to the industry (FR43 rubric); null on macro items
                                           // (code clears it, so it can't anchor the per-company rating)
}
```

Shared items are inputs for the ticker analysts, never shown directly: an analyst attaches one to a holding only
with a stated link, and rates it for that company (#four-sections).

## Sector digest (`sector_digests.digest`) {#sector-digest}

PRD FR16, Story 3.9. One row per `(date, sic_code)` (SEC SIC code, never GICS), written by the shared sector
step inside the analyze job, before the ticker analysts. Service role only. `model` is the answering model, or
`fallback` when the call failed or hit `DEADLINE_SECTOR_ET` (an empty digest that a rerun retries). LLM usage is
recorded with `stage = 'sector'` and counts against the daily budget; past 100% the step is skipped.

```jsonc
{ "sic_code": "3674", "sic_description": "Semiconductors & Related Devices", "items": [ SharedItem ], "sources": [ Source ] }
```

Wake rule (founder decision 2026-10-02): an item rated `importance >= SECTOR_WAKE_MIN_IMPORTANCE` (default 3)
wakes every quiet ticker in that industry. Lower-rated items still reach tickers that are analyzed for another
reason.

## Brief (`briefs.items`) {#brief}

```jsonc
{
  "title": "Your brief for Tue, Sep 16",
  "intro": "1-2 sentences. format_only: general educational context for today's news. goal_aware: may relate it to the user's stated goals",
  "market": { "summary": "", "source_urls": [""] },
  "items": [
    // DEPRECATED (v0.5): kept, derived by code from `holdings`, until Story 4.11 ships the new renderer and archive.
    // format_only: ordered by materiality desc, then symbol; relevance_to_goals is always "".
    // goal_aware: ordered by materiality x position weight; relevance_to_goals may be filled.
    { "symbol": "AAPL", "headline": "", "body": "", "relevance_to_goals": "", "materiality": 0-5, "source_urls": [""],
      "published_at": "ISO8601" | null,    // the top item's publication time, copied by code (Story 4.12)
      "event_date": EventDate | null }     // the top item's event date, copied by code (Story 4.13)
  ],
  "quiet_holdings": ["MSFT", "VTI"],          // no material news today (DEPRECATED v0.5: derived from `holdings`)
  "upcoming": [ { "date": "", "symbol": "", "event": "" } ],
  "learning_note": { "term": "", "explanation": "" } | null,
  "sms_text": "<= 600 chars. Body only: no link, footer, or disclaimer (code appends brief URL + SMS footer)",

  // PRD v0.5 (F8, F9)
  "email_teaser": "2-4 sentences, <= 400 chars. Which holdings have something new, holdings first. No link, no disclaimer (FR19, FR45)",
  "holdings": [
    // Same order rule as `items` (FR18): format_only by materiality desc, then symbol; goal_aware by materiality x weight.
    // Quiet and coverage-unavailable holdings come last.
    {
      "symbol": "AAPL",
      "materiality": 0-5,                    // highest importance among the items shown (commentary counts only while enabled)
      "coverage": "full|quiet|limited|unavailable",   // quiet = FR14 template; limited/unavailable per #degraded-digests
      "fundamentals": { ... } | null,        // copied from the digest; rendered in the stock card's figures band
      "quote": { ... } | null,               // PRD F27: latest price and move, copied from the digest
      "technicals": { ... } | null,          // PRD F27: price-history figures, copied from the digest
      "sections": {
        // Same four keys and order as the digest. Items sorted by importance desc (null last), then published_at desc.
        // Always all four keys. `commentary` is [] while COMMENTARY_SECTION_ENABLED is false; the page then shows
        // "This part of the brief is coming soon." (#four-sections; founder decision 2026-10-01, replaces PRD D20).
        "company":    [ BriefSectionItem ],
        "sector":     [ BriefSectionItem ],
        "macro":      [ BriefSectionItem ],
        "commentary": [ BriefSectionItem ]
      }
    }
  ],
  // Story 11.1 (#themes): at most 2 connect-the-dots lines, built by code. Only for readers the THEMES_* switches
  // allow, and only when there is a candidate. The key is left out entirely when there are none, so every other brief
  // is stored byte for byte as before.
  "themes": [ BriefTheme ]
}

// BriefSectionItem: a SectionItem as the composer wrote it for this user. The composer may shorten or
// re-word headline/summary for length and tone, but copies importance, category, link_to_company,
// attribution, and sources unchanged from the digest, and never moves an item between sections.
// Re-wordings name an item by position, `ref` = "SYMBOL.section.n". At review, holdings are rebuilt from the
// current digests, so a reviewer rewrite (and the brief's earlier wording) is applied only when the item at that
// position still has the same category, importance, and source_urls as in the brief under review; otherwise it is
// skipped and the item keeps its digest wording (QA L3). The re-review then checks the whole brief.
{ "headline": "", "summary": "", "importance": 1-5 | null, "category": "", "link_to_company": "", "attribution": "", "source_urls": [""],
  "published_at": "ISO8601" | null,   // Story 4.12: copied from the digest's SectionItem by code. Never model-written:
                                      // the digest's date is the collected date (news/commentary time or filing date)
                                      // of the first of the item's sources the collectors saw; null otherwise, and
                                      // always null on shared sector/macro items. Null (or absent) shows no date
  "event_date": EventDate | null,     // Story 4.13: copied from the digest's SectionItem by code; the composer and the
                                      // reviewer's rewrites can't change it. Null (or absent in older briefs) falls back
                                      // to published_at
  "filing_change_id": "uuid" | null } // Story 8.2: set by code only on a filing-change item (#filing-changes); the web
                                      // item links /briefs/filings/<id>. Null (or absent) everywhere else
```

Item date line (web, Story 4.13): the event date with as much detail as there is ("Announced Sep 24", "Happened Sep
2026", "Q3 2026 results", "Scheduled Oct 21"); then "Published Oct 2" when the publication date falls outside the
event's day, month, or quarter; then "(older news)" when the event ended more than 7 days before the brief's date
(never for scheduled events). Without an event date, the publication date alone ("Oct 2"); with neither, nothing.
All in neutral grey. No database migration: `briefs.items` and the digest columns are JSON.

## Connect-the-dots themes {#themes}

PRD Story 11.1 (F24, F30). A line at the top of the brief naming a story that mentions several holdings, for example
"Today's story “US widens its review of tariffs on imported chips” mentions AAPL, NVDA and TSM". It says which holdings a story mentions; it never predicts prices, judges the news as good or bad for them,
rates them, or suggests an action. The template names the story first and never says "your holdings" (QA THM-004,
decided 2026-10-09).

```jsonc
// BriefTheme (briefs.items.themes[])
{
  "text": "<= 160 chars, from the template below",
  "symbols": ["AAPL", "NVDA", "TSM"],                 // every holding it touches, alphabetical; the count is len(symbols)
  "refs": ["AAPL.sector.0", "NVDA.sector.0", "TSM.sector.0"],   // the brief items it was built from (SYMBOL.section.n)
  "source_urls": ["https://www.reuters.com/..."]     // the shared source(s) those items cite
}
```

**Candidate rule (code only; `research/agents/themes.py`).** Run per brief on the holdings' items as code copied them
from the digests (before any composer re-wording), held symbols only (never watchlist names), holdings with coverage
`full` or `limited` only:
1. Match citations by story URL (QA THM-001, THM-007): `repeats.normalize_url` (no scheme, `www.` or `m.`, default
   port, fragment, trailing slash or `utm_*` parameters; lower-case host; EDGAR's leading zeros dropped) with AMP copies
   folded in (`amp.` host, an `amp` path part). The rest of the query **counts** (Finnhub's `?id=` names the article).
   A link never matches anything when it is a bare site (no path), a section page (no query and no path part with a
   digit or a hyphen other than a hub name such as `world-markets`, `stock-market`, `market-news`, `latest-news`,
   `stock-market-news` or `market-activity`; e.g. `/markets`, `/world/news`), a page with a `hub`, `topic`, `live`,
   `quote` or `tag` path part (QA THM-010), or an EDGAR company page (`/cgi-bin/browse-edgar`). Article slugs under a
   section (`/tech/apple-earnings`) still count.
2. A **candidate** is a story URL cited by items on **2 or more different holdings**. URLs tying exactly the same items (one
   shared item with several sources) are merged into one candidate. This covers the same shared sector or macro item
   (FR16, which analysts attach with its source URLs) and the same article on different holdings.
3. **Skip** (QA THM-005) market-wide stories, where every item is in Macro & policy or the URL is one of the day's shared
   macro items (market digest `macro_items`), and stories that touch **every** holding of a reader with **4 or more**
   holdings. Both would read as a statement about the whole portfolio.
4. **Rank** by number of holdings touched (desc), then the highest importance among its items (FR43, desc), then the
   URL. Never by weights, position sizes, goals or any questionnaire answer.
5. Take at most **2**, skipping a candidate that reuses an item already in a chosen theme.
6. **Text** = `Today's story “{headline}” mentions {symbols}`, symbols as "AAPL and NVDA" or "AAPL, NVDA and
   TSM"; the first 4 are named, the rest become "and N more". `headline` is the shared sector/macro item's headline (market or sector
   digest) when one cites the URL, otherwise the highest-rated item's digest headline; trimmed so the line is at most
   160 characters. All words come from shared research, so every reader with the same holdings gets the same line.
7. A line that matches the directive pre-check or `policy.THEME_PROHIBITED` (exposure, "your portfolio", "could fall",
   "set to tumble", "worth reviewing", "headwind", "good news for", ratings such as "upgrades ... to Buy" or "Buy
   rating", "price target", "upside", "time to sell", "should buy", "buy the dip", "brace for", ...) is dropped and the next candidate is tried. No candidate, no
   theme: nothing is invented and no filler is written.

**No model call.** Themes add no AI call and no prompt or output tokens: the composer and rewriter prompts are
unchanged, and the composer never sees or writes themes. Added cost is about zero (two small database reads per brief).

**Review (FR20, Story 11.1 AC3-AC4).** Deterministic, before the LLM, on the themes the brief carries: each is one of
the themes code computes for the current digests (text, symbols, refs, sources), every ref is an item in the brief that
cites one of the theme's sources, and the text passes `theme_problems`. A theme code would compute now but the brief
lacks (the switches, `ADMIN_EMAILS` or a digest changed after compose) is **not** a violation (QA THM-003). The LLM
reviewer gets the extra `<theme_rules>` block (only when the brief has themes). A violation touches a theme when its
field is `themes...` or `theme...` (any case), or its excerpt is in a theme's text and its field isn't a holding item
(by path or by ref such as `AAPL.company.1.headline`) (QA THM-002, THM-009). A theme can't be re-worded, so a failing theme is
removed by code: when every violation's field names the themes, the brief is re-reviewed without them and no rewrite call is
made; a violation that only quotes a theme's words removes the theme but still gets the normal rewrite (THM-009); with other
violations the rewrite runs as usual without themes; a theme that fails only on the re-review is removed and the brief
gets one more review (`final-review`, Story 4.14). `review_notes.themes_removed` records it. A theme never holds a brief that is
otherwise clean.

**Where it shows.** Web brief page: "Today's common thread" panel above the intro, neutral style, with links to the
named holdings' cards (`#holding-SYMBOL`) and the sources. Email: the first theme is a paragraph above the teaser with its
source linked after it (the site name; plain text: a "Source: <url>" line; QA THM-006). Not in SMS (Story 11.4 may lead with it) or the week-ahead brief. Theme rate: compose logs
"N of M briefs carry a theme"; `/admin` shows it once that page is built (AC6).

**Switches (F30).** `THEMES_ENABLED` (everyone) and `THEMES_FOUNDER_PREVIEW` (only readers whose email is in
`ADMIN_EMAILS`), both `false` by default. While neither applies to a reader, nothing about their brief, prompts, email
or review changes.

## Learn-as-you-read glossary {#glossary}

PRD Story 11.2 (F24, F30). Architect, 2026-10-09. Finance terms in the web brief open a plain-English explanation at the
reader's questionnaire experience level. Explanations are **curated, versioned content**: written once, reviewed, the
same for every reader at a given level, never generated per reader. No model runs when someone reads one, so a view
costs nothing (NFR18).

**Store: `services/chat/chat/kb/glossary.md`** (next to the chat knowledge base, FR35; not ingested into `kb_chunks`).
Front matter `glossary_version` (YYYY-MM-DD, bumped on every wording change) and `founder_approved` (`pending|yes`, set
by the founder for that version; any wording change resets it to `pending`). One `## Term` heading per entry, then
`- key: value` lines:

| Key | Rule |
|---|---|
| `id` | lower_snake_case, unique; the web app's key |
| `aliases` | comma-separated phrases marked in the brief; unique across entries (case-insensitive) |
| `figures` | optional stock-card figure ids it explains (`apps/web/src/lib/figures.ts`); every figure has exactly one covering entry |
| `kb` | optional knowledge-base note in `corpus/` (file name without `.md`); must exist |
| `source` | one or more `https` URLs on investor.gov, finra.org, sec.gov, federalreserve.gov or bls.gov |
| `ask` | optional "Ask in chat" question for headings that don't read well in the default "What does <term> mean?" (a plain first word in lower case) |
| `beginner`, `intermediate`, `advanced` | the explanations, each at most 60 words |

**Wording (AC2).** An entry defines a term in general: never whether a value is good or bad, never a company's own number,
never an action, never "your". Checked in CI on every entry: `chat.kb.glossary.PROHIBITED` (the stock card's
`FORBIDDEN_FIGURE_WORDS`, "good/bad sign", "investors should", "your", ...) and the chat guard
(`policy.find_directive_language`) in `services/chat/tests/test_glossary.py`; the research reviewer's deterministic
lists (`DIRECTIVE_PATTERNS`, `SIGNAL_WORDS`, `THEME_PROHIBITED`, `JUDGMENT_WORDS`) on the generated JSON in
`services/research/tests/test_glossary_policy.py`; `FORBIDDEN_FIGURE_WORDS` again in `apps/web/src/lib/glossary.test.ts`.

**Web copy: `apps/web/src/lib/glossary-data.json`**, generated by `python -m chat.kb.glossary --write` (run from
`services/chat`) and committed; a chat test fails when it differs from the markdown. Shape:
`{ glossary_version, founder_approved, terms: [{ id, term, aliases[], figures[], kb, sources[], ask, text: { beginner,
intermediate, advanced } }] }`. *(QA M2 follow-up: CI runs the chat and research glossary tests only when their own
folders change; add `apps/web/src/lib/glossary-data.json` to both path filters in `ci.yml`.)* Only server components import it (`lib/glossary-data.ts`); each marked term sends just its
own entry to the browser.

**Marking (AC3), by code** (`lib/glossary.ts markTerms`, `lib/glossary-data.ts markCardTerms`): on each stock card, in
reading order, the item summaries and the macro "Link to the company:" lines (headlines, attributions, dates, sources and
figures are never marked; commentary only while its section is on). The first use of each term per card, at most 8 per
card. Whole words: no letter, digit or hyphen on either side ("GAAP" is not found in "non-GAAP", "10-K" not in "110-K"),
longest alias first, a trailing "s"/"es" allowed. Case-aware: an alias with a capital letter matches only as written
(`EPS`, `Fed`, `10-K`); an all-lowercase alias also matches with a capital first letter but never in ALL CAPS, so tickers
such as BETA are left alone. Brief text is plain text (no links inside it), so a marked term never hides a link.
*(QA M4, L1)* A match is left plain when it is inside the card's own company name (`securities.name`, also without
"Inc.", "Corp." and similar; the brief page reads the names only while the feature is on), when a lowercase alias is
written with a capital and followed by another capitalized word ("Beta Technologies", "Guidance Software"), or by context
rules for aliases with other common senses (`CONTEXT_SKIPS` in `lib/glossary.ts`): software betas ("open beta", "beta
version"), a regulator's guidance ("FDA guidance", "the IRS's draft guidance"), "yield" as a verb ("could yield savings"),
"Fed up", "sales" of shares or by retailers ("insider sales", "retail sales", "sales tax"), non-trading "volume" ("unit
volume"), and "customer acquisition". The aliases "market value", "repurchase", "payrolls" and "diversified" were dropped.

**Level.** `profiles.questionnaire.experience` (`beginner|intermediate|advanced`); missing or unknown uses `beginner`.
The popover's "Simpler" / "More detail" switch the shown level for that popover only. The stock card's figure
explanations use the same entries at the reader's level (AC6), followed by how the card computes the figure where that
matters (`FIGURE_NOTES`, QA M3: revenue is estimated from market value and price-to-sales, so approximate; the 10-day
average volume; the volume ratio, for example 1.35x); with the feature off they keep the F27 lines (`FIGURE_GLOSSARY`).

**Reader setting (AC4).** The existing questionnaire answer `chat_glossary` ("Define financial terms when they come up",
default `true`) is the switch: `false` turns the marks off for that reader. No new column. The same answer also
decides whether the composer adds a learning note and whether chat defines terms (PM question in Story 11.2).

**"Ask in chat".** `/chat?q=<the entry's ask>`, for example "What does beta mean?": the chat page types the question into the box (first value only,
control characters removed, at most 200 characters) and never sends it by itself.

**Switches (F30).** Web app only (server env, set in Vercel; no research or chat part):

| Variable | Default | Effect |
|---|---|---|
| `GLOSSARY_ENABLED` | `false` | Term explanations for every reader, **only while the glossary says `founder_approved: yes`** (QA M1; enforced in `glossaryVisibleTo`): with a pending version it shows nothing. Turn on only after go-live (Story 6.7). |
| `GLOSSARY_FOUNDER_PREVIEW` | `false` | Only for readers whose email is in `ADMIN_EMAILS`, approved or pending, so the founder can review the text. |

With both off (or the reader's `chat_glossary` false), `BriefView` gets `glossary = null` and renders exactly as before:
no marks, the F27 figure lines, no extra JavaScript on the page.

**Email and SMS** are unchanged (the email teaser has no glossary; AC5).

## Four-section research and importance ratings {#four-sections}

PRD F9, FR42–FR44 (2026-09-30).

- **Fixed order, everywhere** (digest, brief, web page, chat tool output): `company` → `sector` → `macro` →
  `commentary`. Display names: "Company", "Sector & industry", "Macro & policy", "Market commentary".
- **Empty section:** an empty list renders as **"Nothing new"**. A quiet digest (FR14) has four empty lists.
  A coverage-unavailable digest renders the existing "coverage unavailable" line, not four "Nothing new"
  sections (a failure must never look like a quiet day).
- **Importance rubric** (`importance`, integer 1–5, assigned by the LLM). It measures how significant the
  news is **to the company**. It is never a likely price direction, a price impact, or a call to act.
  - 5 = major: merger or acquisition, CEO change, earnings report, major lawsuit or regulatory action.
  - 4 = significant: large contract, guidance change, major product launch.
  - 3 = notable: new product, mid-size deal.
  - 2 = minor.
  - 1 = routine mention or filing.
  
  Display: the text "Importance n/5" in one neutral style for every value (no green/red, arrows, or icons).
  Degraded (code-built) items have `importance: null` and display "Unable to determine accurate importance rating" (PRD D21; wording set by the founder 2026-10-01).
- **Macro & policy:** each item has a non-empty `link_to_company` stating why it relates to this company.
  It may say what happened and why it is related; it never predicts the effect on the stock.
- **Market commentary:** each item has a non-empty `attribution` (the named source) and ≥ 1 source. It is a
  summary with a link, never republished, never endorsed or restated as our view. Social-media posts are
  not collected in the MVP (PRD E7 item 22).
- **Commentary switch** (founder decision 2026-10-01; replaces PRD D20 and the earlier admin-only gate):
  `COMMENTARY_SECTION_ENABLED` (server env, default `false`; see [Beta access](#beta-access)). While false,
  for **every** reader, admins included: commentary is not collected (no provider call) and not researched
  (no LLM tokens), it never wakes a quiet ticker, digests and briefs carry `commentary: []`, and the web page
  shows the section with the text **"This part of the brief is coming soon."** instead of items or "Nothing new". The reviewer fails any
  brief that carries commentary items while the flag is false (deterministic), and the chat tool
  `get_ticker_digest` returns an empty commentary list. Turning it on needs the signed counsel item (PRD
  Story 6.4 AC5) and a change-log entry here. The founder may replace this category later.
- **Shared items:** macro and policy items (macro stage) and sector items (collected once per SIC industry per
  day) are shared inputs. They appear in a ticker's digest only when the analyst attaches them with a stated
  link, rated for that ticker.
- **Key figures** (`fundamentals`, and since PRD F27 `quote` and `technicals`) are copied by code from raw data;
  the model never writes numbers into them, and never sees `technicals`. They have no importance rating. The web
  stock card shows them with a one-line plain-English explanation each (`apps/web/src/lib/glossary.ts`). They are
  plain facts: brief text never adds trading-signal words ("overbought", "oversold", "golden cross", "bullish",
  "bearish", "buy zone", "support level", …); the reviewer's deterministic check fails them (rule `signal_language`).
- **Holding materiality:** `materiality` = the highest `importance` in the sections the reader can see; 0
  when there are none.

## Brief email (no-reply teaser) {#brief-email}

PRD F8, FR45 (2026-09-30). Every brief email (daily, week-ahead, and the delay notice):
- is sent **from `EMAIL_FROM`, an unmonitored sender address** on the verified sending domain (PRD F28: `investingbrief.ai <brief@investingbrief.ai>`),
  with **no `Reply-To` header**;
- carries both unsubscribe headers (see [Cross-service conventions](#cross-service-conventions)) and the
  normal footer (`DISCLAIMER_LONG`, postal address, unsubscribe link), plus the line
  "This mailbox isn't monitored. To stop these emails, use the unsubscribe link.";
- daily brief body: title → `email_teaser` → holdings with something new (symbol + that holding's top
  headline, at most 5, derived by code from `holdings`) → "Read your full brief online" (to the brief URL) → "Ask a
  question in chat" (to `${APP_BASE_URL}/chat`) → footer (which also says "Your briefs live on the website"). The
  full four-section brief is only on the web brief page; the website is the product and the email is an optional
  notification (PRD F26, 2026-10-04).
- **Founder decisions 2026-10-02:** (1) the links go **straight to the site** until click tracking (Story 4.6)
  exists: they become signed `/r/` links (`k = "brief"` / `"chat"`, #engagement) only when
  `LINK_TRACKING_ENABLED=true` **and** `LINK_SIGNING_SECRET` is set (default `false`; the secret alone changes
  nothing). (2) **No "Report an issue" link** in brief emails until its page exists (Story 4.6); add it back
  then.

There is no inbound email processing. Nothing reads mail sent to the no-reply address.

## Advice policy (reviewer + chat)

Allowed: explaining what happened, why it may matter, risks and trade-offs, concepts, questions an
investor might research. **`goal_aware` mode only:** how an event relates to the user's *stated* goals.
In `format_only` (the default), relating news to the user's goals, horizon, risk answers, or position
weights is a policy violation, and the reviewer checks for it.

Not allowed: telling the user to buy/sell/hold/trim/add any security; timing calls; price targets;
specific allocation percentages or dollar amounts; predictions stated as fact; tax or legal
determinations; guarantees. Directive questions get an educational reframe plus a suggestion to
consult a licensed professional.

## Cross-service conventions

- **Brief URL:** `${APP_BASE_URL}/briefs/${YYYY-MM-DD}` (auth required).
- **Unsubscribe token** (email footer link `${APP_BASE_URL}/unsubscribe?token=...`):
  `token = base64url(user_id) + "." + hex(HMAC_SHA256(UNSUBSCRIBE_SIGNING_SECRET, user_id))`.
  - `GET /unsubscribe?token=` changes **nothing**. It only shows a confirmation page with a button. Link
    scanners at corporate mail servers pre-fetch GET links, so a GET that unsubscribes silently opts
    people out.
  - `POST /api/unsubscribe` does the unsubscribe. It takes the token as a form field or query parameter,
    compares the signature in constant time, sets `profiles.email_unsubscribed = true`, and inserts an
    `email_unsubscribe` consent row. It must also accept the RFC 8058 one-click body
    `List-Unsubscribe=One-Click`.
  - Every brief email sends both headers:
    `List-Unsubscribe: <${APP_BASE_URL}/api/unsubscribe?token=...>` and
    `List-Unsubscribe-Post: List-Unsubscribe=One-Click`.
- **Web chat:** browser → Next.js route `POST /api/chat` (verifies the Supabase session server-side) →
  chat service `POST ${CHAT_SERVICE_URL}/chat` with headers `X-Service-Secret: ${CHAT_SERVICE_SHARED_SECRET}`
  and body `{ "user_id": "...", "message": "..." }` → `{ "reply": "...", "disclaimer": "..." }`.
- **SMS opt-out / opt-in / help:** handled by the chat service before any LLM call. Since April 2025, FCC
  rules let people revoke consent by any reasonable means.
  - **Normalization (SMS-002)** before any matching: Unicode NFKC; curly apostrophes (`‘ ’`) become `'`;
    emoji, symbols, and double quotes (straight or curly) are dropped; whitespace is collapsed; surrounding
    `. ! ? , ; : ' -` are stripped; matching is case-insensitive. "Opt out", "opt-out", and "optout" all
    count as the single word OPTOUT. So `“STOP”`, `STOP 🛑`, and `Stop!!` all read as STOP.
  - **Opt-out keywords:** after normalization, the message is ≤ 60 characters, contains at least one of
    STOP, STOPALL, UNSUBSCRIBE, CANCEL, END, QUIT, REVOKE, OPTOUT, and every other word is filler (PLEASE,
    PLS, PLZ, NOW, ALL, THANKS, THANK, YOU, I, SAID, JUST). Examples: "STOP", "STOP ALL", "please stop",
    "I said stop", "unsubscribe please", "opt-out", "stop now thanks". Any other word ("don't stop",
    "stop loss", "end of day") disqualifies it and the message goes to plain-language matching or chat.
  - **Plain-language opt-out:** also catch short messages (≤ 60 characters after normalization) matching
    "stop texting/txting/messaging/msging/contacting (me)", "stop sending (me) texts/messages/sms/these/
    this/them", "don't/do not/never text/message/contact me", "remove me", "take me off", "no more
    texts/messages", "unsubscribe me", "opt me out", "leave me alone". A negation right before the phrase
    ("please don't remove me", "never stop texting me") cancels the match.
  - Either kind sets `profiles.sms_opted_out = true` (when a profile matches), inserts a `sms_opt_out`
    consent row, and sends one confirmation message.
  - START / UNSTOP / YES (whole message after normalization) clears the opt-out and inserts an
    `sms_opt_in` consent row. A bare YES counts only when the matching profile is currently opted out;
    otherwise it is ordinary conversation. HELP / INFO returns the help text.
  - If the opt-out or opt-in can't be saved after one retry, no confirmation is sent and the webhook
    returns 500 so Twilio retries (SMS-003).
  - Keyword handling runs whether or not `SMS_ENABLED` is true. Conversational SMS replies run only when
    it is true.
  - **Inbound email: SUPERSEDED by PRD F8 (2026-09-30).** Brief emails are no-reply (see
    [Brief email](#brief-email)), so there is no inbound email endpoint, no email chat, and no
    unsubscribe-by-reply. The email opt-out is the unsubscribe link plus the one-click headers above, which
    is the working opt-out mechanism CAN-SPAM requires. `EMAIL_REPLY_TO`, `INBOUND_EMAIL_WEBHOOK_SECRET`,
    and `EMAIL_REPLY_UNKNOWN_SENDERS` are removed. The SMS rules above are unchanged. Previous text, kept
    for history:
    > - **Inbound email (PRD D12 as overridden by O4): unambiguous phrases only.** The SMS keyword and
    > plain-language lists above do **not** apply to email as-is (words like "cancel", "end", "remove me", or
    > "leave me alone" are too ambiguous in a reply to a brief). An email reply unsubscribes only when its
    > stripped body (quoted history and signature removed, trimmed, case-insensitive, trailing punctuation
    > ignored) is ≤ 60 characters, contains no `?`, is not negated ("don't unsubscribe me"), and either:
    > - is exactly one of `STOP`, `UNSUBSCRIBE`, `STOPALL`, `OPT OUT`, `OPTOUT`; or
    > - matches an explicit email opt-out phrase: "unsubscribe me", "please unsubscribe", "stop emailing me",
    > "stop sending (me) (these|this|the) emails", "no more emails", "opt me out", "remove me from
    > (this|the|your) (list|mailing list|emails)", "take me off (this|the|your) (list|mailing list|emails)".
    >
    > It then has the same effect as `POST /api/unsubscribe` (sets `email_unsubscribed`, inserts
    > `email_unsubscribe` with `channel_address` = sender) and gets exactly one confirmation reply:
    > "You're unsubscribed from the Investing Brief daily email. Changed your mind? Turn emails back on:
    > ${APP_BASE_URL}/settings#email". The link needs a login and re-consent (it never resubscribes on GET).
    > Everything else, including "how do I unsubscribe?", goes to chat. Every email chat reply footer carries
    > the signed unsubscribe link, so an unrecognized request still has a one-click way out. The founder or
    > counsel may extend the phrase list; changes go through this file.
  - Consent types: `sms` (web checkbox), `sms_opt_in` (START by text), `sms_opt_out`, `email` (signup),
    `email_resubscribe` (Settings toggle), `email_unsubscribe`, `terms`, `disclaimer`.
  - **`consents.channel_address`** (C14) records which address the consent covers: the E.164 phone
    number for `sms`, `sms_opt_in`, and `sms_opt_out`, and the lower-cased email address for `email`,
    `email_resubscribe`, and `email_unsubscribe`. Every writer (web, chat, research) fills it for these
    types. It is null for `terms` and `disclaimer`. For an SMS STOP it is the `From` number, even when
    no profile matches.
  - **Numbers with no account (SMS-001):** a STOP (or START) from a number that matches no profile is
    still recorded. The chat service (service role) inserts `sms_opt_out` (or `sms_opt_in`) with
    `user_id = null`, `user_hash = null`, and `channel_address` = the `From` number (E.164). No profile is
    updated. The database allows a consent without `user_id` and without `user_hash` only for these two
    types, and only with a `channel_address`:
    `consents_subject_check: user_hash is not null or (user_id is null and type in ('sms_opt_out','sms_opt_in') and channel_address is not null)`.
    (`user_hash` is set by trigger whenever `user_id` is set, and kept when an account is deleted.) The
    chat service's `check_consent_subject` applies the same rule before inserting.
  - **A web `sms` consent always has a user:** the checkbox is only on signed-in pages, so every `sms`
    row has `user_id` (and therefore `user_hash`) plus `channel_address`. Only keyword rows can be
    user-less.
  - **A prior opt-out follows the number, not the account.** The SMS consent state of a number is its most
    recent `sms`, `sms_opt_in`, or `sms_opt_out` row, from any account or none. Use
    `public.sms_number_opted_out(phone)` (service role only). If the latest row is `sms_opt_out`, the
    number is opted out, and **no SMS is sent to it until a newer `sms` consent (web checkbox) or
    `sms_opt_in` (START from that number) exists**.
    - Web: when a user saves a number that `sms_number_opted_out` reports as opted out, SMS consent is
      required again (`smsConsentRequired` returns true). Show: "This number previously opted out of
      texts from Investing Brief. Check the box to agree to texts again."
    - A web consent alone never sends anything: the number must also pass OTP verification
      (`phone_verified`).
    - Writers insert at most one SMS consent row for a number per transaction, so `created_at` ordering
      is unambiguous.
  - **Deliverer skip rules.** SMS is checked in this order, and the first match is the skip reason:
    `SMS_ENABLED` false (`sms: disabled (SMS_ENABLED=false)`), `sms_opted_out` (`sms: opted out`), no
    `phone_e164` or not `phone_verified` (`sms: phone not verified`), then
    `sms_number_opted_out(phone_e164)` true (`sms: number opted out`). The number check runs **only** when
    SMS would otherwise be sent, so it costs no query while SMS is disabled. Email is skipped when
    `email_unsubscribed` or `email_suppressed_at` is set. The same rules apply to delay notices.
- **Dates:** brief date is the user's local calendar date in `profiles.timezone`.
- **Quiet-ticker shortcut (cost control):** the ticker analyst skips the LLM and writes a template digest
  with `materiality: 0` when **all** of these hold: no news items, no filings, no dividend or earnings
  event (`dividends[].ex_date`, `earnings.date`) within the next 7 calendar days, and |change_pct| < 1.0
  (or no quote). *(PRD v0.5, F9)* It also needs no `commentary` items (counted only while
  `COMMENTARY_SECTION_ENABLED` is true) and no shared sector item for the ticker's SIC industry that day rated
  `importance >= SECTOR_WAKE_MIN_IMPORTANCE` (default 3, #sector-digest); shared macro items alone never wake a
  quiet ticker (PRD D19). *(Story 3.12)* While `REPEAT_FILTER_ENABLED` is true, a news, filing or commentary
  item whose URL was already cited in this ticker's digests of the last `REPEAT_LOOKBACK_DAYS` days doesn't
  count (URLs compared after [normalizing](#repeat-filter)). The quiet
  template has four empty `sections` (rendered "Nothing new") and may carry `fundamentals` from raw data. Splits are not collected in the MVP, so they are not part of the rule (C10); adding them
  later means adding `splits[]` to raw ticker data first. Securities with `type = 'mutual_fund'` always
  take the shortcut (PRD D9).
  - **Collector failures are not "quiet" (QUIET-001).** "No news" and "no filings" only count when those
    sources were actually collected. If a ticker meets the rule above but `raw_ticker_data.errors` has an
    entry starting with `news:`, `filings:`, or `collect:` (for example `filings: CIK not found`,
    `news: timeout`, or `collect: deadline`), the analyst skips the LLM and writes a **coverage
    unavailable** [degraded digest](#degraded-digests) instead of the quiet template: model
    `fallback:unavailable:deadline` when the errors include `collect: deadline`, otherwise
    `fallback:unavailable:error`. The brief then lists it as "coverage unavailable today", never as quiet.
  - A failure of only `quote:`, `earnings:`, `dividends:`, `industry:`, `fundamentals:`, or `commentary:` still allows the quiet shortcut (a missing
    quote already counts as "no quote"; those errors stay recorded in `errors`).
  - Mutual funds are exempt: they always get the quiet template, even with collector errors. (ETF and
    fund filings with no CIK are not an error: the collector returns no filings.)
- **Budget degradation:** once today's LLM spend reaches `LLM_DAILY_BUDGET_USD` (see
  [LLM usage](#llm-usage)), low-priority tickers get a [degraded digest](#degraded-digests) instead of an
  analyst call. Macro, compose, and review are never skipped.

## Degraded ticker digests {#degraded-digests}

**Single source of truth** (PRD Story 3.4 AC2, NFR16, D4; architecture §12). When a non-quiet ticker can't
get a normal analyst digest, the analyze stage still writes a valid `ticker_digests` row in the normal
[ticker digest](#ticker-digest) shape. Causes:
- `error`: research or structure call failed, was refused, or was invalid after the one structure retry.
- `budget`: `LLM_DAILY_BUDGET_USD` reached.
- `deadline`: not finished by the analyze deadline.
- A ticker that looks quiet only because news, filings, or the whole symbol failed to collect also gets a
  degraded digest (cause `error`, or `deadline` for `collect: deadline`); see the quiet-ticker rule in
  [Cross-service conventions](#cross-service-conventions).

Which shape is written depends on what was collected:

| Collected raw data | Digest | Fields |
|---|---|---|
| ≥ 1 filing or news item with a URL | **Limited coverage** | *(v0.5)* The same items also go in `sections.company` (headline = title, summary = what_happened) with `importance: null` ("Unable to determine accurate importance rating", PRD D21); the other three sections are empty. `headline` = `"Limited coverage today: "` + the first development title. `developments` built from filings (≤ 3) then news (≤ 5 in total). Each `why_it_matters` is `"An automated summary is unavailable; see the filing for details."` (filings) or `"...; see the source for details."` (news). `sources` = those collected URLs only. `materiality` = 2 if abs(`change_pct`) > 2.0, else 1. `price_context` and `upcoming` from the raw data. |
| No filings or news (for example only a price move or an upcoming event made it non-quiet), or no raw row at all | **Coverage unavailable** | `headline` = `"Coverage unavailable today"`, `materiality` = 0, `developments` = [], all four `sections` empty (rendered as the coverage-unavailable line, not "Nothing new"), `sources` = [], `price_context` and `upcoming` from the raw data (empty if there is no raw row). |

`ticker_digests.model` records the shape and cause: `fallback:limited:<cause>` or
`fallback:unavailable:<cause>`, where cause is `error`, `budget`, or `deadline`. Consumers match on the
`fallback:limited` / `fallback:unavailable` prefix and never parse headlines. Quiet-ticker template
digests are not degraded digests (their `model` is null).

Rendering (composer, archive, email; front-end-spec §11.4):
- Limited coverage: the item may appear, with the line "Limited coverage today: this is a short summary of
  the facts we collected (price change, filings, scheduled events), without our usual explanation."
- Coverage unavailable, or no digest row: listed with quiet holdings as
  `"{SYMBOL} (coverage unavailable today; we'll try again next trading day)"`.

## Filing changes {#filing-changes}

PRD Story 8.2 (F24, F30). Architect, 2026-10-09. One shared, cited summary of what a company changed in a new 10-K or
10-Q, compared with an earlier filing of the same form. Summarize and link only: descriptive, no judgment of whether a
change is good or bad, no prediction, no advice (FR20, NFR1, NFR4).

**Switches (F30: built before go-live, off by default).** Research service env:

| Variable | Default | Effect |
|---|---|---|
| `FILING_CHANGES_ENABLED` | `false` | On for every reader. Turn on only after go-live (Story 6.7), the counsel review (Story 6.4) and the measured cost per filing (AC4, D23). |
| `FILING_CHANGES_FOUNDER_PREVIEW` | `false` | On only for readers whose profile email is in `ADMIN_EMAILS` (comma-separated, any case): only their **held** stocks are covered, and only their briefs get the item. |
| `MODEL_FILING_CHANGES` | `claude-sonnet-5` | The summary call's model (`DEFAULT_MODEL`). |
| `FILING_CHANGES_LOOKBACK_DAYS` | `5` | 1-14. New filings collected in the last this-many calendar days are picked up if a run missed them. A filing that leaves the window without a row is logged as a WARNING and counted as `expired` (QA L2). |

The web app reads `FILING_CHANGES_ENABLED`, `FILING_CHANGES_FOUNDER_PREVIEW` and `ADMIN_EMAILS` too (server-only, set
the same values in Vercel): the page `/briefs/filings/[id]` shows a summary only to readers the switches allow.

With both switches off, nothing runs: no `filings` pipeline_runs row, no EDGAR request, no model call, no brief
change, and the web page has nothing to show. This is the pattern for every E8–E11 feature (`Settings.feature_active`,
`Settings.feature_visible_to`): `<FEATURE>_ENABLED` for everyone, `<FEATURE>_FOUNDER_PREVIEW` for `ADMIN_EMAILS`.

**What is covered.** New `10-K` and `10-Q` filings (amendments `/A` are left out) among the collected
`raw_ticker_data` filings of held symbols (never watchlist-only names); ETFs and mutual funds are skipped. One summary
per filing, shared by every holder: cost is per filing, not per user.

**Which filing it is compared with** (`collect/edgar.py prior_filing`, from the EDGAR submissions list): a 10-K with
the previous 10-K; a 10-Q with the 10-Q whose period ended 330-400 days earlier (the same quarter a year before), or
the previous 10-Q when there is none. No earlier filing: status `no_prior`, nothing shown.

**Section parsing and changed passages, by code** (`collect/filing_sections.py`): both main documents are fetched from
sec.gov with `SEC_USER_AGENT` and the shared ≤ 10 req/s limiter (bodies over 25 MB refused). HTML becomes text lines
(inline XBRL's hidden `ix:header`, scripts and styles dropped). A section starts at an "Item N." heading whose title
names **Risk Factors**, **Legal Proceedings**, or **Management's Discussion and Analysis**, and ends at the next Item or
Part heading; when a heading appears more than once (the table of contents), the one with the most text wins. Only
sections found in both filings are compared. *(QA S4)* A section is also left out (`sections_restructured`) when one
filing points to another document ("no material changes since our 10-K", "incorporated by reference") while the other
lists everything, when it changed size more than 3x (larger side ≥ 3,000 characters), or when more than 70% of its
paragraphs (≥ 8 in all) match nothing. No section left: status `unparsed`, nothing shown. Paragraphs (≥ 8 words) only in the new
filing are `added`, only in the earlier one `removed`, and pairs at least 60% similar are `changed` (compared on their first 600 characters, at
most 1,500 comparisons and 2 seconds per section, so the diff always stops by itself; QA S3). Paragraphs that
differ only in figures or dates are counted (`figures_only_updates`), never sent. Each passage is cut at 1,500
characters and each section at 20,000 characters of passages (`truncated`), so one call stays under about 20k input
tokens. No changed passage: status `no_changes`, no model call.

**The model call** (one per filing, synchronous, tag `filings:<SYMBOL>:<accession>`, `llm_usage.stage = 'filings'`):
structured output `FilingChangeOutput` = `{ overview, importance, changes: [{ section, kind, summary, passage_ids }] }`.
Code checks it: importance an integer 1-5 (FR43 rubric), overview ≤ 300 and each summary ≤ 400 characters, at most 12
changes, every passage id real and in the change's section, and no advice phrase (`policy.DIRECTIVE_PATTERNS`) or
judgment wording (`policy.JUDGMENT_WORDS`: "good/bad news", "red flag", "positive for the stock", "worrying",
hedged predictions such as "could weigh on the shares" or "suggests the stock may fall", "a clear positive", "cause for
concern", "consider reviewing your position", ...). *(QA S1)* A draft that passes code then goes to the **reviewer**
(`MODEL_REVIEWER`, tag `filings:<SYMBOL>:<accession>:review<n>`, a `ReviewResult`), which checks the overview and every
change against the changed passages: no prediction (hedged or not), no good/bad verdict, nothing telling the reader to
act, nothing the passages don't support. Only a passing summary is stored. Any rejection (code or reviewer) gets one
rewrite with the problems listed, then status `failed`. An unreadable verdict stores nothing (tried again next run).

**Store: `filing_changes`** (migration `20261009000000_filing_changes.sql`), one row per `(symbol, accession)`:
`id` uuid, `symbol`, `form` (`10-K|10-Q`), `accession`, `prior_accession`, `filed_at`, `brief_date` (the next trading
day after the run that made it), `status` (`ready|no_changes|no_prior|unparsed|failed`), `summary` jsonb, `model`,
`input_tokens`, `output_tokens` (all calls for the filing, reviews included), `error`, `created_at`. Only `ready`
rows are shown; the other statuses record why a
filing has none, so it isn't tried again. A network failure writes no row, so the next run retries (within the
lookback). RLS: see [#digest-access](#digest-access).

```jsonc
// filing_changes.summary (FilingChangeSummary), status = 'ready'
{
  "symbol": "AAPL", "form": "10-Q",
  "filing": { "form": "10-Q", "accession": "0000320193-26-000110", "filed_at": "2026-09-15", "report_date": "2026-06-27", "url": "https://www.sec.gov/Archives/..." },
  "prior":  { "form": "10-Q", "accession": "0000320193-25-000077", "filed_at": "2025-08-01", "report_date": "2025-06-28", "url": "https://www.sec.gov/Archives/..." },
  "headline": "New 10-Q: 1 risk factor added, 1 removed; Legal Proceedings changed",   // built by code from the counts
  "overview": "1-2 descriptive sentences, <= 300 chars",                              // model
  "importance": 1-5,                                                                   // model, FR43 rubric
  "changes": [ { "section": "risk_factors|legal_proceedings|mdna", "kind": "added|removed|changed",
                 "summary": "<= 400 chars, descriptive",
                 "cites": [ { "filing": "new",   "section_title": "Item 1A. Risk Factors", "url": "<new filing>" },
                            { "filing": "prior", "section_title": "Item 1A. Risk Factors", "url": "<earlier filing>" } ] } ],
  "sections_compared": ["risk_factors", "legal_proceedings", "mdna"],
  "sections_restructured": [],  // found in both filings but left out by the QA S4 sanity checks
  "figures_only_updates": 0,   // paragraphs where only figures or dates changed (not summarized)
  "truncated": false
}
```

**Where it shows (AC5).** On `brief_date`, for readers the switches allow, the composer adds one Company item per
ready summary, built by code (`agents/filing_changes.brief_items`): `headline` = the summary's headline, `summary` =
its overview, `importance`, `category` `"filing"`, `source_urls` = [new filing, earlier filing], `published_at` and
an `announced` `event_date` = the filing date, and `filing_change_id`. It goes first in Company and counts toward the
item limit; a quiet holding with one is no longer quiet. The composer may re-word only the headline and summary; the
reviewer checks it like any other item (pre-check plus the LLM review, with the stored summaries in its evidence as
`filing_changes`, a key left out while there are none; the FR39 adjudicator too once it exists). `filing_change_id` is
left out of the JSON when null (QA L1), so briefs and prompts are unchanged while the feature is off. The web page `/briefs/filings/[id]` shows the full summary
grouped by section with both filings linked on every change, neutral labels ("Added", "Removed", "Reworded"), and the
disclaimer. Email and SMS are unchanged.

**Cost (AC3, AC4, NFR18).** Per filing on Sonnet 5: the summary call (about 5k-15k input and 1k-2k output tokens, up
to about $0.09) plus the review call (about the same input, a short verdict, up to about $0.05). Typical $0.05-$0.10 per
filing, at most about $0.28 when both get a rewrite. A holder of 20 stocks sees about 80 filings a year (about $5-$8 a
year);
`llm_usage` rows with `stage = 'filings'` give the real figure per filing and per month before it is turned on for
everyone. The `filings` step checks the daily budget gate before each filing.


## Pipeline schedule and stage deadlines {#pipeline-schedule}

PRD D7 and NFR15. All times are America/New_York, on NYSE trading days only (weekends and holidays exit 0
with "market closed"; `weekend_recap` is ignored in the MVP, D6). Deadlines are settings in
`services/research/research/config.py` and can be overridden by env (`DEADLINE_*_ET`). *(Story 3.12, 2026-10-08)*
The weekday triggers are `COLLECT_START_ET`, `ANALYZE_START_ET` and `COMPOSE_START_ET` (`infra/deploy.sh` builds
the crons from them; rerun its `scheduler` step after a change). They moved an hour earlier so the half-price
batches get 40+ minutes each; the collection window starts at `COLLECT_START_ET` on the previous trading day.

| Stage | Cloud Scheduler trigger | Cloud Run Job | Hard deadline | What happens at the deadline |
|---|---|---|---|---|
| collect | 03:30 Mon–Fri (`COLLECT_START_ET`) | `research-collect` | 03:45 | Stop. Symbols not collected get a row whose `errors` contains `"collect: deadline"`. |
| macro (alongside the sector step) | 03:45 Mon–Fri (`ANALYZE_START_ET`) | `research-analyze` | soft 04:35 (`DEADLINE_MACRO_ET`) | Always synchronous. One attempt is cut off after `MACRO_ATTEMPT_TIMEOUT_MINUTES` (15) and retried once if at least `MACRO_MIN_RETRY_MINUTES` (6) remain. No new call after 04:35; an in-flight call is cancelled then and the index-quote fallback digest is written (no `macro_items`). The analysts start only after macro and the sector step have both finished. |
| sector step (inside analyze, before the analysts) | 03:45, alongside macro | `research-analyze` | soft 04:35 (`DEADLINE_SECTOR_ET`) | Batch first: research batches are waited for until `BATCH_CUTOFF_SECTOR_ET` (04:25), structuring batches until 04:25; then sync. No new industry call after 04:35; in-flight calls are cancelled and get an empty `fallback` [sector digest](#sector-digest). Analysts then use only what they find. |
| analyze | after the sector step and macro | `research-analyze` | 05:45 | Batch first: research batches are waited for until `BATCH_CUTOFF_ANALYZE_ET` (05:15), structuring batches until 05:35; then sync. No new analyst calls after deadline − 10 min; in-flight calls are cancelled at the deadline. Unfinished tickers get a [degraded digest](#degraded-digests) (cause `deadline`). |
| filings *(Story 8.2; only while a `FILING_CHANGES_*` switch is on)* | after the analysts | `research-analyze` | 05:45 (the analyze deadline) | One new 10-K/10-Q at a time, synchronous. No new filing after deadline − 10 min, a running one is cancelled at the deadline; skipped filings are tried again on the next run (#filing-changes). |
| compose | 05:45 Mon–Fri (`COMPOSE_START_ET`) | `research-compose` (runs compose, then review) | 06:15 | Batch cancelled at deadline − 10 min; the rest run synchronously. Users still without a brief at 06:15 get none today (archive shows unavailable) and the founder is alerted. |
| review | immediately after compose | same job | 06:50 | Batch cancelled at deadline − 10 min; the rest run synchronously. Briefs not reviewed by 06:50 stay `pending`, are never sent, and trigger an alert. |
| deliver | every 15 min, every day | `research-deliver` | none | Sends due briefs. Also runs the watchdog: alerts on missing or late stages and on briefs still undelivered 10 min after their time. |
| summary | 03:30 Tue–Sat | `research-summary` | none | Daily ops email for the previous trading day (NFR22). |

Batch → sync fallback: `run_batch(reqs, deadline)` polls until `deadline − BATCH_FALLBACK_MARGIN_MINUTES`,
then cancels the batch, keeps every result that already succeeded, and completes the rest with the
synchronous Messages API (bounded by `LLM_SYNC_CONCURRENCY`). Anything unfinished at the deadline is
reported as an error for that user.

Hybrid sector and analyst batches (founder decision 2026-10-05): when `RESEARCH_BATCH_ENABLED` is true (default)
and the run has deadlines, those calls go through `BatchingLLM`, which sends calls that arrive together (within
`BATCH_GATHER_SECONDS`, 2) as one batch through `run_batch(..., wait_until=...)`. Research batches are waited for
until `BATCH_CUTOFF_SECTOR_ET` (04:25) or `BATCH_CUTOFF_ANALYZE_ET` (05:15); structuring batches until the stage
deadline − `BATCH_FALLBACK_MARGIN_MINUTES`. Whatever isn't back runs synchronously (`LLM_SYNC_CONCURRENCY`, 8)
until the stage deadline; the cutoffs leave the sync fallback for ~5 users / ~30 stocks enough time. In batch mode
`ANALYST_BATCH_CONCURRENCY` (50) tickers are dispatched at once, and the D5 budget gate sees only spend recorded
before dispatch. `RESEARCH_BATCH_ENABLED=false` makes every call synchronous (sector, analysts, compose, review).
Macro never uses batches. A batch is submitted only with at least `BATCH_MIN_WAIT_MINUTES` (8) to wait for it;
with less, those calls go straight to sync, and a sector or analyze stage that starts later than its research
cutoff − 8 min runs all sync from the start. A cancelled batch is drained for at most `BATCH_CANCEL_DRAIN_SECONDS`
(45) before the sync fallback. Batched web-search items that stop at `pause_turn` are re-run sync (paid twice) and
counted as `paused_reruns` in the `batch_summary` log. Every stage logs `llm mode stage=<stage>: ...` with the
mode and the reason (batch first, cutoff reached, too little time left, disabled, `--no-batch`, manual run).

Brief date: the pipeline's ET date. It equals the user-local date at every allowed delivery time
(07:00–21:00 local in any US timezone), which keeps the "brief date = user-local date" rule true.

Delivery times (D8): email 07:00–21:00 local, SMS 08:00–20:45 local (15-min margin inside the TCPA 8am–9pm window), quarter-hour steps. The web app
validates this server-side, and the deliverer never sends before 07:00 local (08:00 for SMS).

## Pipeline run ledger and ops alerts {#pipeline-runs}

`pipeline_runs`: one row per stage execution (append-only). Stages write `status` = `running` at start
and `succeeded` | `partial` | `failed` | `skipped` at the end, plus `deadline_at` and `deadline_missed`.
`pipeline_stage_latest` (view) is the newest row per (run_date, stage). `counts` shape per stage:

```jsonc
{ "symbols": 0, "collected": 0, "quiet": 0, "analyzed": 0, "degraded": 0, "failed": 0,   // collect/analyze
  "limited": 0, "unavailable": 0,                                                          // analyze: split of degraded
  "users": 0, "composed": 0, "passed": 0, "rewritten": 0, "flagged": 0, "unreviewed": 0, // compose/review
  "sent": 0, "skipped": 0, "delivery_failed": 0,                                          // deliver
  "delay_notices_sent": 0, "delay_notices_failed": 0,                                      // deliver: O1 notices, counted per channel
  "filings": 0, "ready": 0, "no_changes": 0, "no_prior": 0, "unparsed": 0, "errors": 0, "deferred": 0, "expired": 0 }
                                                                                           // filings (Story 8.2; also "symbols", "failed")
```
Stage names: `collect`, `analyze`, `macro`, `filings` (Story 8.2, migration `20261009000000`), `compose`, `review`,
`deliver`, `summary`. While both `FILING_CHANGES_*` switches are off, the `filings` stage writes no row at all.

Keys irrelevant to a stage are omitted. `ops_alerts` dedupes founder alerts: insert
`(kind, dedupe_key)` with `on conflict do nothing` and send the email only if a row was inserted.
Kinds: `job_failed`, `deadline_missed`, `brief_flagged`, `budget_80`, `budget_100`, `bounce_spike`,
`undelivered`, `issue_report`, `other`. Alerts go to `ADMIN_ALERT_EMAIL` through Resend. Job crashes
that can't send email are also caught by the Cloud Monitoring log-based alert.

## LLM usage and daily budget {#llm-usage}

Every Claude call (research stages and chat) writes one `llm_usage` row: `usage_date` (ET date),
`stage` (`analyze|macro|sector|filings|compose|review|rewrite|chat|eval|other`; `sector` for the shared per-industry step, FR16; `filings` for Story 8.2's filing-change summaries, migration `20261009000000`), `model`, `symbol` or `user_id`, `batch`,
token counts (input, output, cache read, cache write), `web_search_requests`, `cost_usd`, `outcome`.

`cost_usd` comes from a price table in code (per model, USD per million tokens), halved for batch
requests, plus web search at a per-1,000-searches rate. `claude-opus-5` list price: input $5, output $25.
Cache reads and writes, and web search, use the rates in the table. Keep the table in one module per
service and update it when prices change (chat's copy in `services/chat/chat/usage.py` is checked against research's by a test).

Billed-but-unread paths are recorded too (Story 3.13): batch items that succeeded in a batch cancelled at its cutoff (written at the end of the run by `settle_batches`), the partial usage of a stream cancelled at a deadline or failed mid-stream, and `--dry-run` calls (written to Postgres). Reconciliation with the Console: docs/runbooks/cost-reconciliation.md.

Budget rule (D4, D5): before each analyst call, `spent = sum(cost_usd) where usage_date = today`.
- `spent ≥ 0.8 × LLM_DAILY_BUDGET_USD`: alert `budget_80` (once per day).
- `spent ≥ LLM_DAILY_BUDGET_USD`: alert `budget_100` (once per day). Tickers not yet analyzed get the
  [degraded digest](#degraded-digests) (cause `budget`). Analysis runs in priority order, so the cap cuts the
  lowest-priority tickers: (a) has filings or news, (b) number of holders, (c) summed position weight.
  Priority affects only analysis depth, never how a user's brief is ordered.
- Concurrency can overshoot the cap by up to `ANALYST_CONCURRENCY` in-flight calls. That is accepted.
- Macro, compose, review, and chat are never blocked by the budget. They are counted toward it.
- Story 8.2: the `filings` step checks the gate before each filing; once `spent ≥ LLM_DAILY_BUDGET_USD` the remaining
  filings wait for the next run (no degraded output; nothing is shown until a summary exists).

## Beta access: invites, admin, and gates {#beta-access}

| Env var | Where | Default | Meaning |
|---|---|---|---|
| `ADMIN_EMAILS` | web, research, chat (server only) | empty | Comma-separated, lower-cased. Only these signed-in emails can open `/admin`. Everyone else gets a 404. Checked server-side on every admin page and action. |
| `ADMIN_ALERT_EMAIL` | research, chat, web | empty | Where alerts, flagged briefs, issue reports, and the daily summary go |
| `BETA_MAX_USERS` | web | `25` | Max accounts (count of `profiles`). Invite creation and signup both refuse past it. Since 2026-10-05 the database enforces it too: the `require_invite` trigger refuses a signup (`beta is full`) once profiles reach `public.beta_settings.max_users` (one row, default 25, service role only). SQL can't read env vars, so keep the two equal (`update public.beta_settings set max_users = …`). |
| `DATA_LICENSE_CONFIRMED` | web | `false` | While false, every invite must be email-bound to an address in `ADMIN_EMAILS` (D3). Email-less token invites are allowed only once it is true. Enforced in app code, because SQL can't see env vars. |
| `LLM_DAILY_BUDGET_USD` | research (chat reads it for the admin view) | `10` | See [LLM usage](#llm-usage) |
| `PIPELINE_ENABLED` | research | `true` | Kill switch. When false, every stage (including deliver) logs, writes a `skipped` run row, and exits 0. |
| `COMMENTARY_SECTION_ENABLED` | research, chat, web (server only) | `false` | PRD FR44. While false, Market commentary is neither collected nor researched, and every reader (admins included) sees "This part of the brief is coming soon." (founder decision 2026-10-01). Set true only after the signed counsel item (PRD Story 6.4 AC5) and a change-log entry here. See [Four sections](#four-sections). |
| `THEMES_ENABLED` | research | `false` | Story 11.1 ([Themes](#themes)). Connect-the-dots lines for every reader. Turn on only after go-live (Story 6.7). |
| `THEMES_FOUNDER_PREVIEW` | research | `false` | Story 11.1, F30: themes only for readers whose email is in `ADMIN_EMAILS` (research reads that list too). |
| `GLOSSARY_ENABLED` | web (server only) | `false` | Story 11.2 ([Glossary](#glossary)). Term explanations on the brief page for every reader. Only after go-live (Story 6.7) and the founder's approval of the glossary version. |
| `GLOSSARY_FOUNDER_PREVIEW` | web (server only) | `false` | Story 11.2, F30: term explanations only for readers whose email is in `ADMIN_EMAILS`. |
| `TECHNICALS_ENABLED` | research | `false` | PRD F27, Story 3.11. When true, collect fetches ~300 days of daily candles per stock and computes `technicals`. Finnhub's free plan has no daily candles (it answers 403), so keep it false until the data plan includes them. |

**Invites are single-use link tokens** (the UX review amended PRD D2: binding to an exact email breaks
aliases, Hide My Email, and work vs. personal addresses).

- **Token:** 64 lower-case hex characters. The link is `${APP_BASE_URL}/signup?invite=<token>`. Only
  `token_hash = hex(sha256(utf8(token)))` is stored; the raw token is shown once at creation and never
  persisted. In JS: `createHash("sha256").update(token, "utf8").digest("hex")`.
- **`invites` table:**
  - `token_hash` (unique).
  - `email`: optional binding, lower-case. When set, only that address can use the token.
  - `created_by` (admin email), `expires_at` (default 14 days), `accepted_at` / `accepted_user_id`,
    `revoked_at`.
- **Create:**
  - `/admin` server action. It first checks `ADMIN_EMAILS`, `BETA_MAX_USERS` (profiles plus open
    invites), and the `DATA_LICENSE_CONFIRMED` gate (while false, `email` must be in `ADMIN_EMAILS`).
  - Then it calls `supabase.rpc("create_invite", { p_email, p_days, p_created_by })` with the service
    role, which returns the raw token.
  - `create_invite` is executable only by `service_role`.
- **Signup:**
  - The server action hashes the token and checks the invite first, to show a friendly error:
    `not_found | expired | revoked | used | email_mismatch`.
  - It then calls `supabase.auth.signUp({ email, password, options: { data: { invite_token } } })`.
- **Database backstop:** the `before insert` trigger on `auth.users`:
  - reads `raw_user_meta_data->>'invite_token'`;
  - atomically claims an open, unexpired, unrevoked invite with a matching hash (and matching
    `lower(email)` when the invite is email-bound);
  - removes `invite_token` from `raw_user_meta_data`, or rejects the insert (`signup requires a valid
    invite`).
  
  An `after insert` trigger sets `accepted_user_id`. A token can't be used twice, even by concurrent
  signups. If the signup transaction fails, the invite stays open.
- **Tests and local seeds** must create an invite (`select public.create_invite()` as the service role or
  postgres) and pass its token in the signup metadata.
- **Founder bootstrap:** in the Supabase SQL editor run
  `select public.create_invite('founder@example.com', 14, 'bootstrap');` and open
  `${APP_BASE_URL}/signup?invite=<returned token>`. See architecture.md §11.6.

## Brief visibility for users {#brief-visibility}

A brief's content is visible to its user only when it is **viewable**:
`status in ('ready','delivered')` and (`review_status in ('passed','rewritten')`, or
`review_status = 'flagged'` with `release_action = 'release'`). The same rule is used by the deliverer,
the web `isBriefViewable`, and the chat `get_todays_brief` tool.

- **Database enforcement:** the RLS policy `"own viewable briefs read"` on `briefs` returns only the
  user's viewable rows, so flagged, discarded, pending, or failed content can't be read through the API.
  It replaced `"own briefs read"` (migration `20260916030000_qa_fixes.sql`).
- **Day states without content:** `select * from public.brief_day_states(p_from, p_to)` (signed-in users;
  range ≤ 400 days) returns `id, date, status, review_status, release_action, delay_notice_sent_at` for
  **every** brief day of the caller, including held ones. It never returns title, items, html, markdown,
  sms_text, or review notes. The archive and dashboard use it to show "delayed for a quality check",
  "unavailable", or "in review", then load content with a normal `briefs` select, which RLS limits to
  viewable rows.
- Server code using the service role (deliverer, admin, chat tools) is not limited by RLS and must apply
  the viewable rule itself where it shows content to a user.

## Digest access {#digest-access}

QA L1, migration `20261003000000_digest_read_scope.sql`. Who can read the shared research tables through the API
(the Python services use the service role and are not limited by RLS):

| Table | anon | authenticated | Why |
|---|---|---|---|
| `ticker_digests` | none | select only for symbols in the caller's own `holdings` or `watchlist` (policy `"own ticker digests read"`) | A digest shows that someone holds the symbol, and it carries licensed Finnhub `fundamentals`. Kept readable for the caller's own symbols for the planned research-history page (Epic 8). |
| `market_digests` | none | select | One shared row per day with no per-user data; it is the same market overview every brief shows. |
| `sector_digests` | none | none | Service role only (`20261001010000`); inputs for the analysts, never shown directly. |
| `filing_changes` | none | none | Story 8.2, QA S2: service role only (`20261009000000`), because a policy can't see the switches and preview rows must not be listable by other holders. The page `/briefs/filings/[id]` reads one row on the server after checking the switches, `ADMIN_EMAILS`, and that the reader holds or watches the stock. |

No API role can write any of them. Nothing in `apps/web` reads these tables through the user's session; the brief
carries what the user sees, and `filing_changes` is read on the server with the service role (Story 8.2). Covered by `supabase/tests/rls.sql`.

## Flagged brief release {#brief-release}

A brief that fails review twice has `review_status = 'flagged'` and is not sent (D1 as overridden by PRD
O1).

**Drop, don't hold (Story 4.14, founder decision 2026-10-13).** Before any rewrite, a failed review round is
"trimmed" by code, with no model call: each violation whose field points at a part of the brief removes only that
part, and the rest is reviewed again. A holding item (`holdings[N|SYMBOL].sections.<key>[n]...`, a whole section
without `[n]`, or a ref such as `AAPL.company.1.headline`) is removed from its section, and its copy in `items` with
it; `items[N]` removes that featured item and the holding item with the same symbol and headline; `upcoming[N]` and
`learning_note` are removed. A holding left with no items becomes `coverage: "quiet"` (materiality 0, added to
`quiet_holdings`). A theme citing a section that lost an item is removed (refs are positions), as is every theme when
a violation is about a theme line (§themes). A flagged `intro` is replaced by a plain code-built line; a flagged
`market.*` blanks the market summary and its sources (Story 4.15: replaced by the code-built index line first) (the page hides an empty market overview; the email never
shows it). Whenever anything is dropped, or the teaser or SMS is flagged, `email_teaser` and `sms_text` are rebuilt by
code from the trimmed brief ("News today on IONQ, INFQ, QBTS and 2 more. Read the full brief for details. Quiet:
DNN."). Only a round with a violation code can't place (for example on `title`) gets the one LLM rewrite, and its
teaser and SMS are then rebuilt by code too. A re-review that still fails gets one more trim (never a second rewrite)
and a `final-review`; a brief is flagged only when that fails, or nothing more can be trimmed. At most 3 review
rounds and 1 rewrite per brief. A brief published after a trim is `review_status = 'rewritten'` with
`review_notes.trimmed = true`, `review_notes.dropped` (`[{field, rule, symbol, headline}]`) and
`review_notes.rebuilt` (the fields code rewrote); a flagged brief raises one `brief_flagged` alert.

**Fix part by part, then send (Story 4.15, founder request 2026-10-21).** Story 4.14 still applies, with these changes.
Nothing is ever sent that has not passed a full review round; what changed is how many problems each round can clear.
- *Code fixes before the review is spent.* Before each round, every pre-check finding code can place is fixed by the
  trim above, and the review sees the fixed brief. The pre-check now also finds: a market summary with no source that
  is not the code-built index line; in `format_only`, "your holdings", "your portfolio", "you own" and the like in
  `intro`, `market.summary`, `email_teaser` or `sms_text` (also "your watchlist", "stocks you follow"); and an estimate
  ("consensus", "estimate", "forecast", "analysts expect", "guidance of", "EPS expected") in an `upcoming[N].event`.
  Event names such as "Investor and Analyst Day" or "Guidance update" are not estimates.
- *Root causes fixed at compose.* A `market.summary` that cites none of the market digest's sources is replaced by a
  code-built line from `market_digests.indices`, credited to the quote feed ("Latest session moves for major index
  funds (quote data: Finnhub): S&P 500 (SPY) -1.11%, ..."; the credit follows `MARKET_DATA_PROVIDER`); the reviewer is
  told that such figures need no URL. An index whose move is unknown (no change and no previous close) or whose quote
  is more than 4 days old is left out of the line. In
  `format_only`, an intro about the reader's own holdings is replaced by the code intro ("Today's brief has news on
  AAPL, NVDA and TSM."). An upcoming event is cut before its first estimate clause by code (the event and date stay;
  commas inside numbers such as "$1,250" are not clause breaks). Code
  templates never say "your holdings" ("No new company news in today's brief.").
- *Safer wording for flagged items.* While the brief's one rewrite is unused (`REVIEW_ITEM_REWRITE_ENABLED`, default
  true), flagged holding items go to the rewrite (MODEL_COMPOSER, the cheap model) after code has fixed everything
  else; only the flagged items' `item_rewrites` are taken (same guardrails as compose: sources, section and importance
  never change), and a flagged item it doesn't re-word is dropped. A failed rewrite drops the items instead of holding
  the brief. Later rounds drop. The full rewrite (a violation code can't place) may now be spent in any round; it
  only re-words the brief it was given (intro, market, learning note, item wording by that brief's refs): holdings,
  items, upcoming events and quiet list stay as they were, so a part dropped earlier never comes back, and a part
  code already rebuilt stays code-built.
- *A flagged market summary* becomes the code-built index line (or is blanked when it already is that line).
- *Rounds.* At most `REVIEW_MAX_ROUNDS` (default 4, was 3) review rounds and 1 rewrite per brief; tags `review`,
  `re-review`, then `final-review`; notes `first` ... `fourth`. Only the first round may use the Batches API; the
  rewrite and later rounds run directly, and none starts at or after the review deadline (the brief is left
  `pending`, `review_notes.review_deadline`).
- *Worth sending.* A brief that lost news items is still sent only while it keeps at least `REVIEW_MIN_ITEMS_TO_SEND`
  (default 2, at least 1) items, or one rated `REVIEW_MIN_IMPORTANCE_TO_SEND` (default 4) or higher; a brief that lost none is
  judged as at compose. Otherwise it is held with no further review.
- *Notes.* `review_notes.rewritten_items` (`[{ref, field, rule}]`) lists re-worded items; `review_notes.held` says why a
  brief was held (`out_of_rounds`, `not_fixable`, `rewrite_failed`, `not_worth_sending`). A published brief with
  dropped or re-worded parts logs a warning naming them; a held brief raises one `brief_flagged` alert as before, and
  a brief left `pending` after the review stage raises one too (dedupe key `<date>:<user>:pending`).

**Delay notice (O1).** On the deliverer tick where a flagged brief with `release_action is null` is due
(the user's `delivery_time` has arrived), the deliverer sends a short, content-free notice instead, once
per brief, per channel, applying the normal skip rules (unsubscribed, suppressed, SMS disabled, opted out,
unverified):
- Email subject and first line: "Today's brief is delayed for a quality check". Body: "If it's cleared,
  it will arrive before noon your time. If not, your holdings will be covered in the next brief." When
  the notice goes out at or after 12:00 user-local (release is no longer possible), the body is instead
  "It won't arrive today. Your holdings will be covered in the next brief." No tickers, headlines,
  holdings, or review reasons. Normal email footer (`DISCLAIMER_LONG`, postal address,
  unsubscribe link, List-Unsubscribe headers).
- SMS (when enabled): `to_gsm7("Investing Brief: Today's brief is delayed for a quality check. If cleared, it arrives before noon." + "\n" + SMS_FOOTER)`
  (after noon: "...quality check. It won't arrive today.").
- The notice is **not** a brief delivery: it must not set the brief to `delivered` and must not count in
  the deliverer's "already sent" guard, or a later Release would never send. It is recorded in
  **`delay_notices`**, never in `deliveries` (migration `20260916020000_delay_notice.sql`), and uses the
  Resend idempotency key `brief-<id>-delay-email`.
- **Storage and exactly-once:** one row per attempt: `user_id`, `notice_date` (the brief date),
  `brief_id`, `reason`, `channel` (`email|sms`), `variant` (`before_noon|after_noon`), `status`
  (`queued|sent|failed|delivered|bounced|complained`), `provider_id`, `error`, `sent_at`. A unique index
  on `(user_id, notice_date, channel) where status <> 'failed'` allows at most one live notice per user,
  day, and channel. The deliverer **claims before sending**:
  1. `insert ... status 'queued' on conflict (user_id, notice_date, channel) where status <> 'failed' do nothing returning id`.
     No row back means the notice is already claimed or sent: skip.
  2. Send.
  3. On success: `status = 'sent'`, `provider_id`, `sent_at`, and set `briefs.delay_notice_sent_at` if it
     is null. On a send error: `status = 'failed'` with `error`, which frees the slot for a retry on a later
     tick (at most `delivery_max_attempts` failed rows per user, day, and channel).
  
  A crash between claim and send leaves `queued` and blocks further notices that day (fail closed). The
  watchdog alerts on `queued` rows older than 15 minutes. `briefs.delay_notice_sent_at` is informational
  (admin queue: "user notified at"; archive). `delay_notices` is the source of truth. Service role only.
- **P1 default (founder not yet decided):** `reason = 'flagged'` only. The check constraint
  `delay_notices_reason_check` allows only `'flagged'`, and flagged notices require `brief_id`. To extend
  to unreviewed or never-composed briefs, re-create that constraint with `'unreviewed'` and
  `'not_composed'` (for which `brief_id` may be null) and widen the deliverer's eligibility rule.
- If the founder releases before the user's delivery time, no notice is sent. Discard or noon sends
  nothing further. Briefs that are unreviewed at 06:50 or never composed get no notice (unchanged).

In `/admin`:
- **Release:** allowed only before 12:00 in the user's timezone on the brief date. Sets
  `release_action = 'release'`, `released_at`, `released_by`, `status = 'ready'`. `review_status` stays
  `flagged` for the audit trail.
- **Discard:** sets `release_action = 'discard'`, `released_at`, `released_by`, `status = 'skipped'`.

The deliverer sends a brief when `status = 'ready'` and either `review_status in ('passed','rewritten')`,
or `review_status = 'flagged'` with `release_action = 'release'` and user-local time before 12:00. A
compose rerun for that user and date clears the `release_*` fields. The reviewer sets `ready_at` when it
marks a brief ready.

## Tracked links, archive views, reports, and survey {#engagement}

- **Signed redirect (D16):** every outbound link in a brief email (sources, "read on the web",
  report-issue, survey) is `${APP_BASE_URL}/r/${token}`, where
  `token = base64url(json) + "." + hex(HMAC_SHA256(LINK_SIGNING_SECRET, base64url(json)))` and
  `json = {"v":1,"b":"<brief_id>","k":"source|brief|report_issue|survey|chat","u":"<absolute https URL>"}`.
  (`chat` added in v0.5 for the teaser's "Ask a question in chat" link; Architect to confirm the `link_clicks.kind` check allows it.)
  `GET /r/{token}` needs no session. It verifies the HMAC in constant time, inserts a `link_clicks` row
  (user id taken from the brief), and responds `302` to `u`. A bad signature returns 404 (never an open
  redirect). If the brief no longer exists, it redirects without logging. Tokens don't expire.
- **Archive views:** `/briefs/[date]` inserts `link_clicks` with `kind = 'archive_view'` and `url = null`
  (server-side, at most once per user, brief, and hour).
- **Report an issue (D17):** `${APP_BASE_URL}/briefs/${YYYY-MM-DD}/report` (auth required). Inserts
  `issue_reports` with `kind` in `factual_error|advice_concern|broken_link|formatting|other`, an optional
  message (≤ 4,000 characters), and `brief_id`/`brief_date`. It then alerts `ADMIN_ALERT_EMAIL`.
- **Weekly survey:** `${APP_BASE_URL}/feedback/weekly?rating=1..5` (auth required). The GET shows the
  pre-selected rating and a submit button, and **only the POST writes** (`kind = 'weekly_survey'`,
  `rating`). This is the same link-scanner rule as unsubscribe.
- Users can insert and read their own `issue_reports`. Triage (`status`, `admin_note`, `resolved_at`) is
  admin-only.

## Email events (bounces and complaints) {#email-events}

Resend webhook → chat service `POST /webhooks/email-events`, verified with `RESEND_WEBHOOK_SECRET`
(Svix signature headers, constant-time compare, 5-minute timestamp tolerance). Look up the `deliveries`
row by `provider_id`, or the `delay_notices` row if there is none (the status updates below apply to
whichever row is found; suppression applies either way):
- `email.delivered`: `status = 'delivered'`.
- `email.bounced` (hard bounce): `status = 'bounced'`, set `profiles.email_suppressed_at` and
  `email_suppressed_reason = 'bounce'`.
- `email.complained`: `status = 'complained'`, suppress with reason `complaint`, and also set
  `email_unsubscribed = true` with an `email_unsubscribe` consent row.
- Every bounce and complaint alerts the founder. `bounce_spike` fires when more than 5% of today's sends
  (minimum 3 events) bounce or complain.

The deliverer skips email when `email_unsubscribed` **or** `email_suppressed_at is not null`. Only the
service role can clear a suppression.

## Account deletion and retention {#deletion}

Settings → Delete account (D15) calls `auth.admin.deleteUser` on the server. Foreign keys then:
- **Cascade (hard delete):** profile, holdings, watchlist, briefs, deliveries, conversations, messages,
  link clicks, issue reports, accepted invite.
- **Detach (kept):** `consents` (`user_id` set to null; `user_hash = sha256(user_id)` stays, as proof of
  consent and opt-out) and `llm_usage` (`user_id` set to null; aggregate cost).
- `consents.channel_address` and the consent text (for example, the phone number that texted STOP) are
  kept on purpose as proof. Ask counsel about retention length (PRD D15).

Profiles column guard (C13): when the web app writes through the user's session, the database silently
keeps the old values of `email`, `email_verified`, `email_suppressed_*`, and `phone_verified`. Changing
`phone_e164` resets `phone_verified` to false. `sms_opted_out`, `email_unsubscribed`, `onboarding_done`,
and the preference columns stay user-writable; opt-out and opt-in changes must come with a consent row.
`email` and `email_verified` are synced from Supabase Auth by trigger. Only server code using the service
role (after OTP), or the Python workers, can mark a phone verified.

## Research source domains {#source-domains}

`services/research/research/config.py`:

- `SOURCE_DOMAINS`: reputable news and primary sources (SEC, Fed, BLS, BEA, wire services, financial press). A
  model-cited URL is kept when it was collected or its host is on this list (`clean_sources`, reviewer).
- `SEARCH_DOMAINS`: the web_search tool's `allowed_domains`, which is `SOURCE_DOMAINS` minus
  `CRAWLER_BLOCKED_DOMAINS`. The search list is reputable news and primary sources; a domain that blocks the
  crawler is removed automatically (one retry without it, with a WARNING `web_search dropped crawler-blocked
  domains: ...`) and should be pruned from config by adding it to `CRAWLER_BLOCKED_DOMAINS`. Its URLs stay
  valid citations.

## Environment variables

See `.env.example` at the repo root.

Claude sign-in (research and chat; details in docs/architecture.md#claude-authentication):

| Variable | Kind | Notes |
|---|---|---|
| `ANTHROPIC_API_KEY` | secret, local dev only | When non-empty it wins over Workload Identity. Never set in Cloud Run. |
| `ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_ORGANIZATION_ID`, `ANTHROPIC_SERVICE_ACCOUNT_ID` | plain | Workload Identity. All three or none; a partial set stops the service at startup. |
| `ANTHROPIC_WORKSPACE_ID` | plain, optional | Workload Identity workspace. Alone (without the three above) it is a configuration error. |

Batching (research service; §pipeline-schedule):

| Variable | Default | Notes |
|---|---|---|
| `RESEARCH_BATCH_ENABLED` | `true` | Hybrid: sector and analyst research batch first, sync after the cutoff; compose and review batch with the deadline fallback. `false`: every call synchronous. Macro is always synchronous. |
| `BATCH_CUTOFF_SECTOR_ET`, `BATCH_CUTOFF_ANALYZE_ET` | `04:25`, `05:15` | When research batches stop being waited for (Story 3.12; were `05:05`, `05:20`). |
| `COLLECT_START_ET`, `ANALYZE_START_ET`, `COMPOSE_START_ET` | `03:30`, `03:45`, `05:45` | Weekday Cloud Scheduler triggers, built by `infra/deploy.sh scheduler` (were 04:30, 04:45, 05:45). `COLLECT_START_ET` also starts the collection window. |
| `LLM_SYNC_CONCURRENCY` | `8` | Synchronous calls in flight at once (also the batch fallback). On a low Anthropic rate-limit tier this can hit 429s (the SDK retries); check the limits in the Claude Console and lower it if needed. |
| `BATCH_MIN_WAIT_MINUTES`, `BATCH_CANCEL_DRAIN_SECONDS` | `8`, `45` | No batch with less wait than this; at most this long draining a cancelled batch. |

Gated features (research service; PRD F30): `FILING_CHANGES_ENABLED`, `FILING_CHANGES_FOUNDER_PREVIEW` (both
`false`), `MODEL_FILING_CHANGES`, `FILING_CHANGES_LOOKBACK_DAYS`, `THEMES_ENABLED`, `THEMES_FOUNDER_PREVIEW` (both
`false`), and `ADMIN_EMAILS` for the founder previews; see [#filing-changes](#filing-changes) and [#themes](#themes).
The web app reads `GLOSSARY_ENABLED` and `GLOSSARY_FOUNDER_PREVIEW` (both `false`; [#glossary](#glossary)).

Research cost (research service; Story 3.12, founder request 2026-10-08; every one reversible by env, see
`docs/runbooks/pause-resume-shutdown.md` "Switch back to full quality"):

| Variable | Default | Notes |
|---|---|---|
| `RESEARCH_COST_MODE` | `lean` | `lean`: web search at most 2 uses per stock, 4 for macro, 2 per industry, and the stock analyst's user turn says to rely on the collected news and filings first. `full`: 5, 8, 3 and no extra line (the behaviour before 2026-10-08). The cached system prompts are the same in both. |
| `ANALYST_WEB_SEARCH_MAX_USES`, `MACRO_WEB_SEARCH_MAX_USES`, `SECTOR_WEB_SEARCH_MAX_USES` | unset | When set (1-99), override the mode for that agent. |
| `REPEAT_FILTER_ENABLED` | `true` | [Repeat filter](#repeat-filter). `false`: exactly the behaviour before 2026-10-08. |
| `REPEAT_LOOKBACK_DAYS` | `7` | Calendar days of earlier digests the repeat filter remembers (1-30). |

### Repeat filter {#repeat-filter}

Story 3.12. The memory is the ticker's own `ticker_digests` rows for the `REPEAT_LOOKBACK_DAYS` calendar days
before the run date (no new table; `Storage.get_ticker_digest_history`). While `REPEAT_FILTER_ENABLED` is true:
1. The analyst's research **user** turn lists those items (date, headline, summary, source URLs) as already
   reported, to be reported again only for a genuinely new development (new numbers, a new event, official
   confirmation), saying what is new.
2. After the structure call, `finalize_digest` drops an item when every one of its source URLs was cited in the
   window, or when it restates a past item: at least 2 shared key numbers (first three digits; years, small
   numbers and days of the month excluded) and a headline + summary word overlap (Jaccard on lowercased, lightly
   stemmed words without common words) of at least 0.2. Word overlap alone never drops an item (QA B1: another
   bank's downgrade or a confirmed deal reads like yesterday's story); the prompt is the first line of defence.
   An item with a key number the past item lacks is never a near-duplicate. Each drop is logged
   (`repeat filter SYMBOL: dropped ...`). Materiality and `developments` come from what is left, and sources
   that only dropped items cited are removed (the rest renumbered from 0). A model headline about any dropped
   item (the same headline, a shared key number, or headline word overlap >= 0.5) is replaced by the top
   remaining item's headline. When nothing is left the
   headline is "No new developments since the last brief", plus "; shares up/down N%" when |change_pct| >=
   `QUIET_MOVE_PCT`, and the model's `price_context` is kept.
4. A failure loading the memory is logged and the run continues without it; a stored digest that no longer
   validates is skipped on its own.
3. Quiet-ticker shortcut: collected items whose URLs were all cited already don't wake the ticker.

Startup check (QA S1): `Settings` logs `schedule out of order: ...` (a WARNING, never a crash) unless
`COLLECT_START_ET` < `DEADLINE_COLLECT_ET` <= `ANALYZE_START_ET` < `BATCH_CUTOFF_SECTOR_ET` < `DEADLINE_SECTOR_ET`
< `BATCH_CUTOFF_ANALYZE_ET` < `DEADLINE_ANALYZE_ET`, and `ANALYZE_START_ET` < `DEADLINE_MACRO_ET` <
`BATCH_CUTOFF_ANALYZE_ET` (macro runs alongside the sector step); `infra/deploy.sh` prints the same warning for the
jobs and scheduler steps. Usually a leftover pre-2026-10-08 time in the environment.

URLs are compared without scheme, `www.`, fragment or trailing slash, with a lower-case host and leading zeros
dropped from number-only path parts (EDGAR writes a CIK both as `0001318605` and `1318605`), and without an
`m.` host prefix, default ports (80, 443) or `utm_*` parameters. Other query parameters stay (Finnhub's `?id=`).

Models (research service; `research/config.py`; founder decisions F7 and its 2026-10-04 amendment):

| Variable | Default | Used by |
|---|---|---|
| `MODEL_TICKER_ANALYST`, `MODEL_MACRO` | `claude-sonnet-5` | analyst, sector, macro (web search) |
| `MODEL_COMPOSER` | `claude-haiku-4-5` | composer and the reviewer's rewrite (brief writing) |
| `MODEL_REVIEWER` | `claude-sonnet-5` | reviewer verdict (compliance) |

Haiku 4.5 gets no `thinking` and no `output_config.effort` (it supports neither); `EFFORT_COMPOSER` is ignored for it.
Don't point the web-search agents at Haiku 4.5: it lacks the `web_search_20260209` tool.

## Change log

| Date | Change | By |
|---|---|---|
| 2026-09-16 | Initial contracts | Plan / dev agents |
| 2026-09-16 | C2/C3 goal framing is `goal_aware`-only; C9 disclaimer placement table; C10 splits dropped from the quiet rule and funds always quiet; C4 consent types; C11 schedule, run ledger, LLM usage and budget, beta access, brief release, engagement, email events, deletion | Architect |
| 2026-09-16 | C13 profiles column guard documented; C14 `consents.channel_address` | Architect |
| 2026-09-16 | Invites changed to single-use link tokens with optional email binding (UX override of D2) | Architect |
| 2026-09-16 | PO alignment with adopted overrides: §brief-release adds the content-free delay notice (O1; proposed `briefs.delay_notice_sent_at`, migration pending); inbound-email opt-out narrowed to unambiguous phrases with a "Turn emails back on" link and an unsubscribe link in every email chat reply footer (O4) | PO (Sarah) |
| 2026-09-16 | F2: delay-notice storage is the `delay_notices` table (claim-before-send, unique per user/day/channel, P1 default `reason='flagged'`) plus `briefs.delay_notice_sent_at`; email events also update `delay_notices` | Architect |
| 2026-09-16 | F19: new §degraded-digests is the single definition of limited-coverage vs coverage-unavailable digests (Story 3.4 reconciliation; `ticker_digests.model` = `fallback:{limited,unavailable}:{error,budget,deadline}`); the budget and deadline text link to it. F22: deliver counts add `delay_notices_sent` / `delay_notices_failed`; analyze counts add `limited` / `unavailable`. | Architect |
| 2026-09-16 | QA fixes: new §brief-visibility (RLS limits `briefs` reads to viewable rows; `brief_day_states()` returns day metadata without content). SMS-001: no-account STOP/START consents (`user_id` and `user_hash` null, `channel_address` required), prior opt-outs follow the number (`sms_number_opted_out`), and deliverer skip rules updated. | Architect |
| 2026-09-29 | Aligned with the code in 338159c / 16a6eb3 / 95690ac. SMS-002: keyword normalization (NFKC, curly quotes, emoji dropped, "opt-out"), opt-out word + filler rule ("please stop", "STOP ALL"), extended plain-language list, bare-YES rule, SMS-003 no-confirm-on-failure. C14: `consents_subject_check` quoted; web `sms` consents always have a user. Quiet-ticker rule: news/filings/collect failures give a coverage-unavailable digest (QUIET-001; funds exempt); quiet digests have `model` null. Deliverer SMS skip order and reasons, including `sms: number opted out` (checked only when SMS would otherwise send). | Architect (Winston) |
| 2026-09-30 | PRD v0.5 (founder decisions F8, F9). F8: new §brief-email (no-reply `EMAIL_FROM`, no Reply-To, teaser body, "mailbox isn't monitored" footer line); "Inbound email" superseded (no inbound endpoint, no email chat, no unsubscribe-by-reply; `EMAIL_REPLY_TO`, `INBOUND_EMAIL_WEBHOOK_SECRET`, `EMAIL_REPLY_UNKNOWN_SENDERS` removed); "Chat reply, email" disclaimer row removed; `/r/` kind `chat`. F9: new §four-sections (fixed order, "Nothing new", importance rubric 1–5, macro link rule, commentary attribution and gate); §raw-ticker-data adds `industry` (SEC SIC), `fundamentals`, `commentary`; §ticker-digest adds `sections` of `SectionItem` (`headline`, `summary`, `why_it_matters`, `importance`, `category`, `link_to_company`, `attribution`, `published_at`, `source_ids`), `industry`, `fundamentals`, `materiality` = max importance, `developments` deprecated (code-derived); §brief adds `email_teaser` and `holdings[]` with per-holding `sections` (`source_urls` per item), `items` and `quiet_holdings` deprecated (code-derived); quiet rule and degraded digests updated; `COMMENTARY_SECTION_ENABLED` in §beta-access; proposed usage stage `sector`. For Architect review. | PM (John) / PO (Sarah) |
| 2026-10-01 | Founder confirmed PRD D19 and D21. D21 display text for `importance: null` is now "Unable to determine accurate importance rating" (was "Importance: not rated"). | Dev (James), per founder via team lead |
| 2026-10-01 | Founder decision (replaces PRD D20): Market commentary is switched off for everyone while `COMMENTARY_SECTION_ENABLED` is false: no collection, no LLM research, no quiet-ticker wake-up, `commentary: []` in digests and briefs (all four section keys always present), and the page shows "This part of the brief is coming soon.". No admin exception. §four-sections, §brief, §raw-ticker-data, quiet rule, §beta-access. | Dev (James), per founder via team lead |
| 2026-10-02 | QA fixes for Stories 3.9/3.10: §pipeline-schedule (macro runs first with soft deadline 05:05, sector step inside analyze with soft deadline 05:15, both settings); §market-digest documents `macro_items` and `SharedItem`; new §sector-digest (`sector_digests` table, `importance` on sector items, founder decision 2026-10-02: only items rated >= `SECTOR_WAKE_MIN_IMPORTANCE`, default 3, wake quiet tickers); quiet rule updated. | Dev (James) |
| 2026-10-02 | Founder decisions for brief emails: links go straight to the site unless `LINK_TRACKING_ENABLED=true` and `LINK_SIGNING_SECRET` is set (QA B1); the "Report an issue" link is removed from the email until its page exists (both until Story 4.6). §brief-email. | Dev (James) |
| 2026-10-02 | §Environment variables: Claude sign-in variables (Workload Identity on Cloud Run, API key locally) | Architect (Winston) |
| 2026-10-03 | QA L1: new §digest-access (`ticker_digests` readable only for the caller's own holdings and watchlist; `market_digests` stays readable; `sector_digests` service role only; no API writes). QA L3: §brief rewrite refs are checked against the brief under review. QA NIT: macro `SharedItem.importance` is always null after finalize. | Architect (Winston) / Dev (James) |
| 2026-10-04 | New §source-domains: `SEARCH_DOMAINS` (web search) vs `SOURCE_DOMAINS` (citations), automatic removal of crawler-blocked domains, seven candidate sources | Architect (Winston) |
| 2026-10-04 | §Environment variables: model defaults table (`MODEL_COMPOSER` = `claude-haiku-4-5` for brief writing; research and reviewer stay `claude-sonnet-5`) | Architect (Winston) |
| 2026-10-04 | PRD F27 (Story 3.11): `fundamentals` gains 52-week high/low, beta, dividend yield, net margin, revenue and EPS growth, debt to equity, forward P/E, 10-day average volume (Finnhub field names noted); `quote.change`; new `technicals` (SMA 50/200, RSI 14, volume vs 10-day average) behind `TECHNICALS_ENABLED`; digest and brief holdings carry `quote` and `technicals`; signal words banned in brief text. | Dev (James) |
| 2026-10-05 | §pipeline-schedule: macro runs alongside the sector step with soft deadline 05:15 (was 05:05), attempt timeout and one retry; sector and analyst calls use batches with a research reserve and the sync fallback | Dev (James) |
| 2026-10-05 | Founder decision, hybrid batching: `RESEARCH_BATCH_ENABLED` (default true), research batch cutoffs `BATCH_CUTOFF_SECTOR_ET` 05:05 and `BATCH_CUTOFF_ANALYZE_ET` 05:20, `LLM_SYNC_CONCURRENCY` 8, per-stage `llm mode` logs (§pipeline-schedule, §Environment variables) | Dev (James) |
| 2026-10-05 | Story 4.12: brief `BriefSectionItem` and the deprecated `items[]` gain `published_at` (copied from the digest by code, nullable); the web shows it as a short grey date ("Oct 2", US Eastern) next to the sources on the brief page and the dashboard. | Dev (James) |
| 2026-10-05 | QA for Story 4.12: item dates are never model-written. `finalize_digest` sets each `SectionItem.published_at` to the collected date of the first of its sources that matches raw news, commentary or filings (by URL), else null; shared sector and macro items always have null. | Dev (James) |
| 2026-10-05 | Story 4.13: `SectionItem`, `SharedItem`, `BriefSectionItem`, and the deprecated brief `items[]` gain an optional `event_date` (`EventDate`: `value`, `precision` day/month/quarter, `kind` announced/occurred/reported/scheduled). The analyst, sector, and macro structure calls take it from the source text or a filing's date; code normalizes it and drops malformed, future (except scheduled), or more-than-two-years-away dates; the composer copies it by code. The web shows it before the publication date, with an "(older news)" hint after 7 days. Nullable and additive: older rows stay valid; no migration. | Dev (James) |
| 2026-10-05 | PRD F28: brand investingbrief.ai; §brief-email sender is `investingbrief.ai <brief@investingbrief.ai>` (still no Reply-To, mailbox not monitored). Consent and disclaimer constants still say "Investing Brief" (counsel item). | Dev (James) |
| 2026-10-05 | Security review: §beta-access cap also enforced in the database (`public.beta_settings.max_users`, checked by the `require_invite` trigger, migration 20261005000000). Web: `PASSWORD_RECOVERY_SECRET` (web only, optional; falls back to `UNSUBSCRIBE_SIGNING_SECRET`) signs the password-reset cookie; security headers on every route. | Dev (James) |
| 2026-10-08 | Story 3.12 (founder cost request): §pipeline-schedule moves an hour earlier (collect 03:30, analyze + macro 03:45, macro/sector soft deadline 04:35, research batch cutoffs 04:25 and 05:15; compose, review and delivery unchanged) with `COLLECT_START_ET` / `ANALYZE_START_ET` / `COMPOSE_START_ET`; new §repeat-filter (`REPEAT_FILTER_ENABLED`, `REPEAT_LOOKBACK_DAYS`) and its quiet-rule clause; `RESEARCH_COST_MODE` (lean default) and the per-agent `*_WEB_SEARCH_MAX_USES` overrides. | Dev (James) |
| 2026-10-09 | Story 8.2 (PRD F24, F30): new §filing-changes (switches `FILING_CHANGES_ENABLED` / `FILING_CHANGES_FOUNDER_PREVIEW`, both off by default, founder preview via `ADMIN_EMAILS`; prior-filing rule; code-side section parsing and changed passages; the checked model output; the `filing_changes` table and its `summary` shape; the brief item and web page; cost). §brief `BriefSectionItem.filing_change_id`. §pipeline-schedule `filings` stage (analyze job, after the analysts). §pipeline-runs stage names and `filings` counts. §llm-usage `filings` stage and budget rule. §digest-access `filing_changes` row. Migration `20261009000000_filing_changes.sql`. | Architect (Winston), via Dev (James) |
| 2026-10-09 | Story 8.2 QA (gate CONCERNS S1-S4, L1-L3): every summary passes the reviewer against the changed passages before it is stored, and `JUDGMENT_WORDS` covers hedged predictions and verdicts (S1); `filing_changes` is service role only and the page checks the switches, `ADMIN_EMAILS` and holding/watching on the server (S2); bounded paragraph pairing (S3); restructured sections left out, `sections_restructured` (S4); `filing_change_id` and the empty evidence key left out when unused (L1); `expired` count and WARNING (L2); streamed download with the cap (L3); cost estimate corrected. | Dev (James) |
| 2026-10-09 | Story 11.1 (PRD F24, F30): new §themes (connect-the-dots lines built by code from a fixed template, `Today's story “…” mentions …`; story-URL matching with the query kept and hub, section and company pages excluded; market-wide and whole-portfolio stories skipped; at most 2; theme word check; review removes a failing theme, never rewrites it); §brief `themes` field (left out when empty); switches `THEMES_ENABLED` / `THEMES_FOUNDER_PREVIEW`, both off by default. QA THM-001 to THM-010 applied. | Architect (Winston) / Dev (James) |
| 2026-10-09 | Story 11.2 (PRD F24, F30): new §glossary (curated, versioned `services/chat/chat/kb/glossary.md` with `glossary_version`, 81 terms at three levels; generated web copy `apps/web/src/lib/glossary-data.json`; wording checked in CI by the chat guard and the research reviewer's word lists; code marks the first use of each term per stock card, case-aware whole words; level from `questionnaire.experience`, beginner when missing; `chat_glossary` is the reader's off switch; `/chat?q=` prefill). Web switches `GLOSSARY_ENABLED` / `GLOSSARY_FOUNDER_PREVIEW`, both off by default. No migration, no AI call. | Architect (Winston) / Dev (James) |
| 2026-10-10 | Story 11.2 QA (gate CONCERNS M1-M4, L1-L5): `GLOSSARY_ENABLED` requires `founder_approved: yes` (the founder preview does not); figure notes kept under the level text (`FIGURE_NOTES`); terms inside the card's company name, capitalized names and context rules (`CONTEXT_SKIPS`) are left plain; four ambiguous aliases dropped; entry `ask` for "Ask in chat"; `glossary_version` 2026-10-10. M2 (CI path filters) left as a follow-up. | Dev (James) |
| 2026-10-13 | Story 4.14: §brief-release "Drop, don't hold": a failed review drops (by code) only the parts the reviewer objected to and re-reviews the rest; teaser and SMS rebuilt by code after any drop or rewrite; at most 3 review rounds and 1 rewrite; `review_notes.trimmed` / `dropped` / `rebuilt`; one `brief_flagged` alert per held brief; the theme retry is now `final-review`. | Dev (James) |
| 2026-10-21 | Story 4.15: §brief-release "Fix part by part, then send": pre-check findings fixed by code before each review; code-built, credited market index line when the summary cites no source; impersonal code intro in `format_only`; estimate clauses removed from upcoming events; flagged items re-worded by the one cheap-model rewrite (or dropped); up to `REVIEW_MAX_ROUNDS` (4) rounds; worth-sending threshold (`REVIEW_MIN_ITEMS_TO_SEND` 2 / `REVIEW_MIN_IMPORTANCE_TO_SEND` 4); `review_notes.rewritten_items` and `held`. | Dev (James) |
