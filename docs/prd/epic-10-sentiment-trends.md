# Epic 10: Sentiment & trends (post-MVP)

> Sharded by the PO ("Sarah") on 2026-09-29 from `docs/prd.md` v0.4; re-sharded on 2026-09-30 from v0.5, on 2026-10-02 from v0.6, on 2026-10-03 from v0.7, on 2026-10-04 from v0.7.3, and on 2026-10-05 from v0.7.4. **`docs/prd.md` stays the source of truth:** edit it, then re-shard. The story text and acceptance criteria below are copied verbatim; only the "Sharding notes" block is PO-added context for the Scrum Master.
> Precedence: product-owner and founder decisions (PRD §1.3, §1.3.2 F1–F30) > adopted overrides O1–O6 (PRD §1.3.1, O1 amended by F1, O4 superseded by F8) > `docs/CONTRACTS.md` > PRD > architecture > plan.

## Sharding notes (PO)
- **Post-MVP, counsel review recommended.** Approved by the founder (F6). A tone score can look like a trading signal: describe tone in words, use neutral colors, and send no alerts on tone shifts.
- Overlaps E7 item 21 (broader crawler). Story 10.3 is the licensing gate for any new source (NFR7).
- **Depends on:** E3 (the analyst output gains a tone tag in 10.1; the Architect adds it to CONTRACTS §ticker-digest first).
- **v0.5 (2026-09-30):** tone is tagged per section item (FR42) rather than per development. Importance ratings (FR43) are not tone and must not be combined into any score.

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
