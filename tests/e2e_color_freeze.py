#!/usr/bin/env python3
"""Frozen screen and Colour swap together. Runs inside the desktop container under tools/mvp test,
like e2e.py, and reuses e2e_color.py's colour bars and pixel checks.

The frozen picture must look exactly like the screen did at the moment of the freeze:
  * swap first, then freeze: the copy is taken from the swapped screen, so it must not be swapped a
    second time (one turn twice is BRG, so reds would jump from blue to green at the freeze);
  * freeze first, then swap: the copy holds the true colours, so the swap recolours it like
    everything else.
"""
import asyncio
import subprocess
import sys
import time

sys.path.insert(0, "/opt/oos/tests")
from e2e import check, find_window, operator, results  # noqa: E402
from e2e_color import ICONS, colour_bars, colourful, picom_pids, pixels, rotated, wait_for  # noqa: E402


def settles(before, order, timeout=6.0):
    """Wait for the bars to show as `order`; returns the share of pixels that do."""
    share, end = 0.0, time.monotonic() + timeout
    while time.monotonic() < end and share < 0.97:
        share = rotated(before, pixels(*ICONS), order)
        time.sleep(0.2)
    return share


async def run():
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    ids = {m["effect"] for m in (snap or {}).get("menu", [])}
    check("agent offers colour swap and frozen screen", {"display.color_swap", "display.freeze"} <= ids)
    if not snap:
        return
    if snap["room"]["held"]:
        await op.call(t="op.resume")
    await op.call(t="op.round", on=False)
    await op.call(t="op.test_mode", on=False)
    await op.clear()
    try:
        check("test colour bars on screen", colour_bars())
        before = pixels(*ICONS)
        check("baseline: the bars are colourful", colourful(before) > 0.9 * len(before))

        # Swap first, then freeze.
        await op.call(t="op.reset_round")
        check("fire the colour swap", await op.call(t="op.fire", effect="display.color_swap", params={"strength": 0}, ttl_ms=20000) == "ok")
        share = settles(before, "gbr")
        check("swap: the bars show as GBR", share >= 0.97, f"{share:.1%}")
        check("then fire the frozen screen", await op.call(t="op.fire", effect="display.freeze", ttl_ms=8000) == "ok")
        check("a freeze layer is up", wait_for(lambda: find_window("oos-freeze") != "", 3))
        time.sleep(0.5)
        now = pixels(*ICONS)
        gbr, brg = rotated(before, now, "gbr"), rotated(before, now, "brg")
        check("frozen over the swap: still GBR, not swapped twice", gbr >= 0.97,
              f"{gbr:.1%} GBR, {brg:.1%} BRG (swapped twice)")
        await op.clear()
        check("both off: every pixel as before", wait_for(lambda: pixels(*ICONS) == before, 6))

        # Freeze first, then swap.
        await op.call(t="op.reset_round")
        check("fire the frozen screen", await op.call(t="op.fire", effect="display.freeze", ttl_ms=15000) == "ok")
        check("a freeze layer is up", wait_for(lambda: find_window("oos-freeze") != "", 3))
        check("then fire the colour swap", await op.call(t="op.fire", effect="display.color_swap", params={"strength": 0}, ttl_ms=15000) == "ok")
        share = settles(before, "gbr")
        check("swap over the frozen picture: it shows as GBR too", share >= 0.97, f"{share:.1%}")
        await op.clear()
        check("both off: every pixel as before", wait_for(lambda: pixels(*ICONS) == before, 6))
        check("picom gone", wait_for(lambda: not picom_pids(), 5), str(picom_pids()))

        # The first picom start on a fresh machine (no shader cache yet) paints its first frame a
        # moment after it takes the screen; a freeze taken in that moment must not be solid black.
        subprocess.run(["sh", "-c", "rm -rf /home/demo/.cache/mesa_shader_cache*"])
        await op.call(t="op.reset_round")
        check("cold shader cache: fire the colour swap",
              await op.call(t="op.fire", effect="display.color_swap", params={"strength": 0}, ttl_ms=20000) == "ok")
        check("... and at once the frozen screen",
              await op.call(t="op.fire", effect="display.freeze", ttl_ms=8000) == "ok")
        check("a freeze layer is up", wait_for(lambda: find_window("oos-freeze") != "", 3))
        time.sleep(0.5)
        now = pixels(*ICONS)
        gbr = rotated(before, now, "gbr")
        black = sum(1 for p in now if p == (0, 0, 0)) / max(1, len(now))
        check("frozen right after picom's first start: GBR, not black", gbr >= 0.97,
              f"{gbr:.1%} GBR, {black:.1%} black")
        await op.clear()
        check("both off: every pixel as before", wait_for(lambda: pixels(*ICONS) == before, 6))
        check("picom gone", wait_for(lambda: not picom_pids(), 5), str(picom_pids()))
    finally:
        subprocess.run(["pkill", "-f", "oos-test-colours"])
        await op.clear()
        await op.close()


if __name__ == "__main__":
    asyncio.run(run())
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
