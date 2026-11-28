"""Window and display effects. Owner: Effects 2 (session level)."""
from __future__ import annotations

import asyncio
import collections
import logging
import time
from typing import Optional

from ..core import Effect, Param
from ..overlay import Layer, Overlay
from ._util import active_window, geometry, sh

log = logging.getLogger("oos.display")

# One X connection for every overlay effect: if the agent dies, the X server removes them all.
OVERLAY = Overlay()

# Never move these: they are part of the desktop itself, or one of our own overlay windows.
NEVER_MOVE = ("xfdesktop", "xfce4-panel", "oos-")


class WindowDrift(Effect):
    id, name = "window.drift", "Drifting window"
    description = "The window you are using slides away and bounces off the screen edges."
    category, group, tier = "display", "window-pos", 1
    params = {"speed": Param(2, 12, 5, "px/step")}
    default_duration_ms = 20_000

    def __init__(self, screen):
        self.screen = screen                 # callable -> (width, height)
        self.task: Optional[asyncio.Task] = None
        self.origin = None                   # (wid, x, y) as xdotool windowmove arguments

    async def start(self, params):
        await self.stop()
        wid = await active_window()
        if not wid:
            raise RuntimeError("no active window")
        wm_class = await sh("xprop", "-id", wid, "WM_CLASS")
        if any(skip in wm_class for skip in NEVER_MOVE):
            raise RuntimeError("active window is part of the desktop")
        before = await geometry(wid)
        if not before:
            raise RuntimeError("cannot read window geometry")
        # xdotool reports the client area but moves the frame, so measure the offset once.
        await sh("xdotool", "windowmove", wid, str(before["X"]), str(before["Y"]))
        await asyncio.sleep(0.05)
        after = await geometry(wid) or before
        off = (after["X"] - before["X"], after["Y"] - before["Y"])
        home = (before["X"] - off[0], before["Y"] - off[1])
        await sh("xdotool", "windowmove", wid, str(home[0]), str(home[1]))
        self.origin = (wid, home[0], home[1])
        self.task = asyncio.create_task(self._run(wid, home, before, params["speed"]))

    async def _run(self, wid, home, geo, speed):
        x, y, dx, dy = float(home[0]), float(home[1]), float(speed), float(speed) * 0.6
        while True:
            width, height = self.screen()
            x, y = x + dx, y + dy
            if x < 0 or x + geo["WIDTH"] > width:
                dx, x = -dx, max(0.0, min(x, width - geo["WIDTH"]))
            if y < 0 or y + geo["HEIGHT"] > height:
                dy, y = -dy, max(0.0, min(y, height - geo["HEIGHT"]))
            await sh("xdotool", "windowmove", wid, str(int(x)), str(int(y)))
            await asyncio.sleep(0.04)

    async def stop(self):
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except (asyncio.CancelledError, Exception):
                pass
            self.task = None
        if self.origin:
            wid, x, y = self.origin
            self.origin = None
            await sh("xdotool", "windowmove", wid, str(x), str(y))


class ScreenFreeze(Effect):
    """DS-07, route (a): a still copy of the screen over the live desktop."""
    id, name = "display.freeze", "Frozen screen"
    description = "The picture stops, but your typing and clicks still land on the live desktop underneath."
    category, group, tier = "display", "screen-cover", 2
    default_duration_ms = 8_000
    max_duration_ms = 20_000

    def __init__(self, overlay: Overlay = OVERLAY):
        self.overlay = overlay
        self.layer: Optional[Layer] = None

    async def start(self, params):
        await self.stop()
        self.layer = self.overlay.freeze()

    async def stop(self):
        if self.layer:
            self.layer.destroy()
            self.layer = None


class _FakeCursor(Effect):
    """DS-01/02: hide the real pointer and draw an arrow somewhere it is not. Clicks still land
    where the hidden real pointer is."""
    category, group = "display", "cursor-look"
    HZ = 60

    def __init__(self, overlay: Overlay = OVERLAY):
        self.overlay = overlay
        self.sprite: Optional[Layer] = None
        self.hidden = False
        self.task: Optional[asyncio.Task] = None

    def target(self, now: float, x: int, y: int, params) -> tuple:
        raise NotImplementedError

    async def start(self, params):
        await self.stop()
        self.sprite = self.overlay.sprite()
        self.overlay.hide_cursor()
        self.hidden = True
        self.task = asyncio.create_task(self._run(params))

    async def _run(self, params):
        try:
            while True:
                x, y = self.overlay.pointer()
                self.sprite.move(*self.target(time.monotonic(), x, y, params))
                await asyncio.sleep(1 / self.HZ)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("%s stopped drawing", self.id)

    async def stop(self):
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except (asyncio.CancelledError, Exception):
                pass
            self.task = None
        if self.sprite:
            self.sprite.destroy()
            self.sprite = None
        if self.hidden:
            self.hidden = False
            self.overlay.show_cursor()


class CursorLag(_FakeCursor):
    id, name = "display.cursor_lag", "Lagging cursor"
    description = "The arrow you see trails behind your hand. Clicks land where the hand really is."
    tier = 2
    params = {"lag_ms": Param(200, 1500, 600, "ms")}

    def __init__(self, overlay: Overlay = OVERLAY):
        super().__init__(overlay)
        self.history: collections.deque = collections.deque()

    async def start(self, params):
        self.history.clear()
        await super().start(params)

    def target(self, now, x, y, params):
        h = self.history
        h.append((now, x, y))
        cutoff = now - params["lag_ms"] / 1000
        while len(h) > 1 and h[1][0] <= cutoff:
            h.popleft()
        return h[0][1], h[0][2]


class CursorMirror(_FakeCursor):
    id, name = "display.cursor_mirror", "Wrong-side cursor"
    description = ("The arrow you see is at the opposite point of the screen, flipped left-right and "
                   "up-down. Clicks land where the hand really is.")
    tier = 3
    default_duration_ms = 12_000
    max_duration_ms = 15_000

    async def start(self, params):
        self.width, self.height = self.overlay.size()
        await super().start(params)

    def target(self, now, x, y, params):
        return self.width - 1 - x, self.height - 1 - y
