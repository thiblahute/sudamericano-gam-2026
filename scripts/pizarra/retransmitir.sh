#!/bin/bash
# Relay a live YouTube stream, untouched (720p video + audio, no re-encoding),
# to an RTMP output such as the broadcast's backup ingest. Fetches fresh
# stream URLs and starts again whenever ffmpeg stops.
#
#   FFMPEG=/path/to/ffmpeg scripts/pizarra/retransmitir.sh SOURCE_URL RTMP_URL
SRC=$1
OUT=$2
FF=${FFMPEG:-ffmpeg}
log() { echo "$(date '+%F %T') $*"; }
while true; do
  urls=$(yt-dlp --no-warnings --socket-timeout 20 -f '311+234/bestvideo[height<=720]+bestaudio' -g "$SRC" 2>&1)
  v=$(echo "$urls" | sed -n 1p)
  a=$(echo "$urls" | sed -n 2p)
  case "$v$a" in
    http*http*)
      log "relaying $SRC"
      "$FF" -loglevel warning -live_start_index -1 -i "$v" -live_start_index -1 -i "$a" \
        -map 0:v -map 1:a -c copy -f flv "$OUT"
      log "ffmpeg stopped ($?), restarting";;
    *) log "no stream URL: $(echo "$urls" | tail -1)";;
  esac
  sleep 3
done
