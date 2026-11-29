"""Input state shared by every input source.

Two sources feed it: the RFB proxy (container desktop, where input arrives over
VNC) and the evdev grab pipeline (a real VM, where input arrives from kernel
devices). Effects only ever change the fields here, so one effect works on both.

What a source must do:
  * for every key: observe_raw_key() with the true key; drop the key if intercept() says
    so (the resync challenge's keys, or input_blocked); otherwise send map_key()'s result;
  * for every pointer event: send map_pointer()'s result, unless it is None (input_blocked);
  * about every 10 ms: call pointer_tick() and send the pointer event it returns, if any.
    Effects with motion of their own (the drunk cursor) produce events between the
    real ones, and the tick is how they get out;
  * register a flush(cls) in flushers, which sends everything still queued for that class.
"""
from __future__ import annotations

import collections
import math
import time
from dataclasses import dataclass, field
from typing import Callable, Optional, Tuple

XK_SHIFT_L, XK_SHIFT_R, XK_ESCAPE = 0xFFE1, 0xFFE2, 0xFF1B
XK_BACKSPACE, XK_DELETE = 0xFF08, 0xFFFF
PANIC_CHORD = frozenset({XK_SHIFT_L, XK_SHIFT_R, XK_ESCAPE})
# Control, Meta, Alt and Super, left and right. While one is held a key is a shortcut, not typing.
SHORTCUT_MODIFIERS = frozenset({0xFFE3, 0xFFE4, 0xFFE7, 0xFFE8, 0xFFE9, 0xFFEA, 0xFFEB, 0xFFEC})

MAX_DELAY_MS = 2000
PTR_HISTORY_S = 2.0

BKSP_OFF, BKSP_ECHO, BKSP_FORWARD = 0, 1, 2


class Spring:
    """An under-damped spring between the hand (target) and the cursor (pos), in pixels.
    Linear, so it behaves the same at any screen size."""

    def __init__(self, x: float, y: float, now: float, k: float = 60.0, c: float = 4.0):
        self.k, self.c = k, c
        self.x, self.y = x, y
        self.tx, self.ty = x, y
        self.vx = self.vy = 0.0
        self.t = now

    def step(self, now: float) -> None:
        # A tick starved for longer than 50 ms must not make the integrator jump.
        dt, self.t = min(max(now - self.t, 0.0), 0.05), now
        self.vx += (self.k * (self.tx - self.x) - self.c * self.vx) * dt
        self.vy += (self.k * (self.ty - self.y) - self.c * self.vy) * dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        if math.hypot(self.vx, self.vy) < 15 and math.hypot(self.tx - self.x, self.ty - self.y) < 1.5:
            self.x, self.y, self.vx, self.vy = self.tx, self.ty, 0.0, 0.0     # settled

    def pos(self) -> Tuple[int, int]:
        return round(self.x), round(self.y)


