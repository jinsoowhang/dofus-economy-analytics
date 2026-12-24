#!/usr/bin/env bash
# Run from the VPS checkout after building the release image and applying migrations.
set -euo pipefail

release_directory="$(realpath -e "${1:?Pass the pinned release directory}")"
report_path="${2:?Pass a private path for the audit report}"
runtime_env="${DOFUS_DEPLOY_ENV_FILE:-/etc/dofus-touch-economy/app.env}"

docker compose --env-file "$runtime_env" -f deploy/compose.yml -f deploy/compose.public.yml \
  run --rm --no-deps -T -v "$release_directory:/release:ro" \
  app dofus-audit-pc-recipes --pinned-release /release --verify > "$report_path" || {
    echo "Tal Kasha recipe verification failed. Review $report_path before deploying." >&2
    exit 1
  }
echo "Tal Kasha recipe verification passed. Report at $report_path"
