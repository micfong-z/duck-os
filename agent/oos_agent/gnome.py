"""GNOME Shell, for the effects that need its help. Only used when session.desktop_env() says
"gnome"; on XFCE nothing here runs.

Mutter always composites and owns the top bar, so two effects cannot be done from outside it: the
colour swap (on XFCE: picom with a shader) and hiding the clock (on XFCE: xfconf). A small shell
extension shipped next to this file (gnome-shell-extension/oos-effects@outofsync) does both, asked
over the session bus on the shell's own connection. The image installs it where the shell looks
at start-up (/usr/share/gnome-shell/extensions/<uuid>, a copy or a link); the agent switches it
on if it is not on yet.

Every change is a lease: the extension undoes it by itself a few seconds later unless it is asked
again, and Lease below asks again while an effect runs. So an agent that dies never leaves the
screen recoloured or the clock hidden, and nothing is ever written to disk.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import threading
import time
from typing import Optional

from .session import desktop_user, run_as, session_bus

log = logging.getLogger("oos.gnome")

UUID = "oos-effects@outofsync"
SOURCE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gnome-shell-extension", UUID)
DEST, PATH, IFACE = "org.gnome.Shell", "/org/outofsync/Effects", "org.outofsync.Effects"
TTL_MS = 6000               # how long the shell keeps a change without hearing from us again
RENEW_S = 2.0


def extension_installed() -> bool:
    """Is the extension where the shell finds it at start-up? Fixed when the image is built."""
    dirs = ["/usr/share/gnome-shell/extensions", "/usr/local/share/gnome-shell/extensions"]
    user = desktop_user()
    if user is not None:
        dirs.append(os.path.join(user.pw_dir, ".local/share/gnome-shell/extensions"))
    return any(os.path.isfile(os.path.join(d, UUID, "extension.js")) for d in dirs)


def call(method: str, *args: str, timeout: float = 2.0) -> Optional[str]:
    """Call the extension. What gdbus printed, e.g. "(true,)", or None if the call failed (no
    session bus, the shell not up, the extension not on)."""
    user = desktop_user()
    if user is None:
        return None
    if not session_bus(user):               # never let gdbus start a bus of its own
        return None
    argv = ["gdbus", "call", "--session", "--timeout", str(max(1, int(timeout))), "--dest", DEST,
            "--object-path", PATH, "--method", f"{IFACE}.{method}", *args]
    try:
        done = run_as(user, argv, timeout=timeout + 0.5)
    except (OSError, subprocess.SubprocessError) as exc:
        log.debug("gdbus %s: %s", method, exc)
        return None
    if done.returncode != 0:
        log.debug("gdbus %s: %s", method, done.stderr.strip()[-200:])
        return None
    return done.stdout.strip()


def state() -> Optional[dict]:
    """{"color_turns": 0|1|2, "clock_hidden": bool, ...}, or None if the extension is not on."""
    out = call("State")
    if not out:
        return None
    try:                                    # ('{"version": 1, ...}',)
        return json.loads(out[out.index("{"):out.rindex("}") + 1])
    except ValueError:
        return None


def ensure(wait_s: float = 1.5) -> bool:
    """Is the extension answering? If not, switch it on (it must be installed) and wait a moment."""
    if state() is not None:
        return True
    user = desktop_user()
    if user is None or not session_bus(user):
        return False
    try:
        done = run_as(user, ["gnome-extensions", "enable", UUID], timeout=3.0)
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("cannot switch on the shell extension %s: %s", UUID, exc)
        return False
    if done.returncode != 0:
        log.warning("cannot switch on the shell extension %s: %s", UUID, done.stderr.strip()[-200:])
        return False
    end = time.monotonic() + wait_s
    while time.monotonic() < end:
        if state() is not None:
            log.info("switched on the shell extension %s", UUID)
            return True
        time.sleep(0.1)
    return False


class Lease:
    """Keeps one change in the shell alive (asks again every RENEW_S) until release(). The thread
    is a daemon: it goes with the agent, and the shell then undoes the change itself."""

    def __init__(self, method: str, on: str, off: str):
        self.method, self.on, self.off = method, on, off
        self._stop: Optional[threading.Event] = None
        self._lock = threading.Lock()

    @property
    def held(self) -> bool:
        return self._stop is not None

    def take(self) -> bool:
        """Make the change. True if the shell did it."""
        self.release()
        if call(self.method, self.on, str(TTL_MS)) != "(true,)":
            return False
        stop = threading.Event()
        self._stop = stop
        threading.Thread(target=self._renew, args=(stop,), daemon=True, name=f"oos-lease-{self.method}").start()
        return True

    def _renew(self, stop: threading.Event) -> None:
        while not stop.wait(RENEW_S):
            with self._lock:
                if stop.is_set():
                    return
                call(self.method, self.on, str(TTL_MS))

    def release(self) -> bool:
        """Undo the change now. True if the shell confirmed (or nothing was held and it says off)."""
        stop, self._stop = self._stop, None
        if stop is not None:
            stop.set()
        with self._lock:                    # never let a renewal land after the undo
            return call(self.method, self.off, "0") == "(false,)"
