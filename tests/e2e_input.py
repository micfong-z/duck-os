#!/usr/bin/env python3
"""End-to-end checks for the first-wave input effects, observed on the desktop.
Runs inside the desktop container, like tests/e2e.py, whose helpers it reuses:

    docker compose --env-file .mvp.env exec -T -e OOS_OPERATOR_TOKEN=... desktop python3 /opt/oos/tests/e2e_input.py

Keys go in through the agent's VNC proxy and are read back from the logging window;
pointer positions are read back from the X server.
"""
import asyncio
import subprocess
import sys
import time

sys.path.insert(0, "/opt/oos/tests")
from e2e import Rfb, keylog_window, log_lines, operator, pointer_at  # noqa: E402

XK_BACKSPACE = 0xFF08
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<52} {detail}", flush=True)


def tap(rfb, key, timeout=2.0):
    """Type one key (a character or a keysym); return the keysym name that arrived."""
    sym = ord(key) if isinstance(key, str) else key
    before = len(log_lines())
    rfb.tap(sym)
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        lines = log_lines()
        if len(lines) > before:
            return lines[before].split(" ", 2)[1]
        time.sleep(0.005)
    return None


def wait_pointer(want, timeout=1.0):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        if pointer_at() == want:
            return True
        time.sleep(0.01)
    return False


async def run():
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    ids = {e["effect"] for e in (snap or {}).get("menu", [])}
    new = {"input.stale_click", "input.drunk_cursor", "input.layout_drift", "input.backspace_betrayal"}
    check("the four new effects are in the menu", new <= ids, f"missing {sorted(new - ids)}")
    if snap and snap["room"]["held"]:
        await op.call(t="op.resume")
    await op.call(t="op.reset_round")
    await op.clear()
    keylog_window()
    rfb = Rfb()

    # --- backspace betrayal -------------------------------------------------
    check("fire backspace betrayal", await op.call(t="op.fire", effect="input.backspace_betrayal") == "ok")
    tap(rfb, "x")
    got = tap(rfb, XK_BACKSPACE)
    check("Backspace after 'x' types 'x' again", got == "x", f"got {got!r}")
    await op.clear()
    got = tap(rfb, XK_BACKSPACE)
    check("undo: Backspace is Backspace", got == "BackSpace", f"got {got!r}")
    await op.call(t="op.reset_round")
    check("fire backspace betrayal, delete-forward mode",
          await op.call(t="op.fire", effect="input.backspace_betrayal", params={"mode": 2}) == "ok")
    got = tap(rfb, XK_BACKSPACE)
    check("Backspace arrives as Delete", got == "Delete", f"got {got!r}")
    await op.clear()

    # --- layout drift -------------------------------------------------------
    check("fire layout drift", await op.call(t="op.fire", effect="input.layout_drift", params={"every_ms": 400}) == "ok")
    await asyncio.sleep(0.2)
    got = tap(rfb, "e")
    check("typing e produces . (the first key has turned)", got == "period", f"got {got!r}")
    got = tap(rfb, "z")
    check("a key not reached yet is unchanged", got == "z", f"got {got!r}")
    await asyncio.sleep(0.6)
    got = tap(rfb, "t")
    check("a second key has turned by now (t -> y)", got == "y", f"got {got!r}")
    await op.clear()
    got = (tap(rfb, "e"), tap(rfb, "t"))
    check("undo: e and t are e and t", got == ("e", "t"), f"got {got!r}")

    # --- stale click --------------------------------------------------------
    # Clicks land on empty desktop below the logging window; nothing there reacts to a left click.
    await op.call(t="op.reset_round")
    check("fire stale click", await op.call(t="op.fire", effect="input.stale_click", params={"age_ms": 400}) == "ok")
    rfb.pointer(200, 450)
    time.sleep(0.6)
    rfb.pointer(700, 500)
    check("motion is live", wait_pointer((700, 500)), str(pointer_at()))
    rfb.pointer(700, 500, mask=1)
    landed = wait_pointer((200, 450), 0.5)
    check("the press lands where the pointer was 400 ms ago", landed, str(pointer_at()))
    rfb.pointer(700, 500, mask=0)
    rfb.pointer(710, 505)
    check("the next motion is live again", wait_pointer((710, 505)), str(pointer_at()))
    await op.clear()
    rfb.pointer(300, 450)
    time.sleep(0.6)
    rfb.pointer(720, 510)
    rfb.pointer(720, 510, mask=1)
    rfb.pointer(720, 510, mask=0)
    time.sleep(0.2)
    check("undo: a click lands where the hand is", pointer_at() == (720, 510), str(pointer_at()))

    # --- drunk cursor -------------------------------------------------------
    await op.call(t="op.reset_round")
    rfb.pointer(300, 500)
    wait_pointer((300, 500))
    check("fire drunk cursor", await op.call(t="op.fire", effect="input.drunk_cursor") == "ok")
    rfb.pointer(700, 500)
    xs, t0 = [], time.monotonic()
    while time.monotonic() - t0 < 3.5:
        xs.append(pointer_at()[0])
        time.sleep(0.01)
    check("the pointer overshoots the hand", max(xs) > 715, f"peak x {max(xs)}")
    check("it swings back below the hand", any(x < 695 for x in xs[xs.index(max(xs)):]), f"min after peak {min(xs[xs.index(max(xs)):])}")
    check("it settles on the hand", wait_pointer((700, 500), 1.5), str(pointer_at()))
    rfb.pointer(400, 500)
    time.sleep(0.15)
    mid = pointer_at()
    await op.clear()
    check("undo: the pointer snaps back to the hand", wait_pointer((400, 500), 0.5), f"{mid} then {pointer_at()}")
    rfb.pointer(450, 520)
    check("undo: the pointer follows the hand directly", wait_pointer((450, 520), 0.3), str(pointer_at()))

    await op.call(t="op.reset_round")
    await op.close()


if __name__ == "__main__":
    asyncio.run(run())
    subprocess.run(["pkill", "-f", "tests/keylog.py"])
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
