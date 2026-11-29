#!/usr/bin/env python3
"""Checks on the two input sources themselves, with no desktop: the RFB proxy (browser desktop) and
the evdev pipe (the VM). They feed the shared InputState and must survive whatever it hands them.

    in the container: python3 /opt/oos/tests/test_input_paths.py      (tools/mvp test runs it)

The RFB part runs the real RfbProxy on localhost between a fake viewer and a fake VNC server. The
evdev part needs python3-evdev (in the image) and drives EvdevPipe with a fake device and fake
uinput outputs, so it needs no /dev/uinput.
"""
import asyncio
import socket
import struct
import sys

from oos_agent.inputpipe import InputState
from oos_agent.rfbproxy import RfbProxy

results = []
W, H = 1280, 720


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<62} {detail}", flush=True)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Upstream:
    """A VNC server that records what the proxy sends it, parsed into (type, fields) messages."""

    def __init__(self):
        self.conns = []                                  # one byte buffer per proxied connection

    async def handle(self, reader, writer):
        data = bytearray()
        self.conns.append(data)
        try:
            while chunk := await reader.read(65536):
                data.extend(chunk)
        except ConnectionError:
            pass

    def keys(self):
        """Every KeyEvent the proxy sent, as (down, keysym)."""
        out = []
        for data in self.conns:
            buf, i = bytes(data), 14
            while i < len(buf):
                if buf[i] == 5:
                    i += 6
                elif buf[i] == 4:
                    out.append(struct.unpack(">BxxI", buf[i + 1:i + 8]))
                    i += 8
                else:
                    break
        return out

    def pointers(self):
        out = []
        for data in self.conns:
            buf, i = bytes(data), 14                     # version (12), security type, ClientInit
            while i < len(buf):
                if buf[i] == 5:
                    out.append(struct.unpack(">BHH", buf[i + 1:i + 6]))
                    i += 6
                elif buf[i] == 4:
                    i += 8
                else:
                    break
        return out


async def viewer(port):
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(b"RFB 003.008\n" + b"\x01" + b"\x01")
    return reader, writer


async def pointer(writer, x, y, mask=0):
    """Send one PointerEvent. A connection the proxy dropped is reported by the checks, not raised."""
    try:
        writer.write(struct.pack(">BBHH", 5, mask, x, y))
        await writer.drain()
    except ConnectionError:
        pass


async def open_at_eof(reader, wait=0.2):
    """True if the proxy has closed this viewer's connection."""
    try:
        return await asyncio.wait_for(reader.read(1), wait) == b""
    except asyncio.TimeoutError:
        return False


