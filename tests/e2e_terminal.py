#!/usr/bin/env python3
"""Checks for the terminal effects (agent/oos_agent/effects/terminal.py). Runs inside the desktop
container under tools/mvp test, like e2e.py, and reuses its helpers.

The test opens two terminals of its own (pseudo-terminals with an interactive bash as the desktop
user) and reads exactly what reaches their screens:
  * one sits at its prompt: it must get the scare, on the alternate screen, and get its own
    screen back when the effect stops;
  * one is busy running a command: it must get nothing.
A few seconds after the deletes the whole screen "crashes" into a kernel panic, fakes a restart
(BIOS, GRUB, boot lines, login) and comes back by itself. Only then does it say "jk we got you",
in a terminal that pops up and closes again.
It also crops the desktop's own terminal off the screen before, during and after, reads the
pointer pixels a VNC viewer gets, and checks that a file the scare "removes" is still there.
"""
import asyncio
import fcntl
import hashlib
import os
import pty
import pwd
import select
import socket
import subprocess
import sys
import termios
import time

sys.path.insert(0, "/opt/oos/tests")
from e2e import ENV, GNOME, Rfb, check, find_window, keylog_window, operator, results, tap  # noqa: E402

ENTER_ALT, LEAVE_ALT = b"\x1b[?1049h", b"\x1b[?1049l"
TERMINAL = (540, 415, 700, 260)          # inside the desktop's terminal window, default layout
SENTINEL = "/home/demo/oos-sentinel.txt"
HAND = (200, 650)                         # empty black desktop in the default layout
FRESH = f"Terminal - demo@{socket.gethostname()}: ~"   # the window the effect opens for the scare
DESK = "^Terminal - demo@.*: /$"                         # the desktop's own terminal (started in /)
if GNOME:                                                # gnome-terminal's titles; it starts in ~
    FRESH = f"demo@{socket.gethostname()}: ~"
    DESK = "^demo@.*: ~$"


def x(*argv):
    return subprocess.run(argv, env=ENV, capture_output=True, text=True).stdout.strip()


def scare_pids():
    """GNOME: the scare's own terminal server (docs/GNOME.md). Its title there is the same as the
    volunteer's own terminal's, so its windows are told apart by which server they belong to."""
    return subprocess.run(["pgrep", "-u", "demo", "-f", "^/usr/libexec/gnome-terminal-server --app-id org.outofsync.Scare$"],
                          capture_output=True, text=True).stdout.split()


def fresh_windows():
    found = [w for w in x("xdotool", "search", "--name", "^" + FRESH.replace(".", "\\.") + "$").split() if w]
    if GNOME:
        pids = scare_pids()
        return [w for w in found if x("xdotool", "getwindowpid", w) in pids]
    return found


def front_name():
    if GNOME and x("xdotool", "getactivewindow", "getwindowpid") not in scare_pids():
        return "(not the scare's) " + x("xdotool", "getactivewindow", "getwindowname")
    return x("xdotool", "getactivewindow", "getwindowname")


def wait_for(predicate, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.1)
    return False


def crop(x0, y0, w, h):
    rgb = subprocess.run(["import", "-window", "root", "-crop", f"{w}x{h}+{x0}+{y0}", "rgb:-"],
                         env=ENV, capture_output=True).stdout
    return hashlib.sha1(rgb).hexdigest() if rgb else ""


def shell(cwd):
    """An interactive bash as the desktop user on a fresh pseudo-terminal. Returns (master fd, proc)."""
    demo = pwd.getpwnam("demo")
    master, slave = pty.openpty()
    os.fchown(slave, demo.pw_uid, -1)

    def child():
        os.setsid()
        fcntl.ioctl(0, termios.TIOCSCTTY, 0)

    proc = subprocess.Popen(["runuser", "-u", "demo", "--", "env", "PS1=$ ", "bash", "--norc", "-i"],
                            stdin=slave, stdout=slave, stderr=slave, cwd=cwd, preexec_fn=child,
                            close_fds=True)
    os.close(slave)
    os.set_blocking(master, False)
    return master, proc


def drain_until(fd, needle, seconds):
    """Read until needle has arrived (or the time is up). Returns everything read."""
    out, end = b"", time.monotonic() + seconds
    while time.monotonic() < end and needle not in out:
        out += drain(fd, 0.1)
    return out


def drain(fd, seconds):
    out, end = b"", time.monotonic() + seconds
    while time.monotonic() < end:
        if select.select([fd], [], [], 0.05)[0]:
            try:
                out += os.read(fd, 65536)
            except (BlockingIOError, OSError):
                pass
    return out


