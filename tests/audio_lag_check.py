#!/usr/bin/env python3
"""Hand-run check of audio.lag (agent/oos_agent/effects/audio.py, issue #65): what a listener hears.

It drives the effect class directly, as root, the way the VM's agent does (session.spawn and
run_as, demoted to the desktop user), and measures sound, not exit codes:

  click  (default) A click played to the default output reaches that output's monitor delay_ms
         late (within 30 ms), measured against a reference click that bypasses the filter. A
         recorder pinned the way the VM's sound stream is (node.dont-move, started before the
         effect) hears the delay too. A stream already playing is taken into the filter and given
         back. The default sink never changes. stop() leaves no process, no sink, no file, and
         WirePlumber's saved state byte for byte as it was. start/stop/start works (a solo show
         pauses and resumes effects). A user with no sound session fails at once. An agent killed
         with SIGKILL takes the filter with it, and a filter left without that protection is
         removed by the next agent.
  av     Firefox ESR plays a video with a beep and a white flash every 2 s, once without the effect
         and once with it, as a plain <video> and through MediaSource (YouTube's path). With the
         effect the picture must lead the sound by delay_ms more (within 50 ms). Then the demo's
         order: the effect is fired while the video plays (at 7 s) and cleared while it still plays
         (at 17 s); the beeps before must be on time, those while it is on delay_ms late, those after
         on time again (each within 50 ms), with the video playing through. Needs firefox-esr. The
         clip is the demo's own prop, agent/oos_agent/media/lipsync.webm (a ball that bonks at 2,
         4, ... 22 s), so it runs on the VM as it is; --clip FILE plays another clip with that beat,
         and --make-clip makes the old flash-and-beep one with ffmpeg.

Where: as root on the QEMU guest, on the Docker VM once it has sound (#68), or in a throwaway
container with PipeWire, where --start-session gives the user a headless session (pipewire,
wireplumber, pipewire-pulse) with a null sink "speakers" as the only output.

usage: python3 tests/audio_lag_check.py [click|av|all] [--delay MS] [--user demo] [--start-session]
                                       [--clip FILE | --make-clip]
"""
import argparse
import array
import asyncio
import glob
import http.server
import json
import math
import os
import pwd
import shutil
import signal
import statistics
import struct
import subprocess
import sys
import tempfile
import threading
import time
import wave

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "agent"))
sys.path.insert(0, "/opt/oos/agent")
from oos_agent import session  # noqa: E402

R = 48000
results = []
U = None                                    # the desktop user
WORK = ""                                   # scratch dir the desktop user can read


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<62} {detail}", flush=True)


def as_user(argv, **kw):
    return subprocess.Popen(argv, env=session.session_env(U), cwd=U.pw_dir,
                            preexec_fn=lambda: session.demote(U), **kw)


def pactl(*args):
    return session.run_as(U, ["pactl", *args]).stdout.strip()


def sinks():
    return [line.split("\t")[1] for line in pactl("list", "short", "sinks").splitlines() if "\t" in line]


def sink_index(name):
    for line in pactl("list", "short", "sinks").splitlines():
        cols = line.split("\t")
        if len(cols) > 1 and cols[1] == name:
            return int(cols[0])
    return None


def stream_sink(app):
    """The index of the sink the stream of application `app` plays to, or None."""
    try:
        for si in json.loads(pactl("-f", "json", "list", "sink-inputs") or "[]"):
            if si.get("properties", {}).get("application.name") == app:
                return si.get("sink")
    except ValueError:
        pass
    return None


def wireplumber_state():
    """WirePlumber's saved state (default nodes, stream properties), as {file: {key: value}},
    and the default metadata. Values are parsed: WirePlumber rewrites an entry with its JSON keys
    in another order when the test's own streams come and go, which changes nothing."""
    files = {}
    for path in glob.glob(os.path.join(U.pw_dir, ".local/state/wireplumber/**"), recursive=True):
        if os.path.isfile(path):
            entries = {}
            with open(path, errors="replace") as fh:
                for line in fh:
                    key, _, value = line.rstrip("\n").partition("=")
                    try:
                        entries[key] = json.loads(value)
                    except ValueError:
                        entries[key] = value
            files[path] = entries
    meta = session.run_as(U, ["pw-metadata", "-n", "default", "0"]).stdout
    return files, "\n".join(sorted(l for l in meta.splitlines() if "update:" in l))


