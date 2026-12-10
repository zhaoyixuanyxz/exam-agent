#!/usr/bin/env bash
# Shallow + deep smoke. Usage: smoke.sh [base-url]
# Retries: compose "Started" is not the same as the app listening.
set -euo pipefail
BASE="${1:-http://127.0.0.1}"
TRIES="${SMOKE_TRIES:-30}"
SLEEP="${SMOKE_SLEEP:-1}"

tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT

ok=0
for _ in $(seq 1 "$TRIES"); do
  if curl -sf "$BASE/" >/dev/null \
    && code="$(curl -sf -o "$tmp" -w "%{http_code}" -X POST "$BASE/api/conversations" \
      -H "Content-Type: application/json" -d "{}")" \
    && test "$code" = "200" \
    && python3 -c "import json,sys; d=json.load(open(sys.argv[1])); assert d.get('conversation_id')" "$tmp"
  then
    ok=1
    break
  fi
  sleep "$SLEEP"
done

if [[ "$ok" != "1" ]]; then
  echo "smoke failed after ${TRIES} tries: GET ${BASE}/ or POST /api/conversations" >&2
  exit 1
fi
echo "smoke ok $BASE"
