"""Time effects: the clock swarm. Owner: Micfong's seat (assigned overnight, issue #67).

The real clock in the panel goes blank, and in its place the system clock seems to multiply: a
column of clocks hangs from the panel where it was, first a pair, then one more every few seconds. Every one of them is wrong, and they keep getting more
wrong, some running fast, some backwards. But the errors always add up to zero, so the average of
the clocks on screen is exactly the true time, at every instant.

How the panel clock is blanked: xfce4-panel's clock plugin (plugin-N whose value is "clock" in the
xfconf channel xfce4-panel) is switched to digital mode with its time and date formats set to a
single space. The previous values, including which properties did not exist, are written to
RESTORE_NOTE before anything changes. stop() puts every value back exactly and deletes the
properties that were not there before. xfconf keeps settings on disk, so if the agent dies with
the clock blank, the next agent puts it back from the note (when it starts, and before each start).

How the clocks are drawn: exactly like the panel's own clock, so they pass for it. Before the panel
clock goes blank, its xfconf settings (digital-date-format, digital-time-format, digital-layout and
the two fonts) are read and the top panel's pixels are grabbed: the panel's background, its bottom
border, the text's colour and where the clock text sits are taken from them (the text the clock must
be showing is rendered here and slid along the panel until it matches). Clock 0 sits exactly where
the panel clock was, the same size, and each further clock straight under the one before: a stack of
panel-coloured tiles, each with the panel's bottom border, the date over the time in the panel's
font. Whatever the panel showed, every clock shows the date line and the time line, because the
dates are the joke. If the clock cannot be found on the panel, the last look found is reused, or the
default panel's measurements. Each clock is an overlay layer (overlay.py: an override-redirect
window with an empty input shape, so it never takes focus and every click goes through it); its
picture is drawn with Pillow only when its text changes (once a shown minute) and kept on the X
server. The layers belong to the overlay's X connection, so if the agent dies the X server removes
them.

The dates are outrageous: decades and centuries apart.

The maths: clock i shows true time + e_i(t), and every e_i is a straight line between births, so
it is continuous. The opening pair: one clock stuck at the Unix epoch (Thu 1 Jan 1970 00:00:00 UTC:
its error falls at 1 s/s, so it stands still), and its mirror the same distance ahead, running at
double speed (around 2083). Then births alternate: a single clock born showing the true time (e = 0)
with a rate up to about 60 s/s, at which instant the slowest other clock's rate changes by minus that
rate; and a mirrored pair born at +offset and -offset with opposite rates (the year 3000 and about
1053; then days apart; then hours). The errors and the rates both still sum to zero, and no clock
ever jumps. Every rate has the sign of its clock's error, so no clock ever heads back towards the
true time: every |e_i| only grows. The stuck clock is never re-timed. There is no average readout
anywhere: the punchline is spoken.

Every second the clocks' current state goes to DEBUG_JSON, so tests can check the invariant.
"""
from __future__ import annotations

import asyncio
import functools
import json
import logging
import os
import random
import re
import subprocess
import time
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

from Xlib import X

from ..core import Effect, Param
from ..overlay import Layer, Overlay
from ..session import desktop_user, run_as
from .display import OVERLAY

log = logging.getLogger("oos.clocks")

DEBUG_JSON = "/tmp/oos-clock-swarm.json"            # the clocks now: written every second, gone when stopped
# The panel clock's settings to put back, while we hold it blank. In /var/tmp, not /tmp: Debian 13
# mounts /tmp as tmpfs, but xfconf keeps the blank format on disk across a reboot.
RESTORE_NOTE = "/var/tmp/oos-clock-swarm-restore.json"

FPS = 6
Z = 5                       # below the frozen screen (10) and the fake cursor (20)

# Calendar arithmetic by hand (datetime covers years 1 to 9999; time.localtime and strftime differ
# between platforms outside 1900-2038, and strftime follows the locale).
EPOCH = datetime(1970, 1, 1)
WALL_MIN = (datetime(1, 1, 1) - EPOCH).total_seconds()
WALL_MAX = (datetime(9999, 12, 31, 23, 59, 59) - EPOCH).total_seconds()
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def wall(shown: float, utc_off: float = 0.0) -> datetime:
    """The calendar time a clock shows (epoch seconds) at a UTC offset, clamped to years 1..9999.
    The offset is today's local one for every clock, so far years never get local mean time."""
    return EPOCH + timedelta(seconds=min(max(shown + utc_off, WALL_MIN), WALL_MAX))


def date_text(dt: datetime) -> str:
    """The date line, e.g. "Thu 1 Jan 1970"."""
    return f"{WEEKDAYS[dt.weekday()]} {dt.day} {MONTHS[dt.month - 1]} {dt.year}"


# --- the panel clock --------------------------------------------------------------------------

CHANNEL = "xfce4-panel"
# What changes on each clock plugin: the value that blanks it, and the type to create it with.
# Digital mode, because the formats mean nothing to the analogue, binary, fuzzy and LCD modes.
BLANK = {"mode": ("2", "uint"), "digital-time-format": (" ", "string"),
         "digital-date-format": (" ", "string")}


def _failed(argv, err: str) -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(argv, 1, "", err)


