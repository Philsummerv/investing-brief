-- Investing Brief: beta operations schema
-- Author: Architect, 2026-09-16. See docs/architecture.md ("Conflict Resolutions", "Database Schema")
-- and docs/CONTRACTS.md (beta operations sections).
--
-- Resolves PRD §7.1:
--   C4  consent types sms_opt_in + email_resubscribe
--   C11 invites, llm_usage, pipeline_runs, ops_alerts, link_clicks, issue_reports, brief release audit
--   C12 consents survive account deletion (nullable user_id + user_hash)
-- Also hardens profiles (users can no longer self-verify email/phone) and syncs profile email from auth.
--
-- Admin model (PRD D18): there is NO admin database role. Admin pages and actions run server-side,
-- check the signed-in email against ADMIN_EMAILS, and use the service role. Ops tables below have RLS
-- enabled with no policies, so only the service role (and the Python workers' direct connection) can
-- read or write them.
--
-- Do not edit 20260916000000_init.sql; add new migrations instead.

-- ---------------------------------------------------------------------------
-- C4: consent types
-- ---------------------------------------------------------------------------
-- 'sms'               SMS consent captured in the web app (exact checkbox text)
-- 'sms_opt_in'        START / UNSTOP / YES keyword re-opt-in by text
-- 'email'             email consent at signup
-- 'email_resubscribe' user turned email back on in Settings
alter table public.consents drop constraint if exists consents_type_check;
alter table public.consents add constraint consents_type_check check (type in (
  'terms', 'disclaimer', 'email', 'sms', 'sms_opt_out', 'email_unsubscribe', 'sms_opt_in', 'email_resubscribe'
));

-- ---------------------------------------------------------------------------
-- C12: consents survive account deletion (PRD D15)
-- ---------------------------------------------------------------------------
-- Deleting auth.users cascades profile, holdings, briefs, messages, deliveries. Consents are kept as
-- proof of consent/opt-out: user_id becomes null and user_hash (sha256 of the user id) remains.
alter table public.consents add column if not exists user_hash text;

update public.consents
   set user_hash = encode(sha256(convert_to(user_id::text, 'UTF8')), 'hex')
 where user_hash is null and user_id is not null;

create or replace function public.consents_set_user_hash() returns trigger
language plpgsql set search_path = '' as $$
begin
  if new.user_id is not null then
    new.user_hash := encode(sha256(convert_to(new.user_id::text, 'UTF8')), 'hex');
  end if;
  return new;
end $$;

drop trigger if exists consents_user_hash on public.consents;
create trigger consents_user_hash before insert on public.consents
  for each row execute function public.consents_set_user_hash();

alter table public.consents alter column user_hash set not null;

alter table public.consents drop constraint if exists consents_user_id_fkey;
alter table public.consents alter column user_id drop not null;
alter table public.consents add constraint consents_user_id_fkey
  foreign key (user_id) references auth.users(id) on delete set null;

-- C14: which phone number (E.164) or email address the consent covers. TCPA/CAN-SPAM proof needs it.
-- Nullable for older rows and for terms/disclaimer consents. Kept after account deletion (PRD D15).
alter table public.consents add column if not exists channel_address text;

create index if not exists consents_user_hash_idx on public.consents (user_hash);
create index if not exists consents_channel_address_idx on public.consents (channel_address)
  where channel_address is not null;
create index if not exists consents_user_idx on public.consents (user_id, type, created_at);

-- ---------------------------------------------------------------------------
-- Profiles: email suppression (bounces/complaints, PRD FR26) and column guard
-- ---------------------------------------------------------------------------
alter table public.profiles
  add column if not exists email_suppressed_at     timestamptz,
  add column if not exists email_suppressed_reason text
    check (email_suppressed_reason is null or email_suppressed_reason in ('bounce', 'complaint'));

-- C13 (security): the init policy "own profile update" lets a signed-in user update every column of
-- their row, so a user could mark an arbitrary phone number verified and have texts sent to it.
-- Chosen fix: a BEFORE UPDATE trigger rather than column grants. When the caller is a client role
-- (PostgREST sets the role to `authenticated`/`anon`), protected columns silently keep their OLD
-- values instead of raising. That keeps the web app's existing updates working (it writes
-- phone_verified=false on a number change). Changing phone_e164 always resets phone_verified.
-- Opt-out flags (sms_opted_out, email_unsubscribed) and onboarding_done stay user-writable; the web
-- app inserts consent rows alongside those changes. `service_role` (web admin client) and `postgres`
-- (the Python workers' DATABASE_URL) are not client roles, so they are unaffected. The check uses
-- current_user rather than JWT claims because the workers connect without a JWT.
create or replace function public.profiles_guard_columns() returns trigger
language plpgsql set search_path = '' as $$
begin
  if current_user in ('authenticated', 'anon') then
    new.user_id                 := old.user_id;
    new.email                   := old.email;
    new.email_verified          := old.email_verified;
    new.email_suppressed_at     := old.email_suppressed_at;
    new.email_suppressed_reason := old.email_suppressed_reason;
    new.created_at              := old.created_at;
    if new.phone_e164 is distinct from old.phone_e164 then
      new.phone_verified := false;               -- a new number must be re-verified (OTP)
    else
      new.phone_verified := old.phone_verified;  -- only the server can mark a number verified
    end if;
  end if;
  return new;
end $$;

drop trigger if exists profiles_guard_columns on public.profiles;
create trigger profiles_guard_columns before update on public.profiles
  for each row execute function public.profiles_guard_columns();

-- Keep profiles.email / email_verified in sync with Supabase Auth. The chat service matches inbound
-- email replies on (lower(email), email_verified), which the init schema never set to true.
create or replace function public.sync_profile_email() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  update public.profiles
     set email = new.email,
         email_verified = (new.email_confirmed_at is not null)
   where user_id = new.id;
  return new;
end $$;

drop trigger if exists on_auth_user_email_changed on auth.users;
-- Fires on insert too (after on_auth_user_created, which creates the profile; same-timing triggers run
-- in name order) so users created already-confirmed (admin API, seed scripts) are marked verified.
create trigger on_auth_user_email_changed
  after insert or update of email, email_confirmed_at on auth.users
  for each row execute function public.sync_profile_email();

update public.profiles p
   set email = u.email,
       email_verified = (u.email_confirmed_at is not null)
  from auth.users u
 where u.id = p.user_id;

-- ---------------------------------------------------------------------------
-- Deliveries: complaint status (Resend email events)
-- ---------------------------------------------------------------------------
alter table public.deliveries drop constraint if exists deliveries_status_check;
alter table public.deliveries add constraint deliveries_status_check
  check (status in ('sent', 'failed', 'bounced', 'delivered', 'complained'));
create index if not exists deliveries_provider_idx on public.deliveries (provider_id);
create index if not exists deliveries_brief_idx on public.deliveries (brief_id, channel);

-- ---------------------------------------------------------------------------
-- Briefs: flagged-brief release audit (PRD D1, Story 4.7)
-- ---------------------------------------------------------------------------
-- A flagged brief keeps review_status = 'flagged' forever (audit truth).
-- Release: release_action = 'release', status = 'ready'. Discard: release_action = 'discard', status = 'skipped'.
-- The deliverer sends a flagged brief only when release_action = 'release' and it is before 12:00 user-local.
alter table public.briefs
  add column if not exists ready_at       timestamptz,
  add column if not exists released_at    timestamptz,
  add column if not exists released_by    text,          -- admin email from ADMIN_EMAILS
  add column if not exists release_action text check (release_action is null or release_action in ('release', 'discard')),
  add column if not exists release_note   text;
create index if not exists briefs_date_status_idx on public.briefs (date, status, review_status);

-- ---------------------------------------------------------------------------
-- Invites (PRD D2 as amended by UX review, D3, FR2): single-use link tokens, optional email binding
-- ---------------------------------------------------------------------------
-- Invite link: ${APP_BASE_URL}/signup?invite=<raw token>. Only sha256(token) is stored; the raw token is
-- never persisted. Signup passes it as user metadata:
--   supabase.auth.signUp({ email, password, options: { data: { invite_token } } })
-- Creation rules live in app code (admin server action), because env vars are not visible to SQL:
-- ADMIN_EMAILS, BETA_MAX_USERS, and DATA_LICENSE_CONFIRMED (while false, `email` must be set to an
-- address in ADMIN_EMAILS; email-less invites only after the license is confirmed).
-- The database enforces the part that must not be bypassable (the anon key is public, so a client
-- could call Supabase Auth directly): no auth user without a valid, unused invite token.
create table public.invites (
  id               uuid primary key default gen_random_uuid(),
  token_hash       text not null unique check (token_hash ~ '^[0-9a-f]{64}$'),  -- hex sha256(utf8 token)
  email            text check (email is null or (email = lower(btrim(email)) and position('@' in email) > 1)),
  created_by       text not null,
  note             text,
  created_at       timestamptz not null default now(),
  expires_at       timestamptz not null default (now() + interval '14 days'),
  accepted_at      timestamptz,
  accepted_user_id uuid references auth.users(id) on delete cascade,  -- deleting the user removes the invite (PII)
  revoked_at       timestamptz,
  constraint invites_one_outcome check (accepted_at is null or revoked_at is null)
);

-- BEFORE INSERT on auth.users: claim the invite atomically and strip the raw token from metadata.
-- The claim is a single conditional UPDATE, so two concurrent signups with the same token cannot both
-- succeed (the second waits on the row lock, re-checks accepted_at, and fails). If the signup insert
-- fails later, the transaction rolls back and the invite is open again. accepted_user_id cannot be set
-- here (the user row does not exist yet, so the FK would fail), so the claimed invite id is handed to
-- the AFTER INSERT trigger in a transaction-local setting.
create or replace function public.require_invite() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
  v_token text := nullif(btrim(coalesce(new.raw_user_meta_data ->> 'invite_token', '')), '');
  v_id    uuid;
begin
  new.raw_user_meta_data := coalesce(new.raw_user_meta_data, '{}'::jsonb) - 'invite_token';

  if v_token is not null then
    update public.invites i
       set accepted_at = now()
     where i.token_hash = encode(sha256(convert_to(v_token, 'UTF8')), 'hex')
       and i.accepted_at is null
       and i.revoked_at is null
       and i.expires_at > now()
       and (i.email is null or i.email = lower(new.email))
    returning i.id into v_id;
  end if;

  if v_id is null then
    raise exception 'signup requires a valid invite' using errcode = 'P0001';
  end if;

  perform set_config('app.claimed_invite_id', v_id::text, true);
  return new;
end $$;

create or replace function public.accept_invite() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
  v_id uuid := nullif(current_setting('app.claimed_invite_id', true), '')::uuid;
begin
  if v_id is not null then
    update public.invites set accepted_user_id = new.id where id = v_id and accepted_user_id is null;
    perform set_config('app.claimed_invite_id', '', true);
  end if;
  return new;
end $$;

drop trigger if exists before_auth_user_created_require_invite on auth.users;
create trigger before_auth_user_created_require_invite before insert on auth.users
  for each row execute function public.require_invite();

drop trigger if exists on_auth_user_created_accept_invite on auth.users;
create trigger on_auth_user_created_accept_invite after insert on auth.users
  for each row execute function public.accept_invite();

-- Creates an invite and returns the raw token (shown once; build the link from it). Used for the founder
-- bootstrap from the Supabase SQL editor, and callable by server code through the service role
-- (supabase.rpc('create_invite', ...)) after the app-level gates above have passed. Tokens are 64 hex
-- characters from two random UUIDs (244 random bits); only their sha256 is stored.
create or replace function public.create_invite(
  p_email      text default null,
  p_days       int  default 14,
  p_created_by text default 'sql'
) returns text
language plpgsql security definer set search_path = '' as $$
declare
  v_token text := replace(gen_random_uuid()::text, '-', '') || replace(gen_random_uuid()::text, '-', '');
begin
  if p_days is null or p_days < 1 or p_days > 90 then
    raise exception 'p_days must be between 1 and 90';
  end if;
  insert into public.invites (token_hash, email, created_by, expires_at)
  values (encode(sha256(convert_to(v_token, 'UTF8')), 'hex'),
          nullif(lower(btrim(p_email)), ''),
          coalesce(p_created_by, 'sql'),
          now() + make_interval(days => p_days));
  return v_token;
end $$;

revoke all on function public.create_invite(text, int, text) from public, anon, authenticated;
grant execute on function public.create_invite(text, int, text) to service_role;

-- ---------------------------------------------------------------------------
-- Pipeline run ledger (Story 3.1, NFR15, NFR21)
-- ---------------------------------------------------------------------------
-- One row per stage execution (append-only). Stage *outputs* are idempotent upserts; this ledger keeps
-- every attempt so reruns are visible. pipeline_stage_latest gives the current status per stage.
create table public.pipeline_runs (
  id              uuid primary key default gen_random_uuid(),
  run_date        date not null,                -- ET market date
  stage           text not null check (stage in ('collect', 'analyze', 'macro', 'compose', 'review', 'deliver', 'summary')),
  status          text not null default 'running' check (status in ('running', 'succeeded', 'partial', 'failed', 'skipped')),
  trigger         text not null default 'scheduler' check (trigger in ('scheduler', 'manual', 'ci')),
  execution_id    text,                         -- Cloud Run CLOUD_RUN_EXECUTION, if any
  started_at      timestamptz not null default now(),
  finished_at     timestamptz,
  deadline_at     timestamptz,
  deadline_missed boolean not null default false,
  counts          jsonb not null default '{}'::jsonb,  -- see CONTRACTS.md#pipeline-runs
  error           text
);
create index pipeline_runs_date_stage_idx on public.pipeline_runs (run_date, stage, started_at desc);

create view public.pipeline_stage_latest with (security_invoker = true) as
  select distinct on (run_date, stage) *
    from public.pipeline_runs
   order by run_date, stage, started_at desc;

-- ---------------------------------------------------------------------------
-- LLM usage & cost ledger (FR17, D4)
-- ---------------------------------------------------------------------------
create table public.llm_usage (
  id                  bigint generated always as identity primary key,
  created_at          timestamptz not null default now(),
  usage_date          date not null,            -- ET date the spend counts against LLM_DAILY_BUDGET_USD
  run_id              uuid references public.pipeline_runs(id) on delete set null,
  stage               text not null check (stage in ('analyze', 'macro', 'compose', 'review', 'rewrite', 'chat', 'eval', 'other')),
  model               text not null,
  symbol              text,
  user_id             uuid references auth.users(id) on delete set null,  -- aggregate cost rows outlive the user (D15)
  batch               boolean not null default false,
  input_tokens        integer not null default 0,
  output_tokens       integer not null default 0,
  cache_read_tokens   integer not null default 0,
  cache_write_tokens  integer not null default 0,
  web_search_requests integer not null default 0,
  cost_usd            numeric(12, 6) not null default 0,
  outcome             text not null default 'ok' check (outcome in ('ok', 'refused', 'truncated', 'error'))
);
create index llm_usage_date_stage_idx on public.llm_usage (usage_date, stage);

create view public.llm_spend_daily with (security_invoker = true) as
  select usage_date, stage, model,
         count(*)                 as calls,
         sum(input_tokens)        as input_tokens,
         sum(output_tokens)       as output_tokens,
         sum(web_search_requests) as web_search_requests,
         sum(cost_usd)            as cost_usd
    from public.llm_usage
   group by usage_date, stage, model;

-- ---------------------------------------------------------------------------
-- Ops alert dedupe (NFR21)
-- ---------------------------------------------------------------------------
-- insert ... on conflict (kind, dedupe_key) do nothing returning id; send the email only if a row came back.
create table public.ops_alerts (
  id         bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  alert_date date not null,
  kind       text not null check (kind in (
               'job_failed', 'deadline_missed', 'brief_flagged', 'budget_80', 'budget_100',
               'bounce_spike', 'undelivered', 'issue_report', 'other')),
  dedupe_key text not null,
  detail     jsonb not null default '{}'::jsonb,
  sent_at    timestamptz,
  unique (kind, dedupe_key)
);

-- ---------------------------------------------------------------------------
-- Engagement events (D16): signed /r/{token} clicks and archive page views
-- ---------------------------------------------------------------------------
create table public.link_clicks (
  id         bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  user_id    uuid not null references auth.users(id) on delete cascade,
  brief_id   uuid references public.briefs(id) on delete cascade,
  kind       text not null check (kind in ('source', 'brief', 'report_issue', 'survey', 'archive_view')),
  url        text                                -- null for archive_view
);
create index link_clicks_user_created_idx on public.link_clicks (user_id, created_at);
create index link_clicks_brief_idx on public.link_clicks (brief_id);

-- ---------------------------------------------------------------------------
-- Issue reports and weekly survey (D17, FR38)
-- ---------------------------------------------------------------------------
create table public.issue_reports (
  id          uuid primary key default gen_random_uuid(),
  created_at  timestamptz not null default now(),
  user_id     uuid not null references auth.users(id) on delete cascade,
  brief_id    uuid references public.briefs(id) on delete set null,
  brief_date  date,
  kind        text not null check (kind in ('factual_error', 'advice_concern', 'broken_link', 'formatting', 'other', 'weekly_survey')),
  rating      smallint check (rating is null or rating between 1 and 5),
  message     text check (message is null or char_length(message) <= 4000),
  status      text not null default 'new' check (status in ('new', 'acknowledged', 'resolved', 'wont_fix')),
  admin_note  text,
  resolved_at timestamptz,
  constraint issue_reports_survey_rating check ((kind = 'weekly_survey') = (rating is not null))
);
create index issue_reports_status_idx on public.issue_reports (status, created_at desc);

-- ---------------------------------------------------------------------------
-- Row-level security for the new tables
-- ---------------------------------------------------------------------------
alter table public.invites       enable row level security;
alter table public.pipeline_runs enable row level security;
alter table public.llm_usage     enable row level security;
alter table public.ops_alerts    enable row level security;
alter table public.link_clicks   enable row level security;
alter table public.issue_reports enable row level security;

-- Service role only (no policies). Also drop the default API grants as defense in depth.
revoke all on table public.invites, public.pipeline_runs, public.llm_usage, public.ops_alerts, public.link_clicks
  from anon, authenticated;
revoke all on public.pipeline_stage_latest, public.llm_spend_daily from anon, authenticated;

-- Users can file and read their own reports; triage fields are admin-only (service role).
create policy "own issue reports read" on public.issue_reports for select
  using (auth.uid() = user_id);
create policy "own issue reports insert" on public.issue_reports for insert
  with check (auth.uid() = user_id and status = 'new' and admin_note is null and resolved_at is null);
-- (Functions above return `trigger`, so they cannot be invoked through the API or plain SQL calls.)
