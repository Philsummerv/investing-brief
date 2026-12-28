#!/usr/bin/env bash
# Deploy the Investing Brief backend (chat service + research jobs) to Google Cloud.
#
#   PROJECT_ID=my-proj REGION=us-east1 ALERT_EMAIL=me@example.com ./infra/deploy.sh            # everything
#   PROJECT_ID=my-proj ./infra/deploy.sh build chat                                            # selected steps
#
# Steps (run in this order for "all"):
#   apis       enable required Google APIs
#   registry   create the Artifact Registry Docker repository
#   accounts   create runtime + scheduler service accounts and grant roles
#   build      build and push both images with Cloud Build (infra/cloudbuild.yaml)
#   secrets    create/update Secret Manager secrets for the *_SECRET_KEYS found (non-empty) in ENV_FILE
#   chat       deploy the chat Cloud Run service
#   jobs       deploy the research Cloud Run Jobs
#   scheduler  create/update Cloud Scheduler triggers
#   alerts     email notification channel + log-based alert on job failures (needs ALERT_EMAIL)
# Optional, not part of "all":
#   kb         run the knowledge-base ingest as a one-off Cloud Run Job (KB_VERSION=YYYY-MM-DD)
#
# Environment:
#   PROJECT_ID (required), REGION (us-east1), ENV_FILE (.env), ALERT_EMAIL, REPO (investing-brief),
#   TAG (build: UTC timestamp; otherwise latest), CHAT_MIN_INSTANCES (0), KB_VERSION (today)
#   Workload settings (docs/architecture.md section 16): non-secret settings in *_ENV_KEYS are deployed as plain
#   env vars, read from the environment, then ENV_FILE, then the listed default (keys with no value are left
#   unset so the service default applies). Keys in *_SECRET_KEYS live in Secret Manager.
#
# Requires: gcloud (with alpha/beta components for the alerts step), bash, grep, awk.

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

PROJECT_ID="${PROJECT_ID:?Set PROJECT_ID}"
REGION="${REGION:-us-east1}"
ENV_FILE="${ENV_FILE:-$ROOT_DIR/.env}"
ALERT_EMAIL="${ALERT_EMAIL:-}"
REPO="${REPO:-investing-brief}"
TAG="${TAG:-}"
CHAT_SERVICE="${CHAT_SERVICE:-chat}"
CHAT_MIN_INSTANCES="${CHAT_MIN_INSTANCES:-0}"
KB_VERSION="${KB_VERSION:-$(date -u +%Y-%m-%d)}"
SCHEDULE_TZ="America/New_York"

RUNTIME_SA="ib-runtime@${PROJECT_ID}.iam.gserviceaccount.com"
SCHEDULER_SA="ib-scheduler@${PROJECT_ID}.iam.gserviceaccount.com"
ALERT_POLICY_NAME="Investing Brief: research job failures"

# Secret Manager keys mounted as env vars (only keys that exist in Secret Manager are mounted).
# No ANTHROPIC_API_KEY: Cloud Run signs in to Claude with Workload Identity (the ANTHROPIC_* IDs below), and a
# key would take precedence over it. A local .env key is never uploaded.
CHAT_SECRET_KEYS=(
  DATABASE_URL CHAT_SERVICE_SHARED_SECRET VOYAGE_API_KEY TWILIO_ACCOUNT_SID TWILIO_AUTH_TOKEN
  SENTRY_DSN
)
RESEARCH_SECRET_KEYS=(
  DATABASE_URL FINNHUB_API_KEY FRED_API_KEY RESEND_API_KEY TWILIO_ACCOUNT_SID TWILIO_AUTH_TOKEN
  UNSUBSCRIBE_SIGNING_SECRET LINK_SIGNING_SECRET SENTRY_DSN
)

