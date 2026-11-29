"""Window and display effects. Owner: Effects 2 (session level)."""
from __future__ import annotations

import asyncio
import collections
import logging
import math
import random
import time
from typing import Optional

from ..core import Effect, Param
from ..overlay import Layer, Overlay
from ._util import active_window, geometry, sh
from .color import COMPOSITOR, SHADED_COPY, swapped

log = logging.getLogger("oos.display")

# One X connection for every overlay effect: if the agent dies, the X server removes them all.
OVERLAY = Overlay()

# Never move these: they are part of the desktop itself, or one of our own overlay windows.
NEVER_MOVE = ("xfdesktop", "xfce4-panel", "oos-")
# GNOME has no such windows (the top bar and the background are the shell's own drawing), except
# the desktop-icons extension's, if someone switches it on.
NEVER_MOVE += ("gnome-shell", "com.rastersoft.ding", "desktop-icons")


class WindowDrift(Effect):
    id, name = "window.drift", "Drifting windows"
    description = "Every window slides away on its own path and bounces off the screen edges."
    category, group, tier = "display", "window-pos", 1
    params = {"speed": Param(2, 12, 5, "px/step")}
    default_duration_ms = 20_000

    def __init__(self, screen):
        self.screen = screen                 # callable -> (width, height)
        self.task: Optional[asyncio.Task] = None
        self.homes: list = []                # [(wid, x, y)] as xdotool windowmove arguments

    @staticmethod
    async def _identity(wid: str) -> str:
        """A window id plus its class and pid: X reuses ids, so the id alone can name a new window."""
        return await sh("xprop", "-id", wid, "WM_CLASS", "_NET_WM_PID")

    async def _windows(self) -> list:
        """[(wid, identity)] for the volunteer's windows: managed, and not part of the desktop."""
        out = []
        for line in (await sh("wmctrl", "-l")).splitlines():
            wid = line.split(" ", 1)[0]
            if not wid.startswith("0x"):
                continue
            wid = str(int(wid, 16))
            ident = await self._identity(wid)
            if "WM_CLASS(" in ident and not any(skip in ident for skip in NEVER_MOVE):
                out.append((wid, ident))
        return out

    async def start(self, params):
        await self.stop()
        wids = await self._windows()
        if not wids:
            raise RuntimeError("no windows to move")
        movers = []
        for i, (wid, ident) in enumerate(wids):
            before = await geometry(wid)
            if not before:
                continue
            # xdotool reports the client area but moves the frame, so measure the offset once.
            await sh("xdotool", "windowmove", wid, str(before["X"]), str(before["Y"]))
            await asyncio.sleep(0.05)
            after = await geometry(wid) or before
            home = (before["X"] - (after["X"] - before["X"]), before["Y"] - (after["Y"] - before["Y"]))
            await sh("xdotool", "windowmove", wid, str(home[0]), str(home[1]))
            self.homes.append((wid, home[0], home[1], ident))
            # Each window its own direction and pace, so they drift apart rather than as a block.
            angle = random.uniform(0.15, 1.4) + (i % 4) * (math.pi / 2)
            pace = params["speed"] * random.uniform(0.7, 1.3)
            movers.append([wid, float(home[0]), float(home[1]), pace * math.cos(angle), pace * math.sin(angle),
                           before["WIDTH"], before["HEIGHT"], ident])
        if not movers:
            raise RuntimeError("cannot read any window's geometry")
        self.task = asyncio.create_task(self._run(movers))

    async def _still_there(self, wid: str, ident: str) -> bool:
        """The same window as before: not closed, and its id not reused by a new window."""
        return await self._identity(wid) == ident

    async def _run(self, movers):
        tick = 0
        while True:
            if tick % 5 == 0:                # 5 times a second: forget windows that were closed
                gone = {m[0] for m in movers if not await self._still_there(m[0], m[7])}
                if gone:
                    movers[:] = [m for m in movers if m[0] not in gone]
                    self.homes = [h for h in self.homes if h[0] not in gone]
            tick += 1
            width, height = self.screen()
            argv = ["xdotool"]
            for m in movers:
                wid, x, y, dx, dy, w, h, _ = m
                x, y = x + dx, y + dy
                if x < 0 or x + w > width:
                    dx, x = -dx, max(0.0, min(x, width - w))
                if y < 0 or y + h > height:
                    dy, y = -dy, max(0.0, min(y, height - h))
                m[1:5] = [x, y, dx, dy]
                argv += ["windowmove", wid, str(int(x)), str(int(y))]
            if movers:
                await sh(*argv)              # one process moves every window
            await asyncio.sleep(0.04)

    async def stop(self):
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except (asyncio.CancelledError, Exception):
                pass
            self.task = None
        if self.homes:
            homes, self.homes = self.homes, []
            # One command per window: a window closed since the last check cannot stop the others.
            for wid, x, y, ident in homes:
                if await self._still_there(wid, ident):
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
        # Under the colour swap the screen is copied already recoloured: mark the layer so (its
        # WM_CLASS), or picom recolours the copy a second time and the colours jump at the freeze.
        order = swapped()
        if order:
            # GNOME: the shell's shader recolours every window, the copy too. Turn the copy's
            # channels back first, so that recoloured again it looks as the screen did.
            back = "".join("rgb"[order.index(c)] for c in "rgb")
            image = await asyncio.to_thread(self.overlay.grab)
            bands = dict(zip("rgb", image.split()))
            from PIL import Image
            layer = self.overlay.picture(Image.merge("RGB", [bands[c] for c in back]), z=10)
            layer.win.set_wm_name("oos-freeze")
            layer.win.set_wm_class("oos-freeze", "oos-overlay")
            self.overlay.flush()
            self.layer = layer
            return
        self.layer = self.overlay.freeze(instance=SHADED_COPY if COMPOSITOR.running() else "freeze")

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
