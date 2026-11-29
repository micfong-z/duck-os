#!/usr/bin/env python3
"""Checks for the network effect, network.reorder (agent/oos_agent/effects/network.py).

Part 1 needs nothing: the manifest, the clamped params, the netem line and the nft ruleset the
effect would install, and that it is not offered (and refuses to start) without root. Where the
server's code is importable it also checks that only the operator can fire it: phones never see
it, and a round or a penalty never draws it (it shows nothing unless the volunteer is online).

Part 2 drives the real effect through the agent's Runtime on this machine's kernel, and needs
root with CAP_NET_ADMIN, tc and the nftables Python binding, a desktop user (demo) and a control
server to talk to (OOS_SERVER, as the agent uses; read from /etc/oos/agent.env, the VMs' agent
config, when unset). Where any is missing it prints SKIP and only part 1 counts: tools/mvp test
runs this in the browser desktop container, which has none of them. It also skips when nothing it
can ping is behind a shaped interface (a server on loopback never is), rather than fail.
It checks what the volunteer would feel, as the desktop user: ping replies late, uneven and out
of order while root's stay instant; a held connection to the control server (the heartbeat's
stand-in) never waits more than 200 ms through start, run and stop; and after every stop path
(disable, STOP ALL, the time limit, a failed start, SIGKILL then a new agent) the qdiscs and the
nft ruleset are exactly as before.

Where part 2 runs: as root in either VM (the agent's own effect must be off; in the Docker VM,
docker exec oos-vm-docker python3 /opt/oos/tests/test_network.py after copying tests/ in as
e2e_network.py's docstring shows), or in a throwaway
container, e.g. from the repo root, with a control server from the private stack recipe:
    docker build -q -t oos-test-net -f docker/Dockerfile .
    printf 'FROM oos-test-net\\nRUN apt-get update && apt-get install -y --no-install-recommends nftables python3-nftables\\n' \\
      | docker build -q -t oos-test-net:nft -
    docker run --rm --network oos-test-net --cap-add NET_ADMIN -e OOS_SERVER=ws://control:8080/agent \\
      oos-test-net:nft python3 /opt/oos/tests/test_network.py
"""
import asyncio
import ipaddress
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
for path in ("/opt/oos/server", os.path.join(HERE, "..", "server")):
    if os.path.isfile(os.path.join(path, "oos_server.py")) and path not in sys.path:
        sys.path.append(path)
AGENT_ENV = "/etc/oos/agent.env"

import netcheck  # noqa: E402
from oos_agent.core import Effect, Runtime  # noqa: E402
from oos_agent.effects import network  # noqa: E402

results = []
USER = os.environ.get("OOS_TEST_USER", "demo")
LIVE = {"target": ""}           # what part 2 pings: the server if it answers, else the default gateway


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
    check("manifest: 20 s, at most 30 s outside a round (uploads stall)",
          m["default_duration_ms"] <= m["max_duration_ms"] <= 30_000, f"{m['default_duration_ms']} / {m['max_duration_ms']} ms")
    check("manifest: phones never see it (unlock_after)", m.get("unlock_after", 0) >= 999, str(m.get("unlock_after")))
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


class Visible(Effect):
    """Any other troll, one the volunteer can see."""
    id, name, tier = "x.visible", "Visible", 2

    async def start(self, params):
        pass

    async def stop(self):
        pass


