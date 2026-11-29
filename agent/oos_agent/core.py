"""Effect registry and runtime: the safety core of the agent.

The registry in this process is the only allow-list that matters. A command is
an effect id plus numbers; ids are looked up here, numbers are clamped here, and
every activation has a time limit that runs on the monotonic clock whether or
not the control server is still reachable.
"""
from __future__ import annotations

import asyncio
import itertools
import logging
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

log = logging.getLogger("oos.core")

GLOBAL_MAX_TTL_MS = 60_000
ROUND_MAX_TTL_MS = 600_000          # during a round trolls stay on until resynced, but never past this
TEST_MAX_TTL_MS = 3_600_000         # TEMPORARY (test mode): the limit while test mode is on

# The one way an effect can tell the control server something happened (issue #110): __main__.py sets EMIT
# to put an "event" frame in the agent's outbox. emit() never raises and never waits, so a missing or broken
# link can never delay or break an effect's show.
EMIT: Optional[Callable[[dict], None]] = None


def emit(event: dict) -> None:
    try:
        if EMIT is not None:
            EMIT(dict(event))
    except Exception as exc:
        log.warning("could not send the event %r: %s", event, exc)


@dataclass
class Param:
    min: int
    max: int
    default: int
    unit: str = ""

    def clamp(self, value) -> int:
        try:
            value = int(value)
        except (TypeError, ValueError):
            value = self.default
        return max(self.min, min(self.max, value))


class Effect:
    """Subclass, fill in the class attributes, implement start and stop.
    stop must be safe to call twice and must fully undo start."""
    id = ""
    name = ""
    description = ""
    category = "misc"
    group = ""                      # effects sharing a group never run together
    tier = 1                        # 1 nudge, 2 glitch, 3 meltdown
    params: Dict[str, Param] = {}
    default_duration_ms = 15_000
    max_duration_ms = 30_000
    cooldown_ms = 20_000
    # A solo effect has the screen to itself: while it plays, every other active effect is paused
    # (stopped, but still active, with its time limit running) and resumes when played() returns,
    # and nothing new may start (enable answers "busy"). When played() returns the solo effect
    # itself ends too (reason "played"): its show is over, so it never lingers as an idle troll.
    solo = False
    # An ambient effect is the OS's, not the audience's: phones never get it, and the server turns it
    # on by itself during a round: "round" when every round starts, "random" now and then
    # (contract/protocol.md, Rounds). None: an ordinary troll.
    ambient = None

    async def start(self, params: Dict[str, int]) -> None:
        raise NotImplementedError

    async def stop(self) -> None:
        raise NotImplementedError

    @staticmethod
    def emit(event: dict) -> None:
        """Tells the control server something happened (core.emit). Never raises."""
        emit(event)

    async def played(self) -> None:
        """For a solo effect: return once its show is over; the effect then ends by itself.
        By default that is when it is stopped."""
        await asyncio.Event().wait()

    def manifest(self) -> dict:
        return {
            "id": self.id, "name": self.name, "description": self.description,
            "category": self.category, "exclusive_group": self.group or self.id, "tier": self.tier,
            "params": {k: vars(p) for k, p in self.params.items()},
            "default_duration_ms": self.default_duration_ms,
            "max_duration_ms": self.max_duration_ms, "cooldown_ms": self.cooldown_ms,
            "solo": self.solo, "ambient": self.ambient,
        }


@dataclass
class Activation:
    id: str
    effect: Effect
    params: Dict[str, int]
    expires: float                  # time.monotonic()
    paused: bool = False            # stopped while a solo effect plays; started again after

    def remaining_ms(self) -> int:
        return max(0, int((self.expires - time.monotonic()) * 1000))


