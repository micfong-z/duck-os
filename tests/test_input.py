#!/usr/bin/env python3
"""Checks on the input pipeline's logic (InputState and the input effects) that need no desktop.

    PYTHONPATH=agent python3 tests/test_input.py          (on any machine)
    tools/mvp is not needed; in the container: python3 /opt/oos/tests/test_input.py
"""
import asyncio
import sys

from oos_agent.effects.input import (DRIFT_ORDER, TO_DVORAK, BackspaceBetrayal, DrunkCursor, KeyShift,
                                     LayoutDrift, StaleClick)
from oos_agent.inputpipe import XK_BACKSPACE, XK_DELETE, InputState

results = []
W, H = 1280, 720


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<58} {detail}", flush=True)


def tap(state, ch):
    """Press and release one key; return what the desktop would get for the press."""
    sym = ch if isinstance(ch, int) else ord(ch)
    out = state.map_key(sym, True)
    state.map_key(sym, False)
    return out


def typed(state, text):
    return "".join(chr(tap(state, c)) for c in text)


async def keys():
    st = InputState()
    check("baseline: keys pass through", typed(st, "hello") == "hello")

    # -- backspace betrayal --
    fx = BackspaceBetrayal(st)
    await fx.start({"mode": 1})
    typed(st, "abc")
    out = tap(st, XK_BACKSPACE)
    check("echo: Backspace after 'abc' types 'c'", out == ord("c"), hex(out))
    check("echo: a second Backspace types 'c' again", tap(st, XK_BACKSPACE) == ord("c"))
    await fx.stop()
    check("undo: Backspace is Backspace", tap(st, XK_BACKSPACE) == XK_BACKSPACE)
    await fx.start({"mode": 2})
    check("forward: Backspace becomes Delete", tap(st, XK_BACKSPACE) == XK_DELETE)
    await fx.stop()
    await fx.stop()
    check("stop twice is safe, Backspace is Backspace", tap(st, XK_BACKSPACE) == XK_BACKSPACE)

    st = InputState()
    fresh = BackspaceBetrayal(st)
    await fresh.start({"mode": 1})
    check("echo with nothing typed yet leaves Backspace alone", tap(st, XK_BACKSPACE) == XK_BACKSPACE)
    await fresh.stop()

    # -- a held key never sticks when the mapping changes under it --
    st = InputState()
    shift = KeyShift(st)
    down = st.map_key(ord("a"), True)
    await shift.start({"shift": 1})
    repeat = st.map_key(ord("a"), True)                 # auto-repeat while held
    up = st.map_key(ord("a"), False)
    check("auto-repeat keeps the mapping the key went down with", down == repeat == up == ord("a"),
          f"{chr(down)} {chr(repeat)} {chr(up)}")
    check("a new press does get shifted", tap(st, "a") == ord("b"))
    await shift.stop()

    # -- layout drift --
    check("drift table: qwerty 'e' is dvorak '.'", TO_DVORAK[ord("e")] == ord("."))
    check("drift table: no key maps to itself", all(k != v for k, v in TO_DVORAK.items()))
    check("drift order starts with e, t, o", DRIFT_ORDER[:3] == ["e", "t", "o"], str(DRIFT_ORDER[:3]))
    st = InputState()
    fx = LayoutDrift(st)
    await fx.start({"every_ms": 50})
    await asyncio.sleep(0.01)
    check("drift: the first key turns at once ('e' -> '.')", typed(st, "e") == ".", repr(typed(st, "e")))
    check("drift: Shift+E turns too ('E' -> '>')", typed(st, "E") == ">", repr(typed(st, "E")))
    check("drift: keys not reached yet stay put", typed(st, "z") == "z")
    await asyncio.sleep(0.12)
    got = typed(st, "eto")
    check("drift: more keys turn over time ('eto' -> '.yr')", got == ".yr", repr(got))
    await asyncio.sleep(0.05 * len(DRIFT_ORDER) + 0.1)
    got = typed(st, "qwerty")
    check("drift: fully drifted, 'qwerty' types Dvorak", got == "',.pyf", repr(got))
    held = st.map_key(ord("t"), True)                   # held across the undo
    await fx.stop()
    check("undo: a key held across it releases as it was pressed", st.map_key(ord("t"), False) == held)
    check("undo: 'qwerty' types 'qwerty'", typed(st, "qwerty") == "qwerty")
    await fx.stop()
    check("stop twice is safe", not st.key_remap)


