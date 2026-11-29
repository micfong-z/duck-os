#!/usr/bin/env python3
"""Checks for the clock swarm (agent/oos_agent/effects/clocks.py). Runs inside the desktop
container under tools/mvp test, like e2e.py, and reuses its helpers.

Every check observes the desktop:
  * the clocks are counted as mapped windows on the X server, against the schedule (a pair at
    once, then one more every interval_s, up to max_clocks; the test asks for 3 s and 5);
  * each clock's HH:MM:SS is read back off the screen, segment by segment, and must be what the
    effect says it shows (its debug JSON) and visibly wrong;
  * the average of what the clocks show must be the true time within 0.5 s on every sample, and
    the time in the JSON must be the real time (this container's clock);
  * the panel clock must be blank on screen and in xfconf while it runs, and every one of its
    xfconf properties exactly as before after stop, after STOP ALL (with a customised clock),
    after the panic chord, when the time limit runs out, and after the agent is killed
    mid-effect (the restarted agent repairs it from its note);
  * if the overlay's X connection is cut mid-effect, the clocks go and the panel clock comes back
    at once, though the effect is still on; the next fire works;
  * the focused window never changes, typing still reaches it, and the window under a clock is
    whatever is beneath it (clicks go through).

The panel pixel checks assume the default 1280x720 layout with the clock at the right end of the
top panel, like the other suites. A desktop whose panel has no clock skips the panel checks (an
xfconf-query that fails is a failure, not a skip). An agent that does not offer the effect skips
the whole file.
"""
import asyncio
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, "/opt/oos/tests")
sys.path.insert(0, "/opt/oos/agent")
from e2e import ENV, GNOME, XK, Rfb, check, keylog_window, operator, results, shell_state, tap, x  # noqa: E402
from oos_agent.effects.clocks import DEBUG_JSON, DIGITS, RESTORE_NOTE, layout  # noqa: E402

EFFECT = "time.clock_swarm"
INTERVAL, COUNT = 3, 5
SEGMENTS_OF = {"".join(sorted(v)): k for k, v in DIGITS.items()}


def xfq(*args):
    return subprocess.run(["runuser", "-u", "demo", "--", "env", "DISPLAY=:1", "xfconf-query", "-c", "xfce4-panel",
                           *args], capture_output=True, text=True)


def clock_plugins():
    if GNOME:                               # the top bar's one clock
        return ["top-bar"]
    out = xfq("-l", "-v").stdout
    return sorted(p for p, _, v in (line.partition(" ") for line in out.splitlines())
                  if p.startswith("/plugins/plugin-") and p.count("/") == 2 and v.strip() == "clock")


def panel_props():
    """Every property of every clock plugin, value read exactly (spaces included). On GNOME the
    clock has one thing the effect changes: whether the agent's shell extension holds it hidden
    (an extension that is not switched on yet holds nothing)."""
    if GNOME:
        return {"clock_hidden": bool((shell_state() or {}).get("clock_hidden"))}
    plugins = clock_plugins()
    props = {}
    for line in xfq("-l").stdout.splitlines():
        path = line.strip()
        if any(path == p or path.startswith(p + "/") for p in plugins):
            r = xfq("-p", path)
            props[path] = r.stdout[:-1] if r.stdout.endswith("\n") else r.stdout
    return props


def blank(props):
    """Every clock plugin shows nothing: digital mode, both formats a single space."""
    if GNOME:
        return props == {"clock_hidden": True}
    plugins = clock_plugins()
    return bool(plugins) and all(props.get(f"{p}/mode") == "2" and props.get(f"{p}/digital-time-format") == " "
                                 and props.get(f"{p}/digital-date-format") == " " for p in plugins)


def screen():
    raw = subprocess.run(["import", "-window", "root", "-depth", "8", "rgb:-"], env=ENV, capture_output=True).stdout
    w, h = (int(v) for v in x("xdotool", "getdisplaygeometry").split())
    return w, h, raw


