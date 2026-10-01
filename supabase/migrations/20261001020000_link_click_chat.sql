-- PRD v0.5 (F8, FR45), Story 4.11: the teaser email's "Ask a question in chat" link is a signed /r/ link with
-- kind 'chat' (docs/CONTRACTS.md#engagement, "Architect to confirm"). Additive only.
alter table public.link_clicks drop constraint if exists link_clicks_kind_check;
alter table public.link_clicks add constraint link_clicks_kind_check check (
  kind in ('source', 'brief', 'report_issue', 'survey', 'chat', 'archive_view')
);
