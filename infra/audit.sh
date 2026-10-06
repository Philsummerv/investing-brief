#!/usr/bin/env bash
# Read-only audit of the Investing Brief Google Cloud project: what costs money and how locked down it is.
#
#   bash infra/audit.sh                                   # in Google Cloud Shell, from ~/investing-brief
#   PROJECT_ID=other-proj REGION=us-east1 bash infra/audit.sh
#   bash infra/audit.sh | tee ~/audit.txt                 # keep a copy
#
# This script ONLY reads. It runs list / describe / get-iam-policy commands and never creates, changes,
# deletes or enables anything. It never prints secret values or env var values, only their names.
# Lines marked "!!" need a look; they are repeated in a short list at the end.
#
# Names checked come from infra/deploy.sh: the "chat" service, the research-* jobs and their
# *-weekdays / *-every-15m schedules, the "investing-brief" Artifact Registry repo, and the
# ib-runtime / ib-scheduler service accounts.
#
# Requires: gcloud, python3 (both preinstalled in Cloud Shell); bq is optional.

set -u
set -o pipefail

PROJECT_ID="${PROJECT_ID:-project-ea119fba-1990-47ed-84c}"
REGION="${REGION:-us-east1}"
REPO="${REPO:-investing-brief}"
CHAT_SERVICE="${CHAT_SERVICE:-chat}"
RUNTIME_SA="ib-runtime@${PROJECT_ID}.iam.gserviceaccount.com"
SCHEDULER_SA="ib-scheduler@${PROJECT_ID}.iam.gserviceaccount.com"
DAYS=7

ERRFILE="$(mktemp)"
LOGFILE="$(mktemp)"
trap 'rm -f "$ERRFILE" "$LOGFILE"' EXIT

OUT=""
BILLING_ACCOUNT=""
ENABLED_APIS=""
APIS_KNOWN=0

# gcloud with the project pinned and prompts answered "no" (so a disabled API is never enabled for us).
g() { gcloud --project "$PROJECT_ID" --quiet "$@" 2>"$ERRFILE" </dev/null; }
why() { grep -v '^\s*$' "$ERRFILE" | head -n 2 | tr '\n' ' ' | cut -c1-220; }

# fetch LABEL gcloud-args... -> output in $OUT; prints the reason and returns 1 on failure.
fetch() {
  local label="$1"
  shift
  OUT="$(g "$@")" || {
    echo "  (couldn't read ${label}: $(why))"
    return 1
  }
}

