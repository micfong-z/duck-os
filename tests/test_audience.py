#!/usr/bin/env python3
"""Checks on the two audience trolls' logic that need no desktop (agent/oos_agent/effects/audience.py).

    in the container: python3 /opt/oos/tests/test_audience.py     (tools/mvp test runs it)

Upside down: which outputs xrandr says can be turned, and that it is offered only where one can.
Backwards typing: a Left arrow follows every typed character and nothing else (not a shortcut,
not an arrow or Enter, not a key release), it follows key lag, and stop() puts map_key back.
"""
import asyncio
import sys

from oos_agent.effects import audience
from oos_agent.effects.audience import ReverseTyping, ScreenFlip, rotatable
from oos_agent.effects.input import KeyShift
from oos_agent.inputpipe import InputState

results = []
XK_CONTROL_L, XK_SHIFT_L, XK_RETURN, XK_LEFT = 0xFFE3, 0xFFE1, 0xFF0D, 0xFF51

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
        check("menu: neither without xdotool and xrandr", audience.effects(InputState()) == [])
    finally:
        audience.shutil.which, audience._xrandr, audience.repair = real_which, real_xrandr, real_repair

    man = ScreenFlip().manifest()
    check("flip: tier 3, in a group of its own", man["tier"] == 3 and man["exclusive_group"] == "screen-rotation")


async def typing():
    st = InputState()
    fx = ReverseTyping(st)
    arrows = []
    fx._left = lambda: arrows.append(asyncio.get_running_loop().time())

    def press(sym, hold=()):
        """One key press and release, with these modifiers held; returns what the desktop gets."""
        sym = sym if isinstance(sym, int) else ord(sym)
        for mod in hold:
            st.observe_raw_key(mod, True)
            st.map_key(mod, True)
        st.observe_raw_key(sym, True)
        out = st.map_key(sym, True)
        st.observe_raw_key(sym, False)
        st.map_key(sym, False)
        for mod in hold:
            st.observe_raw_key(mod, False)
            st.map_key(mod, False)
        return out

    async def arrows_for(*a, **kw):
        arrows.clear()
        out = press(*a, **kw)
        await asyncio.sleep(audience.LEFT_AFTER_S + 0.06)
        return out, len(arrows)

    check("off: a key is just a key", await arrows_for("a") == (ord("a"), 0))

    await fx.start({})
    check("on: the character is unchanged, and one arrow follows", await arrows_for("a") == (ord("a"), 1))
    check("on: a capital too (Shift is not a shortcut)", await arrows_for("A", hold=(XK_SHIFT_L,)) == (ord("A"), 1))
    check("on: Space counts as a character", (await arrows_for(" "))[1] == 1)
    check("on: Enter gets no arrow", await arrows_for(XK_RETURN) == (XK_RETURN, 0))
    check("on: the volunteer's own Left gets no second one", (await arrows_for(XK_LEFT))[1] == 0)
    check("on: Ctrl+C stays a shortcut, with no arrow", await arrows_for("c", hold=(XK_CONTROL_L,)) == (ord("c"), 0))

    arrows.clear()
    for ch in "hello":
        press(ch)
    await asyncio.sleep(audience.LEFT_AFTER_S + 0.06)
    check("on: five characters, five arrows", len(arrows) == 5, str(len(arrows)))

    shift = KeyShift(st)
    await shift.start({"shift": 1})
    check("with Off-by-one keys: the shifted letter, and still one arrow", await arrows_for("a") == (ord("b"), 1))
    await shift.stop()

    st.key_delay_ms = 300
    loop = asyncio.get_running_loop()
    arrows.clear()
    t0 = loop.time()
    press("x")
    await asyncio.sleep(0.2)
    early = len(arrows)
    await asyncio.sleep(0.25)
    late = arrows[0] - t0 if arrows else None
    check("with Keyboard lag: the arrow waits for the late character", early == 0 and late is not None and late >= 0.3,
          f"{early} early, then after {late and round(late * 1000)} ms")
    st.key_delay_ms = 0

    await fx.stop()
    check("stop: map_key is the class's own again", "map_key" not in st.__dict__)
    check("stop: twice is safe", await fx.stop() is None and "map_key" not in st.__dict__)
    check("stop: no arrow after it", await arrows_for("a") == (ord("a"), 0))

    sent = []
    fx2 = ReverseTyping(st)
    real_sh = audience.sh

    async def fake_sh(*argv):
        sent.append(argv)
        return ""
    audience.sh = fake_sh
    try:
        await fx2.start({})
        press("z")
        await asyncio.sleep(audience.LEFT_AFTER_S + 0.06)
        check("the arrow is sent with the modifiers cleared (Shift+Left would select)",
              sent == [("xdotool", "key", "--clearmodifiers", "Left")], str(sent))
        sent.clear()
        press("z")
        await fx2.stop()
        await asyncio.sleep(audience.LEFT_AFTER_S + 0.06)
        check("an arrow still waiting when the effect stops is never sent", sent == [], str(sent))
    finally:
        audience.sh = real_sh

    man = ReverseTyping(st).manifest()
    check("typing: tier 2, in a group of its own", man["tier"] == 2 and man["exclusive_group"] == "key-caret")


def main():
    flip()
    asyncio.run(typing())
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