async def pointer():
    # -- stale click --
    st = InputState()
    fx = StaleClick(st)
    await fx.start({"age_ms": 200})
    st.map_pointer(0, 100, 100, W, H)
    await asyncio.sleep(0.3)
    moved = st.map_pointer(0, 500, 400, W, H)
    check("stale: motion stays live", moved == (0, 500, 400), str(moved))
    press = st.map_pointer(1, 500, 400, W, H)
    check("stale: the press lands where the pointer was 200 ms ago", press == (1, 100, 100), str(press))
    drag = st.map_pointer(1, 510, 410, W, H)
    check("stale: motion while held is live again", drag == (1, 510, 410), str(drag))
    await fx.stop()
    release = st.map_pointer(0, 510, 410, W, H)
    check("undo: a release lands where the hand is", release == (0, 510, 410), str(release))
    await asyncio.sleep(0.3)
    press = st.map_pointer(1, 510, 410, W, H)
    check("undo: a press lands where the hand is", press == (1, 510, 410), str(press))
    st.map_pointer(0, 510, 410, W, H)

    # -- drunk cursor --
    st = InputState()
    st.map_pointer(0, 300, 300, W, H)
    fx = DrunkCursor(st)
    await fx.start({"wobble": 2})
    t = 1000.0
    first = st.map_pointer(0, 700, 300, W, H)
    check("drunk: the pointer does not jump to the hand", first[1] == 300, str(first))
    xs = []
    for _ in range(400):                                # 4 s at 100 Hz
        t += 0.01
        ev = st.pointer_tick(t)
        if ev:
            xs.append(ev[1])
    peak = max(xs) if xs else 0
    check("drunk: it overshoots the hand", peak > 720, f"peak x {peak}")
    check("drunk: it settles on the hand", xs and xs[-1] == 700, f"last x {xs and xs[-1]}")
    check("drunk: once settled it sends nothing", st.pointer_tick(t + 0.01) is None)
    st.map_pointer(0, 100, 100, W, H)
    st.pointer_tick(t + 0.02)
    press = st.map_pointer(1, 100, 100, W, H)
    check("drunk: a click lands where the cursor is, not the hand", press[1:] != (100, 100), str(press))
    await fx.stop()
    snap = st.pointer_tick(t + 0.03)
    check("undo: the next tick puts the pointer on the hand", snap == (1, 100, 100), str(snap))
    check("undo: then nothing more", st.pointer_tick(t + 0.04) is None)
    check("undo: the pointer follows the hand directly", st.map_pointer(0, 640, 360, W, H) == (0, 640, 360))
    await fx.stop()
    check("stop twice is safe", st.pointer_tick(t + 0.05) is None)

    # -- the spring survives a starved tick --
    st = InputState()
    st.map_pointer(0, 0, 0, W, H)
    st.ptr_drunk = True
    st.map_pointer(0, 1000, 0, W, H)
    ev = st.pointer_tick(st._spring.t + 5.0)            # five seconds without a tick
    check("drunk: a starved tick moves a little, not wildly", ev is None or 0 <= ev[1] < 200, str(ev))

    await edges()

    # -- reset clears everything --
    st = InputState(key_shift=1, bksp_mode=1, ptr_stale_ms=300, ptr_drunk=True, key_remap={1: 2})
    st.reset()
    check("reset turns every input effect off",
          not (st.key_shift or st.bksp_mode or st.ptr_stale_ms or st.ptr_drunk or st.key_remap))


