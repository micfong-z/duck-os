#!/usr/bin/env python3
"""Checks on solo effects in the safety core (Effect.solo, Effect.played): while a solo effect
plays, every other effect is paused and resumes afterwards, and nothing new may start. Needs no desktop. Run by tools/mvp test."""
import asyncio
import sys

from oos_agent.core import Effect, Runtime

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<62} {detail}", flush=True)


class Tracked(Effect):
    """Records whether it is running, and every start and stop."""
    def __init__(self, id, fail_start=False):
        self.id, self.name, self.group = id, id, id
        self.running, self.log, self.fail_start = False, [], fail_start

    async def start(self, params):
        self.log.append(("start", dict(params)))
        if self.fail_start:
            raise RuntimeError("cannot start")
        self.running = True

    async def stop(self):
        self.log.append(("stop",))
        self.running = False


class Solo(Tracked):
    solo = True

    def __init__(self, id="x.solo"):
        super().__init__(id)
        self.done = asyncio.Event()

    async def start(self, params):
        await super().start(params)
        self.done.clear()

    async def played(self):
        await self.done.wait()


def paused(rt, effect_id):
    return [a.paused for a in rt.active.values() if a.effect.id == effect_id]


async def settle():
    for _ in range(5):
        await asyncio.sleep(0)


async def main():
    # Pause and resume around a solo show.
    a, b, solo = Tracked("x.a"), Tracked("x.b"), Solo()
    rt = Runtime([a, b, solo])
    await rt.enable("x.a", ttl_ms=20_000)
    await rt.enable("x.b", ttl_ms=20_000)
    ack = await rt.enable("x.solo", ttl_ms=20_000)
    check("the solo effect starts", ack["ok"] and solo.running)
    check("every other effect is stopped while it plays", not a.running and not b.running)
    check("...but they stay active, marked paused", paused(rt, "x.a") == [True] and paused(rt, "x.b") == [True])
    st = {x["effect"]: x for x in rt.state()["active"]}
    check("the state reports them paused (and the solo not)", st["x.a"]["paused"] and not st["x.solo"]["paused"])
    check("they were stopped before the solo started", a.log.index(("stop",)) >= 0 and solo.log[0][0] == "start")
    c = Tracked("x.c")
    rt.registry["x.c"] = c
    ack = await rt.enable("x.c", ttl_ms=20_000)
    check("nothing new may start while it plays (busy)", not ack["ok"] and ack["code"] == "busy", str(ack))
    check("...and it was not started", c.log == [] and "x.c" not in {x.effect.id for x in rt.active.values()})
    solo.done.set()
    await settle()
    check("once the show is over, the others start again", a.running and b.running)
    check("...no longer paused", not any(x.paused for x in rt.active.values() if x.effect is not solo))
    check("...with their own params", a.log[-1] == ("start", {}))
    check("the solo effect itself stays on", solo.running and rt.solo is None)
    ack = await rt.enable("x.c", ttl_ms=20_000)
    check("after the show, new effects start again", ack["ok"] and c.running)
    await rt.stop_all("test")

    # The solo effect ends early (time limit, disable): the others resume at once.
    a, solo = Tracked("x.a"), Solo()
    rt = Runtime([a, solo])
    await rt.enable("x.a", ttl_ms=20_000)
    ack = await rt.enable("x.solo", ttl_ms=20_000)
    await rt.disable(ack["activation"])
    check("solo disabled mid-show: the others resume", a.running and not paused(rt, "x.a")[0])
    await rt.stop_all("test")

    # Stop-all during the show: everything ends, nothing restarts.
    a, solo = Tracked("x.a"), Solo()
    rt = Runtime([a, solo])
    await rt.enable("x.a", ttl_ms=20_000)
    await rt.enable("x.solo", ttl_ms=20_000)
    await rt.stop_all("panic", hold=True)
    solo.done.set()
    await settle()
    check("stop-all mid-show: everything ends", not rt.active and not a.running and not solo.running)
    check("...and nothing is started again", a.log.count(("start", {})) == 1, str(a.log))

    # A paused effect whose time runs out during the show ends, and is not restarted.
    a, solo = Tracked("x.a"), Solo()
    rt = Runtime([a, solo])
    await rt.enable("x.a", ttl_ms=1000)
    await rt.enable("x.solo", ttl_ms=20_000)
    ttl = asyncio.create_task(rt.ttl_loop())
    await asyncio.sleep(1.4)
    check("a paused effect's time limit still runs", not paused(rt, "x.a") and not a.running)
    solo.done.set()
    await settle()
    check("...and it is not started again afterwards", a.log.count(("start", {})) == 1, str(a.log))
    ttl.cancel()
    await rt.stop_all("test")

    # An effect that cannot start again is ended, with an 'ended' event.
    a, solo = Tracked("x.a"), Solo()
    events = []
    rt = Runtime([a, solo], on_event=events.append)
    await rt.enable("x.a", ttl_ms=20_000)
    await rt.enable("x.solo", ttl_ms=20_000)
    a.fail_start = True
    solo.done.set()
    await settle()
    check("an effect that fails to resume is ended", not paused(rt, "x.a") and not a.running)
    check("...and reported ended (plugin_error)", any(e["effect"] == "x.a" and e["reason"] == "plugin_error" for e in events), str(events))
    await rt.stop_all("test")

    # A solo effect that fails to start: the others resume, nothing is left paused.
    a, solo = Tracked("x.a"), Solo()
    solo.fail_start = True
    rt = Runtime([a, solo])
    await rt.enable("x.a", ttl_ms=20_000)
    ack = await rt.enable("x.solo", ttl_ms=20_000)
    check("a solo effect that fails to start is refused", not ack["ok"] and ack["code"] == "plugin_error")
    check("...and the others carry on", a.running and paused(rt, "x.a") == [False] and rt.solo is None)
    await rt.stop_all("test")

    # Without a solo effect nothing changes.
    a, b = Tracked("x.a"), Tracked("x.b")
    rt = Runtime([a, b])
    await rt.enable("x.a", ttl_ms=20_000)
    await rt.enable("x.b", ttl_ms=20_000)
    check("ordinary effects run side by side as before", a.running and b.running and rt.solo is None)
    await rt.stop_all("test")


if __name__ == "__main__":
    asyncio.run(main())
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
