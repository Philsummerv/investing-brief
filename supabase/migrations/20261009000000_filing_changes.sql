-- Story 8.2: what changed in filings (PRD F24, F30; docs/CONTRACTS.md#filing-changes). Additive and safe to re-run.
--
-- One shared change summary per new 10-K or 10-Q of a held stock, written by the research job (service role,
-- which bypasses RLS). The feature is off by default (FILING_CHANGES_ENABLED / FILING_CHANGES_FOUNDER_PREVIEW);
-- with both off nothing writes here. Apply this migration before turning either switch on.

create table if not exists public.filing_changes (
  id              uuid primary key default gen_random_uuid(),
  symbol          text not null,
  form            text not null check (form in ('10-K', '10-Q')),
  accession       text not null,                -- EDGAR accession number of the new filing
  prior_accession text,                         -- the filing it was compared with (null when none was found)
  filed_at        date not null,
  brief_date      date,                         -- the trading day whose brief carries it (the day after it is ready)
  status          text not null check (status in ('ready', 'no_changes', 'no_prior', 'unparsed', 'failed')),
  summary         jsonb not null default '{}'::jsonb,  -- FilingChangeSummary; empty unless status = 'ready'
  model           text,
  input_tokens    integer,
  output_tokens   integer,
  error           text,
  created_at      timestamptz not null default now(),
  unique (symbol, accession)
);

create index if not exists filing_changes_brief_date_idx on public.filing_changes (brief_date, symbol);

-- Service role only (QA S2): no API role can read or write it. A policy can't see the research switches, and with only
-- FILING_CHANGES_FOUNDER_PREVIEW on, other holders must not be able to list preview rows through the REST API. The
-- web page /briefs/filings/[id] reads one row on the server after checking the switches, ADMIN_EMAILS, and that the
-- reader holds or watches the stock (docs/CONTRACTS.md#filing-changes).
alter table public.filing_changes enable row level security;
drop policy if exists "own filing changes read" on public.filing_changes;
revoke all on table public.filing_changes from anon, authenticated;

-- ---------------------------------------------------------------------------
-- Ledgers: the filing-changes step has its own stage name (Story 8.2 AC4, FR17, NFR18)
-- ---------------------------------------------------------------------------
alter table public.llm_usage drop constraint if exists llm_usage_stage_check;
alter table public.llm_usage add constraint llm_usage_stage_check check (
  stage in ('analyze', 'macro', 'sector', 'filings', 'compose', 'review', 'rewrite', 'chat', 'eval', 'other')
);

alter table public.pipeline_runs drop constraint if exists pipeline_runs_stage_check;
alter table public.pipeline_runs add constraint pipeline_runs_stage_check check (
  stage in ('collect', 'analyze', 'macro', 'filings', 'compose', 'review', 'deliver', 'summary')
);
