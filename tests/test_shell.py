#!/usr/bin/env python3
"""Checks for the shell trolls (agent/oos_agent/effects/shell.py and shellhook.bash).

Needs only bash: each check drives a real interactive bash through a pseudo-terminal, with the
hook sourced and the flags in a private directory, so it runs anywhere (tools/mvp test runs it in
the browser desktop container) and never touches a real shell or /tmp/oos-shell.
"""
import asyncio
import os
import pty
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, "/opt/oos/agent")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "agent"))
from oos_agent.effects import shell  # noqa: E402

results = []
ANSI = re.compile(r"\x1b\[[0-9;?]*[a-zA-Z]")


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<60} {detail}", flush=True)


class Bash:
    """An interactive bash on a pty, with the hook sourced."""

    def __init__(self, flags, cwd):
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.chdir(cwd)
            os.environ.update(PS1="$ ", OOS_SHELL_FLAGS=flags, HOME=cwd)
            os.execvp("bash", ["bash", "--norc", "--noprofile", "-i"])
        self.drain(0.5)
        self.send(f"source {shell.HOOK}")

    def drain(self, t=0.3):
        out, end = b"", time.time() + t
        while time.time() < end:
            r, _, _ = select.select([self.fd], [], [], 0.03)
            if r:
                try:
                    out += os.read(self.fd, 65536)
                except OSError:
                    break
        return ANSI.sub("", out.decode(errors="replace")).replace("\r", "")

    def send(self, line, t=0.25):
        os.write(self.fd, (line + "\n").encode())
        return self.drain(t)

    def close(self):
        os.write(self.fd, b"exit\n")
        self.drain(0.2)
        os.waitpid(self.pid, 0)


