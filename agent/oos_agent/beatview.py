"""The resync beat, shown and sounded in the desktop. Owner: Micfong's seat (assigned overnight, issue #69).

challenge.py decides when the beats are and judges every tap; this module only shows that beat and
sounds it. Both read the agent's one monotonic clock, so the ring pulses exactly when a tap counts.

What the volunteer gets, in the middle of the screen:
  * a card: RESYNC, "tap SPACE on the beat", and the troll at stake;
  * a soft 3-2-1 count-in at the tempo, so beat 1 lands right after "1" (presses during it are
    ignored, see challenge.py);
  * a ring whose orange arc closes on each count and beat; on a beat (not a count) the ring
    pulses: it grows a little, turns yellow and settles back (scale and colour only, nothing
    flashes); a tick or a cross in it for each press, and a row of dots that fill with a tick
    (hit) or a cross (missed) as beats are judged;
  * RESYNCED (score, how far off) or OUT OF SYNC: penalty! for about 2 s, then nothing;
  * a tick on every count and beat where the desktop has sound (the VM, not the browser desktop).

It is never in the way. The card is an overlay layer (overlay.py), so it never takes the focus and
every click passes through it. It cannot delay a key either: everything is drawn and sent to the X
server before beat 1, and during the beats the only X traffic is pointing a window at another
picture the server already holds (a few bytes). The tap callbacks only note what happened.

It goes the moment the challenge is cancelled: STOP ALL, the panic chord, the dead-man and a
shutdown all end in ChallengeRunner.cancel(). Nothing outlives the agent: the X server removes the
layers with the agent's connection, and the kernel stops the tick player (started to die with it).
"""
from __future__ import annotations

import array
import asyncio
import glob
import json
import logging
import math
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import wave
from typing import Dict, List, Optional, Tuple

from Xlib import X
from Xlib.ext import shape

from . import challenge
from .effects.display import OVERLAY
from .session import desktop_user, kill_group, run_as, spawn

log = logging.getLogger("oos.beat")

Z = 40                  # above every other overlay layer (the fake rm -rf's screens are 30)
BANNER_S = 2.2          # how long RESYNCED / OUT OF SYNC stays up
COUNT_IN = 3            # 3, 2, 1, one interval apart, ending one interval before beat 1
STEPS = 20              # pictures of the ring per beat interval (33 a second at 100 bpm)
SETTLE = 0.35           # the pulse settles back over this fraction of the interval
FEEDBACK_S = 0.4        # how long a press's tick or cross stays in the ring
EARLY_S = 0.002         # draw a picture this much before its time rather than one frame late
BASE = (1280, 720)      # the design size: the layout scales to the screen
CHUNK = 200_000         # bytes per PutImage, under the X request size limit

# The phone and board pages' palette.
NIGHT = (23, 23, 15)
EDGE = (75, 64, 72)
TRACK = (66, 60, 52)
ARC = (255, 154, 46)
PULSE = (255, 210, 63)
CREAM = (255, 246, 228)
MUTED = (201, 208, 212)
DIM = (128, 120, 110)
GOOD = (95, 211, 141)
BAD = (255, 107, 94)
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
REGULAR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

# Sound. The tick is one short sound file with every count and beat in it, so the gaps between
# ticks are exact to the sample; only its start depends on when the player starts.
SOUND = os.environ.get("OOS_BEAT_SOUND", "1") != "0"
RATE = 48_000
# From starting paplay to its first sample reaching the sink. With 25 ms, ticks recorded off the
# sink's monitor (PipeWire 1.4, a null sink) landed 2-11 ms from the beat; a tap is allowed 120 ms.
LAUNCH_S = 0.025
# Play the ticks this much early, for a sound path after the sink that the agent cannot see.
# OOS_BEAT_AUDIO_LEAD_MS (0-300) sets it. Unset, it depends on the sink: STREAM_LEAD_S on a null
# sink, 0 on a real device. Nobody hears a null sink where it is; the only way its sound reaches
# anyone is a stream after it. In the Docker VM (the stage on a Mac), that stream goes to the
# desktop page and is 118-127 ms behind (spike-stream, Firefox, 80 ms buffer). 100 ms early puts
# the tick about where the VNC picture of the pulse is. Without that lead, a volunteer tapping to
# the tick lands at the edge of the 120 ms window.
STREAM_LEAD_S = 0.100


