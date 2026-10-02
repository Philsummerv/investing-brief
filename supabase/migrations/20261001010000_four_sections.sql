-- PRD v0.5 (F9), Story 3.9: shared sector and industry items, gathered once per SEC SIC industry per day.
-- Additive only. For Architect review (PRD §8.4): the table name, and the `sector` usage stage below.

-- ---------------------------------------------------------------------------
-- Shared sector digests (docs/CONTRACTS.md#four-sections "Shared items")
-- ---------------------------------------------------------------------------
create table public.sector_digests (
  date       date not null,
  sic_code   text not null,                       -- SEC SIC code from EDGAR submissions (never GICS)
  digest     jsonb not null,                      -- {sic_code, sic_description, items[], sources[]}
  model      text,
  created_at timestamptz not null default now(),
  primary key (date, sic_code)
);

-- Service role only (no policies), like raw_ticker_data. Also drop the default API grants.
alter table public.sector_digests enable row level security;
revoke all on table public.sector_digests from anon, authenticated;

-- ---------------------------------------------------------------------------
-- LLM usage: the shared sector calls are recorded under their own stage (FR16, FR17)
-- ---------------------------------------------------------------------------
alter table public.llm_usage drop constraint if exists llm_usage_stage_check;
alter table public.llm_usage add constraint llm_usage_stage_check check (
  stage in ('analyze', 'macro', 'sector', 'compose', 'review', 'rewrite', 'chat', 'eval', 'other')
);
