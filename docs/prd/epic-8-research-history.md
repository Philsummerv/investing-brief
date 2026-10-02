# Epic 8: Research history (post-MVP)

> Sharded by the PO ("Sarah") on 2026-09-29 from `docs/prd.md` v0.4; re-sharded on 2026-09-30 from v0.5 and on 2026-10-02 from v0.6. **`docs/prd.md` stays the source of truth:** edit it, then re-shard. The story text and acceptance criteria below are copied verbatim; only the "Sharding notes" block is PO-added context for the Scrum Master.
> Precedence: product-owner and founder decisions (PRD §1.3, §1.3.2 F1–F20) > adopted overrides O1–O6 (PRD §1.3.1, O1 amended by F1, O4 superseded by F8) > `docs/CONTRACTS.md` > PRD > architecture > plan.

## Sharding notes (PO)
- **Post-MVP.** Approved by the founder (F6). Don't create story files until go-live (Story 6.7) is signed.
- **Compliance:** low risk (factual, cited, the same for every holder). Check the data license's display and retention terms for stored headlines (NFR7) and D15 for deleted accounts.
- **Depends on:** stored `ticker_digests` and `briefs` (E3, E4). 8.2 adds a per-filing LLM call that counts against the budget.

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
