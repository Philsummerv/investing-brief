-- QA L1 (pre-invite security): signed-in users could read every ticker digest, which showed what other users
-- hold and the licensed Finnhub fundamentals for any symbol. Additive and safe to re-run.
--
-- Nothing in apps/web reads the digest tables today; the Python services use the service role, which bypasses
-- RLS. So this changes no current read path. A signed-in user may now read a ticker digest only for a symbol in
-- their own holdings or watchlist (kept for the planned research-history page, Epic 8).
--
-- market_digests stays readable by signed-in users: one shared row per day, no per-user data, and the same market
-- overview every brief already shows. sector_digests is already service role only (20261001010000).
-- docs/CONTRACTS.md#digest-access

drop policy if exists "ticker digests read" on public.ticker_digests;
drop policy if exists "own ticker digests read" on public.ticker_digests;
create policy "own ticker digests read" on public.ticker_digests for select to authenticated using (
  exists (
    select 1 from public.holdings h
     where h.user_id = (select auth.uid()) and h.symbol = ticker_digests.symbol
  )
  or exists (
    select 1 from public.watchlist w
     where w.user_id = (select auth.uid()) and w.symbol = ticker_digests.symbol
  )
);

-- Defense in depth: the digest tables are read-only to the API roles, and anon gets nothing.
revoke all on table public.ticker_digests, public.market_digests from anon;
revoke insert, update, delete, truncate, references, trigger on table public.ticker_digests, public.market_digests
  from authenticated;
grant select on table public.ticker_digests, public.market_digests to authenticated;