# Plain (non-secret) env vars: KEY or KEY=default. The product flags default to the cautious beta values.
CHAT_ENV_KEYS=(
  PERSONALIZATION_MODE=format_only SMS_ENABLED=false COMMENTARY_SECTION_ENABLED=false ADMIN_EMAILS
  ADMIN_ALERT_EMAIL CHAT_DAILY_MESSAGE_CAP
  CHAT_SMS_DAILY_MESSAGE_CAP
  APP_BASE_URL MODEL_CHAT TWILIO_FROM_NUMBER SUPPORT_EMAIL
  CHAT_PUBLIC_BASE_URL CHAT_EFFORT KB_CORPUS_VERSION VOYAGE_MODEL SENTRY_ENVIRONMENT
  ANTHROPIC_FEDERATION_RULE_ID ANTHROPIC_ORGANIZATION_ID ANTHROPIC_SERVICE_ACCOUNT_ID ANTHROPIC_WORKSPACE_ID
)
RESEARCH_ENV_KEYS=(
  PERSONALIZATION_MODE=format_only SMS_ENABLED=false COMMENTARY_SECTION_ENABLED=false ADMIN_EMAILS LINK_TRACKING_ENABLED=false
  ADMIN_ALERT_EMAIL LLM_DAILY_BUDGET_USD PIPELINE_ENABLED
  FILING_CHANGES_ENABLED=false FILING_CHANGES_FOUNDER_PREVIEW=false MODEL_FILING_CHANGES FILING_CHANGES_LOOKBACK_DAYS
  THEMES_ENABLED=false THEMES_FOUNDER_PREVIEW=false
  DEADLINE_COLLECT_ET DEADLINE_ANALYZE_ET DEADLINE_MACRO_ET DEADLINE_SECTOR_ET DEADLINE_COMPOSE_ET DEADLINE_REVIEW_ET
  BATCH_FALLBACK_MARGIN_MINUTES SECTOR_WAKE_MIN_IMPORTANCE TECHNICALS_ENABLED=false
  RESEARCH_BATCH_ENABLED=true BATCH_CUTOFF_SECTOR_ET BATCH_CUTOFF_ANALYZE_ET
  COLLECT_START_ET ANALYZE_START_ET COMPOSE_START_ET
  RESEARCH_COST_MODE=lean ANALYST_WEB_SEARCH_MAX_USES MACRO_WEB_SEARCH_MAX_USES SECTOR_WEB_SEARCH_MAX_USES
  REPEAT_FILTER_ENABLED=true REPEAT_LOOKBACK_DAYS
  REVIEW_MAX_ROUNDS REVIEW_ITEM_REWRITE_ENABLED REVIEW_MIN_ITEMS_TO_SEND REVIEW_MIN_IMPORTANCE_TO_SEND
  FINNHUB_MIN_INTERVAL_SECONDS
  APP_BASE_URL MODEL_TICKER_ANALYST MODEL_MACRO MODEL_COMPOSER MODEL_REVIEWER SEC_USER_AGENT EMAIL_FROM
  EMAIL_PHYSICAL_ADDRESS TWILIO_FROM_NUMBER SENTRY_ENVIRONMENT
  ANTHROPIC_FEDERATION_RULE_ID ANTHROPIC_ORGANIZATION_ID ANTHROPIC_SERVICE_ACCOUNT_ID ANTHROPIC_WORKSPACE_ID
)

g() { gcloud --project "$PROJECT_ID" --quiet "$@"; }
log() { printf '\n==> %s\n' "$*"; }
image() { echo "${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/$1:${TAG}"; }

# ---------------------------------------------------------------------------

step_apis() {
  log "Enabling APIs"
  g services enable \
    run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
    secretmanager.googleapis.com cloudscheduler.googleapis.com iam.googleapis.com \
    logging.googleapis.com monitoring.googleapis.com iamcredentials.googleapis.com
}

step_registry() {
  log "Artifact Registry repository ${REPO} (${REGION})"
  if g artifacts repositories describe "$REPO" --location "$REGION" >/dev/null 2>&1; then
    echo "  exists"
  else
    g artifacts repositories create "$REPO" --repository-format=docker --location "$REGION" \
      --description="Investing Brief images"
  fi
}

ensure_sa() {
  local name="$1" display="$2"
  if ! g iam service-accounts describe "${name}@${PROJECT_ID}.iam.gserviceaccount.com" >/dev/null 2>&1; then
    g iam service-accounts create "$name" --display-name "$display"
  fi
}

grant() {
  g projects add-iam-policy-binding "$PROJECT_ID" --member "serviceAccount:$1" --role "$2" \
    --condition=None >/dev/null
  echo "  $2 -> $1"
}

