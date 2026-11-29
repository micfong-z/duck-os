"""Out of Sync agent: runs inside the guest, dials out to the control server.

    python3 -m oos_agent --server ws://control:8080/agent

Safety behaviour that does not depend on the server:
  * every effect has a time limit on the monotonic clock (core.Runtime.ttl_loop)
  * dead-man: no frame from the server for DEADMAN_S seconds -> everything off
  * panic chord: both Shift keys + Esc, read before any transform -> everything off and held
  * SIGTERM / SIGINT -> everything off, then exit
"""
from __future__ import annotations

import argparse
import asyncio
import collections
import json
import logging
import os
import signal
import subprocess
import time

import aiohttp

from . import core, effects
from .challenge import ChallengeRunner
from .core import Runtime
from .inputpipe import InputState
from .rfbproxy import RfbProxy

log = logging.getLogger("oos.agent")
try:        # shows and sounds each resync challenge (it subscribes to challenge.ON_START); optional
    from . import beatview  # noqa: F401
except Exception:           # a bug in the view must never stop the safety core from starting
    log.exception("the resync beat view is unavailable; challenges still work")
HEARTBEAT_S = 3.0
DEADMAN_S = 10.0
VERSION = "0.1.0"

_screen = {"at": 0.0, "size": (1280, 720)}


def screen_size():
    """Display size, re-read at most every 5 s."""
    now = time.monotonic()
    if now - _screen["at"] > 5:
        _screen["at"] = now
        try:
            out = subprocess.run(["xdotool", "getdisplaygeometry"], capture_output=True, text=True, timeout=2).stdout.split()
            _screen["size"] = (int(out[0]), int(out[1]))
        except Exception:
            pass
    return _screen["size"]


class Control:
    def __init__(self, rt: Runtime, url: str, token: str, runner: ChallengeRunner = None):
        self.rt, self.url, self.token, self.runner = rt, url, token, runner
        self.ws = None
        self.last_rx = time.monotonic()
        self.acks = collections.OrderedDict()        # command id -> ack, for idempotency
        self.outbox: asyncio.Queue = asyncio.Queue()
        self.n = 0
        rt.on_change = lambda: self.outbox.put_nowait({"t": "state", **rt.state()})
        rt.on_event = lambda ev: self.outbox.put_nowait({"t": "event", **ev})

    def _frame(self, body: dict) -> str:
        self.n += 1
        return json.dumps({"v": 1, "id": f"m_{self.n}", "ts": int(time.time() * 1000), **body})

    async def _handle(self, msg: dict) -> None:
        t, mid = msg.get("t"), msg.get("id")
        if t in ("welcome", "pong"):
            return
        if mid in self.acks:
            ack = self.acks[mid]
        else:
            if t == "enable":
                solo = getattr(self.rt.registry.get(msg.get("effect")), "solo", False) and self.runner is not None
                if solo and self.runner.running():
                    ack = {"ok": False, "code": "busy"}              # the resync challenge has the screen
                else:
                    if solo:
                        self.runner.cancel()        # a result banner still up must not end up in its screen grab
                    ack = await self.rt.enable(msg.get("effect"), msg.get("params"), msg.get("ttl_ms"),
                                               msg.get("epoch", 0), msg.get("activation"))
            elif t == "disable":
                ack = await self.rt.disable(msg.get("activation"))
            elif t == "stop_all":
                ack = await self.rt.stop_all("stop_all", msg.get("epoch"), bool(msg.get("hold")))
            elif t == "resume":
                ack = await self.rt.resume(msg.get("epoch"))
            elif t == "test_mode":                                   # TEMPORARY (test mode)
                ack = await self.rt.set_test_mode(bool(msg.get("on")))
            elif t == "round":
                ack = await self.rt.set_round(bool(msg.get("on")))
                if not msg.get("on") and self.runner is not None:
                    self.runner.cancel()            # the server drops a running challenge with the round
            elif t == "challenge":
                if self.rt.held:
                    ack = {"ok": False, "code": "held"}
                elif self.rt.solo is not None:
                    ack = {"ok": False, "code": "busy"}              # the rm -rf has the screen to itself
                elif self.runner is None:
                    ack = {"ok": False, "code": "unknown_type"}
                else:
                    ack = self.runner.start(msg.get("challenge"), msg.get("target", ""), msg.get("bpm", 100),
                                            msg.get("beats", 8), msg.get("tolerance_ms", 120), msg.get("need", 6))
            else:
                ack = {"ok": False, "code": "unknown_type"}
            if mid:
                self.acks[mid] = ack
                while len(self.acks) > 256:
                    self.acks.popitem(last=False)
        await self.ws.send_str(self._frame({"t": "ack", "re": mid, **ack}))

    async def _sender(self) -> None:
        while True:
            try:
                body = await asyncio.wait_for(self.outbox.get(), HEARTBEAT_S)
            except asyncio.TimeoutError:
                body = {"t": "state", **self.rt.state()}             # heartbeat
            await self.ws.send_str(self._frame(body))

    async def run(self) -> None:
        backoff = 0.5
        while True:
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.ws_connect(
                            self.url, headers={"Authorization": f"Bearer {self.token}"},
                            max_msg_size=65536) as ws:
                        self.ws, backoff = ws, 0.5
                        self.last_rx = time.monotonic()
                        while not self.outbox.empty():
                            self.outbox.get_nowait()
                        await ws.send_str(self._frame({
                            "t": "hello", "agent": {"name": "oos-agent", "version": VERSION},
                            "min_epoch": self.rt.min_epoch, "manifest": self.rt.manifest(),
                            "state": self.rt.state()}))
                        log.info("connected to %s", self.url)
                        sender = asyncio.create_task(self._sender())
                        try:
                            async for frame in ws:
                                if frame.type != aiohttp.WSMsgType.TEXT:
                                    break
                                self.last_rx = time.monotonic()
                                try:
                                    msg = json.loads(frame.data)
                                except ValueError:
                                    continue
                                if isinstance(msg, dict):
                                    await self._handle(msg)
                        finally:
                            sender.cancel()
            except (aiohttp.ClientError, OSError, asyncio.TimeoutError) as exc:
                log.warning("control connection: %s", exc)
            self.ws = None
            await asyncio.sleep(backoff)
            backoff = min(8.0, backoff * 2)

    async def deadman(self) -> None:
        while True:
            await asyncio.sleep(0.5)
            if self.rt.active and time.monotonic() - self.last_rx > DEADMAN_S:
                log.warning("dead-man: no server frame for %.0f s, reverting everything", DEADMAN_S)
                await self.rt.stop_all("deadman")


