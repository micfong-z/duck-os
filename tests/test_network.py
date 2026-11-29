#!/usr/bin/env python3
"""Checks for the network effect, network.reorder (agent/oos_agent/effects/network.py).

Part 1 needs nothing: the manifest, the clamped params, the netem line and the nft ruleset the
effect would install, and that it is not offered (and refuses to start) without root.

Part 2 drives the real effect through the agent's Runtime on this machine's kernel, and needs
root with CAP_NET_ADMIN, tc and the nftables Python binding, a desktop user (demo) and a control
server to talk to (OOS_SERVER, as the agent uses). Where any is missing it prints SKIP and only
part 1 counts: tools/mvp test runs this in the browser desktop container, which has none of them.
It checks what the volunteer would feel, as the desktop user: ping replies late, uneven and out
of order while root's stay instant; a held connection to the control server (the heartbeat's
stand-in) never waits more than 200 ms through start, run and stop; and after every stop path
(disable, STOP ALL, the time limit, a failed start, SIGKILL then a new agent) the qdiscs and the
nft ruleset are exactly as before.

Where part 2 runs: as root in either VM (the agent's own effect must be off), or in a throwaway
container, e.g. from the repo root, with a control server from the private stack recipe:
    docker build -q -t oos-test-net -f docker/Dockerfile .
    printf 'FROM oos-test-net\\nRUN apt-get update && apt-get install -y --no-install-recommends nftables python3-nftables\\n' \\
      | docker build -q -t oos-test-net:nft -
    docker run --rm --network oos-test-net --cap-add NET_ADMIN -e OOS_SERVER=ws://control:8080/agent \\
      oos-test-net:nft python3 /opt/oos/tests/test_network.py
"""
import asyncio
import os
import pwd
import signal
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for path in ("/opt/oos/agent", os.path.join(HERE, "..", "agent")):
    if os.path.isdir(os.path.join(path, "oos_agent")) and path not in sys.path:
        sys.path.append(path)

import netcheck  # noqa: E402
from oos_agent.core import Runtime  # noqa: E402
from oos_agent.effects import network  # noqa: E402

results = []
USER = os.environ.get("OOS_TEST_USER", "demo")


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<60} {detail}", flush=True)


class FakeShaper(network.Shaper):
    """Records what the effect asks for instead of touching the kernel."""

    def __init__(self):
        super().__init__()
        self.calls = []

    def repair(self):
        self.calls.append(("repair",))

    async def start(self, netem):
        self.calls.append(("start", netem))

    async def stop(self):
        self.calls.append(("stop",))


async def part1():
    eff = network.NetworkReorder(FakeShaper())
    m = eff.manifest()
    check("manifest: id, category, group, tier", m["id"] == "network.reorder" and m["category"] == "network"
          and m["exclusive_group"] == "net-netem" and m["tier"] == 2, f"{m['id']} {m['category']} {m['exclusive_group']} {m['tier']}")
    want = {"delay_ms": (50, 1500, 300), "jitter_ms": (0, 1000, 150), "reorder_pct": (0, 50, 25)}
    got = {k: (p["min"], p["max"], p["default"]) for k, p in m["params"].items()}
    check("manifest: params and their ranges", got == want, str(got))
    check("manifest: short time limits (uploads stall)", m["default_duration_ms"] <= m["max_duration_ms"] <= 30_000,
          f"{m['default_duration_ms']} / {m['max_duration_ms']} ms")
    check("the description says what the volunteer sees", "late and out of order" in m["description"], m["description"])

    shaper = FakeShaper()
    rt = Runtime([network.NetworkReorder(shaper)])
    ack = await rt.enable("network.reorder", {"delay_ms": 99999, "jitter_ms": -5, "reorder_pct": "lots"}, 5000)
    netem = next((c[1] for c in shaper.calls if c[0] == "start"), [])
    check("params are clamped before netem sees them", ack["ok"] and ack["applied"] == {"delay_ms": 1500, "jitter_ms": 0, "reorder_pct": 25}
          and netem[:4] == ["limit", "10000", "delay", "1500ms"], f"{ack.get('applied')} -> {' '.join(netem)}")
    await rt.disable(ack["activation"])
    check("disable stops it", shaper.calls[-1] == ("stop",), str(shaper.calls[-1]))

    line = network.netem_args(300, 150, 25)
    check("netem line: delay, normal jitter, reorder with correlation",
          line == ["limit", "10000", "delay", "300ms", "150ms", "distribution", "normal", "reorder", "25%", "50%",
                   "corrupt", "0%", "rate", "0bit"], " ".join(line))
    line = network.netem_args(300, 0, 0)
    check("netem line without jitter or reorder: explicit zeros, no distribution",
          "distribution" not in line and line[-6:] == ["reorder", "0%", "corrupt", "0%", "rate", "0bit"], " ".join(line))

    rules = network.ruleset(1000, ["eth0", "ens3"], (8080, ["10.0.2.2"], []))
    exempt = rules.find("ip daddr @ctrl4 tcp dport 8080")
    steer = rules.find("meta skuid 1000")
    check("ruleset: exempt returns come before a positive uid match", 0 < exempt < steer and "!=" not in rules
          and "return" in rules[exempt:steer], "")
    check("ruleset: owned by the agent, steers to band 3 of 6f6f:", "flags owner;" in rules and "meta priority set 6f6f:3" in rules
          and 'oifname { "eth0", "ens3" }' in rules, "")
    check("ruleset: an empty address set has no elements clause", "set ctrl6 { type ipv6_addr; }" in rules
          and "elements = { 10.0.2.2 }" in rules, "")

    check("server address from OOS_SERVER (QEMU)", network.control_server("ws://10.0.2.2:8080/agent") == (8080, ["10.0.2.2"], []))
    check("server address from OOS_SERVER (IPv6 literal)", network.control_server("ws://[fd00::1]:9000/agent") == (9000, [], ["fd00::1"]))
    port, v4, _ = network.control_server("wss://localhost/agent")
    check("server address from OOS_SERVER (name, default port)", port == 443 and "127.0.0.1" in v4, f"{port} {v4}")

    real_uid = network.os.getuid
    try:
        network.os.getuid = lambda: 1000
        check("not offered when the agent is not root", network.effects() == [], network.unavailable())
        shaper = network.Shaper()
        t0 = time.monotonic()
        try:
            await shaper.start(network.netem_args(300, 150, 25))
            refused = ""
        except RuntimeError as exc:
            refused = str(exc)
        check("start() refuses at once without root, nothing held", refused and time.monotonic() - t0 < 2
              and shaper.nft is None and not shaper.devs, refused)
    finally:
        network.os.getuid = real_uid


