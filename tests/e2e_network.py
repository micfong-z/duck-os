#!/usr/bin/env python3
"""End-to-end checks for network.reorder (agent/oos_agent/effects/network.py), through the game:
the operator fires it, the server tells the agent, and the desktop user's network goes late,
uneven and out of order while the agent's own control connection stays instant. Then each way
it can end (disable, STOP ALL, its time limit, the agent killed with SIGKILL and restarted) must
leave the qdiscs and the nft ruleset exactly as before. Only the operator can fire it: a phone's
menu never lists it and a phone cannot buy it (the volunteer sees nothing unless they are online).

Run it where the agent runs, as root, with the operator token (it measures as the desktop user,
demo, and reads the kernel's state):
  * tools/mvp test runs it in the browser desktop. The agent there is the desktop user, so it
    does not offer network.reorder: this prints SKIP and exits 0.
  * Docker VM, one file (tests/ copied in as vm/up --check does):
        COPYFILE_DISABLE=1 tar -C . --exclude=__pycache__ -cf - tests | docker exec -i oos-vm-docker \\
          sh -c 'rm -rf /opt/oos/tests && mkdir -p /opt/oos && tar -C /opt/oos -xf -'
        docker exec -e OOS_OPERATOR_TOKEN=... -e OOS_TEST_SERVER=http://host.docker.internal:8080 \\
          oos-vm-docker python3 /opt/oos/tests/e2e_network.py
The dead-man check needs the server frozen from outside, as tools/mvp test does for e2e.py:
    e2e_network.py --deadman-arm; (freeze the server 13 s); e2e_network.py --deadman-check
"""
import argparse
import asyncio
import os
import subprocess
import sys
import time
from urllib.parse import urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from e2e import SERVER, Client, check, operator, results  # noqa: E402
import netcheck  # noqa: E402

EFFECT = "network.reorder"
USER = os.environ.get("OOS_TEST_USER", "demo")
SERVER_HOST = urlsplit(SERVER).hostname or "control"
SERVER_PORT = urlsplit(SERVER).port or 80


def wait_for(predicate, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.1)
    return predicate()


def ping_target():
    """Something behind a shaped interface that answers pings as the desktop user: the control
    server's host, else the default gateway. The server's host if nothing does (the checks then
    fail and print why)."""
    target, why = netcheck.ping_target(SERVER_HOST, USER)
    if not target:
        print(f"      no ping target: {why}", flush=True)
    return target or SERVER_HOST


def prompt(stats):
    return stats.get("mean") is not None and stats["mean"] < 30


async def control_rtts(op, n=5):
    """Round trips operator -> server -> agent -> server: the agent's control connection."""
    rtts = []
    for _ in range(n):
        t0 = time.monotonic()
        code = await op.call(t="op.test_mode", on=False)
        rtts.append((time.monotonic() - t0) * 1000 if code == "ok" else 1e9)
    return rtts


async def fire(op, **kw):
    await op.call(t="op.reset_round")                  # clears the cooldown between fires
    return await op.call(t="op.fire", effect=EFFECT, **kw)


async def ready():
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    if not snap:
        check("agent online with a manifest", False)
        return op, None
    if snap["room"]["held"]:
        await op.call(t="op.resume")
    await op.call(t="op.round", on=False)
    await op.call(t="op.test_mode", on=False)
    await op.clear()
    return op, snap