async def run():
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    check("agent offers the fake rm", bool(snap) and any(m["effect"] == "terminal.fake_rm" for m in snap["menu"]))
    if not snap:
        return
    if snap["room"]["held"]:
        await op.call(t="op.resume")
    await op.call(t="op.reset_round")
    await op.clear()

    # A just-started session is still opening its windows (the desktop's own terminal among them):
    # let it settle, or a late window takes focus and changes what the terminal looks like.
    wait_for(lambda: x("xdotool", "search", "--class", "gnome-terminal" if GNOME else "xfce4-terminal") != "", 30)
    time.sleep(3)
    with open(SENTINEL, "w") as fh:
        fh.write("still here\n")
    idle, idle_proc = shell("/tmp")
    busy, busy_proc = shell("/tmp")
    rfb = Rfb()
    rfb.pointer(*HAND)

    def pointer_lit():
        return rfb.lit_pixels(HAND[0] - 2, HAND[1] - 2)[0]

    pointer_back = pointer_lit                  # the real pointer is drawn at the hand
    if GNOME:
        # GNOME's wallpaper is lit, not black, so "lit" alone says nothing there: count the pixels
        # that differ from the same spot read with the pointer parked elsewhere. (Hidden is still
        # pointer_lit() == 0: the crash and restart pictures are black.)
        rfb.pointer(640, 700)
        time.sleep(0.4)
        rfb.lit_pixels(HAND[0] - 2, HAND[1] - 2)
        wallpaper = rfb.last
        rfb.pointer(*HAND)
        time.sleep(0.4)

        def pointer_back():                     # noqa: F811
            return rfb.changed_pixels(HAND[0] - 2, HAND[1] - 2, wallpaper)[0]
    try:
        keylog_window()                           # keys typed by the test land here
        drain(idle, 1.0)
        os.write(busy, b"sleep 600\n")            # the shell now waits on a foreground command (for the
                                                  # whole test: three scares outlast 60 s; cleanup kills it)
        drain(busy, 1.0)
        keylog_window()                           # again: a just-started session's terminal can take focus
        home = front_name()
        before = crop(*TERMINAL)

        check("fire rm -rf /", await op.call(t="op.fire", effect="terminal.fake_rm", ttl_ms=50000) == "ok")
        time.sleep(3)
        during = crop(*TERMINAL)
        seen = drain_until(idle, b"cannot remove", 12)
        errored = time.monotonic()
        check("idle terminal: switched to the alternate screen", ENTER_ALT in seen)
        check("idle terminal: the command is typed out", b"rm -rf / --no-preserve-root" in seen)
        check("idle terminal: files are 'removed'", seen.count(b"removed '") > 50, f"{seen.count(b'removed ')} lines")
        check("idle terminal: the fake prompt has the shell's real directory", b":\x1b[01;34m/tmp\x1b[00m$ " in seen)
        check("idle terminal: the deletes end on an error", b"cannot remove" in seen)
        check("busy terminal: left alone", drain(busy, 0.2) == b"")
        check("desktop terminal: shows the scare", before and during and before != during)
        check("fresh terminal: opened, in front", len(fresh_windows()) == 1 and front_name() == FRESH,
              f"{len(fresh_windows())} open, front is {front_name()!r}")

        crashed = wait_for(lambda: find_window("oos-picture") != "", 8)
        pause = time.monotonic() - errored
        check("pause: the crash comes a few seconds after the deletes", crashed and 2.5 <= pause <= 5.0, f"{pause:.1f} s")
        seen += drain(idle, 0.2)
        check("no joke before the crash", b"jk we got you" not in seen)
        check("crash: a full-screen panic layer appears", crashed)
        time.sleep(0.3)
        check("crash: the real pointer is hidden", pointer_lit() == 0, f"{pointer_lit()} lit pixels at the hand")
        seen = drain(idle, 0.2)
        check("crash: the terminals are still on the scare", LEAVE_ALT not in seen)
        shown = time.monotonic()
        time.sleep(12)                                  # well into the fake restart
        x0, y0, w, h = TERMINAL
        check("restart: still covered, terminals still on the scare",   # (retried: pictures are swapped)
              wait_for(lambda: find_window("oos-picture") != "", 1)
              and LEAVE_ALT not in drain(idle, 0.2))
        check("restart: the pointer is still hidden", pointer_lit() == 0, f"{pointer_lit()} lit pixels at the hand")
        dt, sym = tap(rfb, "q", timeout=1.0)
        check("restart: keys are ignored", sym is None, f"{sym!r} arrived" if sym else "nothing arrived")
        # The restart's last step gives the terminals their screens back; wait for that, not for the
        # window search (pictures are swapped as the restart runs, which can briefly fool it).
        seen += drain_until(idle, LEAVE_ALT, 25)
        lasted = time.monotonic() - shown
        check("reboot: the restart ends by itself", wait_for(lambda: find_window("oos-picture") == "", 3))
        check("crash and restart: on screen 18 to 30 s", 18 <= lasted <= 30, f"{lasted + 0.3:.1f} s")
        time.sleep(0.2)                                 # the reboot has 1.5 s of calm: check quickly
        rebooted = time.monotonic()
        back = crop(*TERMINAL)
        lit, windows, focused = pointer_back(), fresh_windows(), front_name()
        dt, sym = tap(rfb, "w", timeout=0.6)
        check("reboot: keys arrive again", sym == "w" and dt is not None and dt < 0.3, f"{sym!r}")
        check("reboot: idle terminal gets its own screen back", LEAVE_ALT in seen)
        check("reboot: the fresh terminal is closed", windows == [], f"{len(windows)} open")
        check("reboot: the keyboard is back where it was", focused == home, focused)
        check("reboot: the real pointer is back", lit > 10, f"{lit} lit pixels")
        check("reboot: desktop terminal looks exactly as before", back == before)
        check("reboot: all that within the calm", time.monotonic() - rebooted < 1.4,
              f"{time.monotonic() - rebooted:.1f} s")

        # Only now the joke: a terminal pops up in front, says it, and closes again.
        front = ""
        joke = drain_until(idle, b"jk we got you", 6)
        later = time.monotonic() - rebooted
        if wait_for(lambda: front_name() == FRESH, 3):
            front = FRESH
        check("joke: 'jk we got you' after the reboot", b"jk we got you" in joke, f"{later:.1f} s after")
        check("joke: on the idle terminal's alternate screen", ENTER_ALT in joke)
        check("joke: a terminal pops up in front", front == FRESH, front_name())
        joke += drain_until(idle, LEAVE_ALT, 8)
        check("joke: then it closes", LEAVE_ALT in joke and wait_for(lambda: fresh_windows() == [], 3))
        time.sleep(0.3)
        check("joke: the keyboard goes back where it was", front_name() == home, front_name())
        check("after the joke: desktop terminal looks exactly as before", crop(*TERMINAL) == before)
        try:                                            # the long screen watch above never read the
            await op.close()                            # socket, so the server may have dropped it
        except Exception:
            pass
        op = await operator()
        snap = await op.until(lambda s: not any(a["effect"] == "terminal.fake_rm" for a in s["active"]), 5)
        check("once the joke is over, the effect ends by itself", snap is not None)
        await op.clear()

        # Stopped in the middle of the crash: everything must come back at once.
        await op.call(t="op.reset_round")
        drain(idle, 0.3)
        check("fire again", await op.call(t="op.fire", effect="terminal.fake_rm", ttl_ms=50000) == "ok")
        check("crash again", wait_for(lambda: find_window("oos-picture") != "", 15))
        await op.clear()
        time.sleep(0.5)
        check("stop mid-crash: the panic layer is gone", find_window("oos-picture") == "")
        check("stop mid-crash: idle terminal gets its own screen back", LEAVE_ALT in drain(idle, 0.5))
        check("stop mid-crash: the real pointer is back", pointer_back() > 10, f"{pointer_back()} lit pixels")
        check("stop mid-crash: desktop terminal looks exactly as before", crop(*TERMINAL) == before)
        check("stop mid-crash: the fresh terminal is closed", wait_for(lambda: fresh_windows() == [], 3))

        os.write(idle, b"echo alive\n")
        check("undo: the idle shell still works", b"alive" in drain(idle, 1.0))

        # Every terminal busy: no idle shell anywhere. It must still land, in front.
        idle_proc.kill()
        desk = x("xdotool", "search", "--name", DESK).split()
        if desk:
            x("xdotool", "windowactivate", "--sync", desk[-1])
            x("xdotool", "type", "--delay", "20", "sleep 120")
            x("xdotool", "key", "Return")
            time.sleep(0.8)
        await op.call(t="op.reset_round")
        drain(busy, 0.2)
        check("all busy: it still fires", await op.call(t="op.fire", effect="terminal.fake_rm", ttl_ms=50000) == "ok")
        check("all busy: the fresh terminal is in front", wait_for(lambda: front_name() == FRESH, 6), front_name())
        time.sleep(1.5)
        check("all busy: busy terminals are left alone", drain(busy, 0.2) == b"")
        await op.clear()
        check("all busy: the fresh terminal closes on stop", wait_for(lambda: fresh_windows() == [], 3))
        if desk:
            x("xdotool", "windowactivate", "--sync", desk[-1])
            x("xdotool", "key", "ctrl+c")

        check("nothing was deleted", os.path.exists(SENTINEL) and os.path.exists("/usr/bin/bash"))
    finally:
        for proc in (idle_proc, busy_proc):
            proc.kill()
        subprocess.run(["pkill", "-u", "demo", "-x", "sleep"])
        subprocess.run(["pkill", "-f", "tests/keylog.py"])
        os.remove(SENTINEL)
        await op.clear()
        await op.close()


if __name__ == "__main__":
    asyncio.run(run())
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