@dataclass
class Runtime:
    effects: List[Effect]
    active: Dict[str, Activation] = field(default_factory=dict)
    min_epoch: int = 0
    held: bool = False
    seq: int = 0
    on_change: Optional[Callable[[], None]] = None
    on_event: Optional[Callable[[dict], None]] = None
    on_stop_all: Optional[Callable[[], None]] = None    # e.g. end a resync challenge too
    # TEMPORARY (test mode): lets a tester keep effects on for up to TEST_MAX_TTL_MS.
    # The server can only switch it on if the agent was started with OOS_ALLOW_TEST_MODE=1.
    allow_test_mode: bool = False
    test_mode: bool = False
    # A round: trolls stay on until the volunteer resyncs them, the round ends or something
    # stops everything. The limit is ROUND_MAX_TTL_MS, not forever, and every stop path is untouched.
    round_mode: bool = False
    solo: Optional[str] = None      # the activation of the solo effect now playing

    def __post_init__(self) -> None:
        self.registry = {e.id: e for e in self.effects}
        self._ids = itertools.count(1)
        self._lock = asyncio.Lock()
        self._solo_task: Optional[asyncio.Task] = None

    def manifest(self) -> dict:
        return {"effects": [e.manifest() for e in self.effects]}

    def state(self) -> dict:
        return {"seq": self.seq, "min_epoch": self.min_epoch, "held": self.held,
                "test_mode": self.test_mode, "round": self.round_mode,
                "active": [{"activation": a.id, "effect": a.effect.id, "params": a.params,
                            "remaining_ms": a.remaining_ms(), "paused": a.paused}
                           for a in self.active.values()]}

    def _changed(self) -> None:
        self.seq += 1
        if self.on_change:
            self.on_change()

    def _ttl_cap(self, effect: Effect) -> int:
        if self.test_mode:
            return TEST_MAX_TTL_MS
        if self.round_mode:
            return ROUND_MAX_TTL_MS
        return min(effect.max_duration_ms, GLOBAL_MAX_TTL_MS)

    async def set_round(self, on: bool) -> dict:
        """Round on: trolls may run for up to ROUND_MAX_TTL_MS. Off: anything still running is
        cut back to its normal limit, exactly as switching test mode off does."""
        async with self._lock:
            self.round_mode = bool(on)
            if not self.round_mode:
                now = time.monotonic()
                for act in self.active.values():
                    act.expires = min(act.expires, now + self._ttl_cap(act.effect) / 1000)
            log.warning("round %s", "ON: trolls may run for up to 10 min" if self.round_mode else "off")
            self._changed()
            return {"ok": True, "round": self.round_mode}

    async def set_test_mode(self, on: bool) -> dict:
        """TEMPORARY (test mode). Even here nothing is forever: the limit becomes one hour,
        and stop-all, the panic chord and the dead-man are untouched. Switching it off
        brings anything still running back under its normal limit."""
        async with self._lock:
            if on and not self.allow_test_mode:
                return {"ok": False, "code": "test_mode_not_allowed"}
            self.test_mode = bool(on)
            if not self.test_mode:
                now = time.monotonic()
                for act in self.active.values():
                    act.expires = min(act.expires, now + self._ttl_cap(act.effect) / 1000)
            log.warning("test mode %s", "ON: effects may run for up to an hour" if self.test_mode else "off")
            self._changed()
            return {"ok": True, "test_mode": self.test_mode}

    async def enable(self, effect_id, params=None, ttl_ms=None, epoch=0, activation=None) -> dict:
        async with self._lock:
            effect = self.registry.get(effect_id)
            if effect is None:
                return {"ok": False, "code": "unknown_effect"}
            if self.held:
                return {"ok": False, "code": "held"}
            if int(epoch or 0) < self.min_epoch:
                return {"ok": False, "code": "stale_epoch"}
            if activation is not None and str(activation) in self.active:
                # Never replace a running activation: the old effect would run on outside every stop path.
                return {"ok": False, "code": "duplicate_activation"}
            group = effect.group or effect.id
            if any((a.effect.group or a.effect.id) == group for a in self.active.values()):
                return {"ok": False, "code": "exclusive_conflict"}
            params = params if isinstance(params, dict) else {}
            applied = {k: p.clamp(params.get(k, p.default)) for k, p in effect.params.items()}
            try:
                ttl = int(ttl_ms)
            except (TypeError, ValueError):
                ttl = effect.default_duration_ms
            ttl = max(1000, min(ttl, self._ttl_cap(effect)))
            if self.solo is not None:
                return {"ok": False, "code": "busy"}                # a solo show is playing
            if effect.solo:
                await self._pause_all()
            try:
                await effect.start(applied)
            except Exception as exc:                                  # a plugin must never take the agent down
                log.exception("start failed for %s", effect_id)
                try:
                    await effect.stop()
                except Exception:
                    pass
                if effect.solo:
                    await self._resume_all()
                return {"ok": False, "code": "plugin_error", "msg": str(exc)[:200]}
            act = Activation(str(activation or f"a_{next(self._ids)}"), effect, applied,
                             time.monotonic() + ttl / 1000)
            self.active[act.id] = act
            if effect.solo:
                self.solo = act.id
                self._solo_task = asyncio.create_task(self._solo_over(act))
            log.info("ON  %s %s for %d ms", effect_id, applied, ttl)
            self._changed()
            return {"ok": True, "activation": act.id, "applied": applied, "remaining_ms": ttl}

    async def _pause_all(self) -> None:
        """A solo effect is starting: stop every other effect, but keep it active."""
        for act in self.active.values():
            if not act.paused:
                try:
                    await act.effect.stop()
                except Exception:
                    log.exception("stop failed for %s", act.effect.id)
                act.paused = True
                log.info("PAUSE %s", act.effect.id)

    async def _resume_all(self) -> None:
        """The solo effect is over: start every paused effect again, unless its time is up."""
        self.solo = None
        task, self._solo_task = self._solo_task, None
        if task is not None and task is not asyncio.current_task():
            task.cancel()
        now = time.monotonic()
        for act in list(self.active.values()):
            if not act.paused or act.expires <= now:
                continue                    # the time limit ends it (stop() is safe twice)
            try:
                await act.effect.start(act.params)
                act.paused = False
                log.info("RESUME %s", act.effect.id)
            except Exception:
                log.exception("resume failed for %s", act.effect.id)
                await self._end(act, "plugin_error")

    async def _solo_over(self, act: Activation) -> None:
        try:
            await act.effect.played()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("played() failed for %s", act.effect.id)
        async with self._lock:
            if self.solo == act.id:
                log.info("solo %s played; ending it and resuming the rest", act.effect.id)
                await self._end(act, "played")      # stop() it like any other end; _end resumes the rest
                self._changed()

    async def _end(self, act: Activation, reason: str, resume: bool = True) -> None:
        self.active.pop(act.id, None)
        try:
            await act.effect.stop()
        except Exception:
            log.exception("stop failed for %s", act.effect.id)
        log.info("OFF %s (%s)", act.effect.id, reason)
        if self.on_event:
            self.on_event({"kind": "ended", "activation": act.id, "effect": act.effect.id, "reason": reason})
        if resume and self.solo == act.id:
            await self._resume_all()

    async def disable(self, activation: str, reason: str = "disabled") -> dict:
        async with self._lock:
            act = self.active.get(str(activation))
            if act is None:
                return {"ok": True, "code": "not_active"}
            await self._end(act, reason)
            self._changed()
            return {"ok": True}

    async def stop_all(self, reason: str, epoch: Optional[int] = None, hold: bool = False) -> dict:
        async with self._lock:
            if epoch is not None:
                self.min_epoch = max(self.min_epoch, int(epoch))
            if hold:
                self.held = True
            if self.on_stop_all:
                try:
                    self.on_stop_all()
                except Exception:
                    log.exception("on_stop_all failed")
            self.solo = None                # everything ends: nothing to resume
            if self._solo_task is not None:
                self._solo_task.cancel()
                self._solo_task = None
            for act in list(self.active.values()):
                await self._end(act, reason, resume=False)
            self._changed()
            return {"ok": True}

    async def resume(self, epoch: Optional[int] = None) -> dict:
        if epoch is not None:
            self.min_epoch = max(self.min_epoch, int(epoch))
        self.held = False
        self._changed()
        return {"ok": True}

    async def ttl_loop(self) -> None:
        while True:
            await asyncio.sleep(0.2)
            now = time.monotonic()
            expired = [a for a in self.active.values() if a.expires <= now]
            if expired:
                async with self._lock:
                    for act in expired:
                        if act.id in self.active:
                            await self._end(act, "ttl")
                    self._changed()
