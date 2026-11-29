"""Colour effects. Owner: Effects 2 (session level).

They change what every pixel on screen looks like, live, by putting a compositor with a colour
shader in charge of the screen: picom, with a one-line GLSL window shader (picom's glx backend),
in place of xfwm4's own compositor. The apps themselves are untouched and keep working; clicks and
typing go where they always do.

stop() is an exact undo: picom is killed and xfwm4's compositing setting goes back to what it was.
If the agent dies without cleaning up, the kernel stops picom (it is started to die with the
agent), and the next agent puts xfwm4's setting back from a note left in /tmp (RESTORE_NOTE).

On GNOME none of that applies: mutter is the compositor and cannot step aside. There the same
channel rotation is a shader on everything the shell draws, put on and taken off by the agent's
shell extension (gnome.py, ShellSwap below). It is held on a lease the agent keeps renewing, so
the shell takes it off by itself within seconds of the agent dying.
"""
from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import tempfile
import time
from typing import Dict, Optional

from .. import gnome
from ..core import Effect, Param
from ..session import desktop_env, desktop_user, kill_group, run_as, spawn

log = logging.getLogger("oos.color")

# picom (v10+) calls window_shader() for every window it draws; default_post_processing applies
# its own opacity and dimming. Only the colour channels are reordered.
SHADER = """#version 330
in vec2 texcoord;
uniform sampler2D tex;
vec4 default_post_processing(vec4 c);
vec4 window_shader() {
    vec4 c = default_post_processing(texelFetch(tex, ivec2(texcoord), 0));
    return vec4(c.%s, c.a);
}
"""

XFWM_COMPOSITING = ["xfconf-query", "-c", "xfwm4", "-p", "/general/use_compositing"]
RESTORE_NOTE = "/tmp/oos-compositor-restore"    # xfwm4's setting to put back, while we hold it
# An overlay layer with this WM_CLASS instance holds a copy of the screen taken while picom recoloured
# it (a frozen screen over the colour swap): picom draws it as it is, never recolouring it again.
SHADED_COPY = "freeze-shaded"


def _cm_owner() -> int:
    """The window holding the compositing-manager selection (0: no compositor is running)."""
    from Xlib import display as xdisplay
    d = xdisplay.Display()
    try:
        owner = d.get_selection_owner(d.intern_atom(f"_NET_WM_CM_S{d.get_default_screen()}"))
        return int(getattr(owner, "id", owner) or 0)
    finally:
        d.close()


FIRST_FRAME_S = 1.0     # the longest start() waits for picom's first painted frame


