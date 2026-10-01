-- Supabase security advisor fixes (2026-10-01).
--
-- 1. Trigger functions are SECURITY DEFINER and live in the exposed `public` schema, so the advisor reports
--    them as callable through /rest/v1/rpc. Postgres refuses to run a trigger function outside a trigger,
--    so this was not exploitable, but nobody needs EXECUTE on them: triggers fire without checking it.
-- 2. set_updated_at had no fixed search_path.
--
-- Accepted, not changed: `vector` and `pg_trgm` stay in `public` (moving them would change column types
-- and operator lookups used by the chat service), and the service-role-only tables keep RLS on with no
-- policies, which denies anon and authenticated by design.

revoke execute on function public.handle_new_user()    from public, anon, authenticated;
revoke execute on function public.require_invite()     from public, anon, authenticated;
revoke execute on function public.accept_invite()      from public, anon, authenticated;
revoke execute on function public.sync_profile_email() from public, anon, authenticated;
revoke execute on function public.profiles_guard_columns() from public, anon, authenticated;
revoke execute on function public.consents_set_user_hash() from public, anon, authenticated;
revoke execute on function public.set_updated_at()     from public, anon, authenticated;

alter function public.set_updated_at() set search_path = '';
