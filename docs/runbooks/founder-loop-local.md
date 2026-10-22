# Runbook: founder loop on a local stack (Story 3.7 AC4)

The first run of the whole product with **real** Claude, Finnhub and SEC calls, against a local Supabase in
a GitHub Codespace. CI already proves the same loop with fakes (the `integration` job); this run proves
the real model output, the real data sources, and what the brief looks like.

- **Who:** the founder (it needs your keys and costs money).
- **Where:** a GitHub Codespace on this repo (Docker is available there; Smart App Control blocks Node locally).
- **Cost:** one user with 3 holdings is roughly 1 analyst call per non-quiet holding, 1 macro call, 1
  compose call, and 1 review call, all with `--no-batch`. Check the Anthropic console before and after.
- **Scope (founder decision 2026-09-30):** brief emails are no-reply teasers that link to the website.
  There is no reply-to-chat by email and no unsubscribe-by-reply, so this loop ends with **web chat**,
  not an email reply.

Stop at each **Checkpoint** and confirm it before going on. Write the results into QA Results in
`docs/stories/3.7.story.md` (template at the end).

## 0. Keys and environment

In the Codespace terminal, from the repo root:

```bash
cp -n .env.example .env
```

Set these in `.env` (never commit it):

| Variable | Value |
|---|---|
| `ANTHROPIC_API_KEY` | your key (required) |
| `FINNHUB_API_KEY` | your key (required; free tier is fine for one person) |
| `SEC_USER_AGENT` | `"InvestingBrief/0.1 you@yourdomain.com"` (required by SEC: a real contact email) |
| `UNSUBSCRIBE_SIGNING_SECRET` | any long random string, e.g. `openssl rand -hex 32` |
| `CHAT_SERVICE_SHARED_SECRET` | any long random string (web app and chat service must match) |
| `RESEND_API_KEY`, `EMAIL_FROM` | optional, only for step 6 (a verified Resend sender) |
| `PERSONALIZATION_MODE` | `format_only` (default) |

Make sure none of the CI test seams are set: `RESEARCH_FAKE_LLM`, `RESEARCH_FAKE_SENDERS`,
`MARKET_DATA_PROVIDER=stub`, `SEC_FIXTURES_DIR`. With them, you would be testing the fakes.

```bash
env | grep -E 'RESEARCH_FAKE|MARKET_DATA_PROVIDER|SEC_FIXTURES' || echo "no test seams set"
```

## 1. Start Supabase

```bash
[ -f supabase/config.toml ] || npx supabase init --force
npx supabase start            # applies supabase/migrations and supabase/seed.sql (AAPL, MSFT, VTI, ...)
npx supabase status -o env > supabase.env
set -a; . ./supabase.env; set +a
export DATABASE_URL="$DB_URL"
```

Copy `API_URL`, `ANON_KEY` and `SERVICE_ROLE_KEY` into `.env` as `NEXT_PUBLIC_SUPABASE_URL`,
`NEXT_PUBLIC_SUPABASE_ANON_KEY` and `SUPABASE_SERVICE_ROLE_KEY`. Also set
`DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:54322/postgres`.

Optional, for more symbols than the seed list: `services/research/.venv/bin/python scripts/seed_securities.py`.

**Checkpoint 1:** `psql "$DATABASE_URL" -c "select count(*) from public.securities"` prints at least 14.

## 2. Sign up through an invite

Start the web app in a second terminal:

```bash
cd apps/web && npm run dev      # http://localhost:3000 (Codespaces forwards the port)
```

Set `ADMIN_EMAILS=<your email>` in `.env` first. Then create an invite bound to your email:

```bash
psql "$DATABASE_URL" -tAc "select public.create_invite('you@yourdomain.com', 14, 'founder-loop')"
```

Open `http://localhost:3000/signup?invite=<token>`, sign up with that email, and finish onboarding: time
zone, delivery time, email channel, and 2 to 5 holdings you actually follow. Local Supabase does not send
real email; if it asks you to confirm, open Mailpit/Inbucket at `http://localhost:54324`.

No browser? `services/research/.venv/bin/python scripts/seed_local_founder.py --email you@yourdomain.com
--password '<choose one>'` does the same through the Auth admin API (holdings AAPL, MSFT, VTI).

```bash
export FOUNDER_USER_ID=$(psql "$DATABASE_URL" -tAc \
  "select user_id from public.profiles where lower(email) = lower('you@yourdomain.com')")
echo "$FOUNDER_USER_ID"
```

**Checkpoint 2:** the invite shows as used, and your profile is onboarded with your holdings:

```bash
psql "$DATABASE_URL" -c "select accepted_at is not null as used from public.invites where accepted_user_id = '$FOUNDER_USER_ID'"
psql "$DATABASE_URL" -c "select onboarding_done, timezone, delivery_time, email_verified from public.profiles where user_id = '$FOUNDER_USER_ID'"
psql "$DATABASE_URL" -c "select symbol, shares, weight_pct from public.holdings where user_id = '$FOUNDER_USER_ID'"
```

## 3. Dry run with live Claude (from a Postgres snapshot)

`--dry-run` without `--fixtures` copies your profile, holdings and securities out of Postgres into memory,
runs every stage there, and writes files. It sends nothing and writes nothing to Postgres except its `llm_usage`
rows: a real-Claude dry run is billed, so it counts toward today's `LLM_DAILY_BUDGET_USD` (Story 3.13).

```bash
cd services/research
. .venv/bin/activate
mkdir -p out
python -m research.run --stage all --date today --dry-run --no-batch --user "$FOUNDER_USER_ID" --out out -v \
  2>&1 | tee out/founder-loop.log
```

