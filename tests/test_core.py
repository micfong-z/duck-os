#!/usr/bin/env python3
"""Checks on the agent's safety core that need no desktop. Run by tools/mvp test."""
import asyncio
import sys

from oos_agent.core import Effect, Runtime

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<46} {detail}", flush=True)


class Dummy(Effect):
    id, name = "x.dummy", "Dummy"

    async def start(self, params):
        pass

    async def stop(self):
        pass


class Running(Effect):
    """Records whether it is running, so a check can see a stop path reach it."""
    def __init__(self, id):
        self.id, self.name, self.running = id, id, False

    async def start(self, params):
        self.running = True

    async def stop(self):
        self.running = False


async def duplicate_activation():
    # A restarted control server once reused activation ids: the agent replaced a live activation with
    # the new one, and the old effect ran on outside every stop path (STOP ALL, panic, dead-man, TTL).
    old, new = Running("x.old"), Running("x.new")
    rt = Runtime([old, new])
    await rt.enable("x.old", activation="a_1")
    ack = await rt.enable("x.new", activation="a_1")
    check("an activation id already running is refused", not ack["ok"] and ack.get("code") == "duplicate_activation", str(ack))
    check("  ... nothing new starts, the running one stays tracked", not new.running and rt.active["a_1"].effect is old)
    await rt.stop_all("test")
    check("  ... and STOP ALL still reaches it", not old.running and not rt.active)


def emit_never_raises():
    # Issue #110: effects tell the server things through core.emit (the joke). It must never delay or
    # break a show: no link yet, a link that raises, or a bad event all return quietly.
    from oos_agent import core
    saved = core.EMIT
    try:
        core.EMIT = None
        ok = True
        try:
            core.emit({"kind": "joke", "ms": 4000})
            Dummy().emit({"kind": "joke", "ms": 4000})
        except Exception:
            ok = False
        check("core.emit with no link set never raises", ok)
        got = []
        core.EMIT = got.append
        ev = {"kind": "joke", "ms": 4000}
        Dummy().emit(ev)
        check("Effect.emit hands the event to the link (a copy)", got == [ev] and got[0] is not ev, str(got))

        def broken(_ev):
            raise RuntimeError("queue gone")
        core.EMIT = broken
        ok = True
        try:
            core.emit({"kind": "joke"})
            core.emit(None)
        except Exception:
            ok = False
        check("core.emit with a broken link never raises", ok)
    finally:
        core.EMIT = saved


async def main():
    emit_never_raises()
    await duplicate_activation()
    hour = 3_600_000
    # An agent started without OOS_ALLOW_TEST_MODE=1: the server cannot lift time limits.
    rt = Runtime([Dummy()])
    ack = await rt.set_test_mode(True)
    check("test mode is refused unless the agent allows it", not ack["ok"] and ack["code"] == "test_mode_not_allowed", str(ack))
    ack = await rt.enable("x.dummy", ttl_ms=hour)
    check("a one-hour request is cut to the effect's limit", ack["ok"] and ack["remaining_ms"] == 30_000, f"{ack.get('remaining_ms')} ms")
    ack = await rt.enable("nope")
    check("an unknown effect id is refused", not ack["ok"] and ack["code"] == "unknown_effect")

    # An agent that allows it (the Docker harness).
    rt = Runtime([Dummy()], allow_test_mode=True)
    ack = await rt.set_test_mode(True)
    check("test mode switches on when allowed", ack["ok"] and rt.state()["test_mode"])
    ack = await rt.enable("x.dummy", ttl_ms=10 * hour)
    check("in test mode the limit is one hour, not forever", ack["ok"] and ack["remaining_ms"] == hour, f"{ack.get('remaining_ms')} ms")
    await rt.set_test_mode(False)
    left = rt.state()["active"][0]["remaining_ms"]
    check("switching it off cuts a running effect back to its limit", 0 < left <= 30_000, f"{left} ms left")
    await rt.stop_all("test", epoch=1, hold=True)
    check("stop-all still clears and holds", not rt.active and rt.held)


asyncio.run(main())
print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)
