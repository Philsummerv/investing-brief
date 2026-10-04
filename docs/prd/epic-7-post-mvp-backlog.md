# Epic 7: Post-MVP backlog

> Re-sharded by the PO ("Sarah") on 2026-10-04 from `docs/prd.md` v0.7.1 (first sharded 2026-09-16 from v0.3). **`docs/prd.md` stays the source of truth:** edit it, then re-shard. The story text and acceptance criteria below are copied verbatim; only the "Sharding notes" block is PO-added context for the Scrum Master.
> Precedence: product-owner and founder decisions (PRD §1.3, §1.3.2 F1–F26) > adopted overrides O1–O6 (PRD §1.3.1, O1 amended by F1, O4 superseded by F8) > `docs/CONTRACTS.md` > PRD > architecture > plan.

## Sharding notes (PO)
- Titles only. **Don't create MVP stories from this file.**
- **v0.7 (2026-10-03):** item 2's glossary pop-ups moved to E11 Story 11.2 (F24); item 13 notes that no paid tier is needed for the MVP or beta (F22).
- Items 11–13 need counsel review first, and item 12 is `goal_aware`-only (NFR3).
- Item 4 (real-time alerts) weakens the "general and regular circulation" argument (brief §12.1), so it also needs counsel.
- Weekend *recap* (a look back, D6) and `splits[]` in raw ticker data (CONTRACTS, C10) are also deferred. Add them here when they're prioritized.
- **v0.4 (2026-09-29):** item 1's week-ahead email moved into the MVP (F2; Stories 3.8, 4.10). Items 14–21 were added by the founder (F5). Items 14–18 need counsel first, and 15–18 also need their own data vendor. Items 19–21 need no counsel but have the licensing and cost notes shown. Post-MVP epics E8–E10 have their own files (`epic-8-*`, `epic-9-*`, `epic-10-*`).
- **v0.5 (2026-09-30):** item 22 added (social-media posts by prominent investors, F9). Item 20 narrowed: per-holding sector news is now in the MVP (FR42). Options measures such as "gamma" stay out with item 15.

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