async def edges():
    """The drunk cursor flung at each screen edge: it overshoots past the edge, but every position
    handed to an input source stays on the screen (the VNC proxy packs them unsigned), and it still
    settles on the hand."""
    flicks = {"top": ((640, 400), (640, 10)), "left": ((640, 360), (10, 360)),
              "bottom": ((640, 300), (640, H - 10)), "right": ((640, 360), (W - 10, 360)),
              "corner": ((640, 360), (3, 3))}
    for wobble in (1, 2, 3):
        worst = []
        for edge, ((x0, y0), (x1, y1)) in flicks.items():
            st = InputState()
            st.map_pointer(0, x0, y0, W, H)
            fx = DrunkCursor(st)
            await fx.start({"wobble": wobble})
            t, sent = 1000.0, []
            for i in range(1, 5):                       # a 40 ms flick
                hand = (x0 + (x1 - x0) * i // 4, y0 + (y1 - y0) * i // 4)
                sent.append(st.map_pointer(0, *hand, W, H))
                t += 0.01
                sent.append(st.pointer_tick(t))
            for _ in range(700):                        # 7 s at 100 Hz
                t += 0.01
                sent.append(st.pointer_tick(t))
            sent = [ev for ev in sent if ev]
            off = [ev for ev in sent if not (0 <= ev[1] < W and 0 <= ev[2] < H)]
            if off:
                worst.append(f"{edge}: {off[0]}")
            if sent[-1][1:] != (x1, y1):
                worst.append(f"{edge}: settled at {sent[-1][1:]}")
            await fx.stop()
        check(f"drunk, wobble {wobble}: flung at every edge, stays on screen and settles", not worst,
              "; ".join(worst[:3]))
    # It pins at the edge while the spring is past it, then swings back.
    st = InputState()
    st.map_pointer(0, 640, 400, W, H)
    st.ptr_drunk, st.ptr_drunk_damping = True, 2.5
    t, ys = 1000.0, []
    for y in (302, 205, 107, 10):
        st.map_pointer(0, 640, y, W, H)
        t += 0.01
        st.pointer_tick(t)
    for _ in range(700):
        t += 0.01
        ev = st.pointer_tick(t)
        if ev:
            ys.append(ev[2])
    check("drunk: an overshoot past the top pins at y=0 and swings back", ys and min(ys) == 0 and ys[-1] == 10,
          f"min {min(ys) if ys else None}, last {ys[-1] if ys else None}")


def shortcuts():
    """Ctrl, Alt and Super shortcuts keep their key: Ctrl+C must never become Ctrl+D (bash exits and
    the volunteer's terminal closes) or Ctrl+J (runs the half-typed line)."""
    CTRL_L, CTRL_R, ALT_L, SUPER_L, META_L = 0xFFE3, 0xFFE4, 0xFFE9, 0xFFEB, 0xFFE7

    def key(st, sym, down=True):
        sym = sym if isinstance(sym, int) else ord(sym)
        st.observe_raw_key(sym, down)                   # as both input sources do, before map_key
        return st.map_key(sym, down)

    def chord(st, mod, ch):
        key(st, mod)
        out = key(st, ch)
        key(st, ch, False)
        key(st, mod, False)
        return out

    st = InputState(key_shift=1)
    got = {hex(m): chr(chord(st, m, "c")) for m in (CTRL_L, CTRL_R, ALT_L, SUPER_L, META_L)}
    bad = {m: out for m, out in got.items() if out != "c"}
    check("off-by-one: Ctrl/Alt/Super + c stays c", not bad, str(bad))
    check("off-by-one: c alone is still d", key(st, "c") == ord("d") and key(st, "c", False) == ord("d"))
    check("off-by-one: Shift is not a shortcut, Shift+c still shifts", chord(st, 0xFFE1, "C") == ord("D"))

    st = InputState(key_remap=dict(TO_DVORAK))
    got = "".join(chr(chord(st, CTRL_L, ch)) for ch in "cxvzwq")
    check("layout drift: Ctrl+C/X/V/Z/W/Q keep their keys", got == "cxvzwq", repr(got))
    check("layout drift: x alone still drifts", key(st, "x") == TO_DVORAK[ord("x")])
    key(st, "x", False)

    st = InputState(key_shift=1)
    key(st, CTRL_L)
    down = key(st, "c")
    key(st, CTRL_L, False)                              # Ctrl let go before the c
    check("a key pressed with Ctrl releases as it was pressed", key(st, "c", False) == down == ord("c"))

    st = InputState(key_shift=1)

    def through(sym, down=True):                        # the whole source path, intercept included
        sym = sym if isinstance(sym, int) else ord(sym)
        st.observe_raw_key(sym, down)
        return None if st.intercept(sym, down) else st.map_key(sym, down)

    st.input_blocked = True
    dropped = through(CTRL_L)                           # Ctrl pressed on the fake reboot screens
    st.input_blocked = False                            # ... and still held on the restored desktop
    out = through("c")
    through("c", False)
    check("a Ctrl the desktop never got is no shortcut: c still gives d", dropped is None and out == ord("d"),
          f"Ctrl {dropped}, c gave {chr(out) if out else out}")
    through(CTRL_L, False)

    st = InputState(bksp_mode=1)
    key(st, "a")
    key(st, "a", False)
    chord(st, CTRL_L, "c")
    check("backspace betrayal: Ctrl+Backspace stays Backspace", chord(st, CTRL_L, XK_BACKSPACE) == XK_BACKSPACE)
    check("backspace betrayal: a shortcut is not 'typed' (Backspace echoes a)",
          key(st, XK_BACKSPACE) == ord("a"))


def blocked():
    """input_blocked: everything ignored, nothing left held, the panic chord still works."""
    panics = []
    st = InputState(on_panic=lambda: panics.append(1))

    def press(sym, down=True):
        st.observe_raw_key(sym, down)
        return None if st.intercept(sym, down) else st.map_key(sym, down)

    held = press(ord("h"))                              # a key already down when the block starts
    st.input_blocked = True
    check("blocked: a new key press is dropped", press(ord("x")) is None)
    check("blocked: ... and so is its release", press(ord("x"), False) is None)
    check("blocked: a held key's auto-repeat is dropped", press(ord("h")) is None)
    check("blocked: a held key's release still goes through", press(ord("h"), False) == held)
    for sym in (0xFFE1, 0xFFE2, 0xFF1B):
        press(sym)
    check("blocked: the panic chord still fires", panics == [1])
    for sym in (0xFFE1, 0xFFE2, 0xFF1B):
        press(sym, False)

    st = InputState()
    st.map_pointer(0, 100, 100, W, H)
    st.map_pointer(1, 100, 100, W, H)                   # left button down before the block
    st.input_blocked = True
    check("blocked: motion is dropped", st.map_pointer(1, 600, 400, W, H) is None)
    rel = st.map_pointer(0, 600, 400, W, H)
    check("blocked: a held button is released where it was held", rel == (0, 100, 100), str(rel))
    check("blocked: a new click is dropped", st.map_pointer(1, 600, 400, W, H) is None)
    st.ptr_drunk = True
    st.map_pointer(0, 600, 400, W, H)
    check("blocked: the drunk cursor's tick sends nothing", st.pointer_tick(1000.0) is None)
    st.reset()
    st.pointer_tick(1000.0)
    check("reset unblocks: the pointer follows the hand", st.map_pointer(0, 640, 360, W, H) == (0, 640, 360))
    check("reset unblocks: keys arrive", tap(st, "k") == ord("k"))


def after_key():
    """InputState.after_key: keys tapped right after each typed character (Backwards typing)."""
    XK_LEFT, SHIFT = 0xFF51, 0xFFE1
    st = InputState()

    def press(sym, down=True):
        st.observe_raw_key(sym, down)
        if st.intercept(sym, down):
            return None, []
        return st.map_key(sym, down), st.take_after()

    check("after_key: off by default, nothing extra", press(ord("a"))[1] == [] and press(ord("a"), False)[1] == [])
    st.after_key = [XK_LEFT]
    out, extra = press(ord("b"))
    check("after_key: a typed character is followed by a Left tap", out == ord("b") and
          extra == [(XK_LEFT, True), (XK_LEFT, False)], str(extra))
    check("after_key: its release sends nothing extra", press(ord("b"), False)[1] == [])
    check("after_key: taken once", st.take_after() == [])
    press(SHIFT)
    out, extra = press(ord("C"))
    check("after_key: Shift is let go around the tap and held again", extra ==
          [(SHIFT, False), (XK_LEFT, True), (XK_LEFT, False), (SHIFT, True)], str(extra))
    press(ord("C"), False)
    press(SHIFT, False)
    check("after_key: Enter is not a character, nothing extra", press(0xFF0D)[1] == [])
    press(0xFF0D, False)
    press(0xFFE3)                                       # Ctrl held: a shortcut, not typing
    check("after_key: Ctrl+C gets nothing extra", press(ord("c"))[1] == [])
    press(ord("c"), False)
    press(0xFFE3, False)
    st.key_shift = 1
    out, extra = press(ord("a"))
    check("after_key: combines with Off-by-one keys", out == ord("b") and len(extra) == 2, f"{out} {extra}")
    press(ord("a"), False)
    st.reset()
    check("after_key: reset clears it", st.after_key == [] and press(ord("x"))[1] == [])
    press(ord("x"), False)


async def main():
    await keys()
    await pointer()
    shortcuts()
    blocked()
    after_key()


asyncio.run(main())
print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)
