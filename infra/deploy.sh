#!/usr/bin/env bash
# Deploy the Investing Brief backend (chat service + research jobs) to Google Cloud.
#
#   PROJECT_ID=my-proj REGION=us-east1 ALERT_EMAIL=me@example.com ./infra/deploy.sh            # everything
#   PROJECT_ID=my-proj ./infra/deploy.sh build chat                                            # selected steps
#
# Steps (run in this order for "all"):
#   apis       enable required Google APIs
#   registry   create the Artifact Registry Docker repository
#   accounts   create the runtime, chat, and scheduler service accounts; grant roles and per-secret access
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
#   TAG (build: UTC timestamp; otherwise latest), CHAT_MIN_INSTANCES (0), KB_VERSION (today),
#   CHAT_RUN_AS (ib-runtime | ib-chat; default ib-runtime, see "Chat service account" below)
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
# Chat service account. ib-chat can read only the chat secrets, but the Claude Console federation rule
# (gcp-ib-runtime) matches ib-runtime's numeric ID, so chat signing in to Claude as ib-chat needs a second
# rule for ib-chat first. Until then chat runs as ib-runtime (the default). Switch with CHAT_RUN_AS=ib-chat
# once that rule exists. docs/runbooks/founder-setup-values.md#security-hardening-2026-10-05.
CHAT_RUN_AS="${CHAT_RUN_AS:-ib-runtime}"
case "$CHAT_RUN_AS" in
  ib-runtime | ib-chat) ;;
  *)
    echo "CHAT_RUN_AS must be ib-runtime or ib-chat, not: $CHAT_RUN_AS" >&2
    exit 2
    ;;
esac
CHAT_SA="${CHAT_RUN_AS}@${PROJECT_ID}.iam.gserviceaccount.com"
CHAT_ONLY_SA="ib-chat@${PROJECT_ID}.iam.gserviceaccount.com"
# The scheduler may start only these jobs (run.invoker per job, not project-wide).
SCHEDULED_JOBS=(research-collect research-analyze research-compose research-deliver)
ALERT_POLICY_NAME="Investing Brief: research job failures"

# Secret Manager keys mounted as env vars (only keys that exist in Secret Manager are mounted).
# No ANTHROPIC_API_KEY: Cloud Run signs in to Claude with Workload Identity (the ANTHROPIC_* IDs below), and a
# key would take precedence over it. A local .env key is never uploaded.
# Chat also gets DATABASE_URL, mounted from the CHAT_DATABASE_URL secret (the least-privilege chat_service
# login, migration 20261005010000) when that secret exists, else from DATABASE_URL (the admin login).
CHAT_SECRET_KEYS=(
  CHAT_SERVICE_SHARED_SECRET VOYAGE_API_KEY TWILIO_ACCOUNT_SID TWILIO_AUTH_TOKEN
  SENTRY_DSN
)
CHAT_DB_SECRET_KEYS=(CHAT_DATABASE_URL DATABASE_URL)
KB_SECRET_KEYS=(DATABASE_URL VOYAGE_API_KEY)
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
  DEADLINE_COLLECT_ET DEADLINE_ANALYZE_ET DEADLINE_MACRO_ET DEADLINE_SECTOR_ET DEADLINE_COMPOSE_ET DEADLINE_REVIEW_ET
  BATCH_FALLBACK_MARGIN_MINUTES SECTOR_WAKE_MIN_IMPORTANCE TECHNICALS_ENABLED=false
  RESEARCH_BATCH_ENABLED=true BATCH_CUTOFF_SECTOR_ET BATCH_CUTOFF_ANALYZE_ET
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
  set_cleanup_policy
}

