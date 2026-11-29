"""Time effects: the clock swarm. Owner: Micfong's seat (assigned overnight, issue #67).

The real clock in the panel goes blank, and clocks start to appear all over the screen: first a
pair, then one more every few seconds. Every one of them is wrong, and they keep getting more
wrong, some running fast, some backwards. But the errors always add up to zero, so the average of
the clocks on screen is exactly the true time, at every instant.

How the panel clock is blanked: xfce4-panel's clock plugin (plugin-N whose value is "clock" in the
xfconf channel xfce4-panel) is switched to digital mode with its time and date formats set to a
single space. The previous values, including which properties did not exist, are written to
RESTORE_NOTE before anything changes. stop() puts every value back exactly and deletes the
properties that were not there before. xfconf keeps settings on disk, so if the agent dies with
the clock blank, the next agent puts it back from the note (when it starts, and before each start).

On GNOME the clock is the top bar's, inside the shell: there the agent's shell extension hides it
and shows it again (ShellClock below, gnome.py). The top bar is not a window, but it reserves its
space in the work area, which keeps the clocks off it.

How the clocks are drawn: each clock is an overlay layer (overlay.py: an override-redirect window
with an empty input shape, so it never takes focus and every click goes through it), shaped to a
round face with a digital readout underneath. The face is drawn once with Pillow and kept on the X
server; each frame copies it into a back buffer, draws the hands and the lit segments with plain X
requests, and copies the result to the window. No pixels travel per frame, which keeps it cheap on
a software-rendered VM. The layers belong to the overlay's X connection, so if the agent dies the X
server removes them.

The maths: clock i shows true time + e_i(t), and every e_i is a straight line between births, so
it is continuous. The pair starts at +offset and -offset with opposite rates. Each later clock is
born showing the true time (e = 0) with a rate faster than any clock so far, and at that instant the
slowest existing clock's rate changes by minus that rate. The errors and the rates both still sum to
zero. The new rate's sign is chosen so that no clock ever heads back towards the true time: every
|e_i| only grows. There is no average readout anywhere: the punchline is spoken.

Every second the clocks' current state goes to DEBUG_JSON, so tests can check the invariant.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import random
import re
import subprocess
import time
from typing import Dict, List, Optional, Tuple

from Xlib import X
from Xlib.ext import shape

from .. import gnome
from ..core import Effect, Param
from ..overlay import Layer, Overlay
from ..session import desktop_env, desktop_user, run_as
from .display import OVERLAY

log = logging.getLogger("oos.clocks")

DEBUG_JSON = "/tmp/oos-clock-swarm.json"            # the clocks now: written every second, gone when stopped
# The panel clock's settings to put back, while we hold it blank. In /var/tmp, not /tmp: Debian 13
# mounts /tmp as tmpfs, but xfconf keeps the blank format on disk across a reboot.
RESTORE_NOTE = "/var/tmp/oos-clock-swarm-restore.json"

FPS = 6
Z = 5                       # below the frozen screen (10) and the fake cursor (20)
D_MAX, D_MIN = 176, 96      # a clock face's diameter in pixels
GAP = 14                    # at least this much empty space between two clocks
EDGE = 6                    # and between a clock and the screen edge or a panel

FACE, INK, PILL, SECOND = (251, 246, 234), (34, 34, 38), (20, 21, 25), (214, 40, 40)
ACCENTS = [(255, 176, 0), (46, 230, 166), (51, 204, 255), (255, 92, 138), (182, 240, 60),
           (255, 122, 26), (180, 140, 255), (255, 77, 77), (255, 225, 77), (106, 176, 255),
           (255, 143, 112), (61, 242, 230), (240, 92, 255), (92, 255, 122), (255, 209, 102),
           (232, 232, 232)]
DIGITS = {0: "abcdef", 1: "bc", 2: "abdeg", 3: "abcdg", 4: "bcfg", 5: "acdfg", 6: "acdefg", 7: "abc",
          8: "abcdefg", 9: "abcdfg"}
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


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


class ShellClock:
    """GNOME: the top bar's clock, hidden by the agent's shell extension (gnome.py) and shown again.
    The stand-in for PanelClock there, with the same hide/restore/recover/saved. Nothing is saved
    on disk: the shell holds the change on a lease the agent renews, and shows the clock again by
    itself within seconds of the agent dying, so there is no restore note."""

    def __init__(self):
        self.lease = gnome.Lease("HideClock", "true", "false")
        self.saved: Optional[dict] = None       # not None while we hold the clock hidden

    def hide(self, user) -> bool:
        if not gnome.ensure():
            log.warning("top bar clock: the shell extension %s is not answering; the clock stays", gnome.UUID)
            return False
        if not self.lease.take():
            log.warning("top bar clock: the shell did not hide it; the clock stays")
            return False
        self.saved = {}
        return True

    def restore(self) -> bool:
        saved, self.saved = self.saved, None
        if saved is None:
            return True
        return self.lease.release()

    def recover(self) -> None:
        if self.saved is None and not self.lease.held:
            gnome.call("HideClock", "false", "0")


SHELL_CLOCK = ShellClock()


# --- the maths ---------------------------------------------------------------------------------

class Swarm:
    """The clocks' errors. Clock i shows true time + error(i, now). Pure arithmetic, no display.

    Each error is e0 + rate * (now - t0): a straight line, re-anchored (never moved) whenever its
    rate changes. Invariants, at every instant: sum of errors == 0, sum of rates == 0, and every
    clock's |error| is non-decreasing (each rate has the same sign as its clock's error)."""
    OFFSET = (150.0, 600.0)     # the pair starts this many seconds either side of the true time
    PAIR_RATE = (1.4, 2.2)      # seconds per second: one runs 2.4-3.2x, the other backwards at 0.4-1.2x
    R_FIRST, R_LAST = 3.0, 150.0   # the first and the last clock born after the pair, in s/s

    def __init__(self, max_clocks: int, rng: Optional[random.Random] = None):
        self.max = max(2, max_clocks)
        self.rng = rng or random.Random()
        self.e0: List[float] = []
        self.rate: List[float] = []
        self.t0: List[float] = []
        self.born: List[float] = []

    def __len__(self) -> int:
        return len(self.e0)

    def error(self, i: int, now: float) -> float:
        return self.e0[i] + self.rate[i] * (now - self.t0[i])

    def errors(self, now: float) -> List[float]:
        return [self.error(i, now) for i in range(len(self.e0))]

    def fastest(self) -> float:
        return max((abs(r) for r in self.rate), default=0.0)

    def _add(self, e: float, r: float, now: float) -> None:
        self.e0.append(e)
        self.rate.append(r)
        self.t0.append(now)
        self.born.append(now)

    def _retime(self, i: int, rate: float, now: float) -> None:
        self.e0[i] = self.error(i, now)
        self.t0[i] = now
        self.rate[i] = rate

    def start(self, now: float) -> None:
        """The cancelling pair: +offset running fast, -offset running slow, opposite rates."""
        offset = self.rng.uniform(*self.OFFSET)
        r0 = self.rng.uniform(*self.PAIR_RATE)
        sign = self.rng.choice((1.0, -1.0))
        self._add(sign * offset, sign * r0, now)
        self._add(-sign * offset, -sign * r0, now)

    def spawn(self, now: float) -> int:
        """One more clock, born at the true time. Returns the index of the clock whose rate changed."""
        k = len(self.e0) - 1                            # 1 for the first clock after the pair
        steps = max(1, self.max - 3)
        target = self.R_FIRST * (self.R_LAST / self.R_FIRST) ** (min(k - 1, steps) / steps)
        mag = max(target * self.rng.uniform(0.9, 1.1), self.fastest() * 1.1 + 0.5)
        j = min(range(len(self.e0)), key=lambda i: abs(self.rate[i]))     # the slowest clock
        ej = self.error(j, now)
        side = ej if ej else self.rate[j]
        r_new = -mag if side > 0 else mag               # opposite to j's error: j only speeds up
        self._retime(j, self.rate[j] - r_new, now)
        self._add(0.0, r_new, now)
        return j


# --- what a clock looks like -------------------------------------------------------------------

def size(d: int) -> Tuple[int, int]:
    """A clock's window: the face's diameter wide, the face plus the readout tucked under it tall."""
    return d, d - round(d * 0.07) + round(d * 0.27)


def layout(d: int) -> dict:
    """Where everything goes in a clock of diameter d, in window coordinates. Tests use segments
    to read the digital readout back off the screen."""
    w, h = size(d)
    ph, ov, pw = round(d * 0.27), round(d * 0.07), round(d * 0.92)
    px, py = (d - pw) // 2, d - ov
    pad = round(ph * 0.2)
    dh = ph - 2 * pad
    avail = pw - round(ph * 0.6)
    while True:
        t = max(2, round(dh / 7))
        dw = round(dh * 0.56)
        g = max(2, round(dw * 0.25))
        total = 6 * dw + 2 * t + 7 * g
        if total <= avail or dh <= 8:
            break
        dh -= 1
    x, y0 = px + (pw - total) // 2, py + (ph - dh) // 2
    segments, colons = [], []
    for slot in range(8):
        if slot in (2, 5):
            colons += [(x, y0 + round(dh * 0.3) - t // 2, t, t), (x, y0 + round(dh * 0.7) - t // 2, t, t)]
            x += t + g
            continue
        h2 = dh // 2
        upper = (y0 + t, h2 - t // 2 - t)
        lower = (y0 + h2 - t // 2 + t, dh - t - (h2 - t // 2 + t))
        segments.append({
            "a": (x + t, y0, dw - 2 * t, t),
            "b": (x + dw - t, upper[0], t, upper[1]),
            "c": (x + dw - t, lower[0], t, lower[1]),
            "d": (x + t, y0 + dh - t, dw - 2 * t, t),
            "e": (x, lower[0], t, lower[1]),
            "f": (x, upper[0], t, upper[1]),
            "g": (x + t, y0 + h2 - t // 2, dw - 2 * t, t),
        })
        x += dw + g
    return {"d": d, "w": w, "h": h, "r": d / 2, "pill": (px, py, pw, ph),
            "segments": segments, "colons": colons}


def _mix(a, b, share: float):
    return tuple(round(x * share + y * (1 - share)) for x, y in zip(a, b))


def face_image(d: int, accent):
    """The parts of a clock that never move, as a Pillow RGB image: the rim in the clock's own
    colour, the dial, and the readout with every segment unlit. Drawn three times over and scaled
    down, so the edges are smooth. A missing font only loses the numerals."""
    from PIL import Image, ImageDraw, ImageFont
    s = 3
    lay = layout(d)
    w, h = lay["w"], lay["h"]
    img = Image.new("RGB", (w * s, h * s), accent)
    draw = ImageDraw.Draw(img)
    r = d * s / 2
    rim = max(3, round(d * 0.045)) * s
    draw.ellipse([0, 0, d * s - 1, d * s - 1], fill=accent)
    draw.ellipse([rim, rim, d * s - 1 - rim, d * s - 1 - rim], fill=FACE)
    for i in range(60):
        a = i * math.pi / 30
        long = i % 5 == 0
        r_out = r - rim - d * s * 0.025
        r_in = r_out - d * s * (0.085 if long else 0.035)
        width = round(d * s * (0.028 if long else 0.01))
        draw.line([(r + r_in * math.sin(a), r - r_in * math.cos(a)),
                   (r + r_out * math.sin(a), r - r_out * math.cos(a))], fill=INK, width=max(1, width))
    try:
        font = ImageFont.truetype(FONT, round(d * s * 0.13))
        for n, a in ((12, 0), (3, 90), (6, 180), (9, 270)):
            rad = math.radians(a)
            cx, cy = r + r * 0.54 * math.sin(rad), r - r * 0.54 * math.cos(rad)
            draw.text((cx, cy), str(n), fill=INK, font=font, anchor="mm")
    except (OSError, ValueError):
        pass
    px, py, pw, ph = (v * s for v in lay["pill"])
    draw.rounded_rectangle([px, py, px + pw - 1, py + ph - 1], radius=ph // 2, fill=PILL,
                           outline=accent, width=max(2, round(d * 0.012)) * s)
    ghost = _mix(accent, PILL, 0.08)
    for digit in lay["segments"]:
        for (x, y, sw, sh) in digit.values():
            draw.rectangle([x * s, y * s, (x + sw) * s - 1, (y + sh) * s - 1], fill=ghost)
    for (x, y, sw, sh) in lay["colons"]:
        draw.rectangle([x * s, y * s, (x + sw) * s - 1, (y + sh) * s - 1], fill=accent)
    return img.resize((w, h), Image.LANCZOS)


def plan(rng: random.Random, area: Tuple[int, int, int, int], n: int) -> Tuple[int, List[Tuple[int, int]]]:
    """A face diameter and n spots (top-left corners) in area that never overlap: the area is cut
    into a grid with at least n cells, as big as the clocks can be, and each clock sits somewhere
    random inside its own randomly chosen cell."""
    ax, ay, aw, ah = area
    best = None
    for cols in range(1, n + 1):
        rows = -(-n // cols)
        cw, ch = aw / cols, ah / rows
        d = D_MAX
        while d > D_MIN and (size(d)[0] + GAP > cw or size(d)[1] + GAP > ch):
            d -= 2
        key = (d, cols * rows)
        if best is None or key > best[0]:
            best = (key, cols, rows, cw, ch)
    (d, _), cols, rows, cw, ch = best
    w, h = size(d)
    cells = [(c, r) for r in range(rows) for c in range(cols)]
    rng.shuffle(cells)
    spots = []
    for c, r in cells[:n]:
        x = ax + c * cw + GAP / 2 + rng.uniform(0, max(0.0, cw - w - GAP))
        y = ay + r * ch + GAP / 2 + rng.uniform(0, max(0.0, ch - h - GAP))
        spots.append((int(x), int(y)))
    return d, spots


# --- one clock on screen -----------------------------------------------------------------------

class Clock:
    """One clock: a shaped, click-through layer, its face on the X server, and a back buffer."""

    def __init__(self, overlay: Overlay, x: int, y: int, d: int, face, accent, pens: "Pens"):
        self.overlay, self.x, self.y, self.d, self.accent, self.pens = overlay, x, y, d, accent, pens
        self.lay = layout(d)
        self.w, self.h = self.lay["w"], self.lay["h"]
        self.last = None
        self.layer: Optional[Layer] = None
        self.face = self.back = self.lit = None
        self.wid = 0
        try:
            self._create(face)
        except Exception:
            self.destroy()
            raise

    def _create(self, face) -> None:
        overlay, pens, d = self.overlay, self.pens, self.d
        root, depth = overlay.root, overlay.screen.root_depth
        self.face = _upload(root, face)
        self.back = root.create_pixmap(self.w, self.h, depth)
        self.back.copy_area(pens.copy, self.face, 0, 0, self.w, self.h, 0, 0)
        self.lit = self.back.create_gc(foreground=pens.pixel(self.accent), graphics_exposures=False)
        mask = root.create_pixmap(self.w, self.h, 1)
        m = mask.create_gc(foreground=0)
        mask.fill_rectangle(m, 0, 0, self.w, self.h)
        m.change(foreground=1)
        mask.fill_arc(m, 0, 0, d, d, 0, 360 * 64)
        px, py, pw, ph = self.lay["pill"]
        mask.fill_arc(m, px, py, ph, ph, 0, 360 * 64)
        mask.fill_arc(m, px + pw - ph, py, ph, ph, 0, 360 * 64)
        mask.fill_rectangle(m, px + ph // 2, py, pw - ph, ph)
        m.free()
        # The same two steps overlay.sprite() takes: a click-through window, shaped, then shown.
        # Its background is the back buffer, not the bare face: when something that covered the
        # clock goes away (a frozen screen ending, a menu it is raised above) and no compositor
        # keeps the window's pixels, the X server repaints from the background, which then still
        # has the hands and the lit digits of the last frame. (The server keeps a reference to the
        # pixmap; draw() copies to the window as well, so nothing relies on that for normal frames.)
        layer = overlay._window(self.x, self.y, self.w, self.h, "clock", Z, background_pixmap=self.back)
        layer.win.shape_mask(shape.SO.Set, shape.SK.Bounding, 0, 0, mask)
        mask.free()
        self.layer = overlay._show(layer)
        self.wid = layer.win.id

    def draw(self, shown: float) -> None:
        """Show this time (epoch seconds), in local time: hands and HH:MM:SS. Skips the X requests
        when nothing visible changed since the last frame."""
        tm = time.localtime(shown)
        sec = tm.tm_sec + (shown - math.floor(shown))
        mins = tm.tm_min + sec / 60
        hours = tm.tm_hour % 12 + mins / 60
        r, c = self.lay["r"], self.d // 2

        def at(turn: float, length: float) -> Tuple[int, int]:
            a = turn * 2 * math.pi
            return round(c + length * r * math.sin(a)), round(c - length * r * math.cos(a))

        hour, minute = at(hours / 12, 0.5), at(mins / 60, 0.72)
        tip, tail = at(sec / 60, 0.8), at(sec / 60 + 0.5, 0.18)
        text = "%02d%02d%02d" % (tm.tm_hour, tm.tm_min, tm.tm_sec)
        key = (hour, minute, tip, text)
        if key == self.last:
            return
        self.last = key
        p, back = self.pens, self.back
        back.copy_area(p.copy, self.face, 0, 0, self.w, self.h, 0, 0)
        back.line(p.hour, c, c, *hour)
        back.line(p.minute, c, c, *minute)
        back.line(p.second, *tail, *tip)
        cap = max(3, round(r * 0.07))
        back.fill_arc(p.cap, c - cap, c - cap, 2 * cap, 2 * cap, 0, 360 * 64)
        rects = [self.lay["segments"][i][s] for i, ch in enumerate(text) for s in DIGITS[int(ch)]]
        back.poly_fill_rectangle(self.lit, rects)
        self.layer.win.copy_area(p.copy, back, 0, 0, self.w, self.h, 0, 0)

    def destroy(self) -> None:
        """Safe to call twice, and after the X connection is gone."""
        if self.layer is not None:
            self.layer.destroy()
            self.layer = None
        for res in (self.lit, self.back, self.face):
            try:
                if res is not None:
                    res.free()
            except Exception:
                pass
        self.lit = self.back = self.face = None


    def repaint(self) -> None:
        """Draw the next frame even if nothing moved (a fallback, in case exposed pixels came back
        without the hands)."""
        self.last = None


def _upload(root, image):
    """A Pillow RGB image into a new pixmap on the X server (as overlay.picture() does)."""
    w, h = image.size
    data = image.convert("RGB").tobytes("raw", "BGRX")
    pix = root.create_pixmap(w, h, 24)
    gc = pix.create_gc()
    rows = max(1, 200_000 // (w * 4))
    for top in range(0, h, rows):
        n = min(rows, h - top)
        pix.put_image(gc, 0, top, w, n, X.ZPixmap, 24, 0, data[top * w * 4:(top + n) * w * 4])
    gc.free()
    return pix


class Pens:
    """The graphics contexts every clock shares: the hands, the centre cap, a plain copy."""

    def __init__(self, overlay: Overlay, d: int):
        self.cmap = overlay.screen.default_colormap
        self._pixels: Dict[tuple, int] = {}
        pix = overlay.root.create_pixmap(1, 1, overlay.screen.root_depth)
        try:
            def pen(colour, width=0):
                return pix.create_gc(foreground=self.pixel(colour), line_width=width,
                                     cap_style=X.CapRound, join_style=X.JoinRound, graphics_exposures=False)
            self.copy = pix.create_gc(graphics_exposures=False)
            self.hour = pen(INK, max(4, round(d / 24)))
            self.minute = pen(INK, max(3, round(d / 36)))
            self.second = pen(SECOND, max(2, round(d / 64)))
            self.cap = pen(SECOND)
        finally:
            pix.free()

    def pixel(self, colour) -> int:
        if colour not in self._pixels:
            self._pixels[colour] = self.cmap.alloc_color(*(v * 257 for v in colour)).pixel
        return self._pixels[colour]

    def free(self) -> None:
        for gc in (self.copy, self.hour, self.minute, self.second, self.cap):
            try:
                gc.free()
            except Exception:
                pass


# --- the effect --------------------------------------------------------------------------------

class ClockSwarm(Effect):
    id, name = "time.clock_swarm", "Clock swarm"
    description = "Clocks everywhere, all wrong. On average, exactly right."
    category, tier = "time", 2
    # Every trigger that ships (phone, operator page, escalation, tools/mvp fire) sends no params,
    # and outside a round an effect gets at most 60 s. A clock every 5 s fills the screen with all
    # 10 by 40 s, the fastest at minutes per second; every 10 s would reach only 7, at ~35 s/s.
    params = {"interval_s": Param(3, 60, 5, "s"), "max_clocks": Param(2, 16, 10, "")}
    default_duration_ms = 60_000
    max_duration_ms = 60_000
    cooldown_ms = 30_000

    def __init__(self, overlay: Overlay = OVERLAY, panel: PanelClock = PANEL):
        self.overlay, self.panel = overlay, panel
        self.task: Optional[asyncio.Task] = None
        self.faces_task: Optional[asyncio.Task] = None
        self.giveback: Optional[asyncio.Task] = None      # the panel clock going back after the drawing died
        self.clocks: List[Clock] = []
        self.pens: Optional[Pens] = None
        self.swarm: Optional[Swarm] = None
        self.panel_hidden = False
        self.faces: list = []
        self.spots: List[Tuple[int, int]] = []
        self.accents: list = []
        self.d = D_MAX
        self.interval = self.params["interval_s"].default
        self.next_birth = 0.0
        self.frames = 0
        try:
            panel.recover()                     # a previous agent may have died with the clock blank
            if panel is PANEL and desktop_env() == "gnome":
                SHELL_CLOCK.recover()           # show it now rather than when the lease runs out
        except Exception:
            log.exception("could not check for an unclean exit")
        _drop_debug()

    def _free_area(self, sw: int, sh: int) -> Tuple[int, int, int, int]:
        """The screen minus the panels. The work area (_NET_WORKAREA) leaves out panels that
        reserve space; every xfce4-panel window (an auto-hidden dock reserves none, and may be
        parked off screen) also takes a band as thick as itself off the edge it belongs to."""
        top = bottom = left = right = 0
        d, root = self.overlay.d, self.overlay.root
        try:
            wa = root.get_full_property(d.intern_atom("_NET_WORKAREA"), X.AnyPropertyType)
            if wa and len(wa.value) >= 4:
                x, y, w, h = (int(v) for v in wa.value[:4])
                top, left, bottom, right = max(0, y), max(0, x), max(0, sh - y - h), max(0, sw - x - w)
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
                if w >= h:
                    if y + h / 2 < sh / 2:
                        top = max(top, h + max(0, y))
                    else:
                        bottom = max(bottom, h + max(0, sh - y - h))
                elif x + w / 2 < sw / 2:
                    left = max(left, w + max(0, x))
                else:
                    right = max(right, w + max(0, sw - x - w))
        except Exception:
            log.exception("could not find the panels; using the whole screen")
        top, bottom = min(top, sh // 4), min(bottom, sh // 4)
        left, right = min(left, sw // 4), min(right, sw // 4)
        return (left + EDGE, top + EDGE, sw - left - right - 2 * EDGE, sh - top - bottom - 2 * EDGE)

    async def start(self, params: Dict[str, int]) -> None:
        await self.stop()
        if self.panel is PANEL and desktop_env() == "gnome":
            self.panel = SHELL_CLOCK            # the top bar's clock, not an xfce4-panel plugin
        await asyncio.to_thread(self.panel.recover)
        interval = self.params["interval_s"].clamp(params.get("interval_s", self.params["interval_s"].default))
        count = self.params["max_clocks"].clamp(params.get("max_clocks", self.params["max_clocks"].default))
        user = desktop_user()
        if user is None:
            raise RuntimeError("cannot tell who the desktop user is")
        sw, sh = self.overlay.size()
        if self.overlay.screen.root_depth != 24:
            # The faces are 24-bit pixmaps (as overlay.picture() needs too). Fail before the panel
            # clock is touched, rather than blank it and then show nothing.
            raise RuntimeError(f"the clock swarm needs a 24-bit screen, not {self.overlay.screen.root_depth}")
        rng = random.Random()
        d, spots = await asyncio.to_thread(plan, rng, self._free_area(sw, sh), count)
        accents = rng.sample(ACCENTS, count)
        faces = await asyncio.to_thread(lambda: [face_image(d, a) for a in accents[:2]])
        self.faces = faces + [None] * (count - 2)
        self.spots, self.accents, self.d = spots, accents, d
        self.faces_task = asyncio.create_task(self._draw_faces(d, accents))
        try:
            self.panel_hidden = await asyncio.to_thread(self.panel.hide, user)
        except Exception:                       # the clocks still run; stop() restores what was saved
            log.exception("could not blank the panel clock")
        try:
            self.pens = Pens(self.overlay, d)
            self.swarm = Swarm(count, rng)
            now_m = time.monotonic()
            self.swarm.start(now_m)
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

    async def _draw_faces(self, d: int, accents) -> None:
        for i in range(2, len(accents)):
            try:
                self.faces[i] = await asyncio.to_thread(face_image, d, accents[i])
            except Exception:                   # births must not stop: borrow one of the pair's faces
                log.exception("could not draw clock %d's face; it borrows another", i)
                self.faces[i] = self.faces[i % 2]

    def _add_clock(self, i: int) -> None:
        x, y = self.spots[i]
        self.clocks.append(Clock(self.overlay, x, y, self.d, self.faces[i], self.accents[i], self.pens))

    def _frame(self, now: float, now_m: float) -> None:
        self.frames += 1
        if self.frames % FPS == 0:              # about once a second, every clock is drawn afresh
            for clock in self.clocks:
                clock.repaint()
        for i, clock in enumerate(self.clocks):
            clock.draw(now + self.swarm.error(i, now_m))
        self.overlay.flush()
        if self.overlay.d is None:              # flush() found the X connection gone, layers and all
            raise RuntimeError("the overlay's X connection is gone")

    async def _run(self) -> None:
        next_debug = time.monotonic() + 1.0
        try:
            while True:
                now_m, now = time.monotonic(), time.time()
                n = len(self.clocks)
                born = n < self.swarm.max and now_m >= self.next_birth and self.faces[n] is not None
                if born:
                    self.swarm.spawn(now_m)
                    self._add_clock(n)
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
        for i, c in enumerate(self.clocks):
            e = self.swarm.error(i, now_m)
            clocks.append({"win": c.wid, "x": c.x, "y": c.y, "w": c.w, "h": c.h, "d": c.d,
                           "accent": "#%02x%02x%02x" % c.accent, "shown": now + e, "error": e,
                           "rate": self.swarm.rate[i], "age": now_m - self.swarm.born[i]})
        data = {"t": now, "panel_hidden": self.panel_hidden, "interval_s": self.interval,
                "max_clocks": self.swarm.max, "fps": FPS, "clocks": clocks}
        try:
            tmp = DEBUG_JSON + ".tmp"
            with open(tmp, "w") as fh:
                json.dump(data, fh)
            os.replace(tmp, DEBUG_JSON)
        except OSError:
            log.exception("cannot write %s", DEBUG_JSON)

    async def stop(self) -> None:
        for name in ("task", "faces_task"):
            task = getattr(self, name)
            setattr(self, name, None)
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
        self.faces = []
        if self.pens is not None:
            self.pens.free()
            self.pens = None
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