def _sample() -> Optional[list]:
    """Some 5000 pixels spread over the screen, as (r, g, b), or None if the screen cannot be read.
    24-bit screens only (Xvnc and the VM's Xorg both are)."""
    try:
        from Xlib import X, display as xdisplay
        d = xdisplay.Display()
        try:
            root = d.screen().root
            g = root.get_geometry()
            out = []
            for k in range(18):
                data = root.get_image(0, g.height * (2 * k + 1) // 36, g.width, 1, X.ZPixmap, 0x00FFFFFF).data
                out += [(data[i + 2], data[i + 1], data[i]) for i in range(0, len(data) - 3, 16)]
            return out
        finally:
            d.close()
    except Exception:
        return None


def _painted(before: Optional[list], now: Optional[list]) -> bool:
    """Has picom drawn its first recoloured frame? Until then the screen still shows the old picture
    (Xorg) or black (Xvnc, and Xorg a moment later). A channel swap moves every colourful pixel, so
    most of them must have moved, and not to black. With too few colourful pixels to tell, the
    screen only has to be lit. If the screen cannot be read, the answer is yes: never hold a start."""
    if not before or not now or len(before) != len(now):
        return True
    colourful = [(b, n) for b, n in zip(before, now) if max(b) - min(b) >= 30]
    if len(colourful) < 50:
        return any(n != (0, 0, 0) for n in now) or all(b == (0, 0, 0) for b in before)
    moved = sum(1 for b, n in colourful if n != (0, 0, 0) and max(abs(x - y) for x, y in zip(b, n)) >= 15)
    return moved >= 0.9 * len(colourful)


async def _until(predicate, timeout: float) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if await asyncio.to_thread(predicate):
            return True
        await asyncio.sleep(0.1)
    return False


class Compositor:
    """picom with a shader, standing in for xfwm4's compositor while an effect needs it. One at a
    time: colour effects share the group "compositor", so the runtime never runs two together."""

    def __init__(self):
        self.proc: Optional[subprocess.Popen] = None
        self.user = None
        self.was_on: Optional[str] = None       # xfwm4's use_compositing before we changed it
        self.files: list = []

    def _xfwm(self, *args: str) -> subprocess.CompletedProcess:
        return run_as(self.user, XFWM_COMPOSITING + list(args))

    def recover(self) -> None:
        """After an agent that died mid-effect: stop any picom of ours still running and put
        xfwm4's compositing setting back. Called when the agent starts and before each start()."""
        try:
            with open(RESTORE_NOTE) as fh:
                was = fh.read().strip()
        except OSError:
            return
        user = desktop_user()
        if user is None:
            return
        subprocess.run(["pkill", "-u", str(user.pw_uid), "-f", "picom .*oos-shader-"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            done = run_as(user, XFWM_COMPOSITING + ["-s", was]).returncode == 0
        except (OSError, subprocess.SubprocessError):
            done = False
        if done:
            log.info("put xfwm4's compositing back to %s after an unclean exit", was)
            try:
                os.unlink(RESTORE_NOTE)
            except OSError:
                pass

    async def start(self, shader: str) -> None:
        await self.stop()
        await asyncio.to_thread(self.recover)
        self.user = desktop_user()
        if self.user is None:
            raise RuntimeError("cannot tell who the desktop user is")
        if not any(os.access(os.path.join(p, "picom"), os.X_OK)
                   for p in os.environ.get("PATH", "/usr/bin:/bin").split(":")):
            raise RuntimeError("picom is not installed")
        try:
            now = await asyncio.to_thread(self._xfwm)
            if now.returncode == 0 and now.stdout.strip() == "true":
                with open(RESTORE_NOTE, "w") as fh:
                    fh.write("true\n")
                self.was_on = "true"
                if (await asyncio.to_thread(self._xfwm, "-s", "false")).returncode != 0:
                    raise RuntimeError("cannot switch off xfwm4's compositor")
                if not await _until(lambda: _cm_owner() == 0, 3.0):
                    raise RuntimeError("xfwm4's compositor did not let go of the screen")
            elif await asyncio.to_thread(_cm_owner):
                raise RuntimeError("another compositor is running")
            fd, path = tempfile.mkstemp(prefix="oos-shader-", suffix=".glsl")
            with os.fdopen(fd, "w") as fh:
                fh.write(shader)
            os.chmod(path, 0o644)                   # picom runs as the desktop user
            fd, logpath = tempfile.mkstemp(prefix="oos-picom-", suffix=".log")
            os.close(fd)
            os.chmod(logpath, 0o666)
            fd, plain = tempfile.mkstemp(prefix="oos-shader-plain-", suffix=".glsl")
            with os.fdopen(fd, "w") as fh:
                fh.write(SHADER % "rgb")            # every channel where it was (picom 12.5's "default"
                                                    # keyword falls back to the swap shader instead)
            os.chmod(plain, 0o644)
            self.files = [path, logpath, plain]
            before = await asyncio.to_thread(_sample)
            self.proc = spawn(self.user, ["picom", "--config", "/dev/null", "--backend", "glx",
                                          "--window-shader-fg", path,
                                          "--window-shader-fg-rule", f"{plain}:class_i = 'oos-{SHADED_COPY}'",
                                          "--no-fading-openclose",
                                          "--log-file", logpath, "--log-level", "warn"])
            if not await _until(lambda: _cm_owner() != 0 or self.proc.poll() is not None, 5.0) \
                    or self.proc.poll() is not None:
                raise RuntimeError("picom did not start: " + self._last_log())
            # picom takes the screen before it has painted it. With no shader cache yet (the first
            # start on a fresh machine) the old picture, then black, stays up for about 0.15 s, and a
            # frozen screen copied then keeps it. Wait for the recoloured frame; nothing when warm.
            if not await _until(lambda: self.proc.poll() is not None or _painted(before, _sample()),
                                FIRST_FRAME_S):
                log.warning("picom has not painted its first frame after %.1f s; going on", FIRST_FRAME_S)
        except Exception:
            await self.stop()
            raise

    def running(self) -> bool:
        """Is our picom recolouring the screen right now?"""
        return self.proc is not None and self.proc.poll() is None

    def _last_log(self) -> str:
        try:
            with open(self.files[1]) as fh:
                lines = [l.strip() for l in fh if l.strip()]
            return lines[-1] if lines else "no log"
        except (OSError, IndexError):
            return "no log"

    async def stop(self) -> None:
        proc, self.proc = self.proc, None
        if proc is not None:
            await asyncio.to_thread(kill_group, proc)
        for path in self.files:
            try:
                os.unlink(path)
            except OSError:
                pass
        self.files = []
        if self.was_on is not None and self.user is not None:
            was, self.was_on = self.was_on, None
            if (await asyncio.to_thread(self._xfwm, "-s", was)).returncode == 0:
                try:
                    os.unlink(RESTORE_NOTE)
                except OSError:
                    pass
            if was == "true" and not await _until(lambda: _cm_owner() != 0, 3.0):
                log.warning("xfwm4's compositor has not taken the screen back yet")


COMPOSITOR = Compositor()


class ShellSwap:
    """GNOME: the channel rotation as a shader inside the shell (gnome.py). The stand-in for
    Compositor there; `turns` is what is on now (0: nothing)."""

    def __init__(self):
        self.lease = gnome.Lease("ColorSwap", "0", "0")
        self.turns = 0

    def recover(self) -> None:
        """After an agent that died mid-effect: take the swap off now rather than when its lease
        runs out. Does nothing when the shell or the extension is not up."""
        if not self.lease.held:
            gnome.call("ColorSwap", "0", "0")

    async def start(self, turns: int) -> None:
        await self.stop()
        if not await asyncio.to_thread(gnome.ensure):
            raise RuntimeError(f"the GNOME Shell extension {gnome.UUID} is not installed or not answering")
        before = await asyncio.to_thread(_sample)
        self.lease.on = str(turns)
        if not await asyncio.to_thread(self.lease.take):
            await self.stop()
            raise RuntimeError("GNOME Shell did not put the colour shader on")
        self.turns = turns
        # The shell draws the recoloured frame a moment after it answers; a frozen screen copied
        # before then would hold the old colours under the swap.
        if not await _until(lambda: _painted(before, _sample()), FIRST_FRAME_S):
            log.warning("the shell has not painted a recoloured frame after %.1f s; going on", FIRST_FRAME_S)

    def running(self) -> bool:
        return self.turns != 0 and self.lease.held

    async def stop(self) -> None:
        was, self.turns = self.turns, 0
        if was or self.lease.held:
            if not await asyncio.to_thread(self.lease.release):
                log.warning("GNOME Shell did not confirm the colour shader is off; its lease ends it")


SHELL = ShellSwap()


def swapped() -> str:
    """How the screen's channels are reordered right now ("gbr", "brg"), or "" when they are not,
    or when it is picom doing it (which leaves a marked copy alone by itself). GNOME's shader
    recolours every window, so a copy of the swapped screen has to be turned back before it is
    shown (display.ScreenFreeze)."""
    return ColorSwap.SWIZZLE.get(SHELL.turns, "") if SHELL.running() else ""


def effects() -> list:
    """What build() lists. On XFCE always the colour swap. On GNOME only when the shell extension
    is installed (fixed when the image is built): without it the effect could only ever refuse."""
    if desktop_env() == "gnome" and not gnome.extension_installed():
        log.warning("GNOME without the shell extension %s: the colour swap is not offered", gnome.UUID)
        return []
    return [ColorSwap()]


class ColorSwap(Effect):
    """Every colour on screen has its red, green and blue channels rotated, live. turns=1 shows
    the screen as GBR (red shows as blue, green as red, blue as green); turns=2 rotates one step
    further, BRG (red shows as green, green as blue, blue as red)."""
    id, name = "display.color_swap", "Colour swap"
    description = ("Every colour on screen swaps around: reds turn blue, greens turn red, blues turn "
                   "green. Two turns: reds turn green instead.")
    category, group, tier = "display", "compositor", 2
    params = {"turns": Param(1, 2, 1, "")}
    default_duration_ms = 20_000
    max_duration_ms = 45_000
    cooldown_ms = 30_000

    SWIZZLE = {1: "gbr", 2: "brg"}

    def __init__(self, compositor: Compositor = COMPOSITOR, shell: ShellSwap = SHELL):
        self.compositor, self.shell = compositor, shell
        try:
            compositor.recover()                # a previous agent may have died mid-effect
            if desktop_env() == "gnome":
                shell.recover()
        except Exception:
            log.exception("could not check for an unclean exit")

    async def start(self, params: Dict[str, int]):
        turns = self.params["turns"].clamp(params.get("turns", 1))
        if desktop_env() == "gnome":
            await self.shell.start(turns)
            return
        await self.compositor.start(SHADER % self.SWIZZLE[turns])

    async def stop(self):
        if desktop_env() == "gnome":
            await self.shell.stop()
        await self.compositor.stop()
