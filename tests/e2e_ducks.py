#!/usr/bin/env python3
"""Checks for the duck invasion (agent/oos_agent/effects/ducks.py, issue #117). Runs inside the
desktop container under tools/mvp test, like e2e.py, and reuses its helpers.

Every check observes the desktop:
  * the ducks are counted as mapped windows on the X server: some at once, then more, never
    fewer, up to the count asked for;
  * they move (window positions change) and look like ducks (yellow pixels where they are);
  * the focused window never changes, and a key typed meanwhile still reaches it;
  * a real click through the VNC path at a duck's middle lands on a window underneath it;
  * every duck is gone after stop, after STOP ALL and when the time limit runs out.

An agent that does not offer the effect skips the whole file.
"""
import asyncio
import subprocess
import sys
import time

sys.path.insert(0, "/opt/oos/tests")
from e2e import ENV, Rfb, check, keylog_window, operator, results, tap, window_xy, x  # noqa: E402

EFFECT = "display.ducks"
COUNT = 5


def ducks():
    out = x("xdotool", "search", "--onlyvisible", "--name", "^oos-duck$")
    return out.split() if out else []


def geometry(wid):
    vals = dict(line.split("=", 1) for line in x("xdotool", "getwindowgeometry", "--shell", wid).splitlines()
                if "=" in line)
    return tuple(int(vals.get(k, -1)) for k in ("X", "Y", "WIDTH", "HEIGHT"))


def active():
    return x("xdotool", "getactivewindow")


def wait_for(predicate, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.2)
    return predicate()


def yellow_at(wid):
    """Duck-yellow pixels inside a duck's window rectangle, read off the screen."""
    gx, gy, w, h = geometry(wid)
    gx, gy = max(0, gx), max(0, gy)
    raw = subprocess.run(["import", "-window", "root", "-crop", f"{w}x{h}+{gx}+{gy}", "-depth", "8", "rgb:-"],
                         env=ENV, capture_output=True).stdout
    return sum(1 for i in range(0, len(raw) - 2, 3) if raw[i] > 220 and 150 < raw[i + 1] < 235 and raw[i + 2] < 120)


def click_through(rfb, tries=8):
    """Map a catcher window below the ducks, click a duck's middle through VNC, and see where the
    click lands. Returns (landed on the catcher, detail)."""
    from Xlib import X, display as xdisplay
    d = xdisplay.Display(ENV["DISPLAY"])
    root = d.screen().root
    g = root.get_geometry()
    catcher = root.create_window(0, 0, g.width, g.height, 0, d.screen().root_depth, X.InputOutput,
                                 X.CopyFromParent, override_redirect=True, background_pixel=d.screen().black_pixel,
                                 event_mask=X.ButtonPressMask | X.ButtonReleaseMask)
    catcher.set_wm_name("oos-test-catcher")
    detail = "no duck stayed under the pointer"
    try:
        catcher.map()
        d.sync()
        time.sleep(0.6)                              # the overlay's keeper raises the ducks above it
        for _ in range(tries):
            wids = ducks()
            if not wids:
                return False, "no ducks"
            wid = wids[0]
            bx, by, w, h = geometry(wid)
            px, py = bx + w // 2, by + int(h * 0.7)  # the middle of the body
            if not (0 <= px < g.width and 0 <= py < g.height):
                time.sleep(0.5)
                continue
            while d.pending_events():
                d.next_event()
            rfb.pointer(px, py)
            time.sleep(0.05)
            rfb.pointer(px, py, 1)
            rfb.pointer(px, py, 0)
            ax, ay, aw, ah = geometry(wid)
            covered = bx <= px < bx + w and by <= py < by + h and ax <= px < ax + aw and ay <= py < ay + ah
            got = None
            end = time.monotonic() + 1.5
            while time.monotonic() < end and got is None:
                while d.pending_events():
                    ev = d.next_event()
                    if ev.type == X.ButtonPress and ev.window.id == catcher.id:
                        got = (ev.event_x, ev.event_y)
                time.sleep(0.02)
            if not covered:
                detail = f"duck moved off ({px},{py}) during the click; retrying"
                continue
            return got == (px, py), f"duck {wid} at ({bx},{by}) {w}x{h}; click at ({px},{py}) landed {got}"
        return False, detail
    finally:
        catcher.destroy()
        d.sync()
        d.close()