def state_diff(a, b):
    """What changed between two wireplumber_state() snapshots."""
    out = [f"metadata: {a[1]!r} -> {b[1]!r}"] if a[1] != b[1] else []
    for path in sorted(set(a[0]) | set(b[0])):
        old, new = a[0].get(path, {}), b[0].get(path, {})
        for key in sorted(set(old) | set(new)):
            if old.get(key) != new.get(key):
                out.append(f"{os.path.basename(path)}: {key}: {old.get(key)!r} -> {new.get(key)!r}")
    return "; ".join(out)[:600]


def wait_for(pred, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.05)
    return bool(pred())


# ---- sounds -------------------------------------------------------------------------------------
def write_wav(path, frames):
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(R)
        w.writeframes(frames)
    os.chmod(path, 0o644)


def make_sounds():
    def click(left, right, pre=0.05, post=0.6):
        fr = bytearray(struct.pack("<hh", 0, 0) * int(pre * R))
        for i in range(int(0.005 * R)):
            v = int(30000 * math.sin(2 * math.pi * 1000 * i / R))
            fr += struct.pack("<hh", v if left else 0, v if right else 0)
        return bytes(fr + struct.pack("<hh", 0, 0) * int(post * R))
    write_wav(f"{WORK}/ref_L.wav", click(1, 0))
    write_wav(f"{WORK}/test_R.wav", click(0, 1))
    quiet = b"".join(struct.pack("<hh", v, v) for v in
                     (int(300 * math.sin(2 * math.pi * 440 * i / R)) for i in range(R)))
    write_wav(f"{WORK}/tone.wav", quiet * 40)  # 40 s, very quiet: below the click threshold


