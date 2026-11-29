"""Network effects. Owner: Micfong's seat (assigned overnight, issue #66).

The desktop user's outgoing packets are held back, jittered and reordered by the kernel's netem
qdisc. Nothing else on the machine is slowed. Two pieces of kernel state do it:

  * on every interface a default route uses (IPv4 or IPv6): a three-band prio root qdisc,
    handle 6f6f:, whose priomap sends every packet to band 1 exactly as before, with a netem
    qdisc (handle 6f73:) on band 3;
  * an nftables table, inet oos_net, whose output chain moves the desktop user's packets
    (a positive match on meta skuid) to band 3 by setting their priority to 6f6f:3. Packets to
    the control server (host and port from OOS_SERVER) return first, so the dead-man heartbeat
    never waits. Root's packets (the agent itself, websockify, VNC) never carry the desktop
    user's uid, so they are untouched by construction; so are kernel replies, which have none.

Egress only: the user's requests, DNS lookups, handshakes and ACKs are what wait, which is plenty
to make pages crawl. Uploads collapse while it runs (reordered outgoing data keeps TCP's window at
about two packets), hence the short time limits: 20 s by default, 30 s at most. In a round the
agent caps every troll at 10 min instead (core.py ROUND_MAX_TTL_MS) and the server asks for that,
so there this one runs until it is resynced or stopped, like every other troll.

The volunteer sees nothing unless they use the network: TCP puts the packets back in order before
anything reaches the screen, so the symptom is a slow page, not a scrambled one. Hence it is off
the phones (unlock_after, below) and out of the server's escalation and penalty draws
(NEVER_ESCALATE in server/oos_server.py): only the operator fires it, on a cue in the script.
The one picture of "out of order" is ping at a short interval in the volunteer's terminal, e.g.
"ping -i 0.2 <gateway>": the icmp_seq numbers come back shuffled. At ping's default 1 s interval
they come back late and uneven but in order (no packet is held long enough to be overtaken).

It can only work where the agent is root with CAP_NET_ADMIN, with tc and the nftables Python
binding installed: both VMs. In the browser desktop the agent runs as the desktop user, cannot
tell its own traffic from theirs and has no CAP_NET_ADMIN, so effects() offers nothing there.

stop() is an exact undo: the table goes first (steering off), then the prio root, which puts the
interface back to its kernel default (noqueue on a veth, fq_codel or mq on a NIC). Deleting the
qdisc drops the packets still waiting in netem (up to delay + jitter of the desktop user's
outgoing traffic), so a connection can hang for about a second more until TCP resends them.
Waiting for the queue to drain instead would slow every stop path, panic included. Swapping the
root qdisc (every start and stop) can also, rarely, lose one packet of any flow leaving at that
instant, root's included; TCP resends it after its 200 ms minimum timeout. Measured: about one
~210 ms stall per 200-400 start/stop cycles, for the desktop user's exempt connection and for
root's alike, with the exempt set filled every time. The dead-man allows 10 s. If the agent
dies, even by SIGKILL, the kernel deletes the table by itself: it is created with "flags owner"
over the agent's own netlink socket, so the lag stops at once. The qdisc left behind is harmless
(its priomap sends nothing to netem), and the next agent removes it when it starts (repair()), as
does every start(). The names are fixed so that any later agent can recognise leftovers.
"""
from __future__ import annotations

import asyncio
import ipaddress
import logging
import os
import re
import shutil
import socket
import subprocess
from typing import List, Optional, Tuple
from urllib.parse import urlsplit

from ..core import Effect, Param
from ..session import desktop_user

log = logging.getLogger("oos.network")

PRIO = "6f6f"                   # handle of our root prio qdisc ("oo")
NETEM = "6f73"                  # handle of the netem qdisc on its band 3 ("os")
TABLE = "oos_net"               # nft table inet oos_net
CAP_NET_ADMIN = 12
CMD_TIMEOUT_S = 3.0
RESOLVE_TIMEOUT_S = 2.0
SBIN_PATH = "/usr/local/sbin:/usr/sbin:/sbin"
DEV_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,15}$")
OPERATOR_ONLY = 999             # manifest unlock_after: no room runs this many trolls, so phones never see it

