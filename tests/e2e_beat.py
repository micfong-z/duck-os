#!/usr/bin/env python3
"""End-to-end checks for the resync beat in the desktop (agent/oos_agent/beatview.py, issue #69).
Runs inside the desktop container: tools/mvp test runs it, or tools/mvp test e2e_beat.py.

Every check looks at what the volunteer would see or hear:
  * the card, its ring and its dots are read back as pixels from the X server at chosen moments
    of the beat (the ring grows on a beat and is back at rest between beats);
  * Space goes in through the agent's VNC proxy, exactly as a browser sends it;
  * the keyboard focus, and a click on the middle of the card, are read back from X;
  * the tick is recorded off the real sink's monitor, where the desktop has sound. The browser
    desktop has none: that part prints SKIP.
"""
import asyncio
import json
import os
import pwd
import subprocess
import sys
import threading
import time

from Xlib import X, display

sys.path.insert(0, "/opt/oos/tests")
import e2e  # noqa: E402
from e2e import SERVER, Rfb, keylog_window, operator, x  # noqa: E402

XK_SPACE = 0x20
XK = {"shift_l": 0xFFE1, "shift_r": 0xFFE2, "escape": 0xFF1B}
TROLL = "input.backspace_betrayal"          # harmless while Space is being tapped
CLICKLOG = "/tmp/oos-test-clicklog.txt"
results = []
xd = None


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<60} {detail}", flush=True)


def challenge(snap):
    return (snap or {}).get("room", {}).get("challenge") or {}


async def until_t(when):
    await asyncio.sleep(max(0.0, when - time.monotonic()))


# --- reading the screen --------------------------------------------------------------------------

def top_named(name):
    for w in xd.screen().root.query_tree().children:
        try:
            if w.get_wm_name() == name:
                return w
        except Exception:
            continue
    return None


def box(w):
    root = xd.screen().root
    g = w.get_geometry()
    p = root.translate_coords(w, 0, 0)
    return p.x, p.y, g.width, g.height


def beat_windows():
    """The card's windows, as boxes in screen coordinates: {"card", "ring", "centre", "dots"}."""
    card = top_named("oos-beat")
    if card is None:
        return None
    out = {"card": box(card), "dots": []}
    for child in card.query_tree().children:
        kids = child.query_tree().children
        if kids:
            out["ring"], out["centre"] = box(child), box(kids[0])
        else:
            out["dots"].append(box(child))
    out["dots"].sort()
    return out if "ring" in out else None


def pixels(b):
    x0, y0, w, h = b
    data = xd.screen().root.get_image(x0, y0, w, h, X.ZPixmap, 0xFFFFFFFF).data
    return [(data[i + 2], data[i + 1], data[i]) for i in range(0, len(data), 4)], w


def count(b, pred):
    px, _ = pixels(b)
    return sum(1 for p in px if pred(*p))