step_accounts() {
  log "Service accounts"
  ensure_sa ib-runtime "Investing Brief runtime (chat service + research jobs)"
  ensure_sa ib-scheduler "Investing Brief Cloud Scheduler invoker"
  grant "$RUNTIME_SA" roles/secretmanager.secretAccessor
  grant "$RUNTIME_SA" roles/logging.logWriter
  grant "$SCHEDULER_SA" roles/run.invoker
  # Cloud Build runs as the Compute Engine default account. New projects give it no roles, so the build
  # fails reading its own uploaded source (403 storage.objects.get). Grant only what the build needs.
  local project_number build_sa
  project_number="$(g projects describe "$PROJECT_ID" --format='value(projectNumber)')"
  build_sa="${project_number}-compute@developer.gserviceaccount.com"
  grant "$build_sa" roles/storage.objectViewer
  grant "$build_sa" roles/artifactregistry.writer
  grant "$build_sa" roles/logging.logWriter
}

step_build() {
  log "Building images with Cloud Build (tag ${TAG})"
  (cd "$ROOT_DIR" && g builds submit . \
    --config infra/cloudbuild.yaml \
    --ignore-file infra/.gcloudignore \
    --substitutions "_REGION=${REGION},_REPO=${REPO},_TAG=${TAG}")
}

# Reads KEY=VALUE lines (optional surrounding quotes, # comments). Prints "KEY<TAB>VALUE".
read_env_file() {
  local line key value
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line%$'\r'}"
    [[ "$line" =~ ^[[:space:]]*(#.*)?$ ]] && continue
    [[ "$line" =~ ^[[:space:]]*(export[[:space:]]+)?([A-Za-z_][A-Za-z0-9_]*)=(.*)$ ]] || continue
    key="${BASH_REMATCH[2]}"
    value="${BASH_REMATCH[3]}"
    if [[ "$value" =~ ^\"(.*)\"[[:space:]]*$ || "$value" =~ ^\'(.*)\'[[:space:]]*$ ]]; then
      value="${BASH_REMATCH[1]}"
    fi
    printf '%s\t%s\n' "$key" "$value"
  done <"$ENV_FILE"
}

upsert_secret() {
  local name="$1" value="$2" current
  if ! g secrets describe "$name" >/dev/null 2>&1; then
    g secrets create "$name" --replication-policy=automatic >/dev/null
  fi
  current="$(g secrets versions access latest --secret "$name" 2>/dev/null || true)"
  if [[ "$current" == "$value" ]]; then
    echo "  unchanged $name"
  else
    printf '%s' "$value" | g secrets versions add "$name" --data-file=- >/dev/null
    echo "  updated   $name"
  fi
}

step_secrets() {
  log "Secret Manager from ${ENV_FILE}"
  [[ -f "$ENV_FILE" ]] || { echo "ENV_FILE not found: $ENV_FILE" >&2; exit 1; }
  local key value
  while IFS=$'\t' read -r key value; do
    if [[ -z "$value" || " ${CHAT_SECRET_KEYS[*]} ${RESEARCH_SECRET_KEYS[*]} " != *" $key "* ]]; then continue; fi
    upsert_secret "$key" "$value"
  done < <(read_env_file)
}

# KEY DEFAULT -> value from the exported environment, else ENV_FILE, else DEFAULT.
env_setting() {
  local key="$1" default="$2" value="${!1:-}"
  if [[ -z "$value" && -f "$ENV_FILE" ]]; then
    value="$(read_env_file | awk -F'\t' -v k="$key" '$1 == k { v = $2 } END { print v }')"
  fi
  echo "${value:-$default}"
}

validate_env() {
  local key="$1" value="$2"
  case "$key" in
    PERSONALIZATION_MODE) [[ "$value" =~ ^(format_only|goal_aware)$ ]] ;;
    SMS_ENABLED | PIPELINE_ENABLED | COMMENTARY_SECTION_ENABLED | LINK_TRACKING_ENABLED | TECHNICALS_ENABLED | RESEARCH_BATCH_ENABLED | REPEAT_FILTER_ENABLED | FILING_CHANGES_ENABLED | FILING_CHANGES_FOUNDER_PREVIEW | THEMES_ENABLED | THEMES_FOUNDER_PREVIEW | REVIEW_ITEM_REWRITE_ENABLED) [[ "$value" =~ ^(true|false)$ ]] ;;
    DEADLINE_*_ET | BATCH_CUTOFF_*_ET | *_START_ET) [[ "$value" =~ ^([01][0-9]|2[0-3]):[0-5][0-9]$ ]] ;;
    RESEARCH_COST_MODE) [[ "$value" =~ ^(lean|full)$ ]] ;;
    *_WEB_SEARCH_MAX_USES | REPEAT_LOOKBACK_DAYS | FILING_CHANGES_LOOKBACK_DAYS) [[ "$value" =~ ^[1-9][0-9]?$ ]] ;;
    CHAT_DAILY_MESSAGE_CAP | CHAT_SMS_DAILY_MESSAGE_CAP | BATCH_FALLBACK_MARGIN_MINUTES) [[ "$value" =~ ^[0-9]+$ ]] ;;
    SECTOR_WAKE_MIN_IMPORTANCE | REVIEW_MIN_IMPORTANCE_TO_SEND) [[ "$value" =~ ^[1-5]$ ]] ;;
    REVIEW_MAX_ROUNDS) [[ "$value" =~ ^[1-6]$ ]] ;;
    REVIEW_MIN_ITEMS_TO_SEND) [[ "$value" =~ ^[1-9]$ ]] ;;
    LLM_DAILY_BUDGET_USD | FINNHUB_MIN_INTERVAL_SECONDS) [[ "$value" =~ ^[0-9]+([.][0-9]+)?$ ]] ;;
    *) [[ "$value" != *"|"* ]] ;;
  esac || {
    echo "Invalid value for ${key}: ${value}" >&2
    return 1
  }
}