async def watch(op, keylog, seconds):
    """Sample the ducks for a while: counts, positions, focus."""
    counts, moved, focus = [], set(), []
    seen = {}
    t0 = time.monotonic()
    while time.monotonic() - t0 < seconds:
        wids = ducks()
        counts.append((round(time.monotonic() - t0, 1), len(wids)))
        for wid in wids:
            xy = window_xy(wid)
            if wid in seen and seen[wid] != xy:
                moved.add(wid)
            seen[wid] = xy
        if active() != keylog:
            focus.append((round(time.monotonic() - t0, 1), active()))
        await asyncio.sleep(0.4)
    return counts, moved, focus


async def run():
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    ids = {m["effect"] for m in snap["menu"]} if snap else set()
    if EFFECT not in ids:
        print(f"SKIP  the agent does not offer {EFFECT}")
        await op.close()
        return
    if snap["room"]["held"]:
        await op.call(t="op.resume")
    await op.call(t="op.round", on=False)
    await op.call(t="op.test_mode", on=False)
    await op.call(t="op.reset_round")        # clear cooldowns left by earlier runs
    await op.clear()
    rfb = Rfb()
    keylog = keylog_window()
    try:
        check("baseline: no ducks", wait_for(lambda: not ducks(), 3), str(ducks()))

        # --- one run, watched, then stopped -----------------------------------------------------
        code = await op.call(t="op.fire", effect=EFFECT, params={"count": COUNT}, ttl_ms=30000)
        check("fire the duck invasion", code == "ok", code)
        time.sleep(0.5)
        first = len(ducks())
        check("ducks appear at once", 1 <= first < COUNT, f"{first} ducks")
        counts, moved, focus = await watch(op, keylog, 10)
        series = [n for _, n in counts]
        check("more ducks join, never fewer", all(b >= a for a, b in zip(series, series[1:])) and series[-1] > first,
              str(counts[::3]))
        check(f"the flock grows to the count ({COUNT}) and no further", series[-1] == COUNT and max(series) == COUNT,
              f"max {max(series)}, last {series[-1]}")
        check("the ducks move", len(moved) >= 2, f"{len(moved)} of {series[-1]} moved")
        check("the focused window never changed", not focus, str(focus[:3]))
        dt, sym = tap(rfb, "q")
        check("typing still reaches the focused window", sym == "q" and dt is not None and dt < 0.25,
              f"{sym!r} after {dt and dt * 1000:.0f} ms")
        on_screen = [w for w in ducks() if 0 <= geometry(w)[0] < 1180]
        lit = max((yellow_at(w) for w in on_screen[:3]), default=0)
        check("a duck is yellow on screen", lit > 300, f"{lit} yellow pixels")
        ok, detail = click_through(rfb)
        check("a click at a duck lands on the window underneath", ok, detail)
        x("xdotool", "windowactivate", "--sync", keylog)

        await op.clear()
        check("stop: every duck is gone", wait_for(lambda: not ducks(), 3), str(ducks()))

        # --- STOP ALL ------------------------------------------------------------------------------
        await op.call(t="op.reset_round")
        code = await op.call(t="op.fire", effect=EFFECT, ttl_ms=30000)
        check("fire again (default count)", code == "ok", code)
        check("ducks are back", wait_for(lambda: len(ducks()) >= 2, 3), f"{len(ducks())} ducks")
        await op.call(t="op.stop_all")
        check("STOP ALL: every duck is gone", wait_for(lambda: not ducks(), 3), str(ducks()))
        await op.call(t="op.resume")
        await op.until(lambda s: not s["room"]["held"])

        # --- the time limit ------------------------------------------------------------------------
        await op.call(t="op.reset_round")
        code = await op.call(t="op.fire", effect=EFFECT, ttl_ms=3000)
        check("fire with a 3 s limit", code == "ok" and wait_for(lambda: len(ducks()) >= 2, 2), code)
        check("time limit: every duck is gone", wait_for(lambda: not ducks(), 6), str(ducks()))
        check("the focused window is unchanged at the end", active() == keylog)
    finally:
        await op.clear()
        await op.call(t="op.reset_round")
        await op.close()


if __name__ == "__main__":
    try:
        asyncio.run(run())
    finally:
        subprocess.run(["pkill", "-f", "tests/keylog.py"])
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if all(results) else 1)