async def main():
    if not shutil.which("bash"):
        print("SKIP  no bash here")
        return
    root = tempfile.mkdtemp(prefix="oos-shell-test-")
    flags = os.path.join(root, "flags")
    tree = os.path.join(root, "home")
    for d in ("a/b1", "a/b2", "a/b3", "a/.hidden"):
        os.makedirs(os.path.join(tree, d))

    duck, cd = shell.DuckShell(flags), shell.CdDrift(flags)
    m = duck.manifest()
    check("manifest: ids, names, operator only", (duck.id, cd.id) == ("shell.duck", "shell.cd_drift")
          and m["unlock_after"] == shell.OPERATOR_ONLY and cd.manifest()["unlock_after"] == shell.OPERATOR_ONLY)
    check("manifest: ambient in rounds", m["ambient"] == "round" and cd.manifest()["ambient"] == "round")
    check("manifest: may stay on for 10 min", m["max_duration_ms"] == 600_000)

    sh = Bash(flags, tree)
    out = "".join(sh.send(f"echo ran{i}") for i in range(10))
    check("off: every command runs", all(f"\nran{i}\n" in out for i in range(10)) and "quack" not in out)
    out = sh.send(f"cd {tree}/a; pwd; cd - >/dev/null; pwd")
    check("off: cd lands exactly, cd - comes back", f"\n{tree}/a\n{tree}\n" in out, out.strip()[-80:])

    # -- duck ------------------------------------------------------------------------------
    await duck.start({})
    check("start writes the flag with the agent's pid", open(os.path.join(flags, "duck")).read().strip()
          == str(os.getpid()))
    check("the flag is readable by the desktop user", os.stat(os.path.join(flags, "duck")).st_mode & 0o004)
    sh.send("")                                          # a prompt, so the hook sees the flag
    ran = ducks = half = 0
    for i in range(40):
        out = sh.send(f"echo a{i}; echo b{i}")
        a, b = f"\na{i}\n" in out, f"\nb{i}\n" in out
        ran += a and b
        ducks += "quack" in out
        half += a != b
    check("duck: some lines are eaten by a duck", ducks >= 8, f"{ducks}/40")
    check("duck: some lines still run", ran >= 8, f"{ran}/40")
    check("duck: a line is eaten whole or runs whole", half == 0 and ran + ducks == 40, f"half={half}")
    os.write(sh.fd, b"complete -W alphabet foo\n")
    sh.drain(0.3)
    quacks = 0
    for _ in range(8):
        os.write(sh.fd, b"foo al\t")
        quacks += sh.drain(0.3).count("quack")
        os.write(sh.fd, b"\x15")                         # Ctrl+U clears the line
        sh.drain(0.1)
    check("duck: Tab completion never quacks", quacks == 0, str(quacks))

    await duck.stop()
    check("stop removes the flag", not os.path.exists(os.path.join(flags, "duck")))
    sh.send("")
    out = "".join(sh.send(f"echo r{i}") for i in range(10))
    check("stop: every command runs again", all(f"\nr{i}\n" in out for i in range(10)) and "quack" not in out)
    out = sh.send("trap -p DEBUG; shopt extdebug")
    check("stop: the DEBUG trap and extdebug are gone", "trap --" not in out and re.search(r"extdebug\s+off", out),
          out.strip()[-60:])
    await duck.stop()
    check("stop twice is safe", True)

    # A dead agent's flag: the hook checks the pid is alive.
    sleeper = subprocess.Popen(["sleep", "60"])
    os.makedirs(flags, exist_ok=True)
    with open(os.path.join(flags, "duck"), "w") as fh:
        fh.write(f"{sleeper.pid}\n")
    sh.send("")
    alive = sum("quack" in sh.send(f"echo z{i}") for i in range(20))
    sleeper.kill()
    sleeper.wait()
    sh.send("")
    dead = "".join(sh.send(f"echo y{i}") for i in range(10))
    check("dead agent: its duck stops at the next prompt", alive > 0 and "quack" not in dead
          and all(f"\ny{i}\n" in dead for i in range(10)), f"quacks while alive {alive}")
    shell.sweep(flags)
    check("sweep removes a dead agent's flag", not os.path.exists(os.path.join(flags, "duck")))

    # -- cd drift --------------------------------------------------------------------------
    await cd.start({})
    sh.send("")
    seen = {}
    for _ in range(45):
        out = sh.send(f"cd {tree}/a; pwd; echo old=$OLDPWD; builtin cd {tree}")
        lines = [ln for ln in out.split("\n") if ln.startswith("/")]
        if lines:
            seen[lines[0]] = seen.get(lines[0], 0) + 1
        if f"\nold={tree}\n" not in out:
            seen["OLDPWD wrong"] = seen.get("OLDPWD wrong", 0) + 1
    want = {f"{tree}/a", tree, f"{tree}/a/b1", f"{tree}/a/b2", f"{tree}/a/b3"}
    check("cd drift: lands at the target, its parent and its children", {tree, f"{tree}/a"} <= set(seen)
          and any(k.startswith(f"{tree}/a/b") for k in seen), str(sorted(seen.items())))
    check("cd drift: never anywhere else (not hidden dirs); cd - goes back where you were", set(seen) <= want, str(set(seen) - want))
    out = sh.send("cd /nonexistent-oos; echo status=$?")
    check("cd drift: a cd that fails still fails", "status=1" in out and "No such file" in out)
    await cd.stop()
    sh.send("")
    out = "".join(sh.send(f"cd {tree}/a; pwd; builtin cd {tree}") for _ in range(8))
    check("stop: cd lands exactly again", out.count(f"\n{tree}/a\n") == 8)

    # -- the flag directory ----------------------------------------------------------------
    os.chmod(flags, 0o777)
    await cd.start({})
    check("start makes the flag directory 0755", os.stat(flags).st_mode & 0o777 == 0o755)
    await cd.stop()
    check("hook_installed: false where bash.bashrc does not source it",
          not shell.hook_installed(os.path.join(root, "no-such-bashrc")))
    rc = os.path.join(root, "bash.bashrc")
    with open(rc, "w") as fh:
        fh.write(f". {shell.HOOK}\n")
    check("hook_installed: true where it does", shell.hook_installed(rc))

    sh.close()
    shutil.rmtree(root)


asyncio.run(main())
print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)
