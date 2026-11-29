"""Kernel input backend: the input source for a real VM. Owner: Effects 1 (kkabir-b).

It grabs every keyboard and pointer the kernel has (so nothing reaches the desktop
directly), passes each event through InputState exactly as the VNC proxy does, and
re-emits the result through two /dev/uinput devices, "oos-keyboard" and "oos-pointer".
Needs root (or access to /dev/input/event* and /dev/uinput).

InputState speaks X keysyms, so keys are translated: a keycode becomes the keysym its
key carries on a US layout without Shift, and the troll's answer is turned back into a
keycode. Shift itself passes through untouched, so Shift+E under layout drift gives
Dvorak's '>' as a real Dvorak keyboard would. Pointers become one absolute position
in screen pixels, whether they report absolute (tablet) or relative (mouse) motion.

If this process dies, the kernel releases the grabs and the real devices work again.
"""
from __future__ import annotations

import asyncio
import collections
import logging
import time
from typing import Callable, Tuple

import evdev
from evdev import AbsInfo, UInput
from evdev import ecodes as E

from .inputpipe import InputState

log = logging.getLogger("oos.evdev")
TICK_S = 0.01
OUT_MAX = 32767                 # the uinput pointer's absolute range
UNKNOWN = 0x1000000             # keysym for a key with no entry: UNKNOWN + keycode, passed through

KEYSYM = {getattr(E, f"KEY_{c.upper()}"): ord(c) for c in "abcdefghijklmnopqrstuvwxyz0123456789"}
KEYSYM.update({
    E.KEY_MINUS: ord("-"), E.KEY_EQUAL: ord("="), E.KEY_LEFTBRACE: ord("["), E.KEY_RIGHTBRACE: ord("]"),
    E.KEY_SEMICOLON: ord(";"), E.KEY_APOSTROPHE: ord("'"), E.KEY_GRAVE: ord("`"), E.KEY_BACKSLASH: ord("\\"),
    E.KEY_COMMA: ord(","), E.KEY_DOT: ord("."), E.KEY_SLASH: ord("/"), E.KEY_SPACE: 0x20,
    E.KEY_BACKSPACE: 0xFF08, E.KEY_TAB: 0xFF09, E.KEY_ENTER: 0xFF0D, E.KEY_ESC: 0xFF1B, E.KEY_DELETE: 0xFFFF,
    E.KEY_LEFTSHIFT: 0xFFE1, E.KEY_RIGHTSHIFT: 0xFFE2, E.KEY_F9: 0xFFC6,
    # Named so InputState sees a shortcut held (Ctrl+C must stay Ctrl+C); they pass through unchanged.
    E.KEY_LEFTCTRL: 0xFFE3, E.KEY_RIGHTCTRL: 0xFFE4, E.KEY_LEFTALT: 0xFFE9, E.KEY_RIGHTALT: 0xFFEA,
    E.KEY_LEFTMETA: 0xFFEB, E.KEY_RIGHTMETA: 0xFFEC,
    # Named so effects can send them (InputState.after_key); typed, they pass through unchanged.
    E.KEY_HOME: 0xFF50, E.KEY_LEFT: 0xFF51, E.KEY_UP: 0xFF52, E.KEY_RIGHT: 0xFF53, E.KEY_DOWN: 0xFF54,
    E.KEY_END: 0xFF57,
})
KEYCODE = {sym: code for code, sym in KEYSYM.items()}
BUTTONS = {E.BTN_LEFT: 1, E.BTN_MIDDLE: 2, E.BTN_RIGHT: 4}


def to_keysym(code: int) -> int:
    return KEYSYM.get(code, UNKNOWN + code)


def to_keycode(sym: int, fallback: int) -> int:
    if sym in KEYCODE:
        return KEYCODE[sym]
    if sym >= UNKNOWN:
        return sym - UNKNOWN
    if 0x41 <= sym <= 0x5A:                      # an upper-case letter: same key (Shift is the user's)
        return KEYCODE.get(sym + 0x20, fallback)
    return fallback


def is_keyboard(caps: dict) -> bool:
    return E.KEY_A in caps.get(E.EV_KEY, [])


