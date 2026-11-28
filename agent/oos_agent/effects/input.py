"""Input effects. Owner: Effects 1 (device level).

Every effect here only sets fields on the shared InputState, so it works with any
input source: the VNC proxy in the container harness, or the kernel backend in the VM."""
from __future__ import annotations

from ..core import Effect, Param
from ..inputpipe import InputState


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