class PanelClock:
    """Blanks xfce4-panel's clock through xfconf and puts it back exactly."""

    def __init__(self, runner=None, note: str = RESTORE_NOTE):
        self._runner = runner or (lambda user, argv, timeout: run_as(user, argv, timeout=timeout))
        self.note = note
        self.user = None
        self.saved: Optional[Dict[str, list]] = None    # {property: [existed, type, value]} while blank

    def _q(self, user, *args: str, timeout: float = 2.0) -> subprocess.CompletedProcess:
        argv = ["xfconf-query", "-c", CHANNEL, *args]
        try:
            return self._runner(user, argv, timeout)
        except subprocess.TimeoutExpired:
            return _failed(argv, "timeout")
        except (OSError, subprocess.SubprocessError) as exc:
            return _failed(argv, str(exc))

    def _listing(self, user) -> Optional[Dict[str, str]]:
        """{property: value as listed} for the whole channel; None if xfconf cannot be reached.
        Listed values lose surrounding spaces: read a value with -p when it matters."""
        r = self._q(user, "-l", "-v")
        if r.returncode != 0:
            return None
        out = {}
        for line in r.stdout.splitlines():
            parts = line.split(None, 1)
            if parts and parts[0].startswith("/"):
                out[parts[0]] = parts[1].strip() if len(parts) > 1 else ""
        return out

    def _write_note(self, saved: Dict[str, list]) -> None:
        """On disk for real before anything changes: a hard power-off right after must not leave an
        empty note behind while xfconf has already saved the blank."""
        tmp = self.note + ".tmp"
        with open(tmp, "w") as fh:
            json.dump({"channel": CHANNEL, "props": saved}, fh)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self.note)
        try:
            fd = os.open(os.path.dirname(self.note) or ".", os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        except OSError:
            pass

    def _originals(self, user) -> Tuple[Optional[Dict[str, list]], List[str]]:
        """What hide() would save: {property: [existed, type, value]} for every clock plugin, with
        values read exactly ({} if the panel has no clock; None if xfconf cannot be read), and the
        properties of any plugin that is already showing exactly our blank. That can only be left
        over from a run whose restore note was lost: those count as never set, so putting them back
        brings the default clock, not the blank. Only the whole blank counts (digital mode and both
        formats a single space), never a lone mode=2 that someone chose."""
        listing = self._listing(user)
        if listing is None:
            log.warning("panel clock: xfconf is not reachable")
            return None, []
        plugins = sorted(p for p, v in listing.items()
                         if re.fullmatch(r"/plugins/plugin-\d+", p) and v == "clock")
        saved: Dict[str, list] = {}
        stale: List[str] = []
        for plugin in plugins:
            mine: Dict[str, list] = {}
            for name, (_blank, kind) in BLANK.items():
                prop = f"{plugin}/{name}"
                if prop not in listing:
                    mine[prop] = [False, kind, None]
                    continue
                r = self._q(user, "-p", prop)
                if r.returncode != 0 or r.stdout.startswith("Value is an array"):
                    log.warning("panel clock: cannot read %s", prop)
                    return None, []
                value = r.stdout[:-1] if r.stdout.endswith("\n") else r.stdout
                mine[prop] = [True, kind, value]
            if all(v[0] and v[2] == BLANK[p.rsplit("/", 1)[1]][0] for p, v in mine.items()):
                log.warning("panel clock: %s is still blank from an earlier run; its default comes back", plugin)
                mine = {p: [False, v[1], None] for p, v in mine.items()}
                stale += list(mine)
            saved.update(mine)
        return saved, stale

    def hide(self, user) -> bool:
        """Blank every clock plugin. True if the panel clock is now blank. The previous values are
        on disk before the first change, and only then is anything set."""
        if os.path.exists(self.note):
            # An earlier blanking was never undone, and recover() could not put it back either:
            # the note holds the real originals, so leave the panel alone rather than read the blank.
            log.warning("panel clock: an old restore note is still waiting; not touching the panel")
            return False
        saved, _stale = self._originals(user)
        if saved is None:
            log.warning("panel clock: cannot read its settings; the panel clock stays")
            return False
        if not saved:
            log.info("panel clock: the panel has no clock to blank")
            return False
        try:
            self._write_note(saved)
        except OSError:
            log.exception("panel clock: cannot write %s; the panel clock stays", self.note)
            return False
        self.user, self.saved = user, saved
        ok = True
        for prop, (existed, kind, _value) in saved.items():
            blank = BLANK[prop.rsplit("/", 1)[1]][0]
            args = ["-p", prop, f"--set={blank}"] if existed else ["-p", prop, "--create", "-t", kind, f"--set={blank}"]
            r = self._q(user, *args)
            if r.returncode != 0:
                log.warning("panel clock: cannot set %s: %s", prop, r.stderr.strip())
                ok = False
                if r.stderr == "timeout":
                    break
        return ok

    def _put_back(self, user, saved: Dict[str, list]) -> bool:
        """Every property as it was: the old value, or no property at all. Gives up at the first
        timeout, so a hung xfconf holds stop() for seconds, not minutes; the note stays for later."""
        ok = True
        for prop, (existed, kind, value) in saved.items():
            if existed:
                r = self._q(user, "-p", prop, f"--set={value}")
                if r.returncode != 0 and r.stderr != "timeout":       # deleted meanwhile: create it
                    r = self._q(user, "-p", prop, "--create", "-t", kind, f"--set={value}")
            else:
                r = self._q(user, "-p", prop, "-r")
            if r.returncode != 0:
                log.warning("panel clock: cannot put back %s: %s", prop, r.stderr.strip())
                ok = False
                if r.stderr == "timeout":
                    break
        return ok

    def _drop_note(self) -> None:
        """Never raises: a note we cannot delete (another user's, in sticky /var/tmp) must not make
        start() or stop() fail. It only means hide() leaves the panel alone while it is there."""
        try:
            os.unlink(self.note)
        except FileNotFoundError:
            pass
        except OSError as exc:
            log.warning("panel clock: cannot remove %s: %s", self.note, exc)

    def props(self, user) -> Dict[str, str]:
        """The first clock plugin's settings as listed ({name: value}, e.g. "digital-date-format"),
        to draw the swarm like it. {} if there is no clock or xfconf cannot be read."""
        listing = self._listing(user) or {}
        plugins = sorted((p for p, v in listing.items()
                          if re.fullmatch(r"/plugins/plugin-\d+", p) and v == "clock"),
                         key=lambda p: int(p.rsplit("-", 1)[1]))
        if not plugins:
            return {}
        pre = plugins[0] + "/"
        return {p[len(pre):]: v for p, v in listing.items() if p.startswith(pre)}

    def restore(self) -> bool:
        """Undo hide(). Safe to call twice. If xfconf fails, the note stays for recover()."""
        saved, self.saved = self.saved, None
        if saved is None:
            return True
        if self._put_back(self.user, saved):
            self._drop_note()
            return True
        return False

    def recover(self) -> None:
        """After an agent that died with the clock blank: put it back from the note."""
        if self.saved is not None:
            return                              # ours, and still held: restore() will do it
        try:
            with open(self.note) as fh:
                saved = json.load(fh)["props"]
            if not isinstance(saved, dict):
                raise TypeError("props is not a mapping")
        except FileNotFoundError:
            return
        except (OSError, ValueError, KeyError, TypeError):
            # The originals are lost, but our blank is unmistakable: take it off, which brings the
            # default clock back. Anything that is not exactly our blank is left alone.
            log.warning("panel clock: unreadable restore note %s; clearing any blank clock instead", self.note)
            user = desktop_user()
            if user is None:
                return
            current, stale = self._originals(user)
            if current is None:
                return                          # xfconf not reachable: keep the note, try again later
            if self._put_back(user, {p: current[p] for p in stale}):
                self._drop_note()
            return
        user = desktop_user()
        if user is None:
            return
        if self._put_back(user, saved):
            log.info("put the panel clock back after an unclean exit")
            self._drop_note()


PANEL = PanelClock()


# --- the maths ---------------------------------------------------------------------------------

def births(max_clocks: int) -> List[int]:
    """How many clocks each birth after the opening pair brings: one, then a mirrored pair, in
    turn, while there is room for a pair. 10 clocks: [1, 2, 1, 2, 1, 1]."""
    out: List[int] = []
    room = max(2, max_clocks) - 2
    while room > 0:
        k = 2 if len(out) % 2 == 1 and room >= 2 else 1
        out.append(k)
        room -= k
    return out


class Swarm:
    """The clocks' errors. Clock i shows true time + error(i, now). Pure arithmetic, no display.

    Each error is e0 + rate * (now - t0): a straight line, re-anchored (never moved) whenever its
    rate changes. Invariants, at every instant: sum of errors == 0, sum of rates == 0, and every
    clock's |error| is non-decreasing (each rate has the same sign as its clock's error). Clock 0
    is stuck (rate -1: it shows STUCK_AT for ever) and is never re-timed."""
    STUCK_AT = 0.25                 # the stuck clock: Thu 1 Jan 1970 00:00:00 UTC, a quarter second
    #                                 past the epoch so clock jitter never shows 31 Dec 1969
    PAIR_RATE = (1.5, 3.0)          # a later pair: one runs 2.5-4x, its mirror backwards at 0.5-2x
    R_FIRST, R_LAST = 4.0, 60.0     # the first and the last single clock's rate, in s/s
    FAR_YEARS = (2500, 3000, 3000)  # the first later pair: midnight, 1 Jan, and its mirror (~1553, ~1053)
    MARGIN = 30 * 86400.0           # never closer than this to year 1 or year 9999

    def __init__(self, max_clocks: int, rng: Optional[random.Random] = None):
        self.max = max(2, max_clocks)
        self.rng = rng or random.Random()
        self.plan = births(self.max)
        self.events = 0                 # births so far, not counting the opening pair
        self.e0: List[float] = []
        self.rate: List[float] = []
        self.t0: List[float] = []
        self.born: List[float] = []
        self.now0 = self.wall0 = 0.0

    def __len__(self) -> int:
        return len(self.e0)

    def error(self, i: int, now: float) -> float:
        return self.e0[i] + self.rate[i] * (now - self.t0[i])

    def errors(self, now: float) -> List[float]:
        return [self.error(i, now) for i in range(len(self.e0))]

    def fastest(self) -> float:
        return max((abs(r) for r in self.rate), default=0.0)

    def next_size(self) -> int:
        """How many clocks the next birth brings; 0 when the swarm is complete."""
        return self.plan[self.events] if self.events < len(self.plan) else 0

    def _add(self, e: float, r: float, now: float) -> None:
        self.e0.append(e)
        self.rate.append(r)
        self.t0.append(now)
        self.born.append(now)

    def _retime(self, i: int, rate: float, now: float) -> None:
        self.e0[i] = self.error(i, now)
        self.t0[i] = now
        self.rate[i] = rate

    def start(self, now: float, wall: Optional[float] = None) -> None:
        """The opening pair, at monotonic time now and epoch time wall: clock 0 stuck at the
        epoch (error falling at 1 s/s), clock 1 as far ahead and running at double speed."""
        wall = time.time() if wall is None else wall
        self.now0, self.wall0 = now, wall
        off = max(3600.0, min(wall - self.STUCK_AT, self._room(wall)))    # 1970 unless now is absurd
        self._add(-off, -1.0, now)
        self._add(off, 1.0, now)

    def _room(self, wall: float) -> float:
        """The most a pair born now may be apart and stay inside years 1..9999 (with a margin)."""
        return min(wall - WALL_MIN, WALL_MAX - wall) - self.MARGIN

    def _offset(self, tier: int, wall: float) -> float:
        """How far apart a pair is born (each clock this far from the true time), in seconds."""
        if tier == 0:                   # centuries: the clock ahead shows midnight, 1 Jan, year 3000
            year = self.rng.choice(self.FAR_YEARS)
            off = (datetime(year, 1, 1) - EPOCH).total_seconds() + self.STUCK_AT - wall
        elif tier == 1:                 # days, and some hours so the time of day differs too
            off = self.rng.uniform(2, 120) * 86400 + self.rng.uniform(2, 22) * 3600
        else:                           # hours
            off = self.rng.uniform(3, 11) * 3600
        return max(3600.0, min(off, self._room(wall)))

    def spawn(self, now: float) -> int:
        """The next birth. Returns how many clocks it added (0 once the swarm is complete)."""
        k = self.next_size()
        if k == 0:
            return 0
        pairs = self.plan[:self.events].count(2)
        singles = self.plan[:self.events].count(1)
        self.events += 1
        if k == 2:                      # a mirrored pair: errors +off and -off, rates opposite
            off = self._offset(pairs % 3, self.wall0 + (now - self.now0))
            r = self.rng.uniform(*self.PAIR_RATE)
            self._add(off, r, now)
            self._add(-off, -r, now)
            return 2
        steps = max(1, self.plan.count(1) - 1)
        target = self.R_FIRST * (self.R_LAST / self.R_FIRST) ** (min(singles, steps) / steps)
        mag = target * self.rng.uniform(0.9, 1.1)
        j = min(range(1, len(self.e0)), key=lambda i: abs(self.rate[i]))     # the slowest, not stuck
        ej = self.error(j, now)
        side = ej if ej else self.rate[j]
        r_new = -mag if side > 0 else mag               # opposite to j's error: j only speeds up
        self._retime(j, self.rate[j] - r_new, now)
        self._add(0.0, r_new, now)
        return 1


# --- what a clock looks like -------------------------------------------------------------------

# The panel clock as this desktop draws it by default (xfce4-panel's digital clock: "Sans 8", the
# date "%Y-%m-%d" over the time "%R", on the light Xfce panel, which is 26 px plus a 1 px border).
# Measured off the live panel; used whenever the live panel cannot be read.
DATE_FMT, TIME_FMT = "%Y-%m-%d", "%R"
FONT_PT = 8.0
DPI = 96.0
BG, INK, EDGE = (246, 245, 244), (46, 52, 54), (178, 172, 166)
PANEL_H = 27                # the top panel, its bottom border included
TEXT_RIGHT = 81             # the clock text's centre, this far left of the panel's right end
BASES = (11 / 27, 22 / 27)  # the two lines' baselines, as a share of the panel's height
PAD = 4                     # empty panel either side of the widest line
FONT_FILES = {(False, False): "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
              (True, False): "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              (False, True): "/usr/share/fonts/truetype/dejavu/DejaVuSans-Oblique.ttf",
              (True, True): "/usr/share/fonts/truetype/dejavu/DejaVuSans-BoldOblique.ttf"}
FONT = FONT_FILES[(False, False)]
FULL_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
FULL_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
               "October", "November", "December")


