#!/bin/bash
# What the broadcast shows while the phone is off: a feed sent to YouTube's
# backup ingest, which YouTube uses when the phone (primary) is not sending.
#
#   fondo.sh pizarra     scoreboard loop (every apparatus, General, Equipos)
#   fondo.sh oficial     the official CONSUGI stream, untouched
#   fondo.sh vuelta [N]  N scoreboard rounds (default 1), then the official stream
#   fondo.sh stop        nothing (do this before the phone starts again)
#   fondo.sh estado      what is running
#
# The stream key is read from ~/.config/sudamericano/stream-key.
set -u
cd "$(dirname "$0")/../.." || exit 1
KEY=$(cat ~/.config/sudamericano/stream-key)
OUT="rtmp://b.rtmp.youtube.com/live2?backup=1/$KEY"
OFICIAL=${OFICIAL:-https://www.youtube.com/watch?v=6ErRSQLtGhs}
FFMPEG=${FFMPEG:-$(ls ~/.cache/uv/archive-v0/*/lib/python3.*/site-packages/imageio_ffmpeg/binaries/ffmpeg-macos-* 2>/dev/null | head -1)}
export FFMPEG
LOGS=~/.claude/projects/-Volumes-data-cloud-thibaultsaunier-com-Documents-tasks/logs
log() { echo "$(date '+%F %T') $*" >> "$LOGS/sudamericano-fondo.log"; echo "$(date '+%T') $*"; }

parar() {
  for p in $(pgrep -f 'fondo.sh vuelta'); do [ "$p" != "$$" ] && kill "$p"; done
  pkill -f 'pizarra/retransmitir.sh'
  pkill -f 'pizarra/emitir.py'
  pkill -f 'rtmp://b.rtmp.youtube.com'
  sleep 1
}

pizarra() {
  nohup uv run --quiet --with playwright scripts/pizarra/emitir.py "$OUT" --ffmpeg "$FFMPEG" \
    >> "$LOGS/sudamericano-pizarra.log" 2>&1 &
}

oficial() {
  nohup scripts/pizarra/retransmitir.sh "$OFICIAL" "$OUT" >> "$LOGS/sudamericano-relay.log" 2>&1 &
}

# seconds of one scoreboard round, from the live data (7 s per page of 8)
vuelta_segundos() {
  curl -s "https://thiblahute.github.io/sudamericano-gam-2026/data.json?t=$(date +%s)" | python3 -c '
import json, math, sys
d = json.load(sys.stdin)
cats = [c for c in d["categorias"] if c["genero"] == "M" and c["id"].upper() == "INFANTIL"]
t = 0
for ev in ["SUELO", "ARZONES", "ANILLAS", "SALTO", "PARALELAS", "BARRA", "general", "equipos"]:
    n = max([len(c["eventos"][ev][0]["filas"]) for c in cats if c["eventos"].get(ev)] or [0])
    if n:
        t += math.ceil(n / 8) * 7 + 1.5
print(int(t) + 10)'
}

case "${1:-estado}" in
  pizarra) parar; pizarra; log "scoreboard on";;
  oficial) parar; oficial; log "official stream on";;
  vuelta)
    if [ "${2:-}" != "--ya" ]; then
      n=${2:-1}
      parar
      nohup "$0" vuelta --ya "$n" >> "$LOGS/sudamericano-fondo.log" 2>&1 &
      log "$n scoreboard round(s), then the official stream"
      exit 0
    fi
    n=${3:-1}
    pizarra
    s=$(vuelta_segundos); s=${s:-130}
    s=$(( (s - 10) * n + 10 ))
    log "$n scoreboard round(s), ${s}s"
    sleep "$s"
    pkill -f 'pizarra/emitir.py'; pkill -f 'use_wallclock_as_timestamps'; sleep 1
    oficial
    log "official stream on";;
  stop) parar; log "background feed off";;
  estado)
    pgrep -f 'fondo.sh vuelta' >/dev/null && echo "round in progress"
    pgrep -f 'pizarra/emitir.py' >/dev/null && echo "scoreboard on"
    pgrep -f 'pizarra/retransmitir.sh' >/dev/null && echo "official stream on"
    pgrep -f 'rtmp://b.rtmp.youtube.com' >/dev/null || echo "nothing sent";;
  *) echo "usage: $0 pizarra|oficial|vuelta|stop|estado"; exit 2;;
esac
