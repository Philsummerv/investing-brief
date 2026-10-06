-- chat_service least-privilege tests (pgTAP). Migration 20261005010000_chat_service_role.sql.
--
--   supabase test db
--   psql "$DB_URL" -v ON_ERROR_STOP=1 -f supabase/tests/chat_service.sql
--
-- CI runs it with psql in the `integration` job next to rls.sql. The chat service's own Postgres tests also
-- run once as chat_service there (CHAT_DATABASE_URL), which shows the grants are enough for every query.
--
-- Everything runs in one transaction and is rolled back.

begin;
create extension if not exists pgtap with schema extensions;
set local search_path = public, extensions;

select plan(29);

-- ---------------------------------------------------------------------------
-- The role itself
-- ---------------------------------------------------------------------------
select ok(
  exists (select 1 from pg_roles where rolname = 'chat_service' and rolcanlogin and not rolinherit),
  'chat_service exists, can log in, and does not inherit'
);
select ok(
  exists (select 1 from pg_roles where rolname = 'chat_service'
            and not rolsuper and not rolbypassrls and not rolcreaterole and not rolcreatedb),
  'chat_service is not a superuser, cannot bypass RLS, and cannot create roles or databases'
);
select is(
  (select count(*)::int from pg_auth_members m join pg_roles r on r.oid = m.member where r.rolname = 'chat_service'),
  0,
  'chat_service is a member of no other role'
);
select is(
  (select count(*)::int from pg_auth_members m
     join pg_roles r on r.oid = m.roleid
     join pg_roles mem on mem.oid = m.member
    where r.rolname = 'chat_service' and mem.rolname in ('anon', 'authenticated', 'authenticator', 'service_role')),
  0,
  'no API role (anon, authenticated, authenticator, service_role) can assume chat_service'
);

-- ---------------------------------------------------------------------------
-- Fixtures (as postgres). Signup requires a valid invite (require_invite trigger).
-- ---------------------------------------------------------------------------
insert into public.invites (token_hash, created_by)
values (encode(sha256(convert_to('chat-svc-test-invite', 'UTF8')), 'hex'), 'chat-svc-test');
insert into auth.users (id, email, raw_user_meta_data)
values ('33333333-3333-4333-8333-333333333333', 'chat-svc@example.com', '{"invite_token": "chat-svc-test-invite"}');

insert into public.briefs (user_id, date, title, status, review_status, release_action)
values
  ('33333333-3333-4333-8333-333333333333', '2026-09-01', 'C passed',   'delivered', 'passed',  null),
  ('33333333-3333-4333-8333-333333333333', '2026-09-02', 'C flagged',  'draft',     'flagged', null),
  ('33333333-3333-4333-8333-333333333333', '2026-09-03', 'C pending',  'draft',     'pending', null),
  ('33333333-3333-4333-8333-333333333333', '2026-09-04', 'C released', 'ready',     'flagged', 'release');

-- pgTAP's own functions live in `extensions`; let the role reach them for this transaction only.
grant usage on schema extensions to chat_service;
-- On Postgres 16+ the role's creator gets ADMIN on it but not SET, so `set role` needs this. Test-only and
-- rolled back with the transaction; the migration grants chat_service to nobody.
grant chat_service to current_user with set true, inherit false;

-- ---------------------------------------------------------------------------
-- As chat_service: what chat does at runtime works
-- ---------------------------------------------------------------------------
set local role chat_service;

