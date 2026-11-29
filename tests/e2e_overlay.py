#!/usr/bin/env python3
"""Checks for the overlay layer (agent/oos_agent/overlay.py) and the effects built on it.
Runs inside the desktop container, like e2e.py, and reuses its helpers:

    docker compose -p oos-mvp exec -T -e OOS_OPERATOR_TOKEN=... desktop python3 /opt/oos/tests/e2e_overlay.py

Every check observes the desktop:
  * screen freeze: a live clock is cropped out of the screen twice; frozen means the two crops
    are byte-identical, and a key typed meanwhile still reaches the window underneath;
  * fake cursor: the pixels the VNC stream delivers (what a viewer sees) show the arrow where the
    effect puts it and nothing where the hidden real pointer is.

The cursor checks assume the default layout, like e2e.py: the empty desktop is black at
(1000, 150), (900, 250), (200, 650) and (1079, 69).
"""
import asyncio
import hashlib
import subprocess
import sys
import time

sys.path.insert(0, "/opt/oos/tests")
from e2e import (ENV, GNOME, Rfb, check, find_window, keylog_window, operator, results, tap, x)  # noqa: E402

CLOCK = (380, 300, 220, 40)          # where the test clock goes: x, y, w, h


def crop(x0, y0, w, h):
    """What X shows in a rectangle right now, as a hash of its pixels."""
    png = subprocess.run(["import", "-window", "root", "-crop", f"{w}x{h}+{x0}+{y0}", "rgb:-"],
                         env=ENV, capture_output=True).stdout
    return hashlib.sha1(png).hexdigest() if png else ""