# infra/artifact-cleanup-policy.json: per image, keep the 5 newest versions and :latest; delete anything else
# older than 7 days. Every deploy runs the newest build (or :latest), so deployed images are always kept;
# rolling back further than 5 builds and 7 days means rebuilding. Setting it again is a no-op.
set_cleanup_policy() {
  g artifacts repositories set-cleanup-policies "$REPO" --location "$REGION" \
    --policy "$ROOT_DIR/infra/artifact-cleanup-policy.json" --no-dry-run >/dev/null
  echo "  cleanup policy: keep 5 newest + latest per image, delete the rest after 7 days"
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

# Names of the secrets that exist in Secret Manager, one per line.
existing_secrets() { g secrets list --format='value(name.basename())'; }

# SA KEY... -> secretAccessor on each listed secret that exists (per secret, not project-wide). Idempotent.
grant_secret_access() {
  local sa="$1" existing key granted=()
  shift
  existing="$(existing_secrets)"
  for key in "$@"; do
    grep -qx "$key" <<<"$existing" || continue
    [[ " ${granted[*]} " == *" $key "* ]] && continue
    g secrets add-iam-policy-binding "$key" --member "serviceAccount:${sa}" \
      --role roles/secretmanager.secretAccessor >/dev/null
    granted+=("$key")
  done
  echo "  secretAccessor -> ${sa%%@*} on: ${granted[*]:-(none yet)}"
}

# Per-secret access for every workload. Chat gets only the database secret it mounts (chat_db_secret).
grant_all_secret_access() {
  grant_secret_access "$RUNTIME_SA" "${RESEARCH_SECRET_KEYS[@]}" "${KB_SECRET_KEYS[@]}"
  grant_secret_access "$CHAT_ONLY_SA" "${CHAT_SECRET_KEYS[@]}" "$(chat_db_secret)"
  if [[ "$CHAT_SA" != "$CHAT_ONLY_SA" ]]; then
    grant_secret_access "$CHAT_SA" "${CHAT_SECRET_KEYS[@]}" "$(chat_db_secret)"
  fi
}

# JOB -> the scheduler may start this one job. Idempotent.
grant_job_invoker() {
  g run jobs add-iam-policy-binding "$1" --region "$REGION" --member "serviceAccount:${SCHEDULER_SA}" \
    --role roles/run.invoker >/dev/null
  echo "  run.invoker -> ib-scheduler on job $1"
}

step_accounts() {
  log "Service accounts"
  ensure_sa ib-runtime "Investing Brief runtime (research jobs; chat until CHAT_RUN_AS=ib-chat)"
  ensure_sa ib-chat "Investing Brief chat service"
  ensure_sa ib-scheduler "Investing Brief Cloud Scheduler invoker"
  # Secret access is granted per secret (grant_all_secret_access) and the scheduler's run.invoker per job
  # (grant_job_invoker, in steps jobs and scheduler). Older versions of this script granted both project-wide;
  # that access stays until removed by hand (docs/runbooks/founder-setup-values.md#security-hardening-2026-10-05).
  grant "$RUNTIME_SA" roles/logging.logWriter
  grant "$CHAT_ONLY_SA" roles/logging.logWriter
  grant_all_secret_access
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
  set_cleanup_policy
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
    if [[ -z "$value" || " ${CHAT_SECRET_KEYS[*]} ${CHAT_DB_SECRET_KEYS[*]} ${RESEARCH_SECRET_KEYS[*]} " != *" $key "* ]]; then
      continue
    fi
    upsert_secret "$key" "$value"
  done < <(read_env_file)
  grant_all_secret_access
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
    SMS_ENABLED | PIPELINE_ENABLED | COMMENTARY_SECTION_ENABLED | LINK_TRACKING_ENABLED | TECHNICALS_ENABLED | RESEARCH_BATCH_ENABLED) [[ "$value" =~ ^(true|false)$ ]] ;;
    DEADLINE_*_ET | BATCH_CUTOFF_*_ET) [[ "$value" =~ ^([01][0-9]|2[0-3]):[0-5][0-9]$ ]] ;;
    CHAT_DAILY_MESSAGE_CAP | CHAT_SMS_DAILY_MESSAGE_CAP | BATCH_FALLBACK_MARGIN_MINUTES) [[ "$value" =~ ^[0-9]+$ ]] ;;
    SECTOR_WAKE_MIN_IMPORTANCE) [[ "$value" =~ ^[1-5]$ ]] ;;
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

# Prints --set-secrets value "K=K:latest,..." for the given keys that exist in Secret Manager. An entry
# ENV=SECRET mounts the secret SECRET as the env var ENV.
secret_mounts() {
  local existing entry env secret out=()
  existing="$(existing_secrets)"
  for entry in "$@"; do
    env="${entry%%=*}"
    secret="${entry#*=}"
    if grep -qx "$secret" <<<"$existing"; then out+=("${env}=${secret}:latest"); fi
  done
  local IFS=,
  echo "${out[*]}"
}

