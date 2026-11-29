"""Terminal effects. Owner: Effects 2 (session level).

They write to the terminal's screen, never to the shell's input: bytes written to a terminal
device are displayed, not run. Nothing typed, nothing executed, nothing deleted.

Every effect here draws on the terminal's alternate screen (the one full-screen programs such as
less and vim use). Leaving it puts back the user's screen exactly as it was, scrollback included,
so stop() is an exact undo however much was printed. Anything drawn over the desktop is an overlay
layer (agent/oos_agent/overlay.py), which stop() destroys.
"""
from __future__ import annotations

import asyncio
import logging
import os
import pwd
import random
import shutil
import signal
import socket
import subprocess
import time
from typing import Dict, List, Optional

from ..core import Effect
from ..overlay import Layer, Overlay
from ..session import desktop_env, desktop_user, run_as, spawn
from . import screens
from .display import OVERLAY

log = logging.getLogger("oos.terminal")

SHELLS = {"bash", "sh", "dash", "zsh", "fish"}


ENTER_ALT = b"\x1b[?1049h\x1b[H\x1b[2J\x1b[?25l"     # alternate screen, home, clear, hide cursor
LEAVE_ALT = b"\x1b[?25h\x1b[?1049l"                 # show cursor, back to the user's own screen
# The terminals on the alternate screen right now, while they are. If the agent dies without cleaning
# up (SIGKILL, the OOM killer), the next agent gives them their own screens back (recover()).
SCREENS_NOTE = "/tmp/oos-fake-rm-ttys"


def idle_shell_ttys() -> Dict[str, str]:
    """Terminals where a shell of ours sits at its prompt, as {tty: the shell's directory}. Busy
    terminals (an editor, a running command) are left alone: the shell must be the terminal's
    foreground process."""
    user, found = desktop_user(), {}
    if user is None:
        return found
    uid = user.pw_uid
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open(f"/proc/{pid}/stat") as fh:
                stat = fh.read()
            comm = stat[stat.index("(") + 1:stat.rindex(")")]
            fields = stat[stat.rindex(")") + 2:].split()
            pgrp, tty_nr, tpgid = int(fields[2]), int(fields[4]), int(fields[5])
            if comm not in SHELLS or pgrp != tpgid or os.stat(f"/proc/{pid}").st_uid != uid:
                continue
        except (OSError, ValueError):
            continue
        # The controlling terminal from the public stat line, so this also works for a root agent
        # that may not look inside another user's /proc/<pid>/fd (containers drop that right).
        major, minor = (tty_nr >> 8) & 0xFFF, (tty_nr & 0xFF) | ((tty_nr >> 12) & 0xFFF00)
        if not 136 <= major <= 143:                        # Unix98 pseudo-terminals only
            continue
        tty = f"/dev/pts/{(major - 136) * 256 + minor}"
        try:
            cwd = os.readlink(f"/proc/{pid}/cwd")
        except OSError:
            cwd = user.pw_dir
        try:
            owned = os.stat(tty).st_uid == uid
        except OSError:
            continue
        if owned and tty not in found:
            found[tty] = cwd
    return found


def prompt(cwd: str) -> bytes:
    """Debian's default coloured bash prompt, for the shell's real directory."""
    who = desktop_user()
    user = who.pw_name if who else "demo"
    home = who.pw_dir if who else "/home/demo"
    if cwd == home or cwd.startswith(home + "/"):
        cwd = "~" + cwd[len(home):]
    return f"\x1b[01;32m{user}@{socket.gethostname()}\x1b[00m:\x1b[01;34m{cwd}\x1b[00m$ ".encode()


def victims(limit: int = 400) -> List[str]:
    """Real-looking paths for the fake output: file names read (only read) from the system."""
    out: List[str] = []
    who = desktop_user()
    for top in ("/usr/bin", "/etc", "/usr/lib", "/usr/share/doc", who.pw_dir if who else "/home/demo"):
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


FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
TRACE = ["dump_stack_lvl+0x48/0x70", "panic+0x346/0x3a0", "do_exit+0x9b1/0xb20",
         "do_group_exit+0x35/0x90", "get_signal+0x8ff/0x950", "arch_do_signal_or_restart+0x39/0x120",
         "irqentry_exit_to_user_mode+0x18c/0x1e0", "asm_exc_page_fault+0x27/0x30"]


