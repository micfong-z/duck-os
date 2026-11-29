#!/usr/bin/env python3
"""Unit checks for audio.lag (agent/oos_agent/effects/audio.py). They need no sound: run by
tools/mvp test in the desktop container, or PYTHONPATH=agent python3 tests/test_audio_lag.py
anywhere with python3-xlib.

What they cover: the manifest; the conf the filter runs with; that where there is no sound the
effect is refused at once through the runtime (plugin_error) and nothing is left behind; that no
sound command runs before the sound sockets exist; that a filter which exits or never shows up is
reported with a reason and cleaned up; start/stop/start; and that the leftover sweep kills only
processes carrying our marker. The sound itself is checked by tests/audio_lag_check.py (by hand,
where there is PipeWire) and tests/e2e_audio_lag.py.
"""
import asyncio
import glob
import os
import re
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "agent"))
sys.path.insert(0, "/opt/oos/agent")
from oos_agent.core import Runtime  # noqa: E402
from oos_agent.effects import audio  # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<62} {detail}", flush=True)


def our_files():
    return glob.glob(os.path.join(tempfile.gettempdir(), audio.MARKER + "*"))


def alive(proc):
    return proc.poll() is None


def manifest():
    m = audio.AudioLag().manifest()
    check("manifest: id, category, group, tier",
          (m["id"], m["category"], m["exclusive_group"], m["tier"]) == ("audio.lag", "audio", "audio-graph", 2), str(m))
    check("manifest: delay_ms 300..1500, default 800",
          m["params"] == {"delay_ms": {"min": 300, "max": 1500, "default": 800, "unit": "ms"}}, str(m["params"]))
    check("manifest: durations within the global limit",
          0 < m["default_duration_ms"] <= m["max_duration_ms"] <= 60_000, str(m))
    check("delay_ms is clamped", audio.AudioLag.params["delay_ms"].clamp(99999) == 1500
          and audio.AudioLag.params["delay_ms"].clamp(-5) == 300 and audio.AudioLag.params["delay_ms"].clamp("x") == 800)


def conf():
    text = audio.conf_text(800)
    check("conf: both channels delayed by the set delay",
          text.count('"Delay (s)" = 0.800') == 2 and text.count('"max-delay" = 2.0') == 2)
    check("conf: a smart filter that changes nothing it should not",
          "filter.smart      = true" in text and 'node.name   = "oos_audio_lag"' in text
          and text.count("state.restore-props  = false") == 2 and "target.object" not in text
          and "@" not in text)
    check("conf: the longest delay stays inside the delay line", '"Delay (s)" = 1.500' in audio.conf_text(1500))


def pattern():
    ours = "pipewire -c /tmp/oos-audio-lag-k3j2.conf"
    others = ["pipewire", "pipewire -c /usr/share/pipewire/filter-chain.conf", "pipewire-pulse",
              f"pgrep -f {audio.LEFTOVER}", f"pkill -TERM -f {audio.LEFTOVER}"]
    check("leftover pattern: matches our filter, nothing else (not even itself)",
          re.search(audio.LEFTOVER, ours) and not any(re.search(audio.LEFTOVER, o) for o in others))


async def refused_without_sound():
    """Where there is no PipeWire the runtime gets plugin_error at once and nothing remains."""
    xauth = tempfile.NamedTemporaryFile(prefix="oos-test-xauth-", delete=False)
    if os.getuid() == 0:
        os.chown(xauth.name, 1000, 1000)        # the desktop user, as the VM's XAUTHORITY is
    saved = os.environ.get("XAUTHORITY")
    os.environ["XAUTHORITY"] = xauth.name
    real_which, real_env, real_run = audio.shutil.which, audio.session_env, audio.run_as
    calls = []
    audio.run_as = lambda user, argv, timeout=5.0: calls.append(argv) or real_run(user, argv, timeout)
    try:
        for label, which, runtime in (
                ("PipeWire not installed", lambda name: None, None),
                ("PipeWire not running", real_which, "empty"),
                ("pipewire-pulse not running", real_which, "pipewire-only")):
            audio.shutil.which = (lambda name: "/usr/bin/" + name) if which is real_which else which
            rdir = tempfile.mkdtemp(prefix="oos-test-run-")
            if runtime == "pipewire-only":
                open(os.path.join(rdir, "pipewire-0"), "w").close()
            audio.session_env = lambda user, rdir=rdir: dict(real_env(user), XDG_RUNTIME_DIR=rdir)
            rt = Runtime([audio.AudioLag()])
            t0 = time.monotonic()
            ack = await rt.enable("audio.lag", {"delay_ms": 800}, 10_000)
            took = time.monotonic() - t0
            check(f"{label}: refused at once (plugin_error), nothing left",
                  ack.get("code") == "plugin_error" and took < 1.0 and not rt.state()["active"]
                  and not our_files() and not audio.leftovers(), f"{ack.get('msg')!r} in {took * 1000:.0f} ms")
            for f in os.listdir(rdir):
                os.unlink(os.path.join(rdir, f))
            os.rmdir(rdir)
        check("no sound command runs before the sound sockets exist", not calls, str(calls))
    finally:
        audio.shutil.which, audio.session_env, audio.run_as = real_which, real_env, real_run
        if saved is None:
            os.environ.pop("XAUTHORITY", None)
        else:
            os.environ["XAUTHORITY"] = saved
        os.unlink(xauth.name)


