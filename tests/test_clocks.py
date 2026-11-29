#!/usr/bin/env python3
"""Unit checks for the clock swarm (agent/oos_agent/effects/clocks.py). Needs no desktop:

    tools/mvp test test_clocks.py        or        PYTHONPATH=agent python3 tests/test_clocks.py

  * the maths: at every instant the errors sum to zero (so the clocks' average is the true time),
    the rates sum to zero, no error ever jumps, every clock only gets more wrong, each single clock
    is born on the true time and each pair mirrored; one clock is stuck in 1970 for the whole run,
    its mirror runs at double speed around 2083, some clock runs backwards, the dates span
    decades to centuries, and every date stays inside years 1..9999 for a max-length run;
  * the date line: the text and the clamping; the panel's formats (by hand, any year) and fonts;
  * the look: each clock is drawn like the panel clock (its background, border, the date over the
    time on the same rows); the panel clock is found on a picture of the panel wherever it sits, a
    blank panel falls back to the last place found or the default; the column: clock 0 where the
    panel clock was, the rest straight under it, touching, never overlapping, on screen;
  * the panel clock, against a stand-in for xfconf-query: the old values are on disk before the
    first change, stop puts every value back and deletes what was not there, and a later agent
    repairs from the note when this one died. If the note was lost or emptied, our blank (and only
    our blank) is taken off, so the default clock comes back instead of a permanent blank.
"""
import json
import os
import random
import subprocess
import sys
import tempfile
from datetime import datetime

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "agent"))
sys.path.insert(0, "/opt/oos/agent")
from oos_agent.effects import clocks  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<62} {detail}", flush=True)


# --- the maths ---------------------------------------------------------------------------------

WALL = 1_796_000_000.0          # 2026-11-30: a wall-clock time to start the simulated runs at


def run_swarm(seed, n, interval, duration, wall=WALL):
    """One simulated run: births every interval s, sampled at random instants up to duration s.
    Yields (t, swarm, birth): birth is True when the caller should spawn at t (s since start)."""
    rng = random.Random(seed + 1000)
    s = clocks.Swarm(n, random.Random(seed))
    s.start(100.0, wall)
    yield 0.0, s, False
    t, k = 0.0, 1
    while t < duration:
        t = min(duration, t + rng.uniform(0.05, 1.5))
        while s.next_size() and interval * k <= t:
            yield interval * k, s, True
            k += 1
        yield t, s, False


