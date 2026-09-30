# QA Summary: Review of the 10 "Review" stories (2026-09-16)

> Quinn (BMAD QA, emulated). Scope: stories 1.1, 3.2, 3.3, 3.5, 4.1, 4.5, 5.2, 5.3, 5.4, and 5.6 at commit `bc2ff34`. The working tree also has uncommitted doc edits by other agents, including CONTRACTS §degraded-digests.
> Method: risk-based `review-story` for each story. Every acceptance criterion was traced to code and tests. The Python suites were run, and short scratch probes (not committed) were used to confirm suspected defects. Application code and migrations were not modified.
> **Constraint:** no Node tooling was run (Smart App Control on the founder's machine). All web evidence comes from reading code; Vitest, ESLint, and Playwright are left to CI (G1).

## Gates

| Story | Title | Gate | Status after review | Gate file |
|---|---|---|---|---|
| 1.1 | Monorepo scaffold & Codespaces | CONCERNS | Review | `docs/qa/gates/1.1-monorepo-scaffold-codespaces.yml` |
| 3.2 | EDGAR + MarketDataProvider collectors | CONCERNS | Review | `docs/qa/gates/3.2-edgar-marketdata-collectors.yml` |
| 3.3 | Quiet-ticker shortcut | CONCERNS | Review | `docs/qa/gates/3.3-quiet-ticker-shortcut.yml` |
| 3.5 | Macro agent | CONCERNS | Review | `docs/qa/gates/3.5-macro-agent.yml` |
| 4.1 | Composer agent | CONCERNS | Review | `docs/qa/gates/4.1-composer-agent.yml` |
| 4.5 | Unsubscribe flow | CONCERNS | Review (web E2E pending CI) | `docs/qa/gates/4.5-unsubscribe-flow.yml` |
| 5.2 | Chat tools | **FAIL** | **InProgress** | `docs/qa/gates/5.2-chat-tools.yml` |
| 5.3 | Knowledge base & ingestion | CONCERNS | Review | `docs/qa/gates/5.3-knowledge-base-ingestion.yml` |
| 5.4 | Web chat UI | CONCERNS | Review (web-only, pending CI) | `docs/qa/gates/5.4-web-chat-ui.yml` |
| 5.6 | SMS inbound & opt-out keywords | CONCERNS | Review | `docs/qa/gates/5.6-sms-inbound-keywords.yml` |

**Result: 0 PASS, 9 CONCERNS, 1 FAIL, 0 WAIVED.** No story is Done. Even the cleanest ones (4.5, 5.4) still need G1 and a web test run.

**Test runs (local venvs, Python 3.13.14; CI targets 3.12):**
- `services/research`: `python -m pytest -q` → `148 passed in 9.51s`. `ruff check .` → `All checks passed!`
- `services/chat`: `python -m pytest -q` → `170 passed, 1 warning in 2.82s`. `ruff check .` → `All checks passed!`

## High and medium findings (deduplicated)

| # | ID | Sev | Story | Finding | Location | Owner |
|---|---|---|---|---|---|---|
| 1 | CHAT-TOOLS-001 | **high** | 5.2 | `get_todays_brief` returns **flagged or unreviewed** brief content to the chat model. There's no `review_status`, `release_action`, or `status` filter. This bypasses the O1 review gate that the web archive enforces (`lib/brief-state.ts isBriefViewable`). | `services/chat/chat/db.py:257-262`, `services/chat/chat/tools.py:114-133` | chat-service |
| 2 | COMP-001 | med | 4.1 | The format_only composer **system prompt** allows "how an event relates to the user's *stated* goals": the shared `ADVICE_POLICY` drops the CONTRACTS "goal_aware only" qualifier. The test guarding it is vacuous, because markdown `*` splits the phrase. | `services/research/research/policy.py:45`, `agents/composer.py:69-70`, `tests/test_composer.py:200` | research-service |
| 3 | SMS-001 | med | 5.6 | A STOP from a number with no profile writes **no consent row**, which CONTRACTS C14 requires. The schema can't store one either: `consents.user_hash` is NOT NULL and derived only from `user_id`. | `services/chat/chat/keywords.py:144-156`, `supabase/migrations/20260916010000_beta_ops.sql:41-54` | architect (migration and contract) → chat-service |
| 4 | SMS-002 | med | 5.6 | Common opt-out phrasings aren't recognized: "please stop", "STOP please", "STOP ALL", "opt-out", "unsubscribe please", curly-quoted or emoji STOP. | `services/chat/chat/keywords.py:27,33-79` | chat-service (+ architect for the CONTRACTS list) |
| 5 | SMS-003 | med | 5.6 | If storage fails during STOP handling, the opt-out is dropped silently: 200 with empty TwiML, no retry, no alert. | `services/chat/chat/app.py:279-287` | chat-service |
| 6 | QUIET-001 | med | 3.3 | When the collectors fail, the ticker looks quiet, and users read "No notable news or filings since the last session" when we simply don't know. | `services/research/research/agents/ticker_analyst.py:79-93,118-127` | research-service (+ architect: quiet rule vs §degraded-digests) |
| 7 | COMP-003 | med | 4.1 | Batches API errors (`create`, `retrieve`, `cancel`, `results`) aren't caught. Compose and review crash with no sync fallback and no failed brief rows (NFR15). | `services/research/research/agents/claude_client.py:300-310,325-354,472-473` | research-service |
| 8 | MACRO-001 | med | 3.5 | Model-written `indices` replace the collected ETF quotes without a check or citation. A probe's invented "+9.9%" was stored. | `services/research/research/agents/macro.py:96-105` | research-service |
| 9 | COMP-002 | med | 4.1 | AC3: the composer never receives `chat_glossary`, so the learning-note and glossary preference isn't honored. | `services/research/research/agents/composer.py:50-52,312-330` | research-service |
| 10 | KB-001 | med | 5.3 | The `chat_focus` 1.25× boost on flat RRF scores lifts any focus-topic chunk in the 15-item pool above the best match. The default focus "general" misranks real queries. | `services/chat/chat/tools.py:196,209-213` | chat-service |
| 11 | KB-002 | med | 5.3 | The Postgres KB retrieval SQL (tsquery rewrite, version subquery, vector casts) has never run. | `services/chat/chat/db.py:374-413` | chat-service (via 3.7) |
| 12 | COLL-001 | med | 3.2 | 429 backoff is about 1.5 s in total with no `Retry-After` and no test. Failed sources then feed QUIET-001. | `services/research/research/collect/http.py:46,70` | research-service |
| 13 | WCHAT-001 | med | 5.4 | No automated tests for `/api/chat` status mapping or the chat UI states. Every AC rests on code reading. | `apps/web/src/app/api/chat/route.ts`, `apps/web/src/app/chat/chat-client.tsx` | web-app |
| 14 | SCAF-001 | med | 1.1 | The Supabase CLI isn't installed in the devcontainer (only `npx`), and the README uses bare `supabase` with no `config.toml`. | `.devcontainer/post-create.sh:22`, `README.md:70-76` | infra (chat-service) |

Low findings are listed in each story's QA Results and gate file.

## Cross-cutting risks

| Risk | Why it matters | Affected | Owner / story |
|---|---|---|---|
| **No CI run observed (G1)** | No web test (Vitest, ESLint, Playwright) has ever executed. The Python suites passed locally on 3.13, not the 3.12 target. | all | infra 1.4 + founder (F1) |
| **Never run against real Postgres** | Both `PostgresStorage` implementations, every migration, the triggers (profile guard, `user_hash`), the KB FTS and vector SQL, and the advisory locks run only through in-memory fakes. SMS-001 is a schema/contract mismatch that only a real DB would have exposed. | 3.2, 3.3, 3.5, 4.1, 5.2, 5.3, 5.6 | 3.7 (research-service + chat-service), 1.2 |
| **No RLS isolation test** | `supabase/tests/rls.sql` doesn't exist. Related: the `"own briefs read"` policy (`init.sql:230`) lets a user read their own **flagged or unreviewed** brief directly through PostgREST, whatever the UI gate says. Same root cause as CHAT-TOOLS-001. | 4.5, 5.2, 5.4 | architect + web-app (1.2) |
| **No live Claude run** | Every model interaction is mocked: structured outputs via `anthropic.transform_schema`, the `fallbacks="default"` beta header, the `web_search_20260209` tool, pause_turn continuation, the Batches lifecycle, and the chat guard retry that puts `role: "system"` inside `messages` (`chat/assistant.py:334`, verified only against a mock transport). | 3.5, 4.1, 5.2, 5.6 | 3.7 dry run (research-service + chat-service), founder keys |
| **No advice-refusal eval (5.7)** | The directive-language regexes, chat policy prompt, composer and reviewer prompts, and reframe behavior have no adversarial evaluation. COMP-001 shows prompt drift can go unnoticed. | 4.1, 5.2, 5.3 | chat-service (5.7) |
| **No cost ledger yet (3.6)** | Nothing records `llm_usage` or enforces the budget cap before live runs. | 3.5, 4.1 | research-service (3.6) |
| **No contract parity fixtures** | `docs/contracts/fixtures/` is missing. QA recomputed both unsubscribe token vectors (web `M2Yx…014d`, research `MDAw…9968`) with Python `hmac`, and both match. Disclaimer constants were diffed: web, research, and chat all equal CONTRACTS. | 4.5, 4.1 | infra 1.4 |
| **Compliance enforced by prompts** | The format_only intro framing, glossary, and learning note depend on the prompt plus a reviewer that's still Draft (4.2). | 4.1 | research-service (4.2) |
| **Content not counsel-reviewed** | The KB corpus, SMS HELP and STOP copy, and unsubscribe consent text haven't been reviewed. | 5.3, 5.6, 4.5 | founder / 6.4 |

## Cross-cutting wording check (NFR1)

Command: a ripgrep over the whole repo, excluding `node_modules`, `.venv`, `.next`, and `package-lock.json`, for `advisor(s)`, `recommend buying|selling`, `guarantee(d|s)`, `outperform`, `beat the market`, `risk-free`, `can't lose`, `double your`, and `N% return|gain`. A second pass covered user-facing surfaces only (`apps/web/src/**/*.tsx`, route handlers, `constants.ts`, email templates, KB corpus, chat SMS copy, READMEs) for `adviser|recommend|picks|signals|alpha|beat|outperform|act now|don't miss|AI-powered|guarantee|performance|projection`.

**User-facing hits, none of them violations:**
- `apps/web/src/lib/constants.ts:5`, `apps/web/src/components/site-chrome.tsx:71`, `apps/web/src/app/legal/terms/page.tsx:22-23`: "not a registered investment adviser" and "do not provide personalized recommendations". These are negations inside disclaimers, as the spec allows.
- `apps/web/src/app/legal/disclaimer/page.tsx:35`: "Past performance does not guarantee future…". Standard risk language.
- `apps/web/src/app/onboarding/questionnaire/page.tsx:25`: "never used to pick what to buy or sell". A negation; OK.
- `services/chat/chat/policy.py:99` ("never … call yourself an 'advisor'") and `:118`. These are system-prompt instructions, not user-facing.
- KB corpus: `diversification.md:11`, `dollar-cost-averaging.md:19` ("doesn't guarantee a profit"), and `index-funds-vs-etfs.md:17` ("This isn't guaranteed") are negations. **Flag for counsel:** `dollar-cost-averaging.md:20` ("studies have found that investing a lump sum all at once has often come out ahead on average") is a historical performance comparison. It's educational and attributed, but belongs in the 6.4 packet (KB-004).

**Non-user-facing hits (tests, regex patterns, docs):** `services/*/tests/*`, the policy regexes, and the PRD, spec, and story text that describe the banned words. None are user-visible.

**No hits for** "recommend buying/selling", "outperform", "beat the market", "risk-free", or "double your" in any user-facing surface.

Also noted as doc drift, not wording: `infra/README.md:142` says SMS runs to 21:00, while CONTRACTS says 20:45 (SCAF-003).

## Recommended fix order

1. **CHAT-TOOLS-001** (chat-service, small): gate `get_todays_brief` on the web viewability rule and add tests. It unblocks 5.2 re-review. The architect should decide in parallel whether the `"own briefs read"` RLS policy also needs `review_status` gating (1.2).
2. **COMP-001** (research-service, small): split `ADVICE_POLICY` per mode, fix the vacuous test, and apply the same change to the 4.2 reviewer prompt.
3. **SMS-003, then SMS-002** (chat-service, small to medium): never drop an opt-out on a storage error, and widen STOP normalization. The architect updates the CONTRACTS phrase list.
4. **SMS-001** (architect, then chat-service): write the migration that allows unmatched-number opt-out consents, then insert them.
5. **QUIET-001 + COLL-001** (research-service, with 3.4): make collector failures produce "coverage unavailable" digests, and make 429 backoff honor `Retry-After`.
6. **COMP-003** (research-service): Batches API errors fall back to sync under the deadline.
7. **MACRO-001** (research-service): code-owned index moves.
8. **COMP-002** (research-service): honor the glossary preference in the composer.
9. **KB-001, KB-003** (chat-service): fix the focus boost and corpus-version selection, with real-corpus retrieval tests.
10. **WCHAT-001, UNSUB-001** (web-app): route-handler and `inspect()` unit tests, then run E2E through workflow_dispatch.
11. **SCAF-001** (infra): install the Supabase CLI and align the README.
12. **Verification gates before any live user:** a G1 green CI run, 3.7 against real Postgres (covers KB-002, SMS-001 schema, and the guard `role: system` check), 3.6 cost ledger, and the 5.7 advice-refusal eval.

After items 1–9 land, QA should re-review 5.2 (FAIL), then 4.1, 5.6, 3.3, 3.5, and 5.3.
