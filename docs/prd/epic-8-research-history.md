# Epic 8: Research history (post-MVP)

> Sharded by the PO ("Sarah") on 2026-09-29 from `docs/prd.md` v0.4; re-sharded on 2026-09-30 from v0.5, on 2026-10-02 from v0.6, on 2026-10-03 from v0.7, on 2026-10-04 from v0.7.3, on 2026-10-05 from v0.7.4, and on 2026-10-09 from v0.7.5. **`docs/prd.md` stays the source of truth:** edit it, then re-shard. The story text and acceptance criteria below are copied verbatim; only the "Sharding notes" block is PO-added context for the Scrum Master.
> Precedence: product-owner and founder decisions (PRD §1.3, §1.3.2 F1–F30) > adopted overrides O1–O6 (PRD §1.3.1, O1 amended by F1, O4 superseded by F8) > `docs/CONTRACTS.md` > PRD > architecture > plan.

## Sharding notes (PO)
- **Post-MVP.** Approved by the founder (F6). *(v0.7.5, F30)* Stories may be built before go-live, each behind a switch that is off by default; on for anyone but the founder only after go-live (Story 6.7) and the counsel items named. Story 8.2 is built first (`docs/stories/8.2.story.md`); 8.1 and 8.3 keep their place after the E11 features.
- **Compliance:** low risk (factual, cited, the same for every holder). Check the data license's display and retention terms for stored headlines (NFR7) and D15 for deleted accounts.
- **Depends on:** stored `ticker_digests` and `briefs` (E3, E4). 8.2 adds a per-filing LLM call that counts against the budget.
- **v0.7 (2026-10-03, F24):** Story 8.2 (what changed in filings) is promoted: it is one of the four differentiators and is built third in the D22 order (11.1 → 11.2 → 8.2 → 11.4), after the current milestone, ahead of 8.1 and 8.3. New AC4 (scope and cost control) and AC5 (where it shows in the brief). E11 Story 11.3 only points here.

### E8: Research history *(post-MVP; approved by the founder; not on for others before go-live)*
**Goal:** users can look back at what happened to each holding over time, see what changed in its filings, and search their past briefs, all built from research we already store.

*(v0.7, F24)* **Story 8.2 is promoted:** "what changed in filings" is one of the four differentiators. It is built third in the D22 order (after Stories 11.1 and 11.2, before 11.4), ahead of Stories 8.1 and 8.3, which keep their place after go-live.

*(v0.7.5, F30)* **Story 8.2 is built first, now, before go-live**, behind switches that are off by default (`FILING_CHANGES_ENABLED` for everyone, `FILING_CHANGES_FOUNDER_PREVIEW` for the founder account only). It goes first because it uses only free SEC EDGAR data and needs no market-data license. It is turned on for anyone but the founder only after go-live (Story 6.7), the counsel review (Story 6.4) and its measured cost (AC4, D23). Stories 8.1 and 8.3 keep their place after the E11 features.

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
6. *(v0.7.5, F30)* **Off by default:** `FILING_CHANGES_ENABLED` (every reader) and `FILING_CHANGES_FOUNDER_PREVIEW` (only readers whose email is in `ADMIN_EMAILS`) both default to false. With both off nothing runs: no EDGAR request, no model call, no brief change. With only the preview on, only the founder's held stocks are covered and only the founder's brief shows the item. `FILING_CHANGES_ENABLED=true` waits for go-live (Story 6.7), the counsel review (Story 6.4) and the measured cost (AC4).

**Story 8.3: Search past briefs**
As a user, I want to search my own past briefs so that I can find something I read weeks ago.
1. Full-text search over the user's own briefs (daily and week-ahead) returns the date, a snippet, and a link to `/briefs/[date]`.
2. Owner-only results (RLS), and a test proves user A can't find user B's briefs.
3. Deleted accounts' briefs are gone from search (D15).
