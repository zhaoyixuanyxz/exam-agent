#!/usr/bin/env bash
# Shallow + deep smoke. Usage: smoke.sh [base-url]
set -euo pipefail
BASE="${1:-http://127.0.0.1}"
curl -sf "$BASE/" >/dev/null
tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT
code="$(curl -sf -o "$tmp" -w "%{http_code}" -X POST "$BASE/api/conversations" \
  -H "Content-Type: application/json" -d "{}")"
test "$code" = "200"
python3 -c "import json,sys; d=json.load(open(sys.argv[1])); assert d.get('conversation_id')" "$tmp"
echo "smoke ok $BASE"
