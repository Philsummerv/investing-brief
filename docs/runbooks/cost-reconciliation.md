# Runbook: reconcile Claude Console spend with `llm_usage`

Every Claude call this project makes writes one row to `public.llm_usage` (docs/CONTRACTS.md#llm-usage). This page
shows how to check that against what Anthropic actually bills.

## 1. Console side
1. Open the Claude Console, then **Cost**.
2. Set the date range. For example, the last 14 days.
3. **Group by: Service account**, and switch to the **table view**.
4. Use the row for the app's service account (Workload Identity, `svac_01TL9YuDizXcJqX5jqtjpcZ3`). That's the
   production jobs and the chat service. Rows for API keys are local runs or other projects (see section 4).
5. Note the token cost and the web search cost per day. The Console groups days in UTC. See the note on dates below.

## 2. Ledger side
In the Supabase SQL editor:

```sql
-- Per ET day (the budget day)
select usage_date, sum(cost_usd) as cost_usd,
       sum(web_search_requests) * 0.01 as web_search_usd
  from public.llm_usage
 where usage_date >= current_date - 14
 group by 1 order by 1;

-- Per UTC day, to line up with the Console
select (created_at at time zone 'UTC')::date as utc_day, sum(cost_usd)
  from public.llm_usage
 where created_at >= now() - interval '14 days'
 group by 1 order by 1;

-- Where the money went on one day
select stage, model, batch, outcome, count(*), sum(cost_usd)
  from public.llm_usage where usage_date = '2026-10-21'
 group by 1, 2, 3, 4 order by 5 desc;
```

## 3. Reading the difference
- **Dates.** `usage_date` is the ET date. The morning run (about 03:30-07:00 ET) falls on the same UTC date, so the
  per-day totals usually line up. Chat late in the ET evening lands on the next UTC day. Compare the UTC query when a
  single day is off.
- **Expected match.** Since 2026-10-14 the service account has matched to the cent. A gap of a few cents on a day
  with a cancelled batch is possible (see below).
- **Web search** is $10 per 1,000 searches ($0.01 each), and is not discounted for batch. The ledger includes it in
  `cost_usd`.
- **Known blind spots** (Story 3.13), each logged in Cloud Logging:
  - `llm_usage: batch ... billed but not recorded`: a cancelled batch had not ended within
    `BATCH_SETTLE_MAX_SECONDS` (default 600) after the run, or by `BATCH_SETTLE_GRACE_MINUTES` (default 2) past
    the job's last stage deadline, whichever comes first (so the job stays inside its Cloud Run timeout). Its succeeded items are billed at batch price but have no
    row.
  - `ALERT llm_usage_not_recorded` (chat; emails you): a chat row could not be written.
  - Chat calls that time out on the client after Anthropic already finished: the retry is recorded, the timed-out
    attempt is not.
  - `python -m chat.counsel_transcripts --real` (manual, local): not in the ledger. It runs on your local API key,
    so it shows under that key in the Console, and its counts are in its `summary.json`.
  - `python -m research.run --dry-run` with real Claude is in the ledger (and counts toward today's
    `LLM_DAILY_BUDGET_USD`), like a scheduled run.
  - A partial row (a call cancelled at a deadline) is a floor. It holds what the stream reported before stopping.

## 4. Keep other projects out of the numbers
On Oct 4-21, $0.84 came from API keys for other projects in the same Console workspace. To isolate this project's
spend:
1. Console, then **Settings**, then **Workspaces**, then **Create workspace** (for example, "other-projects").
2. Create new API keys in that workspace for the other projects, switch them over, then disable the old keys.
3. Optionally, set a spend limit on each workspace.

The investingbrief.ai workspace then shows only the service account, plus any local key you create for it on
purpose.

## 5. Later: automate it
Anthropic's Admin **Usage & Cost API** (`/v1/organizations/usage_report/messages` and `/v1/organizations/cost_report`)
returns the same numbers as the Console, grouped by workspace, API key, and model. A small daily job could compare it
with `llm_usage` and raise an `ops_alerts` row when they differ by more than a few cents. That needs an **Admin API
key** (`sk-ant-admin...`), which only an org admin can create in the Console. It isn't built yet.
