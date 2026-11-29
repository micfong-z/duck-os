#!/usr/bin/env python3
"""Colour swap's shader settings (color.make_shader, ColorSwap's params). No desktop needed."""
import os
import sys

sys.path.insert(0, "/opt/oos/agent")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "agent"))
from oos_agent.effects import color  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<60} {detail}", flush=True)


swap = color.ColorSwap.__new__(color.ColorSwap)     # no compositor needed to read the manifest
m = color.ColorSwap.manifest(swap)
check("params: turns 1-2, strength 0-3 (default 2)", m["params"]["turns"]["max"] == 2 and
      (m["params"]["strength"]["min"], m["params"]["strength"]["max"], m["params"]["strength"]["default"]) == (0, 3, 2))
for sw in ("gbr", "brg", "rgb"):
    for st in range(4):
        src = color.make_shader(sw, st)
        check(f"shader {sw} strength {st}: no placeholder left, swizzle in place",
              "%" not in src and f"c.{sw};" in src and src.startswith("#version 330"))
plain = color.make_shader("rgb")
check("strength 0 is the plain swap: no saturation, wash or contrast change",
      "sat = 1.0, wash = 0.0, contrast = 1.0" in plain)
sats = [float(color.STRENGTH[s][0]) for s in range(4)]
washes = [float(color.STRENGTH[s][1]) for s in range(4)]
contrasts = [float(color.STRENGTH[s][2]) for s in range(4)]
check("each strength is harsher than the one before", sats == sorted(sats) and washes == sorted(washes)
      and contrasts == sorted(contrasts, reverse=True), f"{sats} {washes} {contrasts}")
check("no time uniform: picom never redraws a still screen", "time" not in color.SHADER)

print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)
