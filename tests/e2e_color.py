#!/usr/bin/env python3
"""Checks for the colour effects (agent/oos_agent/effects/color.py). Runs inside the desktop
container under tools/mvp test, like e2e.py, and reuses its helpers.

It opens a small window of solid colour bars of its own (the panel's dock auto-hides, so it is
no steady thing to read), fires the colour swap and checks that every pixel there now has its
channels rotated: GBR with one turn, BRG with two. Typing must still reach the window underneath. After stop the pixels must be exactly
as before, picom gone and xfwm4's own compositor back. Last, the agent is killed mid-effect: picom
must die with it, and the restarted agent must put xfwm4's compositor back by itself.
"""
import asyncio
import os
import subprocess
import sys
import time

sys.path.insert(0, "/opt/oos/tests")
from e2e import ENV, Rfb, check, keylog_window, operator, results, tap  # noqa: E402

ICONS = (760, 80, 300, 60)               # the test's colour bars, on empty desktop: x, y, w, h
BARS = ["#ff0000", "#00ff00", "#0000ff", "#ffaa00", "#00aaff", "#aa00ff"]
BARS_PY = f"""
import tkinter as tk
root = tk.Tk(className="oos-test-colours")
root.title("oos-test-colours")
root.overrideredirect(True)
root.geometry("{ICONS[2]}x{ICONS[3]}+{ICONS[0]}+{ICONS[1]}")
for colour in {BARS!r}:
    tk.Frame(root, bg=colour, width={ICONS[2] // len(BARS)}, height={ICONS[3]}).pack(side="left")
root.mainloop()
"""