@dataclass
class InputState:
    key_delay_ms: int = 0
    key_shift: int = 0          # Caesar shift on letters: type a, get b
    key_remap: dict = field(default_factory=dict)   # keysym -> keysym (layout drift)
    bksp_mode: int = BKSP_OFF   # Backspace betrayal: echo the last character, or delete forward
    ptr_delay_ms: int = 0
    ptr_mirror: bool = False
    swap_buttons: bool = False
    ptr_stale_ms: int = 0       # a click lands where the pointer was this long ago
    ptr_drunk: bool = False     # the pointer follows the hand on a spring
    ptr_drunk_damping: float = 4.0
    # Everything the volunteer does is ignored (a fake reboot, a frozen machine). The panic chord
    # still works: it is read from raw keys before this applies. Releases of keys and buttons
    # already down still go through, so nothing is left held.
    input_blocked: bool = False
    # Keysyms tapped right after every typed character, through the same path and queue as the
    # character itself, so they can never overtake it (Backwards typing sets [XK_Left]).
    after_key: list = field(default_factory=list)
    on_panic: Optional[Callable[[], None]] = None
    interceptor: Optional[Callable[[int, bool], bool]] = None   # returns True to take a key press
    _swallowed: set = field(default_factory=set)
    _raw_down: set = field(default_factory=set)
    _mapped: dict = field(default_factory=dict)
    _last_release: dict = field(default_factory=dict)
    _last_char: int = 0
    _after: list = field(default_factory=list)      # (keysym, down) for the source to send next
    _ptr_hist: collections.deque = field(default_factory=collections.deque)   # (t, x, y), true positions
    _ptr_mask: int = 0
    _ptr_out: Optional[Tuple[int, int]] = None      # the last position handed to a source
    _spring: Optional[Spring] = None
    _screen: Tuple[int, int] = (1 << 16, 1 << 16)  # the last width and height a source gave
    flushers: list = field(default_factory=list)   # each input source registers flush(cls)

    def reset(self) -> None:
        self.key_delay_ms = 0
        self.key_shift = 0
        self.key_remap = {}
        self.bksp_mode = BKSP_OFF
        self.after_key = []
        self._after = []
        self.ptr_delay_ms = 0
        self.ptr_mirror = False
        self.swap_buttons = False
        self.ptr_stale_ms = 0
        self.ptr_drunk = False                      # the next pointer_tick puts the pointer back on the hand
        self.input_blocked = False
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

    def intercept(self, keysym: int, down: bool) -> bool:
        """True if the source must drop this key: the interceptor took its press. Only
        presses are offered, only once per press (auto-repeat is dropped with it), and a
        release is dropped only if its press was, so no key is ever left down."""
        if not down:
            if keysym in self._swallowed:
                self._swallowed.discard(keysym)
                return True
            return False
        if keysym in self._swallowed:
            return True
        if self.input_blocked:
            if keysym not in self._mapped:          # its release is dropped too
                self._swallowed.add(keysym)
            return True                             # (a held key's repeats are dropped; its release is not)
        if keysym in self._mapped:                  # held since before: the desktop owns it
            return False
        if self.interceptor and self.interceptor(keysym, True):
            self._swallowed.add(keysym)
            return True
        return False

    def map_key(self, keysym: int, down: bool) -> int:
        """A key keeps the mapping it had when it went down, so toggling an
        effect while a key is held can never leave a key stuck. That includes
        auto-repeat: a repeated press of a held key keeps its first mapping."""
        self._after = []
        if not down:
            return self._mapped.pop(keysym, keysym)
        if keysym in self._mapped:
            return self._mapped[keysym]
        if (self._raw_down - self._swallowed) & SHORTCUT_MODIFIERS:
            # A shortcut, not typing: it keeps its key. Ctrl+C turned into Ctrl+D would end the
            # volunteer's shell and close their terminal; Ctrl+X into Ctrl+Q would quit the app.
            # Only a modifier the desktop got counts: one pressed under input_blocked never reached it.
            self._mapped[keysym] = keysym
            return keysym
        out = self.key_remap.get(keysym, keysym)
        if self.key_shift:
            if 0x61 <= out <= 0x7A:
                out = 0x61 + (out - 0x61 + self.key_shift) % 26
            elif 0x41 <= out <= 0x5A:
                out = 0x41 + (out - 0x41 + self.key_shift) % 26
        if keysym == XK_BACKSPACE:
            if self.bksp_mode == BKSP_ECHO and self._last_char:
                out = self._last_char
            elif self.bksp_mode == BKSP_FORWARD:
                out = XK_DELETE
        if 0x20 <= out <= 0x7E:
            self._last_char = out
            if self.after_key:
                # Shift is let go around the taps (Shift+Left would select), then held again.
                shifts = [v for v in self._mapped.values() if v in (XK_SHIFT_L, XK_SHIFT_R)]
                self._after = ([(s, False) for s in shifts]
                               + [ev for sym in self.after_key for ev in ((sym, True), (sym, False))]
                               + [(s, True) for s in shifts])
        self._mapped[keysym] = out
        return out

    def take_after(self) -> list:
        """The (keysym, down) events to send right after the key map_key just mapped, in order,
        through the same queue as that key. Empty unless after_key is set and a character was typed."""
        out, self._after = self._after, []
        return out

    # -- pointer ----------------------------------------------------------
    def map_pointer(self, mask: int, x: int, y: int, width: int, height: int):
        """(mask, x, y) to send, or None to send nothing (input is blocked)."""
        if self.input_blocked:
            released = self._ptr_mask & ~mask
            if not released or self._ptr_out is None:
                return None
            self._ptr_mask &= ~released             # let go of what was held, where it was held
            return (self._ptr_mask, *self._ptr_out)
        if self.ptr_mirror:
            x, y = width - 1 - x, height - 1 - y
        if self.swap_buttons:
            left, right = mask & 1, (mask >> 2) & 1
            mask = (mask & ~0b101) | (right) | (left << 2)
        self._screen = (width, height)
        x, y = self._on_screen(x, y)
        now = time.monotonic()
        self._remember(now, x, y)
        if self.ptr_drunk:
            if self._spring is None:
                sx, sy = self._ptr_out or (x, y)
                self._spring = Spring(sx, sy, now, c=self.ptr_drunk_damping)
            self._spring.tx, self._spring.ty = x, y
            x, y = self._on_screen(*self._spring.pos())
        elif self.ptr_stale_ms and mask != self._ptr_mask:
            # Motion stays live; a press or release lands where the pointer was a moment ago.
            x, y = self._position_at(now - self.ptr_stale_ms / 1000)
        self._ptr_mask = mask
        self._ptr_out = (x, y)
        return mask, x, y

    def pointer_tick(self, now: Optional[float] = None):
        """Motion the hand did not make. Returns (mask, x, y) to send, or None."""
        spring = self._spring
        if spring is None or self.input_blocked:
            return None
        if not self.ptr_drunk:
            # The effect has ended: put the pointer back on the hand, once.
            self._spring = None
            self._ptr_out = (round(spring.tx), round(spring.ty))
            return (self._ptr_mask, *self._ptr_out)
        # The spring itself may swing past an edge; what is sent stops at it (and the VNC proxy can
        # only send positions from 0 up).
        before = self._on_screen(*spring.pos())
        spring.step(time.monotonic() if now is None else now)
        after = self._on_screen(*spring.pos())
        if after == before:
            return None
        self._ptr_out = after
        return (self._ptr_mask, *after)

    def _on_screen(self, x: int, y: int) -> Tuple[int, int]:
        width, height = self._screen
        return max(0, min(width - 1, x)), max(0, min(height - 1, y))

    def _remember(self, now: float, x: int, y: int) -> None:
        hist = self._ptr_hist
        hist.append((now, x, y))
        while len(hist) > 1 and hist[0][0] < now - PTR_HISTORY_S:
            hist.popleft()

    def _position_at(self, when: float) -> Tuple[int, int]:
        """Where the hand had the pointer at `when` (the oldest known position if earlier)."""
        best = self._ptr_hist[0]
        for entry in self._ptr_hist:
            if entry[0] > when:
                break
            best = entry
        return best[1], best[2]

    # -- timing -----------------------------------------------------------
    def release_time(self, cls: str, delay_ms: int) -> float:
        """Monotonic time at which the next event of this class may be sent.
        Never earlier than the previous one, so lowering a delay cannot
        reorder events that are already queued."""
        delay = max(0, min(MAX_DELAY_MS, delay_ms)) / 1000.0
        at = max(time.monotonic() + delay, self._last_release.get(cls, 0.0) + 1e-5)
        self._last_release[cls] = at
        return at
