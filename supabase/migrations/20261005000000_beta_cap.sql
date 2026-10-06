-- Beta cap in the database (security review 2026-10-05). Additive and safe to re-run.
--
-- BETA_MAX_USERS was only checked by the web signup action, so anyone calling Supabase Auth directly with a valid
-- invite could sign up past the cap. The invite trigger on auth.users now also refuses a signup once the number of
-- accounts (profiles, the same count the web uses) has reached the cap.
--
-- SQL can't read Vercel env vars, so the cap lives in a one-row settings table. Keep it equal to BETA_MAX_USERS:
--   update public.beta_settings set max_users = 25;
-- docs/CONTRACTS.md#beta-access

create table if not exists public.beta_settings (
  id         boolean primary key default true check (id),   -- at most one row
  max_users  int not null default 25 check (max_users > 0),
  updated_at timestamptz not null default now()
);
insert into public.beta_settings (id) values (true) on conflict (id) do nothing;

-- Service role only (RLS on, no policies), like the other ops tables.
alter table public.beta_settings enable row level security;
revoke all on table public.beta_settings from anon, authenticated;

-- Same as 20260916010000_beta_ops.sql, plus the cap check before the invite is claimed. The advisory lock makes
-- concurrent signups take turns, so two of them can't both see room for one more account.
create or replace function public.require_invite() returns trigger
language plpgsql security definer set search_path = '' as $$
declare
  v_token text := nullif(btrim(coalesce(new.raw_user_meta_data ->> 'invite_token', '')), '');
  v_id    uuid;
  v_max   int;
begin
  new.raw_user_meta_data := coalesce(new.raw_user_meta_data, '{}'::jsonb) - 'invite_token';

  perform pg_advisory_xact_lock(hashtext('public.beta_settings.max_users'));
  select s.max_users into v_max from public.beta_settings s where s.id;
  if v_max is not null and (select count(*) from public.profiles) >= v_max then
    raise exception 'beta is full' using errcode = 'P0001';
  end if;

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

revoke execute on function public.require_invite() from public, anon, authenticated;
