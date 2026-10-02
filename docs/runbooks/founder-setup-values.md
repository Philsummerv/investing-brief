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

This is done after the Workload Identity code change is merged. In Cloud Shell you'll create a private file named `.env.production` (never committed) with these lines:

```bash
# 🔒 secrets (deploy.sh moves these into Secret Manager)
DATABASE_URL=            # #4 Session pooler string
FINNHUB_API_KEY=         # #1
FRED_API_KEY=            # #2
RESEND_API_KEY=          # #3
UNSUBSCRIBE_SIGNING_SECRET=   # #6 (same as Vercel)
LINK_SIGNING_SECRET=          # #7
CHAT_SERVICE_SHARED_SECRET=   # #8 (same as Vercel)

# 🌐 settings
APP_BASE_URL=            # #9
EMAIL_FROM="Daily Brief <onboarding@resend.dev>"   # Resend's test sender: only emails your Resend sign-up address
EMAIL_PHYSICAL_ADDRESS=  # mailing address shown in the email footer; a PO box is required before emailing anyone else (D14)
SEC_USER_AGENT="Personal research tool psommerville3@gmail.com"   # the SEC requires a contact
ADMIN_ALERT_EMAIL=psommerville3@gmail.com
LLM_DAILY_BUDGET_USD=10
PIPELINE_ENABLED=true
PERSONALIZATION_MODE=format_only
SMS_ENABLED=false

# 🌐 Workload Identity Federation (Claude login without an API key)
ANTHROPIC_FEDERATION_RULE_ID=fdrl_01XkLK5bY1VDs8knda8tXR7E
ANTHROPIC_ORGANIZATION_ID=c5fba9eb-bd6f-4398-8a71-47b7382ff21f
ANTHROPIC_SERVICE_ACCOUNT_ID=svac_01TL9YuDizXcJqX5jqtjpcZ3
ANTHROPIC_WORKSPACE_ID=wrkspc_01L6pjSM2VeN3PasDhs56E5Z
```

Leave out `ANTHROPIC_API_KEY` entirely. A key would override Workload Identity, so `deploy.sh` never uploads it anyway. After the deploy, each service's log should say `claude auth: workload identity`. If Claude sign-in fails later, the morning run doesn't crash: affected tickers get reduced-coverage summaries, and the error shows in the job logs.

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

## 6. Still to do

1. **Merge the dev PRs:** #6–#8 (one-way email, four sections, brief page), after review.
2. ✅ **Workload Identity code change:** done in PR #11 (checks green 2026-10-02). The research and chat services log in to Claude without a key. Merge it before the Google Cloud deploy.
3. **Google Cloud deploy:** from Cloud Shell, with section 3's `.env.production`. Then add `CHAT_SERVICE_URL` to Vercel and redeploy.
4. **Full ticker list:** load it (`scripts/seed_securities.py`).
5. **First brief:** run the research jobs once by hand.
