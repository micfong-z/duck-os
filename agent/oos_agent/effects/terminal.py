"""Terminal effects. Owner: Effects 2 (session level).

They write to the terminal's screen, never to the shell's input: bytes written to a terminal
device are displayed, not run. Nothing typed, nothing executed, nothing deleted.

Every effect here draws on the terminal's alternate screen (the one full-screen programs such as
less and vim use). Leaving it puts back the user's screen exactly as it was, scrollback included,
so stop() is an exact undo however much was printed.
"""
from __future__ import annotations

import asyncio
import logging
import os
import random
import socket
from typing import Dict, List, Optional

from ..core import Effect

log = logging.getLogger("oos.terminal")

SHELLS = {"bash", "sh", "dash", "zsh", "fish"}
ENTER_ALT = b"\x1b[?1049h\x1b[H\x1b[2J\x1b[?25l"     # alternate screen, home, clear, hide cursor
LEAVE_ALT = b"\x1b[?25h\x1b[?1049l"                 # show cursor, back to the user's own screen


def idle_shell_ttys() -> Dict[str, str]:
    """Terminals where a shell of ours sits at its prompt, as {tty: the shell's directory}. Busy
    terminals (an editor, a running command) are left alone: the shell must be the terminal's
    foreground process."""
    uid, found = os.getuid(), {}
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open(f"/proc/{pid}/stat") as fh:
                stat = fh.read()
            comm = stat[stat.index("(") + 1:stat.rindex(")")]
            fields = stat[stat.rindex(")") + 2:].split()
            pgrp, tpgid = int(fields[2]), int(fields[5])
            if comm not in SHELLS or pgrp != tpgid or os.stat(f"/proc/{pid}").st_uid != uid:
                continue
            tty = os.readlink(f"/proc/{pid}/fd/0")
            cwd = os.readlink(f"/proc/{pid}/cwd")
        except (OSError, ValueError):
            continue
        if tty.startswith("/dev/pts/") and tty not in found and os.stat(tty).st_uid == uid:
            found[tty] = cwd
    return found


def prompt(cwd: str) -> bytes:
    """Debian's default coloured bash prompt, for the shell's real directory."""
    user = os.environ.get("USER") or os.environ.get("LOGNAME") or "demo"
    home = os.path.expanduser("~")
    if cwd == home or cwd.startswith(home + "/"):
        cwd = "~" + cwd[len(home):]
    return f"\x1b[01;32m{user}@{socket.gethostname()}\x1b[00m:\x1b[01;34m{cwd}\x1b[00m$ ".encode()


def victims(limit: int = 400) -> List[str]:
    """Real-looking paths for the fake output: file names read (only read) from the system."""
    out: List[str] = []
    for top in ("/usr/bin", "/etc", "/usr/lib", "/usr/share/doc", os.path.expanduser("~")):
        try:
            for root, dirs, files in os.walk(top):
                dirs.sort()
                out.extend(os.path.join(root, name) for name in sorted(files)[:12])
                if len(out) >= limit:
                    return out
        except OSError:
            continue
    return out or ["/usr/bin/bash", "/etc/passwd", "/home/demo/notes.txt"]


class _Screen:
    """One terminal we are drawing on. Writes never block: if a terminal stops reading, it just
    misses frames."""

    def __init__(self, path: str, cwd: str = "~"):
        self.path, self.prompt = path, prompt(cwd)
        self.fd = os.open(path, os.O_WRONLY | os.O_NOCTTY | os.O_NONBLOCK)
        self.entered = False

    def write(self, data: bytes) -> None:
        try:
            os.write(self.fd, data)
        except (BlockingIOError, InterruptedError):
            pass

    def enter(self) -> None:
        self.write(ENTER_ALT)
        self.entered = True

    def close(self) -> None:
        if self.entered:
            self.entered = False
            for _ in range(20):                         # this one must get through
                try:
                    os.write(self.fd, LEAVE_ALT)
                    break
                except (BlockingIOError, InterruptedError):
                    pass
                except OSError:
                    break
        try:
            os.close(self.fd)
        except OSError:
            pass


class FakeRm(Effect):
    """The fake rm -rf scare: the volunteer's terminal shows `sudo rm -rf /` running, file after
    real file "removed", then admits it was a joke. Also fired as a penalty by the resync challenge."""
    id, name = "terminal.fake_rm", "rm -rf /"
    description = "The terminal starts deleting everything. (It deletes nothing.)"
    category, group, tier = "terminal", "terminal-screen", 3
    default_duration_ms = 9_000
    max_duration_ms = 12_000
    cooldown_ms = 60_000

    LINES_PER_S = 45
    SCARE_S = 5.0

    def __init__(self):
        self.screens: List[_Screen] = []
        self.task: Optional[asyncio.Task] = None

    async def start(self, params: Dict[str, int]):
        await self.stop()
        ttys = idle_shell_ttys()
        if not ttys:
            raise RuntimeError("no terminal is sitting at a shell prompt")
        for path, cwd in sorted(ttys.items()):
            try:
                self.screens.append(_Screen(path, cwd))
            except OSError as exc:
                log.warning("cannot open %s: %s", path, exc)
        if not self.screens:
            raise RuntimeError("no terminal could be opened")
        names = await asyncio.to_thread(victims)
        for s in self.screens:
            s.enter()
        self.task = asyncio.create_task(self._run(names))

    def _all(self, data: bytes) -> None:
        for s in self.screens:
            s.write(data)

    async def _run(self, names: List[str]) -> None:
        try:
            for s in self.screens:
                s.write(s.prompt)
            for ch in "sudo rm -rf / --no-preserve-root":   # typed, at a human pace
                self._all(ch.encode())
                await asyncio.sleep(random.uniform(0.03, 0.09))
            await asyncio.sleep(0.35)
            self._all(b"\r\n")
            step, i = 1 / self.LINES_PER_S, 0
            loop = asyncio.get_running_loop()
            end = loop.time() + self.SCARE_S
            while loop.time() < end:
                path = names[i % len(names)]
                self._all(f"removed '{path}'\r\n".encode())
                i += 1
                if i % 37 == 0:
                    self._all(f"removed directory '{os.path.dirname(path)}'\r\n".encode())
                await asyncio.sleep(step)
            self._all(b"rm: cannot remove '/proc/1/mem': Operation not permitted\r\n")
            await asyncio.sleep(0.8)
            self._all(b"\r\n\x1b[1;33m  just kidding. nothing was deleted.\x1b[0m\r\n\r\n")
            for s in self.screens:
                s.write(s.prompt)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("fake rm stopped drawing")

    async def stop(self):
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except (asyncio.CancelledError, Exception):
                pass
            self.task = None
        for s in self.screens:
            s.close()
        self.screens = []
