#!/bin/bash
# Cut the phone parts out of the replay and join them with chapters.
#   FFMPEG=... cortar.sh REPLAY.mp4 OUTPUT.mp4 WORKDIR
set -eu
FF=${FFMPEG:-ffmpeg}
SRC=$1; OUT=$2; W=$3
mkdir -p "$W/parts"
# start end title (replay time)
PARTES="0:00:00 0:08:35 Prueba_antes_de_empezar
0:09:04 0:31:28 Suelo
0:35:26 0:49:29 Arzones
1:07:28 1:23:12 Anillas
1:39:19 1:53:30 Salto
2:13:23 2:26:00 Paralelas
2:47:57 2:59:23 Barra"
> "$W/lista.txt"
printf ';FFMETADATA1\ntitle=Sudamericano 2026 - GAM Infantil - stream de Simon\n' > "$W/capitulos.txt"
pos=0; i=0
secs() { IFS=: read -r h m s <<< "$1"; echo $((10#$h*3600 + 10#$m*60 + 10#$s)); }
while read -r a b titulo; do
  i=$((i+1)); p="$W/parts/$(printf %02d $i).mp4"
  "$FF" -nostdin -loglevel error -y -ss "$a" -to "$b" -i "$SRC" -c:v libx264 -preset medium -crf 18 \
    -pix_fmt yuv420p -c:a aac -b:a 128k -ar 44100 -movflags +faststart "$p"
  echo "file '$p'" >> "$W/lista.txt"
  d=$(( $(secs "$b") - $(secs "$a") ))
  printf '[CHAPTER]\nTIMEBASE=1/1000\nSTART=%d\nEND=%d\ntitle=%s\n' "$((pos * 1000))" "$(((pos + d) * 1000))" "${titulo//_/ }" >> "$W/capitulos.txt"
  pos=$((pos + d))
  echo "$(date +%T) part $i ($titulo) done"
done <<< "$PARTES"
"$FF" -nostdin -loglevel error -y -f concat -safe 0 -i "$W/lista.txt" -i "$W/capitulos.txt" -map 0 -map_metadata 1 \
  -map_chapters 1 -c copy -movie_timescale 1000 -movflags +faststart "$OUT"
echo "$(date +%T) done: $OUT"