select lives_ok(
  $$ select user_id, email, email_verified, phone_e164, phone_verified, timezone, questionnaire,
            sms_opted_out, email_unsubscribed, display_name, created_at
       from public.profiles where user_id = '33333333-3333-4333-8333-333333333333' $$,
  'chat_service can read the profile columns chat uses'
);
select lives_ok(
  $$ update public.profiles set sms_opted_out = true, email_unsubscribed = true
      where user_id = '33333333-3333-4333-8333-333333333333' $$,
  'chat_service can set the opt-out flags'
);
select results_eq(
  $$ select date, title from public.briefs where user_id = '33333333-3333-4333-8333-333333333333' order by date $$,
  $$ values ('2026-09-01'::date, 'C passed'::text), ('2026-09-04'::date, 'C released'::text) $$,
  'chat_service sees only viewable briefs, even without the review filter in the query'
);
select lives_ok(
  $$ insert into public.conversations (user_id, channel, started_on)
     values ('33333333-3333-4333-8333-333333333333', 'web', '2026-09-01')
     on conflict (user_id, channel, started_on) do update set channel = excluded.channel
     returning id::text $$,
  'chat_service can create (or reuse) a conversation'
);
select lives_ok(
  $$ insert into public.messages (conversation_id, user_id, role, content, content_blocks, model,
                                  input_tokens, output_tokens)
     select id, user_id, 'user', 'hi', null, null, null, null from public.conversations
      where user_id = '33333333-3333-4333-8333-333333333333' $$,
  'chat_service can store a message'
);
select is(
  (select count(*)::int from public.messages where user_id = '33333333-3333-4333-8333-333333333333'),
  1,
  'chat_service can count and read messages'
);
select lives_ok(
  $$ insert into public.consents (user_id, type, consent_text, version, ip, user_agent, channel_address)
     values ('33333333-3333-4333-8333-333333333333', 'sms_opt_out', 'STOP', 'v1', null, null, '+15555550199') $$,
  'chat_service can record a consent (SMS STOP/START)'
);
select lives_ok(
  $$ select id, source, title, url, topic, content, embedding, fts, corpus_version, created_at
       from public.kb_chunks limit 1 $$,
  'chat_service can search the knowledge base'
);

-- ---------------------------------------------------------------------------
-- As chat_service: everything else is refused
-- ---------------------------------------------------------------------------
select throws_ok($$ select * from public.llm_usage $$, '42501', null, 'chat_service cannot read llm_usage');
select throws_ok($$ select * from public.invites $$, '42501', null, 'chat_service cannot read invites');
select throws_ok($$ select * from public.deliveries $$, '42501', null, 'chat_service cannot read deliveries');
select throws_ok($$ select * from public.pipeline_runs $$, '42501', null, 'chat_service cannot read pipeline_runs');
select throws_ok($$ select * from public.raw_ticker_data $$, '42501', null,
  'chat_service cannot read raw research data');
select throws_ok($$ select id from public.consents $$, '42501', null, 'chat_service cannot read consents');
select throws_ok($$ update public.consents set version = 'x' $$, '42501', null,
  'chat_service cannot change a consent');
select throws_ok($$ delete from public.consents $$, '42501', null, 'chat_service cannot delete consents');
select throws_ok($$ delete from public.messages $$, '42501', null, 'chat_service cannot delete messages');
select throws_ok($$ update public.messages set content = 'x' $$, '42501', null,
  'chat_service cannot rewrite messages');
select throws_ok($$ select html, review_notes from public.briefs $$, '42501', null,
  'chat_service cannot read brief columns it does not use');
select throws_ok(
  $$ insert into public.briefs (user_id, date) values ('33333333-3333-4333-8333-333333333333', '2026-09-09') $$,
  '42501', null, 'chat_service cannot write briefs'
);
select throws_ok(
  $$ update public.profiles set phone_verified = true where user_id = '33333333-3333-4333-8333-333333333333' $$,
  '42501', null, 'chat_service cannot mark a phone number verified'
);
select throws_ok($$ select delivery_channel from public.profiles $$, '42501', null,
  'chat_service cannot read profile columns it does not use');
select throws_ok($$ delete from public.kb_chunks $$, '42501', null,
  'chat_service cannot change the knowledge base (the ingest job uses the admin login)');
select throws_ok($$ select public.sms_number_opted_out('+15555550199') $$, '42501', null,
  'chat_service cannot call sms_number_opted_out');
select throws_ok($$ select public.create_invite(null, 7, 'x') $$, '42501', null,
  'chat_service cannot create invites');

reset role;

-- true: raise if any assertion failed, so plain psql with ON_ERROR_STOP exits non-zero too.
select * from finish(true);
rollback;
