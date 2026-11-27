#!/bin/bash
# Keeps the site live from this machine: every INTERVAL seconds run
# update.py, and when it rewrote data.json, commit and push it (the push
# triggers the Pages deploy). One instance at a time; stops by itself after
# STOP_AT, once the competition is over.
#
#   nohup scripts/run_updater.sh >> updater.log 2>&1 &
set -u
cd "$(dirname "$0")/.." || exit 1
INTERVAL="${INTERVAL:-20}"
STOP_AT="${STOP_AT:-2026-11-30T12:00:00Z}"
PIDFILE=/tmp/sudamericano-gam-2026-updater.pid

log() { echo "$(date '+%F %T') $*"; }

if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  log "already running as pid $(cat "$PIDFILE"), not starting another"
  exit 0
fi
echo $$ > "$PIDFILE"
trap 'rm -f "$PIDFILE"' EXIT
# On AC power, keep the Mac awake for as long as this runs.
caffeinate -s -w $$ &

SITE="https://thiblahute.github.io/sudamericano-gam-2026"
REPO="thiblahute/sudamericano-gam-2026"
version() { python3 -c 'import json,sys; print(json.load(sys.stdin)["version"])' 2>/dev/null; }
last_push=0
last_redeploy=0

stop=$(date -j -u -f "%Y-%m-%dT%H:%M:%SZ" "$STOP_AT" +%s)
log "updater started (pid $$), every ${INTERVAL}s until $STOP_AT"

while [ "$(date +%s)" -lt "$stop" ]; do
  # Follow main (code changes); local commits are always pushed or
  # regenerated on the next cycle, so the reset never loses anything.
  git fetch -q origin main && git reset -q --hard origin/main
  python3 -I scripts/update.py
  rc=$?
  if [ $rc -eq 0 ]; then
    git add data.json
    git commit -qm "Notas $(date -u +%H:%M:%S)"
    if git push -q origin HEAD:main; then
      last_push=$(date +%s)
      log "pushed $(git rev-parse --short HEAD)"
    else
      log "push rejected, retrying next cycle"
    fi
  elif [ $rc -ne 3 ]; then
    log "update.py failed (exit $rc)"
  fi
  # Self-heal: if the site still serves an older data.json well after our
  # last push (a deploy failed), ask for a redeploy.
  now=$(date +%s)
  if [ $((now - last_push)) -gt 90 ] && [ $((now - last_redeploy)) -gt 120 ]; then
    live=$(curl -s --max-time 10 "$SITE/data.json?t=$now" | version)
    mine=$(version < data.json)
    if [ -n "$live" ] && [ -n "$mine" ] && [ "$live" != "$mine" ]; then
      gh workflow run pages.yml -R "$REPO" >/dev/null 2>&1 \
        && log "site behind (live $live, ours $mine), redeploy requested"
      last_redeploy=$now
    fi
  fi
  sleep "$INTERVAL"
done
log "past $STOP_AT, updater stopped"
