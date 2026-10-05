# Deploying Investing Brief

Production layout:

- **Vercel** hosts `apps/web`.
- **Supabase** provides Postgres, Auth, and pgvector.
- **Google Cloud Run** hosts the `chat` service and four research **Cloud Run Jobs**, triggered by **Cloud Scheduler**. Keys live in **Secret Manager**.
- **Twilio** sends and receives SMS.
- **Resend** sends email. Brief emails are no-reply (PRD F8), so there is no inbound email provider.

> **Launch email-first.** The beta ships with `SMS_ENABLED=false` and `PERSONALIZATION_MODE=format_only` (see [product flags](#product-flags)).
> - There is no business entity yet, so SMS would have to register as a **10DLC Sole Proprietor**, which comes with low volume caps and doesn't allow VoIP numbers. The alternative is to wait for an LLC and EIN and register a standard brand.
> - Either way, start the paperwork early. **10DLC vetting takes about 10–15 days**, and toll-free verification also takes days to weeks. See step 1.

> **Market data license.** Finnhub's free plan is for **personal use only**. Get a commercial data license (Finnhub paid, FMP, or similar) before any non-founder users receive briefs.

> **Compliance.** Investing Brief is positioned as an educational publisher, not an investment adviser. Have a securities lawyer review the product, the disclaimers, the Terms, and the SMS/email flows **before public launch**. Turn on `goal_aware` personalization only after that review (Lowe v. SEC: the publisher's exclusion covers impersonal content).

---

## 0. Prerequisites

- A Google Cloud project with billing enabled, and the [gcloud CLI](https://cloud.google.com/sdk/docs/install) logged in (`gcloud auth login`). The alerting step needs the alpha and beta components: `gcloud components install alpha beta`.
- A [Supabase](https://supabase.com) account and the Supabase CLI.
- A Vercel account connected to this repository.
- Twilio, Resend, Anthropic, Finnhub, FRED, and (optionally) Voyage AI accounts.
- A domain you control, for email sending and receiving.
- Bash 4 or later to run `infra/deploy.sh` (on macOS: `brew install bash`; Git Bash works on Windows).

## 1. Twilio (start the registration first; SMS stays off in the beta)

You can skip this step for an email-only beta. Registration takes a long time, though, so start it early if SMS is planned.

1. Buy a number. Choose **either**:
   - A **toll-free number**, then submit **Toll-Free Verification** (Console → Messaging → Regulatory Compliance).
   - A **10DLC local number**, then register an **A2P 10DLC** Brand and Campaign (Console → Messaging → Regulatory Compliance → A2P 10DLC). Use the "Mixed" or "Account Notification" use case. Campaign vetting takes about **10–15 days**.
     - **Without a business entity:** register as a **Sole Proprietor** brand, which has low volume caps and allows no VoIP numbers.
     - **With an LLC and EIN:** register a standard (low-volume) brand, which has higher limits.
2. The registration asks for sample messages and a description of your opt-in flow. Describe it accurately:
   - Users opt in on the web settings page by checking an unchecked box that shows the consent text. The web app stores that consent in `consents`.
   - The phone number is confirmed by a text message (double opt-in).
   - Message frequency is about one brief per day, plus replies to messages the user sends.
   - Reply STOP to opt out, HELP for help. Message and data rates may apply.
   - Link your privacy policy and terms (`/legal/*` in the web app).
3. Create a **Messaging Service** and add the number to it. Under *Integration*, set **"Send a webhook"** to `https://<chat-url>/webhooks/sms` (HTTP POST). You'll have the URL after step 5.
4. Also under *Integration*, set the **Fallback URL** to the same `https://<chat-url>/webhooks/sms`. If a STOP, START, or HELP can't be saved (database error after one retry, or a timeout), the chat service returns **500 with no confirmation text** and logs `ALERT sms_…`, which triggers the alert policy. Twilio then calls the fallback URL. Handling is idempotent, so the retry saves the opt-out and sends the confirmation.
5. Under *Opt-Out Management*, Twilio's default handling replies to STOP/START/HELP itself and blocks sending to numbers that opted out. The chat service also records STOP/START/HELP (it needs `sms_opted_out` for the deliverer). To avoid double replies, either turn on **Advanced Opt-Out** and leave the reply text empty, or keep Twilio's replies and accept the duplicate confirmation.
6. Copy the Account SID, Auth Token, and the number (E.164) into `.env`: `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER`.

## 2. Supabase

1. Create a project and pick a region close to your Cloud Run region, e.g. `us-east-1` for `us-east1`.
2. Apply the schema from the repo root:
   ```bash
   supabase link --project-ref <ref>
   supabase db push                        # applies supabase/migrations/*
   ```
3. Under Authentication → URL configuration, set the Site URL to your Vercel domain and add `https://<domain>/**` as a redirect URL. Enable email confirmations.
4. Under Project Settings → API, copy the project URL (`NEXT_PUBLIC_SUPABASE_URL`), the anon key (`NEXT_PUBLIC_SUPABASE_ANON_KEY`), and the service role key (`SUPABASE_SERVICE_ROLE_KEY`, server-side only).
5. Under Database → Connect, copy a connection string for `DATABASE_URL`. Cloud Run has no IPv6 egress by default and Supabase's direct host is IPv6-only, so use the **Supavisor pooler**:
   - The **session** pooler (port 5432) is the simplest choice.
   - The transaction pooler (port 6543) also works; the chat service disables prepared statements.
6. Seed the security master:
   ```bash
   DATABASE_URL=... FINNHUB_API_KEY=... python scripts/seed_securities.py
   ```

## 3. Email (Resend)

1. **Sending domain:** in Resend → Domains, add `yourdomain.com` (or a subdomain such as `mail.yourdomain.com`) and add the SPF, DKIM, and (recommended) DMARC DNS records Resend shows. Wait until the domain shows *Verified*.
2. Create an API key with sending access and set:
   - `RESEND_API_KEY`
   - `EMAIL_FROM`, a no-reply address ("Investing Brief <no-reply@yourdomain.com>"). Brief emails carry no Reply-To; people unsubscribe with the link or their mail app's one-click button.
   - `EMAIL_PHYSICAL_ADDRESS`, a real postal address (CAN-SPAM).

## 4. Other API keys

| Variable | Where |
|---|---|
| `ANTHROPIC_FEDERATION_RULE_ID`, `ANTHROPIC_ORGANIZATION_ID`, `ANTHROPIC_SERVICE_ACCOUNT_ID`, `ANTHROPIC_WORKSPACE_ID` | Claude Console → Workload identity (federation rule, organization, service account, workspace). Not secrets: deployed as plain env vars. The rule must match the `ib-runtime` service account's email and numeric unique ID. See docs/architecture.md#claude-authentication. |
| `ANTHROPIC_API_KEY` | **Leave it out of the production env file.** Cloud Run signs in to Claude with Workload Identity; a key would take precedence over it, so `deploy.sh` never uploads or mounts one. Use a key only in your local `.env`. |
| `FINNHUB_API_KEY` | finnhub.io dashboard. The free plan is personal-use only, so get a commercial license before non-founder users. |
| `FRED_API_KEY` | fred.stlouisfed.org → My Account → API keys |
| `SEC_USER_AGENT` | `"InvestingBrief/0.1 you@yourdomain.com"` (SEC requires a contact) |
| `VOYAGE_API_KEY` | optional; dashboard.voyageai.com (enables vector search in chat) |
| `CHAT_SERVICE_SHARED_SECRET`, `UNSUBSCRIBE_SIGNING_SECRET` | `openssl rand -hex 32` each |
| `CHAT_DATABASE_URL` | optional; the chat service's own database login (`chat_service`, migration `20261005010000`), same pooler host as `DATABASE_URL` with user `chat_service.<project-ref>`. When set, chat uses it instead of `DATABASE_URL`. |
| `APP_BASE_URL` | your Vercel production URL, e.g. `https://investingbrief.app` |

Put all of these in a production env file, e.g. `.env.production`, and never commit it.

### Product flags

These are set in the same env file. `deploy.sh` deploys them, like all other non-secret settings (validated before deploy), as **plain env vars** on the chat service and research jobs. Set the `NEXT_PUBLIC_*` mirrors in Vercel to the same values.

| Variable | Beta value | Effect |
|---|---|---|
| `PERSONALIZATION_MODE` | `format_only` (default) | Briefs rank items by materiality only. The chat assistant sees experience and chat-style settings only: no goals, horizon, risk answers, or position sizes. Switch to `goal_aware` only after legal review. |
| `SMS_ENABLED` | `false` (default) | The deliverer skips SMS. The chat service still handles STOP/START/HELP and plain-language opt-outs on `/webhooks/sms`, but answers any other text with a short GSM-7 "SMS chat isn't available yet - ask on the web" note and never calls the model. |

## 5. Google Cloud (Cloud Run, Jobs, Scheduler, Secret Manager, alerts)

```bash
export PROJECT_ID=my-investing-brief REGION=us-east1 ALERT_EMAIL=you@yourdomain.com
ENV_FILE=.env.production ./infra/deploy.sh          # all steps, idempotent
```

`deploy.sh` runs these steps in order. You can run any subset, e.g. `./infra/deploy.sh build chat`.

| Step | What it does |
|---|---|
| `apis` | Enables Run, Cloud Build, Artifact Registry, Secret Manager, Scheduler, IAM, IAM Credentials, Logging, and Monitoring. |
| `registry` | Creates the Docker repository `investing-brief` in `$REGION` and sets its cleanup policy (`infra/artifact-cleanup-policy.json`: per image, keep the 5 newest versions and `:latest`, delete the rest after 7 days; the `build` step re-applies it). Deploys always run the newest build, so deployed images are kept. |
| `accounts` | Creates `ib-runtime` (research jobs; the chat service too while `CHAT_RUN_AS=ib-runtime`, the default), `ib-chat` (the chat service once `CHAT_RUN_AS=ib-chat`), and `ib-scheduler`. Secret access is granted **per secret**, only on the secrets each account's workloads mount, and the scheduler gets `run.invoker` **per job** on the four research jobs (in the `jobs` and `scheduler` steps). Nothing is granted project-wide except the log writer. See docs/runbooks/founder-setup-values.md#security-hardening-2026-10-05 for why chat still runs as `ib-runtime`. |
| `build` | Runs `gcloud builds submit` with `infra/cloudbuild.yaml`, which builds `services/chat` and `services/research` and pushes `:<timestamp>` and `:latest` tags. |
| `secrets` | Creates or updates Secret Manager secrets for the keys in `CHAT_SECRET_KEYS`, `CHAT_DB_SECRET_KEYS`, and `RESEARCH_SECRET_KEYS` that have a value in `ENV_FILE`: database URL, API keys (never `ANTHROPIC_API_KEY`), webhook and signing secrets, and `SENTRY_DSN`. It only adds a new version when the value changed. Web-only keys belong in Vercel. |
| `chat` | Deploys the `chat` Cloud Run service: public, with `--no-cpu-throttling` (needed for slow SMS replies). Its `DATABASE_URL` is mounted from the `CHAT_DATABASE_URL` secret (the least-privilege `chat_service` login) when that secret exists, otherwise from `DATABASE_URL`. Other secrets are mounted, and the non-secret settings in `CHAT_ENV_KEYS` are set as plain env vars, including `PERSONALIZATION_MODE`, `SMS_ENABLED`, `ADMIN_ALERT_EMAIL`, `CHAT_DAILY_MESSAGE_CAP`, `CHAT_SMS_DAILY_MESSAGE_CAP`, and the `ANTHROPIC_*` Workload Identity IDs. It prints the webhook URLs. |
| `jobs` | Deploys four jobs with the `RESEARCH_ENV_KEYS` plain env vars (product flags, `ADMIN_ALERT_EMAIL`, `LLM_DAILY_BUDGET_USD`, `PIPELINE_ENABLED`, `DEADLINE_*_ET`, `BATCH_FALLBACK_MARGIN_MINUTES`, `FINNHUB_MIN_INTERVAL_SECONDS`, the `ANTHROPIC_*` Workload Identity IDs, ...) and mounted secrets (`LINK_SIGNING_SECRET`, `SENTRY_DSN`, ...). Timeouts follow docs/architecture.md §16, and no job retries, because a retry would start past the stage deadline or re-send messages:<br>• `research-collect`: `--stage collect`, 15 min<br>• `research-analyze`: `--stage analyze,macro`, 65 min<br>• `research-compose`: `--stage compose,review`, 70 min. The deadlines are 06:15 and 06:50; near each one the batch is cancelled and the rest runs synchronously.<br>• `research-deliver`: `--stage deliver`, 10 min |
| `scheduler` | Weekdays (PRD D7, America/New_York): 04:30 collect, 04:45 analyze + macro, 05:45 compose + review. Deliver runs every 15 minutes, all day, every day. |
| `alerts` | Creates an email notification channel and one log-based alert for `research-*` jobs. It fires on any log at `severity>=ERROR`, and on Cloud Run system log lines about task timeouts, failed executions, or non-zero exit codes. A job that hits its `--task-timeout` counts as a failure. The same policy also fires on chat service log lines containing `ALERT ` (for example `ALERT sms_consent_not_persisted`, when an SMS opt-out couldn't be saved). The research service also sends its own deadline alerts (`ops_alerts`); this alert catches crashes that can't send email. |
| `kb` (optional) | `KB_VERSION=2026-09-16 ./infra/deploy.sh kb` loads `services/chat/chat/kb/corpus` into `kb_chunks` from a one-off job. |

After the first deploy:

1. Set the Twilio Messaging Service webhook to `<chat-url>/webhooks/sms` (step 1.3).
2. Load the knowledge base: `./infra/deploy.sh kb`.
3. Keep the SMS path fast. With `CHAT_MIN_INSTANCES=0`, a cold start can use a few of Twilio's 15 seconds; slow replies still arrive through the REST API. Use `CHAT_MIN_INSTANCES=1` if you want instant TwiML replies.
4. Test the scheduler by hand: `gcloud scheduler jobs run research-collect-weekdays --location $REGION`. Watch Cloud Run → Jobs → Executions.
5. Test alerting by forcing a failure, for example by temporarily setting a bad `DATABASE_URL` secret version and executing `research-collect`. Confirm the email arrives, then restore the secret.

**Notes**

- **Claude sign-in.** Each service logs `claude auth: workload identity (...)` at startup. If it says `api key`, an `ANTHROPIC_API_KEY` reached Cloud Run; remove it. A token-exchange failure (`WorkloadIdentityError`, usually HTTP 401) means the federation rule doesn't match `ib-runtime`; check Claude Console → Workload identity → authentication events. `Could not get a Google identity token` means the metadata server didn't answer. Either way the pipeline keeps going with degraded digests (and failed briefs), and the errors are in the job logs.

- Cloud Build's service account needs `roles/artifactregistry.writer`. It has this by default in most projects; if the build step fails with a permission error, grant it.
- **Delivery schedule.** Deliver runs every 15 minutes around the clock. Users can pick local delivery times up to 21:00 (PRD D8: email 07:00–21:00, SMS 08:00–21:00 local; SMS defaults to 08:00 local), which is past midnight ET for Pacific and Hawaii. A run with nothing due is a cheap no-op, and each run also acts as the missed-stage watchdog.
- On market holidays the pipeline jobs exit 0 ("market closed"). A manual rerun after a stage deadline skips the Batches API and runs synchronously. Deadlines can be overridden with the research service's deadline env vars (see `services/research`).
- Weekend recap (`profiles.weekend_recap`) has no schedule yet. The TODO is in `deploy.sh` → `step_scheduler`.
- Stages are idempotent, so rerun any of them with `gcloud run jobs execute research-analyze --region $REGION`. To run a specific date or user, use `--args` overrides with `research.run` flags. A manual rerun of research-analyze after the soft deadlines (macro 05:05, sector 05:15, analyze 05:45 ET) needs `--ignore-deadlines`, or it writes fallback and limited-coverage digests: `gcloud run jobs execute research-analyze --region $REGION "--args=^@^--stage@analyze,macro@--ignore-deadlines"` (docs/runbooks/founder-loop-local.md, step 5).

## 6. Vercel (web app)

1. Import the repository in Vercel and set **Root Directory** to `apps/web`.
2. Environment variables (Production and Preview):
   - `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`
   - `APP_BASE_URL`
   - `CHAT_SERVICE_URL` (the Cloud Run URL) and `CHAT_SERVICE_SHARED_SECRET`
   - `UNSUBSCRIBE_SIGNING_SECRET` (must match the research jobs)
   - `PERSONALIZATION_MODE` / `NEXT_PUBLIC_PERSONALIZATION_MODE` and `SMS_ENABLED` / `NEXT_PUBLIC_SMS_ENABLED`, with the same values as the backend
3. Deploy, then set the Supabase Auth Site URL to the production domain (step 2.3).

## 7. End-to-end check (staging)

For the beta, run the email checks only. Run the SMS checks on a staging project with `SMS_ENABLED=true` once registration is approved. With `SMS_ENABLED=false`, a text other than STOP/START/HELP should get the "SMS chat isn't available yet" note.

1. Sign up on the web app with your own email (and phone, for SMS staging), add holdings, finish the questionnaire, and opt in.
2. Run the pipeline for yourself: `gcloud run jobs execute research-collect` (then analyze, compose, deliver). Confirm the email arrives, and the SMS too if enabled.
3. Ask "should I sell NVDA?" in the web chat (and by SMS on an SMS staging project). Each answer should:
   - be an educational reframe rather than advice,
   - show the disclaimer (always visible on the web; first SMS reply of the day),
   - cite sources,
   - by SMS, end with the STOP/HELP footer.
4. Reply `STOP` by SMS. Confirm `profiles.sms_opted_out = true` and a `sms_opt_out` row in `consents`.