section() { printf '\n%s\n%s\n' "$*" "$(printf '%*s' "${#1}" '' | tr ' ' '=')"; }
sub() { printf '\n-- %s\n' "$*"; }
indent() { sed "s/^/$1/"; }

api_on() { [[ "$APIS_KNOWN" == 0 ]] || grep -qx "$1" <<<"$ENABLED_APIS"; }

# JSON helpers. Reads gcloud JSON on stdin; never prints env var values or secret payloads.
PY="$(cat <<'PYEOF'
import collections, datetime as dt, json, re, sys

sys.stdout.reconfigure(newline="\n")
mode, args = sys.argv[1], sys.argv[2:]
raw = sys.stdin.read().strip()
data = json.loads(raw) if raw else []
if isinstance(data, dict) and mode not in ("iam", "policy", "env", "ann", "rolemembers"):
    data = [data]
now = dt.datetime.now(dt.timezone.utc)

def get(d, path, default=None):
    for p in path.split("."):
        if not isinstance(d, dict) or p not in d:
            return default
        d = d[p]
    return d

def ts(s):
    if not s:
        return None
    s = s.replace("Z", "+00:00")
    m = re.match(r"^(.*?)(\.\d+)?([+-]\d\d:\d\d)$", s)
    if m:
        s = m.group(1) + (m.group(2) or "")[:7] + m.group(3)
    try:
        return dt.datetime.fromisoformat(s)
    except ValueError:
        return None

def mins(a, b):
    a, b = ts(a), ts(b)
    return (b - a).total_seconds() / 60 if a and b else None

def fmt_min(m):
    if m is None:
        return "?"
    return f"{m * 60:.0f}s" if m < 1 else f"{m:.1f} min"

def size(b):
    b = float(b or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if b < 1024 or unit == "TB":
            return f"{b:.0f} {unit}" if unit == "B" else f"{b:.1f} {unit}"
        b /= 1024

def when(s):
    t = ts(s)
    return t.strftime("%Y-%m-%d %H:%M UTC") if t else "?"

def recent(items, key, days):
    since = now - dt.timedelta(days=days)
    out = [i for i in items if (ts(get(i, key)) or since) > since]
    return sorted(out, key=lambda i: get(i, key), reverse=True)

def wrap(prefix, names):
    line, lines = prefix, []
    for n in names:
        if len(line) + len(n) + 2 > 100 and line.strip():
            lines.append(line.rstrip(", "))
            line = "      "
        line += n + ", "
    lines.append(line.rstrip(", "))
    print("\n".join(lines))

if mode == "pluck":
    for item in data:
        print(" ".join(str(get(item, p, "")) for p in args))

elif mode == "ann":
    print((get(data, "metadata.annotations", {}) or {}).get(args[0], args[1] if len(args) > 1 else ""))

elif mode == "rolemembers":
    for b in data.get("bindings", []):
        if b.get("role") in args:
            for m in b.get("members", []):
                print(f"{b['role'].split('/')[-1]}: {m}")

elif mode == "services":
    for s in data:
        ann = get(s, "metadata.annotations", {}) or {}
        tann = get(s, "spec.template.metadata.annotations", {}) or {}
        name = get(s, "metadata.name")
        region = get(s, "metadata.labels", {}).get("cloud.googleapis.com/location", "?")
        mn = max(int(ann.get("run.googleapis.com/minScale") or 0),
                 int(tann.get("autoscaling.knative.dev/minScale") or 0))
        mx = tann.get("autoscaling.knative.dev/maxScale", "?")
        always = tann.get("run.googleapis.com/cpu-throttling") == "false"
        print(f"  {name} ({region}): min instances {mn}, max {mx}, "
              f"CPU {'stays on while an instance is up' if always else 'only during requests'}")
        if mn > 0:
            print(f"    !! {name}: min instances is {mn}, so it runs (and bills) 24/7 even with no traffic.")
        else:
            print("    ok: scales to zero, so it costs nothing while idle.")
    if not data:
        print("  none")

elif mode == "jobs":
    for j in data:
        inner = get(j, "spec.template.spec.template.spec", {}) or {}
        lim = get((inner.get("containers") or [{}])[0], "resources.limits", {}) or {}
        region = get(j, "metadata.labels", {}).get("cloud.googleapis.com/location", "?")
        print(f"  {get(j, 'metadata.name')} ({region}): {lim.get('cpu', '?')} vCPU, {lim.get('memory', '?')}, "
              f"timeout {int(inner.get('timeoutSeconds', 0)) // 60} min, "
              f"retries {inner.get('maxRetries', '?')}, runs as {inner.get('serviceAccountName', '(default)')}")
    if not data:
        print("  none")

elif mode == "jobnames":
    for j in data:
        print(get(j, "metadata.name"), get(j, "metadata.labels", {}).get("cloud.googleapis.com/location", ""))

elif mode == "execs":
    days, job = int(args[0]), args[1]
    rows = recent(data, "metadata.creationTimestamp", days)
    tally, total, longest = collections.Counter(), 0.0, 0.0
    for e in rows:
        st = e.get("status", {}) or {}
        conds = {c.get("type"): c.get("status") for c in st.get("conditions", []) or []}
        if st.get("succeededCount", 0) and conds.get("Completed") != "False":
            e["_r"] = "ok"
        elif st.get("cancelledCount", 0):
            e["_r"] = "cancelled"
        elif st.get("failedCount", 0) or conds.get("Completed") == "False":
            e["_r"] = "FAILED"
        else:
            e["_r"] = "running" if not st.get("completionTime") else "?"
        e["_m"] = mins(st.get("startTime"), st.get("completionTime"))
        tally[e["_r"]] += 1
        total += e["_m"] or 0
        longest = max(longest, e["_m"] or 0)
    if not rows:
        print(f"    no runs in the last {days} days")
    else:
        parts = ", ".join(f"{k} {v}" for k, v in sorted(tally.items()))
        print(f"    last {days} days: {len(rows)} runs ({parts}); total run time {fmt_min(total)}, longest {fmt_min(longest)}")
        for e in rows[:3]:
            print(f"      {when(get(e, 'metadata.creationTimestamp'))}  {e['_r']:<9} {fmt_min(e['_m'])}")
        failed = [e for e in rows if e["_r"] == "FAILED"]
        if failed:
            print(f"    !! {job}: {len(failed)} failed run(s), "
                  f"latest {when(get(failed[0], 'metadata.creationTimestamp'))}")

elif mode == "builds":
    days = int(args[0])
    rows = recent(data, "createTime", days)
    tally = collections.Counter(b.get("status", "?") for b in rows)
    total = sum(mins(b.get("startTime"), b.get("finishTime")) or 0 for b in rows)
    if not rows:
        print(f"  no builds in the last {days} days")
    else:
        parts = ", ".join(f"{k} {v}" for k, v in sorted(tally.items()))
        print(f"  {len(rows)} builds ({parts}); total build time {fmt_min(total)}")
        for b in rows[:5]:
            print(f"    {when(b.get('createTime'))}  {b.get('status', '?'):<9} "
                  f"{fmt_min(mins(b.get('startTime'), b.get('finishTime')))}")
        print("  (Cloud Build gives 2,500 free build-minutes a month on the default machine.)")

elif mode == "repos":
    for r in data:
        name = r.get("name", "").split("/")
        loc = name[3] if len(name) > 3 else "?"
        print(f"  {name[-1]} ({loc}, {r.get('format', '?')}): {size(r.get('sizeBytes'))} stored")
        if not r.get("cleanupPolicies"):
            print("    no cleanup policy, so every old image stays (and is billed for storage) until deleted.")
    if not data:
        print("  none")

elif mode == "images":
    by = collections.defaultdict(list)
    for i in data:
        by[i.get("package", "?").split("/")[-1]].append(i)
    for pkg, imgs in sorted(by.items()):
        imgs.sort(key=lambda i: i.get("createTime", ""))
        tagged = sum(1 for i in imgs if i.get("tags"))
        total = sum(int(get(i, "metadata.imageSizeBytes", 0) or 0) for i in imgs)
        print(f"    {pkg}: {len(imgs)} images ({tagged} tagged), up to {size(total)}, "
              f"oldest {when(imgs[0].get('createTime'))}")
    if not data:
        print("    no images")

elif mode == "budgets":
    for b in data:
        amt = get(b, "amount.specifiedAmount")
        amount = f"{amt.get('units', '0')} {amt.get('currencyCode', '')}" if amt else "last month's spend"
        rules = [f"{float(r.get('thresholdPercent', 0)) * 100:.0f}%"
                 + (" (forecast)" if r.get("spendBasis") == "FORECASTED_SPEND" else "")
                 for r in b.get("thresholdRules", []) or []]
        projects = get(b, "budgetFilter.projects") or []
        scope = f"{len(projects)} project(s)" if projects else "every project on the account"
        print(f"  {b.get('displayName', '(unnamed)')}: {amount}; alerts at {', '.join(rules) or 'none'}; "
              f"covers {scope}")
    if not data:
        print("  !! No budgets on this billing account, so nothing emails you if spend jumps.")

elif mode == "iam":
    flags = 0
    for b in data.get("bindings", []):
        role = b.get("role")
        cond = " (conditional)" if b.get("condition") else ""
        print(f"  {role}{cond}")
        for m in b.get("members", []):
            google = re.search(r"@(cloudservices\.gserviceaccount\.com|cloudbuild\.gserviceaccount\.com|"
                               r"(gcp-sa-[a-z-]+|serverless-robot-prod|container-engine-robot|compute-system)"
                               r"\.iam\.gserviceaccount\.com)$", m)
            if m in ("allUsers", "allAuthenticatedUsers"):
                who = "anyone on the internet" if m == "allUsers" else "anyone with a Google account"
                print(f"    !! {m}: {who} gets {role} on the whole project")
                flags += 1
            elif role in ("roles/owner", "roles/editor") and m.startswith("serviceAccount:") and not google:
                print(f"    !! {m}: a service account has {role.split('/')[1]}; give it only the roles it needs")
                flags += 1
            elif role in ("roles/owner", "roles/editor") and google:
                print(f"    {m}  (Google-managed agent; expected)")
            elif m.startswith("deleted:"):
                print(f"    {m}  (deleted account; safe to remove)")
            else:
                print(f"    {m}")
    print("  ok: nothing risky found." if not flags else f"  {flags} item(s) flagged above.")

elif mode == "policy":
    bindings = data.get("bindings", []) if isinstance(data, dict) else []
    for b in bindings:
        print(f"      {b.get('role')}: {', '.join(b.get('members', []))}")
    if not bindings:
        print("      (no resource-level grants; only project-level roles apply)")

elif mode == "sas":
    for s in data:
        state = " [disabled]" if s.get("disabled") else ""
        print(f"  {s.get('email')}{state}\n    {s.get('displayName', '')} (unique ID {s.get('uniqueId', '?')})")
    if not data:
        print("  none")

elif mode == "keys":
    for k in data:
        print(f"    !! user-managed key {k.get('name', '').split('/')[-1][:12]}... created {when(k.get('validAfterTime'))}"
              f"{' [disabled]' if k.get('disabled') else ''}. Keys can leak; Workload Identity means none are needed.")
    if not data:
        print("    ok: no user-managed keys")

elif mode == "env":
    label = args[0]
    spec = get(data, "spec.template.spec.template.spec") or get(data, "spec.template.spec") or {}
    secret_like = re.compile(r"KEY|SECRET|PASSWORD|PASSWD|TOKEN|DATABASE_URL|DSN|PRIVATE|CREDENTIAL", re.I)
    value_like = re.compile(r"://[^/\s:@]+:[^/\s@]+@|^sk-|^re_|^AC[0-9a-f]{32}$|^[0-9a-f]{32,}$|^ey[A-Za-z0-9_-]{20,}\.")
    refs, plain, flagged = [], [], []
    for c in spec.get("containers", []) or []:
        for e in c.get("env", []) or []:
            n = e.get("name", "?")
            ref = get(e, "valueFrom.secretKeyRef")
            if ref:
                refs.append(f"{n}<-{ref.get('name', '?')}:{ref.get('key', '?')}")
            else:
                plain.append(n)
                if secret_like.search(n) or value_like.search(str(e.get("value", ""))):
                    flagged.append(n)
    print(f"  {label}:")
    wrap("    from Secret Manager: ", refs or ["none"])
    wrap("    plain env vars: ", plain or ["none"])
    for n in flagged:
        print(f"    !! {label}: {n} is a plain env var but looks like a secret; move it to Secret Manager.")
    if any(n.startswith("ANTHROPIC_API_KEY") for n in plain + [r.split("<-")[0] for r in refs]):
        print(f"    !! {label}: ANTHROPIC_API_KEY is set; it overrides Workload Identity and should be removed.")
    if not flagged:
        print("    ok: no plain env var looks like a secret.")
PYEOF
)"
py() { python3 -c "$PY" "$@"; }

# ---------------------------------------------------------------------------

header() {
  echo "Investing Brief - Google Cloud audit (read-only)"
  echo "Project: ${PROJECT_ID}   Region: ${REGION}   Run at: $(date -u '+%Y-%m-%d %H:%M UTC')"
  echo "Signed in as: $(gcloud config get-value account 2>/dev/null || echo '?')"
  command -v python3 >/dev/null || echo "!! python3 not found; most sections will say \"couldn't read\"."
  if ENABLED_APIS="$(g services list --enabled --format='value(config.name)')"; then
    APIS_KNOWN=1
  else
    echo "  (couldn't list enabled APIs: $(why); checking every service anyway)"
  fi
}

# --- A. Billing and cost ----------------------------------------------------

billing_account() {
  sub "Billing account"
  fetch "billing link" billing projects describe "$PROJECT_ID" \
    --format='value(billingAccountName.basename(),billingEnabled)' || return
  local enabled
  read -r BILLING_ACCOUNT enabled <<<"$OUT"
  if [[ -z "$BILLING_ACCOUNT" || "${enabled,,}" != "true" ]]; then
    echo "  !! Billing is NOT enabled on this project. Google stops Cloud Run, jobs and the scheduler without it."
    return
  fi
  echo "  Linked billing account: ${BILLING_ACCOUNT}"
  if fetch "billing account details" billing accounts describe "$BILLING_ACCOUNT" \
    --format='value(displayName,open)'; then
    echo "  Name / open: ${OUT//$'\t'/ / }"
  fi
  echo "  Free-trial credit and days left aren't visible from the command line. See Billing -> Credits:"
  echo "    https://console.cloud.google.com/billing/${BILLING_ACCOUNT}/credits"
}

budgets() {
  sub "Budgets and alert thresholds"
  if [[ -z "$BILLING_ACCOUNT" ]]; then
    echo "  (skipped: no billing account found)"
    return
  fi
  fetch "budgets (your account may need the Billing Account Viewer role, or the Budget API is off)" \
    billing budgets list --billing-account "$BILLING_ACCOUNT" --format=json || {
    echo "  Check them in the console instead: https://console.cloud.google.com/billing/${BILLING_ACCOUNT}/budgets"
    return
  }
  py budgets <<<"$OUT" || echo "  (couldn't read: budget list format)"
}

cloud_run() {
  sub "Cloud Run services (anything with min instances > 0 costs money around the clock)"
  fetch "Cloud Run services" run services list --format=json && {
    py services <<<"$OUT" || echo "  (couldn't read: service list format)"
  }

  sub "Cloud Run jobs and their runs in the last ${DAYS} days"
  fetch "Cloud Run jobs" run jobs list --format=json || return
  py jobs <<<"$OUT" || echo "  (couldn't read: job list format)"
  local names name region
  names="$(py jobnames <<<"$OUT")" || echo "  (couldn't read: job names)"
  while read -r name region; do
    [[ -n "$name" ]] || continue
    echo "  ${name}:"
    # Deliver runs every 15 minutes (~670 runs a week), hence the high limit.
    fetch "runs of ${name}" run jobs executions list --job "$name" --region "${region:-$REGION}" \
      --limit 800 --format=json && {
      py execs "$DAYS" "$name" <<<"$OUT" || echo "    (couldn't read: execution list format)"
    }
  done <<<"$names"
  echo "  (Each job run bills its vCPU and memory for the run time; Cloud Run's monthly free tier covers"
  echo "   a lot of short runs.)"
}

scheduler() {
  sub "Cloud Scheduler jobs (${REGION})"
  fetch "scheduler jobs" scheduler jobs list --location "$REGION" \
    --format='table(name.basename():label=SCHEDULE_NAME,schedule,timeZone,state,lastAttemptTime.date("%Y-%m-%d %H:%M"):label=LAST_RUN_UTC)' ||
    return
  if [[ -z "$OUT" ]]; then echo "  none"; else indent '  ' <<<"$OUT"; fi
  echo "  (ENABLED = runs on schedule; PAUSED = stopped. Three scheduler jobs per billing account are free.)"
}

artifact_registry() {
  sub "Artifact Registry (stored images cost storage; the first 0.5 GB is free)"
  fetch "Artifact Registry repositories" artifacts repositories list --format=json || return
  py repos <<<"$OUT" || echo "  (couldn't read: repository list format)"
  echo "  Images in ${REPO}:"
  fetch "images in ${REPO}" artifacts docker images list "${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}" \
    --include-tags --format=json && {
    py images <<<"$OUT" || echo "    (couldn't read: image list format)"
  }
  echo "  (Images share layers, so the real total is usually lower. Untagged old images are safe to delete.)"
}

cloud_build() {
  sub "Cloud Build builds in the last ${DAYS} days"
  fetch "Cloud Build history" builds list --limit 100 --format=json && {
    py builds "$DAYS" <<<"$OUT" || echo "  (couldn't read: build list format)"
  }
}

storage() {
  sub "Cloud Storage buckets"
  fetch "buckets" storage buckets list --format='value(name,location,storageClass)' || return
  if [[ -z "$OUT" ]]; then
    echo "  none"
    return
  fi
  local name location class used
  while read -r name location class; do
    [[ -n "$name" ]] || continue
    used="$(g storage du "gs://${name}" --summarize --readable-sizes | awk '{print $1, $2}')" ||
      used="(couldn't read size: $(why))"
    echo "  gs://${name} (${location}, ${class}): ${used}"
  done <<<"$OUT"
  echo "  (A <project>_cloudbuild bucket holds uploaded build source; old uploads there can be deleted.)"
}

secret_counts() {
  sub "Secret Manager (billed per active secret version; the first 6 are free)"
  fetch "secrets" secrets list --format='value(name.basename())' || return
  if [[ -z "$OUT" ]]; then
    echo "  no secrets"
    return
  fi
  local secrets s states total=0 active=0 n_secrets=0
  secrets="$OUT"
  while read -r s; do
    [[ -n "$s" ]] || continue
    n_secrets=$((n_secrets + 1))
    states="$(g secrets versions list "$s" --format='value(state)')" || {
      echo "  ${s}: (couldn't read versions: $(why))"
      continue
    }
    local t e
    t="$(grep -c . <<<"$states")"
    e="$(grep -ci '^enabled$' <<<"$states")"
    total=$((total + t))
    active=$((active + e))
    printf '  %-28s %s enabled of %s versions\n' "$s" "$e" "$t"
  done <<<"$secrets"
  echo "  Total: ${n_secrets} secrets, ${active} enabled versions (${total} versions including disabled/destroyed)."
}

loud_list() {
  local label="$1" api="$2"
  shift 2
  if ! api_on "$api"; then
    echo "  ${label}: ok, none (the API isn't even enabled)"
    return
  fi
  fetch "$label" "$@" || return
  if [[ -z "$OUT" ]]; then
    echo "  ${label}: ok, none"
  else
    echo "  !! ${label} FOUND. These bill by the hour (or month) whether used or not. This app doesn't need any:"
    indent '      ' <<<"$OUT"
  fi
}

should_be_none() {
  sub "Things that should NOT exist for this app"
  loud_list "Compute Engine VMs" compute.googleapis.com compute instances list \
    --format='value(name,zone.basename(),status,machineType.basename())'
  loud_list "Compute Engine disks" compute.googleapis.com compute disks list \
    --format='value(name,zone.basename(),sizeGb,status)'
  loud_list "Static IP addresses" compute.googleapis.com compute addresses list \
    --format='value(name,region.basename(),address,status)'
  loud_list "Cloud SQL instances" sqladmin.googleapis.com sql instances list \
    --format='value(name,region,settings.tier,state)'
  loud_list "GKE clusters" container.googleapis.com container clusters list \
    --format='value(name,location,status)'
}

billing_export() {
  sub "Actual spend"
  local found=""
  if api_on bigquery.googleapis.com && command -v bq >/dev/null; then
    local datasets ds tables
    datasets="$(bq --headless --project_id="$PROJECT_ID" ls --format=json 2>/dev/null </dev/null |
      py pluck datasetReference.datasetId)" || datasets=""
    while read -r ds; do
      [[ -n "$ds" ]] || continue
      tables="$(bq --headless --project_id="$PROJECT_ID" ls --format=json "${PROJECT_ID}:${ds}" 2>/dev/null </dev/null |
        py pluck tableReference.tableId)" || continue
      grep -q '^gcp_billing_export' <<<"$tables" && found="${found} ${ds}"
    done <<<"$datasets"
  fi
  if [[ -n "$found" ]]; then
    echo "  BigQuery billing export found in dataset(s):${found}. Query it there for exact spend."
  else
    echo "  BigQuery billing export isn't set up in this project, so actual spend can't be read from here."
  fi
  echo "  Read actual spend (and what's left of the trial credit) in the console, Billing -> Reports:"
  if [[ -n "$BILLING_ACCOUNT" ]]; then
    echo "    https://console.cloud.google.com/billing/${BILLING_ACCOUNT}/reports?project=${PROJECT_ID}"
  else
    echo "    https://console.cloud.google.com/billing/reports?project=${PROJECT_ID}"
  fi
}

