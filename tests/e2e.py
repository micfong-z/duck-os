#!/usr/bin/env python3
"""End-to-end check of the MVP. Run it with tools/mvp test (it executes inside the desktop container).

Every check observes the desktop, not an exit code:
  * keys are typed through the same VNC path a browser uses, and a logging window
    records when and as what each one arrives;
  * pointer moves are read back from the X server;
  * window positions and process states are read back from X and /proc.
"""
import argparse
import asyncio
import os
import socket
import struct
import subprocess
import sys
import time
import uuid

import aiohttp

SERVER = os.environ.get("OOS_TEST_SERVER", "http://control:8080")
OP_TOKEN = os.environ.get("OOS_OPERATOR_TOKEN", "")
LOG = "/tmp/oos-keylog.txt"
ENV = dict(os.environ, DISPLAY=":1")
XK = {"shift_l": 0xFFE1, "shift_r": 0xFFE2, "escape": 0xFF1B}
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<46} {detail}", flush=True)


def x(*argv):
    return subprocess.run(argv, env=ENV, capture_output=True, text=True).stdout.strip()


def desktop_env():
    """"gnome" when the desktop user runs GNOME Shell, else "xfce": the agent's own test
    (oos_agent.session.desktop_env). The suites that name a desktop's own programs ask this."""
    found = subprocess.run(["pgrep", "-u", "demo", "-x", "gnome-shell"], capture_output=True, text=True).stdout
    return "gnome" if found.strip() else "xfce"


GNOME = desktop_env() == "gnome"


def shell_state():
    """GNOME only: what the agent's shell extension says is on now, {"color_turns": 0|1|2,
    "clock_hidden": bool, ...}, or None if it does not answer. Asked as the desktop user, on the
    shell's own session bus."""
    import json
    import pwd
    demo = pwd.getpwnam("demo")
    who = dict(user=demo.pw_uid, group=demo.pw_gid, extra_groups=[], cwd=demo.pw_dir)
    pids = subprocess.run(["pgrep", "-u", "demo", "-x", "gnome-shell"], capture_output=True, text=True).stdout.split()
    if not pids:
        return None
    raw = subprocess.run(["cat", f"/proc/{pids[0]}/environ"], capture_output=True, **who).stdout
    env = dict(item.decode().split("=", 1) for item in raw.split(b"\0") if b"=" in item)
    try:
        out = subprocess.run(["gdbus", "call", "--session", "--timeout", "2", "--dest", "org.gnome.Shell",
                              "--object-path", "/org/outofsync/Effects", "--method", "org.outofsync.Effects.State"],
                             env=env, capture_output=True, text=True, timeout=4, **who).stdout
        return json.loads(out[out.index("{"):out.rindex("}") + 1])
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


