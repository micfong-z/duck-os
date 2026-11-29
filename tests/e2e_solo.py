#!/usr/bin/env python3
"""Checks that the fake rm -rf has the screen to itself (Effect.solo in agent/oos_agent/core.py).
Runs inside the desktop container under tools/mvp test, like e2e.py, and reuses its helpers.

With the colour swap (picom) and the frozen screen (an overlay window) on, the rm -rf fires: both
must vanish while it plays and stay on in the room. Buying anything during the scare is refused
(busy), from a phone and from the operator. Once the joke has closed, both run again and new
purchases work.
Test mode keeps the other trolls on for longer than the scare's 41 s. The rm -rf itself ends once its
joke is over (issue #70), even in test mode.
"""
import asyncio
import subprocess
import sys
import time

sys.path.insert(0, "/opt/oos/tests")
from e2e import ENV, GNOME, Client, check, find_window, keylog_window, operator, results, shell_state  # noqa: E402


def picom():
    if GNOME:           # no picom there: the shell recolours the screen, and its extension says if it is
        return ["shell"] if (shell_state() or {}).get("color_turns") else []
    return subprocess.run(["pgrep", "-f", "picom .*oos-shader-"], capture_output=True, text=True).stdout.split()


def frozen():
    return find_window("^oos-freeze$") != ""


def wait_for(predicate, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.2)
    return False


def front_name():
    return subprocess.run(["xdotool", "getactivewindow", "getwindowname"], env=ENV,
                          capture_output=True, text=True).stdout.strip()


async def run():
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    if not snap:
        check("agent online", False)
        return
    if snap["room"]["held"]:
        await op.call(t="op.resume")
    await op.call(t="op.round", on=False)
    await op.clear()
    await op.call(t="op.reset_round")
    phone = await Client("player").open()
    try:
        keylog_window()
        check("test mode on (the others outlast the scare)", await op.call(t="op.test_mode", on=True) == "ok")
        check("colour swap on", await op.call(t="op.fire", effect="display.color_swap") == "ok"
              and wait_for(lambda: len(picom()) == 1, 6))
        check("frozen screen on", await op.call(t="op.fire", effect="display.freeze") == "ok"
              and wait_for(frozen, 3))

        check("fire rm -rf /", await op.call(t="op.fire", effect="terminal.fake_rm") == "ok")
        check("while it plays, the colour swap is paused (picom gone)", wait_for(lambda: not picom(), 3), str(picom()))
        check("while it plays, the frozen screen is paused (overlay gone)", wait_for(lambda: not frozen(), 3))
        snap = await op.until(lambda s: True, 1.0) or op.snap
        names = {a["effect"] for a in snap["active"]}
        check("...but both are still on in the room", {"display.color_swap", "display.freeze"} <= names, str(names))
        flags = {a["effect"]: a.get("paused") for a in snap["active"]}
        check("...shown to the room as paused (the rm -rf itself not)", flags.get("display.color_swap") is True
              and flags.get("display.freeze") is True and flags.get("terminal.fake_rm") is False, str(flags))

        time.sleep(4)
        code = await phone.call(t="buy", effect="input.key_lag")
        check("during the scare a phone cannot buy anything (busy)", code == "busy", code)
        code = await op.call(t="op.fire", effect="input.key_lag")
        check("...nor can the operator fire anything", code == "busy", code)
        check("...and the colour swap stays paused", not picom())

        # The scare runs about 41 s; the rest come back once its joke terminal has closed.
        back = wait_for(lambda: len(picom()) == 1, 55)
        for c in (op, phone):                           # the long wait may have dropped both sockets
            try:
                await c.close()
            except Exception:
                pass
        op, phone = await operator(), await Client("player").open()
        check("after the joke: the colour swap is back", back)
        check("after the joke: the frozen screen is back", wait_for(frozen, 3))
        check("after the joke: the keyboard is back where it was", wait_for(lambda: front_name() == "oos-keylog", 3),
              front_name())
        snap = await op.until(lambda s: True, 1.0) or op.snap
        for a in snap["active"]:                        # make room under the server's own cap
            if a["effect"] == "display.freeze":
                await op.call(t="op.disable", activation=a["activation"])
        code = await phone.call(t="buy", effect="input.key_lag")
        check("after the joke: a phone can buy again", code == "ok", code)
        snap = await op.until(lambda s: any(a["effect"] == "input.key_lag" for a in s["active"]), 3) or op.snap
        names = {a["effect"] for a in snap["active"]}
        check("the colour swap and the new purchase are on; the rm -rf has ended",
              {"display.color_swap", "input.key_lag"} <= names and "terminal.fake_rm" not in names, str(names))
    finally:
        try:
            await op.close()
        except Exception:
            pass
        op = await operator()                          # the long wait above may have dropped the socket
        await op.clear()
        await op.call(t="op.test_mode", on=False)
        await op.call(t="op.reset_round")
        check("stop: picom gone, nothing frozen", wait_for(lambda: not picom() and not frozen(), 5))
        await op.close()
        await phone.close()


if __name__ == "__main__":
    try:
        asyncio.run(run())
    finally:
        subprocess.run(["pkill", "-f", "tests/keylog.py"])
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