def grown(ring):
    """Lit pixels outside the ring's rest size: only there while it pulses, just after a beat."""
    px, w = pixels(ring)
    s = w / 300
    lo, hi, c = (116 * s) ** 2, (130 * s) ** 2, (w - 1) / 2
    return sum(1 for i, p in enumerate(px) if max(p) > 70 and lo <= (i % w - c) ** 2 + (i // w - c) ** 2 <= hi)


def green(r, g, b):
    return g > 170 and r < 150 and 100 < b < 190


def red(r, g, b):
    return r > 220 and g < 150 and b < 140


def cream(r, g, b):
    return r > 230 and g > 220 and b > 180


def focused():
    return x("xdotool", "getwindowfocus")


def gone(timeout):
    """Seconds until no beat layer is left, or None."""
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        if top_named("oos-beat") is None and top_named("oos-beat-result") is None:
            return time.monotonic() - t0
        time.sleep(0.01)
    return None


async def wait_named(name, timeout):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        w = top_named(name)
        if w is not None:
            return w
        await asyncio.sleep(0.02)
    return None


# --- the server ------------------------------------------------------------------------------------

async def start(op):
    """A troll to fix, then a challenge. Returns (beat 0, interval) on this machine's clock."""
    await op.call(t="op.reset_round")                       # clears the 20 s challenge cooldown
    snap = await op.until(lambda s: True)
    if not any(a["effect"] == TROLL for a in (snap or {}).get("active", [])):
        await op.call(t="op.fire", effect=TROLL, ttl_ms=60000)
    code = await op.call(t="op.challenge")
    snap = await op.until(lambda s: challenge(s).get("state") == "running"
                          and challenge(s).get("first_beat_in_ms") is not None, 4)
    got = time.monotonic()
    ch = challenge(snap)
    if code != "ok" or not ch:
        return None, None, ch
    return got + ch["first_beat_in_ms"] / 1000, ch["interval_ms"] / 1000, ch


async def settle(op):
    await op.call(t="op.resume")
    await op.until(lambda s: not s["room"]["held"], 3)
    await op.call(t="op.round", on=False)                   # also ends any challenge the server still runs
    await op.clear()


def clicklog(cx, cy):
    """A plain window under the card's middle that writes down every click it gets."""
    open(CLICKLOG, "w").close()
    os.chmod(CLICKLOG, 0o666)
    src = ("import sys,time,tkinter as tk\n"
           "out=open(sys.argv[1],'a',buffering=1)\n"
           "r=tk.Tk(); r.title('oos-test-clicklog'); r.geometry(sys.argv[2])\n"
           "r.bind('<ButtonPress>', lambda e: out.write(f'{time.monotonic():.4f} {e.num}\\n'))\n"
           "r.mainloop()\n")
    geometry = f"240x240+{cx - 120}+{cy - 120}"
    env = e2e.ENV
    subprocess.Popen(["runuser", "-u", "demo", "--", "env", f"DISPLAY={env['DISPLAY']}"]
                     + ([f"XAUTHORITY={env['XAUTHORITY']}"] if env.get("XAUTHORITY") else [])
                     + ["python3", "-c", src, CLICKLOG, geometry],
                     start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        time.sleep(0.1)
        if e2e.find_window("oos-test-clicklog"):
            time.sleep(0.5)
            return True
    return False


# --- sound -------------------------------------------------------------------------------------------

def sound_user():
    """The desktop user, if it has a sound server (the VM). None in the browser desktop."""
    try:
        user = pwd.getpwnam("demo")
    except KeyError:
        return None
    return user if os.path.exists(f"/run/user/{user.pw_uid}/pulse/native") else None


def as_user(user, *argv):
    return ["runuser", "-u", user.pw_name, "--", "env", f"XDG_RUNTIME_DIR=/run/user/{user.pw_uid}", *argv]


def expected_lead(user, sink):
    """How early the agent means to play the tick at this sink (beatview.lead_for): the agent's
    OOS_BEAT_AUDIO_LEAD_MS if it has one, otherwise 100 ms on a null sink (only a stream after it
    is heard, the Docker VM's to the desktop page) and none on a sound card."""
    pids = subprocess.run(["pgrep", "-f", "python3 -m oos_agent"], capture_output=True, text=True).stdout.split()
    for pid in pids:
        try:
            env = dict(v.split("=", 1) for v in open(f"/proc/{pid}/environ").read().split("\0") if "=" in v)
        except OSError:
            continue
        raw = env.get("OOS_BEAT_AUDIO_LEAD_MS", "").strip()
        if raw:
            try:
                return max(0, min(300, int(raw))) / 1000
            except ValueError:
                pass
        break
    try:
        listed = json.loads(subprocess.run(as_user(user, "pactl", "--format=json", "list", "sinks"),
                                           capture_output=True, text=True).stdout or "[]")
    except ValueError:
        listed = []
    props = next((s.get("properties") or {} for s in listed if s.get("name") == sink), {})
    return 0.1 if props.get("factory.name") == "support.null-audio-sink" and "device.api" not in props else 0.0


class Recorder:
    """The real sink's monitor, pinned there (an audio troll's delay cannot pull it in), with every
    sample placed on this machine's monotonic clock."""

    RATE = 48000

    def __init__(self, user, sink):
        def demote():
            if os.getuid() == 0:
                os.setgid(user.pw_gid)
                os.setuid(user.pw_uid)
        self.p = subprocess.Popen(["parec", f"--device={sink}.monitor", "--raw", "--format=s16le",
                                   "--rate=48000", "--channels=1", "--latency-msec=10",
                                   "--property=node.dont-reconnect=true", "--property=node.dont-move=true"],
                                  env={"PATH": "/usr/bin:/bin", "HOME": user.pw_dir,
                                       "XDG_RUNTIME_DIR": f"/run/user/{user.pw_uid}"},
                                  preexec_fn=demote, stdout=subprocess.PIPE)
        self.buf = bytearray()
        self.origin = None
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        while True:
            chunk = self.p.stdout.read1(4096)
            if not chunk:
                return
            self.buf.extend(chunk)
            at = time.monotonic() - len(self.buf) / 2 / self.RATE      # when sample 0 was, at the latest
            self.origin = at if self.origin is None else min(self.origin, at)

    def onsets(self, threshold=2500, quiet_s=0.1):
        self.p.terminate()
        self.p.wait()
        n = len(self.buf) // 2
        samples = memoryview(bytes(self.buf[:n * 2])).cast("h")
        out, last = [], -10 ** 9
        for i in range(n):
            if abs(samples[i]) > threshold:
                if i - last > quiet_s * self.RATE:
                    out.append(self.origin + i / self.RATE)
                last = i
        return out


async def sound_checks(op, snap):
    user = sound_user()
    if user is None:
        print("SKIP  the tick: the desktop user has no sound server here (the browser desktop has none)")
        return
    sink = subprocess.run(as_user(user, "pactl", "get-default-sink"), capture_output=True, text=True).stdout.strip()
    # An audio troll (issue #65) on, if this agent has one: the tick must not be delayed by it.
    lag = next((m["effect"] for m in (snap or {}).get("menu", []) if m["effect"].startswith("audio.")
                and ("lag" in m["effect"] or "delay" in m["effect"])), None)
    if lag:
        check(f"an audio lag troll is on ({lag})", await op.call(t="op.fire", effect=lag, ttl_ms=30000) == "ok")
        await asyncio.sleep(1.0)
        real = subprocess.run(as_user(user, "pactl", "get-default-sink"), capture_output=True, text=True).stdout.strip()
        sink = sink if sink and not sink.startswith(("oos_", "troll_")) else real
    rec = Recorder(user, sink)
    await asyncio.sleep(0.5)
    b0, iv, ch = await start(op)
    check("a challenge for the tick", b0 is not None, str(ch))
    if b0 is None:
        rec.onsets()
        return
    snap = await op.until(lambda s: challenge(s).get("state") in ("passed", "failed", "lost"), 15)
    ticks = rec.onsets()
    beats = [b0 + i * iv for i in range(ch.get("beats", 8))]
    near = [min(ticks, key=lambda t: abs(t - b)) - b for b in beats] if ticks else []
    gaps = [b - a for a, b in zip(ticks, ticks[1:])]
    check("a tick for each count and each beat", len(ticks) in range(len(beats), len(beats) + 4),
          f"{len(ticks)} ticks for {len(beats)} beats on {sink}")
    check("  ... evenly spaced at the tempo", bool(gaps) and all(abs(g - iv) < 0.006 for g in gaps),
          f"gaps {[round(g * 1000) for g in gaps]} ms")
    mean = sum(near) / len(near) if near else None
    lead = expected_lead(user, sink)
    check(f"  ... and on the beat (within 40 ms), {round(lead * 1000)} ms early for any stream after the sink",
          mean is not None and abs(mean + lead) < 0.04 and max(abs(d + lead) for d in near) < 0.06,
          f"ticks {[round(d * 1000) for d in near]} ms from the beats")
    if lag:
        await op.clear()
    await settle(op)


# --- the run -------------------------------------------------------------------------------------------

async def run():
    global xd
    if e2e.ENV.get("XAUTHORITY"):                           # a real Xorg (the VM) needs it to let us in
        os.environ["XAUTHORITY"] = e2e.ENV["XAUTHORITY"]
    xd = display.Display(e2e.ENV["DISPLAY"])
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    check("agent online", snap is not None)
    if not snap:
        return
    await settle(op)
    keylog_window()
    before = focused()
    rfb = Rfb()

    # --- 1. a passed challenge, seen from start to finish -------------------------------------------
    b0, iv, ch = await start(op)
    check("the operator starts a challenge", b0 is not None, str(ch))
    if b0 is None:
        return
    beats = ch.get("beats", 8)
    await until_t(b0 - 1.5)
    wins = beat_windows()
    check("the card is up during the lead-in", wins is not None, str(wins and wins["card"]))
    if not wins:
        return
    check("  ... with a ring, a centre and a dot for each beat", len(wins["dots"]) == beats,
          f"{len(wins['dots'])} dots")
    cx = wins["ring"][0] + wins["ring"][2] // 2
    cy = wins["ring"][1] + wins["ring"][3] // 2
    check("  ... centred on the screen", abs(cx - rfb.width // 2) <= 2, f"ring centre x {cx} of {rfb.width}")
    check("it does not take the focus", focused() == before, f"{focused()} vs {before}")
    # A volunteer who taps along with the count-in: on "2" and on "1". Those presses must cost nothing.
    await until_t(b0 - 2 * iv)
    rfb.tap(XK_SPACE)
    await until_t(b0 - 0.9)                                 # half way through "2"
    check("the count-in shows a big digit in the ring", count(wins["centre"], cream) > 400,
          f"{count(wins['centre'], cream)} lit pixels (a press on \"2\" leaves it there)")
    await until_t(b0 - iv)
    rfb.tap(XK_SPACE)
    on = off = 0
    for i in range(beats):
        await until_t(b0 + i * iv)
        if i != 2:                                         # beat 2 is left out: it must show as missed
            rfb.tap(XK_SPACE)
        if i == 1:
            await until_t(b0 + i * iv + 0.015)
            on = grown(wins["ring"])
            await until_t(b0 + i * iv + 0.3)
            off = grown(wins["ring"])
        if i == 0:
            await until_t(b0 + 0.15)
            hit_dot, hit_mark = count(wins["dots"][0], green), count(wins["centre"], green)
        if i == 3:
            await until_t(b0 + 2 * iv + 0.45)               # well after beat 2's window closed
            missed = count(wins["dots"][2], red)
    check("the ring pulses on the beat", on > 300, f"{on} lit pixels outside its rest size")
    check("  ... and is back at rest between beats", off < 40, f"{off}")
    check("a tap on the beat fills its dot green", hit_dot > 200, f"{hit_dot} green pixels")
    check("  ... and puts a tick in the ring", hit_mark > 100, f"{hit_mark} green pixels")
    check("a beat nobody tapped turns into a red cross", missed > 200, f"{missed} red pixels")
    snap = await op.until(lambda s: challenge(s).get("state") in ("passed", "failed", "lost"), 10)
    res = challenge(snap)
    check("tapping on the beat through VNC passes", res.get("state") == "passed",
          f"{res.get('state')} {res.get('score')}/{beats}, {res.get('mean_abs_ms')} ms off")
    check("  ... and tapping along with the count-in cost nothing", res.get("misses") == 0 and res.get("hits") == beats - 1,
          f"{res.get('hits')} hits, {res.get('misses')} misses")
    banner = await wait_named("oos-beat-result", 3)
    shown = time.monotonic()
    lit = count(box(banner), green) if banner else 0
    check("then RESYNCED, in green", banner is not None and lit > 2000, f"{lit} green pixels")
    check("  ... in place of the card", top_named("oos-beat") is None)
    took = gone(5)
    stayed = time.monotonic() - shown if took is not None else None
    check("and then nothing is left on screen", took is not None and 1.5 < stayed < 3.5,
          f"banner up for {stayed and round(stayed, 2)} s")
    check("the focus never moved", focused() == before, f"{focused()} vs {before}")

    # --- 2. click-through, then STOP ALL in the middle --------------------------------------------
    check("a window to click under the card", clicklog(cx, cy))
    b0, iv, ch = await start(op)
    check("another challenge", b0 is not None, str(ch))
    if b0 is not None:
        await until_t(b0 + 0.3)
        lines = len(open(CLICKLOG).read().splitlines())
        rfb.pointer(cx, cy)
        time.sleep(0.1)
        rfb.pointer(cx, cy, 1)
        rfb.pointer(cx, cy, 0)
        t0 = time.monotonic()
        while time.monotonic() - t0 < 1 and len(open(CLICKLOG).read().splitlines()) == lines:
            time.sleep(0.02)
        check("a click on the ring's middle lands on the window under it",
              len(open(CLICKLOG).read().splitlines()) > lines)
        await until_t(b0 + 2 * iv + 0.1)
        check("  ... while the card is up", top_named("oos-beat") is not None)
        async with op.http.post(SERVER + "/api/op/stop_all") as r:
            check("STOP ALL mid-beat", r.status == 200)
        took = gone(1.0)
        check("  ... takes the card down at once", took is not None and took < 0.3, f"after {took and round(took * 1000)} ms")
    subprocess.run(["pkill", "-f", "oos-test-clicklog"])
    await settle(op)
    keylog_window()

    # --- 3. a failed challenge, and STOP ALL while its banner is up --------------------------------
    b0, iv, ch = await start(op)
    check("a challenge left untapped", b0 is not None, str(ch))
    if b0 is not None:
        banner = await wait_named("oos-beat-result", 15)
        lit = count(box(banner), red) if banner else 0
        check("ends OUT OF SYNC, in red", banner is not None and lit > 2000, f"{lit} red pixels")
        async with op.http.post(SERVER + "/api/op/stop_all") as r:
            check("STOP ALL while the result is up", r.status == 200)
        took = gone(1.0)
        check("  ... takes the result down at once", took is not None and took < 0.3, f"after {took and round(took * 1000)} ms")
    await settle(op)

    # --- 4. the panic chord in the middle ----------------------------------------------------------
    b0, iv, ch = await start(op)
    check("a challenge for the panic chord", b0 is not None, str(ch))
    if b0 is not None:
        await until_t(b0 + iv + 0.1)
        check("  ... with its card up", top_named("oos-beat") is not None)
        for k in ("shift_l", "shift_r", "escape"):
            rfb.key(XK[k], True)
        for k in ("escape", "shift_r", "shift_l"):
            rfb.key(XK[k], False)
        took = gone(1.0)
        check("the panic chord takes the card down at once", took is not None and took < 0.3,
              f"after {took and round(took * 1000)} ms")
    await settle(op)

    # --- 4b. the operator ends the round in the middle ---------------------------------------------
    check("a round for the challenge", await op.call(t="op.round", on=True) == "ok")
    b0, iv, ch = await start(op)
    check("a challenge in the round", b0 is not None, str(ch))
    if b0 is not None:
        await until_t(b0 + iv + 0.1)
        check("  ... with its card up", top_named("oos-beat") is not None)
        check("the operator ends the round", await op.call(t="op.round", on=False) == "ok")
        took = gone(1.0)
        check("  ... which takes the card down at once (no result banner after it)",
              took is not None and took < 0.3, f"after {took and round(took * 1000)} ms")
        time.sleep(ch.get("beats", 8) * iv + 1.5)          # past where the result banner would have come
        check("  ... and nothing comes back", top_named("oos-beat") is None and top_named("oos-beat-result") is None)
    await settle(op)

    # --- 4c. the rm -rf and a challenge never share the screen ------------------------------------
    b0, iv, ch = await start(op)
    check("a challenge, then the rm -rf bought in the middle of it", b0 is not None, str(ch))
    if b0 is not None:
        await until_t(b0 + 0.3)
        code = await op.call(t="op.fire", effect="terminal.fake_rm")
        check("  ... is refused while the card is up (busy)", code == "busy", code)
        check("  ... and the card stays", top_named("oos-beat") is not None)
        async with op.http.post(SERVER + "/api/op/stop_all") as r:
            pass
    await settle(op)
    keylog_window()
    await op.call(t="op.fire", effect=TROLL, ttl_ms=60000)
    code = await op.call(t="op.fire", effect="terminal.fake_rm")
    check("the rm -rf on its own", code == "ok", code)
    if code == "ok":
        await asyncio.sleep(1.0)
        await op.call(t="op.reset_round")                   # no challenge cooldown in the way
        code = await op.call(t="op.challenge")
        check("  ... then F9: no challenge while it has the screen (busy)", code == "busy", code)
        await asyncio.sleep(0.5)
        check("  ... and no card", top_named("oos-beat") is None)
        async with op.http.post(SERVER + "/api/op/stop_all") as r:
            pass
    await settle(op)
    keylog_window()

    # --- 5. the tick ---------------------------------------------------------------------------------
    await sound_checks(op, snap)
    await settle(op)

    # --- 6. the agent killed in the middle: nothing may stay behind -------------------------------
    b0, iv, ch = await start(op)
    check("a challenge for the crash", b0 is not None, str(ch))
    if b0 is not None:
        await until_t(b0 + iv + 0.1)
        subprocess.run(["pkill", "-KILL", "-f", "python3 -m oos_agent"])
        took = gone(2.0)
        check("killing the agent takes the card with it (the X server does)", took is not None,
              f"after {took and round(took * 1000)} ms")
        time.sleep(0.3)
        stale = [f for f in os.listdir("/tmp") if f.startswith("oos-beat-") and f.endswith(".wav")]
        check("  ... and the tick player (the kernel does)",
              subprocess.run(["pgrep", "-f", "client-name=oos-beat"], capture_output=True).returncode != 0)
        await op.close()
        op = await operator()
        snap = await op.until(lambda s: s["room"]["agent_online"], 20)
        check("the agent comes back", snap is not None)
        time.sleep(1.0)
        left = [f for f in os.listdir("/tmp") if f.startswith("oos-beat-") and f.endswith(".wav")]
        check("  ... and sweeps up any tick file left behind", not left, f"{len(stale)} left by the crash, {len(left)} now")
    await settle(op)
    await op.call(t="op.reset_round")
    await op.close()


if __name__ == "__main__":
    asyncio.run(run())
    subprocess.run(["pkill", "-f", "tests/keylog.py"])
    subprocess.run(["pkill", "-f", "oos-test-clicklog"])
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
