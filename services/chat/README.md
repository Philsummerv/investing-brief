# Investing Brief chat service

FastAPI service behind the reply-to-chat assistant. Users reach it by replying to their brief by SMS or email, or through the web chat, which the Next.js app proxies. The assistant is **educational only**: see `chat/policy.py` and the advice policy in [`docs/CONTRACTS.md`](../../docs/CONTRACTS.md).

| Endpoint | Caller | Auth |
|---|---|---|
| `POST /webhooks/sms` | Twilio "A message comes in" webhook (form-encoded) | `X-Twilio-Signature` (HMAC-SHA1 over the public URL + sorted params) |
| `POST /webhooks/email` | Inbound-email provider (JSON) | `X-Webhook-Secret: $INBOUND_EMAIL_WEBHOOK_SECRET`, or HTTP Basic auth with that secret as the password |
| `POST /chat` | `apps/web` `/api/chat` route | `X-Service-Secret: $CHAT_SERVICE_SHARED_SECRET` |
| `GET /healthz` | Cloud Run / compose | none |

## How a message is handled

1. **Opt-out, opt-in, and help first** (`chat/keywords.py`). None of these call the model, and they run even when `SMS_ENABLED=false`.
   - **Opt-out keywords:** the whole message, case-insensitive, trailing punctuation ignored, is STOP, STOPALL, UNSUBSCRIBE, CANCEL, END, QUIT, REVOKE, OPT OUT, or OPTOUT.
   - **Plain-language opt-outs** (FCC 2025 "any reasonable means"): short messages of 60 characters or fewer such as "stop texting me", "don't text me", "remove me", "take me off", "no more texts", "unsubscribe me", or "leave me alone". Negated phrasings ("please don't remove me") and investing questions ("should I stop buying index funds?") don't count.
   - Either kind sets `profiles.sms_opted_out` and inserts an `sms_opt_out` consent row.
   - START and UNSTOP opt the user back in and insert an `sms_opt_in` row. A bare YES does too, but only when the number is currently opted out; otherwise it's treated as a chat message.
   - HELP and INFO return contact info.
   - **Email** uses its own narrow list (CONTRACTS "Inbound email"), not the SMS one. The stripped reply must be at most 60 characters, contain no `?`, not be negated, and be exactly STOP/UNSUBSCRIBE/STOPALL/OPT OUT/OPTOUT or an explicit phrase such as "unsubscribe me", "stop emailing me", "no more emails", or "take me off your mailing list". A match sets `email_unsubscribed`, inserts `email_unsubscribe` (with `channel_address` set to the sender), and sends one confirmation with the "Turn emails back on" link. Anything else, like "cancel", "remove me", or "stop sending me news about TSLA", goes to chat.
2. **`SMS_ENABLED=false`** (the email-first beta default): any other inbound text gets a short GSM-7 "SMS chat isn't available yet - reply by email or on the web" note, with no model call. Numbers that opted out get nothing.
3. **Sender match.** SMS matches a verified `phone_e164`, and email matches a verified `email`. An unknown number gets a generic reply. Unknown email senders are ignored unless `EMAIL_REPLY_UNKNOWN_SENDERS=true`, and auto-replies and bounces are always ignored.
4. **Daily caps** (PRD D11). The service counts user messages on the user's local day:
   - `CHAT_DAILY_MESSAGE_CAP` (30) applies across all channels.
   - `CHAT_SMS_DAILY_MESSAGE_CAP` (10) applies to SMS only. Over the SMS cap, the reply points the user to email or the web, with no model call.
5. **Personalization mode** (`PERSONALIZATION_MODE`, see `docs/CONTRACTS.md#personalization-mode`):
   - **`format_only` (default):** the system prompt contains only experience level and chat style/glossary/focus. `get_holdings` returns only symbol and account type, in alphabetical order, with no shares or weights. The policy tells the model it doesn't know the user's goals.
   - **`goal_aware`:** also includes goals, target, horizon, risk score, drawdown reaction, accounts, interests, and exclusions, plus position sizes.