def live_skip_reason():
    if os.getuid() != 0:
        return "not root"
    if not network.has_net_admin():
        return "no CAP_NET_ADMIN (the browser desktop container has none)"
    why = network.unavailable()
    if why:
        return why
    try:
        pwd.getpwnam(USER)
    except KeyError:
        return f"no user {USER}"
    if netcheck.our_table() or netcheck.our_qdisc():
        return "the network effect is on already (the agent's?); stop it first"
    if not network.default_devs():
        return "no default route"
    port, v4, v6 = network.control_server()
    if not (v4 or v6):
        return f"cannot resolve the control server ({os.environ.get('OOS_SERVER')})"
    return ""


def crash_child():
    """Run by part 2 in a child: start the effect, report, then wait to be killed."""
    async def go():
        eff = network.NetworkReorder()
        await eff.start({})
        print("started", flush=True)
        await asyncio.sleep(120)
    asyncio.run(go())


async def part2(why):
    if why:
        print(f"SKIP  live network checks: {why}", flush=True)
        return
    user = pwd.getpwnam(USER)
    if not os.environ.get("XAUTHORITY"):            # desktop_user() is whoever owns XAUTHORITY
        fd, path = tempfile.mkstemp(prefix="oos-test-xauth-")
        os.close(fd)
        os.chown(path, user.pw_uid, user.pw_gid)
        os.environ["XAUTHORITY"] = path
    try:
        await live()
    finally:
        if os.environ["XAUTHORITY"].startswith(tempfile.gettempdir() + "/oos-test-xauth-"):
            os.unlink(os.environ["XAUTHORITY"])


