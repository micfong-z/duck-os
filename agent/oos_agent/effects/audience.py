"""Two trolls that hit the audience too (issue #105). Owner: balalida22.

    display.flip            "Upside down": the whole desktop turns upside down.
    input.reverse_typing    "Backwards typing": what the volunteer types comes out reversed.

The agent only does the desktop half. The pages read the ids in the snapshot's active[] and, while
one of these is on, turn themselves upside down or write their own text backwards: the people who
bought the troll get it too.

Upside down is `xrandr --rotate inverted` on every connected output, and `--rotate normal` to undo.
The pointer is not rotated with the picture, so the hand moves one way and the arrow the other, as
with a monitor turned over. It is offered only where the X server can rotate (the QEMU guest's
can; Xvnc and the dummy driver cannot), a fact fixed for the agent's life. A marker file is kept
while the screen is turned, so an agent that died with it on is put right by the next one.

Backwards typing sends a Left arrow after every character typed, so the next one lands in front of
it: type "hello", read "olleh". It watches InputState.map_key (wrapped on the instance while the
effect is on, and put back by stop) and sends the arrow through XTEST with xdotool, a little after
the character itself, key lag included. Shortcuts are left alone, as map_key leaves them, and so
are the resync challenge's keys, which never reach map_key.
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import shutil
import subprocess
import tempfile
from typing import Callable, List, Optional

from ..core import Effect
from ..inputpipe import SHORTCUT_MODIFIERS, InputState
from ._util import sh

log = logging.getLogger("oos.audience")

MARKER = os.path.join(tempfile.gettempdir(), "oos-display-flip")
# "Virtual-1 connected primary 1280x720+0+0 (normal left inverted right x axis y axis) 308mm x 185mm"
OUTPUT = re.compile(r"^(\S+) connected\b[^(]*\(([^)]*)\)", re.M)
LEFT_AFTER_S = 0.015            # the arrow follows its character by this much, past any key lag


def rotatable(xrandr_q: str) -> List[str]:
    """The connected outputs that can be turned upside down, from `xrandr -q`."""
    return [name for name, can in OUTPUT.findall(xrandr_q) if "inverted" in can.split()]


def _xrandr(*args: str) -> str:
    try:
        return subprocess.run(["xrandr", *args], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def repair() -> None:
    """Turn the screen the right way up if an agent died with it upside down."""
    if not os.path.exists(MARKER):
        return
    log.warning("an earlier agent left the screen upside down: turning it back")
    for name in rotatable(_xrandr("-q")):
        _xrandr("--output", name, "--rotate", "normal")
    try:
        os.unlink(MARKER)
    except OSError:
        pass


def effects(state: InputState) -> list:
    """What build() lists. Backwards typing wherever xdotool is; Upside down only where the X
    server can rotate its screen, which it either can or cannot for as long as it runs."""
    out: list = []
    if shutil.which("xdotool"):
        out.append(ReverseTyping(state))
    if shutil.which("xrandr"):
        repair()
        if rotatable(_xrandr("-q")):
            out.append(ScreenFlip())
    return out


class ScreenFlip(Effect):
    id, name = "display.flip", "Upside down"
    description = "The whole screen turns upside down, and so does your phone."
    category, group, tier = "display", "screen-rotation", 3
    default_duration_ms = 15_000

    def __init__(self):
        self.outputs: List[str] = []

    async def start(self, params):
        outputs = rotatable(await sh("xrandr", "-q"))
        if not outputs:
            raise RuntimeError("this screen cannot be rotated")
        with open(MARKER, "w") as fh:               # before turning it: a crash right after is repaired
            fh.write("\n".join(outputs))
        self.outputs = outputs
        for name in outputs:
            await sh("xrandr", "--output", name, "--rotate", "inverted")

    async def stop(self):
        outputs, self.outputs = self.outputs, []
        for name in outputs:
            await sh("xrandr", "--output", name, "--rotate", "normal")
        if outputs:
            try:
                os.unlink(MARKER)
            except OSError:
                pass


def typed(keysym: int) -> bool:
    """A key that puts one character at the cursor: printable ASCII or Latin-1."""
    return 0x20 <= keysym <= 0x7E or 0xA0 <= keysym <= 0xFF


class ReverseTyping(Effect):
    id, name = "input.reverse_typing", "Backwards typing"
    description = "Everything typed comes out backwards, and your phone reads backwards too."
    category, group, tier = "input", "key-caret", 2
    default_duration_ms = 15_000

    def __init__(self, state: InputState):
        self.state = state
        self._wrapped: Optional[Callable[[int, bool], int]] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._tasks: set = set()

    async def start(self, params):
        if self._wrapped:
            return
        self._loop = asyncio.get_running_loop()
        inner = self.state.map_key                  # the bound method, or another wrapper

        def map_key(keysym: int, down: bool) -> int:
            shortcut = bool((self.state._raw_down - self.state._swallowed) & SHORTCUT_MODIFIERS)
            out = inner(keysym, down)
            if down and typed(out) and not shortcut:
                delay = self.state.key_delay_ms / 1000 + LEFT_AFTER_S
                self._loop.call_soon_threadsafe(self._loop.call_later, delay, self._left)
            return out

        self._inner, self._wrapped = inner, map_key
        self.state.map_key = map_key                # on the instance: the class is untouched

    def _left(self) -> None:
        if not self._wrapped:
            return                                  # stopped while this arrow was waiting
        task = self._loop.create_task(sh("xdotool", "key", "--clearmodifiers", "Left"))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def stop(self):
        wrapped, self._wrapped = self._wrapped, None
        if wrapped and self.state.__dict__.get("map_key") is wrapped:
            del self.state.__dict__["map_key"]      # back to the class's own map_key
        elif wrapped:
            log.warning("map_key was wrapped again over ours; leaving that wrapper in place")
