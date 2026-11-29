#!/usr/bin/env python3
"""Checks for locked trolls (manifest unlock_after, room.trolls in contract/protocol.md).
Runs inside the desktop container under tools/mvp test, like e2e.py, and reuses its helpers.

terminal.fake_rm has unlock_after 5, and the room's unlock_after (op.config, default 0) stands in for
it (issue #115). At 0 phones see it from the start. The test then sets the room to 5: after
op.reset_round the count is 0, phones and the board must not see it and a phone cannot buy it,
while the operator still sees it. Four quick trolls later it is still locked; the fifth unlocks it
for everyone; op.reset_round locks it again, and keeps the setting. The room's setting is put back
at the end. The test never actually runs the scare: once unlocked, the phone's purchase stops at its price.
"""
import asyncio
import sys

sys.path.insert(0, "/opt/oos/tests")
from e2e import Client, check, operator, results  # noqa: E402

LOCKED = "terminal.fake_rm"
QUICK = ["input.key_lag", "input.key_shift", "input.mouse_lag", "input.stale_click", "input.drunk_cursor"]


def ids(snap):
    return {m["effect"] for m in (snap or {}).get("menu", [])}


async def fresh(client):
    """The newest snapshot, after the server has had a moment to send one."""
    return await client.until(lambda s: True, 1.0) or client.snap


async def run():
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    if not snap:
        check("agent online", False)
        return
    if snap["room"]["held"]:
        await op.call(t="op.resume")
    await op.call(t="op.round", on=False)
    await op.call(t="op.test_mode", on=False)
    await op.clear()
    await op.call(t="op.reset_round")
    was = snap["room"].get("unlock_after", 0)             # the suite shares one server: put it back after
    phone = await Client("player").open()
    board = await Client("board").open()
    try:
        check("op.config unlock_after 0 is accepted", await op.call(t="op.config", unlock_after=0) == "ok")
        snap = await phone.until(lambda s: s["room"].get("unlock_after") == 0 and LOCKED in ids(s), 3)
        check("at 0 (the default) phones see the rm -rf from the start", snap is not None and snap["room"]["trolls"] == 0,
              str((phone.snap or {}).get("room", {}).get("unlock_after")))
        check("op.config unlock_after 5 is accepted", await op.call(t="op.config", unlock_after=5) == "ok")
        snap = await op.until(lambda s: s["room"].get("trolls") == 0 and s["room"].get("unlock_after") == 5, 3)
        check("after a new round the troll count is 0", snap is not None, str((op.snap or {}).get("room", {}).get("trolls")))
        entry = next((m for m in (snap or op.snap)["menu"] if m["effect"] == LOCKED), {})
        check("the operator still sees the rm -rf, with unlock_after 5", entry.get("unlock_after") == 5, str(entry))
        # Their sockets may still hold snapshots from before the setting: wait for one that has it.
        at5 = lambda s: s["room"].get("unlock_after") == 5 and s["room"].get("trolls") == 0   # noqa: E731
        check("phones don't see the rm -rf yet", LOCKED not in ids(await phone.until(at5, 3) or phone.snap)
              and len(ids(phone.snap)) > 5, f"{len(ids(phone.snap))} effects")
        check("the board doesn't list it either", LOCKED not in ids(await board.until(at5, 3) or board.snap))
        fired = await op.call(t="op.fire", effect="input.key_lag", ttl_ms=1000)
        snap = await op.until(lambda s: s["active"], 3)
        check("snapshot active[] entries carry paused (false here)", fired == "ok" and snap is not None
              and snap["active"][0].get("paused") is False, str(snap and snap["active"]))
        await op.clear()
        await op.call(t="op.reset_round")
        await op.until(lambda s: s["room"].get("trolls") == 0, 3)
        check("a phone cannot buy it yet", await phone.call(t="buy", effect=LOCKED) == "not_available")

        missing = [e for e in QUICK if e not in ids(op.snap)]
        check("five quick trolls to fire", not missing, f"missing {missing}")
        for n, effect in enumerate(QUICK, 1):
            fired = await op.call(t="op.fire", effect=effect, ttl_ms=1000)
            await op.clear()
            snap = await op.until(lambda s: s["room"].get("trolls") == n, 3)
            check(f"troll {n} counted", fired == "ok" and snap is not None, f"{fired}, count {op.snap['room'].get('trolls')}")
            if n == 4:
                check("after 4 trolls phones still don't see it", LOCKED not in ids(await fresh(phone)))
                check("after 4 trolls a phone still cannot buy it", await phone.call(t="buy", effect=LOCKED) == "not_available")
        snap = await phone.until(lambda s: LOCKED in ids(s), 3)
        check("after 5 trolls phones see the rm -rf", snap is not None)
        check("after 5 trolls the board lists it", await board.until(lambda s: LOCKED in ids(s), 3) is not None)
        code = await phone.call(t="buy", effect=LOCKED)
        check("after 5 trolls a phone may buy it (stops at the price here)", code == "insufficient_credits", code)

        await op.call(t="op.reset_round")
        check("a new round locks it again, and keeps the setting",
              await phone.until(lambda s: LOCKED not in ids(s) and s["room"]["trolls"] == 0
                                and s["room"].get("unlock_after") == 5, 3) is not None)
    finally:
        await op.clear()
        await op.call(t="op.config", unlock_after=was)
        await op.call(t="op.reset_round")
        for c in (phone, board, op):
            try:
                await c.close()
            except Exception:
                pass


if __name__ == "__main__":
    asyncio.run(run())
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
