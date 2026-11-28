"""Process-level effects. Owner: Effects 1 (device level)."""
from __future__ import annotations

import asyncio
import os
import signal
from typing import Optional, Set

from ..core import Effect, Param
from ._util import active_window, sh

# Never freeze these: the X server, the window manager, the session, or ourselves.
NEVER_STOP = {"Xtigervnc", "Xvnc", "Xorg", "Xvfb", "xfwm4", "xfce4-session", "xfdesktop",
              "xfce4-panel", "xfsettingsd", "dbus-daemon", "websockify", "picom", "systemd", "sshd"}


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
