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


def count_in():
    """The count-in invites tapping along. Those presses must cost nothing, or a volunteer who taps
    on every pulse and tick fails a perfect run."""
    ch = Challenge("c1", "x", bpm=100, beats=8, tolerance_ms=120, need=6, now=100.0)
    b, iv = ch.beat_times, ch.interval
    seen = []
    ch.on_tap(lambda *a: seen.append(a))
    for n in (3, 2, 1):
        ch.tap(b[0] - n * iv)
    for t in b:
        ch.tap(t)
    res = ch.result()
    check("tapping along with the count-in, then 8 on the beat, passes 8/8",
          res["passed"] and res["score"] == 8 and res["misses"] == 0,
          str({k: res[k] for k in ("hits", "misses", "score")}))
    check("  ... and those presses show nothing (no cross over the digit)", len(seen) == 8)
    ch = Challenge("c2", "x", bpm=100, beats=8, tolerance_ms=120, need=6, now=100.0)
    for n in (2, 1):
        ch.tap(b[0] - n * iv)
    for t in b[:7]:
        ch.tap(t)
    check("  ... and two count-in taps with 7 of 8 still pass", ch.result()["passed"], str(ch.result()["score"]))
    ch = Challenge("c3", "x", bpm=100, beats=8, tolerance_ms=120, need=6, now=100.0)
    ch.tap(b[0] - 0.119)
    check("a press inside beat 1's window still counts", ch.offsets[0] is not None)
    ch = Challenge("c4", "x", bpm=100, beats=8, tolerance_ms=120, need=6, now=100.0)
    t = ch.beat_times[0] - 2.0
    while t < ch.beat_times[-1] + 0.3:
        ch.tap(t)
        t += 0.05
    res = ch.result()
    check("mashing through the count-in and the beats still fails", not res["passed"], f"score {res['score']}")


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
    check("  ... but not on a count (the arc closes, the ring does not pulse)",
          all(view.ring_key(t + beatview.EARLY_S) == ("b", 0) for t, _ in view.counts)
          and all(view.ring_key(t + 0.05) in (("b", 1), ("b", 2)) for t, _ in view.counts))
    check("  ... with the arc nearly closed just before", view.ring_key(b[3] - 0.005) == ("a", beatview.STEPS - 1))
    # A quarter-step past the midpoint, not on it: exactly halfway is a step boundary, and float
    # rounding of beat times taken from the real monotonic clock lands either side of it.
    check("  ... and settled between beats", beatview.settle(0.5) == 0
          and view.ring_key(b[3] + 0.5 * iv + 0.25 * iv / beatview.STEPS)[1] == beatview.STEPS // 2)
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
        beatview.run_as = fake("oos_audio_lag")
        null = beatview.pick_sink(None)
        beatview.run_as = fake("alsa_output.pci-0000_00_1b.0.analog-stereo")
        card = beatview.pick_sink(None)
        check("a null sink is known as one (only a stream after it is heard), a sound card is not",
              null == ("speakers", True) and card == ("alsa_output.pci-0000_00_1b.0.analog-stereo", False),
              f"{null} {card}")
    finally:
        beatview.run_as = real
    saved = beatview.AUDIO_LEAD_S
    try:
        beatview.AUDIO_LEAD_S = None
        auto = (beatview.lead_for(True), beatview.lead_for(False))
        beatview.AUDIO_LEAD_S = 0.0
        forced = (beatview.lead_for(True), beatview.lead_for(False))
        check("the tick is played 100 ms early on a null sink (the Docker VM's stream), on time on a card",
              auto == (0.1, 0.0), str(auto))
        check("  ... unless OOS_BEAT_AUDIO_LEAD_MS says otherwise", forced == (0.0, 0.0), str(forced))
    finally:
        beatview.AUDIO_LEAD_S = saved
    env = dict(os.environ)
    try:
        for raw, want in (("", None), ("0", 0.0), ("120", 0.12), ("9999", 0.3), ("-5", 0.0), ("x", None)):
            os.environ["OOS_BEAT_AUDIO_LEAD_MS"] = raw
            got = beatview._lead_from_env()
            if got != want:
                break
        check("  ... read as whole ms, 0-300 (unset or junk: by the sink)", got == want, f"{raw!r}: {got}")
    finally:
        os.environ.clear()
        os.environ.update(env)


async def player():
    """The tick player, with paplay itself replaced: when it starts, with what, and what it leaves."""
    import pwd
    saved = (beatview.shutil.which, beatview.desktop_user, beatview.sound_server, beatview.pick_sink,
             beatview.spawn, beatview.write_ticks)
    spawned = []

    class Proc:
        def poll(self):
            return 0
    try:
        beatview.shutil.which = lambda name: "/usr/bin/paplay"
        beatview.desktop_user = lambda: pwd.getpwuid(os.getuid())
        beatview.sound_server = lambda user: True
        beatview.spawn = lambda user, argv, **kw: (spawned.append((time.monotonic(), argv)), Proc())[1]
        for null in (False, True):
            beatview.pick_sink = lambda user: ("speakers", null)
            spawned.clear()
            now = time.monotonic()
            ticks = [(now + 0.3 + 0.6 * i, i >= 1) for i in range(3)]
            t = beatview.Ticker()
            await t.play(ticks)
            at, argv = spawned[0] if spawned else (0, [])
            early = ticks[0][0] - at
            want = beatview.LAUNCH_S + beatview.lead_for(null)
            late = want - early                   # it can only be late (a busy machine)
            check(f"the player starts just ahead of the first tick ({'null sink' if null else 'sound card'})",
                  -0.003 < late < 0.1, f"{early * 1000:.1f} ms ahead, {want * 1000:.0f} wanted")
            path = argv[-1] if argv else ""
            t.proc = None                         # nothing real to kill: only the file is checked
            t.stop()
            await asyncio.sleep(0.2)
            check("  ... and its file is gone after stop()", path and not os.path.exists(path))
        check("  ... pinned to the real sink", "--device=speakers" in argv and "--property=node.dont-reconnect=true" in argv
              and "--property=node.dont-move=true" in argv, " ".join(argv[1:6]))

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
        (beatview.shutil.which, beatview.desktop_user, beatview.sound_server, beatview.pick_sink,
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
    await failed_view_tick(runner)


async def failed_view_tick(runner):
    """With no X the view fails, but where there is sound the tick plays on. STOP ALL and the panic
    chord must still silence it. A real child process stands in for paplay."""
    import pwd
    saved = (beatview.shutil.which, beatview.desktop_user, beatview.sound_server, beatview.pick_sink, beatview.spawn)
    players = []

    def spawn(user, argv, **kw):
        players.append(subprocess.Popen(["sleep", "30"], start_new_session=True))
        return players[-1]
    try:
        beatview.shutil.which = lambda name: "/usr/bin/paplay"
        beatview.desktop_user = lambda: pwd.getpwuid(os.getuid())
        beatview.sound_server = lambda user: True
        beatview.pick_sink = lambda user: ("speakers", False)
        beatview.spawn = spawn
        runner.start("c3", "x", bpm=200, beats=4, tolerance_ms=120, need=3)
        view = beatview._current
        t0 = time.monotonic()
        while not players and time.monotonic() - t0 < 3:
            await asyncio.sleep(0.02)
        await asyncio.sleep(0.2)                  # the view has failed by now (no X) and the tick plays
        alive = bool(players) and players[0].poll() is None
        runner.cancel()                           # what STOP ALL, the panic chord and the dead-man do
        t0 = time.monotonic()
        while players and players[0].poll() is None and time.monotonic() - t0 < 2:
            await asyncio.sleep(0.02)
        gone = bool(players) and players[0].poll() is not None
        check("with the view failed, the tick still plays", alive and view is not None)
        check("  ... and STOP ALL still silences it", gone, f"after {round((time.monotonic() - t0) * 1000)} ms")
    finally:
        (beatview.shutil.which, beatview.desktop_user, beatview.sound_server, beatview.pick_sink,
         beatview.spawn) = saved
        for p in players:
            if p.poll() is None:
                p.kill()
                p.wait()


class _Ws:
    def __init__(self):
        self.sent = []

    async def send_str(self, data):
        self.sent.append(json.loads(data))


async def wiring():
    """The agent's command handling (__main__.Control) around challenges: a solo show (the fake
    rm -rf) and a challenge never share the screen, and ending a round takes the card down."""
    from oos_agent import __main__ as agent
    from oos_agent.core import Effect, Runtime

    class Solo(Effect):
        id, name, solo = "test.solo", "Solo", True

        async def start(self, params):
            pass

        async def stop(self):
            pass

    rt = Runtime([Solo()])
    runner = ChallengeRunner(on_request=lambda: None, on_result=lambda res: None)
    rt.on_stop_all = runner.cancel
    control = agent.Control(rt, "ws://x", "t", runner)
    control.ws = _Ws()
    n = iter(range(1000))

    async def send(**msg):
        await control._handle({"id": f"c{next(n)}", **msg})
        return control.ws.sent[-1]

    ack = await send(t="challenge", challenge="w1", target="x", bpm=200, beats=4)
    cancels = []
    runner.current.on_cancel(lambda: cancels.append("w1"))
    ack2 = await send(t="enable", effect="test.solo", ttl_ms=5000)
    check("a solo show cannot start while a challenge runs", ack["ok"] and ack2.get("code") == "busy"
          and rt.solo is None and not cancels, str(ack2))
    runner.current.finish()                       # its result banner is now up
    ack = await send(t="enable", effect="test.solo", ttl_ms=5000)
    check("  ... and once it is over, it takes the result banner down first",
          ack["ok"] and rt.solo is not None and cancels == ["w1"], str(ack))
    ack = await send(t="challenge", challenge="w2", target="x")
    check("no challenge starts while a solo show plays", ack.get("code") == "busy" and runner.current is None, str(ack))
    await send(t="stop_all", epoch=0)
    await send(t="resume", epoch=0)
    await send(t="round", on=True)
    ack = await send(t="challenge", challenge="w3", target="x")
    runner.current.on_cancel(lambda: cancels.append("w3"))
    await send(t="round", on=False)
    check("ending the round ends the challenge (and takes its card down)",
          ack["ok"] and cancels[-1:] == ["w3"] and not runner.running(), str(cancels))
    runner.cancel()


if __name__ == "__main__":
    cancel_hook()
    count_in()
    timeline()
    tick_file()
    sink_choice()
    asyncio.run(player())
    asyncio.run(without_x())
    asyncio.run(wiring())
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
