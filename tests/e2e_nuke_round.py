#!/usr/bin/env python3
"""End-to-end checks for the fake rm -rf during a round (issue #70). Runs inside the desktop
container under tools/mvp test, like e2e.py, and reuses its helpers.

In a round every troll is asked to stay on for 10 minutes, but the rm -rf only for its own 55 s: it
ends itself once its show is over, and the limit is a backstop. While its show plays, a phone's Re-sync
and the volunteer's F9 are refused (busy), cost nothing and end nothing, the feed says why, and the
colour swap stays paused. Once the joke has closed, the rm -rf has gone from the room by itself (before
its 55 s limit could end it), the colour swap is back on screen, F9 targets the newest troll on screen
(not the rm -rf), and a phone's Re-sync ends the oldest one, which the volunteer sees go.
"""
import asyncio
import subprocess
import sys
import time

sys.path.insert(0, "/opt/oos/tests")
from e2e import Client, GNOME, Rfb, check, keylog_window, operator, results, shell_state  # noqa: E402

XK_F9, XK_SPACE = 0xFFC6, 0x20
NUKE, SWAP, LAG = "terminal.fake_rm", "display.color_swap", "input.key_lag"


def picom():
    if GNOME:           # no picom there: the shell recolours the screen, and its extension says if it is
        return ["shell"] if (shell_state() or {}).get("color_turns") else []
    return subprocess.run(["pgrep", "-f", "picom .*oos-shader-"], capture_output=True, text=True).stdout.split()


def wait_for(predicate, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.2)
    return False


def entry(snap, effect):
    return next((a for a in (snap or {}).get("active", []) if a["effect"] == effect), {})


def challenge(snap):
    return (snap or {}).get("room", {}).get("challenge") or {}


async def reopen(*clients):
    """The long watch below does not read every socket, so the server may have dropped them."""
    for c in clients:
        try:
            await c.close()
        except Exception:
            pass


