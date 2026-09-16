# Investing Brief — web app

Next.js (App Router) + Supabase. Signup, holdings onboarding (search + broker CSV import), questionnaire,
dashboard, brief archive, web chat proxy, settings, unsubscribe, and legal pages.

Shared shapes and conventions live in [`docs/CONTRACTS.md`](../../docs/CONTRACTS.md); the schema is in
[`supabase/migrations`](../../supabase/migrations). `src/lib/database.types.ts` is hand-written from the migration —
keep it in sync.

## Setup

```bash
cp .env.local.example .env.local   # fill in Supabase keys, chat service URL/secret, unsubscribe secret
npm install
npm run dev
```

## Scripts

| Command | What it does |
| --- | --- |
| `npm run dev` / `npm run build` | Uses `--webpack`: native SWC/Turbopack binaries are blocked by Application Control on the dev machine. Drop the flag where native bindings load (e.g. Vercel). |
| `npm run lint` | ESLint |
| `npm test` | Vitest unit tests (CSV parser, questionnaire schema/risk score, delivery prefs, unsubscribe token) |
| `npm run test:e2e` | Playwright signup → holdings → questionnaire flow. Needs a live Supabase; see `playwright.config.ts`. |

## Layout

- `src/proxy.ts` — session refresh + route protection (Next 16 "proxy", formerly middleware)
- `src/lib/supabase/` — browser, server (RLS) and service-role (`server-only`) clients
- `src/lib/actions/` — server actions for holdings, questionnaire/delivery and notification consents
- `src/lib/unsubscribe.ts` — `signUnsubscribeToken(userId)` / `verifyUnsubscribeToken(token)`
- `src/app/api/chat` — authenticated proxy to `${CHAT_SERVICE_URL}/chat`
- `src/app/unsubscribe` + `src/app/api/unsubscribe` — email footer link opens a confirmation page (GET changes
  nothing); `POST /api/unsubscribe` verifies the HMAC token and acts (form field, or RFC 8058 one-click)
- `src/app/(auth)/actions.ts` + `src/lib/invites.ts` — invite-only signup (`/signup?invite=<token>`): friendly
  pre-check with the service role (sha256 token hash, open/unexpired/unrevoked, optional email binding,
  `BETA_MAX_USERS`), then `signUp` with `options.data.invite_token`; the `auth.users` trigger is the real gate.
  E2E creates its invite with `rpc("create_invite")`.
- `src/lib/brief-state.ts` — which brief content may be shown (never flagged/discarded content) and the
  archive/dashboard day states (quiet, held, market closed, first brief)
- `src/lib/flags.ts` — `NEXT_PUBLIC_PERSONALIZATION_MODE` (`format_only` default / `goal_aware`) and
  `NEXT_PUBLIC_SMS_ENABLED` (`false` default). Both are inlined at build time, so rebuild after changing them.
