"""Duck invasion: a flock of cartoon ducks waddles across the desktop. Owner: Micfong's seat (issue #117).

Each duck is one click-through overlay layer (agent/oos_agent/overlay.py), shaped to its outline,
so it never takes focus and never blocks a click: pointer and keys go to whatever is underneath.
The ducks are drawn once with Pillow in the cast's chibi style (web/_src/ducks.js: a round head
as big as the body, big round eyes, a small orange bill, rosy cheeks, one soft outline colour),
in a few poses: two waddle steps and sitting, each facing left and right. The poses are uploaded
to the X server once per run and shared by every duck; a frame only moves windows and, when a
duck changes pose, swaps its background and shape. A few frames a second, nothing flashes.

Nothing persists outside the overlay's X connection: stop() destroys every layer and pixmap,
and if the agent dies the X server removes them all. There is no file or setting to repair.
"""
from __future__ import annotations

import asyncio
import logging
import math
import random
import time
from typing import Dict, List, Optional, Tuple

from Xlib import X
from Xlib.ext import shape

from ..core import Effect, Param
from ..overlay import Layer, Overlay
from .display import OVERLAY

log = logging.getLogger("oos.ducks")

FPS = 8
Z = 6                       # above the clock swarm (5), below the frozen screen (10) and fake cursor (20)
SIZES = (76, 92)            # a duck's height in pixels; each duck is one of these
SPAWN_S = 2.5               # one more duck this often, up to the count
FIRST = 2                   # ducks that arrive at once
TOP = 30                    # keep clear of the top panel

# The cast's colours (web/_src/ducks.js), a yellow duck.
OL = (42, 36, 80)           # the one outline colour
BODY, WING = (255, 214, 64), (246, 186, 40)
BILL, FEET, CHEEK = (255, 171, 46), (255, 154, 46), (255, 157, 176)
PUPIL, WHITE, MOUTH = (36, 29, 63), (255, 255, 255), (168, 50, 58)

# The cast's paths, in its 120 x 120 viewBox (absolute M/C/Z only). The duck faces right.
BODY_D = ("M31 78C24 74 19 66 20 59C27 60 34 65 38 72C45 67 55 65 65 66C78 67 88 76 88 88"
          "C88 100 74 108 55 108C36 108 23 100 23 89C23 84 26 80 31 78Z")
WING_D = "M66 82C62 75 48 75 41 83C37 88 38 93 42 94C52 98 64 93 66 82Z"
BILL_D = "M63 56.5C63 52.5 68 51 73.5 51C79.5 51 84.5 52.8 84.5 57C84.5 61 79.5 63 73.5 63C68 63 63 61 63 56.5Z"
FOOT_D = "M39 111.5C39 105.5 53 105.5 53 111.5C50 114.5 42 114.5 39 111.5Z"
BOX = (8, 12, 104, 120)     # the part of the viewBox a frame shows (x0, y0, x1, y1), with room to rock
SS = 4                      # drawn this many times larger, then scaled down (anti-aliasing)


def _path(d: str) -> List[Tuple[float, float]]:
    """An SVG path of M, C and Z (absolute) as a polygon."""
    import re
    nums = [float(v) for v in re.findall(r"-?\d+(?:\.\d+)?", d)]
    pts = [(nums[0], nums[1])]
    for i in range(2, len(nums) - 5, 6):
        (x0, y0), (x1, y1, x2, y2, x3, y3) = pts[-1], nums[i:i + 6]
        for k in range(1, 13):
            t = k / 12
            u = 1 - t
            pts.append((u ** 3 * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t ** 3 * x3,
                        u ** 3 * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t ** 3 * y3))
    return pts


