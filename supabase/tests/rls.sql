-- RLS isolation tests (pgTAP). Needs a local stack with all migrations applied (`supabase start`).
-- QA risk "No RLS isolation test" (docs/qa/assessments/qa-summary-2026-09-16.md); arch §16 row 19;
-- CONTRACTS #brief-visibility; migration 20260916030000_qa_fixes.sql; Story 1.2 AC3.
--
-- Two ways to run it; both exit non-zero on any failed assertion (`finish(true)` raises):
--   supabase test db
--   psql "$DB_URL" -v ON_ERROR_STOP=1 -f supabase/tests/rls.sql      (DB_URL from `supabase status -o env`)
--
-- CI runs it with psql in the `integration` job (.github/workflows/ci.yml, Story 3.7) after `supabase start`.
--
-- Everything runs in one transaction and is rolled back.

begin;
create extension if not exists pgtap with schema extensions;
set local search_path = public, extensions;

select plan(23);

-- ---------------------------------------------------------------------------
-- Fixtures (as postgres, which bypasses RLS). Signup requires a valid invite (require_invite trigger).
-- ---------------------------------------------------------------------------
insert into public.invites (token_hash, created_by)
values
  (encode(sha256(convert_to('rls-test-invite-a', 'UTF8')), 'hex'), 'rls-test'),
  (encode(sha256(convert_to('rls-test-invite-b', 'UTF8')), 'hex'), 'rls-test');

insert into auth.users (id, email, raw_user_meta_data)
values
  ('11111111-1111-4111-8111-111111111111', 'rls-a@example.com', '{"invite_token": "rls-test-invite-a"}'),
  ('22222222-2222-4222-8222-222222222222', 'rls-b@example.com', '{"invite_token": "rls-test-invite-b"}');

-- User A: one brief per state. Only 2026-09-01 (passed) and 2026-09-04 (flagged, released) are viewable.
insert into public.briefs (user_id, date, title, status, review_status, release_action)
values
  ('11111111-1111-4111-8111-111111111111', '2026-09-01', 'A passed',    'delivered', 'passed',  null),
  ('11111111-1111-4111-8111-111111111111', '2026-09-02', 'A flagged',   'draft',     'flagged', null),
  ('11111111-1111-4111-8111-111111111111', '2026-09-03', 'A pending',   'draft',     'pending', null),
  ('11111111-1111-4111-8111-111111111111', '2026-09-04', 'A released',  'ready',     'flagged', 'release'),
  ('11111111-1111-4111-8111-111111111111', '2026-09-07', 'A discarded', 'skipped',   'flagged', 'discard'),
  ('11111111-1111-4111-8111-111111111111', '2026-09-08', 'A failed',    'failed',    'passed',  null);

-- User B: one viewable brief, which A must never see.
insert into public.briefs (user_id, date, title, status, review_status)
values ('22222222-2222-4222-8222-222222222222', '2026-09-01', 'B passed', 'delivered', 'passed');

-- Digest fixtures (QA L1, migration 20261003000000). A holds RLSA and watches RLSW; only B holds RLSB;
-- nobody follows RLSX.
insert into public.securities (symbol, name, type)
values ('RLSA', 'RLS A Corp', 'stock'), ('RLSB', 'RLS B Corp', 'stock'),
       ('RLSW', 'RLS W Corp', 'stock'), ('RLSX', 'RLS X Corp', 'stock');
insert into public.holdings (user_id, symbol)
values ('11111111-1111-4111-8111-111111111111', 'RLSA'), ('22222222-2222-4222-8222-222222222222', 'RLSB');
insert into public.watchlist (user_id, symbol) values ('11111111-1111-4111-8111-111111111111', 'RLSW');
insert into public.ticker_digests (symbol, date, digest)
values ('RLSA', '2026-09-01', '{}'), ('RLSB', '2026-09-01', '{}'),
       ('RLSW', '2026-09-01', '{}'), ('RLSX', '2026-09-01', '{}');
insert into public.market_digests (date, digest) values ('1999-01-01', '{}');
-- Filing changes (Story 8.2, migration 20261009000000): same scope as digests, and only "ready" rows.
insert into public.filing_changes (symbol, form, accession, filed_at, status)
values ('RLSA', '10-Q', 'rls-a-ready', '2026-09-01', 'ready'),
       ('RLSA', '10-Q', 'rls-a-failed', '2026-09-02', 'failed'),
       ('RLSB', '10-Q', 'rls-b-ready', '2026-09-01', 'ready');

-- The fixtures exist (sanity check, still as postgres).
select is(
  (select count(*)::int from public.briefs
    where user_id in ('11111111-1111-4111-8111-111111111111', '22222222-2222-4222-8222-222222222222')),
  7,
  'fixtures: 7 briefs inserted'
);

-- ---------------------------------------------------------------------------
-- As user A (authenticated)
-- ---------------------------------------------------------------------------
set local role authenticated;
select set_config('request.jwt.claims', '{"sub": "11111111-1111-4111-8111-111111111111", "role": "authenticated"}', true);

select is_empty(
  $$ select id from public.briefs where date = '2026-09-02' $$,
  'owner cannot select a flagged (unreleased) brief'
);

