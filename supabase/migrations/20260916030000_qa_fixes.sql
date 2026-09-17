-- Investing Brief: schema fixes from QA (docs/qa/assessments/qa-summary-2026-09-16.md)
-- Author: Architect, 2026-09-16. See CONTRACTS.md #brief-release and the SMS opt-out conventions,
-- architecture.md §9 and §16.
--
-- 1. Briefs RLS: the init policy "own briefs read" let a user read their own flagged, pending, or
--    discarded brief content directly through PostgREST, bypassing the O1 review gate. Users may now
--    select only viewable briefs (same rule as the deliverer and web `isBriefViewable`). The archive and
--    dashboard get per-day metadata, with no content, from `brief_day_states()`.
-- 2. SMS-001: a STOP (or START) from a number with no profile must still be recorded (CONTRACTS C14).
--    Consents may now have no user and no user_hash, but only for SMS keyword types with a channel_address.

-- ---------------------------------------------------------------------------
-- 1. Briefs: row access only for viewable briefs
-- ---------------------------------------------------------------------------
drop policy if exists "own briefs read" on public.briefs;
create policy "own viewable briefs read" on public.briefs for select
  using (
    auth.uid() = user_id
    and status in ('ready', 'delivered')
    and (
      review_status in ('passed', 'rewritten')
      or (review_status = 'flagged' and release_action = 'release')
    )
  );

-- Metadata for every brief day of the calling user (including held and in-review days), never content.
-- The web app derives its day state (available / held / pending / none) from these columns with
-- lib/brief-state.ts, then loads content through the table, where RLS only returns viewable rows.
create or replace function public.brief_day_states(p_from date, p_to date)
returns table (
  id                   uuid,
  date                 date,
  status               text,
  review_status        text,
  release_action       text,
  delay_notice_sent_at timestamptz
)
language sql stable security definer set search_path = '' as $$
  select b.id, b.date, b.status, b.review_status, b.release_action, b.delay_notice_sent_at
    from public.briefs b
   where b.user_id = auth.uid()
     and p_from is not null and p_to is not null
     and b.date between p_from and p_to
     and p_to - p_from <= 400
   order by b.date desc
$$;

revoke all on function public.brief_day_states(date, date) from public, anon;
grant execute on function public.brief_day_states(date, date) to authenticated, service_role;

-- ---------------------------------------------------------------------------
-- 2. SMS-001: opt-out/opt-in consents for numbers with no account
-- ---------------------------------------------------------------------------
-- Allowed subjects:
--   user_id set (user_hash filled by trigger)                                  normal consent
--   user_id null, user_hash set                                                account deleted (C12)
--   user_id null, user_hash null, type sms_opt_out|sms_opt_in, channel_address  number with no account
alter table public.consents alter column user_hash drop not null;
alter table public.consents drop constraint if exists consents_subject_check;
alter table public.consents add constraint consents_subject_check check (
  user_hash is not null
  or (user_id is null and type in ('sms_opt_out', 'sms_opt_in') and channel_address is not null)
);

-- The trigger already sets user_hash only when user_id is present. Re-created here unchanged in behavior,
-- with a comment, so the no-account case is explicit.
create or replace function public.consents_set_user_hash() returns trigger
language plpgsql set search_path = '' as $$
begin
  if new.user_id is not null then
    new.user_hash := encode(sha256(convert_to(new.user_id::text, 'UTF8')), 'hex');
  end if;
  -- user_id null: user_hash stays as given (null for a no-account SMS keyword); consents_subject_check decides.
  return new;
end $$;

-- Latest SMS consent event per number, for "does a prior STOP still apply to this number?"
drop index if exists public.consents_channel_address_idx;
create index if not exists consents_channel_address_created_idx
  on public.consents (channel_address, created_at desc)
  where channel_address is not null;

-- True when the most recent SMS consent event for this E.164 number, from any account or none, is an
-- opt-out. A later web `sms` consent (recorded after phone OTP) or a START (`sms_opt_in`) clears it.
-- Service role only: it reveals history about a number, not about the caller.
create or replace function public.sms_number_opted_out(p_phone text) returns boolean
language sql stable security definer set search_path = '' as $$
  select coalesce((
    select c.type = 'sms_opt_out'
      from public.consents c
     where c.channel_address = p_phone
       and c.type in ('sms', 'sms_opt_in', 'sms_opt_out')
     order by c.created_at desc, c.id desc
     limit 1
  ), false)
$$;

revoke all on function public.sms_number_opted_out(text) from public, anon, authenticated;
grant execute on function public.sms_number_opted_out(text) to service_role;
