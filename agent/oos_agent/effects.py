"""The MVP effects. Each one is reversible: stop() restores exactly what start() changed."""
from __future__ import annotations

import asyncio
import os
import signal
from typing import Dict, Optional, Set

from .core import Effect, Param
from .inputpipe import InputState

# Never freeze these: the X server, the window manager, the session, or ourselves.
NEVER_STOP = {"Xtigervnc", "Xvnc", "Xorg", "Xvfb", "xfwm4", "xfce4-session", "xfdesktop",
              "xfce4-panel", "xfsettingsd", "dbus-daemon", "websockify", "picom", "systemd", "sshd"}
NEVER_MOVE = ("xfdesktop", "xfce4-panel", "oos-")


async def sh(*argv: str) -> str:
    proc = await asyncio.create_subprocess_exec(
        *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    out, _ = await proc.communicate()
    return out.decode(errors="replace").strip()


async def active_window() -> Optional[str]:
    wid = await sh("xdotool", "getactivewindow")
    return wid if wid.isdigit() else None


async def geometry(wid: str) -> Optional[Dict[str, int]]:
    out = await sh("xdotool", "getwindowgeometry", "--shell", wid)
    try:
        return {k: int(v) for k, v in (line.split("=", 1) for line in out.splitlines()) if k in ("X", "Y", "WIDTH", "HEIGHT")}
    except ValueError:
        return None


# ---------------------------------------------------------------- input ----

class KeyLag(Effect):
    id, name = "input.key_lag", "Keyboard lag"
    description = "Every keystroke arrives late."
    category, group, tier = "input", "key-time", 2
    params = {"delay_ms": Param(100, 1500, 600, "ms")}

    def __init__(self, state: InputState):
        self.state = state

    async def start(self, params):
        self.state.key_delay_ms = params["delay_ms"]

    async def stop(self):
        self.state.key_delay_ms = 0
        self.state.flush("key")


class KeyShift(Effect):
    id, name = "input.key_shift", "Off-by-one keys"
    description = "Type a, get b. Every letter lands one further along the alphabet."
    category, group, tier = "input", "key-map", 3
    params = {"shift": Param(1, 3, 1)}
    default_duration_ms, cooldown_ms = 10_000, 40_000

    def __init__(self, state: InputState):
        self.state = state

    async def start(self, params):
        self.state.key_shift = params["shift"]

    async def stop(self):
        self.state.key_shift = 0


class MouseLag(Effect):
    id, name = "input.mouse_lag", "Mouse lag"
    description = "The pointer follows your hand half a second late."
    category, group, tier = "input", "ptr-time", 2
    params = {"delay_ms": Param(100, 1500, 500, "ms")}

    def __init__(self, state: InputState):
        self.state = state

    async def start(self, params):
        self.state.ptr_delay_ms = params["delay_ms"]

    async def stop(self):
        self.state.ptr_delay_ms = 0
        self.state.flush("ptr")


class MouseMirror(Effect):
    id, name = "input.mouse_mirror", "Mirrored mouse"
    description = "Left is right and up is down."
    category, group, tier = "input", "ptr-space", 3
    default_duration_ms, cooldown_ms = 10_000, 40_000

    def __init__(self, state: InputState):
        self.state = state

    async def start(self, params):
        self.state.ptr_mirror = True

    async def stop(self):
        self.state.ptr_mirror = False


# -------------------------------------------------------------- display ----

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


# --------------------------------------------------------------- system ----

class AppStutter(Effect):
    id, name = "app.stutter", "Stuttering app"
    description = "The app in front freezes for a moment, again and again."
    category, group, tier = "system", "proc-freeze", 2
    params = {"freeze_ms": Param(100, 700, 350, "ms"), "run_ms": Param(200, 1500, 500, "ms")}

    def __init__(self):
        self.task: Optional[asyncio.Task] = None
        self.stopped: Set[int] = set()

    @staticmethod
    def _allowed(pid: int) -> bool:
        if pid <= 1 or pid in (os.getpid(), os.getppid()):
            return False
        try:
            with open(f"/proc/{pid}/comm") as fh:
                return fh.read().strip() not in NEVER_STOP
        except OSError:
            return False

    async def start(self, params):
        await self.stop()
        self.task = asyncio.create_task(self._run(params["freeze_ms"] / 1000, params["run_ms"] / 1000))

    async def _run(self, freeze_s, run_s):
        while True:
            wid = await active_window()
            pid_text = await sh("xdotool", "getwindowpid", wid) if wid else ""
            pid = int(pid_text) if pid_text.isdigit() else 0
            if pid and self._allowed(pid):
                try:
                    os.kill(pid, signal.SIGSTOP)
                    self.stopped.add(pid)
                    await asyncio.sleep(freeze_s)
                finally:
                    self._cont(pid)
            await asyncio.sleep(run_s)

    def _cont(self, pid: int) -> None:
        try:
            os.kill(pid, signal.SIGCONT)
        except OSError:
            pass
        self.stopped.discard(pid)

    async def stop(self):
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except (asyncio.CancelledError, Exception):
                pass
            self.task = None
        for pid in list(self.stopped):
            self._cont(pid)


def build(state: InputState, screen) -> list:
    return [KeyLag(state), KeyShift(state), MouseLag(state), MouseMirror(state),
            WindowDrift(screen), AppStutter()]