# --- B. Security posture ----------------------------------------------------

project_iam() {
  sub "Project IAM policy (who can do what)"
  fetch "project IAM policy" projects get-iam-policy "$PROJECT_ID" --format=json && {
    py iam <<<"$OUT" || echo "  (couldn't read: IAM policy format)"
  }
}

service_accounts() {
  sub "Service accounts and user-managed keys (with Workload Identity there should be zero keys)"
  fetch "service accounts" iam service-accounts list --format=json || return
  py sas <<<"$OUT" || echo "  (couldn't read: service account list format)"
  local emails email
  emails="$(py pluck email <<<"$OUT")" || echo "  (couldn't read: service account emails)"
  echo "  Keys:"
  while read -r email; do
    [[ -n "$email" ]] || continue
    echo "  ${email}:"
    fetch "keys for ${email}" iam service-accounts keys list --iam-account "$email" --managed-by user \
      --format=json && {
      py keys <<<"$OUT" || echo "    (couldn't read: key list format)"
    }
  done <<<"$emails"
  for email in "$RUNTIME_SA" "$SCHEDULER_SA"; do
    grep -qx "$email" <<<"$emails" || echo "  !! expected service account ${email} is missing"
  done
}

chat_service() {
  sub "Chat service (${CHAT_SERVICE}) exposure"
  fetch "chat service" run services describe "$CHAT_SERVICE" --region "$REGION" --format=json || return
  local chat_json="$OUT" ingress sa
  ingress="$(py ann run.googleapis.com/ingress all <<<"$chat_json")" || ingress="(couldn't read)"
  sa="$(py pluck spec.template.spec.serviceAccountName <<<"$chat_json")" || sa="(couldn't read)"
  echo "  Ingress: ${ingress}  (all = reachable from the internet; internal = closed, see the pause runbook)"
  echo "  Runs as: ${sa:-the default compute service account}"
  if [[ -z "$sa" || "$sa" == *-compute@developer.gserviceaccount.com ]]; then
    echo "  !! chat runs as the default compute account; it should run as ${RUNTIME_SA}"
  fi
  if [[ "$(py ann run.googleapis.com/invoker-iam-disabled <<<"$chat_json")" == "true" ]]; then
    echo "  Note: the invoker IAM check is switched off on this service, so it is public regardless of the policy below."
  fi
  echo "  Who may call it (Cloud Run invoker policy):"
  if fetch "chat invoker policy" run services get-iam-policy "$CHAT_SERVICE" --region "$REGION" --format=json; then
    py policy <<<"$OUT" || echo "      (couldn't read: policy format)"
    if grep -q '"allUsers"' <<<"$OUT"; then
      echo "  Unauthenticated calls: ALLOWED (expected: Twilio and Vercel call it; the app checks a shared secret"
      echo "  and Twilio's signature itself)."
    else
      echo "  Unauthenticated calls: not allowed (Twilio and the website can't reach chat until this is public)."
    fi
  fi
}

