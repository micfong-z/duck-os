#!/usr/bin/env python3
"""Checks on the two audience trolls' logic that need no desktop (agent/oos_agent/effects/audience.py).

    in the container: python3 /opt/oos/tests/test_audience.py     (tools/mvp test runs it)

Upside down: which outputs xrandr says can be turned, and that it is offered only where one can.
Backwards typing: the effect switches InputState.after_key on and off (the hook's own checks are in
tests/test_input.py).
"""
import asyncio
import sys

from oos_agent.effects import audience
from oos_agent.effects.audience import ReverseTyping, ScreenFlip, rotatable
from oos_agent.effects.input import KeyShift
from oos_agent.inputpipe import InputState

results = []
XK_RETURN, XK_LEFT = 0xFF0D, 0xFF51

QEMU = """Screen 0: minimum 320 x 200, current 1280 x 720, maximum 16384 x 16384
Virtual-1 connected primary 1280x720+0+0 (normal left inverted right x axis y axis) 308mm x 185mm
   1280x720      59.86*+
Virtual-2 disconnected (normal left inverted right x axis y axis)
"""
XVNC = """Screen 0: minimum 32 x 32, current 1280 x 720, maximum 32768 x 32768
VNC-0 connected primary 1280x720+0+0 0mm x 0mm
   1280x720      60.00*+
"""
TURNED = "Virtual-1 connected primary 1280x720+0+0 inverted (normal left inverted right x axis y axis) 308mm x 185mm\n"


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<62} {detail}", flush=True)


def flip():
    check("flip: the QEMU guest's output can be turned", rotatable(QEMU) == ["Virtual-1"], str(rotatable(QEMU)))
    check("flip: Xvnc's cannot", rotatable(XVNC) == [], str(rotatable(XVNC)))
    check("flip: an output already upside down still counts", rotatable(TURNED) == ["Virtual-1"])
    check("flip: no X server, nothing to turn", rotatable("") == [])

    real_which, real_xrandr, real_repair = audience.shutil.which, audience._xrandr, audience.repair
    try:
        audience.repair = lambda: None
        audience.shutil.which = lambda name: "/usr/bin/" + name
        audience._xrandr = lambda *a: QEMU
        ids = [fx.id for fx in audience.effects(InputState())]
        check("menu: both where the screen can turn", ids == ["input.reverse_typing", "display.flip"], str(ids))
        audience._xrandr = lambda *a: XVNC
        ids = [fx.id for fx in audience.effects(InputState())]
        check("menu: only Backwards typing where it cannot", ids == ["input.reverse_typing"], str(ids))
        audience.shutil.which = lambda name: None
        ids = [fx.id for fx in audience.effects(InputState())]
        check("menu: only Backwards typing without xrandr", ids == ["input.reverse_typing"], str(ids))
    finally:
        audience.shutil.which, audience._xrandr, audience.repair = real_which, real_xrandr, real_repair

    man = ScreenFlip().manifest()
    check("flip: tier 3, in a group of its own", man["tier"] == 3 and man["exclusive_group"] == "screen-rotation")


async def typing():
    """The hook itself (InputState.after_key) is checked in tests/test_input.py; here, that the
    effect switches it on and off."""
    st = InputState()
    fx = ReverseTyping(st)

    def press(sym):
        st.observe_raw_key(sym, True)
        out, extra = st.map_key(sym, True), st.take_after()
        st.observe_raw_key(sym, False)
        st.map_key(sym, False)
        return out, extra

    left = [(XK_LEFT, True), (XK_LEFT, False)]
    check("off: a key is just a key", press(ord("a")) == (ord("a"), []))
    await fx.start({})
    check("on: the character is unchanged, and a Left tap follows it", press(ord("a")) == (ord("a"), left))
    check("on: Enter gets no arrow", press(XK_RETURN) == (XK_RETURN, []))

    shift = KeyShift(st)
    await shift.start({"shift": 1})
    check("with Off-by-one keys: the shifted letter, and still one arrow", press(ord("a")) == (ord("b"), left))
    await shift.stop()

    await fx.stop()
    check("stop: no arrow after it", press(ord("a")) == (ord("a"), []))
    check("stop: twice is safe", await fx.stop() is None and st.after_key == [])

    await fx.start({})
    st.reset()                                           # what STOP ALL and the panic chord do
    check("reset (STOP ALL, panic) switches it off too", press(ord("a")) == (ord("a"), []))

    man = ReverseTyping(st).manifest()
    check("typing: tier 2, in a group of its own", man["tier"] == 2 and man["exclusive_group"] == "key-caret")


def main():
    flip()
    asyncio.run(typing())
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