def _lead_from_env() -> Optional[float]:
    raw = os.environ.get("OOS_BEAT_AUDIO_LEAD_MS", "").strip()
    try:
        return max(0, min(300, int(raw))) / 1000 if raw else None
    except ValueError:
        return None


AUDIO_LEAD_S = _lead_from_env()     # None: chosen by the sink, as above
OUR_SINKS = ("oos_", "troll_")     # an audio troll's delay sink is never the tick's target
WAV_PREFIX = "oos-beat-"


# --- layout ------------------------------------------------------------------------------------

def _even(v: float) -> int:
    return int(v) // 2 * 2


class Layout:
    """Where everything goes, in pixels, for one screen size and number of beats."""

    def __init__(self, sw: int, sh: int, beats: int):
        s = self.s = min(sw / BASE[0], sh / BASE[1])
        self.beats = beats
        self.w, self.h = _even(800 * s), _even(620 * s)
        self.x, self.y = (sw - self.w) // 2, (sh - self.h) // 2
        self.corner = max(4, round(28 * s))
        self.ring = _even(300 * s)                      # the ring's window, square
        self.ring_x, self.ring_y = (self.w - self.ring) // 2, round(196 * s)
        self.radius, self.stroke = 104 * s, 16 * s      # centre line of the ring at rest, and its width
        self.centre = _even((self.radius - self.stroke / 2) * 1.38)    # square inside the ring
        gap = 18 * s
        self.dot = max(10, int(min(52 * s, (self.w - 80 * s - gap * (beats - 1)) / beats)))
        row = beats * self.dot + (beats - 1) * gap
        self.dots_x = [round((self.w - row) / 2 + i * (self.dot + gap)) for i in range(beats)]
        self.dots_y = round(516 * s)

    def key(self) -> tuple:
        return (self.ring, round(self.radius, 2), round(self.stroke, 2), self.centre, self.dot)


# --- pictures (Pillow, off the event loop) -------------------------------------------------------

def _font(path: str, size: int):
    from PIL import ImageFont
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        try:
            return ImageFont.load_default(size)
        except TypeError:                               # Pillow before 10.1
            return ImageFont.load_default()


def _mix(a, b, f: float):
    return tuple(round(x + (y - x) * f) for x, y in zip(a, b))


def settle(p: float) -> float:
    """How far into its pulse the ring is, p intervals after a beat: 1 on the beat, 0 once settled."""
    return (1 - p / SETTLE) ** 2 if 0 <= p < SETTLE else 0.0


SETTLE_STEPS = math.ceil(SETTLE * STEPS)                # ring pictures with some pulse in them


def _ring(L: Layout, pulse: float, arc: float):
    """The ring, drawn twice the size and scaled down so its edges are smooth."""
    from PIL import Image, ImageDraw
    ss = 2
    size = L.ring * ss
    img = Image.new("RGB", (size, size), NIGHT)
    d = ImageDraw.Draw(img)
    c = size / 2
    r = L.radius * ss * (1 + 0.12 * pulse)
    w = L.stroke * ss * (1 + 0.5 * pulse)
    box = (c - r - w / 2, c - r - w / 2, c + r + w / 2, c + r + w / 2)
    d.ellipse(box, outline=_mix(TRACK, PULSE, pulse), width=round(w))
    if arc >= 0.05:
        start, end = -90.0, -90.0 + 360.0 * arc
        d.arc(box, start, end, fill=ARC, width=round(w))
        for a in (math.radians(start), math.radians(end)):        # round ends
            px, py = c + r * math.cos(a), c + r * math.sin(a)
            d.ellipse((px - w / 2, py - w / 2, px + w / 2, py + w / 2), fill=ARC)
    return img.resize((L.ring, L.ring), Image.LANCZOS)