jobs_identity() {
  sub "Research jobs' service account"
  fetch "Cloud Run jobs" run jobs list --format=json || return
  local rows name jsa
  rows="$(py pluck metadata.name spec.template.spec.template.spec.serviceAccountName <<<"$OUT")" || {
    echo "  (couldn't read: job list format)"
    return
  }
  [[ -n "$rows" ]] || echo "  no jobs"
  while read -r name jsa; do
    [[ -n "$name" ]] || continue
    echo "  ${name}: ${jsa:-the default compute service account}"
    [[ "$jsa" == "$RUNTIME_SA" ]] || echo "  !! ${name} doesn't run as ${RUNTIME_SA}"
  done <<<"$rows"
}

secret_access() {
  sub "Secrets (names only, values are never read) and who can read them"
  fetch "secrets" secrets list --format='value(name.basename())' || return
  if [[ -z "$OUT" ]]; then
    echo "  no secrets"
    return
  fi
  local secrets="$OUT" s
  while read -r s; do
    [[ -n "$s" ]] || continue
    echo "  ${s}"
    fetch "access policy for ${s}" secrets get-iam-policy "$s" --format=json && {
      py policy <<<"$OUT" || echo "      (couldn't read: policy format)"
    }
  done <<<"$secrets"
  echo "  Project-wide readers of ALL secrets (roles/secretmanager.secretAccessor, plus anyone with roles/owner):"
  if fetch "project IAM policy" projects get-iam-policy "$PROJECT_ID" --format=json; then
    local readers
    readers="$(py rolemembers roles/secretmanager.secretAccessor roles/secretmanager.admin roles/owner <<<"$OUT")" ||
      readers="(couldn't read: IAM policy format)"
    if [[ -z "$readers" ]]; then echo "    none"; else indent '    ' <<<"$readers"; fi
  fi
  echo "  (Expected: ib-runtime as secretAccessor, and you as owner.)"
}

