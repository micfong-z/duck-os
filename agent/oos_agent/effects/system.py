"""Process-level effects. Owner: Effects 1 (device level)."""
from __future__ import annotations

import asyncio
import logging
import os
import signal
from typing import Optional, Set

from ..core import Effect, Param
from ._util import active_window, sh

log = logging.getLogger("oos.system")

# Never freeze these: the X server, the window manager, the session, or ourselves.
NEVER_STOP = {"Xtigervnc", "Xvnc", "Xorg", "Xvfb", "xfwm4", "xfce4-session", "xfdesktop",
              "xfce4-panel", "xfsettingsd", "dbus-daemon", "websockify", "picom", "systemd", "sshd"}
# The same on GNOME (names as /proc/<pid>/comm shows them, cut at 15 characters): the shell is the
# window manager, and mutter-x11-frames draws every title bar. None of these runs on XFCE.
NEVER_STOP |= {"gnome-shell", "gnome-session-b", "gnome-session-c", "mutter-x11-fram", "gsd-xsettings",
               "ibus-daemon", "ibus-x11", "Xwayland", "dbus-broker", "dbus-broker-lau"}
# The app held stopped right now, as "pid start-time", while it is. If the agent dies without
# cleaning up (SIGKILL, the OOM killer), the next agent resumes it from this note.
STOPPED_NOTE = "/tmp/oos-stutter-stopped"


def _proc_state(pid: int):
    """(state, start time) from /proc/<pid>/stat, or None if there is no such process. The start
    time tells a process from a later one that got the same pid."""
    try:
        with open(f"/proc/{pid}/stat") as fh:
            fields = fh.read().rsplit(")", 1)[1].split()
        return fields[0], fields[19]
    except (OSError, IndexError):
        return None


class AppStutter(Effect):
    id, name = "app.stutter", "Stuttering app"
    description = "The app in front freezes for a moment, again and again."
    category, group, tier = "system", "proc-freeze", 2
    params = {"freeze_ms": Param(100, 700, 350, "ms"), "run_ms": Param(200, 1500, 500, "ms")}

    def __init__(self):
        self.task: Optional[asyncio.Task] = None
        self.stopped: Set[int] = set()
        try:
            self.recover()                      # a previous agent may have died with an app stopped
        except Exception:
            log.exception("could not check for an app left stopped")

    @staticmethod
    def recover() -> None:
        """After an agent that died mid-freeze: resume the app it left stopped. Only that exact
        process, and only if it is still stopped, so nothing else is ever touched (not even a job
        the volunteer stopped with Ctrl+Z)."""
        try:
            with open(STOPPED_NOTE) as fh:
                pid_text, started = fh.read().split()
            pid = int(pid_text)
        except (OSError, ValueError):
            return
        if _proc_state(pid) == ("T", started):
            try:
                os.kill(pid, signal.SIGCONT)
                log.info("resumed pid %d, left stopped by an agent that died", pid)
            except OSError:
                pass
        try:
            os.unlink(STOPPED_NOTE)
        except OSError:
            pass

    @staticmethod
    def _note(pid: int) -> None:
        proc = _proc_state(pid)
        try:
            with open(STOPPED_NOTE, "w") as fh:
                fh.write(f"{pid} {proc[1] if proc else 0}\n")
        except OSError:
            pass                                # the effect still works; only the repair is lost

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
                    self._note(pid)             # first, so no stop is ever left unnoted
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
        try:
            os.unlink(STOPPED_NOTE)
        except OSError:
            pass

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