# The secret chat's DATABASE_URL comes from: CHAT_DATABASE_URL (chat_service login) once it exists.
chat_db_secret() {
  if existing_secrets | grep -qx CHAT_DATABASE_URL; then echo CHAT_DATABASE_URL; else echo DATABASE_URL; fi
}

step_chat() {
  log "Deploying Cloud Run service ${CHAT_SERVICE} (as ${CHAT_RUN_AS})"
  local mounts flags env db_secret
  db_secret="$(chat_db_secret)"
  grant_secret_access "$CHAT_SA" "$db_secret" "${CHAT_SECRET_KEYS[@]}"
  mounts="$(secret_mounts "DATABASE_URL=${db_secret}" "${CHAT_SECRET_KEYS[@]}")"
  env="$(plain_env "${CHAT_ENV_KEYS[@]}")"
  echo "  env: $(key_names "${env#^|^}" '|')"
  echo "  secrets: $(key_names "$mounts" ',') (DATABASE_URL from secret ${db_secret})"
  # --no-cpu-throttling: slow SMS replies finish in a background thread after the webhook returns.
  flags=(
    --region "$REGION" --image "$(image chat)" --service-account "$CHAT_SA"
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
  if [[ " ${SCHEDULED_JOBS[*]} " == *" $name "* ]]; then grant_job_invoker "$name"; fi
}

step_jobs() {
  log "Deploying Cloud Run Jobs"
  grant_secret_access "$RUNTIME_SA" "${RESEARCH_SECRET_KEYS[@]}"
  # The research image's ENTRYPOINT is `python -m research.run`, so jobs pass only its flags; `--command=`
  # resets any earlier command override. `--stage a,b` runs stages in pipeline order. ^@^ switches gcloud's
  # list delimiter so the comma inside the stage list survives. Values starting with "-" must use
  # --flag=value so gcloud doesn't parse them as flags.
  # Timeouts per docs/architecture.md section 16 and the stage deadlines in docs/CONTRACTS.md#pipeline-schedule.
  # A task that hits its timeout fails the execution, which the job-failure alert reports. No retries: a retry
  # would start past the stage deadline (each stage degrades at its deadline instead), and a retried deliver
  # could re-send messages that already went out.
  deploy_job research-collect 15m 0 --command= --args=--stage,collect
  deploy_job research-analyze 65m 0 --command= "--args=^@^--stage@analyze,macro"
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
  )
  if g scheduler jobs describe "$name" --location "$REGION" >/dev/null 2>&1; then
    g scheduler jobs update http "$name" "${flags[@]}" >/dev/null
    echo "  updated $name ($cron $SCHEDULE_TZ)"
  else
    g scheduler jobs create http "$name" "${flags[@]}" >/dev/null
    echo "  created $name ($cron $SCHEDULE_TZ)"
  fi
}

step_scheduler() {
  log "Cloud Scheduler triggers"
  local job
  for job in "${SCHEDULED_JOBS[@]}"; do grant_job_invoker "$job"; done
  # PRD D7 (docs/CONTRACTS.md#pipeline-schedule). Market holidays exit 0 with "market closed".
  upsert_schedule research-collect-weekdays research-collect "30 4 * * 1-5"
  upsert_schedule research-analyze-weekdays research-analyze "45 4 * * 1-5"
  upsert_schedule research-compose-weekdays research-compose "45 5 * * 1-5"
  # All day, every day: local delivery times run to 21:00 (PRD D8), which is past midnight ET for Pacific and
  # Hawaii. A run with nothing due is a cheap no-op, and deliver also runs the missed-stage watchdog.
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
  # The ingest rewrites kb_chunks, which chat_service may only read, so it keeps the admin DATABASE_URL.
  grant_secret_access "$RUNTIME_SA" "${KB_SECRET_KEYS[@]}"
  mounts="$(secret_mounts "${KB_SECRET_KEYS[@]}")"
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
        sed -n '2,24p' "${BASH_SOURCE[0]}" >&2
        exit 2
        ;;
    esac
  done
  log "Done (project ${PROJECT_ID}, region ${REGION}, image tag ${TAG})"
}

main "$@"
