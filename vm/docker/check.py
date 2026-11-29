#!/usr/bin/env python3
"""End-to-end check of the VM container. Run it with vm/up --check (needs vm/agent first).

It runs inside the container as root and drives the VM the way a browser does: a VNC client
on the viewer port (oos-vnc-hw, :5901), so every key and pointer move goes through the
virtual USB keyboard and tablet, the agent's kernel grab and its trolls, and the agent's own
devices into Xorg. What arrives is read back from the desktop, as tests/e2e.py does for the
browser desktop, whose helpers this reuses. The VM's sound is heard the way the viewer page
hears it, through websockify (tests/test_vm_sound.py).
"""
import asyncio
import errno
import os
import socket
import struct
import subprocess
import sys
import time

sys.path.insert(0, "/opt/oos/tests")
import e2e  # noqa: E402
from e2e import Rfb, operator, pointer_at  # noqa: E402
import test_vm_sound as sound  # noqa: E402

from evdev import InputDevice, list_devices  # noqa: E402

XAUTH = "/home/demo/.Xauthority"
e2e.ENV = dict(os.environ, DISPLAY=":0", XAUTHORITY=XAUTH)
e2e.LOG = "/tmp/oos-vm-keylog.txt"
VIEWER_PORT = 5901
VIEWERS_FILE = "/run/oos-vnc-viewers"           # written by oos-vnc-hw
OURS = ("oos-vm-keyboard", "oos-vm-tablet")
FAILED = []
OTHERS = [0]                                    # other viewers connected when the check started


def check(name, ok, detail=""):
    """e2e.check, plus a list of what failed for the last line."""
    e2e.check(name, ok, detail)
    if not ok:
        FAILED.append(name)


def tap(rfb, char, timeout=3.0):
    """e2e.tap, with the logging window brought to the front first: on a desktop that has just
    started, an app that opens late takes the focus, and the key would go to it."""
    keylog_window()
    return e2e.tap(rfb, char, timeout)


def settle(timeout=45.0):
    """Wait for the desktop to finish starting. Its autostart apps (the notes and a terminal)
    open a few seconds after the session, each taking the focus, and a first boot is slower."""
    deadline = time.monotonic() + timeout
    last, since = None, time.monotonic()
    while time.monotonic() < deadline:
        windows = e2e.x("wmctrl", "-l")
        if windows != last:
            last, since = windows, time.monotonic()
        # (XFCE's terminal is titled "Terminal - demo@oos: ~", GNOME's just "demo@oos: ~".)
        elif "notes.txt" in windows and ("Terminal" in windows or "demo@" in windows) and time.monotonic() - since > 3:
            return True
        time.sleep(0.5)
    return False


def other_viewers():
    """How many viewers are connected besides this check (a browser tab, say)."""
    try:
        with open(VIEWERS_FILE) as f:
            return int(f.read())
    except (OSError, ValueError):
        return 0


