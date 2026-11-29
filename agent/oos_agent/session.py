"""The desktop session the effects act on. Owner: Effects 2 (session level).

In the Docker desktop the agent runs as the desktop user. In the VM it runs as root (it must grab
the kernel's input devices), so anything that belongs to the session, such as a terminal window,
a compositor or a settings change, has to be started as the desktop user, with that user's
environment and session bus. This module answers who that user is and starts programs as them.
"""
from __future__ import annotations

import ctypes
import os
import pwd
import shutil
import signal
import subprocess
from typing import Dict, List, Optional

PR_SET_PDEATHSIG = 1


def desktop_user() -> Optional[pwd.struct_passwd]:
    """The agent's own user, or, when the agent runs as root (the VM), the desktop user, taken from
    who owns XAUTHORITY. None when root cannot tell: then nothing of root's is ever touched."""
    uid = os.getuid()
    if uid == 0:
        try:
            uid = os.stat(os.environ["XAUTHORITY"]).st_uid
        except (KeyError, OSError):
            return None
        if uid == 0:
            return None
    try:
        return pwd.getpwuid(uid)
    except KeyError:
        return None


_DESKTOP_ENV: Optional[str] = None      # set once a window manager has been seen; never guessed


def _runs(uid: int, names) -> bool:
    """Is a process with one of these names (as /proc/<pid>/comm shows them) running as uid?"""
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            if os.stat(f"/proc/{pid}").st_uid != uid:
                continue
            with open(f"/proc/{pid}/comm") as fh:
                if fh.read().strip() in names:
                    return True
        except OSError:
            continue
    return False


def desktop_env() -> str:
    """Which desktop the effects act on: "gnome" when the desktop user runs gnome-shell, else
    "xfce". The answer is kept once a window manager has been seen (gnome-shell or xfwm4). Until
    then (the agent can start before the session is up) every call looks again, and answers with
    OOS_DE if that is set, else by which of the two is installed ("xfce" when in doubt)."""
    global _DESKTOP_ENV
    if _DESKTOP_ENV is not None:
        return _DESKTOP_ENV
    user = desktop_user()
    if user is not None:
        if _runs(user.pw_uid, ("gnome-shell",)):
            _DESKTOP_ENV = "gnome"
            return _DESKTOP_ENV
        if _runs(user.pw_uid, ("xfwm4",)):
            _DESKTOP_ENV = "xfce"
            return _DESKTOP_ENV
    hint = os.environ.get("OOS_DE", "").strip().lower()
    if hint in ("gnome", "xfce"):
        return hint
    return "gnome" if shutil.which("gnome-shell") and not shutil.which("xfwm4") else "xfce"


def session_bus(user: pwd.struct_passwd) -> str:
    """The address of the user's session D-Bus (xfconf settings live behind it). Ours if we have
    one; else /run/user/<uid>/bus where systemd made it; else read off the user's window manager or
    session, whose environment carries it (a root agent may read it). "" when none is found."""
    if os.getuid() == user.pw_uid and os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        return os.environ["DBUS_SESSION_BUS_ADDRESS"]
    runtime = f"/run/user/{user.pw_uid}/bus"
    if os.path.exists(runtime):
        return f"unix:path={runtime}"
    for name in ("xfwm4", "xfce4-session", "xfce4-panel", "xfdesktop", "gnome-shell"):
        for pid in filter(str.isdigit, os.listdir("/proc")):
            try:
                if os.stat(f"/proc/{pid}").st_uid != user.pw_uid:
                    continue
                with open(f"/proc/{pid}/comm") as fh:
                    if fh.read().strip() != name:
                        continue
                with open(f"/proc/{pid}/environ", "rb") as fh:
                    for item in fh.read().split(b"\0"):
                        if item.startswith(b"DBUS_SESSION_BUS_ADDRESS="):
                            return item.split(b"=", 1)[1].decode()
            except OSError:
                continue
    return ""


def session_env(user: pwd.struct_passwd) -> Dict[str, str]:
    """A clean environment for a program run as the desktop user, on the agent's display."""
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": user.pw_dir,
           "USER": user.pw_name, "LOGNAME": user.pw_name, "SHELL": user.pw_shell}
    for key in ("DISPLAY", "XAUTHORITY", "LANG"):
        if os.environ.get(key):
            env[key] = os.environ[key]
    runtime = f"/run/user/{user.pw_uid}"
    if os.path.isdir(runtime):
        env["XDG_RUNTIME_DIR"] = runtime
    bus = session_bus(user)
    if bus:
        env["DBUS_SESSION_BUS_ADDRESS"] = bus
    return env


def demote(user: pwd.struct_passwd) -> None:
    """In a child process, when the agent is root: become the desktop user."""
    if os.getuid() == 0:
        os.setgid(user.pw_gid)
        os.initgroups(user.pw_name, user.pw_gid)
        os.setuid(user.pw_uid)


def _die_with_parent() -> None:
    """Ask the kernel to SIGTERM this child when the agent dies, however it dies. Set after
    demote(): changing user clears it."""
    try:
        ctypes.CDLL(None, use_errno=True).prctl(PR_SET_PDEATHSIG, signal.SIGTERM, 0, 0, 0)
    except (OSError, AttributeError):
        pass


def spawn(user: pwd.struct_passwd, argv: List[str], die_with_agent: bool = True,
          **kwargs) -> subprocess.Popen:
    """Start a program as the desktop user, in its own session (so it can be killed as a group).
    With die_with_agent, the kernel stops it if the agent dies without cleaning up."""
    def child():
        demote(user)
        if die_with_agent:
            _die_with_parent()
    kwargs.setdefault("stdin", subprocess.DEVNULL)
    kwargs.setdefault("stdout", subprocess.DEVNULL)
    kwargs.setdefault("stderr", subprocess.DEVNULL)
    return subprocess.Popen(argv, env=session_env(user), cwd=user.pw_dir, preexec_fn=child,
                            start_new_session=True, **kwargs)


def run_as(user: pwd.struct_passwd, argv: List[str], timeout: float = 5.0) -> subprocess.CompletedProcess:
    """Run a short command as the desktop user and wait for it."""
    return subprocess.run(argv, env=session_env(user), cwd=user.pw_dir, preexec_fn=lambda: demote(user),
                          capture_output=True, text=True, timeout=timeout)


def kill_group(proc: Optional[subprocess.Popen], wait_s: float = 1.0) -> None:
    """Stop a program started by spawn(), and everything it started: SIGTERM, then SIGKILL."""
    if proc is None:
        return
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proc.pid, sig)
        except OSError:
            break
        try:
            proc.wait(timeout=wait_s)
            break
        except subprocess.TimeoutExpired:
            continue
