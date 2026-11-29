#!/usr/bin/env python3
"""Checks for the clock swarm (agent/oos_agent/effects/clocks.py). Runs inside the desktop
container under tools/mvp test, like e2e.py, and reuses its helpers.

Every check observes the desktop:
  * the clocks are counted as mapped windows on the X server, against the schedule (a pair at
    once, then a birth every interval_s, one clock then a mirrored pair, up to max_clocks; the
    test asks for 3 s and 5: 2, 3, 5);
  * the clocks look like the panel clock and sit in one column hanging from where it was: clock 0
    exactly over the panel clock's place, the rest straight under it, touching. Each clock on
    screen must be, pixel for pixel, the panel-style picture of what the effect says it shows (its
    debug JSON), the date over the time; clock 0 is still on top of the panel after a key press;
  * the average of what the clocks show must be the true time within 0.5 s on every sample, even
    with clocks decades and centuries out, and the time in the JSON must be the real time;
  * the dates: one clock stuck at Thu 1 Jan 1970 00:00:00 (on screen too), some clock running
    backwards, the years spanning centuries, every clock's date line drawn on screen and its text
    the date of the time it shows;
  * the panel clock must be blank in xfconf while it runs (on screen clock 0 covers its place), and every one of its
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
from e2e import ENV, XK, Rfb, check, keylog_window, operator, results, tap, x  # noqa: E402
from datetime import datetime, timedelta  # noqa: E402
from oos_agent.effects.clocks import DEBUG_JSON, RESTORE_NOTE, Look, births, wall  # noqa: E402

EFFECT = "time.clock_swarm"
INTERVAL, COUNT = 3, 5


def xfq(*args):
    return subprocess.run(["runuser", "-u", "demo", "--", "env", "DISPLAY=:1", "xfconf-query", "-c", "xfce4-panel",
                           *args], capture_output=True, text=True)


def clock_plugins():
    out = xfq("-l", "-v").stdout
    return sorted(p for p, _, v in (line.partition(" ") for line in out.splitlines())
                  if p.startswith("/plugins/plugin-") and p.count("/") == 2 and v.strip() == "clock")


def panel_props():
    """Every property of every clock plugin, value read exactly (spaces included)."""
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
    return sum(1 for px in range(w - 120, w - 40) for py in range(0, 24) if max(pixel(img, px, py)) < 90)


def panel_rest(img):
    """The top panel's right part left of the clock (pager and tray): moves if the clock's width changes."""
    w = img[0]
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


def clock_bbox(img):
    """The dark pixels' box (x0, y0, x1, y1) where the default panel shows its clock, or None."""
    w = img[0]
    ink = [(px, py) for px in range(w - 130, w - 40) for py in range(0, 26) if max(pixel(img, px, py)) < 90]
    if not ink:
        return None
    return min(x0 for x0, _ in ink), min(y0 for _, y0 in ink), max(x0 for x0, _ in ink), max(y0 for _, y0 in ink)


def tile_on_screen(img, c):
    return bytes(b for py in range(c["y"], c["y"] + c["h"]) for b in img[2][(py * img[0] + c["x"]) * 3:
                                                                         (py * img[0] + c["x"] + c["w"]) * 3])


def same_picture(got, want):
    """The same pixels, all but at most 4 (the screen holds exactly the bytes the effect drew; one
    minute's digit changes 30 or more)."""
    n = len(want) // 3
    close = sum(1 for i in range(0, len(want), 3)
                if abs(got[i] - want[i]) + abs(got[i + 1] - want[i + 1]) + abs(got[i + 2] - want[i + 2]) <= 40)
    return n and close >= n - 4


def matching_lines(img, c, look, t_of, lo, hi):
    """Which (date, time) the clock shows on screen, out of what it could show between epoch times
    lo and hi (t_of maps a moment to what the clock shows then); None if no candidate matches."""
    got = tile_on_screen(img, c)
    seen = []
    t = lo
    while t <= hi + 1e-9:
        lines = look.lines(wall(t_of(t), c["utc_off"]))
        if lines not in seen:
            seen.append(lines)
            if same_picture(got, look.image(*lines).tobytes()):
                return lines
        t += 0.02
    return None