# "A=1|B=2" with separator "|" -> "A B" (key names only, for logging without values).
key_names() {
  local item out=() IFS="$2"
  for item in $1; do out+=("${item%%=*}"); done
  IFS=' '
  echo "${out[*]}"
}

# Prints a --set-env-vars value for KEY / KEY=default entries, using gcloud's ^|^ delimiter syntax so values
# may contain commas and @.
plain_env() {
  local entry key default value out=()
  for entry in "$@"; do
    key="${entry%%=*}"
    default=""
    if [[ "$entry" == *=* ]]; then default="${entry#*=}"; fi
    value="$(env_setting "$key" "$default")"
    if [[ -z "$value" ]]; then continue; fi
    validate_env "$key" "$value" || return 1
    out+=("${key}=${value}")
  done
  local IFS='|'
  echo "^|^${out[*]}"
}

# Prints --set-secrets value "K=K:latest,..." for the given keys that exist in Secret Manager.
secret_mounts() {
  local existing key out=()
  existing="$(g secrets list --format='value(name.basename())')"
  for key in "$@"; do
    if grep -qx "$key" <<<"$existing"; then out+=("${key}=${key}:latest"); fi
  done
  local IFS=,
  echo "${out[*]}"
}

step_chat() {
  log "Deploying Cloud Run service ${CHAT_SERVICE}"
  local mounts flags env
  mounts="$(secret_mounts "${CHAT_SECRET_KEYS[@]}")"
  env="$(plain_env "${CHAT_ENV_KEYS[@]}")"
  echo "  env: $(key_names "${env#^|^}" '|')"
  echo "  secrets: $(key_names "$mounts" ',')"
  # --no-cpu-throttling: slow SMS replies finish in a background thread after the webhook returns.
  flags=(
    --region "$REGION" --image "$(image chat)" --service-account "$RUNTIME_SA"
    --set-env-vars "$env" --allow-unauthenticated --no-cpu-throttling
    --min-instances "$CHAT_MIN_INSTANCES" --max-instances 5
    --cpu 1 --memory 512Mi --concurrency 20 --timeout 120 --port 8080
  )
  if [[ -n "$mounts" ]]; then flags+=(--set-secrets "$mounts"); fi
  g run deploy "$CHAT_SERVICE" "${flags[@]}"

  local url
  url="$(g run services describe "$CHAT_SERVICE" --region "$REGION" --format='value(status.url)')"
  cat <<EOF
  Chat service: ${url}
    Twilio "A message comes in" webhook (POST): ${url}/webhooks/sms
    Vercel CHAT_SERVICE_URL: ${url}
EOF
}

deploy_job() {
  local name="$1" timeout="$2" retries="$3"
  shift 3
  local mounts flags env
  mounts="$(secret_mounts "${RESEARCH_SECRET_KEYS[@]}")"
  env="$(plain_env "${RESEARCH_ENV_KEYS[@]}")"
  flags=(
    --region "$REGION" --image "$(image research)" --service-account "$RUNTIME_SA" --set-env-vars "$env"
    --tasks 1 --max-retries "$retries" --task-timeout "$timeout" --cpu 1 --memory 1Gi
  )
  if [[ -n "$mounts" ]]; then flags+=(--set-secrets "$mounts"); fi
  echo "  $name"
  g run jobs deploy "$name" "${flags[@]}" "$@"
}

step_jobs() {
  log "Deploying Cloud Run Jobs"
  check_schedule
  # The research image's ENTRYPOINT is `python -m research.run`, so jobs pass only its flags; `--command=`
  # resets any earlier command override. `--stage a,b` runs stages in pipeline order. ^@^ switches gcloud's
  # list delimiter so the comma inside the stage list survives. Values starting with "-" must use
  # --flag=value so gcloud doesn't parse them as flags.
  # Timeouts per docs/architecture.md section 16 and the stage deadlines in docs/CONTRACTS.md#pipeline-schedule.
  # A task that hits its timeout fails the execution, which the job-failure alert reports. No retries: a retry
  # would start past the stage deadline (each stage degrades at its deadline instead), and a retried deliver
  # could re-send messages that already went out.
  deploy_job research-collect 15m 0 --command= --args=--stage,collect
  # 125m: ANALYZE_START_ET 03:45 to DEADLINE_ANALYZE_ET 05:45, plus a margin (Story 3.12). "filings" (Story 8.2)
  # runs after the analysts under the same deadline and does nothing while both FILING_CHANGES_* switches are off.
  deploy_job research-analyze 125m 0 --command= "--args=^@^--stage@analyze,macro,filings"
  # compose (deadline 06:15) then review (06:50); batches fall back to synchronous calls near each deadline.
  deploy_job research-compose 70m 0 --command= "--args=^@^--stage@compose,review"
  # 10m keeps one deliver run from overlapping the next 15-minute trigger.
  deploy_job research-deliver 10m 0 --command= --args=--stage,deliver
}

upsert_schedule() {
  local name="$1" job="$2" cron="$3" flags
  flags=(
    --location "$REGION" --schedule "$cron" --time-zone "$SCHEDULE_TZ"
    --uri "https://run.googleapis.com/v2/projects/${PROJECT_ID}/locations/${REGION}/jobs/${job}:run"
    --http-method POST --oauth-service-account-email "$SCHEDULER_SA"
    # Retry a failed start. Without these the scheduler tries once: on 2026-12-28 one 503 from the Cloud Run
    # API meant research-compose never started and no brief went out. Up to 3 more tries, 30s to 2 min apart.
    --max-retry-attempts 3 --min-backoff 30s --max-backoff 120s
  )
  if g scheduler jobs describe "$name" --location "$REGION" >/dev/null 2>&1; then
    g scheduler jobs update http "$name" "${flags[@]}" >/dev/null
    echo "  updated $name ($cron $SCHEDULE_TZ)"
  else
    g scheduler jobs create http "$name" "${flags[@]}" >/dev/null
    echo "  created $name ($cron $SCHEDULE_TZ)"
  fi
}

# Story 3.12: warn (never fail) when the stage times are out of order, usually because an old DEADLINE_*_ET or
# BATCH_CUTOFF_*_ET value is still set in the environment or ENV_FILE. Defaults match services/research config.py.
SCHEDULE_ORDER=(
  COLLECT_START_ET=03:30 DEADLINE_COLLECT_ET=03:45 ANALYZE_START_ET=03:45 BATCH_CUTOFF_SECTOR_ET=04:25
  DEADLINE_SECTOR_ET=04:35 DEADLINE_MACRO_ET=04:35 BATCH_CUTOFF_ANALYZE_ET=05:15 DEADLINE_ANALYZE_ET=05:45
)
# Earlier<Later pairs (<= only for collect's deadline vs the analyze start). Macro runs alongside the sector step.
SCHEDULE_RULES=(
  "COLLECT_START_ET<DEADLINE_COLLECT_ET" "DEADLINE_COLLECT_ET<=ANALYZE_START_ET"
  "ANALYZE_START_ET<BATCH_CUTOFF_SECTOR_ET" "BATCH_CUTOFF_SECTOR_ET<DEADLINE_SECTOR_ET"
  "DEADLINE_SECTOR_ET<BATCH_CUTOFF_ANALYZE_ET" "ANALYZE_START_ET<DEADLINE_MACRO_ET"
  "DEADLINE_MACRO_ET<BATCH_CUTOFF_ANALYZE_ET" "BATCH_CUTOFF_ANALYZE_ET<DEADLINE_ANALYZE_ET"
)
check_schedule() {
  local entry key value rule a b op bad=0
  local -A minutes=() shown=()
  for entry in "${SCHEDULE_ORDER[@]}"; do
    key="${entry%%=*}"
    value="$(env_setting "$key" "${entry#*=}")"
    [[ "$value" =~ ^([0-9]{2}):([0-9]{2})$ ]] || continue  # validate_env reports malformed values
    minutes[$key]=$((10#${BASH_REMATCH[1]} * 60 + 10#${BASH_REMATCH[2]}))
    shown[$key]=$value
  done
  for rule in "${SCHEDULE_RULES[@]}"; do
    op="<"
    if [[ "$rule" == *"<="* ]]; then op="<="; fi
    a="${rule%%<*}" b="${rule##*[<=]}"
    [[ -n "${minutes[$a]:-}" && -n "${minutes[$b]:-}" ]] || continue
    if ((minutes[$a] > minutes[$b])) || { [[ "$op" == "<" ]] && ((minutes[$a] == minutes[$b])); }; then
      echo "  WARNING: ${a} ${shown[$a]} is not before ${b} ${shown[$b]}." >&2
      bad=1
    fi
  done
  if ((bad)); then
    echo "  WARNING: the research schedule is out of order. Remove old DEADLINE_*_ET / BATCH_CUTOFF_*_ET lines" >&2
    echo "  from ${ENV_FILE} (see docs/runbooks/pause-resume-shutdown.md, research cost section)." >&2
  fi
  return 0
}

# HH:MM (ET) -> weekday cron "M H * * 1-5".
weekday_cron() {
  local at="$1"
  [[ "$at" =~ ^([01][0-9]|2[0-3]):([0-5][0-9])$ ]] || { echo "Invalid start time: $at" >&2; return 1; }
  echo "$((10#${BASH_REMATCH[2]})) $((10#${BASH_REMATCH[1]})) * * 1-5"
}

step_scheduler() {
  log "Cloud Scheduler triggers"
  # PRD D7 (docs/CONTRACTS.md#pipeline-schedule). Market holidays exit 0 with "market closed". Start times come
  # from COLLECT_START_ET / ANALYZE_START_ET / COMPOSE_START_ET (defaults as in services/research config.py; moved
  # an hour earlier in Story 3.12 so the half-price batches have time). Rerun this step after changing them.
  local collect analyze compose
  check_schedule
  collect="$(weekday_cron "$(env_setting COLLECT_START_ET 03:30)")"
  analyze="$(weekday_cron "$(env_setting ANALYZE_START_ET 03:45)")"
  compose="$(weekday_cron "$(env_setting COMPOSE_START_ET 05:45)")"
  upsert_schedule research-collect-weekdays research-collect "$collect"
  upsert_schedule research-analyze-weekdays research-analyze "$analyze"
  upsert_schedule research-compose-weekdays research-compose "$compose"
  # All day, every day: local delivery times run to 21:00 (PRD D8), which is past midnight ET for Pacific and
  # Hawaii. A run with nothing due is a cheap no-op. (No missed-stage watchdog exists yet: a stage that never
  # starts raises no alert.)
  upsert_schedule research-deliver-every-15m research-deliver "*/15 * * * *"
  # Not yet: research-summary (30 3 * * 2-6) waits for its research stage. Weekend recap is out of the MVP (D6).
}

step_alerts() {
  log "Alerting"
  if [[ -z "$ALERT_EMAIL" ]]; then
    echo "  ALERT_EMAIL not set; skipping"
    return
  fi
  local channel policy_file existing
  channel="$(g beta monitoring channels list \
    --filter="type=\"email\" AND labels.email_address=\"${ALERT_EMAIL}\"" --format='value(name)' | head -n1)"
  if [[ -z "$channel" ]]; then
    channel="$(g beta monitoring channels create --display-name="Investing Brief alerts (${ALERT_EMAIL})" \
      --type=email --channel-labels="email_address=${ALERT_EMAIL}" --format='value(name)')"
  fi
  echo "  notification channel: $channel"

  policy_file="$(mktemp)"
  cat >"$policy_file" <<EOF
{
  "displayName": "${ALERT_POLICY_NAME}",
  "combiner": "OR",
  "conditions": [
    {
      "displayName": "Research job errors, failed executions, or task timeouts; chat service ALERT logs",
      "conditionMatchedLog": {
        "filter": "(resource.type=\"cloud_run_job\" AND resource.labels.job_name=~\"^research-\" AND (severity>=ERROR OR (log_id(\"run.googleapis.com/varlog/system\") AND textPayload=~\"(?i)(timeout|timed out|failed to complete|non-zero exit|exit code)\"))) OR (resource.type=\"cloud_run_revision\" AND resource.labels.service_name=\"${CHAT_SERVICE}\" AND textPayload:\"ALERT \")"
      }
    }
  ],
  "alertStrategy": {
    "notificationRateLimit": { "period": "900s" },
    "autoClose": "86400s"
  },
  "notificationChannels": ["${channel}"],
  "documentation": {
    "mimeType": "text/markdown",
    "content": "A research Cloud Run Job logged an error or an execution failed. Open Cloud Run > Jobs > Executions to see which stage, fix the cause, and rerun it with: gcloud run jobs execute JOB_NAME --region ${REGION}"
  }
}
EOF
  existing="$(g alpha monitoring policies list --filter="displayName=\"${ALERT_POLICY_NAME}\"" \
    --format='value(name)' | head -n1)"
  if [[ -n "$existing" ]]; then
    g alpha monitoring policies update "$existing" --policy-from-file="$policy_file" >/dev/null
    echo "  updated alert policy"
  else
    g alpha monitoring policies create --policy-from-file="$policy_file" >/dev/null
    echo "  created alert policy"
  fi
  rm -f "$policy_file"
}

step_kb() {
  log "Knowledge-base ingest (corpus_version ${KB_VERSION})"
  local mounts flags
  mounts="$(secret_mounts DATABASE_URL VOYAGE_API_KEY)"
  flags=(--region "$REGION" --image "$(image chat)" --service-account "$RUNTIME_SA" --tasks 1 --max-retries 0
    --task-timeout 15m --command=python "--args=-m,chat.kb.ingest,--corpus-version,${KB_VERSION}")
  if [[ -n "$mounts" ]]; then flags+=(--set-secrets "$mounts"); fi
  g run jobs deploy chat-kb-ingest "${flags[@]}"
  g run jobs execute chat-kb-ingest --region "$REGION" --wait
}

# ---------------------------------------------------------------------------

main() {
  local steps=("$@")
  if [[ ${#steps[@]} -eq 0 || "${steps[0]}" == "all" ]]; then
    steps=(apis registry accounts build secrets chat jobs scheduler alerts)
  fi

  if [[ -z "$TAG" ]]; then
    if [[ " ${steps[*]} " == *" build "* ]]; then TAG="$(date -u +%Y%m%d-%H%M%S)"; else TAG="latest"; fi
  fi

  local step
  for step in "${steps[@]}"; do
    case "$step" in
      apis | registry | accounts | build | secrets | chat | jobs | scheduler | alerts | kb) "step_${step}" ;;
      *)
        echo "Unknown step: $step" >&2
        sed -n '2,23p' "${BASH_SOURCE[0]}" >&2
        exit 2
        ;;
    esac
  done
  log "Done (project ${PROJECT_ID}, region ${REGION}, image tag ${TAG})"
}

main "$@"