Use `--date YYYY-MM-DD` for the last trading day if today is a weekend or market holiday (or add `--force`).

**Checkpoint 3:** the command exits 0, and `out/founder-loop.log` shows a `pipeline_run` line for each of
collect, analyze, macro, compose, review and deliver. Note any `partial` or `failed` stage and any
`collect ... partial` warnings (a Finnhub or SEC error).

## 4. Read the brief

```bash
ls out/$FOUNDER_USER_ID/     # brief.html, brief.txt, sms.txt, digests.json
python -m http.server 8000 --directory out/$FOUNDER_USER_ID
```

Open the forwarded port 8000 and click `brief.html`. Since PRD v0.5 it is the **teaser email**: the title, a
few sentences, the holdings with something new (symbol and top headline), "Read your full brief", "Ask a
question in chat", and the footer. The full four-section brief is in `digests.json` under `"brief"` (its
`holdings`), and on the website once step 5 has run.

**Checkpoint 4:** decide for yourself:
- The teaser names only holdings that really had news, with no advice and no "reply to this email" wording;
  the disclaimer, unsubscribe link, "Report an issue", and "This mailbox isn't monitored" line are present.
- In `digests.json` → `brief.holdings`, each holding has the sections in the order company, sector, macro,
  commentary; `commentary` is empty while `COMMENTARY_SECTION_ENABLED=false` (the default). Every item
  has an importance from 1 to 5 (or null on a "limited coverage" holding), macro items have a
  `link_to_company`, commentary items have an `attribution`, and each link opens a real article or filing.
- `digests.json` shows `review_status` `passed` or `rewritten`. If it is `flagged`, read `review_notes`.
- Quiet holdings are listed as quiet, not invented news.

## 5. Real run into Postgres (optional, needed for step 7)

This writes today's digests and brief to Postgres, so the website and chat can see them. It makes the same
Claude calls again.

```bash
python -m research.run --stage collect,analyze,macro,compose,review --date today --no-batch \
  --ignore-deadlines --user "$FOUNDER_USER_ID"
python ../../scripts/check_founder_run.py --user "$FOUNDER_USER_ID" --date "$(date +%F)" \
  --expect-status ready --stages collect,analyze,macro,compose,review
```

`today` means the US/Eastern date; `$(date +%F)` is the Codespace's UTC date, so between 8 pm and midnight
Eastern pass the date explicitly instead.

Keep `--ignore-deadlines` on every manual rerun of analyze or macro after the soft deadlines (macro 04:35 ET,
sector step 04:35 ET, analyze 05:45 ET). Without it, a rerun at, say, 10 am skips the macro and sector calls and
writes their empty fallback digests, and the ticker analysts write "limited coverage" digests. The same applies
to the Cloud Run job:

```bash
gcloud run jobs execute research-analyze --region "$REGION"   "--args=^@^--stage@analyze,macro@--ignore-deadlines"
```

If you rerun analyze after the brief was composed, rerun compose and review too (`--stage compose,review`), so
the brief matches the new digests.

**Checkpoint 5:** the check prints `OK`, and `http://localhost:3000/briefs/<today>` shows the full brief: each
holding with news has Company (with a "Key figures" line), Sector & industry, Macro & policy, and
Market commentary, which says "This part of the brief is coming soon." while `COMMENTARY_SECTION_ENABLED=false`; other empty sections say "Nothing new"; every item shows "Importance n/5" in
plain grey text ("Unable to determine accurate importance rating" on limited-coverage items).

## 6. Deliver to your inbox (optional)

Needs `RESEND_API_KEY` and a verified `EMAIL_FROM` domain. Delivery only sends once your local time is past
your delivery time. The email is a no-reply teaser that links to the website.

```bash
python -m research.run --stage deliver --date today --user "$FOUNDER_USER_ID"
python ../../scripts/check_founder_run.py --user "$FOUNDER_USER_ID" --date "$(date +%F)" \
  --stages collect,analyze,macro,compose,review,deliver
```

Without Resend, `RESEARCH_FAKE_SENDERS=1 python -m research.run --stage deliver ...` marks it delivered
without sending anything.

**Checkpoint 6:** the email arrives, renders, its links open the local site, and the unsubscribe link works.

## 7. Web chat

In a third terminal:

```bash
cd services/chat && . .venv/bin/activate
python -m chat.kb.ingest --corpus-version 2026-09-16 --no-embed
uvicorn chat.app:app --port 8080
```

Set `CHAT_SERVICE_URL=http://localhost:8080` in `.env` and restart the web app. Signed in, open
`http://localhost:3000/chat` and ask about today's brief, e.g. "What happened with <a holding> today?" and
"What is an ex-dividend date?".

**Checkpoint 7:** the answers are educational, cite the brief or the knowledge base, carry the disclaimer, and
the conversation is stored:

```bash
psql "$DATABASE_URL" -c "select c.channel, m.role, left(m.content, 60), m.model from public.messages m join public.conversations c on c.id = m.conversation_id where m.user_id = '$FOUNDER_USER_ID' order by m.created_at"
```

## 8. Record the results

Add this to QA Results in `docs/stories/3.7.story.md`:

```text
Founder loop, <date>, Codespace <name>
- Checkpoints passed: 1 2 3 4 5 6 7 (strike any skipped)
- Output: services/research/out/<user>/brief.html (review_status: ...)
- Claude spend for the run: $... (Anthropic console, or llm_usage once Story 3.6 lands)
- Errors or partial stages: ...
- Brief quality notes: ...
```

Clean up with `npx supabase stop` (add `--no-backup` to drop the local data).
