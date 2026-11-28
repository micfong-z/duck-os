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


async def main():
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
