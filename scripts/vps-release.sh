#!/usr/bin/env bash
# Run on the VPS after git is already at the target SHA (CI pulls first).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

IMAGE="${COMPOSE_IMAGE:-exam-agent-exam-agent}"
SHA="$(git rev-parse --short HEAD)"
PREV=""
if [[ -f .last-good-sha ]]; then
  PREV="$(tr -d '[:space:]' < .last-good-sha)"
fi

docker compose up -d --build
docker tag "${IMAGE}:latest" "exam-agent:sha-${SHA}"

set -a
[ -f .env.deploy ] && . ./.env.deploy
set +a

if ! bash scripts/smoke.sh http://127.0.0.1; then
  echo "smoke failed at ${SHA}" >&2
  if [[ -n "$PREV" ]]; then
    echo "rolling back to exam-agent:sha-${PREV}" >&2
    docker tag "exam-agent:sha-${PREV}" "${IMAGE}:latest"
    docker compose up -d --no-build
    bash scripts/smoke.sh http://127.0.0.1 || true
  fi
  exit 1
fi

printf '%s\n' "$SHA" > .last-good-sha
echo "released ${SHA}"