# GNOME: the terminal server program, and the app id the scare's own server runs under.
GNOME_SERVER = "/usr/libexec/gnome-terminal-server"
GNOME_APP_ID = "org.outofsync.Scare"
GNOME_HAS_NAME = ["gdbus", "call", "--session", "--timeout", "2", "--dest", "org.freedesktop.DBus",
                  "--object-path", "/org/freedesktop/DBus", "--method", "org.freedesktop.DBus.NameHasOwner",
                  GNOME_APP_ID]


class FreshTerminal:
    """A new terminal window, opened as the desktop user, front and centre, holding a pseudo-terminal
    we can draw on. Used so the scare always lands and is seen, even when every terminal the
    volunteer has is busy or behind another window. Inside it is only a sleeping placeholder (echo
    off), never a shell: nothing typed into it runs. close() kills it and the window goes away."""

    COLS, ROWS = 92, 26
    HOLD = "86399"                                   # the placeholder's sleep, also how we find it

    def __init__(self, user: pwd.struct_passwd, width: int, height: int):
        self.user, self.proc, self.tty, self.wid = user, None, "", ""
        px_w, px_h = self.COLS * 9 + 30, self.ROWS * 19 + 90     # rough window size, for centring
        x, y = max(0, (width - px_w) // 2), max(0, (height - px_h) // 2)
        self.title = f"Terminal - {user.pw_name}@{socket.gethostname()}: ~"
        self.argv = ["xfce4-terminal", "--disable-server", f"--title={self.title}",
                     "--dynamic-title-mode=none", f"--geometry={self.COLS}x{self.ROWS}+{x}+{y}",
                     f"--working-directory={user.pw_dir}",
                     "-x", "sh", "-c", f"stty -echo -icanon 2>/dev/null; exec sleep {self.HOLD}"]

        # GNOME: gnome-terminal's windows all belong to one shared server, which the volunteer's
        # own terminal lives in too. The scare gets a server of its own (another app id), so that,
        # as with xfce4-terminal --disable-server, self.proc is the scare's window and nothing
        # else: found by its pid, closed by killing it, gone if the agent dies.
        self.gnome = desktop_env() == "gnome"
        if self.gnome:
            self.title = f"{user.pw_name}@{socket.gethostname()}: ~"
            self.screen = (width, height)
            # XDG_CURRENT_DESKTOP: gnome-terminal draws GNOME's header bar only when it sees it
            # (without, a title bar and a menu bar, unlike the volunteer's own terminal). env
            # replaces itself with the server, so self.proc is still the server.
            self.argv = ["env", "XDG_CURRENT_DESKTOP=GNOME", GNOME_SERVER, "--app-id", GNOME_APP_ID]
            self.client = ["gnome-terminal", "--app-id", GNOME_APP_ID, f"--title={self.title}",
                           f"--geometry={self.COLS}x{self.ROWS}+{x}+{y}",
                           f"--working-directory={user.pw_dir}",
                           "--", "sh", "-c", f"stty -echo -icanon 2>/dev/null; exec sleep {self.HOLD}"]

    async def _open_gnome(self, timeout: float) -> bool:
        """Start the scare's own terminal server, ask it for the window, wait for both the
        placeholder's terminal and the window, and centre the window (mutter places new windows
        itself, whatever --geometry says)."""
        if not (os.access(GNOME_SERVER, os.X_OK) and shutil.which("gnome-terminal")):
            return False
        self.proc = spawn(self.user, self.argv)          # the kernel closes it if the agent dies
        end = time.monotonic() + timeout
        asked = False
        while time.monotonic() < end and not (self.tty and self.wid):
            if self.proc.poll() is not None:
                return False
            if not asked:                   # only once the server has its bus name: asked sooner,
                try:                        # the client waits for a name nobody may ever take
                    owned = await asyncio.to_thread(run_as, self.user, GNOME_HAS_NAME, 2.0)
                    if owned.stdout.strip() == "(true,)":
                        done = await asyncio.to_thread(run_as, self.user, self.client, 3.0)
                        asked = done.returncode == 0
                except (OSError, subprocess.SubprocessError):
                    pass
            if asked:
                self.tty = self.tty or self._find_tty()
                if not self.wid:
                    out = await _run("xdotool", "search", "--onlyvisible", "--pid", str(self.proc.pid))
                    self.wid = out.split()[-1] if out.split() else ""
            await asyncio.sleep(0.1)
        if not (self.tty and self.wid):
            self.close()
            return False
        await self._centre()
        await self.front()
        return True

    async def _centre(self) -> None:
        """Put the window in the middle of the screen. A header-bar window's X window is larger
        than what is seen: it has an invisible border for its shadow (_GTK_FRAME_EXTENTS: left,
        right, top, bottom), and a move places that border's corner."""
        geo = await _run("xdotool", "getwindowgeometry", "--shell", self.wid)
        size = dict(line.split("=", 1) for line in geo.splitlines() if "=" in line)
        ext = (await _run("xprop", "-id", self.wid, "_GTK_FRAME_EXTENTS")).partition("=")[2]
        try:
            w, h = int(size["WIDTH"]), int(size["HEIGHT"])
            left, right, top, bottom = (int(v) for v in ext.split(",")) if ext.strip() else (0, 0, 0, 0)
        except (KeyError, ValueError):
            return
        x = max(0, (self.screen[0] - (w - left - right)) // 2) - left
        y = max(0, (self.screen[1] - (h - top - bottom)) // 2) - top
        await _run("xdotool", "windowmove", self.wid, str(x), str(y))

    def _find_tty(self) -> str:
        """The placeholder is the terminal's child: read its controlling tty from its stat line."""
        for pid in filter(str.isdigit, os.listdir("/proc")):
            try:
                with open(f"/proc/{pid}/stat") as fh:
                    stat = fh.read()
                with open(f"/proc/{pid}/cmdline", "rb") as fh:
                    cmd = fh.read().split(b"\0")
            except OSError:
                continue
            fields = stat[stat.rindex(")") + 2:].split()
            if int(fields[1]) != self.proc.pid or cmd[:2] != [b"sleep", self.HOLD.encode()]:
                continue
            tty_nr = int(fields[4])
            major, minor = (tty_nr >> 8) & 0xFFF, (tty_nr & 0xFF) | ((tty_nr >> 12) & 0xFFF00)
            if 136 <= major <= 143:
                return f"/dev/pts/{(major - 136) * 256 + minor}"
        return ""

    async def open(self, timeout: float = 6.0) -> bool:
        if self.gnome:
            return await self._open_gnome(timeout)
        if not shutil.which("xfce4-terminal"):
            return False
        self.proc = spawn(self.user, self.argv)          # the kernel closes it if the agent dies
        end = time.monotonic() + timeout
        while time.monotonic() < end and not (self.tty and self.wid):
            if self.proc.poll() is not None:
                return False
            self.tty = self.tty or self._find_tty()
            if not self.wid:                # visible only: GTK's hidden leader window has our pid too
                out = await _run("xdotool", "search", "--onlyvisible", "--pid", str(self.proc.pid))
                self.wid = out.split()[-1] if out.split() else ""
            await asyncio.sleep(0.1)
        if not (self.tty and self.wid):
            self.close()
            return False
        await self.front()
        return True

    async def front(self) -> None:
        if self.wid:
            await _run("xdotool", "windowactivate", "--sync", self.wid)
            await _run("xdotool", "windowraise", self.wid)

    def close(self) -> None:
        proc, self.proc = self.proc, None
        if proc is None:
            return
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(proc.pid, sig)
            except OSError:
                break
            try:
                proc.wait(timeout=1.0)
                break
            except subprocess.TimeoutExpired:
                continue


def recover() -> None:
    """After an agent that died mid-scare: close the terminal it opened for the scare (found by its
    placeholder, never by its title, which is the same as the volunteer's own terminal's), and give
    the volunteer's terminals it drew on their own screens back. Called when the agent starts."""
    user = desktop_user()
    if user is None:
        return
    subprocess.run(["pkill", "-u", str(user.pw_uid), "-f",
                    f"^xfce4-terminal --disable-server .*exec sleep {FreshTerminal.HOLD}$"],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if desktop_env() == "gnome":            # the scare's own terminal server, and its window with it
        subprocess.run(["pkill", "-u", str(user.pw_uid), "-f", f"^{GNOME_SERVER} --app-id {GNOME_APP_ID}$"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        with open(SCREENS_NOTE) as fh:
            paths = fh.read().split()
    except OSError:
        return
    for path in paths:
        try:
            if not path.startswith("/dev/pts/") or os.stat(path).st_uid != user.pw_uid:
                continue
            fd = os.open(path, os.O_WRONLY | os.O_NOCTTY | os.O_NONBLOCK)
            try:
                os.write(fd, LEAVE_ALT)
            finally:
                os.close(fd)
            log.info("gave %s its own screen back after an unclean exit", path)
        except OSError:
            continue
    try:
        os.unlink(SCREENS_NOTE)
    except OSError:
        pass


async def _run(*argv: str, timeout: float = 2.0) -> str:
    proc = await asyncio.create_subprocess_exec(*argv, stdout=asyncio.subprocess.PIPE,
                                                stderr=asyncio.subprocess.DEVNULL)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return ""
    return out.decode(errors="replace").strip()


def crash_screen(width: int, height: int):
    """A kernel panic on the text console, as an Ubuntu machine shows it when init is gone: light
    grey monospace on black, timestamps from the real uptime. Text only: no logos."""
    from PIL import Image, ImageDraw, ImageFont
    try:
        with open("/proc/uptime") as fh:
            up = float(fh.read().split()[0])
    except (OSError, ValueError, IndexError):
        up = 1873.0
    why = "Attempted to kill init! exitcode=0x00000100"
    body = [
        "systemd[1]: Failed to execute /sbin/init: No such file or directory",
        "Kernel panic - not syncing: " + why,
        "CPU: 2 PID: 1 Comm: systemd Not tainted 6.8.0-51-generic #52-Ubuntu",
        "Hardware name: QEMU Standard PC (Q35 + ICH9, 2009), BIOS 1.16.3-debian-1.16.3-2 04/01/2014",
        "Call Trace:", " <TASK>", *("  " + t for t in TRACE), " </TASK>",
        "Kernel Offset: 0x2a600000 from 0xffffffff81000000 (relocation range: 0xffffffff80000000-0xffffffffbfffffff)",
    ]
    lines = [f"[{up + i * 0.000231:12.6f}] {text}" for i, text in enumerate(body)]
    lines.append(f"---[ end Kernel panic - not syncing: {why} ]---")
    img = Image.new("RGB", (width, height), (0, 0, 0))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype(FONT, 15)
    except OSError:
        font = ImageFont.load_default()
    y = 8
    for line in lines:
        draw.text((8, y), line, font=font, fill=(170, 170, 170))
        y += 19
    draw.rectangle((8, y + 3, 16, y + 18), fill=(170, 170, 170))     # the console cursor, not blinking
    return img


class FakeRm(Effect):
    """The fake rm -rf scare: the volunteer's terminal shows `sudo rm -rf /` running, file after
    real file "removed", and a few seconds later the whole machine "crashes" into a kernel panic
    screen. Then it fakes a restart (black, BIOS, GRUB countdown, boot lines, login fading into the
    desktop), with input ignored, and the screen and the terminals come back exactly as they were.
    Only then does a terminal pop up front and centre to say "jk we got you", and close again a few
    seconds later. Then the show is over: played() returns and the core ends the effect (reason
    "played"), so it never lingers as an idle troll, even in a round. Also fired as a penalty by the
    resync challenge.

    Every picture is a click-through overlay layer: nothing really restarts. stop() at any moment
    (STOP ALL, the panic chord, the dead-man, its time limit) removes them all at once."""
    id, name = "terminal.fake_rm", "rm -rf /"
    description = ("The terminal deletes everything, the machine crashes and restarts, and then it says "
                   "it was joking. (Nothing is deleted, nothing restarts.)")
    category, group, tier = "terminal", "terminal-screen", 3
    default_duration_ms = 50_000           # the whole sequence, joke included, is about 41 s
    unlock_after = 5                        # phones only see it once 5 trolls have run (the server)
    solo = True                             # every other troll pauses until the joke is over
    max_duration_ms = 55_000
    cooldown_ms = 60_000

    LINES_PER_S = 45
    SCARE_S = 4.0           # "removed" lines
    PAUSE_S = 3.0           # the error line sits there before the crash
    CRASH_S = 8.0           # the kernel panic screen
    CALM_S = 1.5            # the desktop is back, all looks normal...
    JOKE_S = 4.0            # ...then "jk we got you", on screen this long

    def __init__(self, state=None, overlay: Overlay = OVERLAY):
        self.state = state                  # InputState, for input_blocked during the crash and restart
        self.overlay = overlay
        self.screens: List[_Screen] = []
        self.task: Optional[asyncio.Task] = None
        self.crash: Optional[Layer] = None
        self.hidden = False
        self.blocked = False
        self.desktop = None                 # the desktop as it looked before the scare
        self.fresh: Optional[FreshTerminal] = None
        self.focus = ""                     # the window that had the keyboard before the scare
        self.gone = ""                      # a fresh terminal just closed: give the keyboard back
        self.done = asyncio.Event()         # set once the show (deletes to joke) is over
        try:
            recover()                       # a previous agent may have died mid-scare
        except Exception:
            log.exception("could not check for a scare left on screen")

    def manifest(self) -> dict:
        return {**super().manifest(), "unlock_after": self.unlock_after}

    def _block_input(self, on: bool) -> None:
        """Ignore the volunteer's keys and pointer (InputState.input_blocked, which the input path
        drops after its raw panic-chord check, so the chord still works). A no-op until the input
        path has that flag."""
        if self.state is not None and hasattr(self.state, "input_blocked"):
            self.state.input_blocked = on
            self.blocked = on

    async def _show(self, image) -> None:
        """Put a new full-screen picture up, then take the old one down, so nothing flickers."""
        old, self.crash = self.crash, self.overlay.picture(image)
        if old:
            old.destroy()

    async def _render(self, fn, *args) -> None:
        width, height = self.overlay.size()
        await self._show(await asyncio.to_thread(fn, width, height, *args))

    async def played(self) -> None:
        await self.done.wait()

    async def start(self, params: Dict[str, int]):
        """The scare plays in a fresh terminal opened front and centre, so it always lands and is
        always seen, whatever the volunteer's own terminals are doing; terminals of theirs that sit
        idle at a prompt show it too. Busy ones (an editor, a running command) are left alone."""
        await self.stop()
        self.done.clear()
        user = desktop_user()
        if user is None:
            raise RuntimeError("cannot tell who the desktop user is")
        names = await asyncio.to_thread(victims)
        try:
            self.desktop = self.overlay.grab()       # before anything of ours is on screen
        except Exception:
            log.exception("cannot capture the desktop; the restart will end on the login screen")
            self.desktop = None
        await self._open_screens(user)
        if not self.screens:
            raise RuntimeError("no terminal could be opened, and none is sitting at a prompt")
        self.task = asyncio.create_task(self._run(names))

    async def _open_screens(self, user: pwd.struct_passwd) -> None:
        """A fresh terminal in front, plus every terminal of theirs idle at a prompt, all switched to
        the alternate screen. Remembers which window had the keyboard, to give it back after."""
        if not self.focus:                  # the joke keeps the one from before the scare
            out = await _run("xdotool", "getactivewindow")
            self.focus = out if out.isdigit() else ""
        width, height = self.overlay.size()
        self.fresh = FreshTerminal(user, width, height)
        if await self.fresh.open():
            self.screens.append(_Screen(self.fresh.tty, user.pw_dir))
        else:
            log.warning("could not open a fresh terminal; using idle ones only")
            self.fresh.close()
            self.fresh = None
        for path, cwd in sorted(idle_shell_ttys().items()):
            if path in {s.path for s in self.screens}:
                continue
            try:
                self.screens.append(_Screen(path, cwd))
            except OSError as exc:
                log.warning("cannot open %s: %s", path, exc)
        for s in self.screens:
            s.enter()
        try:
            with open(SCREENS_NOTE, "w") as fh:
                fh.write("".join(s.path + "\n" for s in self.screens))
        except OSError:
            pass                            # the scare still works; only the repair is lost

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
            await asyncio.sleep(self.PAUSE_S)
            await self._render(crash_screen)
            self.overlay.hide_cursor()
            self.hidden = True
            self._block_input(True)
            await asyncio.sleep(self.CRASH_S)
            await self._restart()
            self._restore()                         # "rebooted": everything back as it was
            await asyncio.sleep(self.CALM_S)
            await self._joke()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("fake rm stopped drawing; restoring the desktop")
            self._restore()
            await self._refocus()
        finally:
            self.done.set()                         # the other trolls may carry on

    async def _joke(self) -> None:
        """After the reboot: a terminal pops up front and centre (and any idle ones join in) saying
        it was all a joke, then everything closes and the keyboard goes back where it was."""
        user = desktop_user()
        if user is None:
            return
        await self._open_screens(user)
        for s in self.screens:
            s.write(b"\x1b[1;33mjk we got you\x1b[0m\r\n\r\n" + s.prompt + b"\x1b[?25h")
        await asyncio.sleep(self.JOKE_S)
        self._close_terminals()
        await self._refocus()

    async def _restart(self) -> None:
        """About 14 s of fake restart, all pictures. Dark screens and soft changes: no flashing."""
        await self._render(screens.black)
        await asyncio.sleep(1.5)
        await self._render(screens.bios)
        await asyncio.sleep(2.0)
        await self._render(screens.black)
        await asyncio.sleep(0.3)
        for left in (3, 2, 1):
            await self._render(screens.grub, left)
            await asyncio.sleep(1.0)
        await self._render(screens.black)
        await asyncio.sleep(0.4)
        for shown in range(1, len(screens.BOOT) + 1):
            await self._render(screens.boot, shown)
            failed = screens.BOOT[shown - 1][0] == "FAILED"
            await asyncio.sleep(0.6 if failed else random.uniform(0.08, 0.25))
        await asyncio.sleep(0.6)
        who = desktop_user()
        user = who.pw_name if who else "demo"
        for dots in range(0, 9):
            await self._render(screens.login, dots, user)
            await asyncio.sleep(0.5 if dots == 0 else 0.12)
        await asyncio.sleep(0.4)
        if self.desktop is not None:
            width, height = self.overlay.size()
            greeter = await asyncio.to_thread(screens.login, width, height, 8, user)
            desktop = self.desktop if self.desktop.size == greeter.size else self.desktop.resize(greeter.size)
            from PIL import Image
            for step in range(1, 9):                # about 1 s cross-fade into the desktop
                await self._show(Image.blend(greeter, desktop, step / 8))
                await asyncio.sleep(0.12)
        self._close_terminals()                     # terminals back behind the picture, then reveal
        await self._refocus()
        await asyncio.sleep(0.4)

    def _close_terminals(self) -> None:
        for s in self.screens:
            s.close()
        self.screens = []
        try:
            os.unlink(SCREENS_NOTE)
        except OSError:
            pass
        if self.fresh:
            self.gone = self.fresh.wid or self.gone
            self.fresh.close()
            self.fresh = None

    async def _refocus(self) -> None:
        """Give the keyboard back to the window that had it before the scare. Once a fresh terminal
        closes, the window manager picks a window of its own to focus, a moment after the process has
        gone; so wait for the window to be destroyed, then activate ours and check that it stuck."""
        gone, self.gone = self.gone, ""
        if not (gone and self.focus):
            return
        for _ in range(30):
            if not await _run("xdotool", "getwindowname", gone):    # prints nothing once destroyed
                break
            await asyncio.sleep(0.05)
        for _ in range(5):
            await _run("xdotool", "windowactivate", self.focus)
            await asyncio.sleep(0.15)
            if await _run("xdotool", "getactivewindow") == self.focus:
                break

    def _restore(self) -> None:
        if self.crash:
            self.crash.destroy()
            self.crash = None
        if self.blocked:
            self._block_input(False)
        if self.hidden:
            self.hidden = False
            self.overlay.show_cursor()
        self._close_terminals()

    async def stop(self):
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except (asyncio.CancelledError, Exception):
                pass
            self.task = None
        self._restore()
        await self._refocus()
        self.focus = ""
        self.done.set()