def draw_duck(height: int, pose: str, facing: int):
    """One duck as a Pillow RGBA image, `height` pixels tall. pose: "a" or "b" (the two waddle
    steps) or "sit"; facing: 1 right, -1 left."""
    from PIL import Image, ImageDraw
    x0, y0, x1, y1 = BOX
    k = height * SS / (y1 - y0)
    W, H = round((x1 - x0) * k), round((y1 - y0) * k)
    img = Image.new("RGBA", (W, H), OL + (0,))
    g = ImageDraw.Draw(img)
    lw = max(2, round(2.4 * k))
    sit = pose == "sit"
    drop = 6 if sit else 0                                    # sitting: the body rests on the ground

    def P(pts, dx=0.0, dy=0.0):
        return [((x + dx - x0) * k, (y + dy - y0) * k) for x, y in pts]

    def shape_(pts, fill, dx=0.0, dy=0.0):
        p = P(pts, dx, dy)
        g.polygon(p, fill=fill + (255,))
        g.line(p + [p[0], p[1]], fill=OL + (255,), width=lw, joint="curve")

    def ellipse(cx, cy, rx, ry, fill, outline=True, dy=0.0):
        box = [(cx - rx - x0) * k, (cy + dy - ry - y0) * k, (cx + rx - x0) * k, (cy + dy + ry - y0) * k]
        g.ellipse(box, fill=fill + (255,), outline=OL + (255,) if outline else None,
                  width=lw if outline else 0)

    if not sit:                                               # feet first: the body overlaps them
        foot = _path(FOOT_D)
        shape_(foot, FEET, 0, -3 if pose == "a" else 0)
        shape_(foot, FEET, 18, -3 if pose == "b" else 0)
    shape_(_path(BODY_D), BODY, 0, drop)
    shape_(_path(WING_D), WING, 0, drop)
    ellipse(68, 44, 27, 27, BODY, dy=drop)                    # the head
    for cx, cy, rx, ry in ((52.5, 55, 5.2, 3.4), (90, 54.5, 4, 3.2)):
        ellipse(cx, cy, rx, ry, CHEEK, outline=False, dy=drop)
    for cx, rx, ry in ((61, 7.4, 8.2), (83, 6.6, 8)):
        cy = 43 + drop
        if sit:                                               # happy closed eyes, like the cast's "happy"
            box = [(cx - rx - x0) * k, (cy - ry + 3 - y0) * k, (cx + rx - x0) * k, (cy + ry + 3 - y0) * k]
            g.arc(box, 200, 340, fill=OL + (255,), width=round(2.6 * k))
            continue
        ellipse(cx, cy, rx, ry, WHITE)
        ellipse(cx + 1.2, cy + 0.5, rx * 0.62, ry * 0.64, PUPIL, outline=False)
        ellipse(cx + 1.2 - rx * 0.26, cy - ry * 0.3, 1.9, 1.9, WHITE, outline=False)
    ellipse(73.5, 61 + drop, 6.5, 4, MOUTH, outline=False)
    shape_(_path(BILL_D), BILL, 0, drop)
    if pose in ("a", "b"):                                    # the waddle: rock from foot to foot
        img = img.rotate(5 if pose == "a" else -5, resample=Image.BICUBIC,
                         center=(W / 2, H * 0.95), fillcolor=OL + (0,))
    if facing < 0:
        img = img.transpose(Image.FLIP_LEFT_RIGHT)
    return img.resize((W // SS, H // SS), Image.LANCZOS)


def runs(img) -> List[Tuple[int, int, int, int]]:
    """The duck's outline as rectangles, one per run of opaque pixels in each row."""
    w, h = img.size
    alpha = img.getchannel("A").tobytes()
    rects = []
    for y in range(h):
        row, x = alpha[y * w:(y + 1) * w], 0
        while x < w:
            if row[x] > 110:
                start = x
                while x < w and row[x] > 110:
                    x += 1
                rects.append((start, y, x - start, 1))
            x += 1
    return rects


POSES = ("a", "b", "sit")
_ART: Dict[int, Dict[Tuple[str, int], tuple]] = {}


def art(height: int) -> Dict[Tuple[str, int], tuple]:
    """Every pose of a duck this tall: {(pose, facing): (RGB image, outline rects)}. Cached."""
    if height not in _ART:
        from PIL import Image
        out = {}
        for pose in POSES:
            for facing in (1, -1):
                img = draw_duck(height, pose, facing)
                rgb = Image.new("RGB", img.size, OL)          # edges blend into the outline colour
                rgb.paste(img, mask=img.getchannel("A"))
                out[(pose, facing)] = (rgb, runs(img))
        _ART[height] = out
    return _ART[height]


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


class Duck:
    """One duck: its layer, where it is, where it is going and what it is doing."""

    def __init__(self, layer: Layer, size: int, w: int, h: int, x: float, y: float, rng: random.Random):
        self.layer, self.size, self.w, self.h = layer, size, w, h
        self.x, self.y = x, y
        self.tx, self.ty = x, y
        self.speed = rng.uniform(34, 58)                      # px/s
        self.phase = rng.random()
        self.state, self.until = "walk", 0.0
        self.facing = 1
        self.pose: Optional[Tuple[str, int]] = None
        self.shown: Optional[Tuple[int, int]] = None

    @property
    def wid(self) -> int:
        return self.layer.win.id


class DuckInvasion(Effect):
    id, name = "display.ducks", "Duck invasion"
    description = "Ducks everywhere: they waddle across the screen and won't leave."
    category, tier = "display", 1
    params = {"count": Param(3, 20, 8, "ducks")}
    default_duration_ms = 20_000
    max_duration_ms = 60_000
    cooldown_ms = 30_000

    def __init__(self, overlay: Overlay = OVERLAY):
        self.overlay = overlay
        self.task: Optional[asyncio.Task] = None
        self.ducks: List[Duck] = []
        self.pix: Dict[Tuple[int, str, int], object] = {}    # (size, pose, facing) -> pixmap
        self.rects: Dict[Tuple[int, str, int], list] = {}
        self.rng = random.Random()
        self.count = self.params["count"].default
        self.screen = (1280, 720)

    async def start(self, params: Dict[str, int]) -> None:
        await self.stop()
        self.count = self.params["count"].clamp(params.get("count", self.params["count"].default))
        self.screen = self.overlay.size()
        if self.overlay.screen.root_depth != 24:
            raise RuntimeError(f"the ducks need a 24-bit screen, not {self.overlay.screen.root_depth}")
        drawn = await asyncio.to_thread(lambda: {s: art(s) for s in SIZES})
        try:
            root = self.overlay.root
            for size, poses in drawn.items():
                for (pose, facing), (img, rects) in poses.items():
                    self.pix[(size, pose, facing)] = _upload(root, img)
                    self.rects[(size, pose, facing)] = rects
            now = time.monotonic()
            for _ in range(min(FIRST, self.count)):
                self._hatch(now)
            self._frame(now)
            self.task = asyncio.create_task(self._run())
        except Exception:
            await self.stop()
            raise

    # --- the flock ---------------------------------------------------------------------------

    def _hatch(self, now: float) -> None:
        """A new duck, just off the left or right edge, walking in."""
        sw, sh = self.screen
        size = self.rng.choice(SIZES)
        img, _ = art(size)[("a", 1)]
        w, h = img.size
        left = self.rng.random() < 0.5
        x = float(-w + 2 if left else sw - 2)
        y = float(self.rng.uniform(TOP, max(TOP, sh - h - 6)))
        layer = self.overlay._window(int(x), int(y), w, h, "duck", Z,
                                     background_pixmap=self.pix[(size, "a", 1 if left else -1)])
        layer.win.shape_rectangles(shape.SO.Set, shape.SK.Bounding, X.Unsorted, 0, 0,
                                   self.rects[(size, "a", 1 if left else -1)])
        duck = Duck(layer, size, w, h, x, y, self.rng)
        duck.pose = ("a", 1 if left else -1)
        duck.shown = (int(x), int(y))
        self.ducks.append(duck)
        self.overlay._show(layer)
        self._aim(duck, first=True)

    def _aim(self, duck: Duck, first: bool = False) -> None:
        """Somewhere new to waddle to, on screen: mostly sideways, a little up or down."""
        sw, sh = self.screen
        lo, hi = 10, max(11, sw - duck.w - 10)
        if first:                                             # well into the screen from the edge it came in at
            duck.tx = self.rng.uniform(lo + sw * 0.1, sw * 0.6) if duck.x < 0 else self.rng.uniform(sw * 0.4, hi - sw * 0.1)
        else:
            duck.tx = min(hi, max(lo, duck.x + self.rng.choice((-1, 1)) * self.rng.uniform(120, 420)))
        duck.ty = min(max(TOP, sh - duck.h - 6), max(TOP, duck.y + self.rng.uniform(-110, 110)))
        duck.state = "walk"

    def _step(self, duck: Duck, now: float, dt: float) -> None:
        if duck.state != "walk":
            if now >= duck.until:
                self._aim(duck)
            return
        dx, dy = duck.tx - duck.x, duck.ty - duck.y
        dist = math.hypot(dx, dy)
        step = duck.speed * dt
        if abs(dx) > 1:
            duck.facing = 1 if dx > 0 else -1
        if dist <= step:
            duck.x, duck.y = duck.tx, duck.ty
            if self.rng.random() < 0.35:                      # some ducks sit down for a while
                duck.state, duck.until = "sit", now + self.rng.uniform(3, 6)
            else:
                duck.state, duck.until = "stand", now + self.rng.uniform(0.5, 1.5)
            return
        duck.x += dx / dist * step
        duck.y += dy / dist * step

    def _place(self, duck: Duck, now: float) -> None:
        if duck.state == "walk":
            t = now * 2.4 + duck.phase                        # 2.4 steps a second
            pose = ("a" if int(t) % 2 == 0 else "b", duck.facing)
            bob = -round(3 * abs(math.sin(math.pi * t)))       # a gentle hop on every step
        elif duck.state == "sit":
            pose, bob = ("sit", duck.facing), 0
        else:
            pose, bob = ("a", duck.facing), 0
        win = duck.layer.win
        if pose != duck.pose:
            key = (duck.size,) + pose
            win.change_attributes(background_pixmap=self.pix[key])
            win.shape_rectangles(shape.SO.Set, shape.SK.Bounding, X.Unsorted, 0, 0, self.rects[key])
            win.clear_area(0, 0, 0, 0)
            duck.pose = pose
        at = (int(duck.x), int(duck.y) + bob)
        if at != duck.shown:
            win.configure(x=at[0], y=at[1])                   # no restacking: the overlay's keeper does that
            duck.shown = at

    def _frame(self, now: float, dt: float = 0.0) -> None:
        for duck in self.ducks:
            self._step(duck, now, dt)
            self._place(duck, now)
        self.overlay.flush()
        if self.overlay.d is None:                            # flush() found the connection gone, layers and all
            raise ConnectionError("the overlay's X connection is gone")

    async def _run(self) -> None:
        last = time.monotonic()
        next_birth = last + SPAWN_S
        try:
            while True:
                now = time.monotonic()
                if len(self.ducks) < self.count and now >= next_birth:
                    self._hatch(now)
                    next_birth += SPAWN_S
                self._frame(now, min(0.5, now - last))
                last = now
                await asyncio.sleep(max(0.02, 1 / FPS - (time.monotonic() - now)))
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("the ducks stopped; removing them")
            self._clear()

    def _clear(self) -> None:
        """Every duck and every pixmap gone. Safe to call twice, and after the X connection is gone."""
        ducks, self.ducks = self.ducks, []
        for duck in ducks:
            duck.layer.destroy()
        pix, self.pix = self.pix, {}
        self.rects = {}
        for p in pix.values():
            try:
                p.free()
            except Exception:
                pass
        self.overlay.flush()

    async def stop(self) -> None:
        task, self.task = self.task, None
        if task:
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass
        self._clear()
