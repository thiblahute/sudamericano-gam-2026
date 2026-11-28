#!/usr/bin/env python3
"""Per-second features of the replay from 64x36 RGB frames: mean colour,
whether it is the dark-green scoreboard, and change from the previous second."""
import json
import sys

W, H = 64, 36
N = W * H * 3
raw = open(sys.argv[1], "rb").read()
out = []
prev = None
for i in range(len(raw) // N):
    f = raw[i * N:(i + 1) * N]
    r = sum(f[0::3]) / (W * H); g = sum(f[1::3]) / (W * H); b = sum(f[2::3]) / (W * H)
    diff = sum(abs(a - c) for a, c in zip(f[::7], prev[::7])) / len(f[::7]) if prev else 0
    out.append({"t": i, "r": round(r), "g": round(g), "b": round(b), "d": round(diff, 1)})
    prev = f
json.dump(out, open(sys.argv[2], "w"))
