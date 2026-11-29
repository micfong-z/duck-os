#!/usr/bin/env python3
"""End-to-end checks for audio.lag (agent/oos_agent/effects/audio.py, issue #65), fired through
the control server like any troll. Runs under tools/mvp test, like e2e.py.

Where the desktop has a PipeWire session (the VM; a test container with one), it listens: a click
played to the default output must reach that output's monitor delay_ms late, measured against a
reference click that bypasses the filter (tests/audio_lag_check.py does the measuring); after the
operator clears it the click is on time again and no filter process or sink is left; and when the
agent is killed mid-effect the filter dies with it and the agent comes back.

The browser desktop has no sound at all and no PipeWire installed, so the agent does not offer
the effect there: it checks exactly that, prints SKIP and passes. Where PipeWire is installed but
no session is running for the desktop user (the Docker VM before #68), the effect is offered, so it
checks that firing it fails at once with plugin_error, that a phone that buys it is refunded and
that nothing is left running (no filter process, no file), then prints SKIP for the listening part.

On the VM, run it as check.py runs its suite (OOS_TEST_SERVER pointing at the server).
"""
import asyncio
import glob
import os
import pwd
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, "/opt/oos/tests")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from e2e import Client, check, operator, results  # noqa: E402

import audio_lag_check as listen  # noqa: E402

EFFECT, DELAY = "audio.lag", 800
USER = pwd.getpwnam(os.environ.get("OOS_TEST_DESKTOP_USER", "demo"))
RUNTIME = f"/run/user/{USER.pw_uid}"


def has_sound():
    return os.path.exists(f"{RUNTIME}/pipewire-0") and os.path.exists(f"{RUNTIME}/pulse/native")


def ms(value):
    return "lost" if value is None else f"{value:.0f} ms"


def wait_for(pred, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.1)
    return bool(pred())


def our_files():
    return glob.glob(os.path.join(tempfile.gettempdir(), "oos-audio-lag-*"))


async def no_sound(op):
    """PipeWire installed, no session for the desktop user: refused at once, refunded, nothing
    running and nothing left behind."""
    audio = listen.effect_module()
    await op.call(t="op.reset_round")
    t0 = time.monotonic()
    code = await op.call(t="op.fire", effect=EFFECT, params={"delay_ms": DELAY}, ttl_ms=10_000)
    took = time.monotonic() - t0
    check("no sound here: firing fails at once (plugin_error)", code == "plugin_error" and took < 2.0,
          f"{code} in {took * 1000:.0f} ms")
    phone = await Client("player").open()
    try:
        before = phone.you["credits"]
        code = await phone.call(t="buy", effect=EFFECT)
        snap = await phone.until(lambda s: True)
        check("no sound here: a phone's purchase fails and is refunded",
              code == "plugin_error" and snap and snap["you"]["credits"] >= before,
              f"{code}, credits {before} -> {snap and snap['you']['credits']}")
        check("no sound here: nothing left running", snap and not snap["active"], str(snap and snap["active"]))
        check("no sound here: no filter process, no file left", not audio.leftovers() and not our_files(),
              f"{audio.leftovers()} {our_files()}")
    finally:
        await phone.close()
    print(f"SKIP  PipeWire is installed but {USER.pw_name} has no session at {RUNTIME} (the Docker VM "
          "before #68): nothing to listen to", flush=True)


# On time means far from the troll's delay (DELAY, hundreds of ms), not studio-tight: a loaded host
# (a QEMU guest provisioning beside it) measured 21 ms against the old 20 ms limit.
ON_TIME_MS = 60

async def with_sound(op):
    listen.U = USER
    listen.WORK = tempfile.mkdtemp(prefix="oos-e2e-audio-")
    os.chmod(listen.WORK, 0o755)
    audio = listen.effect_module()
    try:
        listen.make_sounds()
        sink = listen.pactl("get-default-sink")
        base, _ = listen.measure(sink)
        check("baseline: a click is on time", base is not None and abs(base) < ON_TIME_MS, ms(base))

        await op.call(t="op.reset_round")
        code = await op.call(t="op.fire", effect=EFFECT, params={"delay_ms": DELAY}, ttl_ms=30_000)
        check("fire the audio lag", code == "ok", code)
        check("one filter sink, one filter process",
              listen.sinks().count(audio.SINK) == 1 and len(audio.leftovers()) == 1,
              f"{listen.sinks()} {audio.leftovers()}")
        check("the default output is unchanged", listen.pactl("get-default-sink") == sink)
        on, trials = listen.measure(sink)
        check(f"every sound arrives {DELAY} ms late (+-40 ms)", on is not None and abs(on - DELAY) <= 40,
              f"{ms(on)} {[round(t) for t in trials]}")

        await op.clear()
        check("cleared: no filter process, no filter sink",
              wait_for(lambda: not audio.leftovers() and audio.SINK not in listen.sinks(), 3),
              f"{audio.leftovers()} {listen.sinks()}")
        off, _ = listen.measure(sink)
        check("cleared: a click is on time again", off is not None and abs(off) < ON_TIME_MS, ms(off))

        # The agent dies mid-effect: the filter must go with it.
        await op.call(t="op.reset_round")
        check("fire again", await op.call(t="op.fire", effect=EFFECT, ttl_ms=30_000) == "ok")
        check("the filter is running", wait_for(lambda: len(audio.leftovers()) == 1, 3))
        subprocess.run(["pkill", "-KILL", "-f", "python3 -m oos_agent"])
        check("agent killed: the filter dies with it",
              wait_for(lambda: not audio.leftovers() and audio.SINK not in listen.sinks(), 3),
              f"{audio.leftovers()} {listen.sinks()}")
        try:
            await op.close()
        except Exception:
            pass
        op = await operator()
        check("the agent is back online", bool(await op.until(lambda s: s["room"]["agent_online"], 20)))
        late, _ = listen.measure(sink)
        check("after the crash: a click is on time", late is not None and abs(late) < ON_TIME_MS, ms(late))
    finally:
        shutil.rmtree(listen.WORK, ignore_errors=True)
    return op


async def run():
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    if not snap:
        check("the agent is online with a menu", False)
        return
    offered = any(m["effect"] == EFFECT for m in snap["menu"])
    installed = bool(shutil.which("pipewire"))
    check(f"agent {'offers' if installed else 'does not offer'} the audio lag "
          f"(PipeWire {'installed' if installed else 'not installed'} here)", offered == installed)
    if not offered:
        await op.close()
        if installed:
            return
        print("SKIP  PipeWire is not installed here (the browser desktop has no sound), so the agent "
              "does not offer the audio lag: nothing to fire or listen to", flush=True)
        return
    if snap["room"]["held"]:
        await op.call(t="op.resume")
    await op.call(t="op.round", on=False)
    await op.call(t="op.test_mode", on=False)
    await op.clear()
    try:
        if has_sound():
            op = await with_sound(op)
        else:
            await no_sound(op)
    finally:
        try:
            await op.clear()
            await op.close()
        except Exception:
            pass


if __name__ == "__main__":
    asyncio.run(run())
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
