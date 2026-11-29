"""Shell trolls. Owner: Effects 1 (Kkabir).

They live in the volunteer's own bash, through agent/oos_agent/shellhook.bash, which every
interactive bash on the desktop sources (one line in /etc/bash.bashrc, from the images). The hook
is inert until the agent writes a troll's flag file, /tmp/oos-shell/<name>, holding the agent's
pid. So:
  * start() writes the flag and stop() removes it: an exact undo, from the next prompt on;
  * a dead agent's trolls stop by themselves, because the hook checks the pid is alive;
  * nothing is typed into a terminal and nothing runs that the volunteer did not type (the duck
    only skips a command line; cd drift only changes where cd lands).
Shells opened before the hook was installed are untouched; tools/demo reset opens a fresh one.

Both are always on (manifest ambient "always"), never sold, and invisible to the room.
"""
from __future__ import annotations

import logging
import os
import stat

from ..core import Effect

log = logging.getLogger("oos.shell")

FLAGS = "/tmp/oos-shell"
HOOK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "shellhook.bash")
BASHRC = "/etc/bash.bashrc"
OPERATOR_ONLY = 999             # manifest unlock_after: phones never see it (see network.py)


def hook_installed(bashrc: str = BASHRC) -> bool:
    """True when interactive bash sources the hook on this desktop."""
    try:
        with open(bashrc) as fh:
            return "shellhook.bash" in fh.read() and os.path.isfile(HOOK)
    except OSError:
        return False


def _flag_dir(flags: str) -> str:
    """The flag directory, made world-readable by us. Refuses one that someone else owns."""
    try:
        os.mkdir(flags, 0o755)
    except FileExistsError:
        pass
    st = os.lstat(flags)
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.geteuid():
        raise RuntimeError(f"{flags} is not a directory of ours; not using it")
    os.chmod(flags, 0o755)
    return flags


def sweep(flags: str = FLAGS) -> None:
    """Remove flags a dead agent left behind (they are already inert: the pid is gone)."""
    try:
        names = os.listdir(flags)
    except OSError:
        return
    for name in names:
        path = os.path.join(flags, name)
        try:
            with open(path) as fh:
                pid = fh.read().strip()
            if not (pid.isdigit() and os.path.isdir(f"/proc/{pid}")) or int(pid) == os.getpid():
                os.unlink(path)
        except OSError:
            pass


class ShellTroll(Effect):
    flag = ""
    category, tier = "terminal", 1
    default_duration_ms = 120_000
    max_duration_ms = 600_000           # meant to stay on; a round's 10 min cap is the same
    cooldown_ms = 5_000
    unlock_after = OPERATOR_ONLY
    # Always on, round or not, and invisible to the room: the server keeps it on whenever the agent is
    # online and the game isn't held (contract/protocol.md, ambient "always"). STOP ALL, panic and the
    # dead-man clear it until Resume. unlock_after also keeps it off any phone's menu.
    ambient = "always"

    def __init__(self, flags: str = FLAGS):
        self.flags = flags
        try:
            path = os.path.join(flags, self.flag)
            with open(path) as fh:
                if fh.read().strip() == str(os.getpid()):
                    os.unlink(path)
        except OSError:
            pass

    async def start(self, params):
        path = os.path.join(_flag_dir(self.flags), self.flag)
        tmp = f"{path}.{os.getpid()}.tmp"
        with open(tmp, "w") as fh:
            fh.write(f"{os.getpid()}\n")
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)                       # the hook never sees a half-written flag

    async def stop(self):
        try:
            os.unlink(os.path.join(self.flags, self.flag))
        except FileNotFoundError:
            pass

    def manifest(self) -> dict:
        return {**super().manifest(), "unlock_after": self.unlock_after, "ambient": self.ambient}


class CdDrift(ShellTroll):
    """Every cd lands where asked, or in that directory's parent, or in one of its children."""
    id, name, flag = "shell.cd_drift", "Wandering cd", "cd"
    description = "cd takes you near where you asked: maybe there, maybe one up, maybe one down."


class DuckShell(ShellTroll):
    """Half of all command lines print a duck instead of running."""
    id, name, flag = "shell.duck", "Duck in the shell", "duck"
    description = "Half the commands typed in the terminal are eaten by a duck."


def effects() -> list:
    """The shell trolls, where interactive bash sources the hook (both VMs and the browser
    desktop, once their images carry the /etc/bash.bashrc line)."""
    if not hook_installed():
        log.info("shell trolls not offered: %s does not source shellhook.bash", BASHRC)
        return []
    sweep()
    return [CdDrift(), DuckShell()]
