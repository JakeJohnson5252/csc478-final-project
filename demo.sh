#!/usr/bin/env bash
# Usage: set -a; . ./.env; set +a; ./demo.sh [-i] [base_url]
#   -i  interactive: type messages yourself, Ctrl+C or empty line to quit
set -u
INTERACTIVE=0
if [ "${1:-}" = "-i" ]; then INTERACTIVE=1; shift; fi
BASE="${1:-http://localhost:8080}"
: "${MOD_API_KEY:?export MOD_API_KEY first}"

step() { printf '\n\033[1;32m== %s\033[0m\n' "$*"; }
mod() {
  # json.dumps so quotes/backslashes in the message don't break the JSON
  local text; text=$(printf '%s' "$1" | python -c 'import json,sys; print(json.dumps(sys.stdin.read()))')
  curl -s -w '  [HTTP %{http_code}]\n' -X POST "$BASE/moderate" \
    -H "X-API-Key: $MOD_API_KEY" -H 'Content-Type: application/json' \
    -d "{\"text\": $text, \"user_id\": \"${2:-jake}\", \"question_id\": \"q1\"}"
}

if [ "$INTERACTIVE" = 1 ]; then
  echo "Type a message (empty line to quit)."
  while IFS= read -r -p '> ' msg && [ -n "$msg" ]; do
    mod "$msg"
  done
  exit 0
fi

step 'Happy path'
mod 'I love my job!'

step 'Vegetable'
mod 'My job is growing carrots'

step 'Obfuscated'
mod 'C4RR0T'
mod 'c a r r o t'
mod 'brocccoli'

step 'Should NOT flag ("pea" is inside "peace")'
mod 'peace and quiet'

step 'Empty message'
mod ''

step 'No API key'
curl -s -w '  [HTTP %{http_code}]\n' -X POST "$BASE/moderate" \
  -H 'Content-Type: application/json' -d '{"text":"hi","user_id":"jake"}'

step 'GET /flags'
curl -s -H "X-API-Key: $MOD_API_KEY" "$BASE/flags" | python -m json.tool
