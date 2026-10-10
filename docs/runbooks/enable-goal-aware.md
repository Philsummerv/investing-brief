# Turning on a lawyer-gated feature: goal-based briefs or Market commentary

> Story 6.4 AC3 and AC5 (PRD NFR3, FR44). Both features stay off until a securities lawyer signs the matching
> line in `docs/launch-checklist.md`. Nothing in this page is needed for launch; both can stay off forever.

## A. Goal-based briefs and chat (`goal_aware`)

**Before you start:** item 5 of `docs/launch-checklist.md` ("Securities lawyer: goal-based briefs") is signed
with a date. If it isn't, stop.

1. Add a line to the change log at the bottom of `docs/CONTRACTS.md`: the date, "PERSONALIZATION_MODE set to
   goal_aware", and "counsel sign-off <date>, docs/launch-checklist.md item 5".
2. In Cloud Shell, edit `.env.production`: set `PERSONALIZATION_MODE=goal_aware` (used by the research jobs and
   the chat service).
3. In Vercel (Production), set `NEXT_PUBLIC_PERSONALIZATION_MODE=goal_aware`. The website reads it when it is
   built, so redeploy the website afterwards.
4. In Cloud Shell: `ENV_FILE=.env.production bash infra/deploy.sh jobs chat`.
5. Check:
   - the questionnaire now shows the goal, time-horizon, and risk questions;
   - the next brief's writer prompt includes goals (look at a dry run: `python -m research.run --stage all
     --dry-run --no-batch --user <your id> --out out`);
   - the chat answers "how does today's news relate to my goals?" with goal framing.

**Undo:** set both values back to `format_only`, redeploy both (steps 3 and 4), and add a change-log line. Goal
answers already saved stay in the database but are ignored.

## B. Market commentary (`COMMENTARY_SECTION_ENABLED`)

**Before you start:** item 4 of `docs/launch-checklist.md` ("Securities lawyer: Market commentary") is signed
with a date, and the market-data license (item 9) covers analyst rating changes.

1. Add a change-log line to `docs/CONTRACTS.md`: the date, "COMMENTARY_SECTION_ENABLED=true", and the sign-off.
2. In Cloud Shell `.env.production`: `COMMENTARY_SECTION_ENABLED=true`. In Vercel (Production): the same
   variable, then redeploy the website.
3. In Cloud Shell: `ENV_FILE=.env.production bash infra/deploy.sh jobs chat`.
4. Check the next brief: the Market commentary section shows attributed items instead of "This part of the brief
   is coming soon." Commentary costs extra AI money; watch the daily cost for a week.

**Undo:** set it back to `false` in both places and redeploy. Every reader sees "coming soon" again.

## Not built yet
Story 6.4 also asks for an automatic guard: `infra/deploy.sh` and the website build refuse `goal_aware` unless
`GOAL_AWARE_SIGNED_OFF=YYYY-MM-DD` is also set. Until that exists, the checklist line is the only guard.
