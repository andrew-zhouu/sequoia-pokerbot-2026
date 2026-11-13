#!/usr/bin/env bash
# Upload a No Limit 2026 bot from the build box and wait until it is the team's active bot.
#
# Usage: ./upload_bot.sh [REMOTE_PATH]
#   REMOTE_PATH  file on the build box, relative to ~/work (default: bot/agent.py).
#                A .zip (e.g. from `poker-agent pack`) is uploaded as is.
#
# Runs on this PC: the API key never goes to the build box. It is read from
# %APPDATA%\no-limit-2026\api-key (or ~/.config/no-limit-2026/api-key) and passed to curl
# through a temporary owner-only header file, never on the command line.
#
# Request format taken from the tournament site's own upload code:
#   POST /api/teams/<team>/submissions?filename=<name>, raw bytes, application/octet-stream.
set -euo pipefail

SITE="https://pokerbot.sequoiacap.com/tournament/api"
TEAM="aebd0e21-2962-4b1e-88b5-91cafcfa2d60"
HOST="no-limit-2026-build"
REMOTE="${1:-bot/agent.py}"
TIMEOUT_S=600

if [[ -n "${APPDATA:-}" && -f "$APPDATA/no-limit-2026/api-key" ]]; then
  KEYFILE="$APPDATA/no-limit-2026/api-key"
else
  KEYFILE="$HOME/.config/no-limit-2026/api-key"
fi
[[ -f "$KEYFILE" ]] || { echo "No saved API key at $KEYFILE" >&2; exit 1; }

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
chmod 700 "$WORK"
HDR="$WORK/auth"
( umask 077; printf 'Authorization: Bearer %s\n' "$(tr -d '\r\n' < "$KEYFILE")" > "$HDR" )

api() { curl -sS -H @"$HDR" "$@"; }
field() { sed -nE "s/.*\"$1\": *\"?([^\",}]*)\"?.*/\1/p" | head -1; }

NAME="$(basename "$REMOTE")"
echo "== Checking $REMOTE on the build box"
ssh "$HOST" "cd ~/work/starter-kit && .venv/bin/poker-agent check ../$REMOTE" > "$WORK/check.json" \
  || { echo "poker-agent check failed:" >&2; cat "$WORK/check.json" >&2; exit 1; }
LOCAL_SHA="$(field sha256 < "$WORK/check.json")"
echo "   check passed, sha256 $LOCAL_SHA"

scp -q "$HOST:work/$REMOTE" "$WORK/$NAME"

echo "== Uploading $NAME ($(wc -c < "$WORK/$NAME") bytes)"
for attempt in 1 2 3 4; do
  CODE=$(api -X POST -H "Content-Type: application/octet-stream" -H "X-Poker-Glyphs: default" \
    --data-binary @"$WORK/$NAME" -o "$WORK/upload.json" -w '%{http_code}' \
    "$SITE/teams/$TEAM/submissions?filename=$NAME")
  [[ "$CODE" == 429 ]] || break
  WAIT=$(grep -oE 'again in [0-9]+' "$WORK/upload.json" | grep -oE '[0-9]+' || echo 30)
  echo "   rate limited; retrying in $((WAIT + 2))s"
  sleep $((WAIT + 2))
done
if [[ "$CODE" != 2* ]]; then
  echo "Upload failed (HTTP $CODE):" >&2; cat "$WORK/upload.json" >&2; echo >&2; exit 1
fi
ID="$(field id < "$WORK/upload.json")"
echo "   submission $ID created"

echo "== Waiting for validation"
deadline=$((SECONDS + TIMEOUT_S))
while :; do
  api "$SITE/teams/$TEAM/submissions" > "$WORK/list.json"
  ITEM="$(tr '{' '\n' < "$WORK/list.json" | grep "\"id\":\"$ID\"" || true)"
  STATUS="$(field status <<< "$ITEM")"
  echo "   status: ${STATUS:-unknown}"
  case "$STATUS" in
    ready) break ;;
    validating|queued|pending|checking|"") ;;
    *) echo "Submission not accepted: $ITEM" >&2; exit 1 ;;
  esac
  (( SECONDS < deadline )) || { echo "Timed out waiting for validation" >&2; exit 1; }
  sleep 5
done

ACTIVE="$(api "$SITE/teams/$TEAM" | field active_submission_id)"
if [[ "$ACTIVE" != "$ID" ]]; then
  echo "== Ready but not active (active is $ACTIVE); activating $ID"
  api -X PATCH -H "Content-Type: application/json" -H "X-Poker-Glyphs: default" \
    -d "{\"active_submission_id\":\"$ID\"}" "$SITE/teams/$TEAM" > /dev/null
  ACTIVE="$(api "$SITE/teams/$TEAM" | field active_submission_id)"
fi
[[ "$ACTIVE" == "$ID" ]] || { echo "Activation failed: active is $ACTIVE" >&2; exit 1; }
echo "== ACTIVE: submission $ID ($NAME, sha256 $LOCAL_SHA)"