def clock_window():
    wid = find_window("oos-test-clock")
    if wid:
        return wid
    x0, y0, w, h = CLOCK
    subprocess.Popen(["runuser", "-u", "demo", "--", "env", "DISPLAY=:1", "xclock", "-digital",
                      "-strftime", "%H:%M:%S", "-update", "1", "-title", "oos-test-clock",
                      "-geometry", f"{w}x{h}+{x0}+{y0}"],
                     start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        time.sleep(0.1)
        wid = find_window("oos-test-clock")
        if wid:
            return wid
    return ""


def clock_ticks():
    """Does the clock's spot on screen change over 1.3 s? The crop is generous (title bar and
    border included), because window managers disagree about where a framed window "is"."""
    x0, y0, w, h = CLOCK
    spot = (x0 - 10, y0 - 10, w + 20, h + 70)
    a = crop(*spot)
    time.sleep(1.3)
    b = crop(*spot)
    return bool(a and b) and a != b


async def settle(op, rfb):
    """Start from a clean desktop whatever ran before: no round, no test mode, no effect, and a key
    typed now arrives promptly. Retries for a while, because an effect left by an earlier test file
    can still be on its way out."""
    await op.call(t="op.round", on=False)
    await op.call(t="op.test_mode", on=False)
    dt = None
    for _ in range(10):
        await op.clear()
        dt, _sym = tap(rfb, "z")
        if dt is not None and dt < 0.2:
            return True, dt
        time.sleep(1)
    return False, dt


async def freeze_checks(op, rfb):
    keylog = keylog_window()
    ok, dt = await settle(op, rfb)
    check("baseline: keys arrive promptly (nothing left on)", ok, f"last key after {dt and dt * 1000:.0f} ms")
    if not clock_window():
        check("test clock started", False)
        return
    x("xdotool", "windowactivate", "--sync", keylog)          # keys go to the key log...
    x("xdotool", "windowraise", find_window("oos-test-clock"))  # ...while the clock stays in view
    time.sleep(0.5)
    check("baseline: the clock ticks on screen", clock_ticks())

    check("fire frozen screen", await op.call(t="op.fire", effect="display.freeze", ttl_ms=10000) == "ok")
    time.sleep(0.3)
    check("a freeze layer is mapped", find_window("oos-freeze") != "")
    check("frozen: the clock stops on screen", not clock_ticks())
    dt, sym = tap(rfb, "f")
    check("frozen: a key still reaches the window underneath", sym == "f" and dt is not None and dt < 0.2,
          f"{sym!r} after {dt and dt * 1000:.0f} ms")

    await op.clear()
    time.sleep(0.3)
    check("undo: the freeze layer is gone", find_window("oos-freeze") == "")
    check("undo: the clock ticks again", clock_ticks())


async def cursor_checks(op, rfb):
    a, b = (1000, 150), (900, 250)       # empty black desktop

    def lit(p):
        return rfb.lit_pixels(p[0] - 2, p[1] - 2)[0]

    if GNOME:
        # GNOME's desktop is a wallpaper with windows elsewhere, not black: count the pixels that
        # differ from the same spot read now, with the pointer parked away from all of them.
        rfb.pointer(640, 700)
        time.sleep(0.4)
        base = {}
        for spot in (a, b, (200, 650), (rfb.width - 1 - 200, rfb.height - 1 - 650)):
            rfb.lit_pixels(spot[0] - 2, spot[1] - 2)
            base[spot] = rfb.last

        def lit(p):                                      # noqa: F811
            return rfb.changed_pixels(p[0] - 2, p[1] - 2, base[p])[0]

    rfb.pointer(*a)
    time.sleep(0.4)
    check("baseline: the real pointer is painted", lit(a) > 10 and lit(b) == 0, f"{lit(a)} at the pointer, {lit(b)} elsewhere")

    check("fire lagging cursor", await op.call(t="op.fire", effect="display.cursor_lag", ttl_ms=15000) == "ok")
    time.sleep(1.0)
    sprite = find_window("oos-cursor")
    check("a cursor sprite is mapped", sprite != "")
    check("lag: the arrow has caught up with a still hand", lit(a) > 10, f"{lit(a)} lit pixels")
    rfb.pointer(*b)
    time.sleep(0.15)
    behind, at_hand = lit(a), lit(b)
    check("lag: just after a move the arrow is still behind", behind > 10 and at_hand == 0,
          f"{behind} lit at the old spot, {at_hand} at the hand (real pointer must be hidden)")
    time.sleep(1.0)
    check("lag: the arrow arrives later", lit(b) > 10 and lit(a) == 0, f"{lit(b)} at the hand, {lit(a)} at the old spot")
    await op.clear()
    time.sleep(0.3)
    check("undo: the sprite is gone", find_window("oos-cursor") == "")
    check("undo: the real pointer is painted again", lit(b) > 10, f"{lit(b)} lit pixels")

    # Two spots that are each other's opposite point (flipped left-right and up-down) and are
    # both empty black desktop in the default layout: bottom left and top right.
    hand = (200, 650)
    a = (rfb.width - 1 - hand[0], rfb.height - 1 - hand[1])
    rfb.pointer(*hand)
    time.sleep(0.3)
    check("baseline: the mirror spot is dark", lit(a) == 0 and lit(hand) > 10, f"{lit(a)} at the mirror spot, {lit(hand)} at the hand")
    check("fire wrong-side cursor", await op.call(t="op.fire", effect="display.cursor_mirror", ttl_ms=10000) == "ok")
    time.sleep(0.4)
    check("mirror: arrow at the opposite point, nothing at the hand", lit(a) > 10 and lit(hand) == 0,
          f"{lit(a)} at the mirrored spot, {lit(hand)} at the hand")
    await op.clear()
    time.sleep(0.3)
    check("undo: the real pointer is back at the hand", lit(hand) > 10 and lit(a) == 0,
          f"{lit(hand)} at the hand, {lit(a)} at the mirrored spot")


async def run():
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    ids = {m["effect"] for m in snap["menu"]} if snap else set()
    check("agent offers the overlay effects", {"display.freeze", "display.cursor_lag", "display.cursor_mirror"} <= ids)
    if not snap:
        return
    if snap["room"]["held"]:
        await op.call(t="op.resume")
    await op.call(t="op.reset_round")        # clear cooldowns left by earlier runs
    await op.clear()
    rfb = Rfb()
    try:
        await freeze_checks(op, rfb)
        await cursor_checks(op, rfb)
    finally:
        await op.clear()
        await op.close()


if __name__ == "__main__":
    try:
        asyncio.run(run())
    finally:
        subprocess.run(["pkill", "-f", "tests/keylog.py"])
        subprocess.run(["pkill", "-f", "oos-test-clock"])
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