async def amain(args) -> None:
    state = InputState()
    rt = Runtime(effects.build(state, screen_size),
                 allow_test_mode=os.environ.get("OOS_ALLOW_TEST_MODE") == "1")   # TEMPORARY (test mode)
    loop = asyncio.get_running_loop()
    state.on_panic = lambda: loop.create_task(rt.stop_all("panic", hold=True))
    control: Control
    runner = ChallengeRunner(
        on_request=lambda: control.outbox.put_nowait({"t": "event", "kind": "resync_request"}),
        on_result=lambda res: control.outbox.put_nowait({"t": "event", "kind": "challenge_result", **res}))
    core.EMIT = lambda ev: control.outbox.put_nowait({"t": "event", **ev})    # effects' own events (core.emit): the joke
    state.interceptor = runner.key
    rt.on_stop_all = runner.cancel
    control = Control(rt, args.server, args.token, runner)

    stopping = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stopping.set)

    tasks = [asyncio.create_task(rt.ttl_loop()), asyncio.create_task(control.run()),
             asyncio.create_task(control.deadman())]
    if args.rfb_listen:
        tasks.append(asyncio.create_task(RfbProxy(state, screen_size, args.rfb_listen, args.rfb_upstream).serve()))
    if args.evdev:
        from .evdevpipe import EvdevPipe                     # needs python3-evdev, only in the VM
        tasks.append(asyncio.create_task(EvdevPipe(state, screen_size).serve()))
    await stopping.wait()
    log.info("shutting down: reverting every effect")
    await rt.stop_all("shutdown")
    state.reset()
    for task in tasks:
        task.cancel()


def main() -> None:
    parser = argparse.ArgumentParser(prog="oos_agent")
    parser.add_argument("--server", default=os.environ.get("OOS_SERVER", "ws://127.0.0.1:8080/agent"))
    parser.add_argument("--token", default=os.environ.get("OOS_AGENT_TOKEN", ""))
    parser.add_argument("--rfb-listen", type=int, default=int(os.environ.get("OOS_RFB_LISTEN", "0")),
                        help="container desktop only: run the VNC input proxy on this port")
    parser.add_argument("--rfb-upstream", type=int, default=int(os.environ.get("OOS_RFB_UPSTREAM", "5901")))
    parser.add_argument("--evdev", action="store_true", default=os.environ.get("OOS_EVDEV") == "1",
                        help="VM only: grab the kernel keyboards and pointers and re-emit through /dev/uinput (root)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    if not args.token:
        parser.error("no agent token: set OOS_AGENT_TOKEN or pass --token")
    asyncio.run(amain(args))


if __name__ == "__main__":
    main()