def is_pointer(caps: dict) -> bool:
    keys = caps.get(E.EV_KEY, [])
    axes = [a[0] if isinstance(a, tuple) else a for a in caps.get(E.EV_ABS, [])]
    return E.BTN_LEFT in keys and (E.ABS_X in axes or E.REL_X in caps.get(E.EV_REL, []))


class EvdevPipe:
    def __init__(self, state: InputState, geometry: Callable[[], Tuple[int, int]]):
        self.state, self.geometry = state, geometry
        self._pending: dict = {}
        self.hand = [0.0, 0.0]                  # where the hand has the pointer, in pixels
        self.held = 0                            # true button mask
        self.out_mask = 0                        # button mask last written to uinput
        self.devices = []
        state.flushers.append(self.flush)

    # -- output ------------------------------------------------------------
    def _open_outputs(self) -> None:
        keys = [c for c in range(1, 249)]
        self.kbd = UInput({E.EV_KEY: keys}, name="oos-keyboard")
        self.ptr = UInput({
            E.EV_KEY: list(BUTTONS),
            E.EV_ABS: [(E.ABS_X, AbsInfo(0, 0, OUT_MAX, 0, 0, 0)), (E.ABS_Y, AbsInfo(0, 0, OUT_MAX, 0, 0, 0))],
            E.EV_REL: [E.REL_WHEEL, E.REL_HWHEEL],
        }, name="oos-pointer")

    def _emit(self, cls: str, send: Callable[[], None], delay_ms: int) -> None:
        loop = asyncio.get_running_loop()
        at = self.state.release_time(cls, delay_ms)
        queue = self._pending.setdefault(cls, collections.deque())
        item = [None, send]

        def fire() -> None:
            if queue and queue[0] is item:
                queue.popleft()
            send()

        item[0] = loop.call_at(loop.time() + max(0.0, at - time.monotonic()), fire)
        queue.append(item)

    def flush(self, cls: str) -> None:
        queue = self._pending.get(cls)
        while queue:
            handle, send = queue.popleft()
            handle.cancel()
            send()

    def _write_key(self, code: int, value: int) -> None:
        self.kbd.write(E.EV_KEY, code, value)
        self.kbd.syn()

    def _write_pointer(self, mask: int, x: int, y: int) -> None:
        width, height = self.geometry()
        x, y = max(0, min(width - 1, x)), max(0, min(height - 1, y))     # never outside the axis range
        self.ptr.write(E.EV_ABS, E.ABS_X, round(x * OUT_MAX / max(1, width - 1)))
        self.ptr.write(E.EV_ABS, E.ABS_Y, round(y * OUT_MAX / max(1, height - 1)))
        for btn, bit in BUTTONS.items():
            if (mask ^ self.out_mask) & bit:
                self.ptr.write(E.EV_KEY, btn, 1 if mask & bit else 0)
        self.out_mask = mask
        self.ptr.syn()

    def _write_wheel(self, code: int, value: int) -> None:
        self.ptr.write(E.EV_REL, code, value)
        self.ptr.syn()

    # -- input -------------------------------------------------------------
    def _key(self, code: int, value: int) -> None:
        if value == 2:                           # kernel auto-repeat: X makes its own
            return
        down = value == 1
        sym = to_keysym(code)
        self.state.observe_raw_key(sym, down)
        if self.state.intercept(sym, down):
            return
        out = to_keycode(self.state.map_key(sym, down), code)
        self._emit("key", lambda: self._write_key(out, value), self.state.key_delay_ms)
        for extra, extra_down in self.state.take_after():        # same queue, so never ahead of the key
            extra_code = KEYCODE.get(extra)
            if extra_code is not None:
                self._emit("key", lambda c=extra_code, v=int(extra_down): self._write_key(c, v),
                           self.state.key_delay_ms)

    def _pointer(self) -> None:
        width, height = self.geometry()
        out = self.state.map_pointer(self.held, round(self.hand[0]), round(self.hand[1]), width, height)
        if out is not None:
            self._emit("ptr", lambda: self._write_pointer(*out), self.state.ptr_delay_ms)

    @staticmethod
    def _guarded(handle, *args) -> None:
        """Run one event through InputState. If that fails the event is dropped, but the device's read
        loop goes on: a dead loop would leave the volunteer's keyboard or mouse grabbed and silent."""
        try:
            handle(*args)
        except Exception:
            log.exception("dropped an input event that failed")

    async def _read(self, dev) -> None:
        absinfo = {code: info for code, info in dev.capabilities(absinfo=True).get(E.EV_ABS, [])}
        moved = False
        try:
            async for ev in dev.async_read_loop():
                if ev.type == E.EV_KEY and ev.code in BUTTONS:
                    bit = BUTTONS[ev.code]
                    self.held = (self.held | bit) if ev.value else (self.held & ~bit)
                    moved = True
                elif ev.type == E.EV_KEY:
                    self._guarded(self._key, ev.code, ev.value)
                elif ev.type == E.EV_ABS and ev.code in (E.ABS_X, E.ABS_Y):
                    info = absinfo[ev.code]
                    size = self.geometry()[0 if ev.code == E.ABS_X else 1]
                    span = max(1, info.max - info.min)
                    self.hand[0 if ev.code == E.ABS_X else 1] = (ev.value - info.min) * (size - 1) / span
                    moved = True
                elif ev.type == E.EV_REL and ev.code in (E.REL_X, E.REL_Y):
                    axis = 0 if ev.code == E.REL_X else 1
                    size = self.geometry()[axis]
                    self.hand[axis] = max(0.0, min(size - 1.0, self.hand[axis] + ev.value))
                    moved = True
                elif ev.type == E.EV_REL and ev.code in (E.REL_WHEEL, E.REL_HWHEEL):
                    if self.state.input_blocked:     # the fake crash and reboot ignore the wheel too
                        continue
                    code, value = ev.code, ev.value
                    self._emit("ptr", lambda c=code, v=value: self._write_wheel(c, v), self.state.ptr_delay_ms)
                elif ev.type == E.EV_SYN and moved:
                    moved = False
                    self._guarded(self._pointer)
        except OSError as exc:
            log.warning("%s went away: %s", dev.name, exc)

    async def _tick(self) -> None:
        while True:
            await asyncio.sleep(TICK_S)
            try:                        # one bad tick must never stop the ticker for good
                ev = self.state.pointer_tick()
                if ev:
                    self._emit("ptr", lambda ev=ev: self._write_pointer(*ev), self.state.ptr_delay_ms)
            except Exception:
                log.exception("pointer tick failed; ticking on")

    def _seed_hand(self) -> None:
        """Start the hand where an absolute pointer already is. An absolute device only reports an
        axis when it changes, so without this the first move after an agent restart would pair the
        new value of one axis with 0 for the other and pin the pointer to an edge."""
        width, height = self.geometry()
        for dev in self.devices:
            axes = dict(dev.capabilities(absinfo=True).get(E.EV_ABS, []))
            if E.ABS_X not in axes or E.ABS_Y not in axes:
                continue
            spots = []
            for code, size in ((E.ABS_X, width), (E.ABS_Y, height)):
                info = dev.absinfo(code)
                spots.append((info.value - info.min) * (size - 1) / max(1, info.max - info.min))
            if any(spots):                       # a device that has reported a position
                self.hand = spots
                log.info("pointer starts at %d,%d (from %s)", spots[0], spots[1], dev.name)
                return
        self.hand = [(width - 1) / 2, (height - 1) / 2]

    async def serve(self) -> None:
        self._open_outputs()
        ours = {"oos-keyboard", "oos-pointer"}
        for path in evdev.list_devices():
            dev = evdev.InputDevice(path)
            caps = dev.capabilities()
            if dev.name in ours or not (is_keyboard(caps) or is_pointer(caps)):
                continue
            dev.grab()
            self.devices.append(dev)
            log.info("grabbed %s (%s)", dev.path, dev.name)
        if not self.devices:
            log.warning("no keyboard or pointer to grab")
        self._seed_hand()
        tasks = [asyncio.create_task(self._read(d)) for d in self.devices] + [asyncio.create_task(self._tick())]
        try:
            await asyncio.gather(*tasks)
        finally:
            for task in tasks:
                task.cancel()
            self.flush("key")
            self.flush("ptr")
            for dev in self.devices:
                try:
                    dev.ungrab()
                except OSError:
                    pass
            self.kbd.close()
            self.ptr.close()
