#!/usr/bin/env python3
"""Cut the phone parts out of the replay WITHOUT re-encoding, and join them.

    cortar_copia.py VIDEO AUDIO OUTPUT.mp4 WORKDIR [--ffmpeg PATH]

VIDEO and AUDIO are YouTube's separate streams (format 232 and 140) on the
replay's timeline. A stream copy can only start on a keyframe, so each part
starts at the first keyframe inside it and ends at the last one inside it:
a few seconds of the edges may be lost, but no frame from the scoreboard or
the official stream gets in.
"""
import argparse
import os
import subprocess

PARTES = [  # replay time, chapter title
    ("0:00:00", "0:08:35", "Prueba antes de empezar"),
    ("0:09:04", "0:31:28", "Suelo"),
    ("0:35:26", "0:49:29", "Arzones"),
    ("1:07:28", "1:23:12", "Anillas"),
    ("1:39:19", "1:53:30", "Salto"),
    ("2:13:23", "2:26:00", "Paralelas"),
    ("2:47:57", "2:59:23", "Barra"),
]


def seg(t):
    h, m, s = t.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def keyframes(video):
    """Seek points of the file (packets flagged K): a copy can only start there.
    YouTube's files mark only some of their keyframes this way."""
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                          "-show_entries", "packet=pts_time,flags", "-of", "csv=p=0", video],
                         capture_output=True, text=True, check=True).stdout
    return sorted(float(l.split(",")[0]) for l in out.splitlines()
                  if "," in l and "K" in l.split(",")[1] and l.split(",")[0] not in ("", "N/A"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("audio"); ap.add_argument("salida"); ap.add_argument("trabajo")
    ap.add_argument("--ffmpeg", default="ffmpeg")
    a = ap.parse_args()
    os.makedirs(a.trabajo, exist_ok=True)
    kf = keyframes(a.video)
    print(f"{len(kf)} keyframes, typical gap {kf[len(kf)//2 + 1] - kf[len(kf)//2]:.2f}s", flush=True)
    lista, caps, pos = [], [";FFMETADATA1", "title=Sudamericano 2026 - GAM Infantil - stream de Simon"], 0.0
    for i, (ini, fin, titulo) in enumerate(PARTES, 1):
        s, e = seg(ini), seg(fin)
        ks = min(k for k in kf if k >= s)
        ke = max(k for k in kf if k <= e)
        dur = ke - ks
        parte = os.path.abspath(os.path.join(a.trabajo, f"{i:02d}.mp4"))
        subprocess.run([a.ffmpeg, "-nostdin", "-loglevel", "error", "-y",
                        # +10 ms: printed with 3 decimals, ks could fall a hair before
                        # the seek point and ffmpeg would take the previous one (5 s earlier)
                        "-ss", f"{ks + 0.01:.3f}", "-i", a.video, "-ss", f"{ks + 0.01:.3f}", "-i", a.audio,
                        "-t", f"{dur:.3f}", "-map", "0:v:0", "-map", "1:a:0", "-c", "copy",
                        "-avoid_negative_ts", "make_zero", parte], check=True)
        lista.append(f"file '{parte}'")
        caps += ["[CHAPTER]", "TIMEBASE=1/1000", f"START={int(pos * 1000)}",
                 f"END={int((pos + dur) * 1000)}", f"title={titulo}"]
        pos += dur
        print(f"part {i} {titulo}: {ks - s:+.1f}s at start, {ke - e:+.1f}s at end, {dur / 60:.1f} min", flush=True)
    open(os.path.join(a.trabajo, "lista.txt"), "w").write("\n".join(lista) + "\n")
    open(os.path.join(a.trabajo, "capitulos.txt"), "w").write("\n".join(caps) + "\n")
    subprocess.run([a.ffmpeg, "-nostdin", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
                    "-i", os.path.join(a.trabajo, "lista.txt"), "-i", os.path.join(a.trabajo, "capitulos.txt"),
                    "-map", "0:v", "-map", "0:a", "-map_metadata", "1", "-map_chapters", "1",
                    "-c", "copy", "-movie_timescale", "1000", "-movflags", "+faststart", a.salida], check=True)
    print("done:", a.salida, f"{pos / 60:.1f} min")


if __name__ == "__main__":
    main()
