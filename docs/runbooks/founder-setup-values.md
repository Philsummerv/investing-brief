# Founder setup: every value you need

Last updated 2026-10-01. One list of every key, password and setting for the founder-only setup: where each one comes from, and where it goes.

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

**Batch or instant:** research goes to Anthropic's half-price batch service first and switches to instant calls for anything not back by 05:05 (sector) / 05:20 (stocks). The logs say which was used (`llm mode stage=...`). To use instant calls only, add `RESEARCH_BATCH_ENABLED=false` to `.env.production` and run `bash infra/deploy.sh jobs`.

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
- ✅ Live database at migration `20261003000000` (`20261005010000`, the chat login, is pending: section 8); the security advisor is clean apart from accepted items.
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


## 8. Security hardening 2026-10-05 {#security-hardening-2026-10-05}

What changes, in plain English:

- **The chat service gets its own, limited database login (`chat_service`).** Until now it signed in as `postgres`, the master login that can read and change everything. The new login can read only what chat shows (profiles, holdings, briefs that passed review, digests, the knowledge base) and write only chat messages, opt-out flags and consent records. It cannot read the AI cost log, invites, deliveries, or anyone's consent history, and it cannot delete anything.
- **Google Cloud permissions get narrower.** `ib-runtime` can read only the secrets the jobs and chat actually use (one permission per secret, instead of "every secret in the project"), and `ib-scheduler` can start only the four research jobs (instead of "anything in Cloud Run").
- **Chat stays on the `ib-runtime` account for now.** `deploy.sh` also creates an `ib-chat` account that can read only chat's secrets, but chat signs in to Claude through the Claude Console rule `gcp-ib-runtime`, which is tied to `ib-runtime`'s ID. Moving chat to `ib-chat` today would break chat's Claude login. The trade-off: while chat runs as `ib-runtime`, a break-in to the chat service could still fetch the jobs' secrets (including the master database password) through Google. The new database login still helps: chat itself never holds the master password any more. To finish the job later: add a second rule in Claude Console → Workload identity for `ib-chat@project-ea119fba-1990-47ed-84c.iam.gserviceaccount.com` (its numeric ID is shown by `gcloud iam service-accounts describe ib-chat@project-ea119fba-1990-47ed-84c.iam.gserviceaccount.com --format='value(uniqueId)'`), then deploy chat with `CHAT_RUN_AS=ib-chat ENV_FILE=.env.production bash infra/deploy.sh chat`.
- **The chat service no longer publishes its API map** (`/docs`, `/openapi.json` now return 404).
- **Old container images get cleaned up.** The image store (245 MB of a 0.5 GB free tier on 2026-10-05) now keeps the 5 newest versions of each image plus `latest`, and deletes the rest after 7 days. It never touches what's running, because every deploy uses the newest build. It turns on with the next `deploy.sh build` (step 4), or on its own with `gcloud artifacts repositories set-cleanup-policies investing-brief --location us-east1 --policy infra/artifact-cleanup-policy.json --no-dry-run`. Google applies it about once a day.
- **Python packages are locked with fingerprints** (`requirements.lock` in each service). A build fails instead of installing a package that changed. To update packages: `bash scripts/lock_python_deps.sh` (needs `pip install uv`).

Until you do the steps below, everything keeps working exactly as before.

**Steps, in order (Cloud Shell, in `~/investing-brief`, after `git pull`):**

1. **Create the login.** Open Supabase → SQL Editor, paste the contents of `supabase/migrations/20261005010000_chat_service_role.sql` (also saved as `.local/supabase-update-2026-10-05-chat.sql`), and run it. Safe to run twice.
2. **Make a password.** In Cloud Shell:
   ```bash
   CHAT_PW="$(openssl rand -hex 24)"; echo "$CHAT_PW"
   ```
   Copy it into the SQL Editor (never into a chat with Claude) and run:
   ```sql
   alter role chat_service with password 'PASTE-THE-PASSWORD-HERE';
   ```
3. **Add the connection string to `.env.production`** (same Cloud Shell session, so `$CHAT_PW` is still set):
   ```bash
   printf 'CHAT_DATABASE_URL=postgresql://chat_service.bbkogtkpcmkqgdvbyqme:%s@aws-0-us-east-1.pooler.supabase.com:5432/postgres\n' "$CHAT_PW" >> .env.production; unset CHAT_PW
   psql "$(grep '^CHAT_DATABASE_URL=' .env.production | cut -d= -f2-)" -tAc "select current_user"
   ```
   The check should print `chat_service`. (The pooler can take a minute to accept a new password.)
4. **Redeploy** (this also adds the narrow permissions):
   ```bash
   export PROJECT_ID=project-ea119fba-1990-47ed-84c REGION=us-east1
   ENV_FILE=.env.production bash infra/deploy.sh accounts build secrets chat jobs scheduler
   ```
   The chat step should print `(DATABASE_URL from secret CHAT_DATABASE_URL)`, and the build step `cleanup policy: keep 5 newest + latest per image, ...`. Then send a chat message on the website and check that it answers. If chat breaks, switch it back in one command and tell Claude what the logs say:
   `gcloud run services update chat --region us-east1 --update-secrets DATABASE_URL=DATABASE_URL:latest`
5. **Remove the old wide permissions** (only after step 4 worked):
   ```bash
   gcloud projects remove-iam-policy-binding project-ea119fba-1990-47ed-84c \
     --member serviceAccount:ib-runtime@project-ea119fba-1990-47ed-84c.iam.gserviceaccount.com \
     --role roles/secretmanager.secretAccessor --condition=None
   gcloud projects remove-iam-policy-binding project-ea119fba-1990-47ed-84c \
     --member serviceAccount:ib-scheduler@project-ea119fba-1990-47ed-84c.iam.gserviceaccount.com \
     --role roles/run.invoker --condition=None
   ```
   If either says the binding doesn't exist, it's already gone; that's fine.
6. **Check.**
   - The scheduler can still start a job: `gcloud scheduler jobs run research-deliver-every-15m --location us-east1`, then `gcloud run jobs executions list --job research-deliver --region us-east1 --limit 1` should show a new run from the last minute.
   - Chat still answers on the website.
   - Re-run the audit (`bash infra/audit.sh`, from PR #26 / branch `chore/audit-script`): the project-wide `secretmanager.secretAccessor` and `run.invoker` lines should be gone, and the per-secret section should list `ib-runtime` (and `ib-chat`) only on the secrets they use.
