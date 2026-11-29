#!/usr/bin/env python3
"""Measuring tools for the network effect's checks (test_network.py, e2e_network.py). Not a
test itself: tools/mvp test only runs test_*.py and e2e_*.py.

Everything is measured the way the volunteer would feel it, as the desktop user: ping replies
(how late, how uneven, how many out of order) and a held HTTP connection to the control server
(a stand-in for the agent's heartbeat, which must never wait). No ping binary is needed: the
probes use the kernel's unprivileged ICMP sockets, run as the user through runuser.

    python3 netcheck.py ping HOST COUNT INTERVAL_S      -> one JSON line
    python3 netcheck.py hb HOST PORT SECONDS PATH       -> one JSON line
"""
import http.client
import json
import os
import re
import shutil
import socket
import statistics
import struct
import subprocess
import sys
import time

HERE = os.path.abspath(__file__)
SBIN = os.environ.get("PATH", "") + ":/usr/local/sbin:/usr/sbin:/sbin"


def tool(name):
    return shutil.which(name, path=SBIN)


def _as(user, argv):
    """argv run as user (None: as we are)."""
    if user is None:
        return argv
    return ["runuser", "-u", user, "--"] + argv


# ---- probes, run in a child process as the user ---------------------------------------------

def _ping(host, count, interval):
    """Echo requests over an unprivileged ICMP socket. Reports what arrived, in arrival order."""
    info = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    v4 = [i for i in info if i[0] == socket.AF_INET]
    fam, addr = (socket.AF_INET, v4[0][4][0]) if v4 else (socket.AF_INET6, info[0][4][0])
    proto = socket.IPPROTO_ICMP if fam == socket.AF_INET else socket.IPPROTO_ICMPV6
    kind = 8 if fam == socket.AF_INET else 128
    s = socket.socket(fam, socket.SOCK_DGRAM, proto)
    s.setblocking(False)
    sent, got = {}, []                      # seq -> send time; [(seq, rtt_ms)] in arrival order
    seen = set()
    dups = 0
    start = time.monotonic()
    deadline = start + count * interval + 3.0
    seq = 0
    while time.monotonic() < deadline and len(seen) < count:
        now = time.monotonic()
        if seq < count and now >= start + seq * interval:
            s.sendto(struct.pack("!BBHHH", kind, 0, 0, 0, seq) + b"oos-net-probe", (addr, 0))
            sent[seq] = time.monotonic()
            seq += 1
            continue
        try:
            data = s.recv(2048)
        except BlockingIOError:
            time.sleep(0.001)
            continue
        if len(data) < 8:
            continue
        rseq = struct.unpack("!H", data[6:8])[0]
        if rseq not in sent:
            continue
        if rseq in seen:
            dups += 1
            continue
        seen.add(rseq)
        got.append((rseq, (time.monotonic() - sent[rseq]) * 1000))
    reordered, top = 0, -1
    for rseq, _ in got:
        if rseq < top:
            reordered += 1
        top = max(top, rseq)
    rtts = [r for _, r in got]
    return {"addr": addr, "sent": seq, "recv": len(got), "dup": dups, "reordered": reordered,
            "mean": statistics.mean(rtts) if rtts else None,
            "sd": statistics.pstdev(rtts) if rtts else None,
            "min": min(rtts) if rtts else None, "max": max(rtts) if rtts else None}


def _heartbeat(host, port, seconds, path):
    """One held keep-alive connection, a small GET every 50 ms, like the agent's heartbeat."""
    conn = http.client.HTTPConnection(host, port, timeout=10)
    end = time.monotonic() + seconds
    last = time.monotonic()
    n, max_gap, max_rtt, errors = 0, 0.0, 0.0, 0
    while time.monotonic() < end:
        t0 = time.monotonic()
        try:
            conn.request("GET", path)
            conn.getresponse().read()
        except (OSError, http.client.HTTPException):
            errors += 1
            conn.close()
            conn = http.client.HTTPConnection(host, port, timeout=10)
            time.sleep(0.05)
            continue
        t1 = time.monotonic()
        n += 1
        max_rtt, max_gap, last = max(max_rtt, t1 - t0), max(max_gap, t1 - last), t1
        time.sleep(max(0.0, 0.05 - (t1 - t0)))
    return {"requests": n, "errors": errors, "max_gap_ms": max_gap * 1000, "max_rtt_ms": max_rtt * 1000}


# ---- what the tests call --------------------------------------------------------------------

def ping(host, count=60, interval=0.05, user=None):
    """Ping stats as user (None: as us). {} if the probe could not run."""
    out = subprocess.run(_as(user, [sys.executable, HERE, "ping", host, str(count), str(interval)]),
                         capture_output=True, text=True, timeout=count * interval + 20)
    try:
        return json.loads(out.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"error": (out.stderr or out.stdout).strip()[-300:]}


