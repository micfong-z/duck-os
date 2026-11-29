#!/usr/bin/env python3
"""Checks on the repair a starting agent makes after one that died uncleanly: the stuttering app's
note (agent/oos_agent/effects/system.py). Needs Linux (/proc), no desktop:

    in the container: python3 /opt/oos/tests/test_repair.py      (tools/mvp test runs it)

e2e_agent_restart.py checks the whole thing on the desktop, with a real SIGKILL.
"""
import os
import signal
import subprocess
import sys
import tempfile
import time

from oos_agent.effects import system
from oos_agent.effects.system import AppStutter

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<62} {detail}", flush=True)


def state(pid):
    with open(f"/proc/{pid}/stat") as fh:
        return fh.read().rsplit(")", 1)[1].split()[0]


def stopped_sleeper():
    proc = subprocess.Popen(["sleep", "60"])
    os.kill(proc.pid, signal.SIGSTOP)
    for _ in range(50):
        if state(proc.pid) == "T":
            break
        time.sleep(0.01)
    return proc


if not os.path.isdir("/proc/self"):
    print("SKIP  needs /proc (run it in the container)")
    sys.exit(0)

system.STOPPED_NOTE = os.path.join(tempfile.mkdtemp(prefix="oos-test-"), "stopped")
procs = []
try:
    # The agent stops an app and dies: the next agent resumes exactly that app.
    app = subprocess.Popen(["sleep", "60"])
    procs.append(app)
    fx = AppStutter()
    fx._note(app.pid)
    os.kill(app.pid, signal.SIGSTOP)
    time.sleep(0.05)
    check("an app stopped by the stutter is noted", os.path.exists(system.STOPPED_NOTE) and state(app.pid) == "T")
    AppStutter()                                        # the next agent starts
    time.sleep(0.05)
    check("the next agent resumes it", state(app.pid) != "T", state(app.pid))
    check("and drops the note", not os.path.exists(system.STOPPED_NOTE))

    # A clean resume clears the note, so nothing is touched later.
    fx._note(app.pid)
    os.kill(app.pid, signal.SIGSTOP)
    fx._cont(app.pid)
    check("a clean resume drops the note", not os.path.exists(system.STOPPED_NOTE) and state(app.pid) != "T")

    # Only the noted process: never one the volunteer stopped (Ctrl+Z), never a reused pid.
    theirs = stopped_sleeper()
    procs.append(theirs)
    AppStutter()
    check("a stopped job of the volunteer's, not noted, stays stopped", state(theirs.pid) == "T")
    with open(system.STOPPED_NOTE, "w") as fh:
        fh.write(f"{theirs.pid} 1\n")                   # same pid, another process's start time
    AppStutter()
    check("a noted pid now used by another process is left alone", state(theirs.pid) == "T")
    check("and the stale note is dropped", not os.path.exists(system.STOPPED_NOTE))
    with open(system.STOPPED_NOTE, "w") as fh:
        fh.write("garbage")
    AppStutter()
    check("a broken note does no harm", state(theirs.pid) == "T")
finally:
    for proc in procs:
        try:
            os.kill(proc.pid, signal.SIGCONT)
            proc.kill()
        except OSError:
            pass

print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if results and all(results) else 1)