class Rfb:
    """Minimal VNC client: connects through the agent's proxy and injects input."""

    def __init__(self, port=5902):
        self.s = socket.create_connection(("127.0.0.1", port), timeout=5)
        self._recv(12)
        self.s.sendall(b"RFB 003.008\n")
        self._recv(self._recv(1)[0])
        self.s.sendall(b"\x01")                 # security: None
        self._recv(4)
        self.s.sendall(b"\x01")                 # shared session
        self.width, self.height = struct.unpack(">HH", self._recv(4))
        self.bpp = self._recv(16)[0]
        self._recv(struct.unpack(">I", self._recv(4))[0])

    def lit_pixels(self, x0, y0, w=24, h=24):
        """Ask the server for one region of the picture, as a browser would, while
        offering the cursor encodings a browser offers. Returns (non-black pixels,
        encodings received). The proxy should have removed the cursor encodings, so
        the pointer must come back painted into the picture, never as a cursor rect."""
        self.s.sendall(struct.pack(">BxH3i", 2, 3, 0, -239, -314))
        self.s.sendall(struct.pack(">BBHHHH", 3, 0, x0, y0, w, h))
        lit, encodings = 0, []
        self.last = b""                         # the region's pixels as sent, for changed_pixels()
        while not encodings:
            kind = self._recv(1)[0]
            if kind == 2:                       # bell
                continue
            if kind == 3:                       # server cut text
                self._recv(3)
                self._recv(struct.unpack(">I", self._recv(4))[0])
                continue
            if kind != 0:
                raise ConnectionError(f"unexpected server message {kind}")
            self._recv(1)
            for _ in range(struct.unpack(">H", self._recv(2))[0]):
                _, _, rw, rh, encoding = struct.unpack(">HHHHi", self._recv(12))
                encodings.append(encoding)
                if encoding != 0:
                    return -1, encodings        # a cursor rect (or anything else) means the strip failed
                data = self._recv(rw * rh * self.bpp // 8)
                step = self.bpp // 8
                self.last += data
                lit += sum(1 for i in range(0, len(data), step) if max(data[i:i + 3]) > 40)
        return lit, encodings

    def changed_pixels(self, x0, y0, base, w=24, h=24):
        """Like lit_pixels(), but counts the pixels that differ from `base` (an earlier self.last of
        the same region): for a desktop whose background is not black (GNOME's wallpaper)."""
        _, encodings = self.lit_pixels(x0, y0, w, h)
        step = self.bpp // 8
        if len(self.last) != len(base) or set(encodings) != {0}:
            return -1, encodings
        return sum(1 for i in range(0, len(base), step) if self.last[i:i + 3] != base[i:i + 3]), encodings

    def _recv(self, n):
        data = b""
        while len(data) < n:
            chunk = self.s.recv(n - len(data))
            if not chunk:
                raise ConnectionError("VNC closed")
            data += chunk
        return data

    def key(self, keysym, down):
        self.s.sendall(struct.pack(">BBxxI", 4, 1 if down else 0, keysym))

    def tap(self, keysym):
        self.key(keysym, True)
        self.key(keysym, False)

    def pointer(self, px, py, mask=0):
        self.s.sendall(struct.pack(">BBHH", 5, mask, px, py))


def pointer_at():
    vals = dict(line.split("=", 1) for line in x("xdotool", "getmouselocation", "--shell").splitlines() if "=" in line)
    return int(vals.get("X", -1)), int(vals.get("Y", -1))


def window_xy(wid):
    vals = dict(line.split("=", 1) for line in x("xdotool", "getwindowgeometry", "--shell", wid).splitlines() if "=" in line)
    return int(vals.get("X", -1)), int(vals.get("Y", -1))


def find_window(name):
    out = x("xdotool", "search", "--name", name)
    return out.splitlines()[-1] if out else ""


def keylog_window():
    wid = find_window("oos-keylog")
    if not wid:
        open(LOG, "a").close()
        os.chmod(LOG, 0o666)
        subprocess.Popen(["runuser", "-u", "demo", "--", "env", "DISPLAY=:1", "python3",
                          "/opt/oos/tests/keylog.py", LOG], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            time.sleep(0.1)
            wid = find_window("oos-keylog")
            if wid:
                break
    x("xdotool", "windowactivate", "--sync", wid)
    time.sleep(0.3)
    return wid


def log_lines():
    with open(LOG) as fh:
        return fh.read().splitlines()


def tap(rfb, char, timeout=3.0):
    """Type one key; return (seconds until it arrived, what arrived)."""
    before = len(log_lines())
    t0 = time.monotonic()
    rfb.tap(ord(char))
    while time.monotonic() - t0 < timeout:
        lines = log_lines()
        if len(lines) > before:
            stamp, keysym, _ = lines[before].split(" ", 2)
            return float(stamp) - t0, keysym
        time.sleep(0.005)
    return None, None


class Client:
    def __init__(self, role, headers=None):
        self.role, self.headers, self.snap = role, headers or {}, None

    async def open(self):
        self.http = aiohttp.ClientSession(headers=self.headers)
        if self.role == "player":
            async with self.http.post(SERVER + "/api/join") as r:
                self.you = (await r.json())["you"]
        self.ws = await self.http.ws_connect(SERVER.replace("http", "ws", 1) + f"/ws?role={self.role}")
        await self.until(lambda s: True)
        return self

    async def _read(self, timeout):
        msg = (await self.ws.receive(timeout=timeout)).json()
        if msg.get("t") == "snapshot":
            self.snap = msg
        return msg

    async def call(self, **body):
        cid = uuid.uuid4().hex
        await self.ws.send_json({"v": 1, "cid": cid, **body})
        while True:
            msg = await self._read(5)
            if msg.get("t") == "result" and msg.get("cid") == cid:
                return msg["code"]

    async def until(self, predicate, timeout=6.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                msg = await self._read(max(0.05, deadline - time.monotonic()))
            except asyncio.TimeoutError:
                break
            if msg.get("t") == "snapshot" and predicate(msg):
                return msg
        return None

    async def clear(self):
        snap = await self.until(lambda s: True)
        for a in (snap or {}).get("active", []):
            await self.call(t="op.disable", activation=a["activation"])
        return await self.until(lambda s: not s["active"])

    async def close(self):
        await self.ws.close()
        await self.http.close()


def operator():
    return Client("operator", {"Authorization": f"Bearer {OP_TOKEN}"}).open()


async def run_all():
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    check("agent online with a manifest", snap, f"{len(snap['menu']) if snap else 0} effects")
    if not snap:
        return
    if snap["room"]["held"]:
        await op.call(t="op.resume")
    await op.call(t="op.test_mode", on=False)    # start from the normal rules whatever a tester left on
    await op.clear()
    keylog_window()
    rfb = Rfb()

    # --- keyboard -----------------------------------------------------------
    dt, sym = tap(rfb, "a")
    check("baseline key arrives promptly", dt is not None and dt < 0.2 and sym == "a", f"{sym!r} after {dt and dt * 1000:.0f} ms")
    check("fire keyboard lag", await op.call(t="op.fire", effect="input.key_lag") == "ok")
    dt, sym = tap(rfb, "b")
    check("keyboard lag delays the key ~600 ms", dt is not None and 0.5 <= dt <= 0.9 and sym == "b", f"{sym!r} after {dt and dt * 1000:.0f} ms")
    await op.clear()
    dt, sym = tap(rfb, "b")
    check("undo: key is prompt again", dt is not None and dt < 0.2, f"after {dt and dt * 1000:.0f} ms")

    check("fire off-by-one keys", await op.call(t="op.fire", effect="input.key_shift") == "ok")
    dt, sym = tap(rfb, "c")
    check("typing c produces d", sym == "d", f"got {sym!r}")
    await op.clear()
    dt, sym = tap(rfb, "c")
    check("undo: typing c produces c", sym == "c", f"got {sym!r}")

    # --- pointer ------------------------------------------------------------
    rfb.pointer(200, 150)
    time.sleep(0.3)
    check("baseline pointer lands where sent", pointer_at() == (200, 150), str(pointer_at()))
    check("fire mirrored mouse", await op.call(t="op.fire", effect="input.mouse_mirror") == "ok")
    rfb.pointer(200, 150)
    time.sleep(0.3)
    want = (rfb.width - 1 - 200, rfb.height - 1 - 150)
    check("mirrored pointer lands at the opposite point", pointer_at() == want, f"{pointer_at()} want {want}")
    await op.clear()
    rfb.pointer(210, 160)
    time.sleep(0.3)
    check("undo: pointer is direct again", pointer_at() == (210, 160), str(pointer_at()))

    # The viewer must see the pointer where the desktop has it, not where the hand is.
    # (1000, 150) and (900, 250) are empty black desktop in the default layout.
    hand = (rfb.width - 1 - 1000 - 2, rfb.height - 1 - 150 - 2)
    seen = rfb.lit_pixels
    if GNOME:
        # GNOME's desktop is a wallpaper, not black: count the pixels the pointer changes, against
        # the same three spots read now, while the pointer is at none of them.
        base = {}
        for spot in ((998, 148), (900, 250), hand):
            rfb.lit_pixels(*spot)
            base[spot] = rfb.last

        def seen(x0, y0):
            return rfb.changed_pixels(x0, y0, base[(x0, y0)])
    rfb.pointer(1000, 150)
    time.sleep(0.4)
    lit, encs = seen(998, 148)
    empty, _ = seen(900, 250)
    check("pointer is painted into the picture the viewer gets", lit > 10 and empty == 0 and set(encs) == {0},
          f"{lit} lit pixels at the pointer, {empty} elsewhere, encodings {sorted(set(encs))}")
    check("fire mirrored mouse again", await op.call(t="op.fire", effect="input.mouse_mirror") == "ok")
    rfb.pointer(rfb.width - 1 - 1000, rfb.height - 1 - 150)
    time.sleep(0.4)
    lit, _ = seen(998, 148)
    there, _ = seen(*hand)
    check("mirrored: pointer is drawn at the mirrored spot only", lit > 10 and there == 0,
          f"{lit} lit pixels at the mirrored spot, {there} where the hand is")
    await op.clear()

    check("fire mouse lag", await op.call(t="op.fire", effect="input.mouse_lag") == "ok")
    t0 = time.monotonic()
    rfb.pointer(400, 300)
    dt = None
    while time.monotonic() - t0 < 3:
        if pointer_at() == (400, 300):
            dt = time.monotonic() - t0
            break
        time.sleep(0.01)
    check("mouse lag delays the pointer ~500 ms", dt is not None and 0.4 <= dt <= 0.8, f"arrived after {dt and dt * 1000:.0f} ms")
    await op.clear()

    # --- window -------------------------------------------------------------
    wid = keylog_window()
    home = window_xy(wid)
    check("fire drifting window", await op.call(t="op.fire", effect="window.drift") == "ok")
    time.sleep(1.5)
    moved = window_xy(wid)
    check("the active window has moved", abs(moved[0] - home[0]) + abs(moved[1] - home[1]) > 20, f"{home} -> {moved}")
    await op.clear()
    time.sleep(0.4)
    back = window_xy(wid)
    check("undo: window is back where it was", abs(back[0] - home[0]) <= 2 and abs(back[1] - home[1]) <= 2, f"{back} vs {home}")

    # --- process ------------------------------------------------------------
    pad = find_window("notes.txt")
    pid = x("xdotool", "getwindowpid", pad) if pad else ""
    if pid.isdigit():
        x("xdotool", "windowactivate", "--sync", pad)
        time.sleep(0.3)
        check("fire stuttering app", await op.call(t="op.fire", effect="app.stutter") == "ok")
        states = set()
        t0 = time.monotonic()
        while time.monotonic() - t0 < 2.5:
            with open(f"/proc/{pid}/stat") as fh:
                states.add(fh.read().rsplit(")", 1)[1].split()[0])
            time.sleep(0.02)
        check("the front app is frozen and resumed in turn", "T" in states and len(states) > 1, f"states seen: {sorted(states)}")
        await op.clear()
        time.sleep(0.3)
        states = set()
        t0 = time.monotonic()
        while time.monotonic() - t0 < 1.2:
            with open(f"/proc/{pid}/stat") as fh:
                states.add(fh.read().rsplit(")", 1)[1].split()[0])
            time.sleep(0.02)
        check("undo: the app is never frozen", "T" not in states, f"states seen: {sorted(states)}")
    else:
        check("stuttering app (needs the notes.txt editor window)", False, "window not found")
    keylog_window()

    # --- time limit ---------------------------------------------------------
    check("fire keyboard lag for 2 s", await op.call(t="op.fire", effect="input.key_lag", ttl_ms=2000) == "ok")
    gone = await op.until(lambda s: not s["active"], 5)
    dt, _ = tap(rfb, "e")
    check("time limit ends the effect by itself", gone is not None and dt is not None and dt < 0.2, f"key after {dt and dt * 1000:.0f} ms")

    # --- audience path ------------------------------------------------------
    await op.call(t="op.reset_round")            # the operator tests above left every effect on cooldown
    phone = await Client("player").open()
    check("phone joins with a generated name and 50 credits", phone.you["credits"] == 50 and " " in phone.you["nick"], str(phone.you))
    check("phone cannot afford a tier 3 effect", await phone.call(t="buy", effect="input.mouse_mirror") == "insufficient_credits")
    check("phone buys keyboard lag for 40", await phone.call(t="buy", effect="input.key_lag") == "ok")
    snap = await phone.until(lambda s: s["active"])
    by = snap["active"][0]["by"] if snap else None
    check("the board credits the buyer", by == phone.you["nick"] and snap["you"]["credits"] <= 12, f"by {by!r}, credits {snap and snap['you']['credits']}")
    check("a phone cannot send parameters or unknown effects", await phone.call(t="buy", effect="rm -rf /", params={"delay_ms": 99999}) == "not_available")
    dt, _ = tap(rfb, "f")
    check("the purchase really lags the keyboard", dt is not None and 0.5 <= dt <= 0.9, f"key after {dt and dt * 1000:.0f} ms")

    # --- test mode (temporary) ----------------------------------------------
    await op.clear()
    await op.call(t="op.reset_round")            # wallets back to 50, cooldowns cleared
    check("test mode switches on", await op.call(t="op.test_mode", on=True) == "ok")
    snap = await op.until(lambda s: s["room"]["test_mode"] and s["room"]["no_expiry"])
    check("the room reports test mode with no expiry", snap is not None)
    check("test mode: a phone buys a tier 3 effect it cannot afford", await phone.call(t="buy", effect="input.mouse_mirror") == "ok")
    snap = await phone.until(lambda s: s["active"])
    left = snap["active"][0]["remaining_ms"] if snap else 0
    check("test mode: no credits taken, effect stays on", snap is not None and snap["you"]["credits"] >= 50 and left > 3_000_000,
          f"credits {snap and snap['you']['credits']}, {left // 1000} s left")
    await asyncio.sleep(3.2)                     # an effect must be visible for 3 s before it can be re-synced
    check("test mode: re-sync is free", await phone.call(t="fix") == "ok")
    await op.until(lambda s: not s["active"])
    await op.call(t="op.fire", effect="input.key_lag")
    check("test mode switches off", await op.call(t="op.test_mode", on=False) == "ok")
    snap = await op.until(lambda s: not s["room"]["test_mode"] and s["active"] and s["active"][0]["remaining_ms"] <= 30_000)
    check("off: a running effect is back under its time limit", snap is not None,
          f"{snap and snap['active'][0]['remaining_ms'] // 1000} s left")
    await op.clear()
    await op.call(t="op.reset_round")
    check("off: prices apply again", await phone.call(t="buy", effect="input.mouse_mirror") == "insufficient_credits")

    # --- stop paths ---------------------------------------------------------
    async with op.http.post(SERVER + "/api/op/stop_all") as r:
        check("STOP ALL over plain HTTP", r.status == 200)
    snap = await op.until(lambda s: s["room"]["held"] and not s["active"])
    dt, _ = tap(rfb, "g")
    check("everything is off and held", snap is not None and dt is not None and dt < 0.2, f"key after {dt and dt * 1000:.0f} ms")
    check("nothing can start while held", await op.call(t="op.fire", effect="input.mouse_lag") == "held")
    await op.call(t="op.resume")
    await op.until(lambda s: not s["room"]["held"])

    check("fire keyboard lag before the panic chord", await op.call(t="op.fire", effect="input.key_lag") == "ok")
    for name in ("shift_l", "shift_r", "escape"):
        rfb.key(XK[name], True)
    for name in ("escape", "shift_r", "shift_l"):
        rfb.key(XK[name], False)
    snap = await op.until(lambda s: s["room"]["held"] and not s["active"])
    dt, _ = tap(rfb, "h")
    check("panic chord stops and holds everything", snap is not None and dt is not None and dt < 0.2, f"key after {dt and dt * 1000:.0f} ms")
    await op.call(t="op.resume")
    await op.until(lambda s: not s["room"]["held"])
    await phone.close()
    await op.close()


async def deadman_arm():
    op = await operator()
    await op.until(lambda s: s["room"]["agent_online"], 20)
    await op.call(t="op.resume")
    await op.clear()
    keylog_window()
    code = await op.call(t="op.fire", effect="input.key_lag", ttl_ms=30000)
    dt, _ = tap(Rfb(), "j")
    check("keyboard lag is on with 30 s left", code == "ok" and dt is not None and dt >= 0.5, f"key after {dt and dt * 1000:.0f} ms")
    await op.close()


def deadman_check():
    keylog_window()
    dt, _ = tap(Rfb(), "k")
    check("dead-man: effect reverted with the server frozen", dt is not None and dt < 0.2, f"key after {dt and dt * 1000:.0f} ms")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--deadman-arm", action="store_true")
    parser.add_argument("--deadman-check", action="store_true")
    args = parser.parse_args()
    if args.deadman_check:
        deadman_check()
    else:
        asyncio.run(deadman_arm() if args.deadman_arm else run_all())
    if not args.deadman_arm:                     # the arm step leaves the window for the check step
        subprocess.run(["pkill", "-f", "tests/keylog.py"])
    passed = sum(results)
    print(f"\n{passed}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
