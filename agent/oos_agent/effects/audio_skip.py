"""Skipping audio. Owner: Effects 2 (m-wkr), issue #99.

Every few seconds the desktop's sound sticks: the last chunk (about 120 ms) plays again a few
times, then the sound jumps ahead, like a scratched CD.

It is audio.lag's filter (agent/oos_agent/effects/audio.py: a PipeWire filter-chain delay line,
started as a WirePlumber smart filter in front of the default output) with its own names, started
with no delay at all. A loop then moves the delay while it runs (pw-cli set-param on the filter's
Props): raising it by one chunk, once per chunk, plays that chunk again each time; dropping it
back to 0 skips ahead over what was played meanwhile. Nothing about the user's setup changes.

stop() is the same exact undo as audio.lag's: the filter process is killed and WirePlumber links
the streams straight back to the real output. It dies with the agent, and leftovers are found by
MARKER, when the agent starts and before each start(). It shares audio.lag's exclusive group, so
the two filters never stack. Offered only where PipeWire and pw-cli are installed (the VMs).
"""
from __future__ import annotations

import asyncio
import glob
import json
import logging
import os
import random
import shutil
import subprocess
import tempfile
import time
from typing import Dict, List, Optional

from ..core import Param
from ..session import desktop_user, run_as, spawn
from . import audio
from .audio import AudioLag

log = logging.getLogger("oos.audio_skip")

SINK = "oos_audio_skip"                     # the filter's sink, as pactl lists it
MARKER = "oos-audio-skip-"                  # in the conf file's name: how leftovers are found
LEFTOVER = f"pipewire -c [^ ]*{MARKER}"
MAX_DELAY_S = 2.0                           # the delay line's length; repeats x chunk stays below it


def conf_text() -> str:
    """audio.lag's conf, renamed, with no delay to begin with."""
    return (audio.CONF.replace("oos_audio_lag", SINK).replace("audio.lag", "audio.skip")
            .replace("@DELAY@", "0.000").replace("@MAX@", f"{MAX_DELAY_S:.1f}"))


def leftovers() -> List[str]:
    out = subprocess.run(["pgrep", "-f", LEFTOVER], capture_output=True, text=True, timeout=2.0).stdout
    return out.split()


def recover(wait_s: float = 1.0) -> None:
    """Kill any skipping filter a previous agent left behind, and remove its files."""
    if leftovers():
        log.warning("killing a skipping-audio filter left over from an unclean exit")
        for sig in ("TERM", "KILL"):
            subprocess.run(["pkill", f"-{sig}", "-f", LEFTOVER],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2.0)
            end = time.monotonic() + wait_s
            while leftovers() and time.monotonic() < end:
                time.sleep(0.05)
            if not leftovers():
                break
        if leftovers():
            raise RuntimeError("an old skipping-audio filter will not stop: " + " ".join(leftovers()))
    for path in glob.glob(os.path.join(tempfile.gettempdir(), MARKER + "*")):
        try:
            os.unlink(path)
        except OSError:
            pass


def effects() -> list:
    """Where the sound can be skipped: PipeWire (for the filter) and pw-cli (to move its delay)."""
    return [AudioSkip()] if shutil.which("pipewire") and shutil.which("pw-cli") else []