Server = Tuple[int, List[str], List[str]]           # port, IPv4 addresses, IPv6 addresses


def _tool(name: str) -> Optional[str]:
    return shutil.which(name, path=os.environ.get("PATH", "") + ":" + SBIN_PATH)


def _run(argv: List[str], timeout: float = CMD_TIMEOUT_S) -> Tuple[int, str, str]:
    """Run a command and wait at most timeout: (return code, stdout, stderr). Blocking: call it
    from a worker thread (asyncio.to_thread) once the agent's loop is running."""
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        return 127, "", f"{argv[0]} is not installed"
    except subprocess.TimeoutExpired:
        return 124, "", f"{' '.join(argv)} timed out"
    except OSError as exc:
        return 126, "", str(exc)
    return p.returncode, p.stdout, p.stderr.strip()


def _check(argv: List[str]) -> str:
    rc, out, err = _run(argv)
    if rc:
        first = (err.splitlines() or [f"exit status {rc}"])[0]
        raise RuntimeError(f"{os.path.basename(argv[0])} {' '.join(argv[1:4])}: {first}"[:200])
    return out


def _nft_context():
    """A libnftables context (python3-nftables). Imported here, not at the top: the browser
    desktop image does not have it, and every effect module is imported at agent start."""
    import nftables
    ctx = nftables.Nftables()
    ctx.set_json_output(False)
    return ctx


def has_net_admin() -> bool:
    try:
        with open("/proc/self/status") as fh:
            for line in fh:
                if line.startswith("CapEff:"):
                    return bool(int(line.split()[1], 16) >> CAP_NET_ADMIN & 1)
    except (OSError, ValueError, IndexError):
        pass
    return False


def unavailable() -> str:
    """Why the network effects cannot work in this agent ("" if they can). Static facts only:
    the menu is fixed for the agent's lifetime."""
    if os.getuid() != 0:
        return "the agent is not root, so it cannot tell its own traffic from the desktop user's"
    if not has_net_admin():
        return "the agent has no CAP_NET_ADMIN"
    for tool in ("tc", "ip"):
        if not _tool(tool):
            return f"{tool} is not installed (iproute2)"
    try:
        _nft_context()
    except Exception as exc:                        # ImportError, or OSError from libnftables
        return f"the nftables Python binding is missing ({exc})"
    return ""


def netem_args(delay_ms: int, jitter_ms: int, reorder_pct: int) -> List[str]:
    """The full netem line, every option spelled out: "tc qdisc change" keeps reorder, corrupt
    and rate from before unless they are given. Without jitter, no distribution; reorder needs
    a delay."""
    args = ["limit", "10000", "delay", f"{delay_ms}ms"]
    if jitter_ms and delay_ms:
        args += [f"{jitter_ms}ms", "distribution", "normal"]
    args += ["reorder", f"{reorder_pct}%", "50%"] if reorder_pct and delay_ms else ["reorder", "0%"]
    return args + ["corrupt", "0%", "rate", "0bit"]


def ruleset(uid: int, devs: List[str], server: Server, owner: bool = True) -> str:
    """The steering table. The exempt returns come first; then a POSITIVE match on the desktop
    user's uid. Never "meta skuid != X return": packets without a user socket (kernel ICMP
    replies, neighbour discovery) would fall through to the steer rule."""
    port, v4, v6 = server

    def elements(xs: List[str]) -> str:
        return f" elements = {{ {', '.join(xs)} }};" if xs else ""      # empty braces: syntax error
    ifs = ", ".join(f'"{d}"' for d in devs)
    return (f"table inet {TABLE} {{\n"
            + ("  flags owner;\n" if owner else "")
            + f"  set ctrl4 {{ type ipv4_addr;{elements(v4)} }}\n"
            f"  set ctrl6 {{ type ipv6_addr;{elements(v6)} }}\n"
            "  chain out {\n"
            "    type filter hook output priority mangle; policy accept;\n"
            f'    ip daddr @ctrl4 tcp dport {port} counter return comment "control server exempt"\n'
            f'    ip6 daddr @ctrl6 tcp dport {port} counter return comment "control server exempt"\n'
            f'    oifname {{ {ifs} }} meta skuid {uid} counter meta priority set {PRIO}:3 '
            'comment "desktop user to netem"\n'
            "  }\n"
            "}\n")


