#!/usr/bin/env python3
"""An agent that dies uncleanly (SIGKILL, the OOM killer) must not leave the desktop broken for the
next demo: the agent that comes back repairs what the dead one held. Runs inside the desktop
container under tools/mvp test, like e2e.py, and reuses its helpers. The container's supervisor
(docker/oos-desktop) restarts the agent within a second, as systemd does in the VM.

  * Stuttering app: the agent is killed while the notes app is stopped; the new agent resumes it.
  * rm -rf: the agent is killed mid-scare; the scare's terminal closes, an idle terminal of the
    volunteer's gets its own screen back, and the desktop's own terminal is left alone.
  * A scare terminal left by an agent that could not take it down with it (not the agent's child
    at all) is closed when the next agent starts.
Whatever happens, the test resumes and closes what it made, so a failure here never spills over.
"""
import asyncio
import os
import signal
import subprocess
import sys
import time

sys.path.insert(0, "/opt/oos/tests")
from e2e import GNOME, check, find_window, operator, results, x  # noqa: E402
from e2e_terminal import ENTER_ALT, LEAVE_ALT, drain, drain_until, shell, wait_for  # noqa: E402

AGENT = "python3 -m oos_agent"
SCARE = "^xfce4-terminal --disable-server .*exec sleep 86399$"     # the scare terminal's command line
TERMINAL = "xfce4-terminal"                                         # the desktop's own terminals (process name)
if GNOME:
    # GNOME (docs/GNOME.md): every gnome-terminal window belongs to a server process. The scare
    # runs in a server of its own, so its command line is what tells it from the volunteer's.
    GNOME_SERVER, GNOME_APP_ID = "/usr/libexec/gnome-terminal-server", "org.outofsync.Scare"
    SCARE = f"^{GNOME_SERVER} --app-id {GNOME_APP_ID}$"
    TERMINAL = "gnome-terminal-"                                    # gnome-terminal-server, as /proc cuts it


def pgrep(*args):
    return subprocess.run(["pgrep", *args], capture_output=True, text=True).stdout.split()


def state(pid):
    try:
        with open(f"/proc/{pid}/stat") as fh:
            return fh.read().rsplit(")", 1)[1].split()[0]
    except (OSError, IndexError):
        return ""


def scare_terminals():
    return pgrep("-u", "demo", "-f", SCARE)


def desk_terminals():
    """The volunteer's own terminals: every xfce4-terminal that is not a scare terminal."""
    return sorted(set(pgrep("-u", "demo", "-x", TERMINAL)) - set(scare_terminals()))


def shell_bus():
    """GNOME: the session's XDG_RUNTIME_DIR and bus address, as env words, read off the shell."""
    pid = (pgrep("-u", "demo", "-x", "gnome-shell") or [""])[0]
    raw = subprocess.run(["runuser", "-u", "demo", "--", "cat", f"/proc/{pid}/environ"], capture_output=True).stdout
    return [item.decode() for item in raw.split(b"\0")
            if item.startswith((b"XDG_RUNTIME_DIR=", b"DBUS_SESSION_BUS_ADDRESS="))]


def kill_agent():
    """SIGKILL the agent: none of its clean-up runs. Returns the pids it had."""
    old = pgrep("-f", AGENT)
    subprocess.run(["pkill", "-KILL", "-f", AGENT])
    return old


async def agent_back(op, old):
    """Wait for the supervisor's new agent to be running and connected."""
    if not wait_for(lambda: set(pgrep("-f", AGENT)) - set(old), 10):
        return False
    return await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 30) is not None


async def stutter(op):
    pad = find_window("notes.txt")
    pid = x("xdotool", "getwindowpid", pad) if pad else ""
    if not pid.isdigit():
        check("stutter: the notes app is open", False, "window not found")
        return
    x("xdotool", "windowactivate", "--sync", pad)
    time.sleep(0.3)
    try:
        check("stutter: fire it (long freezes)", await op.call(t="op.fire", effect="app.stutter", ttl_ms=20000,
                                                            params={"freeze_ms": 700, "run_ms": 200}) == "ok")
        frozen = wait_for(lambda: state(pid) == "T", 4)
        old = kill_agent() if frozen else []
        time.sleep(0.1)
        check("stutter: SIGKILL while the app is stopped leaves it stopped", frozen and state(pid) == "T",
              f"state {state(pid)!r}")
        check("stutter: the agent comes back", await agent_back(op, old))
        check("stutter: the new agent resumed the app", wait_for(lambda: state(pid) not in ("T", ""), 5),
              f"state {state(pid)!r}")
    finally:
        try:
            os.kill(int(pid), signal.SIGCONT)
        except OSError:
            pass
        await op.clear()