def _mark(size: int, kind: str, colour, bg, ground=None, width: float = 0.11):
    """A tick or a cross (or nothing), optionally on a filled disc."""
    from PIL import Image, ImageDraw
    ss = 4
    n = size * ss
    img = Image.new("RGB", (n, n), bg)
    d = ImageDraw.Draw(img)
    ink = colour
    if ground is not None:
        d.ellipse((ss, ss, n - ss, n - ss), fill=ground)
    lw = max(2, round(n * width))
    if kind == "hit":
        pts = [(0.27 * n, 0.53 * n), (0.43 * n, 0.69 * n), (0.74 * n, 0.33 * n)]
        d.line(pts, fill=ink, width=lw, joint="curve")
        for p in (pts[0], pts[-1]):
            d.ellipse((p[0] - lw / 2, p[1] - lw / 2, p[0] + lw / 2, p[1] + lw / 2), fill=ink)
    elif kind == "miss":
        for a, b in (((0.32, 0.32), (0.68, 0.68)), ((0.68, 0.32), (0.32, 0.68))):
            p, q = (a[0] * n, a[1] * n), (b[0] * n, b[1] * n)
            d.line([p, q], fill=ink, width=lw)
            for e in (p, q):
                d.ellipse((e[0] - lw / 2, e[1] - lw / 2, e[0] + lw / 2, e[1] + lw / 2), fill=ink)
    return img.resize((size, size), Image.LANCZOS)


def _digit(size: int, text: str):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (size, size), NIGHT)
    ImageDraw.Draw(img).text((size / 2, size / 2), text, font=_font(BOLD, round(size * 0.74)),
                             fill=CREAM, anchor="mm")
    return img


def _dot(size: int, kind: str):
    from PIL import Image, ImageDraw
    if kind == "hit":
        return _mark(size, "hit", NIGHT, NIGHT, ground=GOOD, width=0.13)
    if kind == "miss":
        return _mark(size, "miss", NIGHT, NIGHT, ground=BAD, width=0.13)
    ss = 4
    n = size * ss
    img = Image.new("RGB", (n, n), NIGHT)
    lw = max(ss * 2, round(n * (0.1 if kind == "next" else 0.07)))
    ImageDraw.Draw(img).ellipse((ss + lw / 2, ss + lw / 2, n - ss - lw / 2, n - ss - lw / 2),
                                outline=CREAM if kind == "next" else DIM, width=lw)
    return img.resize((size, size), Image.LANCZOS)


def _raw(img) -> Tuple[int, int, bytes]:
    """A Pillow image as the X server takes it: 32 bits a pixel, BGRX."""
    return img.size[0], img.size[1], img.convert("RGB").tobytes("raw", "BGRX")


class Pictures:
    """Every picture that does not depend on the troll's name, for one layout."""

    def __init__(self, L: Layout):
        self.ring: Dict[object, Tuple[int, int, bytes]] = {"rest": _raw(_ring(L, 0.0, 0.0))}
        for k in range(STEPS):
            arc = (k + 0.5) / STEPS
            self.ring[("a", k)] = _raw(_ring(L, settle(k / STEPS), arc))       # between beats
            if k < SETTLE_STEPS:
                self.ring[("b", k)] = _raw(_ring(L, 0.0, arc))                  # before the first
                self.ring[("c", k)] = _raw(_ring(L, settle(k / STEPS), 0.0))    # after the last
        self.centre = {"": _raw(_mark(L.centre, "", NIGHT, NIGHT)),
                       "hit": _raw(_mark(L.centre, "hit", GOOD, NIGHT)),
                       "miss": _raw(_mark(L.centre, "miss", BAD, NIGHT))}
        for n in range(1, COUNT_IN + 1):
            self.centre[str(n)] = _raw(_digit(L.centre, str(n)))
        self.dots = {k: _raw(_dot(L.dot, k)) for k in ("wait", "next", "hit", "miss")}


_pictures: Dict[tuple, Pictures] = {}
_pictures_lock = threading.Lock()


def pictures(L: Layout) -> Pictures:
    """Drawn once per layout and kept. Blocking: call it in a thread."""
    with _pictures_lock:
        if L.key() not in _pictures:
            _pictures[L.key()] = Pictures(L)
        return _pictures[L.key()]


def _fit(draw, text: str, font, width: int) -> str:
    if draw.textlength(text, font=font) <= width:
        return text
    while text and draw.textlength(text + "…", font=font) > width:
        text = text[:-1]
    return text.rstrip() + "…"


