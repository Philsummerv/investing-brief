# Epic 5: Educational chat

> Re-sharded by the PO ("Sarah") on 2026-10-05 from `docs/prd.md` v0.7.4 (first sharded 2026-09-16 from v0.3). **`docs/prd.md` stays the source of truth:** edit it, then re-shard. The story text and acceptance criteria below are copied verbatim; only the "Sharding notes" block is PO-added context for the Scrum Master.
> Precedence: product-owner and founder decisions (PRD §1.3, §1.3.2 F1–F29) > adopted overrides O1–O6 (PRD §1.3.1, O1 amended by F1, O4 superseded by F8) > `docs/CONTRACTS.md` > PRD > architecture > plan.

## Sharding notes (PO)
- **Covers:** FR29–FR36, NFR4, NFR5, NFR6, NFR11.
- **Overrides in force:** **O4** (email-reply opt-out only on unambiguous phrases, with a "Turn emails back on" link), plus D11, D12 as overridden, D13.
- **Depends on:** E1. The tools read briefs and digests (E3/E4 data, or fixtures).
  - Story 5.5 depends on the brief email's reply-to address (4.4) and a Resend inbound route.
  - Story 5.6 is independent. Ship it early, because STOP handling must work regardless of `SMS_ENABLED`.
- **Unknown email senders:** the one generic reply is opt-in behind `EMAIL_REPLY_UNKNOWN_SENDERS` (default false for the founder beta; FR33, Story 5.5 AC3).
- **Suggested order:** 5.1 → 5.2 → 5.3 → 5.6 → 5.4 → 5.5 → 5.7.
- **Keys:** `ANTHROPIC_API_KEY`, `CHAT_SERVICE_SHARED_SECRET`, `INBOUND_EMAIL_WEBHOOK_SECRET`, `RESEND_WEBHOOK_SECRET`; optional `VOYAGE_API_KEY`; GitHub Actions secret `ANTHROPIC_API_KEY_EVAL` for 5.7. Twilio credentials aren't needed until 6.5 (5.6 is tested with signed fixtures).
- **Load for dev:**
  - `docs/architecture.md` §5.3, §8.4, §8.5, and §16 rows 13–16.
  - CONTRACTS: web chat, SMS opt-out, inbound email, advice policy, disclaimer table.
  - `docs/front-end-spec.md` §3.5, §4.6, §11.3, §11.5, and §12 gaps G11, G25, G36.
- **v0.4 (2026-09-29):** FR34 no longer lists SMS keywords; the only source of truth is CONTRACTS (SMS keyword and plain-language rules). Story 5.6 AC2 adds: a STOP from a number with no account is still recorded against the number (CONTRACTS SMS-001), matching the chat QA item "arch §16 row 20". O4 is confirmed by the founder (F3). The NFR4 eval (5.7) sits alongside the new adjudicator eval (NFR26, Story 4.9).
- **v0.5 (2026-09-30), F8:** **Story 5.5 is removed from the MVP** ("Removed by F8 2026-09-30"; the number is kept). Brief emails are no-reply, so there is no email reply-to-chat and no unsubscribe-by-reply (O4 and D12 superseded). Web chat (5.4) is the question channel; SMS replies (5.6) are unchanged. The chat-service dev removes the inbound email endpoint, settings (`EMAIL_REPLY_TO`, `INBOUND_EMAIL_WEBHOOK_SECRET`, `EMAIL_REPLY_UNKNOWN_SENDERS`), and tests: removal tasks in `docs/stories/5.5.story.md` (PRD §7.1 C16). The notes above about 5.5, the reply-to address, the inbound route, `EMAIL_REPLY_UNKNOWN_SENDERS`, and `INBOUND_EMAIL_WEBHOOK_SECRET` are historical. `get_ticker_digest` (5.2) returns the F9 sections; commentary only for allowed users (FR44).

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