class Faked(audio.AudioLag):
    """The effect with the sound server faked: `child` stands in for the filter process."""
    START_TIMEOUT_S = 0.5

    def __init__(self, child, shows_sink=True):
        super().__init__()
        self.child, self.shows_sink, self.started = child, shows_sink, []

    def _check_session(self):
        pass

    def _sinks(self):
        return ["speakers"] + ([audio.SINK] if self.shows_sink and self.proc and self.proc.poll() is None else [])


async def faked_filter():
    real_spawn, real_user = audio.spawn, audio.desktop_user
    audio.desktop_user = lambda: real_user() or __import__("pwd").getpwuid(os.getuid())
    spawned = []

    def fake_spawn(user, argv, **kw):
        proc = subprocess.Popen(Faked.current.child, start_new_session=True, stdout=subprocess.DEVNULL,
                                stderr=kw.get("stderr", subprocess.DEVNULL))
        spawned.append((argv, proc))
        return proc
    audio.spawn = fake_spawn
    try:
        Faked.current = e = Faked(["sh", "-c", "echo '[E] cannot load the filter graph' >&2; exit 1"], shows_sink=False)
        try:
            await e.start({"delay_ms": 800})
            err = None
        except RuntimeError as exc:
            err = str(exc)
        check("a filter that exits: an error with its reason, files gone",
              err and "exited" in err and "cannot load the filter graph" in err and not our_files(), repr(err))

        Faked.current = e = Faked(["sleep", "30"], shows_sink=False)
        try:
            await e.start({"delay_ms": 800})
            err = None
        except RuntimeError as exc:
            err = str(exc)
        proc = spawned[-1][1]
        check("a filter whose sink never shows: an error, process killed, files gone",
              err and "did not appear" in err and not alive(proc) and not our_files(), repr(err))

        Faked.current = e = Faked(["sleep", "30"])
        ok = True
        for _ in range(3):
            await e.start({"delay_ms": 1200})
            argv, proc = spawned[-1]
            conf = argv[-1]
            with open(conf) as fh:
                ok &= '"Delay (s)" = 1.200' in fh.read() and os.stat(conf).st_mode & 0o777 == 0o644
            ok &= argv[:2] == ["pipewire", "-c"] and audio.MARKER in conf and alive(proc)
            await e.stop()
            await e.stop()
            ok &= not alive(proc) and not our_files()
        check("start/stop three times: the filter runs, then is gone with its files", ok)
    finally:
        audio.spawn, audio.desktop_user = real_spawn, real_user


def sweep():
    """The leftover sweep kills processes that carry our marker, and only those."""
    def fake(name):
        return subprocess.Popen(["bash", "-c", f'exec -a "{name}" sleep 30'], start_new_session=True)
    ours = fake("pipewire -c /tmp/oos-audio-lag-unit.conf")
    decoys = [fake("pipewire -c /usr/share/pipewire/filter-chain.conf"), fake("pipewire")]
    stale = tempfile.NamedTemporaryFile(prefix=audio.MARKER, suffix=".conf", delete=False).name
    time.sleep(0.3)                                 # past the exec: the wrapper shell matches too
    found = audio.leftovers()
    audio.recover()
    ours.wait(3)
    check("sweep: finds and kills a leftover filter, removes stale files",
          found == [str(ours.pid)] and not alive(ours) and not os.path.exists(stale), f"found {found}")
    check("sweep: leaves other pipewire processes alone", all(alive(d) for d in decoys))
    for d in decoys:
        d.kill()
        d.wait()
    t0 = time.monotonic()
    audio.recover()
    check("sweep with nothing to do is quick", time.monotonic() - t0 < 0.5)


async def main():
    manifest()
    conf()
    pattern()
    await refused_without_sound()
    await faked_filter()
    sweep()


if __name__ == "__main__":
    asyncio.run(main())
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
