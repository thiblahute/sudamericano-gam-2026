#!/bin/bash
# Local update loop: refetch CONSUGISOFT results, rebuild data.json, and
# push to thiblahute/sudamericano-gam-2026 every ~30s. Single instance
# enforced with a lock. Runs until killed.
set -u
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
LOCK="/tmp/sudamericano-update.lock"
if ! mkdir "$LOCK" 2>/dev/null; then
  # stale lock takeover: older than 15 min means a crashed loop left it
  if [ -n "$(find "$LOCK" -maxdepth 0 -mmin +15 2>/dev/null)" ]; then
    rmdir "$LOCK" && mkdir "$LOCK"
  else
    echo "another update loop is already running, exiting"
    exit 0
  fi
fi
trap 'rmdir "$LOCK" 2>/dev/null' EXIT
cd "$REPO_DIR"

while true; do
  {
    git fetch -q origin 2>/dev/null
    git reset -q --hard origin/main 2>/dev/null   # publish repo is a mirror; remote wins

    python3 scripts/fetch_data.py > /dev/null 2>&1 \
      && python3 scripts/build_site.py > /dev/null 2>&1

    git add -A
    if ! git diff --cached --quiet; then
      git commit -qm "results update $(date -u +%FT%TZ)"
      for i in 1 2 3; do
        git push -q 2>/dev/null && { echo "pushed $(date -u +%FT%TZ)"; break; }
        git fetch -q origin 2>/dev/null
        git reset -q --hard origin/main 2>/dev/null
        git add -A
        git commit -qm "results update $(date -u +%FT%TZ)" 2>/dev/null
      done
    else
      echo "no change $(date -u +%FT%TZ)"
    fi
  } || echo "ERROR in cycle $(date -u +%FT%TZ)"
  sleep 20
done
