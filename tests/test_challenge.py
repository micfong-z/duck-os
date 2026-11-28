#!/usr/bin/env python3
"""Checks on the resync challenge and the round time limit that need no desktop.

    PYTHONPATH=agent python3 tests/test_challenge.py
"""
import asyncio
import sys

from oos_agent.challenge import XK_F9, XK_SPACE, Challenge, ChallengeRunner
from oos_agent.core import GLOBAL_MAX_TTL_MS, ROUND_MAX_TTL_MS, Effect, Runtime
from oos_agent.inputpipe import InputState

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<58} {detail}", flush=True)


class Dummy(Effect):
    id, name = "x.dummy", "Dummy"

    async def start(self, params):
        pass

    async def stop(self):
        pass


def scoring():
    t0 = 100.0
    ch = Challenge("c1", "Mirrored mouse", bpm=120, beats=8, tolerance_ms=120, need=6, now=t0)
    check("beats are evenly spaced after a lead-in", ch.beat_times[0] == t0 + 2.0 and abs(ch.interval - 0.5) < 1e-9)
    for i, b in enumerate(ch.beat_times):
        ch.tap(b + (0.03 if i % 2 else -0.04))
    res = ch.finish()
    check("8 taps within 40 ms pass", res["passed"] and res["score"] == 8 and res["mean_abs_ms"] == 35, str(res))

    ch = Challenge("c2", "x", bpm=120, beats=8, need=6, now=t0)
    for i, b in enumerate(ch.beat_times[:5]):
        ch.tap(b)
    check("5 of 8 fails when 6 are needed", not ch.finish()["passed"])

    ch = Challenge("c3", "x", bpm=120, beats=8, need=6, now=t0)
    t = ch.beat_times[0] - 0.3
    while t < ch.beat_times[-1] + 0.3:                       # mashing at 20 presses a second
        ch.tap(t)
        t += 0.05
    res = ch.finish()
    check("mashing Space fails", not res["passed"] and res["misses"] > 20, f"score {res['score']}, misses {res['misses']}")

    ch = Challenge("c4", "x", bpm=120, beats=8, need=6, now=t0)
    for b in ch.beat_times:
        ch.tap(b)
    ch.tap(ch.beat_times[3] + 0.01)                          # one extra press
    res = ch.finish()
    check("an extra press costs a point", res["score"] == 7 and res["passed"], str(res["score"]))

    ch = Challenge("c5", "x", bpm=120, beats=8, tolerance_ms=120, now=t0)
    seen = []
    ch.on_tap(lambda i, off, hit: seen.append((i, off, hit)))
    ch.tap(ch.beat_times[2] + 0.2)                           # 200 ms late: no beat
    ch.tap(ch.beat_times[3] - 0.05)
    check("callbacks get beat index, offset and hit", seen == [(-1, 200, False), (3, -50, True)], str(seen))
    done = []
    ch.on_done(done.append)
    ch.finish()
    ch.finish()
    check("on_done fires once", len(done) == 1)
    ch.on_tap(lambda *a: 1 / 0)
    ch.done = False
    ch.tap(ch.beat_times[4])
    check("a broken callback does not break scoring", ch.offsets[4] is not None)

    ch = Challenge("c6", "x", bpm=999, beats=99, tolerance_ms=5, need=99, now=t0)
    check("parameters are clamped", (ch.bpm, ch.beats, ch.tolerance_ms, ch.need) == (200, 16, 30, 16))


async def runner_and_keys():
    requests, done = [], []
    runner = ChallengeRunner(lambda: requests.append(1), done.append)
    st = InputState(interceptor=runner.key)

    def press(sym):
        """What the desktop receives for one press and release, as the RFB proxy would send it."""
        out = []
        for down in (True, False):
            st.observe_raw_key(sym, down)
            if not st.intercept(sym, down):
                out.append(st.map_key(sym, down))
        return out

    check("Space reaches the desktop when no challenge runs", press(XK_SPACE) == [XK_SPACE, XK_SPACE])
    check("F9 never reaches the desktop", press(XK_F9) == [])
    check("F9 asks the server for a challenge", requests == [1])
    st.observe_raw_key(XK_F9, True)
    st.intercept(XK_F9, True)
    st.intercept(XK_F9, True)                                # auto-repeat
    st.intercept(XK_F9, False)
    check("a held F9 asks only once", requests == [1, 1])

    st.observe_raw_key(XK_SPACE, True)                       # Space held before the challenge starts
    held_down = not st.intercept(XK_SPACE, True) and st.map_key(XK_SPACE, True)
    ack = runner.start("c1", "Drunk cursor", bpm=200, beats=4, tolerance_ms=150, need=3)
    check("start acks with the lead-in and length", ack["ok"] and ack["starts_in_ms"] == 2000 and ack["lasts_ms"] > 2000, str(ack))
    released = not st.intercept(XK_SPACE, False) and st.map_key(XK_SPACE, False)
    check("a Space held from before is released to the desktop", held_down == released == XK_SPACE)
    check("a second challenge is refused while one runs", runner.start("c2", "x")["code"] == "challenge_running")
    check("F9 during a challenge asks nothing", press(XK_F9) == [] and requests == [1, 1])

    ch = runner.current
    for b in ch.beat_times:
        await asyncio.sleep(max(0, b - asyncio.get_running_loop().time()))
        check(f"Space on beat {ch.beat_times.index(b)} is taken from the desktop", press(XK_SPACE) == [])
    await asyncio.sleep(ch.ends_at - asyncio.get_running_loop().time() + 0.1)
    check("the result is reported once it is over", len(done) == 1 and done[0]["challenge"] == "c1", str(done))
    check("tapping on the beat passes", done and done[0]["passed"], str(done and done[0]))
    check("Space reaches the desktop again afterwards", press(XK_SPACE) == [XK_SPACE, XK_SPACE])

    runner.start("c3", "x")
    runner.cancel()
    await asyncio.sleep(0.05)
    check("cancel ends it with no result and frees Space", not runner.running() and len(done) == 1 and press(XK_SPACE) == [XK_SPACE, XK_SPACE])


async def rounds():
    rt = Runtime([Dummy()])
    hour = 3_600_000
    await rt.set_round(True)
    ack = await rt.enable("x.dummy", ttl_ms=hour)
    check("in a round a troll may run for 10 min, not an hour", ack["remaining_ms"] == ROUND_MAX_TTL_MS, str(ack["remaining_ms"]))
    check("the state reports the round", rt.state()["round"])
    await rt.set_round(False)
    left = rt.state()["active"][0]["remaining_ms"]
    check("ending the round cuts it back to the normal limit", 0 < left <= 30_000, f"{left} ms")
    await rt.stop_all("test")
    ack = await rt.enable("x.dummy", ttl_ms=hour)
    check("outside a round the limit is unchanged", ack["remaining_ms"] <= GLOBAL_MAX_TTL_MS)
    cancelled = []
    rt.on_stop_all = lambda: cancelled.append(1)
    await rt.stop_all("panic", hold=True)
    check("stop-all tells the challenge to stop too", cancelled == [1] and not rt.active and rt.held)


async def main():
    scoring()
    await runner_and_keys()
    await rounds()


asyncio.run(main())
print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)