async def run():
    op, snap = await ready()
    if not snap:
        return
    item = next((m for m in snap["menu"] if m["effect"] == EFFECT), None)
    if item is None:
        print(f"SKIP  {EFFECT} is not offered here: the agent is not root with CAP_NET_ADMIN, tc and "
              "the nftables binding (the browser desktop never is)", flush=True)
        await op.close()
        sys.exit(0)
    check("the agent offers Packets out of order", item["category"] == "network" and item["tier"] == 2,
          f"{item['name']}, tier {item['tier']}, {item['category']}")
    phone = await Client("player").open()
    try:
        menu = await phone.until(lambda s: bool(s.get("menu")), 3) or phone.snap or {}
        listed = [m["effect"] for m in menu.get("menu", [])]
        check("a phone's menu never lists it (operator only)", EFFECT not in listed and len(listed) > 3,
              f"{len(listed)} effects on the phone, unlock_after {item.get('unlock_after')}")
        code = await phone.call(t="buy", effect=EFFECT)
        check("a phone cannot buy it", code == "not_available", code)
    finally:
        await phone.close()
    target = ping_target()
    before = netcheck.kernel_state()
    calm = netcheck.ping(target, 40, 0.05, USER)
    check("baseline: the desktop user's pings are prompt", prompt(calm), f"{target}: {netcheck.fmt(calm)}")

    hb = netcheck.heartbeat(SERVER_HOST, SERVER_PORT, 25, USER)
    check("fire network.reorder", await fire(op, ttl_ms=20_000) == "ok")
    s = await op.until(lambda s: any(a["effect"] == EFFECT for a in s["active"]), 5)
    check("the room shows it running", bool(s))
    slow = netcheck.ping(target, 100, 0.05, USER)
    check("the desktop user's pings arrive late", slow.get("mean") is not None and slow["mean"] > 150, netcheck.fmt(slow))
    check("... unevenly and out of order", (slow.get("sd") or 0) > 50 and slow.get("reordered", 0) >= 5,
          f"sd {slow.get('sd') or 0:.0f} ms, {slow.get('reordered')} of {slow.get('recv')} out of order")
    root = netcheck.ping(target, 40, 0.05)
    check("root's pings are untouched", prompt(root) and root["reordered"] == 0, netcheck.fmt(root))
    rtts = await control_rtts(op)
    check("the agent's control connection stays instant", max(rtts) < 200, f"max round trip {max(rtts):.0f} ms")
    await op.clear()
    check("disable: qdiscs and nft exactly as before", netcheck.kernel_state() == before)
    calm = netcheck.ping(target, 40, 0.05, USER)
    check("disable: pings are prompt again", prompt(calm), netcheck.fmt(calm))

    check("fire it again", await fire(op, ttl_ms=20_000) == "ok")
    on = wait_for(netcheck.our_table, 3)
    await op.call(t="op.stop_all")
    check("STOP ALL: exactly as before", on and wait_for(lambda: netcheck.kernel_state() == before, 3))
    await op.call(t="op.resume")

    check("fire it for 3 s", await fire(op, ttl_ms=3000) == "ok")
    on = wait_for(netcheck.our_table, 3)
    gone = await op.until(lambda s: not s["active"], 6)
    check("the time limit ends it: exactly as before", on and gone and netcheck.kernel_state() == before)
    beat = netcheck.finish(hb)
    check("an exempt connection to the server never waited > 200 ms", beat.get("requests", 0) > 100
          and beat.get("errors") == 0 and beat.get("max_gap_ms", 1e9) < 200, str(beat))

    check("fire it, then kill the agent", await fire(op, ttl_ms=20_000) == "ok" and wait_for(netcheck.our_table, 3))
    subprocess.run(["pkill", "-KILL", "-f", "python3 -m oos_agent"])
    check("SIGKILL: the kernel drops the steering table", wait_for(lambda: not netcheck.our_table(), 2))
    calm = netcheck.ping(target, 40, 0.05, USER)
    check("... so the lag stops at once", prompt(calm), netcheck.fmt(calm))
    swept = wait_for(lambda: not netcheck.our_qdisc(), 20)
    check("the restarted agent sweeps the leftover qdisc: exactly as before", swept and netcheck.kernel_state() == before)
    await op.close()
    op = await operator()
    check("the agent is back online", bool(await op.until(lambda s: s["room"]["agent_online"], 20)))
    await op.close()


async def deadman_arm():
    op, snap = await ready()
    if not snap or not any(m["effect"] == EFFECT for m in snap["menu"]):
        print(f"SKIP  {EFFECT} is not offered here")
        sys.exit(0)
    code = await fire(op, ttl_ms=60_000)
    on = wait_for(netcheck.our_table, 3)
    await op.close()
    print(f"armed: fire {code}, steering {'on' if on else 'OFF'}")
    sys.exit(0 if code == "ok" and on else 1)


def deadman_check():
    clean = not netcheck.our_table() and not netcheck.our_qdisc()
    calm = netcheck.ping(ping_target(), 20, 0.05, USER)
    check("dead-man: the network lag is gone without the server", clean, netcheck.qdiscs().strip().replace("\n", " | "))
    check("dead-man: the desktop user's pings are prompt", prompt(calm), netcheck.fmt(calm))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--deadman-arm", action="store_true")
    parser.add_argument("--deadman-check", action="store_true")
    args = parser.parse_args()
    if args.deadman_arm:
        asyncio.run(deadman_arm())
    elif args.deadman_check:
        deadman_check()
    else:
        asyncio.run(run())
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