def strftime(spec: str, dt: datetime) -> str:
    """The panel's format applied to dt, by hand (any year 1..9999, no locale), Pango markup
    dropped. Unknown directives come out empty rather than raise: draw() must never fail."""
    def one(m: "re.Match") -> str:
        flag, c = m.group(1), m.group(2)
        h12 = dt.hour % 12 or 12
        v = {"Y": "%04d" % dt.year, "C": "%02d" % (dt.year // 100), "y": "%02d" % (dt.year % 100),
             "m": "%02d" % dt.month, "d": "%02d" % dt.day, "e": "%2d" % dt.day,
             "H": "%02d" % dt.hour, "k": "%2d" % dt.hour, "I": "%02d" % h12, "l": "%2d" % h12,
             "M": "%02d" % dt.minute, "S": "%02d" % dt.second, "p": "AM" if dt.hour < 12 else "PM",
             "P": "am" if dt.hour < 12 else "pm", "a": WEEKDAYS[dt.weekday()], "A": FULL_DAYS[dt.weekday()],
             "b": MONTHS[dt.month - 1], "h": MONTHS[dt.month - 1], "B": FULL_MONTHS[dt.month - 1],
             "j": "%03d" % dt.timetuple().tm_yday, "u": str(dt.isoweekday()), "w": str(dt.isoweekday() % 7),
             "R": "%02d:%02d" % (dt.hour, dt.minute), "T": "%02d:%02d:%02d" % (dt.hour, dt.minute, dt.second),
             "F": "%04d-%02d-%02d" % (dt.year, dt.month, dt.day),
             "D": "%02d/%02d/%02d" % (dt.month, dt.day, dt.year % 100), "%": "%", "n": " ", "t": " "}.get(c, "")
        if flag == "-":
            v = v.lstrip("0 ") or "0"
        elif flag == "_":
            v = re.sub(r"^0", " ", v)
        elif flag == "^":
            v = v.upper()
        return v
    try:
        text = re.sub(r"<[^>]*>", "", spec)
        text = re.sub(r"%([-_0^#]?)([a-zA-Z%])", one, text)
        return text.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&").strip()
    except Exception:                       # noqa: BLE001
        return ""


def font_file(desc: Optional[str], fc=None) -> Tuple[str, float]:
    """A Pango font name ("Sans 8", "DejaVu Sans Bold 9") as a font file and a size in pixels."""
    words = (desc or "").split()
    pt = FONT_PT
    if words and re.fullmatch(r"\d+(\.\d+)?", words[-1]):
        pt = float(words.pop())
    pt = min(max(pt, 5.0), 24.0)
    bold = any(w.lower() in ("bold", "heavy", "black", "semi-bold", "semibold", "extrabold") for w in words)
    italic = any(w.lower() in ("italic", "oblique") for w in words)
    family = " ".join(w for w in words if w.lower() not in (
        "bold", "heavy", "black", "semi-bold", "semibold", "extrabold", "italic", "oblique", "regular",
        "normal", "book", "medium", "light", "condensed")) or "Sans"
    path = FONT_FILES[(bold, italic)]
    if fc is not None and family.lower() not in ("sans", "dejavu sans", "sans-serif"):
        try:
            got = fc(family + (":bold" if bold else "") + (":italic" if italic else ""))
            if got and os.path.exists(got):
                path = got
        except Exception:                   # noqa: BLE001
            pass
    return path, pt * DPI / 72


def _fc_match(pattern: str) -> str:
    r = subprocess.run(["fc-match", "-f", "%{file}", pattern], capture_output=True, text=True, timeout=2)
    return r.stdout.strip() if r.returncode == 0 else ""


@functools.lru_cache(maxsize=16)
def _font(path: str, px: float):
    from PIL import ImageFont
    try:
        return ImageFont.truetype(path, px)
    except (OSError, ValueError):
        try:
            return ImageFont.truetype(FONT, px)
        except (OSError, ValueError):
            return ImageFont.load_default()


class Look:
    """How the panel's clock looks, and where it sits: formats, fonts, colours, and every clock's
    tile size. Read off the live desktop before the panel clock goes blank (see read_look)."""

    def __init__(self, **kw):
        self.date_fmt, self.time_fmt, self.date_first = DATE_FMT, TIME_FMT, True
        self.date_font = self.time_font = FONT
        self.date_px = self.time_px = FONT_PT * DPI / 72
        self.bg, self.ink, self.edge = BG, INK, EDGE
        self.x0, self.y0, self.w, self.h = 0, 0, 72, PANEL_H     # tile 0, where the panel clock was
        self.bases = (11, 22)                                     # baselines of line 1 and line 2
        self.detected = False                                     # found on the panel, not assumed
        self.__dict__.update(kw)
        self._cache: Dict[Tuple[str, str], bytes] = {}

    def to_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if not k.startswith("_")}

    @classmethod
    def from_dict(cls, d: dict) -> "Look":
        d = dict(d)
        for k in ("bg", "ink", "edge", "bases"):
            if isinstance(d.get(k), list):
                d[k] = tuple(d[k])
        return cls(**d)

    def lines(self, tm: datetime) -> Tuple[str, str]:
        """(date, time) as the panel would print them for this calendar time."""
        return strftime(self.date_fmt, tm), strftime(self.time_fmt, tm)

    def text_width(self, date: str, tim: str) -> int:
        return max(round(_font(self.date_font, self.date_px).getlength(date)),
                   round(_font(self.time_font, self.time_px).getlength(tim)))

    def image(self, date: str, tim: str):
        """One clock: the panel's background, its bottom border, and the two lines centred, the
        date over the time (or the other way round, as the panel has it). A Pillow RGB image."""
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (self.w, self.h), self.bg)
        draw = ImageDraw.Draw(img)
        if self.edge is not None:
            draw.line([(0, self.h - 1), (self.w - 1, self.h - 1)], fill=self.edge)
        rows = [(date, self.date_font, self.date_px), (tim, self.time_font, self.time_px)]
        if not self.date_first:
            rows.reverse()
        for (text, path, px), base in zip(rows, self.bases):
            if text:
                draw.text((self.w / 2, base), text, fill=self.ink, font=_font(path, px), anchor="ms")
        return img

    def pixels(self, date: str, tim: str) -> bytes:
        """image() as BGRX bytes for put_image, cached: the dates change rarely, the times once a
        shown minute (60 a second at most, across a few clocks)."""
        key = (date, tim)
        data = self._cache.get(key)
        if data is None:
            if len(self._cache) > 256:
                self._cache.clear()
            data = self._cache[key] = self.image(date, tim).tobytes("raw", "BGRX")
        return data