def _panel(L: Layout):
    """An empty card: rounded, with a thin edge."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (L.w, L.h), NIGHT)
    d = ImageDraw.Draw(img)
    bw = max(2, round(3 * L.s))
    d.rounded_rectangle((bw // 2, bw // 2, L.w - 1 - bw // 2, L.h - 1 - bw // 2), radius=L.corner,
                        outline=EDGE, width=bw)
    return img, d


def card_picture(L: Layout, target: str, beats: int, need: int):
    img, d = _panel(L)
    s, mid, room = L.s, L.w / 2, L.w - round(80 * L.s)
    d.text((mid, round(22 * s)), "RESYNC", font=_font(BOLD, round(68 * s)), fill=PULSE, anchor="mt")
    d.text((mid, round(108 * s)), "tap SPACE on the beat", font=_font(BOLD, round(34 * s)), fill=CREAM, anchor="mt")
    f = _font(REGULAR, round(26 * s))
    d.text((mid, round(154 * s)), _fit(d, f"to remove: {target}", f, room), font=f, fill=MUTED, anchor="mt")
    d.text((mid, round(582 * s)), f"{need} of {beats} on the beat wins", font=_font(REGULAR, round(22 * s)),
           fill=DIM, anchor="mt")
    return img


def banner_picture(L: Layout, res: dict, target: str):
    img, d = _panel(L)
    s, mid, room = L.s, L.w / 2, L.w - round(80 * L.s)
    beats, score, off = res.get("beats", 0), res.get("score", 0), res.get("mean_abs_ms")
    misses = res.get("misses") or 0
    extra = f" · {misses} extra tap{'s' if misses != 1 else ''}" if misses else ""
    detail = f"{score}/{beats}" + (f" · {off} ms off" if off is not None else "")
    small = _font(REGULAR, round(30 * s))
    if res.get("passed"):
        d.text((mid, round(150 * s)), "RESYNCED", font=_font(BOLD, round(96 * s)), fill=GOOD, anchor="mt")
        d.text((mid, round(300 * s)), detail, font=_font(BOLD, round(44 * s)), fill=CREAM, anchor="mt")
        d.text((mid, round(380 * s)), _fit(d, f"{target} is gone{extra}", small, room), font=small,
               fill=MUTED, anchor="mt")
    else:
        d.text((mid, round(120 * s)), "OUT OF SYNC", font=_font(BOLD, round(88 * s)), fill=BAD, anchor="mt")
        d.text((mid, round(250 * s)), "penalty!", font=_font(BOLD, round(64 * s)), fill=ARC, anchor="mt")
        d.text((mid, round(370 * s)), f"{detail} · needed {res.get('need', 0)}{extra}", font=small,
               fill=MUTED, anchor="mt")
    return img


# --- sound -------------------------------------------------------------------------------------

def _tick(freq: float, amp: float, decay_s: float, ms: int = 200) -> array.array:
    """A blip: a 2 ms attack (a sharp onset to tap against), then it dies away over decay_s, long
    enough to be heard over a hall (loudness builds over the first 100 ms or so), with a short
    fade at the end so the cut makes no click."""
    n = RATE * ms // 1000
    fade = RATE // 50
    out = array.array("h", bytes(2 * n))
    for i in range(n):
        t = i / RATE
        env = min(1.0, i / (0.002 * RATE), (n - i) / fade) * math.exp(-t / decay_s)
        out[i] = int(32767 * amp * env * (math.sin(2 * math.pi * freq * t)
                                          + 0.25 * math.sin(2 * math.pi * 2 * freq * t)) / 1.25)
    return out


# The beat: higher and louder. A count: lower, quieter and shorter, so it does not ask for a tap.
TICK_COUNT, TICK_BEAT = _tick(880, 0.45, 0.018), _tick(1320, 0.85, 0.035)


def write_ticks(offsets: List[float], beat: List[bool]) -> str:
    """A mono wav with a tick at each offset (seconds from its start). Returns its path, readable
    by the desktop user (the player runs as them)."""
    n = max(0, round(offsets[-1] * RATE)) + max(len(TICK_BEAT), len(TICK_COUNT))
    pcm = array.array("h", bytes(2 * n))
    for off, is_beat in zip(offsets, beat):
        tick = TICK_BEAT if is_beat else TICK_COUNT
        i = max(0, round(off * RATE))
        seg = tick[:max(0, n - i)]
        pcm[i:i + len(seg)] = seg
    if sys.byteorder == "big":
        pcm.byteswap()
    fd, path = tempfile.mkstemp(prefix=WAV_PREFIX, suffix=".wav")
    os.fchmod(fd, 0o644)
    with os.fdopen(fd, "wb") as fh:
        with wave.open(fh, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(pcm.tobytes())
    return path


def _is_device(sink: dict) -> bool:
    props = sink.get("properties") or {}
    return ("device.api" in props or props.get("factory.name") == "support.null-audio-sink")


def _is_null(sink: dict) -> bool:
    props = sink.get("properties") or {}
    return props.get("factory.name") == "support.null-audio-sink" and "device.api" not in props


def pick_sink(user) -> Tuple[str, bool]:
    """The sink to tick on, and whether it is a null sink (see STREAM_LEAD_S). The sink is the
    default output, unless that is one of ours (an audio troll's delay); then it is the first real
    device. "" leaves the choice to the sound server. Blocking."""
    try:
        default = run_as(user, ["pactl", "get-default-sink"], timeout=2).stdout.strip()
        listed = json.loads(run_as(user, ["pactl", "--format=json", "list", "sinks"], timeout=2).stdout or "[]")
    except (OSError, subprocess.SubprocessError, ValueError):
        return "", False
    sinks = {str(s.get("name", "")): s for s in listed if isinstance(s, dict)}
    real = [name for name, s in sinks.items() if _is_device(s) and not name.startswith(OUR_SINKS)]
    if default in real:
        name = default
    elif real:
        name = real[0]
    else:
        name = "" if default.startswith(OUR_SINKS) else default
    return name, _is_null(sinks.get(name, {}))


def real_sink(user) -> str:
    return pick_sink(user)[0]


def lead_for(null_sink: bool) -> float:
    """How early the ticks are played, past the player's own start-up (LAUNCH_S)."""
    if AUDIO_LEAD_S is not None:
        return AUDIO_LEAD_S
    return STREAM_LEAD_S if null_sink else 0.0


def sound_server(user) -> bool:
    """The desktop user has a Pulse-compatible sound server (PipeWire's, in the VM)."""
    return user is not None and os.path.exists(f"/run/user/{user.pw_uid}/pulse/native")


class Ticker:
    """Plays the count-in and beat ticks for one challenge: one paplay, pinned to the real sink so an
    audio troll's delay (PipeWire smart filter or loopback) cannot hold the tick back."""

    def __init__(self):
        self.proc: Optional[subprocess.Popen] = None
        self.path = ""
        self.stopped = False

    async def play(self, ticks: List[Tuple[float, bool]]) -> None:
        """ticks: (monotonic time, is it a beat rather than a count)."""
        player = shutil.which("paplay")
        user = desktop_user()
        if not SOUND or not player or not sound_server(user):
            return                                          # no sound here (the browser desktop): no tick
        sink, null_sink = await asyncio.to_thread(pick_sink, user)
        early = lead_for(null_sink)
        lead = LAUNCH_S + early
        now = time.monotonic()
        ticks = [t for t in ticks if t[0] - lead > now + 0.03]     # those a player started now can make
        if not ticks or self.stopped:
            return
        path = await asyncio.to_thread(write_ticks, [t - ticks[0][0] for t, _ in ticks], [b for _, b in ticks])
        if self.stopped:                                    # cancelled while it was being written
            _reap(None, path, True)
            return
        self.path = path                                    # stop() removes it from here on
        await asyncio.sleep(max(0.0, ticks[0][0] - lead - time.monotonic()))
        if self.stopped:
            return
        argv = [player, "--client-name=oos-beat", "--stream-name=resync beat", "--latency-msec=30",
                # Stay on that sink: WirePlumber would otherwise move the stream into an audio
                # troll's delay at its next rescan.
                "--property=node.dont-reconnect=true", "--property=node.dont-move=true"]
        if sink:
            argv.append(f"--device={sink}")
        self.proc = spawn(user, argv + [self.path])    # on the loop thread: it dies with the agent
        log.info("resync tick: %d ticks on %s, %d ms early", len(ticks), sink or "the default sink",
                 round(early * 1000))

    def stop(self, kill: bool = True) -> None:
        """Silence it now (kill), or let it play out; either way it is reaped, and its file removed,
        off the event loop."""
        self.stopped = True
        proc, self.proc = self.proc, None
        path, self.path = self.path, ""
        if proc is not None and kill and proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)             # now, not when the executor gets to it
            except OSError:
                pass
        if proc is None and not path:
            return
        try:
            asyncio.get_running_loop().run_in_executor(None, _reap, proc, path, kill)
        except RuntimeError:                                    # no loop (shutting down): best effort
            _reap(None, path, kill)


