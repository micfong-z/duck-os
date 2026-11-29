#!/usr/bin/env python3
"""Checks for Skipping audio (audio.skip, agent/oos_agent/effects/audio_skip.py) on the Docker VM,
by ear: what the viewer page hears, through the same stream test_vm_sound.py and check.py use.
Not run by tools/mvp test (the browser desktop has no sound). Run by hand, after vm/agent:

    tar -C . -cf - tests | docker exec -i oos-vm-docker sh -c 'rm -rf /opt/oos/tests && mkdir -p /opt/oos && tar -C /opt/oos -xf -'
    docker exec -e OOS_OPERATOR_TOKEN=<operator token> -e OOS_TEST_SERVER=http://host.docker.internal:8080 \\
        oos-vm-docker python3 /opt/oos/tests/vm_audio_skip.py

It plays one sound file of clicks exactly 300 ms apart, as an app would, and finds each click in
the stream. Untouched, every gap is ~300 ms. With the skip on (chunk 150 ms), a click caught in a
stuck chunk is heard again 150 ms later, several times: gaps near 150 ms appear, which nothing
else produces. After stop the gaps are all ~300 ms again and the filter is gone.
"""
import asyncio
import os
import struct
import subprocess
import sys
import time

sys.path.insert(0, "/opt/oos/tests")
import test_vm_sound as sound  # noqa: E402
from e2e import check, operator, results  # noqa: E402

TRAIN = "/tmp/oos-test-click-train.wav"
GAP_S, CLICKS, CHUNK_MS = 0.300, 30, 150


def write_train():
    """CLICKS clicks of 20 ms, GAP_S apart, in one file: one player, so the spacing is exact."""
    rate, ch = sound.RATE, sound.CH
    a = int(0.8 * 32767)
    click = b"".join(struct.pack("<hh", v, v) for v in ((a if (i // 24) % 2 == 0 else -a)
                                                        for i in range(rate * 20 // 1000)))
    gap = bytes(int(GAP_S * rate) * ch * 2 - len(click))
    pcm = (click + gap) * CLICKS
    hdr = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + len(pcm), b"WAVE", b"fmt ", 16, 1, ch, rate,
                      rate * ch * 2, ch * 2, 16, b"data", len(pcm))
    with open(TRAIN, "wb") as f:
        f.write(hdr + pcm)
    os.chmod(TRAIN, 0o644)


async def gaps_heard(stream):
    """Play the train and return the gaps between the clicks heard, in seconds."""
    since = time.monotonic()
    proc = subprocess.Popen(sound.as_user(["paplay", TRAIN]), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    await asyncio.sleep(CLICKS * GAP_S + 2.5)
    proc.wait(timeout=5)
    det = sound.Onsets()
    det.quiet = int(0.06 * sound.RATE)          # clicks come 150 ms apart when stuck
    for t, d in stream.chunks:
        if t >= since:
            det.feed(t, d)
    hits = det.hits
    return [b - a for a, b in zip(hits, hits[1:])], len(hits)


def near(gaps, target, tol=0.035):
    return sum(1 for g in gaps if abs(g - target) <= tol)


def filters():
    return subprocess.run(["pgrep", "-u", "demo", "-f", "pipewire -c [^ ]*oos-audio-skip-"],
                          capture_output=True, text=True).stdout.split()


async def run():
    why = sound.why_unavailable()
    if why:
        check("the VM has sound", False, why)
        return
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    check("the VM's agent offers Skipping audio", bool(snap) and any(m["effect"] == "audio.skip" for m in snap["menu"]))
    if not snap:
        return
    if snap["room"]["held"]:
        await op.call(t="op.resume")
    await op.clear()
    await op.call(t="op.reset_round")
    stream = sound.Stream(sound.audio_token())
    check("the viewer's sound stream connects", await stream.open())
    write_train()
    try:
        gaps, n = await gaps_heard(stream)
        check("untouched: every click heard, ~300 ms apart", n == CLICKS and near(gaps, GAP_S) == len(gaps),
              f"{n}/{CLICKS} clicks, {near(gaps, GAP_S)}/{len(gaps)} gaps ~300 ms")
        check("untouched: no gap near 150 ms", near(gaps, CHUNK_MS / 1000) == 0)

        code = await op.call(t="op.fire", effect="audio.skip",
                             params={"chunk_ms": CHUNK_MS, "repeats": 4, "every_s": 2}, ttl_ms=30000)
        check("fire Skipping audio (150 ms chunks, 4 repeats, every ~2 s)", code == "ok", code)
        check("its filter runs as the desktop user", len(filters()) == 1, str(filters()))
        gaps, n = await gaps_heard(stream)
        stuck = near(gaps, CHUNK_MS / 1000)
        check("skipping: clicks repeat 150 ms apart (stuck chunks)", stuck >= 4,
              f"{stuck} gaps ~150 ms, {n} clicks heard for {CLICKS} played")
        await op.clear()
        await asyncio.sleep(0.8)
        check("stop: the filter is gone", not filters(), str(filters()))
        gaps, n = await gaps_heard(stream)
        check("after stop: every click heard, ~300 ms apart, none repeated",
              n == CLICKS and near(gaps, GAP_S) == len(gaps) and near(gaps, CHUNK_MS / 1000) == 0,
              f"{n}/{CLICKS} clicks, {near(gaps, GAP_S)}/{len(gaps)} gaps ~300 ms")
    finally:
        await op.clear()
        await stream.close()
        await op.close()


if __name__ == "__main__":
    asyncio.run(run())
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