def keylog_window():
    wid = e2e.find_window("oos-keylog")
    if not wid:
        open(e2e.LOG, "a").close()
        os.chmod(e2e.LOG, 0o666)
        subprocess.Popen(["runuser", "-u", "demo", "--", "env", "DISPLAY=:0", f"XAUTHORITY={XAUTH}",
                          "python3", "/opt/oos/tests/keylog.py", e2e.LOG], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            time.sleep(0.1)
            wid = e2e.find_window("oos-keylog")
            if wid:
                break
    e2e.x("xdotool", "windowactivate", "--sync", wid)
    time.sleep(0.3)
    return wid


def grabbed():
    """Which of our two devices someone (the agent) holds with an exclusive grab."""
    held = []
    for path in list_devices():
        dev = InputDevice(path)
        if dev.name in OURS:
            try:
                dev.grab()
                dev.ungrab()
            except OSError as exc:
                if exc.errno == errno.EBUSY:
                    held.append(dev.name)
        dev.close()
    return sorted(held)


def region(rfb, x0, y0, w=24, h=24):
    """The raw pixels of one region, asked for as a browser would (offering the cursor encodings,
    which oos-vnc-hw must strip). Returns (bytes, encodings received)."""
    rfb.s.sendall(struct.pack(">BxH3i", 2, 3, 0, -239, -314))
    rfb.s.sendall(struct.pack(">BBHHHH", 3, 0, x0, y0, w, h))
    data, encodings = b"", []
    while not encodings:
        kind = rfb._recv(1)[0]
        if kind == 2:                                # bell
            continue
        if kind == 3:                                # server cut text
            rfb._recv(3)
            rfb._recv(struct.unpack(">I", rfb._recv(4))[0])
            continue
        if kind != 0:
            raise ConnectionError(f"unexpected server message {kind}")
        rfb._recv(1)
        for _ in range(struct.unpack(">H", rfb._recv(2))[0]):
            _, _, rw, rh, encoding = struct.unpack(">HHHHi", rfb._recv(12))
            encodings.append(encoding)
            if encoding != 0:
                return b"", encodings                # a cursor rect means the strip failed
            data += rfb._recv(rw * rh * rfb.bpp // 8)
    return data, encodings


def agent_running():
    return subprocess.run(["pgrep", "-f", "python3 -m oos_agen[t]"], capture_output=True).returncode == 0


async def main():
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    check("the VM's agent is online with a manifest", snap, f"{len(snap['menu']) if snap else 0} effects")
    if not snap:
        return
    if snap["room"]["held"]:
        await op.call(t="op.resume")
    await op.call(t="op.test_mode", on=False)
    await op.clear()
    check("the agent holds the keyboard and tablet (kernel grab)", grabbed() == sorted(OURS), str(grabbed()))
    check("the desktop has finished starting (notes and terminal open)", settle())
    others = OTHERS[0] = other_viewers()
    if others:
        print(f"      note: {others} other viewer(s) connected, such as the browser tab vm/up opened. Its mouse"
              " reaches the VM too: keep it off that tab until this ends.", flush=True)

    keylog_window()
    rfb = Rfb(VIEWER_PORT)
    # Send each key at once. Otherwise a key's release can wait ~40 ms behind its press (Nagle),
    # land after the next troll starts, be delayed by it, and trigger X's autorepeat.
    rfb.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    check("the viewer sees a 1280x720 screen", (rfb.width, rfb.height) == (1280, 720), f"{rfb.width}x{rfb.height}")

    # --- keys through the kernel path ------------------------------------------------
    dt, sym = tap(rfb, "a")
    check("a key arrives promptly", dt is not None and dt < 0.2 and sym == "a", f"{sym!r} after {dt and dt * 1000:.0f} ms")
    check("fire keyboard lag", await op.call(t="op.fire", effect="input.key_lag") == "ok")
    dt, sym = tap(rfb, "b")
    check("keyboard lag delays the key ~600 ms", dt is not None and 0.5 <= dt <= 0.9 and sym == "b",
          f"{sym!r} after {dt and dt * 1000:.0f} ms")
    await op.clear()
    check("fire off-by-one keys", await op.call(t="op.fire", effect="input.key_shift") == "ok")
    dt, sym = tap(rfb, "c")
    check("typing c produces d", sym == "d", f"got {sym!r}")
    await op.clear()
    dt, sym = tap(rfb, "c")
    check("undo: typing c produces c", sym == "c", f"got {sym!r}")
    # Some viewers send "A" or "(" with no Shift press: the VM must still get A and (.
    got = []
    keylog_window()
    for ch in "A(~?":
        before = len(e2e.log_lines())
        rfb.tap(ord(ch))
        time.sleep(0.3)
        got += [line.split(" ")[1] for line in e2e.log_lines()[before:] if " Shift_" not in line]
    check("shifted characters arrive without a Shift press", got == ["A", "parenleft", "asciitilde", "question"],
          str(got))
    # A burst with no gaps at all (a paste, or a browser sending queued keys): nothing may be lost.
    text = 'echo "Hello, World! (6*7)=$((6*7)) ~/path_ok?"'
    keylog_window()
    before = len(e2e.log_lines())
    for ch in text:
        rfb.tap(ord(ch))
    time.sleep(2.5)
    got = "".join(line.split(" ", 2)[2][1:-1] for line in e2e.log_lines()[before:] if " Shift_" not in line)
    check("a burst of keys with no gaps arrives intact", got == text, f"{len(got)}/{len(text)} chars: {got!r}")

    # --- pointer ---------------------------------------------------------------------
    # Move on both axes first: an agent that has just restarted doesn't know where the tablet
    # is until each axis changes (the kernel drops unchanged positions).
    rfb.pointer(321, 123)
    time.sleep(0.1)
    rfb.pointer(200, 150)
    time.sleep(0.3)
    check("the pointer lands where the viewer sent it", pointer_at() == (200, 150), str(pointer_at()))
    check("fire mirrored mouse", await op.call(t="op.fire", effect="input.mouse_mirror") == "ok")
    # A move to a new spot: like a real tablet, the kernel drops a position that hasn't changed.
    rfb.pointer(240, 180)
    time.sleep(0.3)
    want = (rfb.width - 1 - 240, rfb.height - 1 - 180)
    check("mirrored: the pointer lands at the opposite point", pointer_at() == want, f"{pointer_at()} want {want}")
    await op.clear()
    # What the viewer sees around P, with the pointer there and with it elsewhere. The VM has a
    # wallpaper, so compare pictures rather than count lit pixels.
    spot = (990, 140)
    rfb.pointer(1000, 150)
    time.sleep(0.5)
    with_ptr, encs = region(rfb, *spot)
    rfb.pointer(1150, 300)
    time.sleep(0.5)
    bare, _ = region(rfb, *spot)
    check("the pointer is painted into the picture (no browser cursor)", with_ptr != bare and set(encs) == {0},
          f"{sum(a != b for a, b in zip(with_ptr, bare))} bytes differ, encodings {sorted(set(encs))}")
    check("fire the overlay's mirrored cursor", await op.call(t="op.fire", effect="display.cursor_mirror") == "ok")
    time.sleep(0.5)
    rfb.pointer(1000, 150)
    time.sleep(0.8)
    hidden, _ = region(rfb, *spot)
    check("an effect's hidden pointer stays hidden in the picture", hidden == bare,
          f"{sum(a != b for a, b in zip(hidden, bare))} bytes differ from the bare wallpaper")
    await op.clear()

    # --- sound: what the viewer page hears (issue #68) -------------------------------------
    why = sound.why_unavailable()
    if why:
        check("the VM's sound reaches the viewer page", False, f"{why} (a VM made before #68: vm/up --fresh)")
    else:
        stream = await sound.stream_checks(check)
        if stream and any(m["effect"] == "audio.lag" for m in snap["menu"]):
            # The stream's capture is pinned to the speakers. Unpinned, it would be moved in front
            # of the troll's delay and the viewer would hear every sound on time.
            check("fire lip-sync fail (audio.lag, 800 ms)",
                  await op.call(t="op.fire", effect="audio.lag", params={"delay_ms": 800}, ttl_ms=15000) == "ok")
            await asyncio.sleep(0.5)
            ds, _ = await sound.click_delays(stream, clicks=3, period=1.2, window=1.1)
            heard, text = sound.summary(ds)
            check("the viewer page hears every sound ~800 ms late", len(heard) == len(ds) and
                  all(0.7 <= d <= 1.05 for d in heard), text)
            await op.clear()
            await asyncio.sleep(0.5)
            ds, _ = await sound.click_delays(stream)
            heard, text = sound.summary(ds)
            check("undo: the viewer page hears sounds on time again", len(heard) == len(ds) and max(heard) < 0.3, text)
        elif stream:
            print("      note: this agent has no audio.lag, so its delay through the stream is not checked", flush=True)
        if stream:
            await stream.close()

    # --- every troll starts --------------------------------------------------------------
    started = []
    for item in snap["menu"]:
        code = await op.call(t="op.fire", effect=item["effect"], ttl_ms=3000)
        started.append(item["effect"]) if code == "ok" else print(f"      {item['effect']}: {code}")
        await asyncio.sleep(1.0)
        await op.clear()
        await asyncio.sleep(0.3)
    check("every troll starts on the VM", len(started) == len(snap["menu"]), f"{len(started)}/{len(snap['menu'])}")
    keylog_window()

    # --- panic chord -------------------------------------------------------------------
    check("fire keyboard lag for 30 s", await op.call(t="op.fire", effect="input.key_lag", ttl_ms=30000) == "ok")
    rfb.key(e2e.XK["shift_l"], True)
    rfb.key(e2e.XK["shift_r"], True)
    rfb.tap(e2e.XK["escape"])
    rfb.key(e2e.XK["shift_r"], False)
    rfb.key(e2e.XK["shift_l"], False)
    held = await op.until(lambda s: s["room"]["held"] and not s["active"], 5)
    check("both Shifts + Esc stops everything and holds", held is not None)
    await op.call(t="op.resume")

    # --- the agent dies: input goes straight to the desktop, then it grabs again -------------
    subprocess.run(["sh", "-c", "rm -f /etc/oos/agent.enabled; pkill -TERM -f 'python3 -m oos_agen[t]'"])
    for _ in range(50):
        if not agent_running():
            break
        time.sleep(0.1)
    time.sleep(0.5)
    check("agent stopped: nothing holds the keyboard or tablet", grabbed() == [], str(grabbed()))
    keylog_window()
    dt, sym = tap(rfb, "f")
    check("agent stopped: keys still reach the desktop", sym == "f", f"{sym!r} after {dt and dt * 1000:.0f} ms")
    open("/etc/oos/agent.enabled", "w").close()
    for _ in range(100):
        if grabbed() == sorted(OURS):
            break
        time.sleep(0.1)
    check("agent back: it grabs the keyboard and tablet again", grabbed() == sorted(OURS), str(grabbed()))
    back = await op.until(lambda s: s["room"]["agent_online"], 15)
    check("agent back: online again", back is not None)
    await op.close()


if __name__ == "__main__":
    asyncio.run(main())
    print()
    passed, total = sum(e2e.results), len(e2e.results)
    if not FAILED:
        print(f"all VM checks passed ({passed}/{total})")
    else:
        # Name them on this one line, so whoever keeps only the end of the output knows what failed.
        print(f"{len(FAILED)} VM check(s) FAILED ({passed}/{total}): " + "; ".join(FAILED))
        if OTHERS[0] or other_viewers():
            print("A browser tab was connected to the VM: its mouse may have moved the pointer. "
                  "Close it or keep the mouse off it, then run vm/up --check again.")
    sys.exit(1 if FAILED else 0)