def swarm_checks():
    worst_sum = worst_rate_sum = worst_jump = 0.0
    shrank = born_wrong = pair_wrong = unstuck = still = 0
    fastest_seen = 0.0
    out_of_range = []
    for seed in range(300):
        rng = random.Random(seed)
        n = 2 + seed % 15
        interval = rng.choice((3.0, 5.0, 10.0, 60.0))
        duration = max(clocks.ClockSwarm.max_duration_ms / 1000, interval * len(clocks.births(n)) + 30)
        last = None
        for t, s, birth in run_swarm(seed, n, interval, duration):
            now = 100.0 + t
            if birth:
                before = s.errors(now)
                added = s.spawn(now)
                after = s.errors(now)
                worst_jump = max(worst_jump, max(abs(x - y) for x, y in zip(before, after)))
                if added == 1:
                    born_wrong += abs(after[-1]) > 1e-9
                else:
                    pair_wrong += not (added == 2 and after[-1] == -after[-2] and abs(after[-1]) >= 3600)
                last = None
                continue
            errs = s.errors(now)
            worst_sum = max(worst_sum, abs(sum(errs)) / max(1.0, max(abs(e) for e in errs)))
            worst_rate_sum = max(worst_rate_sum, abs(sum(s.rate)))
            fastest_seen = max(fastest_seen, s.fastest())
            unstuck += abs((WALL + t + errs[0]) - clocks.Swarm.STUCK_AT) > 1e-5
            still += sum(1 for r in s.rate[1:] if abs(1 + r) < 0.3)
            if last is not None:
                shrank += sum(1 for a, b in zip(last, errs) if abs(b) < abs(a) - 1e-6)
            last = errs
            for off in (-14 * 3600, 14 * 3600):     # any time zone
                for e in errs:
                    if not (clocks.WALL_MIN <= WALL + t + e + off <= clocks.WALL_MAX):
                        out_of_range.append((seed, round(t, 1), e))
        if len(s) != n:
            check(f"seed {seed}: {n} clocks in the end", False, f"{len(s)}")
    check("errors sum to zero at every instant (average = true time)", worst_sum < 1e-9, f"worst relative {worst_sum:.2e}")
    check("rates sum to zero", worst_rate_sum < 1e-6, f"worst {worst_rate_sum:.2e}")
    check("no clock's error ever jumps when rates change", worst_jump < 1e-6, f"worst {worst_jump:.2e} s")
    check("every single new clock is born showing the true time", born_wrong == 0, f"{born_wrong} wrong")
    check("every new pair is born mirrored, at least an hour out", pair_wrong == 0, f"{pair_wrong} wrong")
    check("no clock ever heads back towards the true time", shrank == 0, f"{shrank} samples shrank")
    check("the stuck clock shows the epoch for the whole run", unstuck == 0, f"{unstuck} samples moved")
    check("every other clock moves (no second hand stands still)", still == 0, f"{still} samples")
    check("rates stay at most about 60x", fastest_seen < 80, f"fastest {fastest_seen:.0f} s/s")
    check("every date stays in years 1..9999 for a max-length run, any zone", not out_of_range,
          str(out_of_range[:3]))

    # The far end of the range: a wall clock in year 9000 or year 300 still keeps every pair inside.
    bad = []
    for wall in ((datetime(9000, 1, 1) - clocks.EPOCH).total_seconds(),
                 (datetime(300, 1, 1) - clocks.EPOCH).total_seconds()):
        for seed in range(50):
            for t, s, birth in run_swarm(seed, 16, 3.0, 60.0, wall=wall):
                if birth:
                    s.spawn(100.0 + t)
                    continue
                bad += [e for e in s.errors(100.0 + t) if not clocks.WALL_MIN < wall + t + e < clocks.WALL_MAX]
    check("pairs are clamped to the calendar wherever now is", not bad, str(bad[:3]))

    s = clocks.Swarm(2, random.Random(1))
    s.start(0.0, WALL)
    e = s.errors(0.0)
    check("the opening pair: stuck at the epoch and its mirror, opposite rates",
          e[0] == -e[1] and abs(WALL + e[0] - clocks.Swarm.STUCK_AT) < 1e-6 and s.rate == [-1.0, 1.0],
          f"errors {e[0]:.0f}/{e[1]:.0f} rates {s.rate}")
    t = 60.0
    stuck = clocks.wall(WALL + t + s.error(0, t))
    racer = clocks.wall(WALL + t + s.error(1, t))
    check("the stuck clock reads Thu 1 Jan 1970 00:00:00 a minute later",
          clocks.date_text(stuck) == "Thu 1 Jan 1970" and (stuck.hour, stuck.minute, stuck.second) == (0, 0, 0),
          str(stuck))
    check("its mirror runs at double speed, around 2083", 2082 <= racer.year <= 2084 and s.rate[1] + 1 == 2.0,
          str(racer))

    # On the defaults (10 clocks, a birth every 5 s), every run: something runs backwards, and by
    # the end the years span decades and centuries (1970, ~2083, the far pair, its mirror).
    p = clocks.ClockSwarm.params
    backwards = spans = 0
    years_seen = []
    for seed in range(300):
        s = clocks.Swarm(p["max_clocks"].default, random.Random(seed))
        s.start(0.0, WALL)
        k = 0
        while s.next_size():
            k += 1
            s.spawn(k * p["interval_s"].default)
        backwards += any(1 + r < -0.4 for r in s.rate)
        years = [clocks.wall(WALL + 60 + e).year for e in s.errors(60.0)]
        spans += max(years) - min(years) >= 500 and len({y // 10 for y in years}) >= 4
        years_seen.append(sorted(years))
    check("defaults: some clock runs backwards, every run", backwards == 300, f"{backwards}/300")
    check("defaults: the years span centuries and several decades, every run", spans == 300,
          f"{spans}/300, e.g. {years_seen[0]}")


def date_checks():
    check("date text: the epoch", clocks.date_text(clocks.wall(0)) == "Thu 1 Jan 1970")
    check("date text: a UTC offset moves the date", clocks.date_text(clocks.wall(0, -3600)) == "Wed 31 Dec 1969")
    year3000 = (datetime(3000, 1, 1) - clocks.EPOCH).total_seconds()
    check("date text: the year 3000", clocks.date_text(clocks.wall(year3000)) == "Wed 1 Jan 3000")
    lo, hi = clocks.wall(-1e13), clocks.wall(1e13)
    check("dates clamp to years 1 and 9999, never raise", lo.year == 1 and hi.year == 9999,
          f"{clocks.date_text(lo)} .. {clocks.date_text(hi)}")
    early = clocks.wall((datetime(52, 6, 4, 13, 5, 9) - clocks.EPOCH).total_seconds())
    check("date text: a year with two digits", clocks.date_text(early) == "Tue 4 Jun 52"
          and (early.hour, early.minute, early.second) == (13, 5, 9), str(early))
    check("panel format: the defaults", clocks.strftime(clocks.DATE_FMT, clocks.wall(0)) == "1970-01-01"
          and clocks.strftime(clocks.TIME_FMT, early) == "13:05", clocks.strftime(clocks.DATE_FMT, clocks.wall(0)))
    check("panel format: a two-digit year is zero-padded like the panel's", clocks.strftime("%Y-%m-%d", early)
          == "0052-06-04", clocks.strftime("%Y-%m-%d", early))
    check("panel format: words, seconds, 12-hour, flags, markup",
          clocks.strftime("<b>%a %-d %b</b> %T %I%p %%", early) == "Tue 4 Jun 13:05:09 01PM %",
          clocks.strftime("<b>%a %-d %b</b> %T %I%p %%", early))
    check("panel format: unknown directives never raise", clocks.strftime("%Q%Y", early) == "0052")
    path, px = clocks.font_file("Sans 8")
    check("panel font: Sans 8 is DejaVu Sans at 10.67 px", path == clocks.FONT and abs(px - 32 / 3) < 1e-6,
          f"{path} {px:.2f}")
    path, px = clocks.font_file("Sans Bold 10")
    check("panel font: bold, other sizes", path.endswith("DejaVuSans-Bold.ttf") and abs(px - 40 / 3) < 1e-6, path)
    check("panel font: missing is the default", clocks.font_file(None)[0] == clocks.FONT)


# --- the look and the place --------------------------------------------------------------------

def panel_picture(look, cx, text_lines, w=1280, h=27):
    """A stand-in for the top panel: the light panel, its border, the clock text centred at cx."""
    from PIL import Image
    img = Image.new("RGB", (w, h), clocks.BG)
    tile = look.image(*text_lines)
    img.paste(tile, (round(cx - look.w / 2), 0))
    return img


def look_checks():
    try:
        from PIL import Image  # noqa: F401
    except ImportError:
        print("SKIP  Pillow missing: look checks skipped")
        return
    now = (datetime(2026, 11, 29, 7, 51, 30) - clocks.EPOCH).total_seconds()
    look = clocks.read_look({}, None, (0, 0, 1280, 27), now, 0)
    check("no panel picture: the default panel's place and look",
          (look.x0, look.y0, look.h, look.date_fmt, look.time_fmt) == (1164, 0, 27, "%Y-%m-%d", "%R")
          and 64 <= look.w <= 76 and not look.detected, str(look.to_dict()))
    img = look.image("1970-01-01", "00:00")
    px = img.load()
    ink = [(x, y) for x in range(look.w) for y in range(look.h - 1) if max(px[x, y]) < 120]
    top = [y for _, y in ink if y < look.h // 2]
    low = [y for _, y in ink if y >= look.h // 2]
    check("a clock: the panel's background, its border, the date over the time, inside the tile",
          px[0, 0] == clocks.BG and px[look.w // 2, look.h - 1] == clocks.EDGE and len(top) > 40
          and len(low) > 25 and min(x for x, _ in ink) >= 2 and max(x for x, _ in ink) <= look.w - 3,
          f"{len(top)}/{len(low)} ink px")
    check("a clock: the date's rows and the time's rows as on the panel (3..10, 14..21)",
          (min(top), max(top), min(low), max(low)) == (3, 10, 14, 21), f"{min(top)}..{max(top)} {min(low)}..{max(low)}")

    # The clock is found on a panel picture wherever it is, and lands exactly there.
    for cx in (1199, 1000, 640):
        lines = look.lines(clocks.wall(now))
        pic = panel_picture(look, cx, lines)
        got = clocks.read_look({}, pic, (0, 0, 1280, 27), now, 0)
        check(f"the panel clock is found on the panel (text centre {cx})",
              got.detected and abs(got.x0 + got.w / 2 - cx) <= 1 and got.bases == (11, 22),
              f"x0 {got.x0} w {got.w} bases {got.bases}")
    from PIL import ImageDraw
    titles = Image.new("RGB", (1280, 27), clocks.BG)
    draw = ImageDraw.Draw(titles)
    for i, title in enumerate(("~/notes.txt - Mousepad", "Terminal - demo@9165797f9550: /", "Applications")):
        draw.text((20 + i * 300, 18), title, fill=clocks.INK, font=clocks._font(clocks.FONT, 13.3), anchor="ls")
    got = clocks.read_look({}, titles, (0, 0, 1280, 27), now, 0)
    check("window titles on the panel are not taken for the clock", not got.detected, f"x0 {got.x0}")
    with_clock = panel_picture(look, 700, look.lines(clocks.wall(now)))
    got = clocks.read_look({"mode": "0"}, with_clock, (0, 0, 1280, 27), now, 0)
    check("an analogue panel clock is not searched for: the default place", not got.detected and got.x0 == 1164)
    pic = Image.new("RGB", (1280, 27), clocks.BG)
    got = clocks.read_look({}, pic, (0, 0, 1280, 27), now, 0, last=None)
    check("a blank panel: not found, the default place", not got.detected and got.x0 == 1164)
    found = clocks.read_look({}, panel_picture(look, 1000, look.lines(clocks.wall(now))), (0, 0, 1280, 27), now, 0)
    got = clocks.read_look({}, pic, (0, 0, 1280, 27), now, 0, last=found)
    check("a blank panel after a run: the last place found is kept", got.x0 == found.x0 and got.w == found.w)
    custom = clocks.read_look({"digital-date-format": "%a %d %b %Y", "digital-time-format": "%T",
                               "digital-layout": "1"}, None, (0, 0, 1280, 27), now, 0)
    check("the panel's own formats and order are used",
          custom.lines(clocks.wall(0)) == ("Thu 01 Jan 1970", "00:00:00") and not custom.date_first
          and custom.w > look.w, str(custom.lines(clocks.wall(0))))
    blank = clocks.read_look({"mode": "2", "digital-date-format": " ", "digital-time-format": " "}, None,
                             (0, 0, 1280, 27), now, 0)
    analogue = clocks.read_look({"mode": "0", "digital-time-format": "%H"}, None, (0, 0, 1280, 27), now, 0)
    check("a blank or analogue panel clock: the default formats", blank.lines(clocks.wall(0)) ==
          analogue.lines(clocks.wall(0)) == ("1970-01-01", "00:00"))

    # The column: clock 0 where the panel clock was, every next one straight under it, touching.
    bad = []
    for n in range(2, 17):
        spots = clocks.column(look, n, 1280, 720)
        rects = [(x, y, look.w, look.h) for x, y in spots]
        apart = not any(overlaps(a, b) for i, a in enumerate(rects) for b in rects[i + 1:])
        on = all(0 <= x and x + w <= 1280 and 0 <= y and y + h <= 720 for x, y, w, h in rects)
        if not (spots[0] == (look.x0, look.y0) and apart and on and len(spots) == n
                and all(spots[i] == (look.x0, look.y0 + i * look.h) for i in range(n))):
            bad.append(n)
    check("2..16 clocks: one column under the panel clock, touching, apart, on screen", not bad, str(bad))
    spots = clocks.column(look, 16, 1280, 300)
    rects = [(x, y, look.w, look.h) for x, y in spots]
    check("a short screen: the column carries on to the left, still apart and on screen",
          not any(overlaps(a, b) for i, a in enumerate(rects) for b in rects[i + 1:])
          and all(y + h <= 300 and x >= 0 for x, y, w, h in rects) and spots[0] == (look.x0, 0), str(spots[:12]))


def overlaps(a, b, gap=0):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw + gap and bx < ax + aw + gap and ay < by + bh + gap and by < ay + ah + gap


# --- the panel clock ---------------------------------------------------------------------------

class FakeXfconf:
    """Just enough of xfconf-query for PanelClock, over a dict {property: value}."""

    def __init__(self, props, note):
        self.props, self.note, self.down, self.calls = dict(props), note, False, []
        self.note_before_first_set = None

    def __call__(self, user, argv, timeout):
        self.calls.append(argv)
        assert argv[:3] == ["xfconf-query", "-c", "xfce4-panel"], argv
        args = argv[3:]
        if self.down:
            return subprocess.CompletedProcess(argv, 1, "", "Failed to connect to the session bus")
        if args == ["-l", "-v"]:
            width = max(len(k) for k in self.props) + 2
            out = "".join(f"{k:<{width}}{v}\n" for k, v in sorted(self.props.items()))
            return subprocess.CompletedProcess(argv, 0, out, "")
        prop = args[1]
        missing = subprocess.CompletedProcess(argv, 1, "", f'Property "{prop}" does not exist on channel "xfce4-panel".\n')
        if len(args) == 2:
            return subprocess.CompletedProcess(argv, 0, self.props[prop] + "\n", "") if prop in self.props else missing
        if args[2] == "-r":
            self.props.pop(prop, None)
            return subprocess.CompletedProcess(argv, 0, "", "")
        value = args[-1][len("--set="):]
        if self.note_before_first_set is None:
            self.note_before_first_set = os.path.exists(self.note)
        if "--create" in args or prop in self.props:
            self.props[prop] = value
            return subprocess.CompletedProcess(argv, 0, "", "")
        return missing


BASE = {"/panels/panel-1/plugin-ids": "[1,8]", "/plugins/plugin-1": "applicationsmenu",
        "/plugins/plugin-8": "clock"}


def panel_checks():
    tmp = tempfile.mkdtemp(prefix="oos-test-clocks-")
    note = os.path.join(tmp, "restore.json")
    clocks.desktop_user = lambda: "demo"            # recover() asks who the desktop user is

    # Defaults: none of the clock's properties exist, so stop must delete what start created.
    fake = FakeXfconf(BASE, note)
    panel = clocks.PanelClock(fake, note)
    hidden = panel.hide("demo")
    blank = {p: fake.props.get(p) for p in ("/plugins/plugin-8/mode", "/plugins/plugin-8/digital-time-format",
                                            "/plugins/plugin-8/digital-date-format")}
    check("defaults: the clock goes blank (digital, both formats a space)",
          hidden and blank == {"/plugins/plugin-8/mode": "2", "/plugins/plugin-8/digital-time-format": " ",
                               "/plugins/plugin-8/digital-date-format": " "}, str(blank))
    check("defaults: the restore note is on disk before the first change", fake.note_before_first_set is True)
    with open(note) as fh:
        saved = json.load(fh)["props"]
    check("defaults: the note says none of them existed", all(v[0] is False for v in saved.values()), str(saved))
    check("defaults: stop puts back exactly what was there", panel.restore() and fake.props == BASE,
          str(sorted(set(fake.props) ^ set(BASE))))
    check("defaults: the note is gone after stop", not os.path.exists(note))
    check("defaults: stop is safe twice", panel.restore() and fake.props == BASE)

    # A customised clock: analogue mode and a time format with spaces round it.
    custom = dict(BASE, **{"/plugins/plugin-8/mode": "0", "/plugins/plugin-8/digital-time-format": " %H:%M:%S  ",
                           "/plugins/plugin-8/tooltip-format": "%A"})
    fake = FakeXfconf(custom, note)
    panel = clocks.PanelClock(fake, note)
    panel.hide("demo")
    check("custom: analogue mode is forced to digital while blank", fake.props["/plugins/plugin-8/mode"] == "2")
    panel.restore()
    check("custom: every value back byte for byte, spaces included", fake.props == custom,
          repr(fake.props.get("/plugins/plugin-8/digital-time-format")))

    # The agent dies with the clock blank: a new agent's PanelClock repairs from the note.
    fake = FakeXfconf(custom, note)
    clocks.PanelClock(fake, note).hide("demo")
    clocks.PanelClock(fake, note).recover()
    check("agent died: the next agent puts the clock back from the note", fake.props == custom and not os.path.exists(note))

    # xfconf is gone when stopping: the note stays, a new start leaves the panel alone (it must not
    # save the blank as the "original"), and recovery later restores the real originals.
    fake = FakeXfconf(custom, note)
    panel = clocks.PanelClock(fake, note)
    panel.hide("demo")
    fake.down = True
    check("xfconf down at stop: restore reports failure, note kept", not panel.restore() and os.path.exists(note))
    fake.down = False
    calls = len(fake.calls)
    again = panel.hide("demo")
    check("note still waiting: a new start does not touch the panel", not again and len(fake.calls) == calls)
    panel.recover()
    check("later recovery restores the real originals", fake.props == custom and not os.path.exists(note))

    # The restore note was lost (a hard power-off, /var/tmp cleared) while xfconf kept the blank. A
    # new start must not save the blank as the "original": stop then brings the default clock back.
    blanked = dict(BASE, **{"/plugins/plugin-8/mode": "2", "/plugins/plugin-8/digital-time-format": " ",
                            "/plugins/plugin-8/digital-date-format": " "})
    fake = FakeXfconf(blanked, note)
    panel = clocks.PanelClock(fake, note)
    hidden = panel.hide("demo")
    with open(note) as fh:
        saved = json.load(fh)["props"]
    check("note lost, clock still blank: start saves it as never set",
          hidden and all(v[0] is False for v in saved.values()), str(saved))
    check("note lost, clock still blank: stop brings the default clock back",
          panel.restore() and fake.props == BASE and not os.path.exists(note), str(sorted(set(fake.props) ^ set(BASE))))

    # Only the whole blank counts: digital mode with a real format is somebody's choice, kept as it is.
    digital = dict(BASE, **{"/plugins/plugin-8/mode": "2", "/plugins/plugin-8/digital-time-format": " ",
                            "/plugins/plugin-8/digital-date-format": "%d %b"})
    fake = FakeXfconf(digital, note)
    panel = clocks.PanelClock(fake, note)
    panel.hide("demo")
    panel.restore()
    check("digital mode with a real date format: back byte for byte, mode kept", fake.props == digital,
          str({k: v for k, v in fake.props.items() if k.startswith("/plugins/plugin-8/")}))

    # The note is there but unreadable (empty after a crash): the next agent takes our blank off,
    # and leaves every other clock alone.
    two_blank = dict(blanked, **{"/plugins/plugin-20": "clock", "/plugins/plugin-20/mode": "2",
                                 "/plugins/plugin-20/digital-time-format": "%H:%M"})
    fake = FakeXfconf(two_blank, note)
    open(note, "w").close()
    clocks.PanelClock(fake, note).recover()
    want = dict(BASE, **{"/plugins/plugin-20": "clock", "/plugins/plugin-20/mode": "2",
                         "/plugins/plugin-20/digital-time-format": "%H:%M"})
    check("empty note: the next agent clears our blank, nothing else", fake.props == want and not os.path.exists(note),
          str(sorted(set(fake.props) ^ set(want))))
    fake = FakeXfconf(blanked, note)
    fake.down = True
    open(note, "w").close()
    clocks.PanelClock(fake, note).recover()
    check("empty note, xfconf down: the note stays for the next try", os.path.exists(note))
    fake.down = False
    clocks.PanelClock(fake, note).recover()
    check("empty note, xfconf back: the blank is cleared", fake.props == BASE and not os.path.exists(note))

    # A note the agent cannot delete (here a directory; on a desktop, another user's file in sticky
    # /var/tmp) must not make recover(), and with it start(), raise: the panel is just left alone.
    stuck = os.path.join(tmp, "stuck-note")
    os.mkdir(stuck)
    fake = FakeXfconf(blanked, stuck)
    try:
        clocks.PanelClock(fake, stuck).recover()
        raised = None
    except Exception as exc:                        # noqa: BLE001
        raised = exc
    check("a note that cannot be removed: recover does not raise", raised is None, repr(raised))
    check("a note that cannot be removed: start leaves the panel alone",
          not clocks.PanelClock(fake, stuck).hide("demo"))
    os.rmdir(stuck)

    # No clock in the panel, or xfconf unreachable at start: nothing is written, nothing changes.
    fake = FakeXfconf({"/plugins/plugin-1": "applicationsmenu"}, note)
    check("no clock plugin: nothing to blank, no note", not clocks.PanelClock(fake, note).hide("demo")
          and not os.path.exists(note) and fake.props == {"/plugins/plugin-1": "applicationsmenu"})
    fake = FakeXfconf(BASE, note)
    fake.down = True
    check("xfconf unreachable at start: no note, no change", not clocks.PanelClock(fake, note).hide("demo")
          and not os.path.exists(note))

    # Two clocks in two panels: both blank, both back.
    two = dict(BASE, **{"/plugins/plugin-20": "clock", "/plugins/plugin-20/digital-date-format": "%d"})
    fake = FakeXfconf(two, note)
    panel = clocks.PanelClock(fake, note)
    panel.hide("demo")
    both = fake.props["/plugins/plugin-8/digital-time-format"] == " " == fake.props["/plugins/plugin-20/digital-time-format"]
    panel.restore()
    check("two clock plugins: both blank, both back", both and fake.props == two)


def manifest_checks():
    m = clocks.ClockSwarm.manifest(clocks.ClockSwarm.__new__(clocks.ClockSwarm))
    check("manifest: id, category, tier, params", m["id"] == "time.clock_swarm" and m["category"] == "time"
          and m["tier"] == 2 and m["params"]["interval_s"] == {"min": 3, "max": 60, "default": 5, "unit": "s"}
          and m["params"]["max_clocks"]["min"] == 2 and m["params"]["max_clocks"]["max"] == 16, str(m["params"]))

    # Nothing that ships sends params, and outside a round an effect gets at most 60 s: on the
    # defaults the whole swarm must be up well inside that, the fastest near 60 s/s.
    from oos_agent.core import GLOBAL_MAX_TTL_MS
    p = clocks.ClockSwarm.params
    interval, count = p["interval_s"].default, p["max_clocks"].default
    window = min(clocks.ClockSwarm.max_duration_ms, GLOBAL_MAX_TTL_MS) / 1000
    plan = clocks.births(count)
    last_birth = interval * len(plan)
    fastest = []
    for seed in range(500):
        s = clocks.Swarm(count, random.Random(seed))
        s.start(0.0, WALL)
        k = 0
        while s.spawn(interval * (k + 1.0)):
            k += 1
        fastest.append(s.fastest())
    check("births: one, then a pair, in turn; every count adds up",
          plan == [1, 2, 1, 2, 1, 1] and all(sum(clocks.births(n)) == n - 2 for n in range(2, 17))
          and clocks.births(5) == [1, 2], str(plan))
    check("defaults: every clock is up with 15 s to spare in 60 s", last_birth + 15 <= window,
          f"last birth at {last_birth} s of {window:.0f} s")
    check("defaults: the fastest clock runs near 60 s/s", 45 <= min(fastest) and max(fastest) < 80,
          f"fastest clock {min(fastest):.0f}..{max(fastest):.0f} s/s")


if __name__ == "__main__":
    swarm_checks()
    date_checks()
    look_checks()
    panel_checks()
    manifest_checks()
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