def _profile(mask, w: int, h: int) -> List[int]:
    """How many ink pixels each column of a 1-bit-ish mask (a list of rows of bools) holds."""
    return [sum(1 for y in range(h) if mask[y][x]) for x in range(w)]


def find_clock(strip, look: Look, tm: datetime) -> Optional[Tuple[float, int, int, tuple]]:
    """Where the panel clock's text is in a picture of the panel (a Pillow RGB image), found by
    sliding the text it must be showing now (rendered here) along the panel's ink, column by
    column. Returns (text centre x, top ink row, bottom ink row, darkest ink colour), or None."""
    from PIL import Image, ImageDraw
    pw, ph = strip.size
    px = strip.load()
    bg = look.bg

    def inked(c):
        return abs(c[0] - bg[0]) + abs(c[1] - bg[1]) + abs(c[2] - bg[2]) > 150
    rows = range(0, max(1, ph - 1))         # not the border row
    have = [sum(1 for y in rows if inked(px[x, y])) for x in range(pw)]
    date, tim = look.lines(tm)
    tw = look.text_width(date, tim) + 2
    th = ph
    tpl = Image.new("L", (tw, th), 0)
    draw = ImageDraw.Draw(tpl)
    lines = [(date, look.date_font, look.date_px), (tim, look.time_font, look.time_px)]
    if not look.date_first:
        lines.reverse()
    for (text, path, size_px), base in zip(lines, look.bases):
        if text:
            draw.text((tw / 2, base), text, fill=255, font=_font(path, size_px), anchor="ms")
    tp = tpl.load()
    want = [sum(1 for y in rows if y < th and tp[x, y] > 70) for x in range(tw)]

    def blur(p):                            # Pango and Pillow space glyphs a pixel apart here and there
        return [sum(p[max(0, i - 2):i + 3]) for i in range(len(p))]
    have, want = blur(have), blur(want)
    total = sum(want)
    if total < 50 or tw >= pw:
        return None
    best, bx = None, 0
    for x in range(0, pw - tw + 1):
        score = 0
        for i in range(tw):
            score += abs(have[x + i] - want[i])
            if best is not None and score >= best:
                break
        if best is None or score < best:
            best, bx = score, x
    # The clock itself scores about 0.16 on the default panel; other panel text (window titles)
    # about 0.3 at best.
    if best is None or best > 0.24 * total:
        return None
    ink_rows = [y for y in rows for x in range(bx, bx + tw) if inked(px[x, y])]
    if not ink_rows:
        return None
    # Centre on the ink, not on the match: the two renderers' glyph spacing differ by a pixel or two.
    lo, hi = max(0, bx - 3), min(pw, bx + tw + 3)
    cols = [x for x in range(lo, hi) if any(inked(px[x, y]) for y in rows)]
    tcols = [x for x in range(tw) if any(tp[x, y] > 70 for y in rows if y < th)]
    darkest = max((px[x, y] for y in rows for x in range(bx, bx + tw) if inked(px[x, y])),
                  key=lambda c: abs(c[0] - bg[0]) + abs(c[1] - bg[1]) + abs(c[2] - bg[2]))
    centre = bx + tw / 2
    if cols and tcols:
        centre += ((cols[0] + cols[-1]) - (bx + tcols[0] + bx + tcols[-1])) / 2
    return centre, min(ink_rows), max(ink_rows), tuple(darkest)


