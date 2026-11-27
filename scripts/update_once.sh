#!/bin/bash
# One update cycle: refetch CONSUGISOFT results, rebuild data.json, push.
# Called by launchd every 30s (see cl.sudamericano.update.plist).
set -u
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
LOCK="/tmp/sudamericano-update.lock"
LOG="${UPDATE_LOG:-/dev/null}"

if ! mkdir "$LOCK" 2>/dev/null; then
  # stale lock takeover: older than 5 min means a crashed cycle left it
  if [ -n "$(find "$LOCK" -maxdepth 0 -mmin +5 2>/dev/null)" ]; then
    rmdir "$LOCK" && mkdir "$LOCK"
  else
    echo "$(date -u +%FT%TZ) skipped, previous cycle still running"
    exit 0
  fi
fi
trap 'rmdir "$LOCK" 2>/dev/null' EXIT

cd "$REPO_DIR" || exit 1
git fetch -q origin 2>/dev/null
git reset -q --hard origin/main 2>/dev/null

python3 scripts/fetch_data.py > /dev/null 2>&1 \
  && python3 scripts/build_site.py > /dev/null 2>&1

git add -A
if ! git diff --cached --quiet; then
  git commit -qm "results update $(date -u +%FT%TZ)"
  ok=0
  for i in 1 2 3; do
    git push -q 2>/dev/null && { ok=1; break; }
    git fetch -q origin 2>/dev/null
    git reset -q --hard origin/main 2>/dev/null
    python3 scripts/build_site.py > /dev/null 2>&1
    git add -A
    git commit -qm "results update $(date -u +%FT%TZ)" 2>/dev/null
  done
  [ "$ok" = 1 ] && echo "$(date -u +%FT%TZ) pushed" || echo "$(date -u +%FT%TZ) PUSH FAILED"
else
  echo "$(date -u +%FT%TZ) no change"
fi
