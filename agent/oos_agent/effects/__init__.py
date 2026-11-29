"""The effects, one module per family. Each effect is reversible: stop() restores exactly
what start() changed.

To add an effect: subclass Effect in the module for its family (or a new module), then add it
to that module's list in build() below. The manifest, the phone menu, the operator panel and the
price all follow from the class attributes."""
from __future__ import annotations

from ..inputpipe import InputState
from .audio import effects as audio_effects
from .audio_skip import effects as audio_skip_effects
from .clocks import ClockSwarm
from .color import ColorSwap
from .display import CursorLag, CursorMirror, ScreenFreeze, WindowDrift
from .input import (BackspaceBetrayal, DrunkCursor, KeyLag, KeyShift, LayoutDrift, MouseLag,
                    MouseMirror, StaleClick)
from .network import effects as network_effects
from .system import AppStutter
from .terminal import FakeRm


def build(state: InputState, screen) -> list:
    """Every effect the agent offers. Keep one line per family so two people adding effects
    in different families do not touch the same line."""
    return [
        *[KeyLag(state), KeyShift(state), MouseLag(state), MouseMirror(state), StaleClick(state),
          DrunkCursor(state), LayoutDrift(state), BackspaceBetrayal(state)],     # input.py
        *[WindowDrift(screen), ScreenFreeze(), CursorLag(), CursorMirror()],      # display.py
        *[AppStutter()],                                                          # system.py
        *network_effects(),                                                       # network.py (root VMs only)
        *[FakeRm(state)],                                                              # terminal.py
        *[ColorSwap()],                                                           # color.py
        *[ClockSwarm()],                                                          # clocks.py
        *audio_effects(),                                                         # audio.py (only where PipeWire is installed)
        *audio_skip_effects(),                                                    # audio_skip.py (only where PipeWire is installed)
    ]