def heartbeat(host, port, seconds, user=None, path="/api/info"):
    """Start the heartbeat stand-in; finish(proc) gives its result."""
    return subprocess.Popen(_as(user, [sys.executable, HERE, "hb", host, str(port), str(seconds), path]),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def finish(proc, timeout=60):
    out, err = proc.communicate(timeout=timeout)
    try:
        return json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"error": (err or out).strip()[-300:]}


def _addr(host):
    """host's address as the ping probe picks it (IPv4 first). "" if it does not resolve."""
    try:
        info = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except (OSError, UnicodeError):
        return ""
    v4 = [i for i in info if i[0] == socket.AF_INET]
    return (v4 or info)[0][4][0] if info else ""


def route_dev(addr):
    """The interface the kernel sends packets for addr through ("" if none)."""
    out = subprocess.run([tool("ip") or "ip", "route", "get", addr], capture_output=True, text=True).stdout.split()
    return out[out.index("dev") + 1] if "dev" in out[:-1] else ""


def default_devs():
    """Every interface an IPv4 or IPv6 default route leaves through: the ones the effect shapes."""
    devs = set()
    for family in ("-4", "-6"):
        words = subprocess.run([tool("ip") or "ip", "-o", family, "route", "show", "default"],
                               capture_output=True, text=True).stdout.split()
        devs.update(words[i + 1] for i in range(len(words) - 1) if words[i] == "dev")
    return sorted(devs)


def default_gateway():
    words = subprocess.run([tool("ip") or "ip", "-4", "route", "show", "default"],
                           capture_output=True, text=True).stdout.split()
    return words[words.index("via") + 1] if "via" in words[:-1] else ""


def ping_target(host, user):
    """Something the effect shapes that answers the user's pings: host (the control server) if
    its route leaves through a default-route interface and it answers, else the default gateway
    (QEMU's 10.0.2.2; Docker Desktop's host-gateway may not answer ICMP). A server on loopback
    is never shaped. Returns (target, "") or ("", why not)."""
    devs, why = default_devs(), []
    for cand in dict.fromkeys(c for c in (host, default_gateway()) if c):
        addr = _addr(cand)
        if not addr:
            why.append(f"{cand} does not resolve")
            continue
        dev = route_dev(addr)
        if dev not in devs:
            why.append(f"{cand} is reached through {dev or 'no interface'}, not a default route ({', '.join(devs) or 'none'})")
            continue
        probe = ping(cand, 5, 0.05, user)
        if probe.get("recv"):
            return cand, ""
        why.append(f"{cand} does not answer {user or 'our'} pings ({probe.get('error') or 'no reply'})"[:200])
    return "", "; ".join(why) or "no default route"


def fmt(stats):
    if not stats or stats.get("mean") is None:
        return f"no replies {stats}"
    return (f"mean {stats['mean']:.0f} ms, sd {stats['sd']:.0f}, max {stats['max']:.0f}, "
            f"{stats['reordered']}/{stats['recv']} out of order")


def nft_ruleset():
    """The whole nft ruleset, counters blanked. None if it cannot be read."""
    if tool("nft"):
        out = subprocess.run([tool("nft"), "list", "ruleset"], capture_output=True, text=True)
        text = out.stdout if out.returncode == 0 else None
    else:
        try:
            import nftables
            rc, text, _ = nftables.Nftables().cmd("list ruleset")
            text = text if rc == 0 else None
        except Exception:
            text = None
    if text is None:
        return None
    return re.sub(r"packets \d+ bytes \d+", "packets - bytes -", text)


def qdiscs():
    return subprocess.run([tool("tc") or "tc", "qdisc", "show"], capture_output=True, text=True).stdout


def kernel_state():
    """What the effect may change: every qdisc and the nft ruleset (counters blanked)."""
    return qdiscs() + "\n----\n" + str(nft_ruleset())


def our_table():
    """True if table inet oos_net exists."""
    return "table inet oos_net" in (nft_ruleset() or "")


def our_qdisc():
    """Interfaces whose root qdisc is ours (prio 6f6f:)."""
    return [l.split()[4] for l in qdiscs().splitlines() if l.startswith("qdisc prio 6f6f: dev ")]


def has_net_admin():
    try:
        with open("/proc/self/status") as fh:
            caps = next(l for l in fh if l.startswith("CapEff:")).split()[1]
        return bool(int(caps, 16) >> 12 & 1)
    except (OSError, StopIteration, ValueError, IndexError):
        return False


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "ping":
        print(json.dumps(_ping(sys.argv[2], int(sys.argv[3]), float(sys.argv[4]))))
    elif cmd == "hb":
        print(json.dumps(_heartbeat(sys.argv[2], int(sys.argv[3]), float(sys.argv[4]), sys.argv[5])))
