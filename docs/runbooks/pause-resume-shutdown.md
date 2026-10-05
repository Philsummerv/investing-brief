# Pause, resume or shut down

Written 2026-10-04. Use this when you step away from the project. Run every command in **Google Cloud Shell**: open the Google Cloud console and click the `>_` icon.

Set these first in each new Cloud Shell session:

```bash
export PROJECT_ID=project-ea119fba-1990-47ed-84c REGION=us-east1
gcloud config set project $PROJECT_ID
```

## What costs money while it runs

| Piece | Cost when running | Cost when paused |
|---|---|---|
| Claude (Anthropic) | About $1–5 per trading day for 1–5 users | $0 |
| Google Cloud (jobs, chat service, logs) | A few dollars a month; the trial credit covers it until 2026-12-30 | About $0 (a few cents for stored images and secrets) |
| Vercel website | Free (Hobby plan) | Free |
| Supabase database | Free plan | Free. A free project that sees no activity for about a week is paused automatically; restore it from the Supabase dashboard |
| Finnhub, FRED, Resend | Free plans | Free |
| Domain (if bought) | About $12 a year | Renews yearly unless you turn off auto-renew |

## Check what's running, what it costs and how locked down it is

One read-only script lists everything that can cost money and checks the security basics. It changes nothing, and it prints secret and env var names only, never their values.

```bash
cd ~/investing-brief && git pull
bash infra/audit.sh
```

To keep a copy, run `bash infra/audit.sh | tee ~/audit.txt` instead.

It covers:

- **Cost:** the billing account and budgets; Cloud Run services (flags any that stay on 24/7); each job's runs over the last 7 days and how long they took; the schedules; stored images, build history, storage buckets and secret versions. It also flags VMs, disks, static IPs or databases, which this app should never have.
- **Security:** who has which role on the project (flags service accounts with Owner/Editor and anything public); service-account keys, which should be zero; whether the chat service is public (expected, since Twilio and the website call it); which account the jobs run as; who can read the secrets; and any env var that looks like a secret but isn't stored in Secret Manager.

Anything marked `!!` needs a look, and the script repeats those lines at the end. Actual spend isn't readable from the command line, so the script prints the link to **Billing → Reports**. Run it after each deploy, before you pause, and whenever the bill looks odd.

## Option 1: Pause the daily briefs (recommended)

This stops all automatic research and emails. The website keeps working, and users can still log in, read past briefs and use chat. Chat still uses Claude, but only when someone asks a question.

```bash
for j in research-collect-weekdays research-analyze-weekdays research-compose-weekdays research-deliver-every-15m; do
  gcloud scheduler jobs pause $j --location $REGION
done
```

Check it worked:

```bash
gcloud scheduler jobs list --location $REGION --format='table(name.basename(), state)'
```

Every job should say `PAUSED`.

If you have invited users, tell them first. The dashboard keeps promising "your brief will be ready by 7:00 AM", so a short email from you avoids confusion.

## Option 2: Pause everything except the website

Do Option 1 first. Then close the chat service to outside traffic, so nothing can reach it or use Claude through it:

```bash
gcloud run services update chat --region $REGION --ingress internal
```

The chat page will then show an error until you resume. To keep chat working, skip this step.

## Resume

```bash
for j in research-collect-weekdays research-analyze-weekdays research-compose-weekdays research-deliver-every-15m; do
  gcloud scheduler jobs resume $j --location $REGION
done
gcloud run services update chat --region $REGION --ingress all
```

The next weekday's 4:30 AM ET run picks up where it left off. If it's been months:

1. Run `cd ~/investing-brief && git pull`, then redeploy: `ENV_FILE=.env.production bash infra/deploy.sh build chat jobs`.
2. Check that your API keys still work. The check commands are in `founder-setup-values.md` section 3.
3. If Supabase paused the database, restore it in the Supabase dashboard first.
4. If the Google Cloud trial has ended, upgrade to a paid account first. When the trial ends, Google stops everything.

## Emergency stop (stops the research but keeps the schedule)

Turn off the pipeline itself. The jobs still start on schedule but exit immediately without calling Claude:

1. In `~/investing-brief/.env.production`, set `PIPELINE_ENABLED=false`.
2. Run `ENV_FILE=.env.production bash infra/deploy.sh jobs`.

Set it back to `true` and redeploy the jobs to undo.

## Full shutdown (permanent)

Only if you're done with the project. Each step stands on its own.

1. **Claude access:** in the Claude Console, go to **Settings → Workload identity** and delete the rule `gcp-ib-runtime`. Google Cloud can then no longer use Claude.
2. **Google Cloud:** delete the whole project, which removes the jobs, chat service, secrets and images. Go to **IAM & Admin → Settings → Shut down**, or run `gcloud projects delete $PROJECT_ID`. Google keeps it recoverable for 30 days.
3. **Website:** in Vercel, go to **Project → Settings → Advanced → Delete Project**.
4. **Database:** in Supabase, go to **Project Settings → General → Delete project**. This permanently deletes all user accounts, holdings and briefs. If you have users, export anything you need first, and tell them, since the privacy policy covers account deletion.
5. **API keys:** revoke the Finnhub, FRED and Resend keys in each dashboard.
6. **Domain:** turn off auto-renew at your registrar.
7. **GitHub:** the code stays in `Philsummerv/investing-brief`. Archive the repo if you like (Settings → Archive).

## Checkpoints to come back to

- `checkpoint-2026-10-03-live`: first live deploy.
- `checkpoint-2026-10-05-first-brief`: first real brief, with Haiku writing and the new figures.

See also: `docs/runbooks/founder-setup-values.md` (every key and setting).
