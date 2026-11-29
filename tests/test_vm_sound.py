#!/usr/bin/env python3
"""The Docker VM's sound reaches the viewer page (issue #68).

The VM container (vm/docker) has no sound card. PipeWire's default output there is a null sink,
"speakers"; oos-audio-stream sends what it plays, as raw PCM, through websockify under the token
"<desktop token>-audio", and oos-audio.js in the viewer page (oos.html) plays it. This checks what
someone watching the VM in a browser would hear, from the outside in:

- the viewer page carries the player, and the player is served;
- the stream says 48 kHz stereo 16-bit and delivers it at that rate, silence included;
- a click an app plays in the VM (paplay, as the desktop user) arrives promptly, left and right
  intact; a wrong token gets nothing;
- standalone only: headless Firefox, with autoplay blocked as in a normal browser and driven with
  real clicks (Marionette), opens the real oos.html. Unclicked it stays silent and takes no stream;
  a click starts it and it plays the click. With two pages only the last one clicked plays; a
  stalled connection is replaced without a reload; the ScriptProcessor fallback plays; so does
  the page inside another origin's frame. With autoplay allowed, a page that starts by itself
  plays alone but stays quiet beside a clicked one. Firefox's output goes to a sink of its own,
  recorded here, never to "speakers" (that would loop back).

vm/up --check runs the stream checks (check.py imports this). The whole file runs inside the VM
container as root, once vm/up --check has copied tests/ in:
    docker exec oos-vm-docker python3 /opt/oos/tests/test_vm_sound.py
Anywhere without the VM's sound (the browser desktop, so tools/mvp test) it prints SKIP and exits 0.
"""
import asyncio
import os
import shutil
import signal
import statistics
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

STREAMER = "/usr/local/bin/oos-audio-stream"
TOKENS = "/etc/oos/vnc-tokens"
WEB = "http://127.0.0.1:6080"
USER, UID = "demo", 1000
RATE, CH = 48000, 2
BYTES_PER_S = RATE * CH * 2
CLICK = "/tmp/oos-test-click.wav"
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<62} {detail}", flush=True)


def audio_token():
    """The "-audio" token vm/up wrote for websockify, or None."""
    try:
        with open(TOKENS) as f:
            for line in f:
                name = line.split(":", 1)[0].strip()
                if name.endswith("-audio"):
                    return name
    except OSError:
        pass
    return None


def why_unavailable():
    """None where the VM's sound is set up, else why this cannot run."""
    if not os.path.exists(STREAMER):
        return "no oos-audio-stream: this is not the Docker VM (the browser desktop has no sound)"
    if os.getuid() != 0:
        return "run it as root in the VM container"
    if not audio_token():
        return f"no -audio token in {TOKENS}: start the VM with vm/up, which writes it"
    return None


def as_user(argv, **kw):
    """argv as the desktop user in its sound session (root is refused by pipewire-pulse)."""
    env = ["env", "-i", "PATH=/usr/local/bin:/usr/bin:/bin", f"HOME=/home/{USER}",
           f"XDG_RUNTIME_DIR=/run/user/{UID}"]
    return ["runuser", "-u", USER, "--", *env, *argv]


def pactl(*args):
    return subprocess.run(as_user(["pactl", *args]), capture_output=True, text=True, timeout=5).stdout


