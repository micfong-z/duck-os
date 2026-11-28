"""Window and display effects. Owner: Effects 2 (session level)."""
from __future__ import annotations

import asyncio
from typing import Optional

from ..core import Effect, Param
from ._util import active_window, geometry, sh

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
