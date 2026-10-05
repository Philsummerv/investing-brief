# Epic 9: Bull/bear cards (post-MVP)

> Sharded by the PO ("Sarah") on 2026-09-29 from `docs/prd.md` v0.4; re-sharded on 2026-09-30 from v0.5, on 2026-10-02 from v0.6, on 2026-10-03 from v0.7, on 2026-10-04 from v0.7.3, and on 2026-10-05 from v0.7.4. **`docs/prd.md` stays the source of truth:** edit it, then re-shard. The story text and acceptance criteria below are copied verbatim; only the "Sharding notes" block is PO-added context for the Scrum Master.
> Precedence: product-owner and founder decisions (PRD §1.3, §1.3.2 F1–F29) > adopted overrides O1–O6 (PRD §1.3.1, O1 amended by F1, O4 superseded by F8) > `docs/CONTRACTS.md` > PRD > architecture > plan.

## Sharding notes (PO)
- **Post-MVP, counsel required.** Approved by the founder (F6). Highest regulatory risk of E8–E10: arguments about a security's merits come close to advice (brief §12.1).
- Ships behind `BULL_BEAR_ENABLED=false` until a signed launch-checklist item (Story 9.3). Every card goes through the adjudicator (FR39), not only borderline ones.
- **Depends on:** E4 Stories 4.8–4.9 (adjudicator) and Story 6.4 (counsel).
- **v0.5 (2026-09-30):** overlaps the MVP's Market commentary section (FR42 section 4, gated by FR44 until counsel signs off). Counsel reviews both together; cards must not reuse commentary items before both gates are signed.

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