def read_look(props: Dict[str, str], strip, geom: Tuple[int, int, int, int], now: float,
              utc_off: float, last: Optional[Look] = None, fc=None) -> Look:
    """The panel clock's look, from its xfconf properties (props: name -> value, for the clock
    plugin) and a picture of the top panel (strip, a Pillow image or None, at geom: x, y, w, h).
    Where the clock cannot be found on the panel (it is blank, analogue, or the panel is not
    there), the last look found is kept, or else the default panel's measurements."""
    gx, gy, gw, gh = geom
    look = Look()

    def fmt(name, default):
        v = props.get(name)
        return v if v is not None and v.strip() and props.get("mode", "2") == "2" else default
    look.date_fmt, look.time_fmt = fmt("digital-date-format", DATE_FMT), fmt("digital-time-format", TIME_FMT)
    look.date_first = props.get("digital-layout", "0") != "1"
    look.date_font, look.date_px = font_file(props.get("digital-date-font"), fc)
    look.time_font, look.time_px = font_file(props.get("digital-time-font"), fc)
    look.h = gh
    look.bases = (round(gh * BASES[0]), round(gh * BASES[1]))
    cx = gw - TEXT_RIGHT
    found = None
    if strip is not None:
        try:
            colours = strip.getcolors(gw * gh) or []
            look.bg = tuple(max(colours)[1]) if colours else BG
            border = strip.crop((0, gh - 1, gw, gh)).getcolors(gw) or []
            edge = tuple(max(border)[1]) if border else None
            look.edge = None if edge == look.bg else edge
            if props.get("mode", "2") == "2":       # an analogue (binary, fuzzy...) clock shows no text
                found = find_clock(strip, look, wall(now, utc_off))
        except Exception:                   # noqa: BLE001
            log.exception("could not read the panel clock's place; using the default")
            found = None
    if found is None and last is not None and last.h == gh and last.w > 0:
        last = Look.from_dict(last.to_dict())
        last.date_fmt, last.time_fmt, last.date_first = look.date_fmt, look.time_fmt, look.date_first
        last.detected = False
        return last
    if found is not None:
        cx, top, bottom, look.ink = found
        date, tim = look.lines(wall(now, utc_off))
        d1 = _font(look.date_font, look.date_px).getbbox(date or "0", anchor="ls")[1]
        t2 = _font(look.time_font, look.time_px).getbbox(tim or "0", anchor="ls")[3]
        first, second = (d1, t2) if look.date_first else (
            _font(look.time_font, look.time_px).getbbox(tim or "0", anchor="ls")[1],
            _font(look.date_font, look.date_px).getbbox(date or "0", anchor="ls")[3])
        bases = (top - first, bottom + 1 - second)
        if 0 < bases[0] < bases[1] <= gh:
            look.bases = bases
        look.detected = True
    # As wide as the widest line it will ever print, so every clock in the column is the same.
    samples = [datetime(2000, m, 20 + m % 7, 23 if m % 2 else 0, 58, 58) for m in range(1, 13)]
    samples.append(wall(now, utc_off))
    look.w = max(look.text_width(*look.lines(dt)) for dt in samples) + 2 * PAD
    look.x0 = gx + round(cx - look.w / 2)
    look.y0 = gy
    return look