def control_server(url: Optional[str] = None, resolve: bool = True) -> Server:
    """Port and addresses of the control server the agent dials (OOS_SERVER, as __main__ reads
    it). getaddrinfo can block: call it from a worker thread, with a time limit."""
    url = url if url is not None else os.environ.get("OOS_SERVER", "ws://127.0.0.1:8080/agent")
    parts = urlsplit(url)
    try:
        port = parts.port or (443 if parts.scheme in ("wss", "https") else 80)
    except ValueError:
        port = 8080
    host = parts.hostname or "127.0.0.1"
    found = set()
    try:
        found.add(ipaddress.ip_address(host))
    except ValueError:
        if resolve:
            try:
                for *_, addr in socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP):
                    found.add(ipaddress.ip_address(addr[0].split("%")[0]))
            except (OSError, UnicodeError, ValueError):
                pass
    v4 = sorted(str(a) for a in found if a.version == 4)
    v6 = sorted(str(a) for a in found if a.version == 6)
    return port, v4, v6


def default_devs() -> List[str]:
    """Every interface an IPv4 or IPv6 default route leaves through."""
    devs = set()
    for family in ("-4", "-6"):
        _, out, _ = _run([_tool("ip") or "ip", "-o", family, "route", "show", "default"])
        for line in out.splitlines():
            words = line.split()
            devs.update(words[i + 1] for i in range(len(words) - 1) if words[i] == "dev")
    return sorted(d for d in devs if DEV_NAME.match(d))


def root_qdiscs() -> dict:
    """{interface: (kind, handle)} of every root qdisc, from one "tc qdisc show"."""
    _, out, _ = _run([_tool("tc") or "tc", "qdisc", "show"])
    roots = {}
    for line in out.splitlines():
        words = line.split()
        if len(words) > 4 and words[0] == "qdisc" and words[3] == "dev" and "root" in words[5:]:
            roots[words[4]] = (words[1], words[2])
    return roots


def sweep() -> None:
    """Remove what any agent of ours left behind: the steering table (only possible when no
    living process owns it) and every root qdisc with our handle. Blocking."""
    try:
        _nft_context().cmd(f"delete table inet {TABLE}")      # fails harmlessly if absent or owned
    except Exception:
        pass
    for dev, (kind, handle) in root_qdiscs().items():
        if (kind, handle) == ("prio", f"{PRIO}:") and DEV_NAME.match(dev):
            rc, _, err = _run([_tool("tc") or "tc", "qdisc", "del", "dev", dev, "root"])
            if rc:
                log.warning("could not remove our qdisc from %s: %s", dev, err)