def _reap(proc: Optional[subprocess.Popen], path: str, kill: bool) -> None:
    if proc is not None:
        if kill:
            kill_group(proc)
        else:
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                kill_group(proc)
    if path:
        try:
            os.unlink(path)
        except OSError:
            pass


def _sweep() -> None:
    """A previous agent that was killed can leave its tick file behind (never its player: that dies
    with it)."""
    for path in glob.glob(os.path.join(tempfile.gettempdir(), WAV_PREFIX + "*.wav")):
        try:
            if os.stat(path).st_uid == os.getuid():
                os.unlink(path)
        except OSError:
            pass


# --- the view ----------------------------------------------------------------------------------

class BeatView:
    """One challenge on screen, from its count-in to its result."""

    def __init__(self, ch: challenge.Challenge):
        self.ch = ch
        self.task: Optional[asyncio.Task] = None
        self.closed = False
        self.result: Optional[dict] = None
        self.feedback: Optional[Tuple[float, bool]] = None      # (when, hit) of the last press judged
        self.wake = asyncio.Event()
        self.card = self.banner = None
        self.display = None
        self.pixmaps: list = []
        self.shown: Dict[object, object] = {}
        self.ticker = Ticker()
        b0, iv, now = ch.beat_times[0], ch.interval, time.monotonic()
        self.counts = [(b0 - n * iv, str(n)) for n in range(COUNT_IN, 0, -1) if b0 - n * iv >= now + 0.1]
        self.events = [t for t, _ in self.counts] + list(ch.beat_times)
        ch.on_tap(self._tap)
        ch.on_done(self._done)
        ch.on_cancel(self.close)

    # -- the challenge's callbacks: note it and wake the drawing; never draw here (a key is waiting)
    def _tap(self, index: int, offset_ms: float, hit: bool) -> None:
        self.feedback = (time.monotonic(), hit)
        self.wake.set()

    def _done(self, res: dict) -> None:
        self.result = res
        self.wake.set()

    # -- lifetime -----------------------------------------------------------------------------
    async def run(self) -> None:
        sound = asyncio.get_running_loop().create_task(self._sound())
        failed = False
        try:
            await self._show()
        except asyncio.CancelledError:
            pass
        except Exception:
            log.exception("the resync beat view failed (the challenge itself goes on)")
            failed = True
        try:
            if failed and not self.closed:
                # Nothing on screen, but the tick may still be playing. Stay open until the
                # challenge is over, so that a cancel (STOP ALL, panic, the dead-man) still reaches
                # close() and silences it.
                self._clear()
                await asyncio.gather(sound, return_exceptions=True)
                if self.ticker.proc is not None:
                    await asyncio.sleep(max(0.0, self.ch.ends_at - time.monotonic()))
        except asyncio.CancelledError:
            pass
        finally:
            self.close()

    async def _sound(self) -> None:
        try:
            await self.ticker.play([(t, False) for t, _ in self.counts] + [(t, True) for t in self.ch.beat_times])
        except Exception:
            log.exception("resync tick failed (the challenge itself goes on)")

    def close(self) -> None:
        """Take everything down now: the challenge is over or cancelled. Safe to call twice."""
        global _current
        if self.closed:
            return
        self.closed = True
        self.wake.set()
        try:
            if self.task is not None and self.task is not asyncio.current_task():
                self.task.cancel()
        except RuntimeError:
            pass
        self._clear()
        self.ticker.stop()
        if _current is self:
            _current = None

    def _clear(self) -> None:
        for layer in (self.card, self.banner):
            if layer is not None:
                layer.destroy()                 # its child windows go with it
        self.card = self.banner = None
        if self.display is not None and OVERLAY.d is self.display:
            for pix in self.pixmaps:
                try:
                    pix.free()
                except Exception:
                    pass
            OVERLAY.flush()
        self.pixmaps.clear()

    # -- X ------------------------------------------------------------------------------------
    async def _upload(self, w: int, h: int, data: bytes):
        """A picture into a pixmap on the X server, a slice at a time, letting keys in between."""
        pix = OVERLAY.root.create_pixmap(w, h, 24)
        self.pixmaps.append(pix)
        gc = pix.create_gc()
        rows = max(1, CHUNK // (w * 4))
        for top in range(0, h, rows):
            n = min(rows, h - top)
            pix.put_image(gc, 0, top, w, n, X.ZPixmap, 24, 0, data[top * w * 4:(top + n) * w * 4])
            OVERLAY.flush()
            await asyncio.sleep(0)
        gc.free()
        return pix

    def _child(self, parent, x: int, y: int, w: int, h: int, pix):
        win = parent.create_window(x, y, w, h, 0, OVERLAY.screen.root_depth, X.InputOutput,
                                   X.CopyFromParent, background_pixmap=pix)
        win.shape_rectangles(shape.SO.Set, shape.SK.Input, X.Unsorted, 0, 0, [])    # click-through
        win.map()
        return win

    def _layer(self, img, L: Layout, name: str):
        """A rounded, named, click-through layer in the card's place."""
        layer = OVERLAY.picture(img, L.x, L.y, z=Z)
        layer.win.set_wm_name(name)
        layer.win.set_wm_class(name, "oos-overlay")
        mask = OVERLAY.root.create_pixmap(L.w, L.h, 1)
        gc = mask.create_gc(foreground=0)
        mask.fill_rectangle(gc, 0, 0, L.w, L.h)
        gc.change(foreground=1)
        r = L.corner
        mask.fill_rectangle(gc, r, 0, L.w - 2 * r, L.h)
        mask.fill_rectangle(gc, 0, r, L.w, L.h - 2 * r)
        for x, y in ((0, 0), (L.w - 2 * r, 0), (0, L.h - 2 * r), (L.w - 2 * r, L.h - 2 * r)):
            mask.fill_arc(gc, x, y, 2 * r, 2 * r, 0, 360 * 64)
        gc.free()
        layer.win.shape_mask(shape.SO.Set, shape.SK.Bounding, 0, 0, mask)
        mask.free()
        OVERLAY.flush()
        return layer

    def _set(self, slot, win, pix, key) -> None:
        if self.shown.get(slot) != key:
            win.change_attributes(background_pixmap=pix)
            win.clear_area()
            self.shown[slot] = key

    # -- drawing ------------------------------------------------------------------------------
    async def _show(self) -> None:
        ch = self.ch
        sw, sh = OVERLAY.size()                         # connects to X if need be
        if OVERLAY.screen.root_depth != 24:
            raise RuntimeError(f"needs a 24-bit screen, not {OVERLAY.screen.root_depth}")
        self.display = OVERLAY.d
        L = Layout(sw, sh, ch.beats)
        pics = await asyncio.to_thread(pictures, L)
        card = await asyncio.to_thread(card_picture, L, ch.target, ch.beats, ch.need)
        if self.closed:
            return
        dots = {k: await self._upload(*v) for k, v in pics.dots.items()}
        centre = {k: await self._upload(*v) for k, v in pics.centre.items()}
        ring = {k: await self._upload(*v) for k, v in pics.ring.items()}
        if self.closed:
            return
        self.card = self._layer(card, L, "oos-beat")
        ring_win = self._child(self.card.win, L.ring_x, L.ring_y, L.ring, L.ring, ring["rest"])
        off = (L.ring - L.centre) // 2
        centre_win = self._child(ring_win, off, off, L.centre, L.centre, centre[""])
        dot_wins = [self._child(self.card.win, x, L.dots_y, L.dot, L.dot, dots["wait"]) for x in L.dots_x]
        self.shown = {"ring": "rest", "centre": "", **{i: "wait" for i in range(len(dot_wins))}}
        OVERLAY.flush()

        dt = ch.interval / STEPS
        first, hard_end = self.events[0], ch.ends_at + 1.5
        while not self.closed and self.result is None:
            now = time.monotonic()
            if now > hard_end:
                return                                  # no result ever came: just go
            rk = self.ring_key(now + EARLY_S)
            self._set("ring", ring_win, ring[rk], rk)
            ck = self.centre_key(now + EARLY_S)
            self._set("centre", centre_win, centre[ck], ck)
            for i, dk in enumerate(self.dot_keys(now)):
                self._set(i, dot_wins[i], dots[dk], dk)
            OVERLAY.flush()
            nxt = first + (math.floor((now + EARLY_S - first) / dt) + 1) * dt
            self.wake.clear()
            try:
                await asyncio.wait_for(self.wake.wait(), max(0.001, nxt - EARLY_S - time.monotonic()))
            except asyncio.TimeoutError:
                pass
        if self.closed or self.result is None:
            return
        img = await asyncio.to_thread(banner_picture, L, self.result, ch.target)
        if self.closed:
            return
        self.banner = self._layer(img, L, "oos-beat-result")
        if self.card is not None:
            self.card.destroy()                         # under the banner already: nothing flickers
            self.card = None
        await asyncio.sleep(BANNER_S)

    def ring_key(self, t: float):
        """Which ring picture belongs at time t. The counts and beats are one interval apart. The arc
        closes on every count and beat, but only beats pulse: a pulse says "tap now", and a press
        during the count-in does not count."""
        iv, first, last = self.ch.interval, self.events[0], self.events[-1]
        if t < first - iv or t >= last + SETTLE * iv:
            return "rest"
        if t < first:                                   # the arc closing on the first count
            k = min(STEPS - 1, int((1 - (first - t) / iv) * STEPS))
            return ("b", k) if k < SETTLE_STEPS else ("a", k)
        if t < last:
            p = (t - first) / iv
            k = min(STEPS - 1, int((p - math.floor(p)) * STEPS))
            if t < self.ch.beat_times[0] and k < SETTLE_STEPS:
                return ("b", k)                         # just after a count: the arc, no pulse
            return ("a", k)
        k = int((t - last) / iv * STEPS)                # the last beat's pulse settling
        return ("c", k) if k < SETTLE_STEPS else "rest"

    def centre_key(self, t: float) -> str:
        if self.feedback and t - self.feedback[0] < FEEDBACK_S:
            return "hit" if self.feedback[1] else "miss"
        label = ""
        for when, text in self.counts:
            if when <= t:
                label = text
        return label if t < self.ch.beat_times[0] else ""

    def dot_keys(self, t: float) -> List[str]:
        ch, keys, upcoming = self.ch, [], True
        tol = ch.tolerance_ms / 1000
        for i, b in enumerate(ch.beat_times):
            if ch.offsets[i] is not None:
                keys.append("hit")
            elif t > b + tol:
                keys.append("miss")                     # nobody tapped it in time: no callback says so
            elif upcoming:
                keys.append("next")
                upcoming = False
            else:
                keys.append("wait")
        return keys


_current: Optional[BeatView] = None


def _on_start(ch: challenge.Challenge) -> None:
    """challenge.ON_START. It runs inside ChallengeRunner.start(), before the ack the server times beat 0
    from, so it only schedules the view and returns."""
    global _current
    if _current is not None:
        _current.close()                                # a result banner can still be up
    view = _current = BeatView(ch)
    view.task = asyncio.get_running_loop().create_task(view.run())


def _warm() -> None:
    """Draw the pictures for the usual screen now, so the first challenge of a demo is not the slow one."""
    try:
        pictures(Layout(*BASE, 8))
    except Exception:
        log.exception("could not draw the resync pictures ahead")


challenge.ON_START.append(_on_start)
try:
    _sweep()
except Exception:
    log.exception("could not sweep old tick files")
threading.Thread(target=_warm, name="oos-beat-pictures", daemon=True).start()
