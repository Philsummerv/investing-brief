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

-- Same scope as ticker digests (20261003000000_digest_read_scope.sql): a signed-in user may read a ready summary only
-- for a symbol in their own holdings or watchlist (the web page /briefs/filings/[id]). API roles can't write, anon
-- gets nothing.
alter table public.filing_changes enable row level security;

drop policy if exists "own filing changes read" on public.filing_changes;
create policy "own filing changes read" on public.filing_changes for select to authenticated using (
  status = 'ready'
  and (
    exists (
      select 1 from public.holdings h
       where h.user_id = (select auth.uid()) and h.symbol = filing_changes.symbol
    )
    or exists (
      select 1 from public.watchlist w
       where w.user_id = (select auth.uid()) and w.symbol = filing_changes.symbol
    )
  )
);

revoke all on table public.filing_changes from anon;
revoke insert, update, delete, truncate, references, trigger on table public.filing_changes from authenticated;
grant select on table public.filing_changes to authenticated;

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
