#!/usr/bin/env python3
"""Record real snapshots from a running stack, for UI fixtures.

    tools/mvp test tests/capture_snapshots.py > snapshots.jsonl

Drives the room through a few live states (idle, busy, cooldown, held, round, challenge) and
prints one JSON line per state: {"name": ..., "role": ..., "snapshot": {...}}. Each capture
uses a fresh connection, so an idle socket is never dropped mid-run. Leaves the room idle.
Not part of the test run (the name does not start with test_ or e2e_).
"""
import asyncio
import json
import sys

sys.path.insert(0, "/opt/oos/tests")
from e2e import Client, operator  # noqa: E402


OP = None


async def capture(name, role, pred, timeout=10.0):
    """Operator snapshots come from the operator connection (it needs the token); the
    others from a fresh connection each time."""
    if role == "operator":
        snap = await OP.until(pred, timeout)
    else:
        client = await Client(role).open()
        try:
            snap = await client.until(pred, timeout)
        finally:
            await client.close()
    print(json.dumps({"name": name, "role": role, "snapshot": snap}), flush=True)
    return snap


async def main():
    global OP
    op = OP = await operator()
    await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    for t, extra in (("op.resume", {}), ("op.test_mode", {"on": False}), ("op.round", {"on": False}),
                     ("op.pause", {"on": False}), ("op.reset_round", {})):
        await op.call(t=t, **extra)
    await op.clear()

    await capture("idle", "player", lambda s: not s["active"])
    await capture("idle", "board", lambda s: not s["active"])
    await capture("idle", "operator", lambda s: not s["active"])

    for effect in ("input.key_lag", "window.drift", "app.stutter"):
        await op.call(t="op.fire", effect=effect)
    await capture("busy", "player", lambda s: len(s["active"]) == 3)
    await capture("busy", "board", lambda s: len(s["active"]) == 3)
    await capture("busy", "operator", lambda s: len(s["active"]) == 3)
    await op.clear()
    await capture("cooldown", "player", lambda s: not s["active"] and any(m["cooldown_ms"] for m in s["menu"]))

    await op.call(t="op.stop_all")
    await capture("held", "board", lambda s: s["room"]["held"])
    await op.call(t="op.resume")
    await op.call(t="op.reset_round")

    await op.call(t="op.round", on=True)
    await op.call(t="op.fire", effect="input.key_lag")            # a troll for the challenge to target
    is_round = lambda s: (s["room"]["round"] or {}).get("on") and s["active"]
    await capture("round", "board", is_round)
    await capture("round", "player", is_round)
    await capture("round", "operator", is_round)
    await op.call(t="op.challenge")
    running = lambda s: (s["room"]["challenge"] or {}).get("state") == "running" and (s["room"]["challenge"] or {}).get("first_beat_in_ms") is not None
    await capture("challenge_running", "board", running, 8)
    await capture("challenge_running", "player", running, 8)
    # Nobody taps Space, so it fails and a penalty troll fires.
    finished = lambda s: (s["room"]["challenge"] or {}).get("state") in ("passed", "failed", "lost")
    await capture("challenge_result", "board", finished, 20)
    await capture("challenge_result", "operator", finished, 5)

    await op.call(t="op.round", on=False)
    await op.clear()
    await op.call(t="op.reset_round")
    await op.close()


asyncio.run(main())
