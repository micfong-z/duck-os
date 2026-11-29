"""RFB (VNC) proxy: the input source for the container desktop.

It sits between websockify/noVNC and the VNC server. Server-to-client bytes
pass through untouched. Client-to-server messages are parsed so key and pointer
events can be delayed or transformed according to InputState.

It also removes the cursor pseudo-encodings from the client's SetEncodings, so
the VNC server draws the pointer into the framebuffer. Without that the browser
draws its own cursor at the real mouse position and a lagging or mirrored
pointer would be invisible.

In a real VM this file is not used: evdevpipe.py does the same job on kernel
input devices.
"""
from __future__ import annotations

import asyncio
import collections
import logging
import struct
import time
from typing import Callable, Tuple

from .inputpipe import InputState

log = logging.getLogger("oos.rfb")

# Cursor, XCursor, cursor-with-alpha, VMware cursor, VMware cursor position,
# QEMU extended key event (so keys always arrive as plain keysym KeyEvents).
STRIP_ENCODINGS = {-239, -240, -314, 0x574D5664, 0x574D5666, -258}
TICK_S = 0.01
COMPLAIN_S = 5.0                # an error that repeats is logged at most this often


def pointer_event(mask: int, x: int, y: int) -> bytes:
    """A PointerEvent message. Its fields are unsigned, so clamp: no position may raise here."""
    return struct.pack(">BBHH", 5, mask & 0xFF, max(0, min(0xFFFF, x)), max(0, min(0xFFFF, y)))


