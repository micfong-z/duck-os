#!/usr/bin/env python3
"""Checks for Laggy windows (display.window_trail, agent/oos_agent/effects/trail.py). Runs inside
the desktop container under tools/mvp test, like e2e.py, and reuses its helpers.

It opens a solid magenta window of its own on the empty desktop and moves it right in steps:
  * untouched, the old spot shows the desktop again at once;
  * with the trail on, the old spot still shows magenta (a copy), the copies are stacked below the
    real window, and they are gone trail_ms later;
  * after stop there are no copies at all.
"""
import asyncio
import os
import signal
import subprocess
import sys
import time

sys.path.insert(0, "/opt/oos/tests")
from e2e import ENV, check, operator, results  # noqa: E402

START, STEPS, STEP = (700, 120), 6, 40
SIZE = (200, 120)
MOVER_PY = f"""
import tkinter as tk
root = tk.Tk(className="oos-test-mover")
root.title("oos-test-mover")
root.geometry("{SIZE[0]}x{SIZE[1]}+{START[0]}+{START[1]}")
tk.Frame(root, bg="#ff00ff", width={SIZE[0]}, height={SIZE[1]}).pack()
root.mainloop()
"""


def x(*argv):
    return subprocess.run(argv, env=ENV, capture_output=True, text=True).stdout.strip()


def pixel(px, py):
    raw = subprocess.run(["import", "-window", "root", "-crop", f"1x1+{px}+{py}", "-depth", "8", "rgb:-"],
                         env=ENV, capture_output=True).stdout
    return tuple(raw[:3])


def magenta(p):
    return len(p) == 3 and p[0] > 200 and p[1] < 60 and p[2] > 200


def mover():
    out = x("xdotool", "search", "--name", "^oos-test-mover$")
    return out.split()[-1] if out else ""


def copies():
    """The trail's copies, and whether each is below the mover's frame (stacking order)."""
    from Xlib import display as xdisplay
    d = xdisplay.Display(ENV["DISPLAY"])
    try:
        children = d.screen().root.query_tree().children            # bottom to top
        names = []
        for c in children:
            try:
                names.append((c.id, c.get_wm_name() or ""))
            except Exception:
                names.append((c.id, ""))
        frame_at = None
        wid = mover()
        if wid:
            w = d.create_resource_object("window", int(wid))
            for _ in range(8):
                parent = w.query_tree().parent
                if parent.id == d.screen().root.id:
                    break
                w = parent
            frame_at = next((i for i, (cid, _) in enumerate(names) if cid == w.id), None)
        at = [i for i, (_, n) in enumerate(names) if n == "oos-trail"]
        return at, frame_at
    finally:
        d.close()


def wait_for(predicate, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.1)
    return False


def move_steps(wid):
    x0, y0 = START
    for i in range(1, STEPS + 1):
        x("xdotool", "windowmove", wid, str(x0 + i * STEP), str(y0))
        time.sleep(0.12)


async def run():
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    check("agent offers Laggy windows", bool(snap) and any(m["effect"] == "display.window_trail" for m in snap["menu"]))
    if not snap:
        return
    if snap["room"]["held"]:
        await op.call(t="op.resume")
    await op.call(t="op.round", on=False)
    await op.clear()
    await op.call(t="op.reset_round")
    proc = subprocess.Popen(["runuser", "-u", "demo", "--", "env", "DISPLAY=:1", "python3", "-c", MOVER_PY],
                            start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        check("test window opens", wait_for(lambda: mover() != "", 10))
        wid = mover()
        old = (START[0] + 30, START[1] + 60)                  # inside the start spot, left of any later one
        check("test window is magenta where it starts", wait_for(lambda: magenta(pixel(*old)), 5), str(pixel(*old)))

        move_steps(wid)
        time.sleep(0.3)
        check("untouched: the old spot shows the desktop again", not magenta(pixel(*old)), str(pixel(*old)))
        check("untouched: no copies", copies()[0] == [])
        x("xdotool", "windowmove", wid, str(START[0]), str(START[1]))
        time.sleep(0.5)

        fired = await op.call(t="op.fire", effect="display.window_trail", params={"trail_ms": 3000}, ttl_ms=30000)
        check("fire Laggy windows (3 s trail)", fired == "ok", fired)
        time.sleep(0.4)
        move_steps(wid)
        seen = pixel(*old)                                   # first, well inside the trail time
        at, frame_at = copies()
        check("trail: the old spot still shows the window (a copy)", magenta(seen), str(seen))
        check("trail: copies were left along the way", len(at) >= 3, f"{len(at)} copies")
        check("trail: every copy is below the real window", frame_at is not None and at and max(at) < frame_at,
              f"copies at {at}, window at {frame_at}")
        check("trail: the real window is still a normal managed window", "oos-test-mover" in x("xdotool", "getwindowname", wid))
        gone = wait_for(lambda: not copies()[0], 5)
        time.sleep(0.2)
        check("trail: copies go after the trail time", gone and not magenta(pixel(*old)),
              f"{len(copies()[0])} left, old spot {pixel(*old)}")

        move_steps(wid)
        check("trail: moving again leaves new copies", len(copies()[0]) >= 3)
        await op.clear()
        check("stop: no copies at all", wait_for(lambda: not copies()[0], 2))
        check("stop: the old spot shows the desktop", not magenta(pixel(*old)), str(pixel(*old)))
    finally:
        try:
            os.killpg(proc.pid, signal.SIGKILL)       # runuser and the window's python
        except OSError:
            pass
        wait_for(lambda: mover() == "", 3)
        await op.clear()
        await op.close()


if __name__ == "__main__":
    asyncio.run(run())
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
