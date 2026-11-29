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
- standalone only: headless Firefox opens the real oos.html, connects and plays the click. Its
  output goes to a sink of its own, recorded here, never to "speakers" (that would loop back).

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
FF_PREFS = """// test profile only: let the page start sound without a click; console.log to stdout
user_pref("media.autoplay.default", 0);
user_pref("media.autoplay.blocking_policy", 0);
user_pref("media.autoplay.block-webaudio", false);
user_pref("devtools.console.stdout.content", true);
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("toolkit.telemetry.reportingpolicy.firstRun", false);
user_pref("browser.aboutwelcome.enabled", false);
"""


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


async def browser_checks(check=check):
    """Headless Firefox opens the real oos.html and plays the VM's sound. Its output goes to a sink
    of its own (FF_SINK), recorded with parec; speakers must never get it, or it would loop."""
    if not shutil.which("firefox-esr"):
        print("SKIP  the page in a browser: no firefox-esr in this VM")
        return
    if "oos_audio_lag" in pactl("list", "short", "sinks"):
        print("SKIP  the page in a browser: an audio troll is on (Firefox's sound would go through it)")
        return
    token = audio_token()[: -len("-audio")]
    home = tempfile.mkdtemp(prefix="oos-test-ff-")
    os.makedirs(f"{home}/profile")
    with open(f"{home}/profile/user.js", "w") as f:
        f.write(FF_PREFS)
    subprocess.run(["chown", "-R", f"{USER}:{USER}", home])
    module = pactl("load-module", "module-null-sink", f"sink_name={FF_SINK}").strip()
    ff = rec = None
    try:
        check("browser: the VM's default output is still speakers", pactl("get-default-sink").strip() == "speakers")
        log = open(f"{home}/firefox.log", "w")
        url = f"{WEB}/oos.html?token={token}&audio-debug=1"
        ff = subprocess.Popen(as_user(["env", f"HOME={home}", f"PULSE_SINK={FF_SINK}", "firefox-esr", "--headless",
                                       "--no-remote", "--profile", f"{home}/profile", url]),
                              stdout=log, stderr=log, start_new_session=True)
        running, lines = False, []
        for _ in range(90):
            await asyncio.sleep(0.5)
            with open(f"{home}/firefox.log", errors="replace") as f:
                lines = [line.strip() for line in f if line.strip()]
            stats = [line for line in lines if "oos-audio {" in line]
            if stats and "running" in stats[-1]:     # console.log escapes the JSON's quotes
                running = True
                break
        check("browser: the real oos.html starts its player", running,
              (stats[-1] if stats else "no stats; Firefox said: " + " | ".join(lines[-3:]))[:200])
        if not running:
            return
        await asyncio.sleep(1.0)
        sink = firefox_sink()
        check("browser: Firefox plays into its own sink, not the VM's speakers", sink == FF_SINK, sink or "nothing")
        if sink != FF_SINK:
            return
        rec = await asyncio.create_subprocess_exec(
            *as_user(["parec", "--raw", "--format=s16le", f"--rate={RATE}", f"--channels={CH}", "--latency-msec=10",
                      f"--device={FF_SINK}.monitor", "--property=node.dont-move=true",
                      "--property=node.dont-reconnect=true"]),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, start_new_session=True)
        det = Onsets()

        async def record():
            while chunk := await rec.stdout.read(4096):
                det.feed(time.monotonic(), chunk)
        task = asyncio.create_task(record())
        await asyncio.sleep(1.0)
        write_click()
        starts = []
        for _ in range(5):
            starts.append(play_click())
            await asyncio.sleep(0.8)
        await asyncio.sleep(0.5)
        task.cancel()
        ds = delays(starts, det.hits, 0.7)
        heard, text = summary(ds)
        check("browser: the page plays a click from the VM", len(heard) >= 4 and statistics.median(heard) < 0.4, text)
        ratio = det.peak_r / det.peak_l if det.peak_l else 0
        check("browser: left and right as the VM played them", 0.4 <= ratio <= 0.6,
              f"peaks L {det.peak_l / 32767:.2f} R {det.peak_r / 32767:.2f} (sent 0.80, 0.40)")
    finally:
        # Whole process groups: killing runuser alone would leave its child running.
        for proc in (rec, ff):
            if proc is not None:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
        if rec is not None:
            await rec.wait()
        if ff is not None:
            ff.wait()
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