def column(look: Look, n: int, sw: int, sh: int) -> List[Tuple[int, int]]:
    """Top-left corners: clock 0 exactly where the panel clock was, every next one straight under
    the one before, touching (each tile has the panel's bottom border, so they read as a stack of
    panel clocks). A column that would leave the screen carries on in the next column to its left."""
    per = max(1, (sh - look.y0) // look.h)
    spots = []
    for i in range(n):
        col, row = divmod(i, per)
        x = max(0, min(look.x0 - col * look.w, sw - look.w))
        spots.append((x, look.y0 + row * look.h))
    return spots


# --- one clock on screen -----------------------------------------------------------------------

class Clock:
    """One clock: a click-through layer the size of the panel clock, and a back buffer on the X
    server that holds what it shows (also the window's background, for repaints)."""

    def __init__(self, overlay: Overlay, x: int, y: int, look: Look, gc):
        self.overlay, self.x, self.y, self.look, self.gc = overlay, x, y, look, gc
        self.w, self.h = look.w, look.h
        self.last = None
        self.lines: Tuple[str, str] = ("", "")
        self.layer: Optional[Layer] = None
        self.back = None
        self.wid = 0
        try:
            self._create()
        except Exception:
            self.destroy()
            raise

    def _create(self) -> None:
        root = self.overlay.root
        self.back = root.create_pixmap(self.w, self.h, 24)
        self._put(self.look.pixels("", ""))
        # Its background is the back buffer: when something that covered the clock goes away and
        # no compositor keeps the window's pixels, the X server repaints the last frame from it.
        layer = self.overlay._window(self.x, self.y, self.w, self.h, "clock", Z, background_pixmap=self.back)
        self.layer = self.overlay._show(layer)
        self.wid = layer.win.id

    def _put(self, data: bytes) -> None:
        rows = max(1, 200_000 // (self.w * 4))
        for top in range(0, self.h, rows):
            n = min(rows, self.h - top)
            self.back.put_image(self.gc, 0, top, self.w, n, X.ZPixmap, 24, 0,
                                data[top * self.w * 4:(top + n) * self.w * 4])

    def draw(self, shown: float, utc_off: float = 0.0) -> None:
        """Show this time (epoch seconds) at this UTC offset, as the panel would. Sends nothing
        when the text has not changed since the last frame."""
        lines = self.look.lines(wall(shown, utc_off))
        if lines == self.last:
            return
        self.last = self.lines = lines
        self._put(self.look.pixels(*lines))
        self.layer.win.copy_area(self.gc, self.back, 0, 0, self.w, self.h, 0, 0)

    def destroy(self) -> None:
        """Safe to call twice, and after the X connection is gone."""
        if self.layer is not None:
            self.layer.destroy()
            self.layer = None
        try:
            if self.back is not None:
                self.back.free()
        except Exception:
            pass
        self.back = None

    def repaint(self) -> None:
        """Draw the next frame even if nothing changed (a fallback, in case exposed pixels came
        back wrong)."""
        self.last = None


# --- the effect --------------------------------------------------------------------------------

class ClockSwarm(Effect):
    id, name = "time.clock_swarm", "Clock swarm"
    description = "Clocks everywhere, all wrong. On average, exactly right."
    category, tier = "time", 2
    ambient = "random"      # the OS's: it turns up by itself during a round, never on the phones (#109)
    # Every trigger that ships (phone, operator page, escalation, tools/mvp fire) sends no params,
    # and outside a round an effect gets at most 60 s. A birth every 5 s (one clock, then a pair,
    # in turn) fills the screen with all 10 by 30 s, the fastest near 60 s/s.
    params = {"interval_s": Param(3, 60, 5, "s"), "max_clocks": Param(2, 16, 10, "")}
    default_duration_ms = 60_000
    max_duration_ms = 60_000
    cooldown_ms = 30_000

    def __init__(self, overlay: Overlay = OVERLAY, panel: PanelClock = PANEL):
        self.overlay, self.panel = overlay, panel
        self.task: Optional[asyncio.Task] = None
        self.giveback: Optional[asyncio.Task] = None      # the panel clock going back after the drawing died
        self.clocks: List[Clock] = []
        self.gc = None
        self.swarm: Optional[Swarm] = None
        self.panel_hidden = False
        self.spots: List[Tuple[int, int]] = []
        self.look: Optional[Look] = None
        self.last_look: Optional[Look] = None   # the last look found on the panel, for refires
        self.interval = self.params["interval_s"].default
        self.next_birth = 0.0
        self.frames = 0
        try:
            panel.recover()                     # a previous agent may have died with the clock blank
        except Exception:
            log.exception("could not check for an unclean exit")
        _drop_debug()

    def _top_panel(self, sw: int, sh: int) -> Tuple[int, int, int, int]:
        """The top xfce4-panel's x, y, width and height (the default panel's place if none)."""
        d, root = self.overlay.d, self.overlay.root
        best = None
        try:
            clients = root.get_full_property(d.intern_atom("_NET_CLIENT_LIST"), X.AnyPropertyType)
            for wid in (clients.value if clients else []):
                try:
                    win = d.create_resource_object("window", int(wid))
                    if not any("xfce4-panel" in c for c in (win.get_wm_class() or ())):
                        continue
                    g = win.get_geometry()
                    pos = win.translate_coords(root, 0, 0)
                    x, y, w, h = -pos.x, -pos.y, g.width, g.height
                except Exception:
                    continue
                if w >= h and w >= sw // 3 and 0 <= y and y + h / 2 < sh / 2 and 12 <= h <= 96:
                    if best is None or y < best[1]:
                        best = (max(0, x), y, min(w, sw - max(0, x)), h)
        except Exception:
            log.exception("could not find the top panel")
        return best or (0, 0, sw, PANEL_H)

    def _panel_picture(self, geom: Tuple[int, int, int, int]):
        """What the top panel looks like now, as a Pillow RGB image (None if it cannot be read)."""
        from PIL import Image
        x, y, w, h = geom
        try:
            reply = self.overlay.root.get_image(x, y, w, h, X.ZPixmap, 0xFFFFFFFF)
            return Image.frombytes("RGB", (w, h), bytes(reply.data), "raw", "BGRX")
        except Exception:
            log.exception("could not read the top panel's pixels")
            return None

    async def start(self, params: Dict[str, int]) -> None:
        await self.stop()
        await asyncio.to_thread(self.panel.recover)
        interval = self.params["interval_s"].clamp(params.get("interval_s", self.params["interval_s"].default))
        count = self.params["max_clocks"].clamp(params.get("max_clocks", self.params["max_clocks"].default))
        user = desktop_user()
        if user is None:
            raise RuntimeError("cannot tell who the desktop user is")
        sw, sh = self.overlay.size()
        if self.overlay.screen.root_depth != 24:
            # The clocks are 24-bit pixmaps (as overlay.picture() needs too). Fail before the panel
            # clock is touched, rather than blank it and then show nothing.
            raise RuntimeError(f"the clock swarm needs a 24-bit screen, not {self.overlay.screen.root_depth}")
        rng = random.Random()
        # The panel clock's look and place, read before it goes blank. X requests stay on this
        # thread; xfconf and Pillow go to a worker.
        geom = self._top_panel(sw, sh)
        picture = self._panel_picture(geom)
        try:
            props = await asyncio.to_thread(self.panel.props, user)
        except Exception:
            log.exception("could not read the panel clock's settings")
            props = {}
        now = time.time()
        look = await asyncio.to_thread(read_look, props, picture, geom, now, time.localtime(now).tm_gmtoff,
                                       self.last_look, _fc_match)
        if look.detected:
            self.last_look = look
        self.look, self.spots = look, column(look, count, sw, sh)
        try:
            self.panel_hidden = await asyncio.to_thread(self.panel.hide, user)
        except Exception:                       # the clocks still run; stop() restores what was saved
            log.exception("could not blank the panel clock")
        try:
            pix = self.overlay.root.create_pixmap(1, 1, 24)
            self.gc = pix.create_gc(graphics_exposures=False)
            pix.free()
            self.swarm = Swarm(count, rng)
            now_m = time.monotonic()
            self.swarm.start(now_m, time.time())
            for i in range(2):
                self._add_clock(i)
            self.interval = interval
            self.next_birth = now_m + interval
            self._frame(time.time(), now_m)
            self._write_debug(time.time(), time.monotonic())
            self.task = asyncio.create_task(self._run())
        except Exception:
            await self.stop()
            raise

    def _add_clock(self, i: int) -> None:
        x, y = self.spots[i]
        self.clocks.append(Clock(self.overlay, x, y, self.look, self.gc))

    def _frame(self, now: float, now_m: float) -> None:
        self.frames += 1
        if self.frames % FPS == 0:              # about once a second, every clock is drawn afresh
            for clock in self.clocks:
                clock.repaint()
        off = time.localtime(now).tm_gmtoff
        for i, clock in enumerate(self.clocks):
            clock.draw(now + self.swarm.error(i, now_m), off)
        self.overlay.flush()
        if self.overlay.d is None:              # flush() found the X connection gone, layers and all
            raise RuntimeError("the overlay's X connection is gone")

    async def _run(self) -> None:
        next_debug = time.monotonic() + 1.0
        try:
            while True:
                now_m, now = time.monotonic(), time.time()
                n, k = len(self.clocks), self.swarm.next_size()
                born = k > 0 and now_m >= self.next_birth
                if born:
                    for i in range(self.swarm.spawn(now_m)):
                        self._add_clock(n + i)
                    self.next_birth += self.interval
                self._frame(now, now_m)
                if born or now_m >= next_debug:
                    self._write_debug(now, now_m)
                    next_debug = now_m + 1.0
                await asyncio.sleep(max(0.01, 1 / FPS - (time.monotonic() - now_m)))
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("the clock swarm stopped drawing; giving the panel clock back")
            self._give_up()

    def _give_up(self) -> None:
        """The drawing died (the X connection dropped, or a bug): never leave the desktop with the
        true time hidden and nothing in its place. The clocks go, and the panel clock comes back now,
        off the event loop; stop() later waits for that rather than cutting it short."""
        clocks, self.clocks = self.clocks, []
        for clock in clocks:
            clock.destroy()
        self.overlay.flush()
        _drop_debug()
        self.panel_hidden = False
        if self.panel.saved is not None and self.giveback is None:
            self.giveback = asyncio.create_task(asyncio.to_thread(self.panel.restore))

    def _write_debug(self, now: float, now_m: float) -> None:
        """What every clock shows at one instant (one `now` for all of them), as exact floats."""
        clocks = []
        off = time.localtime(now).tm_gmtoff
        for i, c in enumerate(self.clocks):
            e = self.swarm.error(i, now_m)
            clocks.append({"win": c.wid, "x": c.x, "y": c.y, "w": c.w, "h": c.h,
                           "shown": now + e, "error": e, "lines": list(self.look.lines(wall(now + e, off))),
                           "rate": self.swarm.rate[i], "age": now_m - self.swarm.born[i],
                           "date": date_text(wall(now + e, off)), "utc_off": off})
        data = {"t": now, "panel_hidden": self.panel_hidden, "interval_s": self.interval,
                "max_clocks": self.swarm.max, "fps": FPS, "look": self.look.to_dict(), "clocks": clocks}
        try:
            tmp = DEBUG_JSON + ".tmp"
            with open(tmp, "w") as fh:
                json.dump(data, fh)
            os.replace(tmp, DEBUG_JSON)
        except OSError:
            log.exception("cannot write %s", DEBUG_JSON)

    async def stop(self) -> None:
        task, self.task = self.task, None
        if task:
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass
        giveback, self.giveback = self.giveback, None
        if giveback is not None:                # let it finish: cutting it short would leave the note
            try:
                await asyncio.shield(giveback)
            except Exception:
                log.exception("putting the panel clock back failed")
        clocks, self.clocks = self.clocks, []
        for clock in clocks:
            clock.destroy()
        if self.gc is not None:
            try:
                self.gc.free()
            except Exception:
                pass
            self.gc = None
        self.overlay.flush()
        _drop_debug()
        if self.panel.saved is not None:
            await asyncio.to_thread(self.panel.restore)
        self.panel_hidden = False


def _drop_debug() -> None:
    for path in (DEBUG_JSON, DEBUG_JSON + ".tmp"):
        try:
            os.unlink(path)
        except OSError:
            pass