async def live():
    port, v4, v6 = network.control_server()
    host = (v4 or v6)[0]
    before = netcheck.kernel_state()
    offered = [e.id for e in network.effects()]
    check("offered here: root with CAP_NET_ADMIN, tc and nftables", offered == ["network.reorder"], str(offered))
    calm = netcheck.ping(host, 40, 0.05, USER)
    check("baseline: the desktop user's pings are prompt", calm.get("mean") is not None and calm["mean"] < 20, netcheck.fmt(calm))

    hb = netcheck.heartbeat(host, port, 40, USER)      # through everything below, until the crash test
    time.sleep(1)
    rt = Runtime([network.NetworkReorder()])
    ack = await rt.enable("network.reorder", {}, 30_000)
    check("network.reorder starts", ack["ok"], str(ack))
    devs = netcheck.our_qdisc()
    check("our qdisc is on every default-route interface", sorted(devs) == network.default_devs(), str(devs))
    owner = "flags owner" in (netcheck.nft_ruleset() or "")
    check("the steering table exists and is owned by the agent", netcheck.our_table() and owner, "")
    slow = netcheck.ping(host, 100, 0.05, USER)
    check("the desktop user's pings arrive late", slow.get("mean") is not None and slow["mean"] > 150, netcheck.fmt(slow))
    check("... unevenly", (slow.get("sd") or 0) > 50, f"sd {slow.get('sd') or 0:.0f} ms")
    check("... and out of order", slow.get("reordered", 0) >= 5, f"{slow.get('reordered')} of {slow.get('recv')}")
    if v6 and v4:
        slow6 = netcheck.ping(v6[0], 60, 0.05, USER)
        check("... over IPv6 too", slow6.get("mean") is not None and slow6["mean"] > 150 and slow6["reordered"] >= 3,
              netcheck.fmt(slow6))
    root = netcheck.ping(host, 60, 0.05)
    check("root's pings are untouched", root.get("mean") is not None and root["mean"] < 20 and root["reordered"] == 0,
          netcheck.fmt(root))
    await rt.disable(ack["activation"])
    check("disable: qdiscs and nft exactly as before", netcheck.kernel_state() == before, "")
    calm = netcheck.ping(host, 40, 0.05, USER)
    check("disable: the desktop user's pings are prompt again", calm.get("mean") is not None and calm["mean"] < 20, netcheck.fmt(calm))

    await rt.enable("network.reorder", {"delay_ms": 800, "jitter_ms": 0, "reorder_pct": 0}, 30_000)
    steady = netcheck.ping(host, 20, 0.05, USER)
    check("other params: a steady 800 ms, in order", steady.get("mean") is not None and 750 < steady["mean"] < 900
          and steady["reordered"] == 0, netcheck.fmt(steady))
    await rt.stop_all("panic", hold=True)
    check("STOP ALL / panic: exactly as before", netcheck.kernel_state() == before, "")
    await rt.resume(rt.min_epoch)

    ttl = asyncio.create_task(rt.ttl_loop())
    ack = await rt.enable("network.reorder", {}, 1500)
    on = bool(netcheck.our_qdisc())
    await asyncio.sleep(2.5)
    check("the time limit ends it: exactly as before", on and not rt.active and netcheck.kernel_state() == before, "")
    ttl.cancel()

    eff = rt.registry["network.reorder"]
    for _ in range(2):                                  # a solo show pauses (stop) and resumes (start)
        await eff.start({"delay_ms": 300, "jitter_ms": 150, "reorder_pct": 25})
        await eff.stop()
    await eff.stop()
    check("start, stop, start, stop, stop: exactly as before", netcheck.kernel_state() == before, "")

    try:
        await eff.shaper.start(["frobnicate"])          # tc refuses this after the prio root is in
        failed = ""
    except RuntimeError as exc:
        failed = str(exc)
    check("a failed start raises and leaves nothing behind", failed and netcheck.kernel_state() == before, failed[:60])

    dev = network.default_devs()[0]
    subprocess.run([network._tool("tc"), "qdisc", "add", "dev", dev, "root", "handle", "7:", "prio"], check=True)
    mine = netcheck.qdiscs()
    try:
        await eff.start({})
        refused = ""
    except RuntimeError as exc:
        refused = str(exc)
    check("someone else's root qdisc: refused and left alone", "not touching it" in refused
          and netcheck.qdiscs() == mine and not netcheck.our_table(), refused[:60])
    subprocess.run([network._tool("tc"), "qdisc", "del", "dev", dev, "root"], check=True)

    beat = netcheck.finish(hb)
    check("the exempt connection never waited > 200 ms (start, run, stop)", beat.get("requests", 0) > 100
          and beat["errors"] == 0 and beat["max_gap_ms"] < 200, str(beat))

    child = subprocess.Popen([sys.executable, os.path.abspath(__file__), "--crash-child"],
                             stdout=subprocess.PIPE, text=True)
    started = child.stdout.readline().strip() == "started"
    on = netcheck.our_table() and bool(netcheck.our_qdisc())
    child.send_signal(signal.SIGKILL)
    child.wait()
    time.sleep(0.5)
    check("SIGKILL mid-effect: the kernel drops the steering table", started and on and not netcheck.our_table(), "")
    calm = netcheck.ping(host, 40, 0.05, USER)
    check("... so the lag stops at once", calm.get("mean") is not None and calm["mean"] < 20, netcheck.fmt(calm))
    left = netcheck.our_qdisc()
    network.NetworkReorder()                            # what the next agent does when it starts
    check("the next agent sweeps the leftover qdisc: exactly as before", left and netcheck.kernel_state() == before,
          f"left on {left}")
    if netcheck.kernel_state() != before:
        print("--- before\n" + before + "\n--- now\n" + netcheck.kernel_state())


async def main():
    await part1()
    await part2(live_skip_reason())


if __name__ == "__main__":
    if sys.argv[1:] == ["--crash-child"]:
        crash_child()
        sys.exit(0)
    asyncio.run(main())
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
