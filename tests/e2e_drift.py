#!/usr/bin/env python3
"""End-to-end checks for window.drift: every window drifts, and stop() puts every one back.
Runs inside the desktop container: tools/mvp test, or tools/mvp test e2e_drift.py.

Window positions are read back from the window manager (wmctrl -lG). A window is closed while
the drift runs and another is opened, to check stop() copes with both.
"""
import asyncio
import subprocess
import sys
import time

sys.path.insert(0, "/opt/oos/tests")
from e2e import ENV, operator, x  # noqa: E402

NEVER_MOVE = ("xfdesktop", "xfce4-panel", "oos-")
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<54} {detail}", flush=True)


def windows():
    """{(window id, class): (x, y)} for the volunteer's windows. The class is part of the key
    because X reuses window ids: a new window can get the id of one just closed."""
    out = {}
    for line in x("wmctrl", "-lG").splitlines():
        parts = line.split(None, 7)
        if len(parts) < 7 or parts[1] == "-1":
            continue
        wm_class = x("xprop", "-id", parts[0], "WM_CLASS")
        if wm_class and not any(skip in wm_class for skip in NEVER_MOVE):
            out[(parts[0], wm_class)] = (int(parts[2]), int(parts[3]))
    return out


def launch(*argv):
    proc = subprocess.Popen(["runuser", "-u", "demo", "--", "env", "DISPLAY=:1", *argv], env=ENV,
                            start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    return proc


def moved(a, b, tolerance=2):
    return abs(a[0] - b[0]) > tolerance or abs(a[1] - b[1]) > tolerance


async def run():
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"], 20)
    if snap and snap["room"]["held"]:
        await op.call(t="op.resume")
    await op.call(t="op.round", on=False)
    await op.clear()

    launch("xeyes", "-geometry", "160x120+80+420")      # closed while the drift runs
    time.sleep(0.5)
    home = windows()
    check("at least three windows to drift", len(home) >= 3, f"{len(home)} windows")

    check("fire drifting windows", await op.call(t="op.fire", effect="window.drift", ttl_ms=15000) == "ok")
    await asyncio.sleep(1.5)
    now = windows()
    moving = [w for w in home if w in now and moved(now[w], home[w])]
    check("every window drifts, not just the active one", len(moving) == len(home),
          f"{len(moving)}/{len(home)} moved")

    subprocess.run(["pkill", "-u", "demo", "-x", "xeyes"])        # the window really closes
    await asyncio.sleep(0.5)
    gone = [w for w in home if w not in windows()]
    check("one window was closed mid-drift", len(gone) == 1, f"{len(gone)} closed")
    launch("xclock", "-geometry", "120x120+1100+500")      # opened while the drift runs
    late_wid = next((w for w in windows() if w not in home), None)
    late_home = windows().get(late_wid)
    await asyncio.sleep(1.5)
    snap = await op.until(lambda s: any(a["effect"] == "window.drift" for a in s["active"]), 2)
    check("closing a window mid-drift does not end the troll", snap is not None)
    check("a window opened mid-drift is left where it opened",
          late_home is not None and not moved(windows().get(late_wid, (-99, -99)), late_home),
          f"{late_home} -> {windows().get(late_wid)}")

    await op.clear()
    await asyncio.sleep(0.6)
    after = windows()
    survivors = [w for w in home if w in after]
    back = [w for w in survivors if not moved(after[w], home[w])]
    check("undo: every surviving window is back where it was", survivors and len(back) == len(survivors),
          f"{len(back)}/{len(survivors)} back; " + ", ".join(f"{home[w]}->{after[w]}" for w in survivors if w not in back))
    await op.close()


if __name__ == "__main__":
    asyncio.run(run())
    subprocess.run(["pkill", "-u", "demo", "-x", "xeyes"])
    subprocess.run(["pkill", "-u", "demo", "-x", "xclock"])
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
