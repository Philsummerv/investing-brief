-- Investing Brief: initial schema
-- Conventions: user-owned tables carry user_id -> auth.users(id) and are protected by RLS.
-- Shared research tables (securities, ticker_digests, market_digests, kb_chunks) are
-- readable by authenticated users and writable only by the service role (Python workers).

create extension if not exists vector;
create extension if not exists pg_trgm;

-- ---------------------------------------------------------------------------
-- Profiles & questionnaire
-- ---------------------------------------------------------------------------
create table public.profiles (
  user_id           uuid primary key references auth.users(id) on delete cascade,
  display_name      text,
  email             text,
  email_verified    boolean not null default false,
  phone_e164        text unique,                -- e.g. +14155550123
  phone_verified    boolean not null default false,
  timezone          text not null default 'America/New_York',
  delivery_channel  text not null default 'email' check (delivery_channel in ('email','sms','both')),
  delivery_time     time not null default '07:00',
  weekend_recap     boolean not null default false,
  questionnaire     jsonb not null default '{}'::jsonb,   -- see docs/CONTRACTS.md#questionnaire
  onboarding_done   boolean not null default false,
  sms_opted_out     boolean not null default false,
  email_unsubscribed boolean not null default false,
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now()
);

-- ---------------------------------------------------------------------------
-- Security master (seeded from vendor symbol list)
-- ---------------------------------------------------------------------------
create table public.securities (
  symbol     text primary key,
  name       text not null,
  type       text not null check (type in ('stock','etf','mutual_fund','adr','reit','other')),
  exchange   text,
  cik        text,                                -- SEC Central Index Key, zero-padded 10 digits
  active     boolean not null default true,
  updated_at timestamptz not null default now()
);
create index securities_name_trgm on public.securities using gin (name gin_trgm_ops);
create index securities_symbol_trgm on public.securities using gin (symbol gin_trgm_ops);

-- ---------------------------------------------------------------------------
-- Holdings & watchlist
-- ---------------------------------------------------------------------------
create table public.holdings (
  id           uuid primary key default gen_random_uuid(),
  user_id      uuid not null references auth.users(id) on delete cascade,
  symbol       text not null references public.securities(symbol),
  shares       numeric,
  weight_pct   numeric check (weight_pct is null or (weight_pct >= 0 and weight_pct <= 100)),
  account_type text not null default 'taxable' check (account_type in ('taxable','ira','roth_ira','401k','hsa','other')),
  created_at   timestamptz not null default now(),
  unique (user_id, symbol, account_type)
);
create index holdings_symbol_idx on public.holdings(symbol);

create table public.watchlist (
  user_id    uuid not null references auth.users(id) on delete cascade,
  symbol     text not null references public.securities(symbol),
  created_at timestamptz not null default now(),
  primary key (user_id, symbol)
);

-- ---------------------------------------------------------------------------
-- Research outputs (shared across users)
-- ---------------------------------------------------------------------------
create table public.raw_ticker_data (
  symbol     text not null,
  date       date not null,
  data       jsonb not null,                      -- collector output, see CONTRACTS.md#raw-ticker-data
  created_at timestamptz not null default now(),
  primary key (symbol, date)
);

create table public.ticker_digests (
  symbol     text not null,
  date       date not null,
  digest     jsonb not null,                      -- see CONTRACTS.md#ticker-digest
  model      text,
  input_tokens  integer,
  output_tokens integer,
  created_at timestamptz not null default now(),
  primary key (symbol, date)
);

create table public.market_digests (
  date       date primary key,
  digest     jsonb not null,                      -- see CONTRACTS.md#market-digest
  model      text,
  created_at timestamptz not null default now()
);

-- ---------------------------------------------------------------------------
-- Briefs & delivery
-- ---------------------------------------------------------------------------
create table public.briefs (
  id            uuid primary key default gen_random_uuid(),
  user_id       uuid not null references auth.users(id) on delete cascade,
  date          date not null,
  title         text,
  markdown      text,
  html          text,
  sms_text      text,
  items         jsonb not null default '[]'::jsonb,   -- structured brief items, CONTRACTS.md#brief
  review_status text not null default 'pending' check (review_status in ('pending','passed','rewritten','flagged')),
  review_notes  jsonb,
  status        text not null default 'draft' check (status in ('draft','ready','delivered','failed','skipped')),
  created_at    timestamptz not null default now(),
  unique (user_id, date)
);

create table public.deliveries (
  id           uuid primary key default gen_random_uuid(),
  brief_id     uuid references public.briefs(id) on delete cascade,
  user_id      uuid not null references auth.users(id) on delete cascade,
  channel      text not null check (channel in ('email','sms')),
  provider_id  text,
  status       text not null check (status in ('sent','failed','bounced','delivered')),
  error        text,
  created_at   timestamptz not null default now()
);

