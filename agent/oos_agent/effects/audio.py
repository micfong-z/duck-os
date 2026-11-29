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

Where PipeWire is not installed (the browser desktop has no sound at all) the effect is not
offered: effects() lists it only where the `pipewire` binary exists, a fact fixed when the image is
built, so it cannot race a sound server that is still starting. Where PipeWire is installed but no
session is running for the desktop user (the Docker VM before #68), start() fails at once, before
starting anything, with the reason in the error. The whole of start(), failure included, stays
inside START_BUDGET_S, so the agent always answers before the server stops waiting (3 s).

The effect is only noticed while something plays a sound. The offline prop for the demo is
agent/oos_agent/media/lipsync.html (on every desktop at file:///opt/oos/agent/oos_agent/media/
lipsync.html): a ball that bonks as it lands, every 2 s. It needs one click for sound.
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
    out = subprocess.run(["pgrep", "-f", LEFTOVER], capture_output=True, text=True, timeout=2.0).stdout
    return out.split()


def recover(wait_s: float = 1.0) -> None:
    """Kill any filter process a previous agent left behind (one that died without cleaning up
    and whose child somehow outlived it), and remove its files. Its sink goes with it and the
    streams go back to the real output on their own: there is no other state to repair. Called
    when the agent starts and before each start(). Runs no sound command at all, so it cannot
    disturb a sound server that is still starting up. Waits up to wait_s after each of SIGTERM
    and SIGKILL; raises if one survives both, so start() never adds a second delay."""
    if leftovers():
        log.warning("killing an audio delay filter left over from an unclean exit")
        for sig in ("TERM", "KILL"):
            subprocess.run(["pkill", f"-{sig}", "-f", LEFTOVER],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2.0)
            end = time.monotonic() + wait_s
            while leftovers() and time.monotonic() < end:
                time.sleep(0.05)
            if not leftovers():
                break
        if leftovers():
            raise RuntimeError("an old audio delay filter will not stop: " + " ".join(leftovers()))
    for path in glob.glob(os.path.join(tempfile.gettempdir(), MARKER + "*")):
        try:
            os.unlink(path)
        except OSError:
            pass


def effects() -> list:
    """What build() lists: the audio lag wherever PipeWire is installed (both VMs). The browser
    desktop has no sound at all, so there it could only ever refuse. Whether a binary is installed
    is fixed when the image is built, so this cannot race the sound server starting up (the
    manifest is fixed for the agent's life); whether a session is running is start()'s check."""
    return [AudioLag()] if shutil.which("pipewire") else []


class AudioLag(Effect):
    """Every sound on the desktop arrives delay_ms late. The picture keeps its time, so a video's
    lips move first and its words follow."""
    id, name = "audio.lag", "Lip-sync fail"
    # The phone cards show the first five words when they have no line of their own for an
    # effect (web/_src/shared.js shortCopy), so those five must make sense alone.
    description = "Every sound arrives too late: lips move first, words follow."
    category, group, tier = "audio", "audio-graph", 2
    params = {"delay_ms": Param(300, 1500, 800, "ms")}
    default_duration_ms = 30_000
    max_duration_ms = 60_000
    cooldown_ms = 30_000

    # The server waits 3 s for the agent's answer. All of start() up to a failure stays inside
    # START_BUDGET_S (the sink normally shows up in about 40 ms), and the cleanup after a failure
    # adds at most 2 x KILL_WAIT_S, so the answer always arrives in time.
    START_BUDGET_S = 1.8
    KILL_WAIT_S = 0.3                       # per signal; pipewire exits on SIGTERM in ~10 ms
    PACTL_TIMEOUT_S = 1.0                   # one pactl call, and never past the budget

    def __init__(self):
        self.proc: Optional[subprocess.Popen] = None
        self.user = None
        self.files: List[str] = []
        self.deadline: Optional[float] = None
        try:
            recover()                       # a previous agent may have died mid-effect
        except Exception:
            log.exception("could not check for an unclean exit")

    def _pactl(self, *args: str) -> str:
        timeout = self.PACTL_TIMEOUT_S
        if self.deadline is not None:
            timeout = min(timeout, self.deadline - time.monotonic())
            if timeout <= 0:
                raise RuntimeError("the sound server is too slow to answer")
        try:
            res = run_as(self.user, ["pactl", *args], timeout=timeout)
        except subprocess.TimeoutExpired:
            raise RuntimeError("the sound server does not answer (pactl %s)" % args[0]) from None
        if res.returncode != 0:
            raise RuntimeError("the sound server does not answer: "
                               + (res.stderr.strip() or res.stdout.strip() or f"pactl exit {res.returncode}")[:120])
        return res.stdout

    def _sinks(self) -> List[str]:
        return [line.split("\t")[1] for line in self._pactl("list", "short", "sinks").splitlines()
                if line.count("\t") >= 1]

    def _check_session(self) -> None:
        """Fail before starting anything where the filter could not work, with the reason."""
        if not shutil.which("pipewire"):
            raise RuntimeError("no sound on this desktop: PipeWire is not installed")
        if not shutil.which("pactl"):
            raise RuntimeError("no sound tools on this desktop: pactl is not installed "
                               "(apt-get install pulseaudio-utils)")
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
        self.deadline = time.monotonic() + self.START_BUDGET_S
        try:
            await self._start(params)
        finally:
            self.deadline = None

    async def _start(self, params: Dict[str, int]):
        await asyncio.to_thread(recover, self.KILL_WAIT_S)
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
            while True:
                if self.proc.poll() is not None:
                    raise RuntimeError("the delay filter exited: " + self._log_tail())
                if time.monotonic() > self.deadline - 0.1:     # leave the last look 0.1 s
                    raise RuntimeError("the delay filter did not appear: " + self._log_tail())
                if SINK in await asyncio.to_thread(self._sinks):
                    break
                await asyncio.sleep(0.05)
            log.info("every sound now %d ms late", delay_ms)
        except Exception:
            await self.stop()
            raise

    async def stop(self):
        proc, self.proc = self.proc, None
        if proc is not None:
            await asyncio.to_thread(kill_group, proc, self.KILL_WAIT_S)
        for path in self.files:
            try:
                os.unlink(path)
            except OSError:
                pass
        self.files = []