async def server_side():
    """Only the operator fires it: phones never get it, and neither the round's escalation nor the
    penalty for a failed resync ever draws it (nothing changes on screen unless the volunteer is
    online, and F9 would then target it). Needs the server's code (not in the VMs)."""
    try:
        import oos_server
    except ImportError as exc:
        print(f"SKIP  server-side checks: the server's code is not importable here ({exc})", flush=True)
        return
    room = oos_server.Room()
    effect = "network.reorder"
    room.manifest = {e["id"]: e for e in (network.NetworkReorder(FakeShaper()).manifest(), Visible().manifest())}
    room.trolls = 50                                    # long after every other troll has unlocked
    phone_menu = [m["effect"] for m in room.snapshot("player", None)["menu"]]
    op_menu = [m["effect"] for m in room.snapshot("operator", None)["menu"]]
    check("phones and the board never list it; the operator does", effect not in phone_menu and effect in op_menu
          and "x.visible" in phone_menu, f"phone {phone_menu}, operator {op_menu}")
    code = await room.fire(effect, "Test Otter", {"nick": "Test Otter", "credits": 100.0, "at": time.monotonic()})
    check("a phone that asks for it anyway gets not_available", code == "not_available", code)
    picks = {room.next_troll() for _ in range(50)}
    check("a round never escalates to it", effect not in picks and "x.visible" in picks, str(picks))
    asked = []

    async def fire(effect_id, by, *args, **kw):
        asked.append(effect_id)
        return "not_available"                          # so the draw tries every option it has
    room.fire = fire
    chance, oos_server.FAKE_RM_CHANCE = oos_server.FAKE_RM_CHANCE, 0.0
    try:
        for i in range(20):
            room.challenge = {"id": f"c{i}", "state": "running", "target": "Visible", "beats": 8}
            await room.challenge_result({"challenge": f"c{i}", "passed": False, "score": 1})
    finally:
        oos_server.FAKE_RM_CHANCE = chance
    check("a failed resync's penalty never draws it", effect not in asked and "x.visible" in asked,
          f"asked for {sorted(set(asked))}")


def load_agent_env():
    """The VMs' agent reads OOS_SERVER from /etc/oos/agent.env (vm/agent writes it), which a docker
    exec or ssh shell does not have: take it from there, so the effect exempts the same server."""
    if os.environ.get("OOS_SERVER"):
        return
    try:
        with open(AGENT_ENV) as fh:
            for line in fh:
                key, _, value = line.strip().partition("=")
                value = value.strip().strip("'\"")
                if key == "OOS_SERVER" and value:
                    os.environ["OOS_SERVER"] = value
                    print(f"(OOS_SERVER {value}, from {AGENT_ENV})", flush=True)
    except OSError:
        pass


def live_skip_reason():
    """Why part 2 cannot run here ("" if it can). Sets LIVE["target"]: what to ping."""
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
    if not os.environ.get("OOS_SERVER"):
        return (f"OOS_SERVER is not set (nor in {AGENT_ENV}): pass the server the agent dials, "
                "e.g. -e OOS_SERVER=ws://control:8080/agent")
    port, v4, v6 = network.control_server()
    if not (v4 or v6):
        return f"cannot resolve the control server ({os.environ.get('OOS_SERVER')})"
    if all(ipaddress.ip_address(a).is_loopback for a in v4 + v6):
        return f"the control server is on loopback ({os.environ.get('OOS_SERVER')}), which is never shaped"
    LIVE["target"], why = netcheck.ping_target((v4 or v6)[0], USER)
    if not LIVE["target"]:
        return f"nothing behind a shaped interface answers {USER}'s pings: {why}"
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
    server, host = (v4 or v6)[0], LIVE["target"]
    before = netcheck.kernel_state()
    offered = [e.id for e in network.effects()]
    check("offered here: root with CAP_NET_ADMIN, tc and nftables", offered == ["network.reorder"], str(offered))
    calm = netcheck.ping(host, 40, 0.05, USER)
    check("baseline: the desktop user's pings are prompt", calm.get("mean") is not None and calm["mean"] < 20,
          f"{host}: {netcheck.fmt(calm)}")
    host6 = next((a for a in v6 if a != host and netcheck.route_dev(a) in network.default_devs()
                  and netcheck.ping(a, 5, 0.05, USER).get("recv")), "")

    hb = netcheck.heartbeat(server, port, 40, USER)    # through everything below, until the crash test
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
    if host6:
        slow6 = netcheck.ping(host6, 60, 0.05, USER)
        check("... over IPv6 too", slow6.get("mean") is not None and slow6["mean"] > 150 and slow6["reordered"] >= 3,
              netcheck.fmt(slow6))
    else:
        print("      (IPv6 not checked: the server has no other IPv6 address the desktop user can ping)", flush=True)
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
    # A rare FAIL at about 210 ms (max_rtt_ms just over 200) is one packet lost while the root qdisc
    # was swapped, resent after TCP's 200 ms minimum timeout. Root's traffic sees the same, about once
    # per 200-400 start/stop cycles (network.py's docstring). A longer gap would be the shaping itself.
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
    await server_side()
    load_agent_env()
    await part2(live_skip_reason())


if __name__ == "__main__":
    if sys.argv[1:] == ["--crash-child"]:
        crash_child()
        sys.exit(0)
    asyncio.run(main())
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
