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
      log "pushed $(git rev-parse --short HEAD)"
    else
      log "push rejected, retrying next cycle"
    fi
  elif [ $rc -ne 3 ]; then
    log "update.py failed (exit $rc)"
  fi
  sleep "$INTERVAL"
done
log "past $STOP_AT, updater stopped"
