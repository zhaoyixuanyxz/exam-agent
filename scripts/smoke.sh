#!/usr/bin/env bash
# Shallow + deep smoke. Usage: smoke.sh [base-url]
# Caller must export GATE_USER and GATE_PASSWORD (e.g. source .env.deploy on VPS).
# Retries: compose "Started" is not the same as the app listening.
set -euo pipefail
BASE="${1:-http://127.0.0.1}"
TRIES="${SMOKE_TRIES:-30}"
SLEEP="${SMOKE_SLEEP:-1}"

tmp="$(mktemp)"
jar="$(mktemp)"
trap 'rm -f "$tmp" "$jar"' EXIT

ok=0
for _ in $(seq 1 "$TRIES"); do
  if curl -sf "$BASE/" >/dev/null \
    && curl -sf -c "$jar" -b "$jar" -o /dev/null -X POST "$BASE/api/login" \
      -H "Content-Type: application/json" \
      -d "{\"username\":\"${GATE_USER:?}\",\"password\":\"${GATE_PASSWORD:?}\"}" \
    && code="$(curl -sf -c "$jar" -b "$jar" -o "$tmp" -w "%{http_code}" -X POST "$BASE/api/conversations" \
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
  echo "smoke failed after ${TRIES} tries: GET ${BASE}/, login, or POST /api/conversations" >&2
  exit 1
fi
echo "smoke ok $BASE"