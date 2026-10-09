# Founder setup: every value you need

Last updated 2026-10-05. One list of every key, password and setting for the founder-only setup: where each one comes from, and where it goes.

**Never paste a 🔒 value into chat, a commit, or this file.** Keep 🔒 values in a password manager or a private note. You type them only into Vercel's settings page and into the env file in Google Cloud Shell. Values marked 🌐 are not secret.

## 1. Values you collect

| # | Value | 🔒/🌐 | Where to get it | Goes into | Status |
|---|---|---|---|---|---|
| 1 | Finnhub API key | 🔒 | finnhub.io dashboard (free plan: personal use only) | Google Cloud | ✅ have it |
| 2 | FRED API key | 🔒 | fredaccount.stlouisfed.org → API Keys | Google Cloud | ✅ have it |
| 3 | Resend API key | 🔒 | resend.com → API Keys → "Sending access" (shown once) | Google Cloud | ✅ have it |
| 4 | Supabase Session pooler string | 🔒 | Supabase → Connect → "Direct" tab → Method: **Session pooler**. Replace `[YOUR-PASSWORD]` with the database password | Google Cloud | ✅ have it |
| 5 | Supabase secret key | 🔒 | Supabase → Project Settings → API Keys → **secret** (`sb_secret_…`), or `service_role` on the older screen | Vercel | ✅ in Vercel |
| 6 | `UNSUBSCRIBE_SIGNING_SECRET` | 🔒 | Make it in Cloud Shell (command below) | **Both** (must match) | ✅ made |
| 7 | `LINK_SIGNING_SECRET` | 🔒 | Make it in Cloud Shell (command below) | Google Cloud (Vercel later) | ✅ made |
| 8 | `CHAT_SERVICE_SHARED_SECRET` | 🔒 | Make it in Cloud Shell (command below) | **Both** (must match) | ✅ made |
| 9 | Website address | 🌐 | `https://investing-brief.vercel.app` | Both | ✅ live |
| 10 | Chat service address | 🌐 | Printed by the Google Cloud deploy | Vercel | ⬜ (after deploy) |
| 11 | `PASSWORD_RECOVERY_SECRET` | 🔒 | Make it in Cloud Shell: `openssl rand -hex 32` | Vercel only | ⬜ optional (until then the website reuses #6) |

Make values 6–8 in Cloud Shell:

```bash
for n in UNSUBSCRIBE_SIGNING_SECRET LINK_SIGNING_SECRET CHAT_SERVICE_SHARED_SECRET; do echo "$n=$(openssl rand -hex 32)"; done
```

**Not needed:**
- **Anthropic API key:** Workload Identity Federation replaces it (section 4).
- **Twilio:** SMS is off.
- **Postmark:** emails are one-way.

## 2. Vercel (the website)

Vercel → Add New → Project → import `Philsummerv/investing-brief`.
- **Project name:** something neutral (e.g. `ib-web`), since it becomes part of the public address.
- **Root Directory:** `apps/web`

| Name | Value |
|---|---|
| `NEXT_PUBLIC_SUPABASE_URL` | 🌐 `https://bbkogtkpcmkqgdvbyqme.supabase.co` |
| `NEXT_PUBLIC_SUPABASE_ANON_KEY` | 🌐 `sb_publishable_P0Ea6qxpq_14QmmtTYuPng_iBYGv68l` |
| `SUPABASE_SERVICE_ROLE_KEY` | 🔒 #5 |
| `UNSUBSCRIBE_SIGNING_SECRET` | 🔒 #6 |
| `PASSWORD_RECOVERY_SECRET` | 🔒 #11. Optional; signs the "came from a reset link" cookie. Add it, then redeploy |
| `CHAT_SERVICE_SHARED_SECRET` | 🔒 #8 |
| `NEXT_PUBLIC_PERSONALIZATION_MODE` | `format_only` |
| `NEXT_PUBLIC_SMS_ENABLED` | `false` |
| `BETA_MAX_USERS` | `25` |
| `APP_BASE_URL` | #9. Add after the first deploy, then redeploy |
| `CHAT_SERVICE_URL` | #10. Add after the Google Cloud deploy, then redeploy |

Supabase's own screen calls the public key `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`. Our app reads it as `NEXT_PUBLIC_SUPABASE_ANON_KEY`, so use our name.

## 3. Google Cloud (research jobs and chat service)

In Cloud Shell, the settings live in a private file, `~/investing-brief/.env.production`. It is never committed (`git check-ignore` confirms it).

**Never put a comment at the end of a line.** `deploy.sh` reads everything after `=` as the value, so `KEY=   # note` would upload "# note" as the value. Comments must be on their own lines.

**How it was filled in (2026-10-02).** Pasting long blocks into Cloud Shell can drop lines, so use these instead:

1. **Non-secret settings, one line.** Run `printf '%s
' 'APP_BASE_URL=…' 'EMAIL_FROM="Daily Brief <onboarding@resend.dev>"' … > .env.production` with the values below.
2. **Secrets, asked for one at a time, hidden as you paste:**
   `for k in FINNHUB_API_KEY FRED_API_KEY RESEND_API_KEY UNSUBSCRIBE_SIGNING_SECRET CHAT_SERVICE_SHARED_SECRET; do read -rsp "Paste $k and press Enter: " v; echo; printf '%s=%s
' "$k" "$v" >> .env.production; done`
3. **Database string, built for you.** You paste only the database password:
   `read -rsp "DB password: " P; echo; printf 'DATABASE_URL=postgresql://postgres.bbkogtkpcmkqgdvbyqme:%s@aws-0-us-east-1.pooler.supabase.com:5432/postgres
' "$P" >> .env.production; unset P`
   Supabase shows the password only once, when you generate it; the `[YOUR-PASSWORD]` in its sample string is a placeholder, not your password. After a password reset, the pooler can take a minute to accept the new one.
4. **Check without revealing anything:**
   - lengths: `awk -F= '/^[A-Z_]+=/{print $1, length(substr($0,index($0,"=")+1))}' .env.production`
   - Finnhub key: `curl -s -o /dev/null -w '%{http_code}' "https://finnhub.io/api/v1/quote?symbol=AAPL&token=…"` should return 200
   - database: `psql "$(grep '^DATABASE_URL=' .env.production | cut -d= -f2-)" -tAc "select 1"` should print 1

The keys the file holds:

```bash
# secrets (deploy.sh moves these into Secret Manager)
DATABASE_URL=
FINNHUB_API_KEY=
FRED_API_KEY=
RESEND_API_KEY=
UNSUBSCRIBE_SIGNING_SECRET=
CHAT_SERVICE_SHARED_SECRET=
# settings
APP_BASE_URL=https://investing-brief.vercel.app
EMAIL_FROM="Daily Brief <onboarding@resend.dev>"
EMAIL_PHYSICAL_ADDRESS=
SEC_USER_AGENT="Personal research tool psommerville3@gmail.com"
ADMIN_ALERT_EMAIL=psommerville3@gmail.com
LLM_DAILY_BUDGET_USD=10
PIPELINE_ENABLED=true
PERSONALIZATION_MODE=format_only
SMS_ENABLED=false
LINK_TRACKING_ENABLED=false
# Workload Identity Federation (Claude login without an API key)
ANTHROPIC_FEDERATION_RULE_ID=fdrl_01XkLK5bY1VDs8knda8tXR7E
ANTHROPIC_ORGANIZATION_ID=c5fba9eb-bd6f-4398-8a71-47b7382ff21f
ANTHROPIC_SERVICE_ACCOUNT_ID=svac_01TL9YuDizXcJqX5jqtjpcZ3
ANTHROPIC_WORKSPACE_ID=wrkspc_01L6pjSM2VeN3PasDhs56E5Z
```

**Left out on purpose:**
- `ANTHROPIC_API_KEY`: a key would override Workload Identity, so `deploy.sh` never uploads it anyway.
- `LINK_SIGNING_SECRET`: not needed while `LINK_TRACKING_ENABLED=false`, until Story 4.6.

**Run the deploy:**

```bash
export PROJECT_ID=project-ea119fba-1990-47ed-84c REGION=us-east1 ALERT_EMAIL=psommerville3@gmail.com
ENV_FILE=.env.production bash infra/deploy.sh
```

After the deploy, each service's log should say `claude auth: workload identity`. If Claude sign-in fails later, the morning run doesn't crash: affected tickers get reduced-coverage summaries, and the error shows in the job logs.

If the logs show `web_search dropped crawler-blocked domains: <sites>`, those news sites block Claude's web search. The run retries without them and carries on. Prune them: add them to `CRAWLER_BLOCKED_DOMAINS` in `services/research/research/config.py` to stop the extra retry. Expect this for some of the seven sources added 2026-10-04.

**AI models:** brief writing uses the cheaper `claude-haiku-4-5`; research and the compliance check stay on `claude-sonnet-5`. To switch brief writing back, add `MODEL_COMPOSER=claude-sonnet-5` to `.env.production` and run `bash infra/deploy.sh jobs`.

**Batch or instant:** research goes to Anthropic's half-price batch service first and switches to instant calls for anything not back by 04:25 (sector) / 05:15 (stocks). The logs say which was used (`llm mode stage=...`). To use instant calls only, add `RESEARCH_BATCH_ENABLED=false` to `.env.production` and run `bash infra/deploy.sh jobs`.

**Research cost:** testing mode (`RESEARCH_COST_MODE=lean`, fewer web searches) and the "no repeated news" filter are on. To go back to full quality, see `pause-resume-shutdown.md`, "Switch back to full quality".

## 4. Already done

- **Supabase:** tables, security fixes and the starter ticker list.
- **Google Cloud project:** project `project-ea119fba-1990-47ed-84c`, with services enabled, the image registry, and the `ib-runtime` and `ib-scheduler` accounts. Budget alerts are set at $10 and $20. The trial ends 2026-12-30.
- **Claude Console Workload Identity:** rule `gcp-ib-runtime` → service account `investing-brief-runtime`, Default workspace. Tested 2026-10-01.
- **Clean-up:** remove your temporary "act as ib-runtime" permission if you haven't yet:
  `gcloud iam service-accounts remove-iam-policy-binding ib-runtime@project-ea119fba-1990-47ed-84c.iam.gserviceaccount.com --member user:psommerville3@gmail.com --role roles/iam.serviceAccountTokenCreator`

## 5. Website: done 2026-10-01

- **Vercel:** live at https://investing-brief.vercel.app with all 9 settings (Production).
- **Supabase Auth URL configuration:** Site URL and redirect set to the Vercel address.
- **Founder account:** created with a one-time invite (`select public.create_invite('<email>', 14, 'founder');` in the SQL Editor) and email confirmed.

## 6. Status and still to do

**Checkpoint `checkpoint-2026-10-03-live` (2026-10-03):** everything under "Done" is live.

Done:
- ✅ Website on Vercel with the v2 redesign: https://investing-brief.vercel.app (`CHAT_SERVICE_URL` set).
- ✅ Google Cloud deploy, 2026-10-03 00:18 UTC (image tag `20261003-001816`):
  - chat service at https://chat-qf4ckcogha-ue.a.run.app, logged in to Claude by Workload Identity (log line `claude auth: workload identity`);
  - the 4 research jobs, the weekday schedule and the failure alerts.
  - Health check: `GET /health` (Cloud Run answers `/healthz` itself with 404).
- ✅ Live database at migration `20261003000000`; the security advisor is clean apart from accepted items.
- ✅ Founder account created and confirmed.

Still to do:
1. **Full ticker list:** in Cloud Shell, load the venv, export `DATABASE_URL`, `FINNHUB_API_KEY` and `SEC_USER_AGENT` from `.env.production`, then run `python scripts/seed_securities.py --dry-run` followed by the real run.
2. **Holdings:** add your real holdings on the website.
3. **First brief:** run the four research jobs once by hand. Manual reruns after the soft deadlines need `--ignore-deadlines`.
4. **Before inviting anyone:** PRD Story 6.4 AC6 lists every gate.

## 7. Password reset: Supabase dashboard steps (2026-10-05)

"Forgot password?" sends Supabase's "Reset Password" email. Two settings make its link land on our "Set a new password" page:

1. **Supabase → Authentication → URL Configuration → Redirect URLs:** make sure `https://investing-brief.vercel.app/auth/confirm` is allowed. A wildcard such as `https://investing-brief.vercel.app/**` also works. Without it, Supabase sends people to the Site URL instead.
2. **Supabase → Authentication → Email Templates → Reset Password:** change the link to

   ```
   {{ .SiteURL }}/auth/confirm?token_hash={{ .TokenHash }}&type=recovery&next=/account/reset-password
   ```

   Keep the rest of the email as you like. This form works even when the email is opened on a different phone or computer than the one that asked for it. The default link (`{{ .ConfirmationURL }}`) also works, but only in the same browser that requested the reset.

Then test it once: log out, choose "Forgot password?", enter your email, open the email's link, set a new password, and check that the dashboard says "Your password has been updated." Signed in, Settings → Account → "Change password" opens the same page.

**Before inviting people (QA L3):** check Supabase → Authentication → **Rate Limits** (how many reset and sign-in emails an address or IP can trigger per hour; the defaults are fine for a handful of friends). Before any public sign-up, turn on **CAPTCHA** (Supabase → Authentication → Bot and Abuse Protection, with hCaptcha or Cloudflare Turnstile); the app needs a small change to send the CAPTCHA token, so ask for it when you get there.

