"""The resync challenge: the volunteer taps Space on the beat to remove a troll.

Owner: Effects 1 (kkabir-b) for the timing and scoring. The overlay (Effects 2) draws it.

Everything here is on the monotonic clock of this one process, so whatever draws the
beat and whatever times the taps can never disagree about when a beat was.

For the overlay:
    challenge.beat_times     monotonic time of each beat (beat 0 comes after a lead-in)
    challenge.interval       seconds between beats
    challenge.target         name of the troll at stake, for the banner
    challenge.on_tap(fn)     fn(index, offset_ms, hit) for every Space press; index is the
                             beat it was matched to, or -1 for a press that matched no beat
    challenge.on_done(fn)    fn(result) once, when it is over (result is the dict below)
    challenge.on_cancel(fn)  fn() once, on stop-all or panic, even after the result: stop drawing now

Scoring: each press is matched to the nearest beat. A press within tolerance of a beat
that has not been hit yet is a hit. Anything else is a miss, so mashing Space scores
worse than tapping honestly. Presses before beat 0's window (the count-in, which invites
tapping along) are ignored: they neither score nor cost.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Callable, List, Optional

log = logging.getLogger("oos.challenge")

XK_F9, XK_SPACE = 0xFFC6, 0x20
LEAD_IN_S = 2.0
ABANDON_S = 1.0         # how long after the last beat a press can still count


class Challenge:
    def __init__(self, cid: str, target: str, bpm: int = 100, beats: int = 8,
                 tolerance_ms: int = 120, need: int = 6, now: Optional[float] = None):
        self.id, self.target = str(cid), str(target)[:80]
        self.bpm = max(40, min(200, int(bpm)))
        self.beats = max(2, min(16, int(beats)))
        self.tolerance_ms = max(30, min(300, int(tolerance_ms)))
        self.need = max(1, min(self.beats, int(need)))
        self.interval = 60.0 / self.bpm
        start = (time.monotonic() if now is None else now) + LEAD_IN_S
        self.beat_times: List[float] = [start + i * self.interval for i in range(self.beats)]
        self.offsets: List[Optional[float]] = [None] * self.beats     # ms, per beat, hits only
        self.misses = 0
        self.done = False
        self._tap_cbs: List[Callable] = []
        self._done_cbs: List[Callable] = []
        self._cancel_cbs: List[Callable] = []

    # -- for whoever draws it ------------------------------------------------
    def on_tap(self, fn: Callable[[int, float, bool], None]) -> None:
        self._tap_cbs.append(fn)

    def on_done(self, fn: Callable[[dict], None]) -> None:
        self._done_cbs.append(fn)

    def on_cancel(self, fn: Callable[[], None]) -> None:
        self._cancel_cbs.append(fn)

    def cancel(self) -> None:
        """Over now, with no result (stop-all, panic). Tells whoever draws it, even if it already
        finished: its result may still be on screen."""
        self.done = True
        cbs, self._cancel_cbs = self._cancel_cbs, []
        for fn in cbs:
            self._safe(fn)

    @property
    def ends_at(self) -> float:
        return self.beat_times[-1] + self.tolerance_ms / 1000 + ABANDON_S

    # -- input ---------------------------------------------------------------
    def tap(self, now: Optional[float] = None) -> None:
        if self.done:
            return
        now = time.monotonic() if now is None else now
        if now < self.beat_times[0] - self.tolerance_ms / 1000:
            return                              # the count-in: tapping along with it costs nothing
        index = min(range(self.beats), key=lambda i: abs(now - self.beat_times[i]))
        offset = (now - self.beat_times[index]) * 1000
        hit = abs(offset) <= self.tolerance_ms and self.offsets[index] is None
        if hit:
            self.offsets[index] = offset
        else:
            self.misses += 1
            if abs(offset) > self.tolerance_ms:
                index = -1
        for fn in self._tap_cbs:
            self._safe(fn, index, round(offset), hit)

    # -- result --------------------------------------------------------------
    def hits(self) -> int:
        return sum(1 for o in self.offsets if o is not None)

    def score(self) -> int:
        return max(0, self.hits() - self.misses)

    def result(self) -> dict:
        got = [abs(o) for o in self.offsets if o is not None]
        return {"challenge": self.id, "target": self.target, "beats": self.beats, "need": self.need,
                "hits": self.hits(), "misses": self.misses, "score": self.score(),
                "passed": self.score() >= self.need,
                "mean_abs_ms": round(sum(got) / len(got)) if got else None,
                "offsets_ms": [None if o is None else round(o) for o in self.offsets]}

    def finish(self) -> dict:
        res = self.result()
        if not self.done:
            self.done = True
            for fn in self._done_cbs:
                self._safe(fn, res)
        return res

    @staticmethod
    def _safe(fn, *args) -> None:
        try:
            fn(*args)
        except Exception:                       # a drawing bug must never break the scoring
            log.exception("challenge callback failed")


# Anything that draws challenges (the overlay) appends fn(challenge) here at import time.
ON_START: List[Callable[["Challenge"], None]] = []


class ChallengeRunner:
    """Holds at most one challenge, feeds it Space presses, and reports the result.

    on_request() is called when the volunteer presses F9 (the server decides what happens).
    on_result(result) is called when a challenge ends. on_start(challenge) lets the overlay
    attach to a new challenge."""

    def __init__(self, on_request: Callable[[], None], on_result: Callable[[dict], None]):
        self.on_request, self.on_result = on_request, on_result
        self.current: Optional[Challenge] = None
        self.on_start: List[Callable[[Challenge], None]] = ON_START
        self._task: Optional[asyncio.Task] = None

    def running(self) -> bool:
        return self.current is not None and not self.current.done

    def start(self, cid, target, bpm=100, beats=8, tolerance_ms=120, need=6) -> dict:
        if self.running():
            return {"ok": False, "code": "challenge_running"}
        ch = Challenge(cid, target, bpm, beats, tolerance_ms, need)
        self.current = ch
        for fn in self.on_start:
            Challenge._safe(fn, ch)
        self._task = asyncio.get_running_loop().create_task(self._finish_later(ch))
        log.info("challenge %s: %d beats at %d bpm for %s", ch.id, ch.beats, ch.bpm, ch.target)
        return {"ok": True, "challenge": ch.id, "starts_in_ms": round(LEAD_IN_S * 1000),
                "lasts_ms": round((ch.ends_at - time.monotonic()) * 1000)}

    def cancel(self) -> None:
        """Stop-all and panic: end any challenge without a result."""
        if self._task:
            self._task.cancel()
            self._task = None
        if self.current:
            self.current.cancel()
            self.current = None

    async def _finish_later(self, ch: Challenge) -> None:
        await asyncio.sleep(max(0.0, ch.ends_at - time.monotonic()))
        res = ch.finish()
        log.info("challenge %s: %d/%d, %s", ch.id, res["score"], ch.beats, "PASSED" if res["passed"] else "failed")
        self.on_result(res)

    # -- InputState.interceptor: true key presses, before any troll transforms them --
    def key(self, keysym: int, down: bool) -> bool:
        """True if this press belongs to the challenge and must not reach the desktop."""
        if not down:
            return False
        if keysym == XK_F9:
            if not self.running():
                self.on_request()
            return True
        if keysym == XK_SPACE and self.running():
            self.current.tap()
            return True
        return False
