#!/usr/bin/env python3
"""Input trolls must never break the desktop itself. Runs inside the desktop container under
tools/mvp test, like e2e.py, and reuses its helpers. Everything goes through the agent's VNC proxy,
the path a browser uses; keys are read back from the logging window, the pointer from X.

  * The drunk cursor flung at the top and left edges overshoots past them. The VNC connection must
    survive that (the proxy once crashed packing a negative position, and dropped the viewer on
    every move after), the pointer must pin at the edge, and the next drunk cursor must work too.
  * Off-by-one keys and layout drift leave shortcuts alone: Ctrl+C stays Ctrl+C (as Ctrl+D it ends
    the volunteer's shell and closes their terminal), while plain typing is still trolled.
"""
import asyncio
import subprocess
import sys
import time

sys.path.insert(0, "/opt/oos/tests")
from e2e import Rfb, check, keylog_window, log_lines, operator, pointer_at, results  # noqa: E402

XK_CONTROL_L, XK_ALT_L = 0xFFE3, 0xFFE9


def arrived(before, n=1, timeout=2.0):
    """The keysym names of the next n keys the logging window gets."""
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        lines = log_lines()
        if len(lines) >= before + n:
            return [line.split(" ", 2)[1] for line in lines[before:before + n]]
        time.sleep(0.005)
    return [line.split(" ", 2)[1] for line in log_lines()[before:]]


def typed(rfb, ch):
    before = len(log_lines())
    try:
        rfb.tap(ord(ch))
    except OSError:                          # the proxy dropped the connection
        return None
    got = arrived(before)
    return got[0] if got else None


def chord(rfb, mod, ch):
    """Hold a modifier, tap a key, let go. Returns what the key arrived as."""
    before = len(log_lines())
    try:
        rfb.key(mod, True)
        rfb.tap(ord(ch))
        rfb.key(mod, False)
    except OSError:
        return None
    got = arrived(before, 2)                 # the modifier's own press, then the key
    return got[1] if len(got) > 1 else None


def alive(rfb, want, timeout):
    """Send the hand to `want` on this connection and wait for the pointer to settle there."""
    try:
        rfb.pointer(*want)
    except OSError:
        return False
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        if pointer_at() == want:
            return True
        time.sleep(0.02)
    return False


def flick(rfb, start, end, sample_s=1.5):
    """A fast 40 ms move from start to end; returns the pointer positions X had meanwhile."""
    try:
        rfb.pointer(*start)
        time.sleep(0.6)
        for i in range(1, 5):
            rfb.pointer(start[0] + (end[0] - start[0]) * i // 4, start[1] + (end[1] - start[1]) * i // 4)
            time.sleep(0.01)
    except OSError:
        return []
    seen, t0 = [], time.monotonic()
    while time.monotonic() - t0 < sample_s:
        seen.append(pointer_at())
        time.sleep(0.005)
    return seen


async def run():
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    check("agent online", snap is not None)
    if not snap:
        return
    if snap["room"]["held"]:
        await op.call(t="op.resume")
    await op.call(t="op.reset_round")
    await op.clear()
    keylog_window()
    rfb = Rfb()
    try:
        # --- drunk cursor at the edges --------------------------------------------------------
        check("fire drunk cursor, most wobble",
              await op.call(t="op.fire", effect="input.drunk_cursor", params={"wobble": 3}, ttl_ms=20000) == "ok")
        seen = flick(rfb, (640, 400), (640, 10))
        ys = [p[1] for p in seen if p[1] >= 0]
        check("top: the pointer pins at the top edge", ys and min(ys) == 0, f"min y {min(ys) if ys else None}")
        check("top: the same connection still moves the pointer", alive(rfb, (640, 360), 8), str(pointer_at()))
        seen = flick(rfb, (640, 360), (10, 360))
        xs = [p[0] for p in seen if p[0] >= 0]
        check("left: the pointer pins at the left edge", xs and min(xs) == 0, f"min x {min(xs) if xs else None}")
        check("left: the same connection still moves the pointer", alive(rfb, (400, 360), 8), str(pointer_at()))
        check("and a key typed on it arrives", typed(rfb, "a") == "a")
        await op.clear()
        check("undo: the pointer follows the hand directly", alive(rfb, (500, 300), 1.0), str(pointer_at()))
        await op.call(t="op.reset_round")
        check("fire drunk cursor again",
              await op.call(t="op.fire", effect="input.drunk_cursor", ttl_ms=10000) == "ok")
        rfb2 = Rfb()                                     # a viewer that reconnects, as the page does
        check("again: a fresh connection works with it on", alive(rfb2, (700, 400), 8), str(pointer_at()))
        await op.clear()
        keylog_window()

        # --- shortcuts ---------------------------------------------------------------------------
        rfb = Rfb()                                      # whatever happened to the connection above
        check("fire off-by-one keys", await op.call(t="op.fire", effect="input.key_shift") == "ok")
        check("off-by-one: c alone types d", typed(rfb, "c") == "d")
        got = chord(rfb, XK_CONTROL_L, "c")
        check("off-by-one: Ctrl+C arrives as Ctrl+C", got == "c", f"got {got!r}")
        got = chord(rfb, XK_ALT_L, "x")
        check("off-by-one: Alt+X arrives as Alt+X", got == "x", f"got {got!r}")
        check("off-by-one: typing after the shortcut is trolled again", typed(rfb, "c") == "d")
        await op.clear()
        check("fire layout drift", await op.call(t="op.fire", effect="input.layout_drift",
                                                 params={"every_ms": 400}) == "ok")
        time.sleep(0.2)
        check("drift: e alone types .", typed(rfb, "e") == "period")
        got = chord(rfb, XK_CONTROL_L, "e")
        check("drift: Ctrl+E arrives as Ctrl+E", got == "e", f"got {got!r}")
        await op.clear()
    finally:
        await op.clear()
        await op.close()


if __name__ == "__main__":
    asyncio.run(run())
    subprocess.run(["pkill", "-f", "tests/keylog.py"])
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
