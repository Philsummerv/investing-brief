#!/usr/bin/env bash
# One-time setup for GitHub Codespaces / VS Code dev containers.
set -euo pipefail

[ -f .env ] || cp .env.example .env

if [ -f apps/web/package.json ]; then
  (cd apps/web && npm ci)
fi

for svc in services/research services/chat; do
  if [ -f "$svc/pyproject.toml" ]; then
    python -m venv "$svc/.venv"
    "$svc/.venv/bin/pip" install -q -e "$svc[dev]"
  fi
done

cat <<'EOF'

Setup done. Next steps:
  npx supabase init            # first time only, if supabase/config.toml is missing
  npx supabase start           # local Postgres + Auth (Docker); migrations in supabase/migrations apply automatically
  npx supabase status          # copy API URL, anon key, service_role key into .env
  cd apps/web && npm run dev
EOF
