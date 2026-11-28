#!/usr/bin/env python3
"""Render pizarra.html in headless Chrome and send it as a live video feed.

    uv run --with playwright scripts/pizarra/emitir.py OUTPUT [--ffmpeg PATH]

OUTPUT is an RTMP URL (YouTube's backup ingest:
rtmp://b.rtmp.youtube.com/live2?backup=1/KEY) or a local file for testing
(with --segundos). Screenshots at about 4 per second, encoded to 1280x720,
30 fps, H.264 + silent AAC, keyframe every 2 s.
"""
import argparse
import os
import subprocess
import sys
import time

from playwright.sync_api import sync_playwright

AQUI = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("salida")
    ap.add_argument("--ffmpeg", default="ffmpeg")
    ap.add_argument("--segundos", type=float, default=0, help="stop after this many seconds (tests)")
    ap.add_argument("--params", default="cat=infantil&gen=m&seg=7")
    ap.add_argument("--fps", type=float, default=4)
    a = ap.parse_args()

    rtmp = a.salida.startswith("rtmp")
    cmd = [a.ffmpeg, "-loglevel", "warning", "-y",
           "-use_wallclock_as_timestamps", "1", "-f", "image2pipe", "-c:v", "mjpeg", "-i", "-",
           "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
           "-vf", "fps=30,scale=1280:720,format=yuv420p",
           "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage",
           "-b:v", "1500k", "-maxrate", "1500k", "-bufsize", "3000k", "-g", "60", "-keyint_min", "60",
           "-c:a", "aac", "-b:a", "64k", "-ar", "44100",
           "-shortest", "-f", "flv" if rtmp else "matroska", a.salida]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    url = "file://" + os.path.join(AQUI, "pizarra.html") + "?" + a.params
    inicio = time.time()
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True,
                              args=["--autoplay-policy=no-user-gesture-required"])
        page = b.new_page(viewport={"width": 1280, "height": 720})
        page.goto(url)
        paso = 1 / a.fps
        try:
            while not a.segundos or time.time() - inicio < a.segundos:
                t = time.time()
                ff.stdin.write(page.screenshot(type="jpeg", quality=85))
                ff.stdin.flush()
                if ff.poll() is not None:
                    sys.exit(f"ffmpeg stopped ({ff.returncode})")
                time.sleep(max(0, paso - (time.time() - t)))
        except (BrokenPipeError, KeyboardInterrupt):
            pass
        finally:
            b.close()
    ff.stdin.close()
    ff.wait(timeout=20)


if __name__ == "__main__":
    main()
