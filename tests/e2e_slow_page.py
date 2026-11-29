#!/usr/bin/env python3
"""One phone that stops reading its socket must not freeze the snapshots to every other page.
Runs inside the desktop container: tools/mvp test runs it, or tools/mvp test e2e_slow_page.py.

A judge's phone walks out of the hotspot's range: no FIN, its TCP just stops taking data. Here a raw socket
with a tiny receive buffer joins as a phone and then never reads, so the server's buffers to it fill up.
Meanwhile the operator keeps the room busy (about four snapshots a second) and a normal board must keep
getting snapshots. The server used to send to every page in turn and wait on each, so once the stuck
phone's buffers were full the board, the operator and every phone froze for minutes.
"""
import asyncio
import base64
import os
import socket
import sys
import time
from urllib.parse import urlparse

import aiohttp

sys.path.insert(0, "/opt/oos/tests")
from e2e import SERVER, Client, operator  # noqa: E402

WATCH_S = 40          # the old server froze within about 10 s of the phone going quiet
MAX_GAP_S = 2.5       # a busy room sends a snapshot every 0.25 to 0.75 s
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<56} {detail}", flush=True)


async def join_cookie():
    async with aiohttp.ClientSession() as http:
        async with http.post(SERVER + "/api/join") as r:
            return r.cookies["oos_sid"].value


def stuck_phone(cookie):
    """Opens a phone's websocket by hand, reads the handshake answer and nothing else, ever."""
    url = urlparse(SERVER)
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1024)     # before connect, so the window stays tiny
    s.connect((url.hostname, url.port or 80))
    key = base64.b64encode(os.urandom(16)).decode()
    s.sendall((f"GET /ws?role=player HTTP/1.1\r\nHost: {url.netloc}\r\nUpgrade: websocket\r\n"
               f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n"
               f"Cookie: oos_sid={cookie}\r\n\r\n").encode())
    head = b""
    while b"\r\n\r\n" not in head:
        head += s.recv(1)                                     # one byte at a time: nothing past the headers
    return s, head.split(b"\r\n", 1)[0].decode()


async def run():
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    check("agent online", snap is not None)
    if snap and snap["room"]["held"]:
        await op.call(t="op.resume")
    board = await Client("board").open()
    players0 = (board.snap or {}).get("room", {}).get("players", 0)
    sock, status = stuck_phone(await join_cookie())
    check("a phone joins and then never reads again", "101" in status, status)

    gaps, last, got, players = [], time.monotonic(), 0, []

    async def watch():
        nonlocal last, got
        end = time.monotonic() + WATCH_S
        while time.monotonic() < end:
            try:            # short reads: each ping from the server re-arms a receive's whole timeout
                msg = await board._read(min(1.0, max(0.05, end - time.monotonic())))
            except asyncio.TimeoutError:
                continue
            if msg.get("t") == "snapshot":
                now = time.monotonic()
                gaps.append(now - last)
                last, got = now, got + 1
                players.append(msg["room"].get("players", 0))
        gaps.append(time.monotonic() - last)                  # the silence at the end counts too

    async def busy():
        end = time.monotonic() + WATCH_S
        i = 0
        while time.monotonic() < end:
            i += 1
            await op.call(t="op.pause", on=bool(i % 2))       # every call adds a feed line: a new snapshot
            await asyncio.sleep(0.2)

    try:
        await asyncio.gather(watch(), busy())
        worst = max(gaps) if gaps else WATCH_S
        check(f"the board keeps getting snapshots for {WATCH_S} s", worst < MAX_GAP_S,
              f"{got} snapshots, longest silence {worst:.1f} s")
        check("  ... the stuck phone counted while it was there", max(players or [0]) >= players0 + 1,
              f"players {players0} -> max {max(players or [0])}")
        check("  ... and dropped once it stopped reading", bool(players) and players[-1] == players0,
              f"players at the end {players[-1] if players else '?'}")
    finally:
        sock.close()
        await op.call(t="op.pause", on=False)
        await board.close()
        await op.close()


if __name__ == "__main__":
    asyncio.run(run())
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