class Recorder:
    """parec on a monitor, pinned so WirePlumber never moves it (pin: the stream property).
    Keeps wall-clock read times so the av check can place each sample in time."""

    def __init__(self, source, pin="node.dont-reconnect", channels=2, latency_ms=10):
        self.ch = channels
        self.p = as_user(["parec", "-d", source, "--raw", "--format=s16le", f"--rate={R}",
                          f"--channels={channels}", f"--latency-msec={latency_ms}",
                          f"--process-time-msec={latency_ms}", f"--property={pin}=true"],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
        self.buf, self.t0s, self.fpos = bytearray(), [], []
        self.th = threading.Thread(target=self._read, daemon=True)
        self.th.start()

    def _read(self):
        frame = 2 * self.ch
        while True:
            b = self.p.stdout.read(480 * frame)
            t = time.time()
            if not b:
                break
            self.buf.extend(b)
            n = len(self.buf) // frame
            self.t0s.append(t - n / R)
            self.fpos.append(n)

    def frames(self):
        return len(self.buf) // (2 * self.ch)

    def stop(self):
        self.p.terminate()
        self.th.join(2)
        s = array.array("h")
        s.frombytes(bytes(self.buf[:len(self.buf) // (2 * self.ch) * 2 * self.ch]))
        return s

    def wall(self, i):
        """Wall time of sample i: the lower envelope of (read time - frames so far) near it."""
        near = [t for t, f in zip(self.t0s, self.fpos) if abs(f - i) < R]
        return (min(near) if near else min(self.t0s)) + i / R


def onset(samples, ch, start, channels=2, thr=3000):
    for i in range(start * channels + ch, len(samples), channels):
        if abs(samples[i]) > thr:
            return i // channels
    return None


def dual_trial(sink, rec=None, pin="node.dont-reconnect", wait_s=2.4):
    """Play a reference click on the left straight to the real sink (pinned, so it bypasses the
    filter) and, at the same moment, a test click on the right to the default output. Returns
    how much later the test click reached the sink's monitor, in ms (None if a click was lost)."""
    own = rec is None
    rec = rec or Recorder(f"{sink}.monitor", pin)
    time.sleep(0.6)
    b0 = rec.frames()
    ref = as_user(["paplay", "-d", sink, "--property=node.dont-reconnect=true", f"{WORK}/ref_L.wav"])
    test = as_user(["paplay", f"{WORK}/test_R.wav"])
    ref.wait(5)
    test.wait(5)
    time.sleep(wait_s)
    if own:
        s = rec.stop()
    else:
        s = array.array("h")
        s.frombytes(bytes(rec.buf[:len(rec.buf) // 4 * 4]))
    left, right = onset(s, 0, b0), onset(s, 1, b0)
    if left is None or right is None:
        return None
    return (right - left) * 1000 / R


def measure(sink, n=3, **kw):
    got = [d for d in (dual_trial(sink, **kw) for _ in range(n)) if d is not None]
    return (statistics.median(got) if got else None), got


# ---- the effect ---------------------------------------------------------------------------------
def effect_module():
    from oos_agent.effects import audio
    return audio


def check_click(delay):
    audio = effect_module()
    loop = asyncio.new_event_loop()     # the effect lives on this (main) thread, like the agent's
    run = loop.run_until_complete
    sink = pactl("get-default-sink")
    check("there is a default output", sink and sink in sinks(), repr(sink))
    check("no leftover filter before the check", not audio.leftovers() and audio.SINK not in sinks(),
          f"{audio.leftovers()} {sinks()}")

    base, trials = measure(sink)
    check("baseline: the test click arrives with the reference",
          base is not None and abs(base) < 15, f"{base and round(base, 1)} ms {[round(t) for t in trials]}")

    tone = as_user(["paplay", "-n", "oos-check-tone", f"{WORK}/tone.wav"])
    wait_for(lambda: stream_sink("oos-check-tone") is not None, 3)
    time.sleep(2.5)                     # WirePlumber saves the new stream's settings on a timer
    state0 = wireplumber_state()        # ... so the reference is taken after that
    real = sink_index(sink)
    check("a stream already playing goes to the real output", stream_sink("oos-check-tone") == real,
          f"sink {stream_sink('oos-check-tone')} (real {real})")
    early = Recorder(f"{sink}.monitor", pin="node.dont-move")        # like the VM's sound stream

    effect = audio.AudioLag()
    t0 = time.monotonic()
    run(effect.start({"delay_ms": delay}))
    took = (time.monotonic() - t0) * 1000
    pids = audio.leftovers()
    check("start: one filter process, owned by the desktop user",
          len(pids) == 1 and os.stat(f"/proc/{pids[0]}").st_uid == U.pw_uid, f"{pids} in {took:.0f} ms")
    check("start: one filter sink", sinks().count(audio.SINK) == 1, str(sinks()))
    conf = [p for p in effect.files if p.endswith(".conf")]
    check("start: the conf is root's (when root) and readable by all",
          conf and os.stat(conf[0]).st_mode & 0o777 == 0o644
          and (os.getuid() != 0 or os.stat(conf[0]).st_uid == 0), str(conf))
    check("start: the default output is unchanged", pactl("get-default-sink") == sink, pactl("get-default-sink"))
    lagged = sink_index(audio.SINK)
    check("start: the stream already playing now goes through the filter",
          wait_for(lambda: stream_sink("oos-check-tone") == lagged, 3), f"sink {stream_sink('oos-check-tone')}")

    on, trials = measure(sink)
    check(f"on: a click arrives {delay} ms late (+-30 ms)",
          on is not None and abs(on - delay) <= 30, f"{on and round(on, 1)} ms {[round(t) for t in trials]}")
    early_on = dual_trial(sink, rec=early)
    early.stop()
    check("on: a dont-move recorder started before the effect hears it too",
          early_on is not None and abs(early_on - delay) <= 30, f"{early_on and round(early_on, 1)} ms")
    time.sleep(2.5)                                 # WirePlumber saves on a timer
    now = wireplumber_state()
    check("on: WirePlumber's saved state and default metadata unchanged", now == state0, state_diff(state0, now))

    t0 = time.monotonic()
    run(effect.stop())
    took = (time.monotonic() - t0) * 1000
    check("stop: no filter process, no filter sink", not audio.leftovers() and audio.SINK not in sinks(),
          f"{audio.leftovers()} {sinks()} in {took:.0f} ms")
    check("stop: no file left", not glob.glob(os.path.join(tempfile.gettempdir(), audio.MARKER + "*")))
    check("stop: the playing stream is back on the real output and still playing",
          wait_for(lambda: stream_sink("oos-check-tone") == real, 3) and tone.poll() is None,
          f"sink {stream_sink('oos-check-tone')}")
    off, trials = measure(sink)
    check("stop: clicks are on time again", off is not None and abs(off) < 15, f"{off and round(off, 1)} ms")
    time.sleep(2.5)
    now = wireplumber_state()
    check("stop: WirePlumber's saved state and default metadata unchanged", now == state0, state_diff(state0, now))
    tone.terminate()

    ok = True
    for i in range(3):                              # a solo show pauses (stop) and resumes (start)
        run(effect.start({"delay_ms": delay}))
        ok &= len(audio.leftovers()) == 1 and sinks().count(audio.SINK) == 1
        run(effect.stop())
        run(effect.stop())                          # safe twice
        ok &= not audio.leftovers() and audio.SINK not in sinks()
    check("start/stop three times: one filter each time, none after", ok)

    # A user with no sound session: start must fail at once, starting nothing.
    nobody = pwd.getpwnam("nobody")
    fake = tempfile.NamedTemporaryFile(prefix="oos-check-xauth-", delete=False)
    os.chown(fake.name, nobody.pw_uid, nobody.pw_gid)
    saved = os.environ.get("XAUTHORITY")
    os.environ["XAUTHORITY"] = fake.name
    t0 = time.monotonic()
    try:
        run(effect.start({"delay_ms": delay}))
        err = None
    except RuntimeError as exc:
        err = str(exc)
    took = (time.monotonic() - t0) * 1000
    os.environ["XAUTHORITY"] = saved
    os.unlink(fake.name)
    run(effect.stop())
    check("no sound session: start fails at once and starts nothing",
          err and took < 1000 and not audio.leftovers(), f"{err!r} in {took:.0f} ms")

    # The agent is killed mid-effect: the filter must die with it.
    child = subprocess.Popen([sys.executable, "-c", f"""
import asyncio, os, sys
sys.path[:0] = {sys.path[:2]!r}
from oos_agent.effects.audio import AudioLag
async def main():
    await AudioLag().start({{"delay_ms": {delay}}})
    print("on", flush=True)
    await asyncio.sleep(0.5)
    os.kill(os.getpid(), 9)
asyncio.run(main())
"""], stdout=subprocess.PIPE, text=True)
    line = child.stdout.readline().strip()
    child.wait(10)
    check("agent SIGKILLed: the filter dies with it",
          line == "on" and wait_for(lambda: not audio.leftovers() and audio.SINK not in sinks(), 3),
          f"{line!r} exit {child.returncode} {audio.leftovers()} {sinks()}")
    for path in glob.glob(os.path.join(tempfile.gettempdir(), audio.MARKER + "*")):
        os.unlink(path)                             # files a killed agent leaves (the next one removes them)

    # A filter that outlived its agent (started without the kernel's die-with-parent): the next
    # agent removes it when it starts.
    fd, path = tempfile.mkstemp(prefix=audio.MARKER, suffix=".conf")
    with os.fdopen(fd, "w") as fh:
        fh.write(audio.conf_text(500))
    os.chmod(path, 0o644)
    orphan = session.spawn(U, ["pipewire", "-c", path], die_with_agent=False)
    up = wait_for(lambda: audio.SINK in sinks(), 3)
    audio.AudioLag()                                # what the agent's build() does at start
    gone = wait_for(lambda: not audio.leftovers() and audio.SINK not in sinks(), 3)
    check("a leftover filter is removed by the next agent", up and gone and orphan.poll() is not None
          and not os.path.exists(path), f"up {up}, gone {gone}")
    session.kill_group(orphan)
    loop.close()


# ---- Firefox ------------------------------------------------------------------------------------
PAGE = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>avsync</title></head>
<body style="margin:0;background:#000">
<video id="v" src="clip.webm" autoplay playsinline style="width:640px;height:480px"></video>
<script>
const v = document.getElementById('v');
const wall = () => performance.timeOrigin + performance.now();
const out = (s) => window.dump('AVS ' + s + '\\n');
for (const ev of ['playing', 'waiting', 'ended', 'error'])
  v.addEventListener(ev, () => out('EV ' + wall().toFixed(3) + ' ' + ev + ' ct ' + v.currentTime.toFixed(4)));
function raf() { out('RAF ' + wall().toFixed(3) + ' ' + v.currentTime.toFixed(5)); if (!v.ended) requestAnimationFrame(raf); }
requestAnimationFrame(raf);
v.addEventListener('ended', () => setTimeout(() => out('END ' + wall().toFixed(3)), 200));
if (location.search.includes('mse')) {
  const ms = new MediaSource();
  v.src = URL.createObjectURL(ms);
  ms.addEventListener('sourceopen', async () => {
    const sb = ms.addSourceBuffer('video/webm; codecs="vp9,opus"');
    const buf = await (await fetch('clip.webm')).arrayBuffer();
    sb.addEventListener('updateend', () => ms.endOfStream(), { once: true });
    sb.appendBuffer(buf);
  });
}
const p = v.play(); if (p) p.catch((e) => out('PLAYFAIL ' + e));
</script></body></html>
"""
PREFS = """user_pref("media.autoplay.default", 0);
user_pref("media.autoplay.blocking_policy", 0);
user_pref("browser.dom.window.dump.enabled", true);
user_pref("privacy.reduceTimerPrecision", false);
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("browser.aboutwelcome.enabled", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("browser.sessionstore.resume_from_crash", false);
"""
BEEPS = range(2, 24, 2)                     # the clip beeps and flashes at 2, 4, ..., 22 s
PROP = os.path.join(os.path.dirname(session.__file__), "media", "lipsync.webm")   # the same beat


def make_clip(path):
    font = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    beep = "if(gte(t,1.9)*lt(mod(t,2),0.05),0.5*sin(2*PI*1000*t),0)"
    clock = f",drawtext=fontfile={font}:text='%{{pts\\:hms}}':fontcolor=red:fontsize=32:x=10:y=100" \
        if os.path.exists(font) else ""
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                    "-f", "lavfi", "-i", "color=c=black:s=320x240:r=60:d=24",
                    "-f", "lavfi", "-i", f"aevalsrc='{beep}|{beep}':s=48000:c=stereo:d=24",
                    "-vf", "drawbox=c=white:t=fill:enable='gte(t,1.9)*lt(mod(t,2),0.1)'" + clock,
                    "-c:v", "libvpx-vp9", "-deadline", "realtime", "-cpu-used", "8", "-b:v", "400k", "-g", "60",
                    "-c:a", "libopus", "-b:a", "96k", path], check=True)


def firefox_case(url, sink, switch=None):
    """Play the clip once; return [(T, beep heard at the monitor - picture at T, in ms)] per beep.
    switch: {"on": s, "off": s, "start": f, "stop": f} calls start() once the video reaches "on" s
    and stop() at "off" s, from this (the main) thread, as the agent would, and records the video
    times it really happened at in switch["at"]."""
    prof = tempfile.mkdtemp(prefix="oos-check-ff-", dir=WORK)
    with open(f"{prof}/user.js", "w") as fh:
        fh.write(PREFS)
    subprocess.run(["chown", "-R", f"{U.pw_uid}:{U.pw_gid}", prof])
    rec = Recorder(f"{sink}.monitor", pin="node.dont-move", channels=1, latency_ms=5)
    time.sleep(0.5)
    env = dict(session.session_env(U), MOZ_HEADLESS="1")
    ff = subprocess.Popen(["firefox-esr", "--headless", "--no-remote", "--profile", prof, url], env=env,
                          cwd=U.pw_dir, preexec_fn=lambda: session.demote(U), start_new_session=True,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    lines = []

    def read():
        for line in ff.stdout:
            if line.startswith("AVS "):
                lines.append(line.split())
    th = threading.Thread(target=read, daemon=True)
    th.start()
    end = time.monotonic() + 45
    state = 0
    while time.monotonic() < end and not any(l[1] == "END" for l in lines):
        if switch and state < 2:
            ct = next((float(l[3]) for l in reversed(lines[-50:]) if l[1] == "RAF"), 0.0)
            if state == 0 and ct >= switch["on"]:
                switch["start"]()
                switch["at"], state = [ct], 1
            elif state == 1 and ct >= switch["off"]:
                switch["stop"]()
                switch["at"].append(ct)
                state = 2
        time.sleep(0.05 if switch else 0.2)
    session.kill_group(ff)
    s = rec.stop()
    shutil.rmtree(prof, ignore_errors=True)
    raf = [(float(l[2]) / 1000, float(l[3])) for l in lines if l[1] == "RAF" and float(l[3]) > 0]
    onsets = []
    for i, v in enumerate(s):
        if abs(v) > 2000 and (not onsets or i - onsets[-1] > R // 2):
            onsets.append(i)
    heard = [rec.wall(i) for i in onsets]
    offsets = []
    for T in BEEPS:
        seen = None
        for (w0, c0), (w1, c1) in zip(raf, raf[1:]):
            if c0 < T <= c1 and c1 > c0 and w1 - w0 < 0.2:
                seen = w0 + (T - c0) * (w1 - w0) / (c1 - c0)
                break
        cand = [h for h in heard if seen is not None and -0.5 < h - seen < 1.8]
        if cand:
            offsets.append((T, (cand[0] - seen) * 1000))
    return offsets


def median(pairs):
    return statistics.median(o for _, o in pairs) if pairs else None


def rnd(v):
    return None if v is None else round(v)


def check_av(delay, clip):
    audio = effect_module()
    if not shutil.which("firefox-esr"):
        print("SKIP  av: firefox-esr is not installed")
        return
    www = tempfile.mkdtemp(prefix="oos-check-www-", dir=WORK)
    os.chmod(www, 0o755)
    if clip == "make":
        if not shutil.which("ffmpeg"):
            print("SKIP  av: no ffmpeg to make the clip")
            return
        make_clip(f"{www}/clip.webm")
    else:
        clip = clip or PROP
        print(f"av: playing {clip}", flush=True)
        shutil.copy(clip, f"{www}/clip.webm")
    with open(f"{www}/page.html", "w") as fh:
        fh.write(PAGE)
    for f in os.listdir(www):
        os.chmod(f"{www}/{f}", 0o644)

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=www, **kw)

        def log_message(self, *a):
            pass
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}/page.html"
    sink = pactl("get-default-sink")
    loop = asyncio.new_event_loop()
    effect = audio.AudioLag()
    try:
        for label, url in (("plain <video>", base), ("MediaSource", base + "?mse=1")):
            beeps = firefox_case(url, sink)
            loop.run_until_complete(effect.start({"delay_ms": delay}))
            beeps_on = firefox_case(url, sink)
            loop.run_until_complete(effect.stop())
            off, on = median(beeps), median(beeps_on)
            lead = None if off is None or on is None else on - off
            check(f"Firefox, {label}: picture leads the sound by {delay} ms (+-50)",
                  lead is not None and abs(lead - delay) <= 50 and len(beeps_on) >= 8,
                  f"off {rnd(off)} ms ({len(beeps)} beeps), on {rnd(on)} ms "
                  f"({len(beeps_on)} beeps): lead {rnd(lead)} ms")

        # The demo's order: the troll fires while the video is already playing and is cleared
        # while it still plays. Beeps next to a switch are left out: one just before "off" would
        # still be inside the delay line when it is dropped.
        d = delay / 1000
        for label, url in (("plain <video>", base), ("MediaSource", base + "?mse=1")):
            sw = {"on": 7.0, "off": 17.0, "at": [],
                  "start": lambda: loop.run_until_complete(effect.start({"delay_ms": delay})),
                  "stop": lambda: loop.run_until_complete(effect.stop())}
            got = firefox_case(url, sink, sw)
            on_at, off_at = (sw["at"] + [99.0, 99.0])[:2]
            before = [(T, o) for T, o in got if T < on_at - 0.5]
            during = [(T, o) for T, o in got if T > on_at + 0.5 and T + d + 0.3 < off_at]
            after = [(T, o) for T, o in got if T > off_at + 0.5]
            b, m, a = median(before), median(during), median(after)
            ok = (len(sw["at"]) == 2 and len(before) >= 2 and len(during) >= 3 and len(after) >= 2
                  and abs(m - b - delay) <= 50 and abs(a - b) <= 50)
            check(f"Firefox, {label}, fired mid-video: on time, {delay} ms late, on time again",
                  ok, f"switched at {[round(t, 1) for t in sw['at']]} s; before {rnd(b)} ms "
                  f"({len(before)}), during {rnd(m)} ms ({len(during)}), after {rnd(a)} ms ({len(after)}); "
                  f"{len(got)}/{len(BEEPS)} beeps")
    finally:
        loop.run_until_complete(effect.stop())
        loop.close()
        httpd.shutdown()
        shutil.rmtree(www, ignore_errors=True)


# ---- a session for a container --------------------------------------------------------------------
SPEAKERS = """context.objects = [
  { factory = adapter
    args = { factory.name = support.null-audio-sink node.name = speakers node.description = "Speakers"
             media.class = Audio/Sink object.linger = true audio.position = [ FL FR ]
             priority.session = 2000 priority.driver = 2000 monitor.channel-volumes = true } }
]
"""


def start_session():
    """A headless PipeWire session for the user at /run/user/<uid>, with a null sink as output."""
    runtime = f"/run/user/{U.pw_uid}"
    if os.path.exists(f"{runtime}/pulse/native"):
        return None
    os.makedirs(runtime, exist_ok=True)
    os.chown(runtime, U.pw_uid, U.pw_gid)
    os.chmod(runtime, 0o700)
    os.makedirs("/etc/pipewire/pipewire.conf.d", exist_ok=True)
    with open("/etc/pipewire/pipewire.conf.d/10-oos-check-speakers.conf", "w") as fh:
        fh.write(SPEAKERS)
    script = (f"pipewire & for i in $(seq 50); do [ -S {runtime}/pipewire-0 ] && break; sleep 0.1; done; "
              "wireplumber & pipewire-pulse & wait")
    proc = subprocess.Popen(["dbus-run-session", "--", "bash", "-c", script],
                            env={"HOME": U.pw_dir, "USER": U.pw_name, "PATH": "/usr/bin:/bin",
                                 "XDG_RUNTIME_DIR": runtime},
                            cwd=U.pw_dir, preexec_fn=lambda: session.demote(U), start_new_session=True,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    wait_for(lambda: os.path.exists(f"{runtime}/pulse/native"), 5)
    wait_for(lambda: "speakers" in sinks(), 5)
    print("started a PipeWire session for", U.pw_name, "-", pactl("info").splitlines()[:1])
    return proc


def main():
    global U, WORK
    ap = argparse.ArgumentParser()
    ap.add_argument("what", nargs="?", default="click", choices=["click", "av", "all"])
    ap.add_argument("--delay", type=int, default=800)
    ap.add_argument("--user", default="demo")
    ap.add_argument("--start-session", action="store_true")
    ap.add_argument("--clip", default="", help="a clip with sounds at 2, 4, ... 22 s (default: the prop)")
    ap.add_argument("--make-clip", action="store_true", help="make the flash-and-beep clip with ffmpeg")
    args = ap.parse_args()
    if os.getuid() != 0:
        sys.exit("run as root, as the VM's agent runs")
    U = pwd.getpwnam(args.user)
    made_xauth = False
    if not os.environ.get("XAUTHORITY"):            # the agent finds the desktop user this way
        os.environ["XAUTHORITY"] = os.path.join(U.pw_dir, ".Xauthority")
        if not os.path.exists(os.environ["XAUTHORITY"]):
            open(os.environ["XAUTHORITY"], "a").close()
            os.chown(os.environ["XAUTHORITY"], U.pw_uid, U.pw_gid)
            made_xauth = True
    os.environ.pop("XDG_RUNTIME_DIR", None)         # as in the VM's agent.env
    sess = start_session() if args.start_session else None
    if not os.path.exists(f"/run/user/{U.pw_uid}/pulse/native"):
        print(f"SKIP  no PipeWire session for {U.pw_name} (try --start-session in a container)")
        sys.exit(0)
    WORK = tempfile.mkdtemp(prefix="oos-check-")
    os.chmod(WORK, 0o755)
    try:
        make_sounds()
        if args.what in ("click", "all"):
            check_click(args.delay)
        if args.what in ("av", "all"):
            check_av(args.delay, "make" if args.make_clip else args.clip)
    finally:
        shutil.rmtree(WORK, ignore_errors=True)
        if made_xauth:
            os.unlink(os.environ["XAUTHORITY"])
        if sess is not None:
            os.killpg(sess.pid, signal.SIGTERM)
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)


if __name__ == "__main__":
    main()