def write_click():
    """A 20 ms 1 kHz square, left at 0.8 and right at 0.4 of full scale (a swapped or shifted
    channel shows), then 50 ms of silence."""
    n = RATE * 20 // 1000
    a = int(0.8 * 32767)
    pcm = b"".join(struct.pack("<hh", v, v // 2) for v in ((a if (i // 24) % 2 == 0 else -a) for i in range(n)))
    pcm += bytes(BYTES_PER_S * 50 // 1000)
    hdr = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + len(pcm), b"WAVE", b"fmt ", 16, 1, CH, RATE,
                      BYTES_PER_S, CH * 2, 16, b"data", len(pcm))
    with open(CLICK, "wb") as f:
        f.write(hdr + pcm)
    os.chmod(CLICK, 0o644)


def play_click():
    """Play the click as an app in the VM would (default output). Returns when it was started."""
    t0 = time.monotonic()
    subprocess.Popen(as_user(["paplay", CLICK]), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return t0


class Onsets:
    """Finds clicks in s16le stereo: a sample over a quarter of full scale after 0.3 s of quiet."""
    def __init__(self):
        self.thresh = 32767 // 4
        self.quiet = int(0.3 * RATE)
        self.since_loud = 10 ** 9
        self.hits = []
        self.peak_l = self.peak_r = 0
        self.rest = b""

    def feed(self, t, data):
        data = self.rest + data
        cut = len(data) - len(data) % 4
        self.rest = data[cut:]
        s = struct.unpack(f"<{cut // 2}h", data[:cut])
        if not s:
            return
        left, right = s[0::2], s[1::2]
        loud = False
        for v in left:
            if abs(v) > self.thresh:
                if self.since_loud > self.quiet:
                    self.hits.append(t)
                self.since_loud = 0
                loud = True
            else:
                self.since_loud += 1
        if loud:
            self.peak_l = max(self.peak_l, max(left), -min(left))
            self.peak_r = max(self.peak_r, max(right), -min(right))


def delays(starts, hits, window):
    """For each click started, how long until it was heard (None if it never was)."""
    out = []
    for t0 in starts:
        later = [h - t0 for h in hits if 0 <= h - t0 < window]
        out.append(min(later) if later else None)
    return out


def summary(ds):
    heard = [d for d in ds if d is not None]
    med = statistics.median(heard) * 1000 if heard else None
    return heard, (f"{len(heard)}/{len(ds)} heard, median {med:.0f} ms, max {max(heard) * 1000:.0f} ms"
                   if heard else f"0/{len(ds)} heard")


class Stream:
    """The VM's sound as the viewer page gets it: websockify, token "<token>-audio"."""
    def __init__(self, token):
        self.token = token
        self.header = None
        self.session = self.ws = None
        self.chunks = []                       # (arrival time, PCM bytes)
        self.reader = None

    async def open(self, timeout=5.0):
        import aiohttp
        self.session = aiohttp.ClientSession()
        try:
            self.ws = await asyncio.wait_for(self.session.ws_connect(
                f"ws://127.0.0.1:6080/websockify?token={self.token}", protocols=("binary",), max_msg_size=0), timeout)
            buf = b""
            deadline = time.monotonic() + timeout
            while len(buf) < 12:
                msg = await asyncio.wait_for(self.ws.receive(), max(0.1, deadline - time.monotonic()))
                if msg.type != aiohttp.WSMsgType.BINARY:
                    return False
                buf += msg.data
            self.header = struct.unpack("<4sIHH", buf[:12])
            if buf[12:]:
                self.chunks.append((time.monotonic(), buf[12:]))
            self.reader = asyncio.create_task(self._read())
            return True
        except (asyncio.TimeoutError, OSError, aiohttp.ClientError):
            return False

    async def _read(self):
        import aiohttp
        async for msg in self.ws:
            if msg.type == aiohttp.WSMsgType.BINARY:
                self.chunks.append((time.monotonic(), msg.data))

    async def close(self):
        if self.reader:
            self.reader.cancel()
        if self.ws is not None:
            await self.ws.close()
        if self.session is not None:
            await self.session.close()

    def rate(self, since, until):
        """Bytes per second of PCM that arrived between two times."""
        got = [(t, len(d)) for t, d in self.chunks if since <= t <= until]
        if len(got) < 2:
            return 0.0
        return sum(n for _, n in got[1:]) / (got[-1][0] - got[0][0])

    def onsets(self, since):
        det = Onsets()
        for t, d in self.chunks:
            if t >= since:
                det.feed(t, d)
        return det


async def click_delays(stream, clicks=3, period=0.7, window=0.6):
    """Play clicks in the VM and time when each arrives in the stream. Returns (delays, onsets)."""
    write_click()
    since = time.monotonic()
    starts = []
    for _ in range(clicks):
        starts.append(play_click())
        await asyncio.sleep(period)
    await asyncio.sleep(max(0.0, window - period) + 0.3)
    det = stream.onsets(since)
    return delays(starts, det.hits, window), det


async def stream_checks(check=check):
    """What check.py runs: the page has the player, the stream's format, rate and promptness.
    Returns the open Stream (the caller closes it), or None if it could not connect."""
    token = audio_token()
    try:
        page = urllib.request.urlopen(f"{WEB}/oos.html", timeout=5).read().decode()
        player = urllib.request.urlopen(f"{WEB}/oos-audio.js", timeout=5).read().decode()
        ok = 'src="oos-audio.js"' in page and "oos-pcm" in player
        detail = ""
    except OSError as exc:
        ok, detail = False, str(exc)
    check("sound: the viewer page loads the player (oos-audio.js)", ok, detail)

    stream = Stream(token)
    connected = await stream.open()
    check("sound: the page's audio stream connects through websockify", connected,
          stream.header and f"header {stream.header}" or f"token {token}")
    if not connected:
        await stream.close()
        return None
    check("sound: the stream is 48 kHz stereo 16-bit", stream.header == (b"OOSA", RATE, CH, 16), str(stream.header))
    t0 = time.monotonic()
    await asyncio.sleep(2.6)                   # nothing plays: the silence must flow too
    rate = stream.rate(t0 + 0.5, t0 + 2.6)
    check("sound: PCM flows at the stream's rate, silence included", 0.95 <= rate / BYTES_PER_S <= 1.05,
          f"{rate:.0f} B/s (expect {BYTES_PER_S})")

    ds, det = await click_delays(stream)
    heard, text = summary(ds)
    check("sound: a click played in the VM arrives promptly", len(heard) == len(ds) and max(heard) < 0.3, text)
    ratio = det.peak_r / det.peak_l if det.peak_l else 0
    check("sound: left and right arrive intact", det.peak_l > 0.7 * 32767 and 0.4 <= ratio <= 0.6,
          f"peaks L {det.peak_l / 32767:.2f} R {det.peak_r / 32767:.2f} (sent 0.80, 0.40)")

    wrong = Stream("oos-wrong-audio")
    refused = not await wrong.open(timeout=3)
    await wrong.close()
    check("sound: a wrong token gets no sound", refused)
    return stream



# ---- standalone: the real page in headless Firefox --------------------------------------------

FF_SINK = "oos_test_browser_out"
# A test profile with autoplay blocked, as in a normal browser: Web Audio waits for a click.
FF_PREFS = """// test profile only
user_pref("media.autoplay.default", 1);
user_pref("media.autoplay.blocking_policy", 0);
user_pref("media.autoplay.block-webaudio", true);
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("toolkit.telemetry.reportingpolicy.firstRun", false);
user_pref("browser.aboutwelcome.enabled", false);
user_pref("browser.startup.homepage_override.mstone", "ignore");
"""
# The same with autoplay allowed (some kiosks, or a site the user allowed): pages start by themselves.
FF_PREFS_AUTOPLAY = (FF_PREFS.replace('"media.autoplay.default", 1', '"media.autoplay.default", 0')
                     .replace('"media.autoplay.block-webaudio", true', '"media.autoplay.block-webaudio", false'))
AUDIO_PORT = 5903                             # oos-audio-stream
FRAME_PORT = 8090                              # a page on another origin that embeds the desktop


def firefox_sink():
    """The sink Firefox's sound goes to, by name, or "" if it plays nothing yet."""
    sinks = {line.split("\t")[0]: line.split("\t")[1] for line in pactl("list", "short", "sinks").splitlines()
             if line.count("\t") >= 1}
    cur, out = None, ""
    for line in pactl("list", "sink-inputs").splitlines():
        line = line.strip()
        if line.startswith("Sink:"):
            cur = sinks.get(line.split()[1], line.split()[1])
        elif "application.name" in line and "Firefox" in line and cur:
            out = cur
    return out


def tcp_conns(port):
    """Established TCP connections to 127.0.0.1:<port>: [(client side inode)], from /proc."""
    out = []
    with open("/proc/net/tcp") as f:
        for line in list(f)[1:]:
            p = line.split()
            if p[3] == "01" and int(p[2].split(":")[1], 16) == port:   # remote end is the port
                out.append(int(p[9]))
    return out


def stream_clients():
    """How many pages (through websockify) are connected to oos-audio-stream now."""
    return len(tcp_conns(AUDIO_PORT))


def pids_holding(inodes):
    """The processes that hold any of these sockets."""
    want = {f"socket:[{i}]" for i in inodes}
    pids = set()
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            for fd in os.listdir(f"/proc/{pid}/fd"):
                if os.readlink(f"/proc/{pid}/fd/{fd}") in want:
                    pids.add(int(pid))
        except OSError:
            pass
    return pids


class Marionette:
    """Just enough of Firefox's Marionette protocol: real input events, and scripts in the page."""
    def __init__(self, port=2828, timeout=30):
        import socket
        deadline = time.monotonic() + timeout
        while True:                            # until Firefox is up and answers the handshake
            try:
                self.sock = socket.create_connection(("127.0.0.1", port), timeout=10)
                self.f = self.sock.makefile("rb")
                self.id = 0
                self._recv()
                self.cmd("WebDriver:NewSession", {"capabilities": {}})
                return
            except (OSError, RuntimeError):
                if time.monotonic() > deadline:
                    raise
                time.sleep(0.5)

    def _recv(self):
        import json
        n = b""
        while (c := self.f.read(1)) != b":":
            if not c:
                raise ConnectionError("marionette closed")
            n += c
        return json.loads(self.f.read(int(n)))

    def cmd(self, name, params=None):
        import json
        self.id += 1
        body = json.dumps([0, self.id, name, params or {}]).encode()
        self.sock.sendall(str(len(body)).encode() + b":" + body)
        while True:
            r = self._recv()
            if r[0] == 1 and r[1] == self.id:
                if r[2]:
                    raise RuntimeError(f"{name}: {r[2]}")
                return r[3]

    def js(self, script):
        """Run script in the current page or frame; a returned promise is awaited."""
        res = self.cmd("WebDriver:ExecuteScript", {"script": script, "args": []})
        return res.get("value") if isinstance(res, dict) else res

    def click(self, x, y):
        self.cmd("WebDriver:PerformActions", {"actions": [{
            "type": "pointer", "id": "mouse", "parameters": {"pointerType": "mouse"},
            "actions": [{"type": "pointerMove", "x": x, "y": y, "origin": "viewport"},
                        {"type": "pointerDown", "button": 0}, {"type": "pointerUp", "button": 0}]}]})
        self.cmd("WebDriver:ReleaseActions")


STATS = "return window.oosAudio ? window.oosAudio.stats() : null"


async def until(pred, timeout, step=0.25):
    deadline = time.monotonic() + timeout
    while True:
        value = pred()
        if value or time.monotonic() > deadline:
            return value
        await asyncio.sleep(step)


async def browser_checks(check=check):
    """Headless Firefox opens the real oos.html as a viewer would, with autoplay blocked, and plays
    the VM's sound. Its output goes to a sink of its own (FF_SINK), recorded with parec; speakers
    must never get it, or it would loop. It checks, through real input events (Marionette):
    - before any click the page is silent and does not even take the stream;
    - a click starts it, and a click played in the VM is heard, left and right intact;
    - with two desktop pages open only the one last clicked plays (they would echo);
    - a connection that stalls without closing is replaced by the page itself, no reload;
    - the slower ScriptProcessor player (pages that are not a secure context) also plays;
    - a page on another origin that embeds the desktop starts it with a click inside the frame;
    - where autoplay is allowed, a page that starts by itself plays when it is alone, but stays
      quiet while a clicked page plays (vm/up's new tab must not silence the stage window)."""
    if not shutil.which("firefox-esr"):
        print("SKIP  the page in a browser: no firefox-esr in this VM")
        return
    if "oos_audio_lag" in pactl("list", "short", "sinks"):
        print("SKIP  the page in a browser: an audio troll is on (Firefox's sound would go through it)")
        return
    token = audio_token()[: -len("-audio")]
    page = f"{WEB}/oos.html?token={token}"
    home = tempfile.mkdtemp(prefix="oos-test-ff-")
    for name, prefs in (("profile", FF_PREFS), ("autoplay", FF_PREFS_AUTOPLAY)):
        os.makedirs(f"{home}/{name}")
        with open(f"{home}/{name}/user.js", "w") as f:
            f.write(prefs)
    with open(f"{home}/frame.html", "w") as f:
        f.write(f'<!doctype html><title>frame</title><body style="margin:0">'
                f'<iframe src="http://localhost:6080/oos.html?token={token}" width="800" height="450"></iframe>')
    subprocess.run(["chown", "-R", f"{USER}:{USER}", home])
    module = pactl("load-module", "module-null-sink", f"sink_name={FF_SINK}").strip()
    ff = rec = web = stopped = None
    try:
        check("browser: the VM's default output is still speakers", pactl("get-default-sink").strip() == "speakers")
        await until(lambda: stream_clients() == 0, 5)          # the stream checks' own client is gone
        # A desktop page someone already has open (the tab vm/up opened) may be connected: count
        # only ours, and never touch its connection.
        base, theirs = stream_clients(), set(tcp_conns(AUDIO_PORT))

        def launch(profile):
            log = open(f"{home}/firefox-{profile}.log", "w")
            return subprocess.Popen(as_user(["env", f"HOME={home}", f"PULSE_SINK={FF_SINK}", "firefox-esr",
                                             "--headless", "--no-remote", "--marionette",
                                             "--profile", f"{home}/{profile}"]),
                                    stdout=log, stderr=log, start_new_session=True)
        ff = launch("profile")
        mn = await asyncio.to_thread(Marionette)
        rec = subprocess.Popen(
            as_user(["parec", "--raw", "--format=s16le", f"--rate={RATE}", f"--channels={CH}", "--latency-msec=10",
                     f"--device={FF_SINK}.monitor", "--property=node.dont-move=true",
                     "--property=node.dont-reconnect=true"]),
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
        det = [Onsets()]

        def record():                          # a thread: Marionette's calls block this loop
            while chunk := os.read(rec.stdout.fileno(), 4096):
                det[0].feed(time.monotonic(), chunk)
        threading.Thread(target=record, daemon=True).start()

        async def listen(clicks=4, period=0.8, window=0.7):
            """Play clicks in the VM and time them in Firefox's output. Returns (delays, onsets)."""
            det[0] = Onsets()
            write_click()
            starts = []
            for _ in range(clicks):
                starts.append(play_click())
                await asyncio.sleep(period)
            await asyncio.sleep(0.4)
            return delays(starts, det[0].hits, window), det[0]

        def stats():
            try:
                return mn.js(STATS) or {}
            except RuntimeError as exc:
                return {"error": str(exc)[:80]}

        def state():
            return stats().get("state")

        # 1. Opened, nobody has clicked: silent, and no stream taken (its samples would pile up).
        mn.cmd("WebDriver:Navigate", {"url": page})
        await until(lambda: state(), 10)
        await asyncio.sleep(1.5)
        s = stats()
        ds, _ = await listen(clicks=2)
        quiet_heard = sum(d is not None for d in ds)
        check("browser: before any click the page is silent", s.get("state") == "suspended" and quiet_heard == 0,
              f"state {s.get('state')}, {quiet_heard}/2 heard")
        check("browser: ... and takes no stream", stream_clients() == base, f"{stream_clients() - base} connected")

        # 2. One click into the desktop: it plays.
        mn.click(20, 360)
        running = await until(lambda: state() == "running", 5)
        await until(lambda: stream_clients() == base + 1, 5)
        await asyncio.sleep(1.0)
        check("browser: a click starts the page's sound", running and stream_clients() == base + 1,
              f"{stats()}"[:160])
        sink = firefox_sink()
        check("browser: Firefox plays into its own sink, not the VM's speakers", sink == FF_SINK, sink or "nothing")
        if sink != FF_SINK:
            return
        ds, d = await listen(clicks=5)
        heard, text = summary(ds)
        check("browser: the page plays a click from the VM", len(heard) >= 4 and statistics.median(heard) < 0.4, text)
        ratio = d.peak_r / d.peak_l if d.peak_l else 0
        check("browser: left and right as the VM played them", 0.4 <= ratio <= 0.6,
              f"peaks L {d.peak_l / 32767:.2f} R {d.peak_r / 32767:.2f} (sent 0.80, 0.40)")

        # 3. A second desktop page in the same browser (vm/up opened one, then the kiosk window):
        #    only the page last clicked plays, else every sound echoes.
        first = mn.cmd("WebDriver:GetWindowHandle")["value"]
        second = mn.cmd("WebDriver:NewWindow", {"type": "tab"})["handle"]
        mn.cmd("WebDriver:SwitchToWindow", {"handle": second})
        mn.cmd("WebDriver:Navigate", {"url": page})
        await until(lambda: state(), 10)
        mn.click(20, 360)
        await until(lambda: state() == "running", 5)
        await asyncio.sleep(1.5)
        b = stats()
        mn.cmd("WebDriver:SwitchToWindow", {"handle": first})
        a = stats()
        check("browser: a second page clicked takes the sound, the first goes quiet",
              b.get("state") == "running" and a.get("state") == "suspended" and a.get("quiet") is True,
              f"new {b.get('state')}, old {a.get('state')} quiet={a.get('quiet')}")
        check("browser: ... so only one page takes the stream", stream_clients() == base + 1,
              f"{stream_clients() - base} connected")
        mn.click(20, 360)                              # back to the first page
        await until(lambda: state() == "running", 5)
        await asyncio.sleep(1.5)
        a = stats()
        mn.cmd("WebDriver:SwitchToWindow", {"handle": second})
        b = stats()
        ds, _ = await listen(clicks=3)
        heard, text = summary(ds)
        check("browser: clicking the first page again gives it back the sound",
              a.get("state") == "running" and b.get("state") == "suspended" and stream_clients() == base + 1
              and len(heard) == 3, f"first {a.get('state')}, second {b.get('state')}, {text}")
        mn.cmd("WebDriver:CloseWindow")
        mn.cmd("WebDriver:SwitchToWindow", {"handle": first})

        # 4. The connection stalls without closing (its websockify process frozen): the page
        #    notices the silence on the wire, dials again, and plays on with no reload.
        holders = pids_holding(set(tcp_conns(AUDIO_PORT)) - theirs) - {os.getpid()}
        stopped = [p for p in holders if "websockify" in open(f"/proc/{p}/cmdline").read()]
        for p in stopped:
            os.kill(p, signal.SIGSTOP)
        await asyncio.sleep(4.5)
        ds, _ = await listen(clicks=4)
        heard, text = summary(ds)
        check("browser: a stalled connection is replaced without a reload", len(stopped) == 1 and len(heard) >= 3,
              f"froze {len(stopped)} websockify process(es); then {text}")
        for p in stopped:
            os.kill(p, signal.SIGCONT)
        stopped = None

        # 5. The fallback player, which pages that are not a secure context get (an http:// LAN
        #    address): forced here with ?audio=sp.
        mn.cmd("WebDriver:Navigate", {"url": page + "&audio=sp"})
        await until(lambda: state(), 10)
        mn.click(20, 360)
        await until(lambda: state() == "running", 5)
        await asyncio.sleep(1.0)
        s = stats()
        ds, _ = await listen(clicks=4)
        heard, text = summary(ds)
        check("browser: the ScriptProcessor player plays too", s.get("path") == "script-processor" and
              len(heard) >= 3 and statistics.median(heard) < 0.45, f"{s.get('path')}, {text}")

        # 6. Embedded in a page from another origin: a click inside the frame starts it.
        web = subprocess.Popen(["python3", "-m", "http.server", str(FRAME_PORT), "--bind", "127.0.0.1",
                                "--directory", home], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        await asyncio.sleep(0.5)
        mn.cmd("WebDriver:Navigate", {"url": f"http://127.0.0.1:{FRAME_PORT}/frame.html"})
        await asyncio.sleep(1.0)
        mn.cmd("WebDriver:SwitchToFrame", {"id": 0})
        await until(lambda: state(), 10)
        await asyncio.sleep(1.0)
        before = state()
        mn.click(20, 200)
        await until(lambda: state() == "running", 5)
        await asyncio.sleep(1.0)
        after = state()
        ds, _ = await listen(clicks=3)
        heard, text = summary(ds)
        check("browser: embedded in another origin's page, a click in the frame starts it",
              before == "suspended" and after == "running" and len(heard) >= 2, f"{before} -> {after}, {text}")

        # 7. Autoplay allowed (a kiosk flag, or a site the user allowed): pages start by themselves.
        #    Alone, such a page plays: it must never be silent. A click picks between two of them.
        #    And next to a page someone clicked it stays quiet: after a VM restart vm/up opens a
        #    new tab in front, and that must not silence the stage window.
        os.killpg(ff.pid, signal.SIGKILL)
        ff.wait()
        await until(lambda: not subprocess.run(["pgrep", "-u", USER, "-f", "firefox"], capture_output=True).stdout, 10)
        ff = launch("autoplay")
        mn = await asyncio.to_thread(Marionette)
        mn.cmd("WebDriver:Navigate", {"url": page})
        alone = await until(lambda: state() == "running", 10)
        await asyncio.sleep(1.5)
        check("autoplay: a page that starts by itself plays when it is alone",
              alone and stream_clients() == base + 1, f"{stats()}"[:120])
        first = mn.cmd("WebDriver:GetWindowHandle")["value"]
        second = mn.cmd("WebDriver:NewWindow", {"type": "tab"})["handle"]
        mn.cmd("WebDriver:SwitchToWindow", {"handle": second})
        mn.cmd("WebDriver:Navigate", {"url": page})
        await until(lambda: state() == "running", 10)
        mn.click(20, 360)
        await until(lambda: stats().get("holder") is True, 5)
        await asyncio.sleep(1.5)
        b = stats()
        mn.cmd("WebDriver:SwitchToWindow", {"handle": first})
        a = stats()
        check("autoplay: of two such pages, the one clicked keeps the sound",
              b.get("state") == "running" and a.get("state") == "suspended" and a.get("quiet") is True
              and stream_clients() == base + 1,
              f"clicked {b.get('state')}, other {a.get('state')} quiet={a.get('quiet')}, "
              f"{stream_clients() - base} connected")
        third = mn.cmd("WebDriver:NewWindow", {"type": "tab"})["handle"]
        mn.cmd("WebDriver:SwitchToWindow", {"handle": third})
        mn.cmd("WebDriver:Navigate", {"url": page})
        await until(lambda: state(), 10)
        await asyncio.sleep(2.0)
        c = stats()
        mn.cmd("WebDriver:SwitchToWindow", {"handle": second})
        b = stats()
        ds, _ = await listen(clicks=3)
        heard, text = summary(ds)
        check("autoplay: a new page stays quiet while the clicked page plays on",
              c.get("state") == "suspended" and c.get("quiet") is True and b.get("state") == "running"
              and stream_clients() == base + 1 and len(heard) == 3,
              f"new {c.get('state')} quiet={c.get('quiet')}, clicked {b.get('state')}, "
              f"{stream_clients() - base} connected, {text}")
    finally:
        for p in stopped or []:
            os.kill(p, signal.SIGCONT)
        if web is not None:
            web.kill()
        # Whole process groups: killing runuser alone would leave its child running.
        for proc in (rec, ff):
            if proc is not None:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
        for proc in (rec, ff):
            if proc is not None:
                proc.wait()
        # Firefox is gone before its sink is: it would fall back to speakers and loop.
        if module.isdigit():
            pactl("unload-module", module)
        shutil.rmtree(home, ignore_errors=True)


async def main():
    stream = await stream_checks()
    if stream:
        await stream.close()
    await browser_checks()


if __name__ == "__main__":
    why = why_unavailable()
    if why:
        print(f"SKIP  test_vm_sound.py: {why}")
        sys.exit(0)
    asyncio.run(main())
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
