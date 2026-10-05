#!/usr/bin/env bash
# Regenerate the hash-locked requirements for both Python services (needs uv: `pip install uv`).
#
#   bash scripts/lock_python_deps.sh            # keep current pins where pyproject.toml still allows them
#   UPGRADE=1 bash scripts/lock_python_deps.sh  # move every pin to the newest allowed version
#
# requirements.lock      runtime deps + the hatchling build backend; the Dockerfiles install it with
#                        `pip install --require-hashes`, then the service itself with --no-deps.
# requirements-dev.lock  the same plus the dev extra (pytest, ruff, ...); CI installs it the same way.
# Locked for the images and CI runners: Linux x86_64, Python 3.12.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
upgrade=()
if [[ -n "${UPGRADE:-}" ]]; then upgrade=(--upgrade); fi

for svc in chat research; do
  cd "$ROOT_DIR/services/$svc"
  common=(pyproject.toml requirements-build.in --generate-hashes --python-version 3.12
    --python-platform x86_64-manylinux_2_28 --custom-compile-command "bash scripts/lock_python_deps.sh"
    --quiet "${upgrade[@]}")
  uv pip compile "${common[@]}" -o requirements.lock
  uv pip compile "${common[@]}" --extra dev -o requirements-dev.lock
  echo "locked services/$svc"
done