class RfbProxy:
    def __init__(self, state: InputState, geometry: Callable[[], Tuple[int, int]],
                 listen_port: int = 5902, upstream_port: int = 5901):
        self.state = state
        self.geometry = geometry
        self.listen_port = listen_port
        self.upstream_port = upstream_port
        self.clients = 0
        self._pending: dict = {}
        self._ptr_writer = None         # the upstream of the connection the hand last moved on
        self._complained = {}           # what -> when it was last logged
        state.flushers.append(self.flush)

    async def serve(self) -> None:
        server = await asyncio.start_server(self._handle, "0.0.0.0", self.listen_port)
        log.info("rfb proxy on :%d -> :%d", self.listen_port, self.upstream_port)
        ticker = asyncio.create_task(self._tick())
        try:
            async with server:
                await server.serve_forever()
        finally:
            ticker.cancel()

    async def _tick(self) -> None:
        """Send pointer motion that effects make between real events (InputState.pointer_tick)."""
        while True:
            await asyncio.sleep(TICK_S)
            try:                        # one bad tick must never stop the ticker for good
                ev = self.state.pointer_tick()
                w = self._ptr_writer
                if ev and w is not None and not w.is_closing():
                    self._emit(w, "ptr", pointer_event(*ev), self.state.ptr_delay_ms)
            except Exception:
                self._complain("pointer tick")

    def _complain(self, what: str) -> None:
        """Log the exception being handled, but at most once per COMPLAIN_S for the same thing."""
        now = time.monotonic()
        if now - self._complained.get(what, -COMPLAIN_S) >= COMPLAIN_S:
            self._complained[what] = now
            log.exception("%s failed; dropped it and carrying on", what)

    async def _handle(self, creader, cwriter) -> None:
        try:
            ureader, uwriter = await asyncio.open_connection("127.0.0.1", self.upstream_port)
        except OSError as exc:
            log.warning("upstream VNC not reachable: %s", exc)
            cwriter.close()
            return
        self.clients += 1
        tasks = [asyncio.create_task(self._raw(ureader, cwriter)),
                 asyncio.create_task(self._client_to_server(creader, uwriter))]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            self.clients -= 1
            for task in tasks:
                task.cancel()
            for writer in (cwriter, uwriter):
                try:
                    writer.close()
                except Exception:
                    pass

    @staticmethod
    async def _raw(reader, writer) -> None:
        try:
            while data := await reader.read(65536):
                writer.write(data)
                await writer.drain()
        except (ConnectionError, asyncio.IncompleteReadError):
            pass

    def _emit(self, writer, cls: str, msg: bytes, delay_ms: int) -> None:
        loop = asyncio.get_running_loop()
        at = self.state.release_time(cls, delay_ms)
        queue = self._pending.setdefault(cls, collections.deque())
        item = [None, writer, msg]

        def send() -> None:
            # Release times never decrease within a class, so the due item is at the front.
            if queue and queue[0] is item:
                queue.popleft()
            if not writer.is_closing():
                writer.write(msg)

        item[0] = loop.call_at(loop.time() + max(0.0, at - time.monotonic()), send)
        queue.append(item)

    def flush(self, cls: str) -> None:
        queue = self._pending.get(cls)
        while queue:
            handle, writer, msg = queue.popleft()
            handle.cancel()
            if not writer.is_closing():
                writer.write(msg)

    async def _client_to_server(self, r, w) -> None:
        rd = r.readexactly
        held = set()                                    # keys this viewer has down right now
        try:
            version = await rd(12)                      # b"RFB 003.008\n"
            w.write(version)
            if int(version[8:11]) >= 7:
                w.write(await rd(1))                    # security type (None)
            w.write(await rd(1))                        # ClientInit
            while True:
                t = (await rd(1))[0]
                if t == 4:                              # KeyEvent
                    down, keysym = struct.unpack(">BxxI", await rd(7))
                    (held.add if down else held.discard)(keysym)
                    try:                                # the message is read: a failure drops only it
                        self.state.observe_raw_key(keysym, bool(down))
                        if not self.state.intercept(keysym, bool(down)):
                            mapped = self.state.map_key(keysym, bool(down))
                            self._emit(w, "key", struct.pack(">BBxxI", 4, down, mapped),
                                       self.state.key_delay_ms)
                            for extra, extra_down in self.state.take_after():   # same queue: never ahead
                                self._emit(w, "key", struct.pack(">BBxxI", 4, int(extra_down), extra),
                                           self.state.key_delay_ms)
                    except Exception:
                        self._complain("key event")
                elif t == 5:                            # PointerEvent
                    mask, x, y = struct.unpack(">BHH", await rd(5))
                    self._ptr_writer = w
                    try:                                # the message is read: a failure drops only it
                        width, height = self.geometry()
                        out = self.state.map_pointer(mask, x, y, width, height)
                        if out is not None:
                            self._emit(w, "ptr", pointer_event(*out), self.state.ptr_delay_ms)
                    except Exception:
                        self._complain("pointer event")
                elif t == 2:                            # SetEncodings
                    (count,) = struct.unpack(">xH", await rd(3))
                    encodings = struct.unpack(f">{count}i", await rd(4 * count))
                    kept = [e for e in encodings if e not in STRIP_ENCODINGS]
                    w.write(struct.pack(">BxH", 2, len(kept)) + struct.pack(f">{len(kept)}i", *kept))
                elif t == 0:                            # SetPixelFormat
                    w.write(bytes([t]) + await rd(19))
                elif t == 3:                            # FramebufferUpdateRequest
                    w.write(bytes([t]) + await rd(9))
                elif t == 6:                            # ClientCutText (length may be negative: extended clipboard)
                    head = await rd(7)
                    (length,) = struct.unpack(">xxxi", head)
                    w.write(bytes([t]) + head + await rd(abs(length)))
                elif t == 150:                          # EnableContinuousUpdates
                    w.write(bytes([t]) + await rd(9))
                elif t == 248:                          # ClientFence
                    head = await rd(8)
                    w.write(bytes([t]) + head + await rd(head[7]))
                elif t == 251:                          # SetDesktopSize
                    head = await rd(7)
                    w.write(bytes([t]) + head + await rd(16 * head[5]))
                elif t == 250:                          # xvp
                    w.write(bytes([t]) + await rd(3))
                else:
                    # Unknown message: stop parsing rather than corrupt the stream.
                    log.warning("unknown RFB client message %d: passing this connection through raw", t)
                    w.write(bytes([t]))
                    await self._raw(r, w)
                    return
                await w.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            # A viewer that goes away with keys down (a page reload with Ctrl held) never sends their
            # releases. The VNC server lets go of them; InputState must too, or a Ctrl it still thinks
            # is down turns every key troll off (map_key leaves shortcuts alone).
            for keysym in held:
                try:
                    self.state.observe_raw_key(keysym, False)
                    if not self.state.intercept(keysym, False):
                        self.state.map_key(keysym, False)
                except Exception:
                    self._complain("key release")