class Shaper:
    """The one netem set-up. Network effects share the group "net-netem", so the runtime never
    runs two together and this never has to combine them."""

    def __init__(self):
        self.nft = None                 # the libnftables context that owns the table
        self.devs: List[str] = []

    def repair(self) -> None:
        """At agent start: clear leftovers of an agent that died mid-effect."""
        roots = root_qdiscs()
        if any(r == ("prio", f"{PRIO}:") for r in roots.values()):
            log.info("removing a network lag left behind by an unclean exit")
        sweep()

    async def start(self, netem: List[str]) -> None:
        if os.getuid() != 0:            # fail fast, before touching anything
            raise RuntimeError("network effects need the agent to run as root (they do in the VMs)")
        user = desktop_user()
        if user is None:
            raise RuntimeError("cannot tell who the desktop user is")
        if user.pw_uid in (0, os.getuid()):
            raise RuntimeError("the desktop user is the agent's own user: its traffic cannot be told apart")
        await self.stop()
        url = os.environ.get("OOS_SERVER", "ws://127.0.0.1:8080/agent")
        try:
            server = await asyncio.wait_for(asyncio.to_thread(control_server, url), RESOLVE_TIMEOUT_S)
        except asyncio.TimeoutError:
            server = control_server(url, resolve=False)
            log.warning("could not resolve the control server in time; root's traffic is still exempt")
        try:
            await asyncio.to_thread(self._apply, user.pw_uid, netem, server)
        except Exception:
            await self.stop()
            raise
        log.info("network lag on for uid %d via %s (%s)", user.pw_uid, ",".join(self.devs), " ".join(netem))

    def _apply(self, uid: int, netem: List[str], server: Server) -> None:
        devs = default_devs()
        if not devs:
            raise RuntimeError("there is no default route: the desktop is offline already")
        roots = root_qdiscs()
        for dev in devs:
            kind, handle = roots.get(dev, ("", ""))
            if handle not in ("", "0:"):        # a qdisc someone configured: leave it alone
                raise RuntimeError(f"{dev} has its own root qdisc ({kind} {handle}); not touching it")
        tc = _tool("tc") or "tc"
        for dev in devs:
            self.devs.append(dev)
            _check([tc, "qdisc", "add", "dev", dev, "root", "handle", f"{PRIO}:", "prio", "bands", "3",
                    "priomap", *["0"] * 16])
            _check([tc, "qdisc", "add", "dev", dev, "parent", f"{PRIO}:3", "handle", f"{NETEM}:",
                    "netem", *netem])
        ctx = _nft_context()
        rc, _, err = ctx.cmd(ruleset(uid, devs, server))
        if rc:
            raise RuntimeError(f"nft: {err.strip()}"[:200])
        self.nft = ctx

    async def stop(self) -> None:
        """Steering off first, then the qdiscs. Safe to call twice, and after a half-done start."""
        ctx, self.nft = self.nft, None
        had = bool(ctx is not None or self.devs)
        self.devs = []
        await asyncio.to_thread(self._remove, ctx)
        del ctx                         # the last reference: its netlink socket closes here
        if had:
            log.info("network lag off")

    @staticmethod
    def _remove(ctx) -> None:
        if ctx is not None:
            try:
                rc, _, err = ctx.cmd(f"delete table inet {TABLE}")
                if rc:
                    log.warning("could not delete the nft table: %s", err.strip())
            except Exception:
                log.exception("could not delete the nft table")
        sweep()                         # if that failed, closing ctx's socket drops the table anyway


SHAPER = Shaper()


class NetworkReorder(Effect):
    """The desktop user's packets leave late (delay_ms), each by a different amount (jitter_ms,
    normally distributed), and reorder_pct of them jump the queue: replies arrive out of order."""
    id, name = "network.reorder", "Packets out of order"
    description = "The internet arrives late and out of order: pages crawl, videos stutter."
    category, group, tier = "network", "net-netem", 2
    params = {"delay_ms": Param(50, 1500, 300, "ms"), "jitter_ms": Param(0, 1000, 150, "ms"),
              "reorder_pct": Param(0, 50, 25, "%")}
    default_duration_ms = 20_000
    max_duration_ms = 30_000            # uploads stall while it runs (a round's 10 min cap overrides it)
    cooldown_ms = 30_000
    # Phones never see it (the server shows phones an effect once this many trolls have run): a
    # judge who buys it sees nothing unless the volunteer happens to be online, and F9 would then
    # target it. The operator's menu lists it; fire it on a network cue in the script.
    unlock_after = OPERATOR_ONLY

    def __init__(self, shaper: Shaper = SHAPER):
        self.shaper = shaper
        try:
            shaper.repair()             # a previous agent may have died mid-effect
        except Exception:
            log.exception("could not check for an unclean exit")

    async def start(self, params):
        p = {k: spec.clamp(params.get(k, spec.default)) for k, spec in self.params.items()}
        await self.shaper.start(netem_args(p["delay_ms"], p["jitter_ms"], p["reorder_pct"]))

    async def stop(self):
        await self.shaper.stop()

    def manifest(self) -> dict:
        return {**super().manifest(), "unlock_after": self.unlock_after}


def effects() -> list:
    """The network effects this agent can offer: none unless it is root with CAP_NET_ADMIN and
    has tc and the nftables binding (both VMs; never the browser desktop)."""
    why = unavailable()
    if why:
        log.info("network effects not offered: %s", why)
        return []
    return [NetworkReorder()]
