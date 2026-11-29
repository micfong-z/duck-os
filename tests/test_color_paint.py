#!/usr/bin/env python3
"""Colour swap's wait for picom's first frame (color._painted), on made-up screens. No desktop needed.

    in the container: python3 /opt/oos/tests/test_color_paint.py
"""
import sys

from oos_agent.effects.color import _painted

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<62} {detail}", flush=True)


def gbr(px):
    return [(g, b, r) for r, g, b in px]


desk = [(200, 40, 40), (40, 180, 60), (30, 60, 220), (128, 128, 128), (255, 255, 255), (0, 0, 0)] * 400
check("the old picture still up (Xorg, cold): not painted", not _painted(desk, list(desk)))
check("black (Xvnc, cold; Xorg a moment later): not painted", not _painted(desk, [(0, 0, 0)] * len(desk)))
check("the recoloured frame: painted", _painted(desk, gbr(desk)))
some = gbr(desk)
for i in range(0, len(some), 20):                  # a few pixels changed underneath (a clock, a caret)
    some[i] = desk[i]
check("the recoloured frame with a few pixels unchanged: painted", _painted(desk, some))
half = gbr(desk[:len(desk) // 2]) + desk[len(desk) // 2:]
check("half the screen recoloured: not painted yet", not _painted(desk, half))

grey = [(128, 128, 128), (255, 255, 255), (20, 20, 20)] * 500
check("an all-grey screen: lit is enough", _painted(grey, list(grey)))
check("an all-grey screen gone black: not painted", not _painted(grey, [(0, 0, 0)] * len(grey)))
check("a black screen stays black: nothing to wait for", _painted([(0, 0, 0)] * 100, [(0, 0, 0)] * 100))
check("the screen could not be read: never hold the start", _painted(None, desk) and _painted(desk, None))

print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if results and all(results) else 1)
