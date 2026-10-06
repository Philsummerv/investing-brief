-- Security hardening 2026-10-05: a least-privilege database login for the chat service.
--
-- Until now the chat service connected as `postgres` (DATABASE_URL), which bypasses RLS and can read and
-- write every table. `chat_service` can do only what services/chat/chat/db.py does at runtime:
--
--   table            read (columns)                                               write
--   profiles         user_id email email_verified phone_e164 phone_verified        update sms_opted_out,
--                    timezone questionnaire sms_opted_out email_unsubscribed       email_unsubscribed
--                    display_name created_at
--   holdings         user_id symbol shares weight_pct account_type                 -
--   securities       symbol name                                                   -
--   watchlist        user_id symbol                                                -
--   briefs           user_id date title markdown sms_text items status             -
--                    review_status release_action (viewable briefs only, see policy)
--   ticker_digests   symbol date digest                                            -
--   conversations    id user_id channel started_on                                 insert; update channel
--                                                                                  (the ON CONFLICT no-op)
--   messages         conversation_id user_id role content created_at              insert
--   consents         -                                                             insert (append-only)
--   kb_chunks        all columns                                                   -
--
-- No functions are called directly (the pgvector operators and full-text functions are PUBLIC). Trigger
-- functions on these tables fire without an EXECUTE check, and foreign-key checks run as the table owner.
-- The knowledge-base ingest (deploy.sh step "kb", which deletes and inserts kb_chunks) keeps using the
-- admin DATABASE_URL: it is a one-off operator job, not the web-facing service.
--
-- Why not BYPASSRLS: every table above has RLS on. With BYPASSRLS the role would rely on grants alone;
-- instead it gets explicit column grants plus RLS policies scoped `to chat_service`. The chat code still
-- filters every query by user_id (RLS cannot know which user a request is for, because the service has no
-- user JWT), but the database now also refuses tables and columns chat never needs (llm_usage, invites,
-- deliveries, consents reads, raw research data, briefs that did not pass review, ...).
--
-- The role is created without a password, so it cannot sign in until the founder sets one in the SQL
-- Editor (docs/runbooks/founder-setup-values.md#security-hardening-2026-10-05). Safe to re-run.
--
-- No role is granted membership in chat_service (not anon, authenticated, authenticator, or postgres beyond
-- the ADMIN option Postgres gives its creator), so nothing can SET ROLE to it; it is reachable only by
-- signing in with its password. Day-to-day nothing needs SET ROLE. To try a query as chat_service in the
-- SQL Editor: begin; grant chat_service to current_user with set true, inherit false;
-- set local role chat_service; <query>; rollback;

do $$
begin
  if not exists (select 1 from pg_roles where rolname = 'chat_service') then
    create role chat_service with login noinherit nosuperuser nocreatedb nocreaterole nobypassrls;
  end if;
end $$;

-- Only attributes a non-superuser admin (the SQL Editor's `postgres`) may change; create sets the rest.
alter role chat_service with login noinherit;
-- Chat queries are single-row lookups and small KB searches; a runaway query is a bug, not a workload.
alter role chat_service set statement_timeout = '30s';
alter role chat_service set idle_in_transaction_session_timeout = '60s';

grant usage on schema public to chat_service;

-- Start from nothing on every table, so re-running after a column change never leaves an old grant.
revoke all on table
  public.profiles, public.holdings, public.securities, public.watchlist, public.briefs,
  public.ticker_digests, public.conversations, public.messages, public.consents, public.kb_chunks
from chat_service;

grant select (user_id, email, email_verified, phone_e164, phone_verified, timezone, questionnaire,
              sms_opted_out, email_unsubscribed, display_name, created_at)
  on public.profiles to chat_service;
grant update (sms_opted_out, email_unsubscribed) on public.profiles to chat_service;

grant select (user_id, symbol, shares, weight_pct, account_type) on public.holdings to chat_service;
grant select (symbol, name) on public.securities to chat_service;
grant select (user_id, symbol) on public.watchlist to chat_service;
grant select (user_id, date, title, markdown, sms_text, items, status, review_status, release_action)
  on public.briefs to chat_service;
grant select (symbol, date, digest) on public.ticker_digests to chat_service;

grant select (id, user_id, channel, started_on) on public.conversations to chat_service;
grant insert (user_id, channel, started_on) on public.conversations to chat_service;
grant update (channel) on public.conversations to chat_service;

grant select (conversation_id, user_id, role, content, created_at) on public.messages to chat_service;
grant insert (conversation_id, user_id, role, content, content_blocks, model, input_tokens, output_tokens)
  on public.messages to chat_service;

grant insert (user_id, type, consent_text, version, ip, user_agent, channel_address)
  on public.consents to chat_service;

grant select on public.kb_chunks to chat_service;

-- RLS policies for chat_service. drop + create keeps this re-runnable.
drop policy if exists chat_service_select on public.profiles;
create policy chat_service_select on public.profiles for select to chat_service using (true);
drop policy if exists chat_service_update on public.profiles;
create policy chat_service_update on public.profiles for update to chat_service using (true) with check (true);

drop policy if exists chat_service_select on public.holdings;
create policy chat_service_select on public.holdings for select to chat_service using (true);
drop policy if exists chat_service_select on public.securities;
create policy chat_service_select on public.securities for select to chat_service using (true);
drop policy if exists chat_service_select on public.watchlist;
create policy chat_service_select on public.watchlist for select to chat_service using (true);

-- Same review gate as CONTRACTS #brief-release and db.get_brief: unreviewed or held briefs stay invisible
-- to chat even if a query forgets the filter.
drop policy if exists chat_service_select on public.briefs;
create policy chat_service_select on public.briefs for select to chat_service using (
  status in ('ready', 'delivered')
  and (review_status in ('passed', 'rewritten') or (review_status = 'flagged' and release_action = 'release'))
);

drop policy if exists chat_service_select on public.ticker_digests;
create policy chat_service_select on public.ticker_digests for select to chat_service using (true);

drop policy if exists chat_service_select on public.conversations;
create policy chat_service_select on public.conversations for select to chat_service using (true);
drop policy if exists chat_service_insert on public.conversations;
create policy chat_service_insert on public.conversations for insert to chat_service with check (true);
drop policy if exists chat_service_update on public.conversations;
create policy chat_service_update on public.conversations for update to chat_service using (true) with check (true);

drop policy if exists chat_service_select on public.messages;
create policy chat_service_select on public.messages for select to chat_service using (true);
drop policy if exists chat_service_insert on public.messages;
create policy chat_service_insert on public.messages for insert to chat_service with check (true);

drop policy if exists chat_service_insert on public.consents;
create policy chat_service_insert on public.consents for insert to chat_service with check (true);

drop policy if exists chat_service_select on public.kb_chunks;
create policy chat_service_select on public.kb_chunks for select to chat_service using (true);
