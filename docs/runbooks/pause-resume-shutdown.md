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

The next weekday's 3:30 AM ET run picks up where it left off. If it's been months:

1. Run `cd ~/investing-brief && git pull`, then redeploy: `ENV_FILE=.env.production bash infra/deploy.sh build chat jobs`.
2. Check that your API keys still work. The check commands are in `founder-setup-values.md` section 3.
3. If Supabase paused the database, restore it in the Supabase dashboard first.
4. If the Google Cloud trial has ended, upgrade to a paid account first. When the trial ends, Google stops everything.

## Emergency stop (stops the research but keeps the schedule)

Turn off the pipeline itself. The jobs still start on schedule but exit immediately without calling Claude:

1. In `~/investing-brief/.env.production`, set `PIPELINE_ENABLED=false`.
2. Run `ENV_FILE=.env.production bash infra/deploy.sh jobs`.

Set it back to `true` and redeploy the jobs to undo.

## Research cost: testing mode and switching back to full quality

Since 2026-10-08 the research runs in a cheaper **testing mode** (Story 3.12). Every part of it is a setting, so you can undo it without any code change. What it does:

- **Fewer web searches** (`RESEARCH_COST_MODE=lean`). Web searches are the biggest cost: $10 per 1,000, and the pages they find are then read back by Claude, which costs more. In testing mode each stock gets at most 2 searches (was 5), the market overview 4 (was 8), and each industry 2 (was 3). Claude is also told to use the free news and filings first and only search when they're thin.
- **No repeated news** (`REPEAT_FILTER_ENABLED=true`). Claude is shown what each stock's brief already said in the last 7 days and told not to repeat it unless something new happened. Code then removes anything that still repeats, and skips Claude entirely for a stock whose only "news" is links that were already reported (if the price barely moved and nothing is coming up). This one is a quality fix, so keep it on even at full quality.
- **Earlier start** (collect 3:30 AM, research 3:45 AM ET, was 4:30 and 4:45). This gives Anthropic's half-price batch service enough time, so less research runs at full price. Briefs are still ready by 7:00 AM.

**Check after you upgrade:** if `.env.production` still has old times from before 2026-10-08 (`DEADLINE_COLLECT_ET=04:45`, `DEADLINE_MACRO_ET=05:15`, `DEADLINE_SECTOR_ET=05:15`, `BATCH_CUTOFF_SECTOR_ET=05:05`, `BATCH_CUTOFF_ANALYZE_ET=05:20`), delete those lines. They would quietly override the new schedule. The deploy script prints `WARNING: the research schedule is out of order` when it sees that, and the research jobs log `schedule out of order` each morning.

Two side effects to know about:

- **A stock added today starts with no memory.** The "no repeated news" filter only remembers what the briefs already said. Someone who adds a stock today may see last week's story about it once, because nothing in the past 7 days of briefs covered that stock for them.
- **Moving the start times back loses one hour of news, once.** On the first morning after switching back to 4:30 AM, news from 3:30 to 4:30 AM of the previous day is in neither window. It's a one-time gap. Moving earlier (as on 2026-10-08) repeats one hour instead, and the filter removes those repeats.

Expected cost: about $0.60–0.90 per trading day instead of $1.40–2.20 (for today's handful of stocks).

### Switch back to full quality

1. In `~/investing-brief/.env.production`, set:
   ```
   RESEARCH_COST_MODE=full
   ```
   Keep `REPEAT_FILTER_ENABLED=true` (it stops repeats; it doesn't lower quality).
2. Run `ENV_FILE=.env.production bash infra/deploy.sh jobs`.

That's all: the next morning's run uses 5 / 8 / 3 searches again, exactly as before 2026-10-08.

Other knobs, if you want something in between (set in `.env.production`, then rerun the same deploy command):

| Setting | What it does |
|---|---|
| `ANALYST_WEB_SEARCH_MAX_USES=3` | Searches per stock, whatever the mode (1–99). Leave it out to follow the mode. |
| `MACRO_WEB_SEARCH_MAX_USES=8` | Searches for the market overview. |
| `SECTOR_WEB_SEARCH_MAX_USES=3` | Searches per industry. |
| `REPEAT_FILTER_ENABLED=false` | Turns the "no repeated news" filter off (not recommended). |
| `REPEAT_LOOKBACK_DAYS=7` | How many days back it remembers (1–30). |

To go back to the old start times too (not needed for quality), set `COLLECT_START_ET=04:30`, `ANALYZE_START_ET=04:45`, `DEADLINE_COLLECT_ET=04:45`, `DEADLINE_MACRO_ET=05:15`, `DEADLINE_SECTOR_ET=05:15`, `BATCH_CUTOFF_SECTOR_ET=05:05`, `BATCH_CUTOFF_ANALYZE_ET=05:20`, then run `ENV_FILE=.env.production bash infra/deploy.sh jobs scheduler` (the `scheduler` part moves the alarm clocks).

To see what a day cost, look at the `llm_usage` table in Supabase (one row per Claude call, with its cost).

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
