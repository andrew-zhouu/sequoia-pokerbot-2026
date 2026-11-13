#!/usr/bin/env bash
# Upload a bot straight from this machine (no build box) and wait until it is the team's active bot.
# Usage: tools/upload_local.sh [FILE]   (default bot/agent.py; a .zip from `poker-agent pack` also works)
# The API key is read from ~/.config/no-limit-2026/api-key and passed to curl via an owner-only header file.
set -euo pipefail
SITE="https://pokerbot.sequoiacap.com/tournament/api"
TEAM="aebd0e21-2962-4b1e-88b5-91cafcfa2d60"
FILE="${1:-bot/agent.py}"
KEYFILE="$HOME/.config/no-limit-2026/api-key"
[[ -f "$KEYFILE" ]] || { echo "No saved API key at $KEYFILE" >&2; exit 1; }
[[ -f "$FILE" ]] || { echo "No such file: $FILE" >&2; exit 1; }
WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT; chmod 700 "$WORK"
HDR="$WORK/auth"
( umask 077; printf 'Authorization: Bearer %s\n' "$(tr -d '\r\n' < "$KEYFILE")" > "$HDR" )
api() { curl -sS -H @"$HDR" "$@"; }
field() { sed -nE "s/.*\"$1\": *\"?([^\",}]*)\"?.*/\1/p" | head -1; }
NAME="$(basename "$FILE")"
echo "== Uploading $FILE ($(wc -c < "$FILE") bytes)"
CODE=$(api -X POST -H "Content-Type: application/octet-stream" -H "X-Poker-Glyphs: default" \
  --data-binary @"$FILE" -o "$WORK/upload.json" -w '%{http_code}' "$SITE/teams/$TEAM/submissions?filename=$NAME")
[[ "$CODE" == 2* ]] || { echo "Upload failed (HTTP $CODE):" >&2; cat "$WORK/upload.json" >&2; echo >&2; exit 1; }
ID="$(field id < "$WORK/upload.json")"
echo "   submission $ID created; waiting for the test match"
for _ in $(seq 1 120); do
  ITEM="$(api "$SITE/teams/$TEAM/submissions" | tr '{' '\n' | grep "\"id\":\"$ID\"" || true)"
  STATUS="$(field status <<< "$ITEM")"
  echo "   status: ${STATUS:-unknown}"
  case "$STATUS" in
    ready) break ;;
    validating|queued|pending|checking|"") sleep 5 ;;
    *) echo "Submission not accepted: $ITEM" >&2; exit 1 ;;
  esac
done
ACTIVE="$(api "$SITE/teams/$TEAM" | field active_submission_id)"
if [[ "$ACTIVE" != "$ID" ]]; then
  api -X PATCH -H "Content-Type: application/json" -H "X-Poker-Glyphs: default" \
    -d "{\"active_submission_id\":\"$ID\"}" "$SITE/teams/$TEAM" > /dev/null
  ACTIVE="$(api "$SITE/teams/$TEAM" | field active_submission_id)"
fi
[[ "$ACTIVE" == "$ID" ]] && echo "== Active submission is now $ID" || { echo "Activation failed: active is $ACTIVE" >&2; exit 1; }
