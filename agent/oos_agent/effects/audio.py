"""Audio effects. Owner: Micfong's seat (assigned overnight, issue #65).

Every sound on the desktop plays late, so in a video the lips move first and the words follow.

The delay is a PipeWire filter-chain: two builtin delay nodes, one per channel, behind a virtual
sink. It is started as a WirePlumber "smart filter" (filter.smart = true), so WirePlumber puts it
in front of whatever the default output is and links every stream that follows the default
through it, already-playing ones included. Nothing about the user's setup changes: no default
sink is set, no stream is moved, nothing is written to WirePlumber's state. The filter reports no
latency of its own, so players (Firefox, YouTube) do not compensate: the picture runs ahead of
the sound by the delay. It runs as its own `pipewire -c <conf>` process, owned by the desktop
user (in the VM the agent is root, so it is started through session.spawn).

stop() is an exact undo: the process is killed, its sink goes with it and WirePlumber links the
streams straight back to the real output. Whatever sound was still inside the delay line (up to
the delay) is dropped. If the agent dies without cleaning up, the kernel stops the process (it is
started to die with the agent), and the next agent kills any that survived, found by the marker
in its conf file's name (MARKER), when it starts and before each start().

Where there is no PipeWire session (the browser desktop container has no sound at all), start()
fails at once, before starting anything, with the reason in the error.
"""
from __future__ import annotations

import asyncio
import glob
import logging
import os
import shutil
import subprocess
import tempfile
import time
from typing import Dict, List, Optional

from ..core import Effect, Param
from ..session import desktop_user, kill_group, run_as, session_env, spawn

log = logging.getLogger("oos.audio")

SINK = "oos_audio_lag"                      # the filter's sink, as pactl lists it
MARKER = "oos-audio-lag-"                   # in the conf file's name: how leftovers are found
LEFTOVER = f"pipewire -c [^ ]*{MARKER}"     # pgrep/pkill -f pattern for a filter process of ours
MAX_DELAY_S = 2.0                           # the delay line's length; above it the delay is erratic

# The spike-verified conf (spike-audiolat/troll-lag-smart.conf), with the delay filled in.
CONF = """# Out of Sync, audio.lag (agent/oos_agent/effects/audio.py). Run as the desktop user with
# pipewire -c <this file>; it dies with the agent. Every sound is delayed by @DELAY@ s.
context.properties = { log.level = 2 }
context.spa-libs = {
    audio.convert.* = audioconvert/libspa-audioconvert
    support.*       = support/libspa-support
}
context.modules = [
    { name = libpipewire-module-rt args = { } flags = [ ifexists nofail ] }
    { name = libpipewire-module-protocol-native }
    { name = libpipewire-module-client-node }
    { name = libpipewire-module-adapter }
    { name = libpipewire-module-filter-chain
        args = {
            node.description = "Speakers"
            media.name       = "Speakers"
            filter.graph = {
                nodes = [
                    { type = builtin name = dL label = delay config = { "max-delay" = @MAX@ } control = { "Delay (s)" = @DELAY@ } }
                    { type = builtin name = dR label = delay config = { "max-delay" = @MAX@ } control = { "Delay (s)" = @DELAY@ } }
                ]
                inputs  = [ "dL:In" "dR:In" ]
                outputs = [ "dL:Out" "dR:Out" ]
            }
            audio.channels = 2
            audio.position = [ FL FR ]
            capture.props = {
                node.name   = "oos_audio_lag"
                media.class = "Audio/Sink"
                filter.smart      = true
                filter.smart.name = "oos_audio_lag"
                state.restore-props  = false
                state.restore-target = false
            }
            playback.props = {
                node.name          = "oos_audio_lag.out"
                stream.dont-remix  = true
                node.passive       = true
                state.restore-props  = false
                state.restore-target = false
            }
        }
    }
]
"""


def conf_text(delay_ms: int) -> str:
    delay = f"{min(delay_ms / 1000, MAX_DELAY_S - 0.1):.3f}"
    return CONF.replace("@DELAY@", delay).replace("@MAX@", f"{MAX_DELAY_S:.1f}")


def leftovers() -> List[str]:
    """Pids of filter processes of ours, whoever started them."""
    out = subprocess.run(["pgrep", "-f", LEFTOVER], capture_output=True, text=True).stdout
    return out.split()