6. **Claude loop** (`chat/assistant.py`). The request uses `MODEL_CHAT` (default `claude-sonnet-5` for founder testing) with adaptive thinking, `fallbacks: "default"` on models that support it (Opus 5/5.5, Fable 5/5.1), and four client tools only (no web search):
   - `get_todays_brief`
   - `get_holdings`
   - `get_ticker_digest` (only for symbols the user holds or watches)
   - `search_knowledge_base` (Postgres full-text search, plus pgvector when `VOYAGE_API_KEY` is set, merged by reciprocal rank fusion and boosted for the user's `chat_focus`)

   The loop runs at most `CHAT_MAX_ITERATIONS` (6) calls, and the last one is forced to answer without tools. Context is the last `CHAT_HISTORY_MESSAGES` messages of today's conversation on that channel.
7. **Output guard.** A regex check looks for directive language ("you should sell", "price target", "allocate 20%", "is a buy", and similar). On a hit, the reply is regenerated once with a `role: "system"` policy reminder. If it still fails, the service sends a canned educational reframe.
8. **Code-inserted text** (CONTRACTS disclaimer table):
   - **SMS:** every chat reply is `DISCLAIMER_SMS` + the model's text + the SMS footer, all plain GSM-7 text. The model's text is cut so the whole message is at most 459 septets (3 segments), with extension characters counted as 2. The canned reframe has a short SMS version. Service notices (SMS disabled, unknown number) carry only the footer.
   - **Email:** the first reply of the day starts with `DISCLAIMER_SHORT`. Every reply is threaded (`In-Reply-To`/`References`) and ends with `DISCLAIMER_LONG`. Chat replies also carry the signed `/unsubscribe?token=` confirm-page link, which needs `UNSUBSCRIBE_SIGNING_SECRET`.
   - **Web:** replies are not prefixed. `/chat` returns `disclaimer`, and the UI shows it permanently.
   - **GSM-7:** every outbound SMS, whether a TwiML reply or sent through the REST API, goes through `policy.to_gsm7`. It replaces dashes, curly quotes, ellipses, and non-breaking spaces and drops other non-GSM-7 characters, so one emoji can't double the segment count.
9. **Audit.** User and assistant messages are stored in `messages`, with model, token usage, the guard outcome, and the full tool transcript in `content_blocks`.

**Twilio's 15-second limit.** The SMS webhook waits up to `SMS_SYNC_REPLY_SECONDS` (10) for the reply. If the answer isn't ready, it returns empty TwiML and sends the answer later through the Twilio REST API. On Cloud Run, the service must be deployed with `--no-cpu-throttling`; `infra/deploy.sh` does this.

## Inbound email payload

The service accepts any JSON with these fields, at the top level or under `data`, with keys matched case-insensitively:
- `from`, `subject`, and `text` or `html`
- `message_id`, `references`, and `headers` (an object, or a list of `{name, value}`)

Postmark inbound payloads (`FromFull`, `TextBody`, `Headers[{Name, Value}]`) work as-is. Point Postmark at `https://anything:<secret>@<chat-url>/webhooks/email`. Quoted history (`>` lines, "On … wrote:", Outlook header blocks, signatures) is stripped before the model sees the text.

## Local development

```bash
cd services/chat
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest && ruff check .

# Needs `supabase start` and the repo-root .env (read automatically from ../../.env)
python -m chat.kb.ingest --corpus-version 2026-09-16      # load chat/kb/corpus into kb_chunks
uvicorn chat.app:app --reload --port 8080
```

Try the web endpoint:

```bash
curl -s localhost:8080/chat -H "X-Service-Secret: $CHAT_SERVICE_SHARED_SECRET" \
  -H 'content-type: application/json' -d '{"user_id":"<uuid>","message":"What is an ex-dividend date?"}'
```

### Chat service settings

| Variable | Default | Purpose |
|---|---|---|
| `PERSONALIZATION_MODE` | `format_only` | `format_only` or `goal_aware` (in `.env.example`) |
| `SMS_ENABLED` | `false` | conversational SMS on/off; keywords always work (in `.env.example`) |
| `CHAT_DAILY_MESSAGE_CAP` | 30 | per-user messages per local day, all channels |
| `CHAT_SMS_DAILY_MESSAGE_CAP` | 10 | per-user SMS messages per local day |
| `CHAT_EFFORT` | `medium` | `output_config.effort` |
| `CHAT_MAX_TOKENS` / `CHAT_MAX_ITERATIONS` / `CHAT_HISTORY_MESSAGES` | 8000 / 6 / 20 | loop limits |
| `SMS_SYNC_REPLY_SECONDS` | 10 | how long to wait before switching to a REST-API reply |
| `CHAT_PUBLIC_BASE_URL` | unset | public URL used for the Twilio signature check (otherwise X-Forwarded-Proto/Host) |
| `UNSUBSCRIBE_SIGNING_SECRET` | unset | signs the unsubscribe link in email chat replies (same value as web and research) |
| `SUPPORT_EMAIL` | `support@example.com` | contact info in the HELP reply |
| `EMAIL_REPLY_UNKNOWN_SENDERS` | false | send a generic reply to unrecognized email senders |
| `KB_CORPUS_VERSION` | newest | pin the knowledge-base corpus version |
| `VOYAGE_MODEL` | `voyage-3.5` | embedding model (1024 dims) |

## Knowledge base

`chat/kb/corpus/*.md` holds short, original, plain-language explainers. Each has front matter with `title`, `source`, `url`, and `topic` (`fundamentals | macro | dividends | general`). `python -m chat.kb.ingest` chunks notes at about 800 tokens and replaces the rows for the given `--corpus-version`. It embeds chunks with Voyage when `VOYAGE_API_KEY` is set; `--no-embed` skips that, and `--dry-run` only parses. Chat searches the newest version unless `KB_CORPUS_VERSION` pins one.
