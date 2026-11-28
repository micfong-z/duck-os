"""Input state shared by every input source.

Two sources feed it: the RFB proxy (container desktop, where input arrives over
VNC) and the evdev grab pipeline (a real VM, where input arrives from kernel
devices). Effects only ever change the fields here, so one effect works on both.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Optional

XK_SHIFT_L, XK_SHIFT_R, XK_ESCAPE = 0xFFE1, 0xFFE2, 0xFF1B
PANIC_CHORD = frozenset({XK_SHIFT_L, XK_SHIFT_R, XK_ESCAPE})

MAX_DELAY_MS = 2000


@dataclass
class InputState:
    key_delay_ms: int = 0
    key_shift: int = 0          # Caesar shift on letters: type a, get b
    ptr_delay_ms: int = 0
    ptr_mirror: bool = False
    swap_buttons: bool = False
    on_panic: Optional[Callable[[], None]] = None
    _raw_down: set = field(default_factory=set)
    _mapped: dict = field(default_factory=dict)
    _last_release: dict = field(default_factory=dict)
    flushers: list = field(default_factory=list)   # each input source registers flush(cls)

    def reset(self) -> None:
        self.key_delay_ms = 0
        self.key_shift = 0
        self.ptr_delay_ms = 0
        self.ptr_mirror = False
        self.swap_buttons = False
        self.flush("key")
        self.flush("ptr")

    def flush(self, cls: str) -> None:
        """Deliver everything still queued for this class now, in order. This is the
        exact undo of a delay: afterwards nothing is held back and new input is prompt."""
        self._last_release.pop(cls, None)
        for flusher in self.flushers:
            flusher(cls)

    # -- keys -------------------------------------------------------------
    def observe_raw_key(self, keysym: int, down: bool) -> None:
        """Called with the true key before any transform, so the panic chord
        (both Shift keys + Esc) works however scrambled the output is."""
        if down:
            self._raw_down.add(keysym)
            if PANIC_CHORD <= self._raw_down and self.on_panic:
                self.on_panic()
        else:
            self._raw_down.discard(keysym)

    def map_key(self, keysym: int, down: bool) -> int:
        """A key keeps the mapping it had when it went down, so toggling an
        effect while a key is held can never leave a key stuck."""
        if not down:
            return self._mapped.pop(keysym, keysym)
        out = keysym
        if self.key_shift:
            if 0x61 <= keysym <= 0x7A:
                out = 0x61 + (keysym - 0x61 + self.key_shift) % 26
            elif 0x41 <= keysym <= 0x5A:
                out = 0x41 + (keysym - 0x41 + self.key_shift) % 26
        self._mapped[keysym] = out
        return out

    # -- pointer ----------------------------------------------------------
    def map_pointer(self, mask: int, x: int, y: int, width: int, height: int):
        if self.ptr_mirror:
            x, y = width - 1 - x, height - 1 - y
        if self.swap_buttons:
            left, right = mask & 1, (mask >> 2) & 1
            mask = (mask & ~0b101) | (right) | (left << 2)
        return mask, max(0, min(width - 1, x)), max(0, min(height - 1, y))

    # -- timing -----------------------------------------------------------
    def release_time(self, cls: str, delay_ms: int) -> float:
        """Monotonic time at which the next event of this class may be sent.
        Never earlier than the previous one, so lowering a delay cannot
        reorder events that are already queued."""
        delay = max(0, min(MAX_DELAY_MS, delay_ms)) / 1000.0
        at = max(time.monotonic() + delay, self._last_release.get(cls, 0.0) + 1e-5)
        self._last_release[cls] = at
        return at