def recover() -> None:
    """Kill any filter process a previous agent left behind (one that died without cleaning up
    and whose child somehow outlived it), and remove its files. Its sink goes with it and the
    streams go back to the real output on their own: there is no other state to repair. Called
    when the agent starts and before each start(). Runs no sound command at all, so it cannot
    disturb a sound server that is still starting up."""
    if leftovers():
        log.warning("killing an audio delay filter left over from an unclean exit")
        for sig in ("TERM", "KILL"):
            subprocess.run(["pkill", f"-{sig}", "-f", LEFTOVER],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            end = time.monotonic() + 1.0
            while leftovers() and time.monotonic() < end:
                time.sleep(0.05)
            if not leftovers():
                break
    for path in glob.glob(os.path.join(tempfile.gettempdir(), MARKER + "*")):
        try:
            os.unlink(path)
        except OSError:
            pass


class AudioLag(Effect):
    """Every sound on the desktop arrives delay_ms late. The picture keeps its time, so a video's
    lips move first and its words follow."""
    id, name = "audio.lag", "Lip-sync fail"
    description = "Every sound arrives late: lips move, words follow."
    category, group, tier = "audio", "audio-graph", 2
    params = {"delay_ms": Param(300, 1500, 800, "ms")}
    default_duration_ms = 30_000
    max_duration_ms = 60_000
    cooldown_ms = 30_000

    START_TIMEOUT_S = 3.0                   # the sink shows up in about 40 ms

    def __init__(self):
        self.proc: Optional[subprocess.Popen] = None
        self.user = None
        self.files: List[str] = []
        try:
            recover()                       # a previous agent may have died mid-effect
        except Exception:
            log.exception("could not check for an unclean exit")

    def _pactl(self, *args: str) -> str:
        res = run_as(self.user, ["pactl", *args], timeout=2.0)
        if res.returncode != 0:
            raise RuntimeError("the sound server does not answer: "
                               + (res.stderr.strip() or res.stdout.strip() or f"pactl exit {res.returncode}")[:120])
        return res.stdout

    def _sinks(self) -> List[str]:
        return [line.split("\t")[1] for line in self._pactl("list", "short", "sinks").splitlines()
                if line.count("\t") >= 1]

    def _check_session(self) -> None:
        """Fail before starting anything where the filter could not work, with the reason."""
        if not shutil.which("pipewire") or not shutil.which("pactl"):
            raise RuntimeError("no sound on this desktop: PipeWire is not installed")
        runtime = session_env(self.user).get("XDG_RUNTIME_DIR", "")
        if not runtime or not os.path.exists(os.path.join(runtime, "pipewire-0")):
            raise RuntimeError(f"no sound on this desktop: PipeWire is not running for {self.user.pw_name}")
        if not os.path.exists(os.path.join(runtime, "pulse", "native")):
            raise RuntimeError("no sound on this desktop: pipewire-pulse is not running")
        info = self._pactl("info")
        if "PipeWire" not in info:
            raise RuntimeError("the sound server is not PipeWire, so it cannot be delayed")
        if not [s for s in self._sinks() if s != SINK]:
            raise RuntimeError("no sound output to delay")

    def _log_tail(self) -> str:
        """The filter's last complaint, for the error the operator sees. Realtime scheduling
        warnings (module-rt) are expected noise and skipped."""
        try:
            with open(self.files[1], errors="replace") as fh:
                lines = [l.strip() for l in fh if l.strip() and "mod.rt" not in l]
            return lines[-1][-160:] if lines else "no log"
        except (OSError, IndexError):
            return "no log"

    async def start(self, params: Dict[str, int]):
        await self.stop()
        await asyncio.to_thread(recover)
        delay_ms = self.params["delay_ms"].clamp(params.get("delay_ms", self.params["delay_ms"].default))
        self.user = desktop_user()
        if self.user is None:
            raise RuntimeError("cannot tell who the desktop user is")
        await asyncio.to_thread(self._check_session)
        try:
            fd, conf = tempfile.mkstemp(prefix=MARKER, suffix=".conf")
            with os.fdopen(fd, "w") as fh:
                fh.write(conf_text(delay_ms))
            os.chmod(conf, 0o644)           # pipewire runs as the desktop user
            fd, logpath = tempfile.mkstemp(prefix=MARKER, suffix=".log")
            self.files = [conf, logpath]
            try:
                # From the event loop's thread, never a worker thread: the filter is set to die
                # with the thread that started it.
                self.proc = spawn(self.user, ["pipewire", "-c", conf], stderr=fd)
            finally:
                os.close(fd)
            end = time.monotonic() + self.START_TIMEOUT_S
            while True:
                if self.proc.poll() is not None:
                    raise RuntimeError("the delay filter exited: " + self._log_tail())
                if SINK in await asyncio.to_thread(self._sinks):
                    break
                if time.monotonic() > end:
                    raise RuntimeError("the delay filter did not appear: " + self._log_tail())
                await asyncio.sleep(0.05)
            log.info("every sound now %d ms late", delay_ms)
        except Exception:
            await self.stop()
            raise

    async def stop(self):
        proc, self.proc = self.proc, None
        if proc is not None:
            await asyncio.to_thread(kill_group, proc)
        for path in self.files:
            try:
                os.unlink(path)
            except OSError:
                pass
        self.files = []
