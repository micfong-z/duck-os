"""Input effects. Owner: Effects 1 (device level).

Every effect here only sets fields on the shared InputState, so it works with any
input source: the VNC proxy in the container harness, or the kernel backend in the VM."""
from __future__ import annotations

import asyncio
from typing import Optional

from ..core import Effect, Param
from ..inputpipe import BKSP_OFF, InputState

# The same physical keys on a US QWERTY and a US Dvorak layout, unshifted and shifted.
QWERTY = "-=qwertyuiop[]asdfghjkl;'zxcvbnm,./" + '_+QWERTYUIOP{}ASDFGHJKL:"ZXCVBNM<>?'
DVORAK = "[]',.pyfgcrl/=aoeuidhtns-;qjkxbmwvz" + '{}"<>PYFGCRL?+AOEUIDHTNS_:QJKXBMWVZ'
assert len(QWERTY) == len(DVORAK) == 70
TO_DVORAK = {ord(q): ord(d) for q, d in zip(QWERTY, DVORAK) if q != d}
# The order keys turn Dvorak in: the most-typed letters first, so the drift is felt at once.
DRIFT_ORDER = [c for c in "etoinsrhldcupfwygbvkxjqz" + ",.;'/[]-=" if ord(c) in TO_DVORAK]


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


class StaleClick(Effect):
    id, name = "input.stale_click", "Stale click"
    description = "Clicks land where the pointer was a moment ago."
    category, group, tier = "input", "ptr-path", 2
    params = {"age_ms": Param(150, 1000, 400, "ms")}

    def __init__(self, state: InputState):
        self.state = state

    async def start(self, params):
        self.state.ptr_stale_ms = params["age_ms"]

    async def stop(self):
        self.state.ptr_stale_ms = 0


class DrunkCursor(Effect):
    id, name = "input.drunk_cursor", "Drunk cursor"
    description = "The pointer chases your hand on a rubber band: it overshoots and wobbles."
    category, group, tier = "input", "ptr-path", 3
    params = {"wobble": Param(1, 3, 2)}
    default_duration_ms, cooldown_ms = 10_000, 40_000
    DAMPING = {1: 8.0, 2: 4.0, 3: 2.5}      # less damping, more wobble

    def __init__(self, state: InputState):
        self.state = state

    async def start(self, params):
        self.state.ptr_drunk_damping = self.DAMPING[params["wobble"]]
        self.state.ptr_drunk = True

    async def stop(self):
        # The input source's next pointer tick puts the pointer back on the hand.
        self.state.ptr_drunk = False


class LayoutDrift(Effect):
    id, name = "input.layout_drift", "Layout drift"
    description = "The keyboard turns Dvorak one key at a time."
    category, group, tier = "input", "key-map", 3
    params = {"every_ms": Param(400, 5000, 1000, "ms")}
    default_duration_ms, cooldown_ms = 12_000, 40_000

    def __init__(self, state: InputState):
        self.state = state
        self._task: Optional[asyncio.Task] = None

    async def start(self, params):
        self.state.key_remap = {}
        self._task = asyncio.create_task(self._drift(params["every_ms"] / 1000))

    async def _drift(self, every: float):
        for ch in DRIFT_ORDER:
            pair = {ord(ch): TO_DVORAK[ord(ch)]}
            upper = ord(QWERTY[QWERTY.index(ch) + 35])          # the same key with Shift
            if upper in TO_DVORAK:
                pair[upper] = TO_DVORAK[upper]
            self.state.key_remap = {**self.state.key_remap, **pair}
            await asyncio.sleep(every)

    async def stop(self):
        if self._task:
            self._task.cancel()
            self._task = None
        self.state.key_remap = {}


class BackspaceBetrayal(Effect):
    id, name = "input.backspace_betrayal", "Backspace betrayal"
    description = "Backspace types the last letter again instead of deleting it."
    category, group, tier = "input", "key-bksp", 2
    params = {"mode": Param(1, 2, 1)}       # 1: retype the last character, 2: delete forward

    def __init__(self, state: InputState):
        self.state = state

    async def start(self, params):
        self.state.bksp_mode = params["mode"]

    async def stop(self):
        self.state.bksp_mode = BKSP_OFF