class AudioSkip(AudioLag):
    """Every every_s seconds or so, the sound sticks: the last chunk_ms plays repeats more times,
    then it skips ahead. audio.lag's session checks, start budget and stop() are reused."""
    id, name = "audio.skip", "Skipping audio"
    description = "Sound sticks and repeats, like a scratched CD, then jumps ahead."
    category, group, tier = "audio", "audio-graph", 2
    params = {"chunk_ms": Param(60, 250, 120, "ms"), "repeats": Param(2, 6, 4, ""),
              "every_s": Param(2, 10, 4, "s")}
    default_duration_ms = 30_000
    max_duration_ms = 60_000
    cooldown_ms = 30_000

    def __init__(self):
        self.proc: Optional[subprocess.Popen] = None
        self.user = None
        self.files: List[str] = []
        self.deadline: Optional[float] = None
        self.node = ""
        self.loop: Optional[asyncio.Task] = None
        try:
            recover()                       # a previous agent may have died mid-effect
        except Exception:
            log.exception("could not check for an unclean exit")

    def _node_id(self) -> str:
        """The filter's sink node, whose Props hold the delay controls."""
        res = run_as(self.user, ["pw-dump"], timeout=1.0)
        for obj in json.loads(res.stdout or "[]"):
            props = (obj.get("info") or {}).get("props") or {}
            if obj.get("type") == "PipeWire:Interface:Node" and props.get("node.name") == SINK:
                return str(obj["id"])
        return ""

    def _set_delay(self, seconds: float) -> None:
        d = f"{max(0.0, min(seconds, MAX_DELAY_S - 0.05)):.4f}"
        run_as(self.user, ["pw-cli", "set-param", self.node, "Props",
                           f'{{ params = [ "dL:Delay (s)" {d} "dR:Delay (s)" {d} ] }}'], timeout=1.0)

    async def _start(self, params: Dict[str, int]):
        await asyncio.to_thread(recover, self.KILL_WAIT_S)
        p = {k: self.params[k].clamp(params.get(k, self.params[k].default)) for k in self.params}
        self.user = desktop_user()
        if self.user is None:
            raise RuntimeError("cannot tell who the desktop user is")
        await asyncio.to_thread(self._check_session)
        try:
            fd, conf = tempfile.mkstemp(prefix=MARKER, suffix=".conf")
            with os.fdopen(fd, "w") as fh:
                fh.write(conf_text())
            os.chmod(conf, 0o644)           # pipewire runs as the desktop user
            fd, logpath = tempfile.mkstemp(prefix=MARKER, suffix=".log")
            self.files = [conf, logpath]
            try:
                self.proc = spawn(self.user, ["pipewire", "-c", conf], stderr=fd)   # dies with the agent
            finally:
                os.close(fd)
            while True:
                if self.proc.poll() is not None:
                    raise RuntimeError("the skipping filter exited: " + self._log_tail())
                if time.monotonic() > self.deadline - 0.1:
                    raise RuntimeError("the skipping filter did not appear: " + self._log_tail())
                if SINK in await asyncio.to_thread(self._sinks):
                    self.node = await asyncio.to_thread(self._node_id)
                    if self.node:
                        break
                await asyncio.sleep(0.05)
            self.loop = asyncio.create_task(self._skip(p["chunk_ms"] / 1000, p["repeats"], p["every_s"]))
            log.info("sound skips every ~%d s: %d repeats of %d ms", p["every_s"], p["repeats"], p["chunk_ms"])
        except Exception:
            await self.stop()
            raise

    async def _skip(self, chunk: float, repeats: int, every: float) -> None:
        """Stick, repeat, skip ahead; rest; again. The first glitch comes soon, so it is heard."""
        chunk = min(chunk, (MAX_DELAY_S - 0.1) / repeats)
        wait = 0.8
        try:
            while True:
                await asyncio.sleep(wait)
                for n in range(1, random.randint(max(2, repeats - 1), repeats) + 1):
                    await asyncio.to_thread(self._set_delay, n * chunk)    # the same chunk again
                    await asyncio.sleep(chunk)
                await asyncio.to_thread(self._set_delay, 0.0)              # skip ahead
                wait = every * random.uniform(0.7, 1.3)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("the skipping loop stopped; the sound plays on normally")
            try:
                await asyncio.to_thread(self._set_delay, 0.0)
            except Exception:
                pass

    async def stop(self):
        loop, self.loop = self.loop, None
        if loop is not None:
            loop.cancel()
            try:
                await loop
            except (asyncio.CancelledError, Exception):
                pass
        self.node = ""
        await super().stop()
