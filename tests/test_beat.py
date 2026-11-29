#!/usr/bin/env python3
"""Checks on the resync beat view (agent/oos_agent/beatview.py) that need no desktop: what it shows
when, the tick file, which sink it ticks on, and that the challenge never depends on it.

    PYTHONPATH=agent python3 tests/test_beat.py
"""
import asyncio
import json
import os
import stat
import subprocess
import sys
import time
import wave

os.environ.pop("DISPLAY", None)              # no X here: the view must fail quietly, the challenge must not
from oos_agent import beatview, challenge    # noqa: E402
from oos_agent.challenge import XK_SPACE, Challenge, ChallengeRunner    # noqa: E402

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<62} {detail}", flush=True)


def cancel_hook():
    ch = Challenge("c1", "x", now=100.0)
    calls = []
    ch.on_cancel(lambda: calls.append(1))
    ch.cancel()
    ch.cancel()
    check("cancel tells whoever draws it, once", calls == [1] and ch.done)
    ch = Challenge("c2", "x", now=100.0)
    calls = []
    ch.on_cancel(lambda: calls.append(1))
    ch.finish()
    ch.cancel()
    check("  ... even after the result (its banner may be up)", calls == [1])
    ch = Challenge("c3", "x", now=100.0)
    ch.on_cancel(lambda: 1 / 0)
    ch.cancel()
    check("  ... and a failing listener cannot break it", ch.done)