env_vars() {
  sub "Env vars on Cloud Run (names only, values are never printed)"
  if fetch "chat service" run services describe "$CHAT_SERVICE" --region "$REGION" --format=json; then
    py env "service ${CHAT_SERVICE}" <<<"$OUT" || echo "  (couldn't read: service format)"
  fi
  fetch "Cloud Run jobs" run jobs list --format=json || return
  local list="$OUT" name region
  while read -r name region; do
    [[ -n "$name" ]] || continue
    if fetch "job ${name}" run jobs describe "$name" --region "${region:-$REGION}" --format=json; then
      py env "job ${name}" <<<"$OUT" || echo "  (couldn't read: job format)"
    fi
  done < <(py jobnames <<<"$list" || echo "")
}

# ---------------------------------------------------------------------------

main() {
  header

  section "A. BILLING AND COST"
  billing_account
  budgets
  cloud_run
  scheduler
  artifact_registry
  cloud_build
  storage
  secret_counts
  should_be_none
  billing_export

  section "B. SECURITY"
  project_iam
  service_accounts
  chat_service
  jobs_identity
  secret_access
  env_vars
}

main 2>&1 | tee "$LOGFILE"

section "SUMMARY: items marked !! above"
if grep -q '!!' "$LOGFILE"; then
  grep '!!' "$LOGFILE" | sed 's/^ *//; s/^/  /'
else
  echo "  Nothing flagged."
fi
UNREAD="$(grep -c "couldn't read" "$LOGFILE")"
if [[ "$UNREAD" -gt 0 ]]; then
  echo "  ${UNREAD} check(s) couldn't be read (see \"couldn't read\" above). Usually a missing permission or an API"
  echo "  that was never turned on; those parts weren't checked."
fi
echo
echo "Done. Nothing was changed."