async def rfb():
    up = Upstream()
    upstream = await asyncio.start_server(up.handle, "127.0.0.1", 0)
    port = free_port()
    st = InputState()
    proxy = RfbProxy(st, lambda: (W, H), listen_port=port, upstream_port=upstream.sockets[0].getsockname()[1])
    serving = asyncio.create_task(proxy.serve())
    await asyncio.sleep(0.2)
    reader, writer = await viewer(port)
    await pointer(writer, 640, 400)
    await asyncio.sleep(0.1)

    # The drunk cursor (most wobble), flicked up at the top panel: the spring overshoots past y=0.
    st.ptr_drunk, st.ptr_drunk_damping = True, 2.5
    for y in (302, 205, 107, 10):
        await pointer(writer, 640, y)
        await asyncio.sleep(0.01)
    await asyncio.sleep(1.0)
    check("rfb: the viewer stays connected through an overshoot", not await open_at_eof(reader))
    n = len(up.pointers())
    await pointer(writer, 640, 400)                      # back down: the spring must follow on its own
    await asyncio.sleep(0.6)
    moved = up.pointers()[n:]
    check("rfb: the ticker still moves the drunk pointer afterwards", len(moved) > 5,
          f"{len(moved)} pointer events in 0.6 s")
    check("rfb: and the viewer is still connected", not await open_at_eof(reader))
    ys = [y for _, _, y in up.pointers()]
    check("rfb: the pointer pinned at the top edge, never past it", ys and 0 in ys and max(ys) < H,
          f"min y {min(ys) if ys else None}, max y {max(ys) if ys else None}")
    st.ptr_drunk = False
    await asyncio.sleep(0.1)

    # One bad event must not take the proxy down: neither the ticker nor the connection.
    real_tick, real_map = st.pointer_tick, st.map_pointer
    boom = {"tick": 1, "map": 1}

    def bad_tick(*a, **k):
        if boom["tick"]:
            boom["tick"] -= 1
            raise ValueError("a bad tick")
        return real_tick(*a, **k)

    def bad_map(*a, **k):
        if boom["map"]:
            boom["map"] -= 1
            raise ValueError("a bad pointer event")
        return real_map(*a, **k)

    writer.close()
    reader, writer = await viewer(port)                  # a fresh viewer, whatever happened above
    await asyncio.sleep(0.1)
    st.pointer_tick, st.map_pointer = bad_tick, bad_map
    await asyncio.sleep(0.1)
    await pointer(writer, 100, 100)                      # this one raises inside the proxy
    await pointer(writer, 200, 150)                      # this one must still go through
    await asyncio.sleep(0.2)
    check("rfb: an event that raises is dropped, the connection lives",
          not await open_at_eof(reader) and up.pointers()[-1][1:] == (200, 150), str(up.pointers()[-1:]))
    st.ptr_drunk = True
    n = len(up.pointers())
    await pointer(writer, 900, 150)
    await asyncio.sleep(0.5)
    check("rfb: the ticker survived a tick that raised", len(up.pointers()) - n > 5,
          f"{len(up.pointers()) - n} pointer events in 0.5 s")
    st.ptr_drunk = False
    st.pointer_tick, st.map_pointer = real_tick, real_map

    # A viewer that goes away with Ctrl held (a page reload) never sends its release. That must not
    # leave the proxy thinking Ctrl is down, or every key troll would stop for good.
    st.key_shift = 1
    writer.write(struct.pack(">BBxxI", 4, 1, 0xFFE3))   # Ctrl down
    await writer.drain()
    await asyncio.sleep(0.1)
    writer.close()
    await asyncio.sleep(0.2)
    reader, writer = await viewer(port)
    await asyncio.sleep(0.1)
    n = len(up.keys())
    writer.write(struct.pack(">BBxxI", 4, 1, ord("c")) + struct.pack(">BBxxI", 4, 0, ord("c")))
    await writer.drain()
    await asyncio.sleep(0.2)
    got = [chr(k) for down, k in up.keys()[n:] if down]
    check("rfb: a viewer gone with Ctrl held does not leave Ctrl held", got == ["d"], str(got))
    st.key_shift = 0

    writer.close()
    serving.cancel()
    upstream.close()
    try:
        await serving
    except (asyncio.CancelledError, Exception):
        pass


class FakeOut:
    """Stands in for a uinput device: records every event written."""

    def __init__(self):
        self.events = []

    def write(self, etype, code, value):
        self.events.append((etype, code, value))

    def syn(self):
        pass


class FakeDevice:
    name = "fake input"

    def __init__(self, events):
        self.events = events

    def capabilities(self, absinfo=False):
        return {}

    async def async_read_loop(self):
        for ev in self.events:
            yield ev
            await asyncio.sleep(0)