def colour_bars():
    subprocess.Popen(["runuser", "-u", "demo", "--", "env", "DISPLAY=:1", "python3", "-c", BARS_PY],
                     start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return wait_for(lambda: colourful(pixels(*ICONS)) > 0.9 * ICONS[2] * ICONS[3], 10)


def pixels(x0, y0, w, h):
    raw = subprocess.run(["import", "-window", "root", "-crop", f"{w}x{h}+{x0}+{y0}", "-depth", "8", "rgb:-"],
                         env=ENV, capture_output=True).stdout
    return [tuple(raw[i:i + 3]) for i in range(0, len(raw) - 2, 3)]


def rotated(before, now, order):
    """Share of pixels in now that are before's with channels reordered (order: 'gbr' or 'brg')."""
    pick = ["rgb".index(c) for c in order]
    if not before or len(before) != len(now):
        return 0.0
    good = sum(all(abs(n[i] - b[pick[i]]) <= 3 for i in range(3)) for b, n in zip(before, now))
    return good / len(before)


def colourful(px):
    return sum(1 for r, g, b in px if max(r, g, b) - min(r, g, b) > 60)


def xfwm_compositing():
    return subprocess.run(["runuser", "-u", "demo", "--", "env", "DISPLAY=:1", "xfconf-query", "-c", "xfwm4",
                           "-p", "/general/use_compositing"], capture_output=True, text=True).stdout.strip()


def picom_pids():
    out = subprocess.run(["pgrep", "-f", "picom .*oos-shader-"], capture_output=True, text=True).stdout
    return out.split()


def cm_owner():
    from Xlib import display as xdisplay
    d = xdisplay.Display(ENV["DISPLAY"])
    try:
        owner = d.get_selection_owner(d.intern_atom(f"_NET_WM_CM_S{d.get_default_screen()}"))
        return int(getattr(owner, "id", owner) or 0)
    finally:
        d.close()


def wait_for(predicate, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.1)
    return False


async def swap(op, rfb, turns, order, before):
    await op.call(t="op.reset_round")                   # no cooldown between the two runs
    # strength 0: the plain channel swap, so every pixel can be checked exactly (the default
    # strength's neon and rainbow wash are checked in strong() below).
    fired = await op.call(t="op.fire", effect="display.color_swap", params={"turns": turns, "strength": 0},
                          ttl_ms=20000)
    check(f"fire the colour swap, {turns} turn(s)", fired == "ok", fired)
    share = 0.0
    end = time.monotonic() + 6
    while time.monotonic() < end and share < 0.97:
        share = rotated(before, pixels(*ICONS), order)
        time.sleep(0.2)
    check(f"{turns} turn(s): every bar pixel shows as {order.upper()}", share >= 0.97, f"{share:.1%} of pixels")
    check(f"{turns} turn(s): picom runs, xfwm4's compositor is off",
          len(picom_pids()) == 1 and xfwm_compositing() == "false", f"{picom_pids()} {xfwm_compositing()}")
    dt, sym = tap(rfb, "c")
    check(f"{turns} turn(s): typing still reaches the window", sym == "c" and dt is not None and dt < 0.3,
          f"{sym!r} after {dt and dt * 1000:.0f} ms")
    await op.clear()
    back = wait_for(lambda: pixels(*ICONS) == before, 5)
    check(f"{turns} turn(s), stopped: every pixel exactly as before", back)
    check(f"{turns} turn(s), stopped: picom gone, xfwm4's compositor back",
          wait_for(lambda: not picom_pids() and xfwm_compositing() == "true" and cm_owner() != 0, 5),
          f"{picom_pids()} {xfwm_compositing()} owner={cm_owner()}")


async def strong(op, before):
    """The default strength: every bar pixel changes, nothing goes black, and stop is exact."""
    await op.call(t="op.reset_round")
    fired = await op.call(t="op.fire", effect="display.color_swap", ttl_ms=20000)
    check("default strength: fire", fired == "ok", fired)
    moved = 0.0
    end = time.monotonic() + 6
    while time.monotonic() < end and moved < 0.97:
        now = pixels(*ICONS)
        moved = sum(1 for b, n in zip(before, now) if max(abs(x - y) for x, y in zip(b, n)) > 20
                    and max(n) > 20) / max(1, len(before))
        time.sleep(0.2)
    check("default strength: every bar pixel recoloured, none black", moved >= 0.97, f"{moved:.1%}")
    check("default strength: harsher than a plain swap", rotated(before, pixels(*ICONS), "gbr") < 0.5)
    await op.clear()
    check("default strength, stopped: every pixel exactly as before",
          wait_for(lambda: pixels(*ICONS) == before, 5))
    check("default strength, stopped: picom gone, xfwm4's compositor back",
          wait_for(lambda: not picom_pids() and xfwm_compositing() == "true" and cm_owner() != 0, 5))


async def run():
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    check("agent offers the colour swap", bool(snap) and any(m["effect"] == "display.color_swap" for m in snap["menu"]))
    if not snap:
        return
    if snap["room"]["held"]:
        await op.call(t="op.resume")
    await op.call(t="op.round", on=False)
    await op.call(t="op.test_mode", on=False)
    await op.clear()
    rfb = Rfb()
    try:
        keylog_window()
        check("test colour bars on screen", colour_bars())
        check("baseline: xfwm4 composites, no picom", xfwm_compositing() == "true" and not picom_pids(),
              f"{xfwm_compositing()} {picom_pids()}")
        before = pixels(*ICONS)
        check("baseline: the bars are colourful", colourful(before) > 0.9 * len(before), f"{colourful(before)} pixels")
        await swap(op, rfb, 1, "gbr", before)
        await swap(op, rfb, 2, "brg", before)
        await strong(op, before)

        # The agent dies mid-effect: picom must go with it, and the next agent repairs xfwm4.
        await op.call(t="op.reset_round")
        check("fire again", await op.call(t="op.fire", effect="display.color_swap", ttl_ms=20000) == "ok")
        check("picom is running", wait_for(lambda: len(picom_pids()) == 1, 5))
        subprocess.run(["pkill", "-KILL", "-f", "python3 -m oos_agent"])
        check("agent killed: picom dies with it", wait_for(lambda: not picom_pids(), 3), str(picom_pids()))
        check("agent killed: the restarted agent puts xfwm4's compositor back",
              wait_for(lambda: xfwm_compositing() == "true" and cm_owner() != 0, 15), xfwm_compositing())
        check("agent killed: every pixel exactly as before", wait_for(lambda: pixels(*ICONS) == before, 5))
        check("agent killed: no restore note left", not os.path.exists("/tmp/oos-compositor-restore"))
        try:
            await op.close()
        except Exception:
            pass
        op = await operator()
        check("the agent is back online", bool(await op.until(lambda s: s["room"]["agent_online"], 20)))
    finally:
        try:
            await op.clear()
            await op.close()
        except Exception:
            pass


if __name__ == "__main__":
    try:
        asyncio.run(run())
    finally:
        subprocess.run(["pkill", "-f", "tests/keylog.py"])
        subprocess.run(["pkill", "-f", "oos-test-colours"])
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