async def run():
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    if not snap:
        check("agent online", False)
        return
    names = {m["effect"]: m["name"] for m in snap["menu"]}
    if not {NUKE, SWAP, LAG} <= set(names):
        print(f"SKIP  this desktop does not offer {sorted({NUKE, SWAP, LAG} - set(names))}", flush=True)
        await op.close()
        return "skip"
    if snap["room"]["held"]:
        await op.call(t="op.resume")
    await op.call(t="op.round", on=False)
    await op.call(t="op.test_mode", on=False)
    await op.clear()
    await op.call(t="op.reset_round")
    phone = None
    try:
        await op.call(t="op.config", round_step_s=120)   # no escalation lands during this test
        keylog_window()
        rfb = Rfb()
        check("start a round", await op.call(t="op.round", on=True) == "ok")
        check("colour swap on", await op.call(t="op.fire", effect=SWAP) == "ok" and wait_for(lambda: len(picom()) == 1, 6))
        check("keyboard lag on", await op.call(t="op.fire", effect=LAG) == "ok")
        phone = await Client("player").open()

        t0 = time.monotonic()
        check("fire rm -rf / in the round", await op.call(t="op.fire", effect=NUKE) == "ok",
              f"acked after {time.monotonic() - t0:.1f} s")
        fired = time.monotonic()
        snap = await op.until(lambda s: entry(s, SWAP).get("paused") is True, 3)
        left = entry(snap, NUKE).get("remaining_ms", 0)
        check("  ... asked for its own 55 s, not the round's 10 min", 45_000 <= left <= 55_000, f"{left // 1000} s")
        check("  ... the colour swap pauses (picom gone), still on in the room", snap is not None
              and wait_for(lambda: not picom(), 3), str(picom()))

        # Before the crash (input is blocked during it): F9 and a phone's Re-sync.
        seen = max((f["n"] for f in (op.snap or {}).get("feed", [])), default=0)
        said = lambda s: any(f["n"] > seen and "has the screen" in f["text"] for f in s["feed"])   # noqa: E731
        rfb.tap(XK_F9)
        snap = await op.until(lambda s: challenge(s).get("state") == "running" or said(s), 3.0)
        check("mid-show: F9 reaches the server and starts no challenge", snap is not None
              and challenge(snap).get("state") != "running", str(challenge(snap)))
        check("  ... the feed says why", snap is not None and said(snap),
              str([f["text"] for f in (snap or {}).get("feed", [])][-3:]))
        code = await op.call(t="op.challenge")
        check("mid-show: nor does the operator's challenge button (busy)", code == "busy", code)
        await phone.until(lambda s: False, max(0.0, fired + 3.5 - time.monotonic()))    # past MIN_ON_S
        before = (phone.snap or {}).get("you", {}).get("credits", 0)
        code = await phone.call(t="fix")
        check("mid-show: a phone's Re-sync is refused (busy)", code == "busy", code)
        snap = await phone.until(lambda s: True, 1.0) or phone.snap
        check("  ... it costs nothing", snap["you"]["credits"] >= before, f"{before} -> {snap['you']['credits']}")
        check("  ... and ends nothing", {SWAP, LAG, NUKE} <= {a["effect"] for a in snap["active"]},
              str([a["effect"] for a in snap["active"]]))

        # The show runs about 41 s; then the rm -rf must leave by itself.
        snap = await op.until(lambda s: not entry(s, NUKE), 55)
        gone = time.monotonic() - fired
        await reopen(phone, op)
        op, phone = await operator(), await Client("player").open()
        # Its time limit would end it at 55 s, so leaving well before that is the show ending itself.
        check("after the joke, the rm -rf has left the room by itself", snap is not None and gone < 53, f"after {gone:.0f} s")
        snap = await op.until(lambda s: True, 1.0) or op.snap
        check("  ... the round is still on, with no troll left paused", snap["room"]["round"]["on"]
              and not any(a.get("paused") for a in snap["active"]), str(snap["active"]))
        check("  ... and the colour swap is back on screen", wait_for(lambda: len(picom()) == 1, 5), str(picom()))

        # F9 now: the newest troll on screen, which a pass removes.
        await op.call(t="op.reset_round")
        rfb.tap(XK_F9)
        snap = await op.until(lambda s: challenge(s).get("state") == "running"
                              and challenge(s).get("first_beat_in_ms") is not None, 4)
        got = time.monotonic()
        ch = challenge(snap)
        check("F9 targets the newest troll on screen, not the rm -rf", ch.get("target") == names[LAG],
              str(ch.get("target")))
        if ch:
            beat0 = got + ch["first_beat_in_ms"] / 1000
            for i in range(ch["beats"]):
                await asyncio.sleep(max(0.0, beat0 + i * ch["interval_ms"] / 1000 - time.monotonic()))
                rfb.tap(XK_SPACE)
            snap = await op.until(lambda s: challenge(s).get("state") in ("passed", "failed", "lost"), 10)
            check("  ... tapping on the beat passes", challenge(snap).get("state") == "passed",
                  f"{challenge(snap).get('state')} {challenge(snap).get('score')}/{challenge(snap).get('beats')}")
            snap = await op.until(lambda s: not entry(s, LAG), 4)
            check("  ... and removes that troll", snap is not None)

        await phone.until(lambda s: True, 0.5)
        code = await phone.call(t="fix")
        snap = await op.until(lambda s: not entry(s, SWAP), 4)
        check("a phone's Re-sync now ends the oldest troll on screen", code == "ok" and snap is not None, code)
        check("  ... and the volunteer sees the colours come back (picom gone)", wait_for(lambda: not picom(), 4),
              str(picom()))
    finally:
        await reopen(op)
        op = await operator()
        await op.call(t="op.round", on=False)
        await op.clear()
        await op.call(t="op.config", round_step_s=30)
        await op.call(t="op.reset_round")
        await op.close()
        if phone is not None:
            await reopen(phone)


if __name__ == "__main__":
    try:
        if asyncio.run(run()) == "skip":
            sys.exit(0)
    finally:
        subprocess.run(["pkill", "-f", "tests/keylog.py"])
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