def ink(img, c, upper):
    """Dark pixels in the top or bottom half of a clock on screen."""
    rows = range(c["y"], c["y"] + c["h"] // 2) if upper else range(c["y"] + c["h"] // 2, c["y"] + c["h"] - 1)
    return sum(1 for py in rows for px in range(c["x"], c["x"] + c["w"]) if max(pixel(img, px, py)) < 120)


def sod(t):
    """Seconds of the local day at epoch time t, at today's UTC offset (as the clocks draw it)."""
    return (t + time.localtime().tm_gmtoff) % 86400


WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def date_of(t, off):
    """The date line a clock showing epoch time t should carry, worked out here independently."""
    dt = datetime(1970, 1, 1) + timedelta(seconds=t + off)
    return f"{WEEKDAYS[dt.weekday()]} {dt.day} {MONTHS[dt.month - 1]} {dt.year}", dt.year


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
        self.bad_dates = []          # a date line that is not the date of the time its clock shows
        self.stuck_moved = []        # the stuck clock not at Thu 1 Jan 1970 00:00:00
        self.stuck_seen = 0
        self.backwards = set()       # clocks seen running backwards
        self.years = set()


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
                want, year = date_of(c["shown"], c["utc_off"])
                if c["date"] != want:
                    seen.bad_dates.append((round(rel, 1), c["date"], want))
                seen.years.add(year)
                if c["rate"] == -1.0:
                    seen.stuck_seen += 1
                    if not 0 <= c["shown"] < 1 or c["date"] != "Thu 1 Jan 1970":
                        seen.stuck_moved.append((round(rel, 1), round(c["shown"], 3), c["date"]))
                if 1 + c["rate"] < 0:
                    seen.backwards.add(c["win"])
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

    for at, (ok_read, matched, detail, img, stuck, inks, first) in sorted(reads.items()):
        check(f"{at:g} s in: every clock is drawn, the date over the time", ok_read, f"dark pixels {inks}")
        check(f"{at:g} s in: each clock on screen is the panel-style picture of what it shows", matched, detail)
        check(f"{at:g} s in: the stuck clock reads 1970-01-01 00:00 on screen", stuck == [("1970-01-01", "00:00")],
              str(stuck))
        if has_panel:
            check(f"{at:g} s in: the panel clock's place shows clock 0, on top of the panel", first, detail)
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
        return False, False, "a clock was born mid-read", img, [], [], False
    look = Look.from_dict(j1["look"])
    readable = matched = True
    notes, stuck, inks = [], [], []
    first = False
    for i, c in enumerate(j1["clocks"]):
        up, low = ink(img, c, True), ink(img, c, False)
        inks.append((up, low))
        readable = readable and up > 30 and low > 15

        def shown(t, c=c):
            return c["shown"] + (1 + c["rate"]) * (t - j1["t"])
        got = matching_lines(img, c, look, shown, ta - 0.35, tb + 0.05)
        if c["rate"] == -1.0:
            stuck.append(got)
        if got is None:
            matched = False
            notes.append(f"{c['win']}: not the picture of {c['lines']}")
            continue
        if i == 0:
            first = c["y"] == 0              # clock 0, over the panel, drawn and on top
        notes.append("/".join(got))
    return readable, matched, f"{len(j1['clocks'])} clocks; " + " ".join(notes), img, stuck, inks, first


def schedule_ok(samples):
    """Counts against the schedule, away from the moments a clock is due (0.6 s either side)."""
    bad = []
    plan = births(COUNT)
    for rel, wins, j in samples:
        due = rel / INTERVAL
        if abs(due - round(due)) * INTERVAL < 0.6:
            continue
        want = 2 + sum(plan[:int(due)])
        if len(wins) != want or (j and len(j["clocks"]) != want):
            bad.append((round(rel, 1), len(wins), j and len(j["clocks"]), want))
    return not bad, bad


def placement_ok(j, box):
    """One column: every clock the same size, clock 0 at the top of the screen covering where the
    panel clock's text was (box), each next one straight under the one before, touching."""
    cs = j["clocks"]
    c0 = cs[0]
    column = all(c["x"] == c0["x"] and c["w"] == c0["w"] and c["h"] == c0["h"] and c["y"] == c0["y"] + i * c0["h"]
                 for i, c in enumerate(cs))
    covers = box is None or (c0["x"] <= box[0] and box[2] < c0["x"] + c0["w"] and c0["y"] <= box[1]
                             and box[3] < c0["y"] + c0["h"])
    on = all(0 <= c["x"] and c["x"] + c["w"] <= 1280 and c["y"] + c["h"] <= 720 for c in cs)
    return column and covers and on and c0["y"] == 0, [(c["x"], c["y"], c["w"], c["h"]) for c in cs]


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
        listing = xfq("-l", "-v")
        check("xfconf-query reads the panel's settings", listing.returncode == 0,
              (listing.stderr or "").strip()[:120])
        has_panel = listing.returncode == 0 and bool(clock_plugins())
        props0 = panel_props()
        img0 = screen()
        ink0 = panel_clock_ink(img0) if has_panel else 0
        box0 = clock_bbox(img0) if has_panel else None
        if not has_panel:
            print("SKIP  the panel has no clock plugin: panel checks skipped")
        else:
            check("baseline: the panel shows its clock", ink0 > 30 and not blank(props0), f"{ink0} dark pixels")
        check("baseline: no clocks, no debug file, no restore note",
              not clock_windows() and not os.path.exists(DEBUG_JSON) and not os.path.exists(RESTORE_NOTE))

        # --- one run, watched, then stopped -----------------------------------------------------
        seen = await run_and_watch(op, rfb, keylog, has_panel)
        ok, bad = schedule_ok(seen.samples)
        check("clocks appear on schedule: 2, then 3 at 3 s, then 5 (a pair) at 6 s", ok and len(seen.samples) > 20,
              f"{len(seen.samples)} samples; off: {bad[:4]}")
        check("average of the clocks = true time, every sample (< 0.5 s)", seen.worst_avg < 0.5,
              f"worst {seen.worst_avg * 1000:.3f} ms")
        check("every date line is the date of the time its clock shows", not seen.bad_dates, str(seen.bad_dates[:3]))
        check("one clock stuck at Thu 1 Jan 1970 00:00:00, every sample",
              seen.stuck_seen >= len(seen.samples) - 2 and not seen.stuck_moved, str(seen.stuck_moved[:3]))
        check("some clock runs backwards", bool(seen.backwards), str(seen.backwards))
        span = max(seen.years) - min(seen.years) if seen.years else 0
        check("the years span centuries (1970, ~2083, the far pair)", span >= 500 and 1970 in seen.years,
              str(sorted(seen.years)))
        check("the effect's true time is this machine's time (file <= 2.5 s old)", seen.worst_fresh < 2.5,
              f"oldest {seen.worst_fresh:.2f} s")
        check("every clock older than 2.5 s is wrong by 2 s or more", not seen.not_wrong, str(seen.not_wrong[:3]))
        check("no clock ever gets less wrong", not seen.shrank, str(seen.shrank[:3]))
        last = next((j for _, _, j in reversed(seen.samples) if j), None)
        if last:
            ok, rects = placement_ok(last, box0)
            check("one column: clock 0 over the panel clock's place, the rest stacked under it", ok,
                  f"{rects} panel clock text {box0}")
            c = last["clocks"][1]                # below the panel: the panel clock has a tooltip
            under = pointer_child(c["x"] + c["w"] // 2, c["y"] + c["h"] // 2, rfb)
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
        if has_panel:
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
        j = read_json()
        if last and has_panel:
            got = j and j["clocks"] and (j["clocks"][0]["x"], j["clocks"][0]["y"])
            check("custom: an analogue panel clock, still clock 0 where the panel clock was",
                  got == (last["clocks"][0]["x"], last["clocks"][0]["y"]), str(got))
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
              wait_for(lambda: len(clock_windows()) == 2 and (not has_panel or os.path.exists(RESTORE_NOTE)), 3))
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
