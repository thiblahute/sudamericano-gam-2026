#!/bin/bash
# Local update loop: refetch CONSUGISOFT results, rebuild data.json, and
# push to thiblahute/sudamericano-gam-2026 once a minute.
# Usage: nohup scripts/update_loop.sh >> <log> 2>&1 &
set -u
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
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
        git push -q 2>/dev/null && {
          curl -s -o /dev/null "https://purge.jsdelivr.net/gh/thiblahute/sudamericano-gam-2026@main/data.json"
          curl -s -o /dev/null "https://purge.jsdelivr.net/gh/thiblahute/sudamericano-gam-2026@main/app.js"
          curl -s -o /dev/null "https://purge.jsdelivr.net/gh/thiblahute/sudamericano-gam-2026@main/index.html"
          echo "pushed+purged $(date -u +%FT%TZ)"
          break;
        }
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