async def mid_scare(op):
    desk = desk_terminals()
    idle, idle_proc = shell("/tmp")
    try:
        drain(idle, 1.0)
        await op.call(t="op.reset_round")
        check("rm -rf: fire it", await op.call(t="op.fire", effect="terminal.fake_rm", ttl_ms=50000) == "ok")
        seen = drain_until(idle, b"removed '", 10)
        opened = wait_for(lambda: scare_terminals() != [], 5)
        check("rm -rf: mid-scare, its terminal is open and the idle one is on the scare",
              opened and ENTER_ALT in seen and b"removed '" in seen)
        old = kill_agent()
        check("rm -rf: the agent comes back", await agent_back(op, old))
        check("rm -rf: the scare's terminal is closed", wait_for(lambda: scare_terminals() == [], 5),
              f"{len(scare_terminals())} still open")
        seen = drain_until(idle, LEAVE_ALT, 5)
        check("rm -rf: the idle terminal gets its own screen back", LEAVE_ALT in seen)
        check("rm -rf: the desktop's own terminal is still open", desk and set(desk) <= set(desk_terminals()),
              f"{desk} then {desk_terminals()}")
    finally:
        idle_proc.kill()
        subprocess.run(["pkill", "-u", "demo", "-f", SCARE])
        await op.clear()


async def leftover(op):
    """A scare terminal that is not the agent's child, so nothing kills it with the agent: only the
    next agent's start can close it."""
    hold = ["sh", "-c", "stty -echo -icanon 2>/dev/null; exec sleep 86399"]
    quiet = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if GNOME:
        env = ["runuser", "-u", "demo", "--", "env", "DISPLAY=:1", "HOME=/home/demo", *shell_bus()]
        subprocess.Popen(env + [GNOME_SERVER, "--app-id", GNOME_APP_ID], start_new_session=True, **quiet)
        owned = env + ["gdbus", "call", "--session", "--dest", "org.freedesktop.DBus", "--object-path",
                       "/org/freedesktop/DBus", "--method", "org.freedesktop.DBus.NameHasOwner", GNOME_APP_ID]
        wait_for(lambda: "true" in subprocess.run(owned, capture_output=True, text=True).stdout, 8)
        subprocess.run(env + ["gnome-terminal", "--app-id", GNOME_APP_ID, "--title=oos-test leftover", "--", *hold],
                       timeout=10, **quiet)
    else:
        subprocess.Popen(["runuser", "-u", "demo", "--", "env", "DISPLAY=:1", "HOME=/home/demo",
                          "xfce4-terminal", "--disable-server", "--title=oos-test leftover", "--dynamic-title-mode=none",
                          "-x", *hold], start_new_session=True, **quiet)
    try:
        up = wait_for(lambda: scare_terminals() != [] and find_window("oos-test leftover") != "", 10)
        check("leftover: a stray scare terminal is open", up)
        old = kill_agent()
        check("leftover: the agent comes back", await agent_back(op, old))
        check("leftover: the new agent closed it", wait_for(lambda: scare_terminals() == [], 5),
              f"{len(scare_terminals())} still open")
    finally:
        subprocess.run(["pkill", "-u", "demo", "-f", SCARE])


async def run():
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    check("agent online", snap is not None)
    if not snap:
        return
    if snap["room"]["held"]:
        await op.call(t="op.resume")
    await op.call(t="op.reset_round")
    await op.clear()
    wait_for(lambda: desk_terminals() != [], 30)     # a just-started session is still opening its windows
    try:
        await stutter(op)
        await mid_scare(op)
        await leftover(op)
    finally:
        await op.until(lambda s: s["room"]["agent_online"], 20)
        await op.clear()
        await op.close()


if __name__ == "__main__":
    asyncio.run(run())
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