async def evdev_path():
    try:
        import evdev
        from evdev import ecodes as E
        from oos_agent.evdevpipe import KEYSYM, EvdevPipe, to_keycode, to_keysym
    except ImportError as exc:
        print(f"SKIP  evdev checks: {exc} (they run in the container image)")
        return

    def ev(etype, code, value):
        return evdev.InputEvent(0, 0, etype, code, value)

    def pipe_for(st):
        pipe = EvdevPipe(st, lambda: (W, H))
        pipe.kbd, pipe.ptr = FakeOut(), FakeOut()
        return pipe

    async def feed(pipe, events):
        await pipe._read(FakeDevice(events))
        await asyncio.sleep(0.02)                        # let call_at deliver

    mods = [E.KEY_LEFTCTRL, E.KEY_RIGHTCTRL, E.KEY_LEFTALT, E.KEY_RIGHTALT, E.KEY_LEFTMETA, E.KEY_RIGHTMETA]
    check("evdev: modifier keys round-trip through keysyms",
          all(code in KEYSYM and to_keycode(to_keysym(code), 0) == code for code in mods))

    # -- shortcuts keep their key under the off-by-one troll --
    st = InputState(key_shift=1)
    pipe = pipe_for(st)
    bad = []
    for mod in mods:
        pipe.kbd.events.clear()
        await feed(pipe, [ev(E.EV_KEY, mod, 1), ev(E.EV_KEY, E.KEY_C, 1), ev(E.EV_KEY, E.KEY_C, 0),
                          ev(E.EV_KEY, mod, 0)])
        keys = [(c, v) for t, c, v in pipe.kbd.events if t == E.EV_KEY]
        if keys != [(mod, 1), (E.KEY_C, 1), (E.KEY_C, 0), (mod, 0)]:
            bad.append(f"{E.KEY[mod]}: {keys}")
    check("evdev: Ctrl/Alt/Super + C reaches the desktop as C", not bad, "; ".join(bad[:2]))
    pipe.kbd.events.clear()
    await feed(pipe, [ev(E.EV_KEY, E.KEY_C, 1), ev(E.EV_KEY, E.KEY_C, 0)])
    keys = [(c, v) for t, c, v in pipe.kbd.events if t == E.EV_KEY]
    check("evdev: C alone still arrives as D", keys == [(E.KEY_D, 1), (E.KEY_D, 0)], str(keys))

    # -- the wheel honours input_blocked (the fake crash and reboot) --
    st = InputState()
    pipe = pipe_for(st)
    wheel = [ev(E.EV_REL, E.REL_WHEEL, -1), ev(E.EV_SYN, 0, 0), ev(E.EV_REL, E.REL_HWHEEL, 1), ev(E.EV_SYN, 0, 0)]
    st.input_blocked = True
    await feed(pipe, wheel)
    rel = [e for e in pipe.ptr.events if e[0] == E.EV_REL]
    check("evdev: blocked, the wheel reaches nothing", rel == [], str(rel))
    st.input_blocked = False
    pipe.ptr.events.clear()
    await feed(pipe, wheel)
    rel = [e for e in pipe.ptr.events if e[0] == E.EV_REL]
    check("evdev: unblocked, the wheel goes through", rel == [(E.EV_REL, E.REL_WHEEL, -1), (E.EV_REL, E.REL_HWHEEL, 1)],
          str(rel))

    # -- every absolute position written stays in range, drunk cursor or not --
    st = InputState()
    pipe = pipe_for(st)
    pipe._write_pointer(0, -150, 900)
    pipe._write_pointer(0, W + 40, -3)
    absv = [v for t, c, v in pipe.ptr.events if t == E.EV_ABS]
    check("evdev: off-screen positions are written as the edge", absv == [0, 32767, 32767, 0], str(absv))

    st = InputState()
    pipe = pipe_for(st)
    pipe.hand = [640.0, 400.0]
    await feed(pipe, [ev(E.EV_REL, E.REL_Y, 0), ev(E.EV_SYN, 0, 0)])
    st.ptr_drunk, st.ptr_drunk_damping = True, 2.5
    ticker = asyncio.create_task(pipe._tick())
    for _ in range(4):                                   # a 40 ms flick up to the top panel
        await feed(pipe, [ev(E.EV_REL, E.REL_Y, -98), ev(E.EV_SYN, 0, 0)])
        await asyncio.sleep(0.01)
    await asyncio.sleep(1.0)
    ticker.cancel()
    ys = [v for t, c, v in pipe.ptr.events if t == E.EV_ABS and c == E.ABS_Y]
    check("evdev: the drunk cursor flung at the top stays in range", ys and min(ys) >= 0 and 0 in ys,
          f"min ABS_Y {min(ys) if ys else None}")

    # -- one event that raises does not end the device's read loop --
    st = InputState()
    pipe = pipe_for(st)
    real = st.map_key
    calls = {"n": 0}

    def flaky(sym, down):
        calls["n"] += 1
        if calls["n"] == 1:
            raise ValueError("a bad key")
        return real(sym, down)

    st.map_key = flaky
    try:
        await feed(pipe, [ev(E.EV_KEY, E.KEY_A, 1), ev(E.EV_KEY, E.KEY_B, 1), ev(E.EV_KEY, E.KEY_B, 0)])
        died = ""
    except Exception as exc:                             # the read loop ended: the keyboard is dead
        died = f"read loop died: {exc!r}"
    keys = [(c, v) for t, c, v in pipe.kbd.events if t == E.EV_KEY]
    check("evdev: a key that raises is dropped, later keys still arrive",
          not died and keys == [(E.KEY_B, 1), (E.KEY_B, 0)], died or str(keys))


async def main():
    await rfb()
    await evdev_path()


asyncio.run(main())
print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if results and all(results) else 1)
