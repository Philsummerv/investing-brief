-- Beta cap in the database (pgTAP). Migration 20261005000000_beta_cap.sql; CONTRACTS #beta-access.
-- Run like rls.sql: `supabase test db`, or psql "$DB_URL" -v ON_ERROR_STOP=1 -f supabase/tests/beta_cap.sql
-- Everything runs in one transaction and is rolled back.

begin;
create extension if not exists pgtap with schema extensions;
set local search_path = public, extensions;

select plan(7);

select is(
  (select max_users from public.beta_settings),
  25,
  'the cap defaults to 25, matching BETA_MAX_USERS'
);

-- Room for exactly one more account.
update public.beta_settings set max_users = (select count(*)::int + 1 from public.profiles);

insert into public.invites (token_hash, created_by)
values
  (encode(sha256(convert_to('cap-test-invite-a', 'UTF8')), 'hex'), 'cap-test'),
  (encode(sha256(convert_to('cap-test-invite-b', 'UTF8')), 'hex'), 'cap-test');

select lives_ok(
  $$ insert into auth.users (id, email, raw_user_meta_data)
     values ('33333333-3333-4333-8333-333333333333', 'cap-a@example.com', '{"invite_token": "cap-test-invite-a"}') $$,
  'a signup with a valid invite succeeds while there is room'
);

select throws_ok(
  $$ insert into auth.users (id, email, raw_user_meta_data)
     values ('44444444-4444-4444-8444-444444444444', 'cap-b@example.com', '{"invite_token": "cap-test-invite-b"}') $$,
  'P0001',
  'beta is full',
  'a signup with a valid invite is refused once the cap is reached'
);

select is(
  (select accepted_at from public.invites where created_by = 'cap-test'
     and token_hash = encode(sha256(convert_to('cap-test-invite-b', 'UTF8')), 'hex')),
  null,
  'the refused signup does not use up its invite'
);

-- Raising the cap lets the next invite through.
update public.beta_settings set max_users = max_users + 1;
select lives_ok(
  $$ insert into auth.users (id, email, raw_user_meta_data)
     values ('44444444-4444-4444-8444-444444444444', 'cap-b@example.com', '{"invite_token": "cap-test-invite-b"}') $$,
  'raising the cap allows the next signup'
);

-- The settings table is service role only.
set local role authenticated;
select throws_ok(
  $$ select max_users from public.beta_settings $$,
  '42501',
  null,
  'signed-in users cannot read the beta settings'
);
reset role;

set local role anon;
select throws_ok(
  $$ update public.beta_settings set max_users = 1000 $$,
  '42501',
  null,
  'anonymous users cannot change the cap'
);
reset role;

select * from finish(true);
rollback;
