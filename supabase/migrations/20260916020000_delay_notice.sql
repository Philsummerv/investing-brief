-- Investing Brief: storage for the O1 "delayed for a quality check" notice
-- Author: Architect, 2026-09-16. PO follow-up F2 (docs/po-validation.md), PRD Story 4.4 AC5,
-- CONTRACTS.md#brief-release.
--
-- Design: a separate `delay_notices` table rather than a `deliveries.kind` column. The deliverer's
-- "already sent" guard reads `deliveries` for the brief; keeping notices out of that table means a
-- notice can never be mistaken for a brief send, so a later Release always sends the brief, and no
-- existing query needs a new filter. `briefs.delay_notice_sent_at` is an informational marker for
-- /admin and the archive; `delay_notices` is the source of truth.
--
-- Exactly once per user, day, and channel (claim before send):
--   1. insert ... status 'queued' on conflict (user_id, notice_date, channel) where status <> 'failed'
--      do nothing returning id   -> no row returned means already claimed or sent: skip
--   2. send (Resend idempotency key brief-<brief_id>-delay-email)
--   3. update status 'sent', provider_id, sent_at; set briefs.delay_notice_sent_at if still null
--      on a send error: update status 'failed', error  -> frees the slot for a retry on a later tick
-- A crash between 1 and 3 leaves 'queued', which blocks further notices for that day (fails closed:
-- no notice rather than two). The watchdog alerts on 'queued' rows older than 15 minutes.

create table public.delay_notices (
  id          uuid primary key default gen_random_uuid(),
  created_at  timestamptz not null default now(),
  user_id     uuid not null references auth.users(id) on delete cascade,
  notice_date date not null,                     -- the brief date (user-local calendar date)
  -- Null only for future reasons with no brief row (see reason below).
  brief_id    uuid references public.briefs(id) on delete set null,
  -- P1 default: notices only for flagged briefs. When the founder decides P1, extend with
  --   alter table public.delay_notices drop constraint delay_notices_reason_check;
  --   alter table public.delay_notices add constraint delay_notices_reason_check
  --     check (reason in ('flagged', 'unreviewed', 'not_composed'));
  -- and update the deliverer's eligibility rule. No other schema change is needed.
  reason      text not null default 'flagged' check (reason in ('flagged')),
  channel     text not null check (channel in ('email', 'sms')),
  variant     text not null check (variant in ('before_noon', 'after_noon')),  -- which copy was sent
  status      text not null default 'queued'
              check (status in ('queued', 'sent', 'failed', 'delivered', 'bounced', 'complained')),
  provider_id text,
  error       text,
  sent_at     timestamptz,
  constraint delay_notices_flagged_has_brief check (reason <> 'flagged' or brief_id is not null)
);

-- A user never gets two notices for the same day on the same channel. Failed attempts don't hold the slot.
create unique index delay_notices_once_idx on public.delay_notices (user_id, notice_date, channel)
  where status <> 'failed';
create index delay_notices_provider_idx on public.delay_notices (provider_id) where provider_id is not null;
create index delay_notices_brief_idx on public.delay_notices (brief_id);

alter table public.briefs add column if not exists delay_notice_sent_at timestamptz;

-- Service role only (the deliverer and the email-events webhook).
alter table public.delay_notices enable row level security;
revoke all on table public.delay_notices from anon, authenticated;
