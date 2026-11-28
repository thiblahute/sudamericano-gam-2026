#!/usr/bin/env python3
"""Ask the stream overlay to show a full-screen results table, once.

    scripts/control.py anillas      # every score on Rings, paged, then back to normal
    scripts/control.py general      # all-around ranking
    scripts/control.py stop         # cancel a table that is showing
    options: --cat infantil  --gen m  --seg 8 (seconds per page)  --no-push

Writes control.json (deployed with the site) and pushes it. The overlay
polls it, runs each command once, and ignores commands older than EXPIRA
seconds, so a reloaded overlay never replays an old one.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPIRA = 180
EVENTOS = {
    "suelo": "SUELO", "arzones": "ARZONES", "anillas": "ANILLAS", "salto": "SALTO",
    "paralelas": "PARALELAS", "barra": "BARRA", "asimetricas": "ASIMETRICAS",
    "viga": "VIGA", "general": "general", "equipos": "equipos",
}


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def git(*args):
    return subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("evento", help="apparatus name, general, equipos or stop")
    ap.add_argument("--cat", default="infantil")
    ap.add_argument("--gen", default="m")
    ap.add_argument("--seg", type=int, default=8)
    ap.add_argument("--no-push", action="store_true")
    a = ap.parse_args()

    ev = a.evento.lower().replace("é", "e").replace("í", "i")
    now = time.time()
    cmd = {"id": int(now * 1000), "expira": iso(now + EXPIRA)}
    if ev in ("stop", "parar"):
        cmd["accion"] = "parar"
        label = "stop"
    elif ev in EVENTOS:
        cmd.update({"accion": "tabla", "evento": EVENTOS[ev], "cat": a.cat.lower(),
                    "gen": a.gen.upper(), "seg": max(4, min(a.seg, 20))})
        label = f"tabla {EVENTOS[ev]} ({a.gen.upper()} {a.cat})"
    else:
        sys.exit(f"unknown event {a.evento!r}; use one of: {', '.join(EVENTOS)} or stop")

    with open(os.path.join(ROOT, "control.json"), "w") as f:
        json.dump(cmd, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(json.dumps(cmd, ensure_ascii=False))
    if a.no_push:
        return
    git("add", "control.json")
    if git("commit", "-qm", f"Overlay: {label}").returncode:
        sys.exit("commit failed")
    for _ in range(4):
        if git("push", "-q", "origin", "HEAD:main").returncode == 0:
            print(f"pushed: {label}; on screen in about 30 to 60 s")
            return
        git("pull", "-q", "--rebase", "origin", "main")
    sys.exit("push failed")


if __name__ == "__main__":
    main()