def timeline():
    ch = Challenge("c1", "Mirrored mouse", bpm=100, beats=8, tolerance_ms=120)
    view = beatview.BeatView(ch)
    b, iv = ch.beat_times, ch.interval
    check("a 3-2-1 count-in, one interval apart, ending one before beat 1",
          [round(b[0] - t, 3) for t, _ in view.counts] == [1.8, 1.2, 0.6] and [n for _, n in view.counts] == ["3", "2", "1"])
    check("beat 1 lands right after \"1\"", view.centre_key(b[0] - 0.01) == "1" and view.centre_key(b[0] + 0.01) == "")
    peaks = [view.ring_key(t + beatview.EARLY_S) for t in b]
    check("the ring is at its pulse peak on every beat", all(k in (("a", 0), ("c", 0)) for k in peaks)
          and peaks[-1] == ("c", 0), str(peaks))
    check("  ... and on every count", all(view.ring_key(t + beatview.EARLY_S) == ("a", 0) for t, _ in view.counts[1:]))
    check("  ... with the arc nearly closed just before", view.ring_key(b[3] - 0.005) == ("a", beatview.STEPS - 1))
    check("  ... and settled between beats", beatview.settle(0.5) == 0 and view.ring_key(b[3] + 0.5 * iv)[1] == beatview.STEPS // 2)
    first = view.counts[0][0]
    check("the first count's arc closes on it with no pulse before", view.ring_key(first - iv + 0.05) == ("b", 1)
          and view.ring_key(first - 0.1) == ("a", 16) and view.ring_key(first - iv - 0.01) == "rest")
    check("after the last beat it settles, then rests", view.ring_key(b[-1] + 0.01) == ("c", 0)
          and view.ring_key(b[-1] + 0.5 * iv) == "rest")
    check("the dots: the first is next, the others wait", view.dot_keys(b[0] - 1) == ["next"] + ["wait"] * 7)
    ch.tap(b[0] + 0.03)
    view._tap(0, 30, True)
    check("a hit fills its dot, and a tick shows in the ring", view.dot_keys(b[0] + 0.05)[0] == "hit"
          and view.centre_key(time.monotonic()) == "hit")
    view.feedback = (b[0] + 0.03, True)
    check("  ... for a moment only", view.centre_key(b[0] + 0.05) == "hit"
          and view.centre_key(b[0] + 0.03 + beatview.FEEDBACK_S + 0.01) == "")
    keys = view.dot_keys(b[1] + 0.121)
    check("a beat nobody tapped turns into a cross once its window closes", keys[:3] == ["hit", "miss", "next"], str(keys[:3]))
    check("  ... not before", view.dot_keys(b[1] + 0.119)[1] == "next")
    view._tap(-1, 400, False)
    check("a stray press shows a cross in the ring", view.centre_key(time.monotonic()) == "miss")

    slow = beatview.BeatView(Challenge("c2", "x", bpm=40, beats=4))
    check("at 40 bpm only the counts that fit the lead-in are shown", [n for _, n in slow.counts] == ["1"])
    fast = beatview.BeatView(Challenge("c3", "x", bpm=200, beats=16))
    check("at 200 bpm, 16 beats: all three counts", len(fast.counts) == 3)
    for sw, sh, n in ((1280, 720, 8), (1920, 1080, 16), (1024, 768, 2)):
        L = beatview.Layout(sw, sh, n)
        inside = 0 <= L.x and L.x + L.w <= sw and 0 <= L.y and L.y + L.h <= sh
        dots = L.dots_x[0] >= 0 and L.dots_x[-1] + L.dot <= L.w
        check(f"the layout fits a {sw}x{sh} screen with {n} beats", inside and dots and L.ring_x >= 0,
              f"card {L.w}x{L.h} at {L.x},{L.y}")


def tick_file():
    offsets = [0.0, 0.6, 1.2, 1.8, 2.4]
    path = beatview.write_ticks(offsets, [False, False, True, True, True])
    try:
        mode = stat.S_IMODE(os.stat(path).st_mode)
        with wave.open(path) as w:
            rate, n = w.getframerate(), w.getnframes()
            data = memoryview(w.readframes(n)).cast("h")
        onsets, last = [], -10 ** 9
        for i, v in enumerate(data):
            if abs(v) > 300:
                if i - last > rate * 0.1:
                    onsets.append(i)
                last = i
        want = [round(o * rate) for o in offsets]
        ticks = [beatview.TICK_COUNT] * 2 + [beatview.TICK_BEAT] * 3
        exact = all(list(data[w:w + len(t)]) == list(t) for w, t in zip(want, ticks))
        check("the tick file has every tick exactly on its sample", len(onsets) == len(want) and exact,
              f"onsets {onsets}, wanted {want}")
        check("  ... and the desktop user can read it", mode & 0o004 and os.path.basename(path).startswith(beatview.WAV_PREFIX))
    finally:
        os.unlink(path)


def sink_choice():
    sinks = [{"name": "speakers", "properties": {"factory.name": "support.null-audio-sink"}},
             {"name": "alsa_output.pci-0000_00_1b.0.analog-stereo", "properties": {"device.api": "alsa"}},
             {"name": "oos_audio_lag", "properties": {"media.class": "Audio/Sink", "filter.smart": "true"}},
             {"name": "troll_lag", "properties": {"media.class": "Audio/Sink"}}]
    real = beatview.run_as

    def fake(default, listed=sinks, fail=False):
        def run_as(user, argv, timeout=5.0):
            if fail:
                raise subprocess.TimeoutExpired(argv, timeout)
            out = default if argv[1] == "get-default-sink" else json.dumps(listed)
            return subprocess.CompletedProcess(argv, 0, out + "\n", "")
        return run_as
    try:
        for default, want, why in (("speakers", "speakers", "the default, when it is a real output"),
                                   ("oos_audio_lag", "speakers", "past a smart-filter troll"),
                                   ("troll_lag", "speakers", "past a loopback troll made the default")):
            beatview.run_as = fake(default)
            got = beatview.real_sink(None)
            check(f"the tick's sink: {why}", got == want, got)
        beatview.run_as = fake("oos_audio_lag", sinks[2:])
        check("  ... never one of ours, even with nothing else", beatview.real_sink(None) == "")
        beatview.run_as = fake("", fail=True)
        check("  ... and no pactl means the server chooses", beatview.real_sink(None) == "")
    finally:
        beatview.run_as = real


async def player():
    """The tick player, with paplay itself replaced: when it starts, with what, and what it leaves."""
    import pwd
    saved = (beatview.shutil.which, beatview.desktop_user, beatview.sound_server, beatview.real_sink,
             beatview.spawn, beatview.write_ticks)
    spawned = []

    class Proc:
        def poll(self):
            return 0
    try:
        beatview.shutil.which = lambda name: "/usr/bin/paplay"
        beatview.desktop_user = lambda: pwd.getpwuid(os.getuid())
        beatview.sound_server = lambda user: True
        beatview.real_sink = lambda user: "speakers"
        beatview.spawn = lambda user, argv, **kw: (spawned.append((time.monotonic(), argv)), Proc())[1]
        now = time.monotonic()
        ticks = [(now + 0.3 + 0.6 * i, i >= 1) for i in range(3)]
        t = beatview.Ticker()
        await t.play(ticks)
        at, argv = spawned[0] if spawned else (0, [])
        early = ticks[0][0] - at
        late = beatview.LAUNCH_S + beatview.AUDIO_LEAD_S - early      # it can only be late (a busy machine)
        check("the player starts just ahead of the first tick", -0.003 < late < 0.03,
              f"{early * 1000:.1f} ms ahead")
        check("  ... pinned to the real sink", "--device=speakers" in argv and "--property=node.dont-reconnect=true" in argv
              and "--property=node.dont-move=true" in argv, " ".join(argv[1:6]))
        path = argv[-1] if argv else ""
        t.proc = None                             # nothing real to kill: only the file is checked
        t.stop()
        await asyncio.sleep(0.2)
        check("  ... and its file is gone after stop()", path and not os.path.exists(path))

        written = []

        def cancelled_meanwhile(offsets, beat):
            written.append(saved[5](offsets, beat))
            t2.stopped = True                     # STOP ALL lands while the file is being written
            return written[-1]
        beatview.write_ticks = cancelled_meanwhile
        spawned.clear()
        t2 = beatview.Ticker()
        now = time.monotonic()
        await t2.play([(now + 0.3, False), (now + 0.9, True)])
        await asyncio.sleep(0.1)
        check("a cancel while the tick file is written: no player, no file",
              not spawned and written and not os.path.exists(written[0]))
    finally:
        (beatview.shutil.which, beatview.desktop_user, beatview.sound_server, beatview.real_sink,
         beatview.spawn, beatview.write_ticks) = saved


async def without_x():
    """The agent's own wiring, with the view subscribed and no X server at all."""
    check("the view is subscribed to new challenges", beatview._on_start in challenge.ON_START)
    results_seen = []
    runner = ChallengeRunner(on_request=lambda: None, on_result=results_seen.append)
    t0 = time.perf_counter()
    ack = runner.start("c1", "Mirrored mouse", bpm=200, beats=4, tolerance_ms=120, need=3)
    took = (time.perf_counter() - t0) * 1000
    check("starting a challenge is not held up by the view", ack["ok"] and took < 20, f"{took:.1f} ms")
    ch = runner.current
    for b in ch.beat_times:
        await asyncio.sleep(max(0.0, b - time.monotonic()))
        runner.key(XK_SPACE, True)
    await asyncio.sleep(ch.ends_at - time.monotonic() + 0.2)
    res = results_seen[0] if results_seen else {}
    check("with no X, the challenge still times and scores every tap", res.get("passed") and res.get("hits") == 4, str(res))
    check("  ... and the failed view left nothing behind", beatview._current is None)
    runner.start("c2", "x")
    view = beatview._current
    runner.cancel()
    check("cancel closes the view at once", view is not None and view.closed and beatview._current is None)


if __name__ == "__main__":
    cancel_hook()
    timeline()
    tick_file()
    sink_choice()
    asyncio.run(player())
    asyncio.run(without_x())
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