def pixel(img, px, py):
    w, _, raw = img
    i = (py * w + px) * 3
    return raw[i:i + 3]


def panel_clock_ink(img):
    """Dark pixels where the default panel shows its clock (right end of the top panel)."""
    w = img[0]
    if GNOME:           # light pixels in the middle of the black top bar, where it shows date and time
        return sum(1 for px in range(w // 2 - 80, w // 2 + 80) for py in range(0, 32) if max(pixel(img, px, py)) > 160)
    return sum(1 for px in range(w - 120, w - 40) for py in range(0, 24) if max(pixel(img, px, py)) < 90)


def panel_rest(img):
    """The top panel's right part left of the clock (pager and tray): moves if the clock's width changes."""
    w = img[0]
    if GNOME:           # the top bar's two ends: the workspace dots and the system menu
        return b"".join(pixel(img, px, py) for py in range(0, 32) for px in [*range(0, 200), *range(w - 200, w)])
    return b"".join(pixel(img, px, py) for py in range(0, 24) for px in range(w - 330, w - 125))


def read_json():
    try:
        with open(DEBUG_JSON) as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def clock_windows():
    out = x("xdotool", "search", "--onlyvisible", "--name", "^oos-clock$")
    return set(out.split()) if out else set()


def kill_x_client(wid):
    """Cut the X connection that owns this window (XKillClient): the agent's overlay connection."""
    from Xlib import display as xdisplay
    d = xdisplay.Display(ENV["DISPLAY"])
    try:
        d.create_resource_object("window", int(wid)).kill_client()
        d.sync()
    finally:
        d.close()


def decode(img, c):
    """The clock's HH:MM:SS as seconds of the day, read from the screen; None if unreadable."""
    lay = layout(c["d"])
    digits = []
    for segs in lay["segments"]:
        lit = "".join(sorted(s for s, (sx, sy, sw, sh) in segs.items()
                             if max(pixel(img, c["x"] + sx + sw // 2, c["y"] + sy + sh // 2)) > 120))
        if lit not in SEGMENTS_OF:
            return None
        digits.append(SEGMENTS_OF[lit])
    hh, mm, ss = digits[0] * 10 + digits[1], digits[2] * 10 + digits[3], digits[4] * 10 + digits[5]
    return hh * 3600 + mm * 60 + ss if hh < 24 and mm < 60 and ss < 60 else None


def sod(t):
    """Seconds of the local day at epoch time t."""
    return (t + time.localtime(t).tm_gmtoff) % 86400


def circ(a, b):
    d = (a - b) % 86400
    return min(d, 86400 - d)


def active():
    return x("xdotool", "getactivewindow")


def wait_for(predicate, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.2)
    return False


def pointer_child(px, py, rfb):
    from Xlib import display as xdisplay
    rfb.pointer(px, py)
    time.sleep(0.3)
    d = xdisplay.Display(ENV["DISPLAY"])
    try:
        child = d.screen().root.query_pointer().child
        return int(getattr(child, "id", child) or 0)
    finally:
        d.close()


class Seen:
    """What the sampling loop saw."""

    def __init__(self):
        self.samples = []            # (seconds since fire, windows, json)
        self.worst_avg = 0.0
        self.worst_fresh = 0.0
        self.focus_moved = []
        self.not_wrong = []
        self.shrank = []
        self.last_err = {}
        self.panel_not_hidden = []   # samples where the effect says it did not blank the panel clock


async def run_and_watch(op, rfb, keylog, has_panel):
    seen = Seen()
    await op.call(t="op.reset_round")
    fired = await op.call(t="op.fire", effect=EFFECT, params={"interval_s": INTERVAL, "max_clocks": COUNT},
                          ttl_ms=30000)
    t0 = time.monotonic()
    check("fire the clock swarm (3 s apart, up to 5)", fired == "ok", fired)
    if fired != "ok":
        return seen
    reads = {}
    tapped = None
    while time.monotonic() - t0 < 14.5:
        rel = time.monotonic() - t0
        wins, j, now = clock_windows(), read_json(), time.time()
        seen.samples.append((rel, wins, j))
        if j and not j.get("panel_hidden"):
            seen.panel_not_hidden.append(round(rel, 1))
        if j and j["clocks"]:
            avg = sum(c["shown"] for c in j["clocks"]) / len(j["clocks"])
            seen.worst_avg = max(seen.worst_avg, abs(avg - j["t"]))
            seen.worst_fresh = max(seen.worst_fresh, now - j["t"] if j["t"] <= now + 0.05 else 99.0)
            for c in j["clocks"]:
                if c["age"] >= 2.5 and abs(c["error"]) < 2:
                    seen.not_wrong.append((round(rel, 1), c["win"], round(c["error"], 2)))
                if abs(c["error"]) < seen.last_err.get(c["win"], 0) - 1e-6:
                    seen.shrank.append((round(rel, 1), c["win"]))
                seen.last_err[c["win"]] = abs(c["error"])
        if active() != keylog:
            seen.focus_moved.append((round(rel, 1), active()))
        for at in (4.5, 10.5):
            if rel >= at and at not in reads:
                reads[at] = read_screen(rel)
        if rel >= 7 and tapped is None:
            tapped = tap(rfb, "k")
        time.sleep(0.25)

    for at, (ok_read, matched, wrong, detail, img) in sorted(reads.items()):
        check(f"{at:g} s in: every clock's readout is readable on screen", ok_read, detail)
        check(f"{at:g} s in: each readout is what the effect says it shows", matched, detail)
        check(f"{at:g} s in: each clock older than 2.5 s is visibly wrong", wrong, detail)
        if has_panel:
            check(f"{at:g} s in: the panel clock is blank on screen", panel_clock_ink(img) == 0,
                  f"{panel_clock_ink(img)} dark pixels where it was")
    if has_panel:
        check("the effect reports the panel clock blanked, every sample", not seen.panel_not_hidden,
              f"not blanked at {seen.panel_not_hidden[:4]} s")
    dt, sym = tapped or (None, None)
    check("typing still reaches the focused window", sym == "k" and dt is not None and dt < 0.25,
          f"{sym!r} after {dt and dt * 1000:.0f} ms")
    check("the focused window never changed", not seen.focus_moved, str(seen.focus_moved[:3]))
    return seen


def read_screen(rel):
    """Read every clock off one screenshot and compare with what the effect says it shows."""
    j1 = read_json()
    ta = time.time()
    img = screen()
    tb = time.time()
    j2 = read_json()
    if not j1 or not j2 or len(j1["clocks"]) != len(j2["clocks"]):
        return False, False, False, "a clock was born mid-read", img
    readable = matched = wrong = True
    notes = []
    for c in j1["clocks"]:
        got = decode(img, c)
        if got is None:
            readable = matched = False
            notes.append(f"{c['win']}: unreadable")
            continue

        def shown(t):
            return c["shown"] + (1 + c["rate"]) * (t - j1["t"])
        lo, hi = sorted((shown(ta - 0.35), shown(tb + 0.05)))
        if (got - sod(lo) + 2) % 86400 > (hi - lo) + 3:
            matched = False
            notes.append(f"{c['win']}: shows {got} want {sod(lo):.0f}..{sod(hi):.0f}")
        age = c["age"] + (ta - j1["t"])
        off = circ(got, sod((ta + tb) / 2))
        if age >= 2.5 and off < 2:
            wrong = False
            notes.append(f"{c['win']}: only {off:.0f} s off")
        notes.append(f"{off:.0f}s")
    return readable, matched, wrong, f"{len(j1['clocks'])} clocks; " + " ".join(notes), img


def schedule_ok(samples):
    """Counts against the schedule, away from the moments a clock is due (0.6 s either side)."""
    bad = []
    for rel, wins, j in samples:
        due = rel / INTERVAL
        if abs(due - round(due)) * INTERVAL < 0.6:
            continue
        want = min(COUNT, 2 + int(due))
        if len(wins) != want or (j and len(j["clocks"]) != want):
            bad.append((round(rel, 1), len(wins), j and len(j["clocks"]), want))
    return not bad, bad


def placement_ok(j, panel_bottom):
    rects = [(c["x"], c["y"], c["w"], c["h"]) for c in j["clocks"]]
    apart = not any(a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]
                    for i, a in enumerate(rects) for b in rects[i + 1:])
    clear = all(y >= panel_bottom and x0 >= 0 and x0 + w <= 1280 and y + h <= 720 for x0, y, w, h in rects)
    return apart and clear, rects


async def run():
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    if snap and not any(m["effect"] == EFFECT for m in snap["menu"]):
        print(f"SKIP  this agent does not offer {EFFECT}")
        await op.close()
        return "skip"
    check("agent offers the clock swarm", bool(snap))
    if not snap:
        return None
    if snap["room"]["held"]:
        await op.call(t="op.resume")
    await op.call(t="op.round", on=False)
    await op.call(t="op.test_mode", on=False)
    await op.clear()
    rfb = Rfb()
    keylog = keylog_window()
    leftovers = []                       # panel settings this test made, to remove whatever happens
    try:
        # This desktop always has a panel clock: if xfconf cannot be read, that is a regression to
        # report, not a reason to skip every panel check.
        if GNOME:
            # GNOME (docs/GNOME.md): the clock is the top bar's, hidden by the agent's shell extension.
            # The agent switches the extension on when it first needs it, so it may not answer yet.
            has_panel = True
        else:
            listing = xfq("-l", "-v")
            check("xfconf-query reads the panel's settings", listing.returncode == 0,
                  (listing.stderr or "").strip()[:120])
            has_panel = listing.returncode == 0 and bool(clock_plugins())
        props0 = panel_props()
        img0 = screen()
        ink0 = panel_clock_ink(img0) if has_panel else 0
        if not has_panel:
            print("SKIP  the panel has no clock plugin: panel checks skipped")
        else:
            check("baseline: the panel shows its clock", ink0 > 30 and not blank(props0), f"{ink0} dark pixels")
        check("baseline: no clocks, no debug file, no restore note",
              not clock_windows() and not os.path.exists(DEBUG_JSON) and not os.path.exists(RESTORE_NOTE))

        # --- one run, watched, then stopped -----------------------------------------------------
        seen = await run_and_watch(op, rfb, keylog, has_panel)
        ok, bad = schedule_ok(seen.samples)
        check("clocks appear on schedule: 2, then +1 every 3 s, up to 5", ok and len(seen.samples) > 20,
              f"{len(seen.samples)} samples; off: {bad[:4]}")
        check("average of the clocks = true time, every sample (< 0.5 s)", seen.worst_avg < 0.5,
              f"worst {seen.worst_avg * 1000:.3f} ms")
        check("the effect's true time is this machine's time (file <= 2.5 s old)", seen.worst_fresh < 2.5,
              f"oldest {seen.worst_fresh:.2f} s")
        check("every clock older than 2.5 s is wrong by 2 s or more", not seen.not_wrong, str(seen.not_wrong[:3]))
        check("no clock ever gets less wrong", not seen.shrank, str(seen.shrank[:3]))
        last = next((j for _, _, j in reversed(seen.samples) if j), None)
        if last:
            ok, rects = placement_ok(last, 32 if GNOME else 27)
            check("clocks overlap neither each other nor the panel", ok, str(rects))
            c = last["clocks"][0]
            under = pointer_child(c["x"] + c["w"] // 2, c["y"] + c["d"] // 2, rfb)
            check("the window under a clock is not the clock (clicks go through)",
                  under not in {k["win"] for k in last["clocks"]}, f"{under}")
            check("panel clock blank in xfconf while running", not has_panel or blank(panel_props()))

        await op.clear()
        check("stop: every clock is gone", wait_for(lambda: not clock_windows(), 3), str(clock_windows()))
        check("stop: debug file and restore note gone",
              wait_for(lambda: not os.path.exists(DEBUG_JSON) and not os.path.exists(RESTORE_NOTE), 3))
        if has_panel:
            check("stop: every panel clock property exactly as before", wait_for(lambda: panel_props() == props0, 5),
                  str(panel_props()))
            back = wait_for(lambda: panel_clock_ink(screen()) > 30, 5)
            check("stop: the panel clock is back on screen, the panel laid out as before",
                  back and panel_rest(screen()) == panel_rest(img0))
        check("stop: the focused window is unchanged", active() == keylog)

        # --- a customised panel clock, ended by STOP ALL ----------------------------------------
        if has_panel and GNOME:
            custom = panel_props()               # the top bar's clock has no settings the effect touches
        elif has_panel:
            plugin = clock_plugins()[0]
            xfq("-p", f"{plugin}/mode", "--create", "-t", "uint", "--set=0")
            xfq("-p", f"{plugin}/digital-time-format", "--create", "-t", "string", "--set= %H:%M:%S ")
            leftovers = [f"{plugin}/mode", f"{plugin}/digital-time-format"]
            custom = panel_props()
            check("custom: analogue clock with a custom time format set up",
                  custom.get(f"{plugin}/mode") == "0" and custom.get(f"{plugin}/digital-time-format") == " %H:%M:%S ")
        await op.call(t="op.reset_round")
        fired = await op.call(t="op.fire", effect=EFFECT, ttl_ms=20000)
        check("fire again", fired == "ok", fired)
        check("custom: the pair is up", wait_for(lambda: len(clock_windows()) == 2, 3))
        if has_panel:
            check("custom: the clock is forced digital and blank", wait_for(lambda: blank(panel_props()), 3))
        check("STOP ALL", await op.call(t="op.stop_all") == "ok")
        check("STOP ALL: every clock is gone", wait_for(lambda: not clock_windows(), 3))
        if has_panel:
            check("STOP ALL: the custom clock settings exactly as before",
                  wait_for(lambda: panel_props() == custom, 5), str(panel_props()))
            for prop in leftovers:
                xfq("-p", prop, "-r")
            leftovers = []
            check("custom settings removed again: the panel is as at the start", panel_props() == props0)
        await op.call(t="op.resume")

        # --- the panic chord, then the time limit ----------------------------------------------
        await op.call(t="op.reset_round")
        check("fire for the panic chord", await op.call(t="op.fire", effect=EFFECT, ttl_ms=20000) == "ok")
        check("panic: the pair is up", wait_for(lambda: len(clock_windows()) == 2, 3))
        for name in ("shift_l", "shift_r", "escape"):
            rfb.key(XK[name], True)
        for name in ("escape", "shift_r", "shift_l"):
            rfb.key(XK[name], False)
        check("panic chord: everything stopped and held",
              await op.until(lambda s: s["room"]["held"] and not s["active"]) is not None)
        check("panic: every clock is gone", wait_for(lambda: not clock_windows(), 3))
        if has_panel:
            check("panic: the panel clock exactly as before", wait_for(lambda: panel_props() == props0, 5))
        await op.call(t="op.resume")
        await op.until(lambda s: not s["room"]["held"])

        await op.call(t="op.reset_round")
        check("fire with a 3 s time limit", await op.call(t="op.fire", effect=EFFECT, ttl_ms=3000) == "ok")
        check("time limit: the pair is up", wait_for(lambda: len(clock_windows()) == 2, 2))
        check("time limit: every clock gone when it runs out", wait_for(lambda: not clock_windows(), 6))
        if has_panel:
            check("time limit: the panel clock exactly as before", wait_for(lambda: panel_props() == props0, 5))

        # --- the drawing dies mid-effect: the overlay's X connection is cut -----------------------
        # The effect stays active (only its time limit, STOP ALL or a resync ends it), so it must not
        # leave the screen with the panel clock blank and no clocks: the panel clock comes back now.
        await op.call(t="op.reset_round")
        check("fire, then cut the overlay's X connection",
              await op.call(t="op.fire", effect=EFFECT, ttl_ms=30000) == "ok")
        up = wait_for(lambda: len(clock_windows()) == 2 and (not has_panel or blank(panel_props())), 3)
        wins = clock_windows()
        if up and wins:
            kill_x_client(next(iter(wins)))
        check("X cut: every clock is gone", up and wait_for(lambda: not clock_windows(), 3), str(clock_windows()))
        if has_panel:
            check("X cut: the panel clock comes straight back", up and wait_for(lambda: panel_props() == props0, 5),
                  str(panel_props()))
            check("X cut: the clock is back on screen", wait_for(lambda: panel_clock_ink(screen()) > 30, 5))
        check("X cut: no restore note or debug file left",
              wait_for(lambda: not os.path.exists(RESTORE_NOTE) and not os.path.exists(DEBUG_JSON), 3))
        snap = await op.until(lambda s: True, 2) or op.snap
        check("X cut: the effect itself is still on (its time limit ends it)",
              bool(snap) and any(a["effect"] == EFFECT for a in snap["active"]))
        await op.clear()
        await op.call(t="op.reset_round")
        check("X cut: the next fire works on a new connection",
              await op.call(t="op.fire", effect=EFFECT, ttl_ms=20000) == "ok"
              and wait_for(lambda: len(clock_windows()) == 2 and (not has_panel or blank(panel_props())), 3))
        await op.clear()
        check("X cut: and stops cleanly", wait_for(lambda: not clock_windows(), 3)
              and (not has_panel or wait_for(lambda: panel_props() == props0, 5)))

        # --- the agent dies mid-effect --------------------------------------------------------
        await op.call(t="op.reset_round")
        check("fire once more", await op.call(t="op.fire", effect=EFFECT, ttl_ms=20000) == "ok")
        check("the pair is up and the restore note written",
              wait_for(lambda: len(clock_windows()) == 2 and (not has_panel or (
                  blank(panel_props()) if GNOME else os.path.exists(RESTORE_NOTE))), 3))
        subprocess.run(["pkill", "-KILL", "-f", "python3 -m oos_agent"])
        check("agent killed: the X server removes every clock", wait_for(lambda: not clock_windows(), 3),
              str(clock_windows()))
        if has_panel:
            check("agent killed: the restarted agent puts the panel clock back",
                  wait_for(lambda: panel_props() == props0, 15), str(panel_props()))
            check("agent killed: the clock is back on screen", wait_for(lambda: panel_clock_ink(screen()) > 30, 5))
        check("agent killed: no restore note or debug file left",
              wait_for(lambda: not os.path.exists(RESTORE_NOTE) and not os.path.exists(DEBUG_JSON), 5))
        try:
            await op.close()
        except Exception:
            pass
        op = await operator()
        check("the agent is back online", bool(await op.until(lambda s: s["room"]["agent_online"], 20)))
    finally:
        try:
            await op.clear()
            await op.call(t="op.resume")         # STOP ALL and the panic chord hold the room
            await op.close()
        except Exception:
            pass
        for prop in leftovers:
            xfq("-p", prop, "-r")
    return None


if __name__ == "__main__":
    try:
        outcome = asyncio.run(run())
    finally:
        subprocess.run(["pkill", "-f", "tests/keylog.py"])
    if outcome == "skip":
        sys.exit(0)
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
