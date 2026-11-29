#!/usr/bin/env python3
"""Checks that JK WE GOT YOU really reaches the pages (issue #110), through the real wiring: the rm -rf
(agent/oos_agent/effects/terminal.py) calls Effect.emit when the desktop says "jk we got you", __main__.py
puts that in the agent's outbox as event "joke", and the server's snapshots carry room.joke_ms. Runs inside
the desktop container under tools/mvp test, like e2e.py, and reuses its helpers.

  * the rm -rf runs to its end: room.joke_ms goes above 0 while it is still on (before its "ended"),
    never above the 10 s cap, and is 0 again once it has ended;
  * the rm -rf again, and STOP ALL the moment the joke shows: room.joke_ms is 0 at once.
Each run is about 40 s (the whole scare plays before the joke).
"""
import asyncio
import subprocess
import sys

sys.path.insert(0, "/opt/oos/tests")
from e2e import check, keylog_window, operator, results  # noqa: E402

FAKE_RM = "terminal.fake_rm"


def joke_ms(snap):
    return (snap or {}).get("room", {}).get("joke_ms", 0)


def running(snap):
    return FAKE_RM in {a["effect"] for a in (snap or {}).get("active", [])}


async def run():
    op = await operator()
    try:
        snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
        if not snap:
            check("agent online", False)
            return
        await op.call(t="op.resume")
        await op.call(t="op.round", on=False)
        await op.clear()
        keylog_window()
        check("no joke before the rm -rf", joke_ms(op.snap) == 0, str(joke_ms(op.snap)))

        # ---- the whole show, to its end ----
        check("fire rm -rf /", await op.call(t="op.fire", effect=FAKE_RM) == "ok")
        snap = await op.until(lambda s: joke_ms(s) > 0, 55)
        check("the agent's joke event reaches the snapshots (room.joke_ms > 0)", snap is not None and joke_ms(snap) > 0,
              str(joke_ms(snap)))
        check("  ... while the rm -rf is still on (before its 'ended')", running(snap), str([a["effect"] for a in (snap or {}).get("active", [])]))
        check("  ... for the desktop's 4 s, never above the 10 s cap", 0 < joke_ms(snap) <= 10_000, str(joke_ms(snap)))
        snap = await op.until(lambda s: not running(s), 20)
        check("the rm -rf ends by itself after the joke", snap is not None)
        snap = await op.until(lambda s: True, 2) or op.snap
        check("  ... and room.joke_ms is 0 again", joke_ms(snap) == 0, str(joke_ms(snap)))

        # ---- again, and STOP ALL the moment the joke shows ----
        check("fire rm -rf / again", await op.call(t="op.fire", effect=FAKE_RM) == "ok")
        snap = await op.until(lambda s: joke_ms(s) > 0, 55)
        check("the joke shows again", snap is not None and joke_ms(snap) > 0, str(joke_ms(snap)))
        await op.call(t="op.stop_all")
        snap = await op.until(lambda s: s["room"]["held"], 6) or op.snap
        check("STOP ALL during the joke: room.joke_ms is 0 at once", snap is not None and joke_ms(snap) == 0, str(joke_ms(snap)))
        snap = await op.until(lambda s: not s["active"], 5)
        check("  ... and the rm -rf is gone", snap is not None and not running(snap))
    finally:
        try:
            await op.call(t="op.resume")
            await op.clear()
            await op.call(t="op.reset_round")             # no rm -rf cooldown or raised troll count for the next suites
        finally:
            await op.close()


if __name__ == "__main__":
    try:
        asyncio.run(run())
    finally:
        subprocess.run(["pkill", "-f", "tests/keylog.py"])
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