select is_empty(
  $$ select id from public.briefs where date = '2026-09-03' $$,
  'owner cannot select a brief still pending review'
);

select is_empty(
  $$ select id from public.briefs where date = '2026-09-07' $$,
  'owner cannot select a discarded brief'
);

select is_empty(
  $$ select id from public.briefs where date = '2026-09-08' $$,
  'owner cannot select a failed brief'
);

select results_eq(
  $$ select date, title from public.briefs order by date $$,
  $$ values ('2026-09-01'::date, 'A passed'::text), ('2026-09-04'::date, 'A released'::text) $$,
  'owner sees exactly their viewable briefs (passed, and flagged + released)'
);

select is_empty(
  $$ select id from public.briefs where user_id = '22222222-2222-4222-8222-222222222222' $$,
  'a user cannot select another user''s brief'
);

select results_eq(
  $$ select date, status, review_status, release_action
       from public.brief_day_states('2026-08-01', '2026-09-30') order by date $$,
  $$ values
       ('2026-09-01'::date, 'delivered'::text, 'passed'::text,  null::text),
       ('2026-09-02'::date, 'draft'::text,     'flagged'::text, null::text),
       ('2026-09-03'::date, 'draft'::text,     'pending'::text, null::text),
       ('2026-09-04'::date, 'ready'::text,     'flagged'::text, 'release'::text),
       ('2026-09-07'::date, 'skipped'::text,   'flagged'::text, 'discard'::text),
       ('2026-09-08'::date, 'failed'::text,    'passed'::text,  null::text) $$,
  'brief_day_states returns metadata for every own day, including held ones, and no other user''s days'
);

select is_empty(
  $$ select id from public.brief_day_states('2025-01-01', '2026-09-30') $$,
  'brief_day_states returns nothing for a range over 400 days'
);

-- Digests (QA L1): a ticker digest only for symbols in A's own holdings or watchlist.
select results_eq(
  $$ select symbol from public.ticker_digests where symbol like 'RLS%' order by symbol $$,
  $$ values ('RLSA'::text), ('RLSW'::text) $$,
  'a user reads ticker digests only for their own holdings and watchlist'
);

select is_empty(
  $$ select symbol from public.ticker_digests where symbol = 'RLSB' $$,
  'a user cannot read a ticker digest for a symbol only another user holds'
);

select isnt_empty(
  $$ select date from public.market_digests where date = '1999-01-01' $$,
  'signed-in users can read the shared market digest'
);

select throws_ok(
  $$ insert into public.ticker_digests (symbol, date, digest) values ('RLSA', '2026-09-02', '{}') $$,
  '42501',
  null,
  'authenticated users cannot write ticker digests'
);

select results_eq(
  $$ select accession from public.filing_changes where symbol like 'RLS%' order by accession $$,
  $$ values ('rls-a-ready'::text) $$,
  'a user reads only ready filing changes for their own holdings and watchlist'
);

select throws_ok(
  $$ insert into public.filing_changes (symbol, form, accession, filed_at, status)
     values ('RLSA', '10-K', 'rls-a-new', '2026-09-03', 'ready') $$,
  '42501',
  null,
  'authenticated users cannot write filing changes'
);

select throws_ok(
  $$ select * from public.sector_digests $$,
  '42501',
  null,
  'authenticated users cannot read sector digests (service role only)'
);

select throws_ok(
  $$ select public.sms_number_opted_out('+14155550123') $$,
  '42501',
  null,
  'authenticated users cannot call sms_number_opted_out (service role only)'
);

-- ---------------------------------------------------------------------------
-- As anon
-- ---------------------------------------------------------------------------
reset role;
set local role anon;
select set_config('request.jwt.claims', '{"role": "anon"}', true);

select is_empty(
  $$ select id from public.briefs $$,
  'anon cannot select any brief'
);

select throws_ok(
  $$ select * from public.brief_day_states('2026-09-01', '2026-09-30') $$,
  '42501',
  null,
  'anon cannot call brief_day_states'
);

select throws_ok(
  $$ select symbol from public.ticker_digests $$,
  '42501',
  null,
  'anon cannot read ticker digests'
);

select throws_ok(
  $$ select symbol from public.filing_changes $$,
  '42501',
  null,
  'anon cannot read filing changes'
);

reset role;

-- Advisor fix (20261001000000): trigger functions are not executable by API roles.
select ok(
  not exists (
    select 1 from pg_proc p
     where p.pronamespace = 'public'::regnamespace
       and p.prorettype = 'trigger'::regtype
       and has_function_privilege('anon', p.oid, 'EXECUTE')
  ),
  'anon cannot execute any public trigger function'
);
select ok(
  not exists (
    select 1 from pg_proc p
     where p.pronamespace = 'public'::regnamespace
       and p.prorettype = 'trigger'::regtype
       and has_function_privilege('authenticated', p.oid, 'EXECUTE')
  ),
  'authenticated cannot execute any public trigger function'
);
-- true: raise if any assertion failed, so plain psql with ON_ERROR_STOP exits non-zero too.
select * from finish(true);
rollback;