-- ---------------------------------------------------------------------------
-- Chat
-- ---------------------------------------------------------------------------
create table public.conversations (
  id         uuid primary key default gen_random_uuid(),
  user_id    uuid not null references auth.users(id) on delete cascade,
  channel    text not null check (channel in ('web','sms','email')),
  started_on date not null default current_date,
  created_at timestamptz not null default now(),
  unique (user_id, channel, started_on)
);

create table public.messages (
  id              uuid primary key default gen_random_uuid(),
  conversation_id uuid not null references public.conversations(id) on delete cascade,
  user_id         uuid not null references auth.users(id) on delete cascade,
  role            text not null check (role in ('user','assistant')),
  content         text not null,
  content_blocks  jsonb,                         -- full API content blocks for assistant turns
  model           text,
  input_tokens    integer,
  output_tokens   integer,
  created_at      timestamptz not null default now()
);
create index messages_conv_idx on public.messages(conversation_id, created_at);

-- ---------------------------------------------------------------------------
-- Consents (TCPA / terms / email) — append-only
-- ---------------------------------------------------------------------------
create table public.consents (
  id           uuid primary key default gen_random_uuid(),
  user_id      uuid not null references auth.users(id) on delete cascade,
  type         text not null check (type in ('terms','disclaimer','email','sms','sms_opt_out','email_unsubscribe')),
  consent_text text not null,
  version      text not null,
  ip           text,
  user_agent   text,
  created_at   timestamptz not null default now()
);

-- ---------------------------------------------------------------------------
-- Knowledge base for the chat assistant
-- ---------------------------------------------------------------------------
create table public.kb_chunks (
  id          uuid primary key default gen_random_uuid(),
  corpus_version text not null,
  source      text not null,                     -- e.g. 'investor.gov', 'finra', 'glossary'
  title       text not null,
  url         text,
  topic       text,                              -- fundamentals | macro | dividends | general | ...
  content     text not null,
  embedding   vector(1024),
  fts         tsvector generated always as (to_tsvector('english', title || ' ' || content)) stored,
  created_at  timestamptz not null default now()
);
create index kb_chunks_fts_idx on public.kb_chunks using gin (fts);

-- ---------------------------------------------------------------------------
-- updated_at trigger
-- ---------------------------------------------------------------------------
create or replace function public.set_updated_at() returns trigger language plpgsql as $$
begin new.updated_at = now(); return new; end $$;
create trigger profiles_updated_at before update on public.profiles
  for each row execute function public.set_updated_at();

-- Create an empty profile row when a user signs up.
create or replace function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into public.profiles (user_id, email) values (new.id, new.email)
  on conflict (user_id) do nothing;
  return new;
end $$;
create trigger on_auth_user_created after insert on auth.users
  for each row execute function public.handle_new_user();

-- ---------------------------------------------------------------------------
-- Row-level security
-- ---------------------------------------------------------------------------
alter table public.profiles       enable row level security;
alter table public.holdings       enable row level security;
alter table public.watchlist      enable row level security;
alter table public.briefs         enable row level security;
alter table public.deliveries     enable row level security;
alter table public.conversations  enable row level security;
alter table public.messages       enable row level security;
alter table public.consents       enable row level security;
alter table public.securities     enable row level security;
alter table public.raw_ticker_data enable row level security;
alter table public.ticker_digests enable row level security;
alter table public.market_digests enable row level security;
alter table public.kb_chunks      enable row level security;

-- Own-row access
create policy "own profile read"   on public.profiles for select using (auth.uid() = user_id);
create policy "own profile update" on public.profiles for update using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

create policy "own holdings" on public.holdings for all using (auth.uid() = user_id)
  with check (auth.uid() = user_id);
create policy "own watchlist" on public.watchlist for all using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

create policy "own briefs read"     on public.briefs     for select using (auth.uid() = user_id);
create policy "own deliveries read" on public.deliveries for select using (auth.uid() = user_id);
create policy "own conversations read" on public.conversations for select using (auth.uid() = user_id);
create policy "own messages read"   on public.messages   for select using (auth.uid() = user_id);

-- Consents are append-only from the client
create policy "own consents read"   on public.consents for select using (auth.uid() = user_id);
create policy "own consents insert" on public.consents for insert with check (auth.uid() = user_id);

-- Shared research data: read-only for signed-in users
create policy "securities read"     on public.securities     for select to authenticated using (true);
create policy "ticker digests read" on public.ticker_digests for select to authenticated using (true);
create policy "market digests read" on public.market_digests for select to authenticated using (true);
-- raw_ticker_data and kb_chunks: service role only (no policies => denied to anon/authenticated)
