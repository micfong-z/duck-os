#!/usr/bin/env python3
"""tools/demo's desktop half: put the volunteer's desktop back the way it was at the start.

Owner: Micfong's seat (assigned overnight, issue #71).

tools/demo pipes this file into whichever desktop holds the game and runs it there with
"python3 - ARGS": through docker exec for the browser desktop and the Docker VM, and over ssh
with sudo for the QEMU guest. Nothing is installed in the guest, so changing this file needs no
reprovisioning. It uses only the standard library and tools every desktop already has: wmctrl,
xdotool and xset, plus python3-gi for Mousepad's settings. On a GNOME desktop (docs/GNOME.md) the
notes are in gnome-text-editor and the terminal is gnome-terminal; it tells by which window manager
owns the session.

  mode=reset   close every app window except the panel and the desktop, put ~/notes.txt back,
               reopen the notes and one terminal where the desktop's start-up puts them, and
               focus the notes with the text cursor at the top. It FAILs if this desktop's agent
               is not the one connected to the game server (another desktop holds the game)
  mode=check   change nothing; report the session, the agent and the windows for tools/demo check

Other arguments are key=value words, so nothing needs quoting through ssh, sudo and sh:
notes=browser|vm picks the starting text, video=<base64 URL> also opens Firefox on that page
(http, https, or file:///path on this desktop), and port=8080 is the game server's port when the
agent's own OOS_SERVER can't be read, used to tell the agent's link apart from viewers.

It must run as root or as the desktop user. As root it first switches to the user who owns the
XFCE session, so everything it starts and every file it writes belongs to them. The last line it
prints is "RESULT <json>". The exit status is 0 only if the desktop really is as it should be.
"""
import base64
import glob
import json
import os
import pwd
import shutil
import signal
import subprocess
import sys
import time
import urllib.parse

# The starting text of ~/notes.txt on each desktop. Change these together with their sources.
NOTES = {
    # docker/Dockerfile (the browser desktop's image)
    "browser": "Type this sentence while the audience plays:\n\nthe quick brown fox jumps over the lazy dog\n\n",
    # vm/user-data, /usr/local/bin/oos-apps (both VM backends)
    "vm": "Type this sentence while the audience plays:\n\nthe quick brown fox jumps over the lazy dog\n",
}
# Where the desktop's start-up puts the terminal (docker/oos-desktop and vm/user-data's oos-apps).
TERMINAL = ["xfce4-terminal", "--geometry", "72x14+600+360"]

# The session itself. Its windows are never killed. The panel's and the desktop's own windows are
# left alone, and anything else they show (a settings dialog, a file manager window) is closed politely.
SESSION = {
    "xfce4-session", "xfwm4", "xfce4-panel", "xfdesktop", "xfsettingsd", "xfconfd", "wrapper-1.0",
    "wrapper-2.0", "Thunar", "thunar", "xfce4-notifyd", "xfce4-power-man", "xfce4-screensav",
    "Xtigervnc", "Xvnc", "Xorg", "dbus-daemon", "dbus-launch", "dbus-run-sessio", "at-spi-bus-laun",
    "at-spi2-registr", "dconf-service", "gvfsd", "polkit-gnome-au", "polkit-mate-aut", "lightdm",
    "systemd", "pipewire", "pipewire-pulse", "wireplumber", "pulseaudio",
}
KEEP_CLASSES = {"xfce4-panel", "xfdesktop"}         # the panel and the desktop (sticky windows)
SINGLE_INSTANCE = {"mousepad", "xfce4-terminal"}    # a leftover process would swallow the relaunch
SHELLS = {"bash", "sh", "dash", "zsh", "fish"}

# The same for a GNOME desktop (docs/GNOME.md), used only when gnome-shell owns the session
# (use_gnome() below). Process names are as /proc shows them, cut at 15 characters. The notes are
# in gnome-text-editor, the terminal is gnome-terminal (every window of it belongs to one
# gnome-terminal-server). The top bar and the background are the shell's own drawing, not windows.
GNOME = False
GNOME_TERMINAL = ["gnome-terminal", "--geometry", "72x14+600+360"]
GNOME_SESSION = {
    "gnome-shell", "gnome-session-b", "gnome-session-c", "mutter-x11-fram", "gjs", "gsd-xsettings",
    "ibus-daemon", "ibus-x11", "ibus-extension-", "xdg-desktop-por", "gnome-keyring-d", "dbus-broker",
    "dbus-broker-lau", "gnome-shell-cal", "evolution-alarm",
}
GNOME_KEEP_CLASSES = {"gnome-shell", "gjs", "ding"}         # desktop icons, if that extension is on
GNOME_SINGLE_INSTANCE = {"gnome-text-edit", "gnome-terminal-", "gnome-terminal"}


def use_gnome():
    """Switch this script to the GNOME desktop's names. Called once, before anything else looks."""
    global GNOME, TERMINAL, SESSION, KEEP_CLASSES, SINGLE_INSTANCE
    GNOME = True
    TERMINAL = GNOME_TERMINAL
    SESSION = SESSION | GNOME_SESSION
    KEEP_CLASSES = GNOME_KEEP_CLASSES
    SINGLE_INSTANCE = GNOME_SINGLE_INSTANCE

lines, problems = [], []


def say(text):
    lines.append(text)
    print("  " + text, flush=True)


def problem(text):
    problems.append(text)
    print("  FAIL  " + text, flush=True)


def arg_map(argv):
    out = {}
    for word in argv:
        key, _, value = word.partition("=")
        out[key] = value
    return out


# ---- processes ------------------------------------------------------------

def procs():
    """{pid: (uid, ppid, state, comm)} for every process we can see."""
    out = {}
    for name in os.listdir("/proc"):
        if not name.isdigit():
            continue
        try:
            with open(f"/proc/{name}/stat") as fh:
                stat = fh.read()
            uid = os.stat(f"/proc/{name}").st_uid
        except OSError:
            continue
        comm = stat[stat.index("(") + 1:stat.rindex(")")]
        fields = stat[stat.rindex(")") + 2:].split()
        out[int(name)] = (uid, int(fields[1]), fields[0], comm)
    return out


def cmdline(pid):
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as fh:
            return [part.decode(errors="replace") for part in fh.read().split(b"\0") if part]
    except OSError:
        return []


def agent_pids(table):
    """The game's agent ("python3 -m oos_agent"), wherever it runs and as whoever."""
    found = []
    for pid, (_, _, _, comm) in table.items():
        if not comm.startswith("python"):            # not the runuser or sudo wrapped around it
            continue
        argv = cmdline(pid)
        if any(argv[i] == "-m" and argv[i + 1] == "oos_agent" for i in range(len(argv) - 1)):
            found.append(pid)
    return found


def descendants(table, roots):
    children = {}
    for pid, (_, ppid, _, _) in table.items():
        children.setdefault(ppid, []).append(pid)
    out, todo = set(roots), list(roots)
    while todo:
        for child in children.get(todo.pop(), []):
            if child not in out:
                out.add(child)
                todo.append(child)
    return out


def alive(pid):
    try:
        with open(f"/proc/{pid}/stat") as fh:
            stat = fh.read()
        return stat[stat.rindex(")") + 2:].split()[0] not in ("Z", "X")
    except OSError:
        return False


def signal_all(pids, sig):
    for pid in pids:
        try:
            os.kill(pid, sig)
        except OSError:
            pass


def wait_gone(pids, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        pids = [p for p in pids if alive(p)]
        if not pids:
            return []
        time.sleep(0.05)
    return [p for p in pids if alive(p)]


def session_owner(table):
    """(pid, uid) of the window manager: whoever runs it owns the desktop."""
    for comm in ("xfwm4", "xfce4-session", "xfce4-panel", "gnome-shell"):
        for pid, (uid, _, _, name) in table.items():
            if name == comm and uid != 0:
                return pid, uid
    return None, None


def server_port(pid):
    """The port in the agent's own OOS_SERVER (ws://host:port/agent), or None if its environment
    can't be read (another user's, without CAP_SYS_PTRACE) or names none."""
    try:
        with open(f"/proc/{pid}/environ", "rb") as fh:
            items = fh.read().split(b"\0")
    except OSError:
        return None
    for item in items:
        if item.startswith(b"OOS_SERVER="):
            url = urllib.parse.urlsplit(item[len(b"OOS_SERVER="):].decode(errors="replace"))
            try:
                return url.port or (443 if url.scheme in ("wss", "https") else 80)
            except ValueError:
                return None
    return None


def agent_links(pids, ports, port):
    """{agent pid: ["ip:port", ...]} of its established TCP connections to the game server's port
    (its own OOS_SERVER's, from ports, else port), or None for a pid whose sockets we may not look
    at (another user's, without CAP_SYS_PTRACE)."""
    rows = {}
    for path in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            with open(path) as fh:
                next(fh)
                for line in fh:
                    f = line.split()
                    if f[3] == "01":                              # ESTABLISHED
                        rows[f[9]] = f[2]
        except OSError:
            pass
    out = {}
    for pid in pids:
        try:
            fds = os.listdir(f"/proc/{pid}/fd")
        except OSError:
            out[pid] = None
            continue
        peers, want = [], ports.get(pid) or port
        for fd in fds:
            try:
                target = os.readlink(f"/proc/{pid}/fd/{fd}")
            except OSError:
                continue
            if target.startswith("socket:[") and target[8:-1] in rows:
                peer = decode_addr(rows[target[8:-1]])
                if peer and peer.rsplit(":", 1)[1] == str(want):
                    peers.append(peer)
        out[pid] = peers
    return out


def decode_addr(hexaddr):
    ip, _, port = hexaddr.partition(":")
    try:
        if len(ip) == 8:
            quad = bytes.fromhex(ip)[::-1]
        elif len(ip) == 32 and ip[:24] in ("0000000000000000FFFF0000", "0000000000000000ffff0000"):
            quad = bytes.fromhex(ip[24:])[::-1]
        else:
            return f"[v6]:{int(port, 16)}"
        return ".".join(str(b) for b in quad) + f":{int(port, 16)}"
    except ValueError:
        return None


# ---- the X session ----------------------------------------------------------

class Desktop:
    def __init__(self, user, wm_pid):
        self.user = user
        self.home = user.pw_dir
        with open(f"/proc/{wm_pid}/environ", "rb") as fh:
            raw = fh.read().split(b"\0")
        env = {}
        for item in raw:
            key, sep, value = item.decode(errors="replace").partition("=")
            if sep and not key.startswith("OOS_") and key not in ("PWD", "OLDPWD", "SHLVL", "_"):
                env[key] = value
        env.update(HOME=self.home, USER=user.pw_name, LOGNAME=user.pw_name)
        if "DISPLAY" not in env:
            raise RuntimeError("the window manager has no DISPLAY")
        self.env = env

    def run(self, *argv, timeout=5.0):
        try:
            done = subprocess.run(argv, env=self.env, cwd=self.home, capture_output=True, text=True,
                                  timeout=timeout)
            return done.returncode, done.stdout
        except (OSError, subprocess.TimeoutExpired) as exc:
            return -1, str(exc)

    def launch(self, argv):
        """Detached, with every fd closed, so it outlives this script and an ssh session ends."""
        return subprocess.Popen(argv, env=self.env, cwd=self.home, stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                start_new_session=True, close_fds=True)

    def windows(self):
        """[{id, desk, pid, cls, title}] of every managed window (wmctrl -lpx)."""
        rc, out = self.run("wmctrl", "-lpx")
        for _ in range(5 if GNOME else 0):
            # GNOME: a window that has just been destroyed can stay in the shell's client list for
            # a moment (longer while the overview shows), and wmctrl then fails on it. Ask again.
            if rc == 0:
                break
            time.sleep(0.2)
            rc, out = self.run("wmctrl", "-lpx")
        if rc != 0:
            raise RuntimeError("wmctrl cannot list the windows: " + out.strip()[:200])
        found = []
        for line in out.splitlines():
            f = line.split(None, 5)
            if len(f) < 5 or not f[0].startswith("0x"):
                continue
            title = f[5] if len(f) > 5 else ""
            found.append({"id": int(f[0], 16), "desk": int(f[1]), "pid": int(f[2]),
                          "cls": f[3], "title": title})
        return found

    def active(self):
        rc, out = self.run("xdotool", "getactivewindow")
        return int(out.strip()) if rc == 0 and out.strip().isdigit() else 0

    def current_desktop(self):
        rc, out = self.run("xdotool", "get_desktop")
        return int(out.strip()) if rc == 0 and out.strip().isdigit() else -1

    def caps_lock(self):
        rc, out = self.run("xset", "q")
        for line in out.splitlines():
            if "Caps Lock:" in line:
                return line.split("Caps Lock:")[1].split()[0] == "on"
        return False

    def geometry(self, wid):
        rc, out = self.run("xdotool", "getwindowgeometry", "--shell", str(wid))
        vals = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
        try:
            return {k: int(vals[k]) for k in ("X", "Y", "WIDTH", "HEIGHT")}
        except (KeyError, ValueError):
            return None

    def workarea(self):
        rc, out = self.run("wmctrl", "-d")
        for line in out.splitlines():
            f = line.split()
            if len(f) > 1 and f[1] == "*" and "WA:" in f:
                i = f.index("WA:")
                x, y = (int(v) for v in f[i + 1].split(","))
                w, h = (int(v) for v in f[i + 2].split("x"))
                return x, y, w, h
        return 0, 0, 1280, 720


def instance(win):
    return win["cls"].split(".", 1)[0].lower()


def kept(win, protected):
    """The panel, the desktop, and anything of the agent's (it is stopped already; its windows
    are its own business)."""
    return (instance(win) in KEEP_CLASSES and win["desk"] == -1) or win["pid"] in protected


def is_notes(win):
    if GNOME:                       # WM_CLASS "gnome-text-editor", "gnome-text-editor"
        return "texteditor" in win["cls"].lower().replace("-", "") and "notes.txt" in win["title"]
    return instance(win) == "mousepad" and "notes.txt" in win["title"]


def is_terminal(win):
    if GNOME:                       # WM_CLASS "org.gnome.Terminal", "Gnome-terminal"
        return "gnome-terminal" in win["cls"].lower() or "org.gnome.terminal" in win["cls"].lower()
    return instance(win) == "xfce4-terminal"


def text_editor_data(d):
    """GNOME: where gnome-text-editor keeps its saved session and its drafts of unsaved text."""
    data = d.env.get("XDG_DATA_HOME") or os.path.join(d.home, ".local", "share")
    return os.path.join(data, "org.gnome.TextEditor")


def unsaved(d, win):
    """Do the notes have unsaved changes? Mousepad's title says so. gnome-text-editor only says so
    inside its header bar, but it keeps a draft of unsaved text on disk (from about 3 s after the
    change until it is saved or undone)."""
    if GNOME:
        return bool(glob.glob(os.path.join(text_editor_data(d), "drafts", "*")))
    return win["title"].startswith("*")


def is_firefox(win):
    return "firefox" in win["cls"].lower() or instance(win) == "navigator"


def wait_for(fn, timeout, step=0.1):
    deadline = time.monotonic() + timeout
    while True:
        value = fn()
        if value or time.monotonic() >= deadline:
            return value
        time.sleep(step)


# ---- the reset ---------------------------------------------------------------

def close_everything(d, table, protected, uid):
    """Kill the owner of every app window (a polite close would meet "save changes?"), plus any
    Mousepad, terminal or Firefox process left without a window."""
    stopped = [p for p, (u, _, st, _) in table.items() if u == uid and st == "T" and p not in protected]
    signal_all(stopped, signal.SIGCONT)                  # a frozen app cannot act on SIGTERM
    if stopped:
        say(f"resumed {len(stopped)} frozen process(es)")
    victims, polite, closed = set(), [], []
    for win in d.windows():
        if kept(win, protected):
            continue
        owner = table.get(win["pid"])
        if win["pid"] and owner and owner[0] == uid and owner[3] not in SESSION:
            victims.add(win["pid"])
        else:
            polite.append(win)
        closed.append(win["title"] or win["cls"])
    for pid, (u, _, _, comm) in table.items():
        if u == uid and pid not in protected and (comm in SINGLE_INSTANCE or comm.startswith("firefox")):
            victims.add(pid)
    for win in polite:
        d.run("wmctrl", "-ic", hex(win["id"]))
    signal_all(victims, signal.SIGTERM)
    left = wait_gone(list(victims), 2.0)
    if left:
        signal_all(left, signal.SIGKILL)
        left = wait_gone(left, 1.5)
    for pid in left:
        problem(f"process {pid} ({table.get(pid, ('', '', '', '?'))[3]}) would not exit")

    def rest():
        return [w for w in d.windows() if not kept(w, protected)]

    if not wait_for(lambda: not rest(), 2.0):
        for win in rest():
            if not win["pid"]:                           # no pid to kill: drop its X connection
                d.run("xdotool", "windowkill", str(win["id"]))
        if not wait_for(lambda: not rest(), 1.0):
            for win in rest():
                problem(f"window still open: {win['title'] or win['cls']}")
    say(f"closed {len(closed)} window(s)" + (": " + ", ".join(sorted(set(closed)))[:300] if closed else ""))
    return closed


GSETTINGS_RESET = r"""
import sys
from gi.repository import Gio
source = Gio.SettingsSchemaSource.get_default()
names = [n for n in source.list_schemas(True)[0] if n.startswith("org.xfce.mousepad.state.")]
done = 0
for name in names:
    settings = Gio.Settings.new(name)
    for key in settings.props.settings_schema.list_keys():
        if key != "enabled-plugins":
            settings.reset(key)
            done += 1
Gio.Settings.sync()
print(done)
"""


def reset_mousepad_state(d):
    """Mousepad keeps its last session (with unsaved text) and window size and state. Left alone,
    the next start asks "restore the previous session?" or opens maximised."""
    data = d.env.get("XDG_DATA_HOME") or os.path.join(d.home, ".local", "share")
    for path in glob.glob(os.path.join(data, "Mousepad", "autosave-*")):
        try:
            os.unlink(path)
        except OSError as exc:
            problem(f"cannot remove Mousepad's autosave file {path}: {exc}")
    rc, out = d.run(sys.executable or "python3", "-c", GSETTINGS_RESET, timeout=8.0)
    if rc != 0 or not out.strip().isdigit():
        problem("cannot reset Mousepad's saved session (python3-gi): " + out.strip()[-200:])


def reset_text_editor_state(d):
    """GNOME: gnome-text-editor keeps its last session (open files, unsaved drafts, the window's
    size) in its data directory and offers it again at the next start. It was killed, so that
    goes; the settings themselves are left alone."""
    base = text_editor_data(d)
    for path in [os.path.join(base, "session.gvariant")] + glob.glob(os.path.join(base, "drafts", "*")):
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        except OSError as exc:
            problem(f"cannot remove Text Editor's saved session {path}: {exc}")


def forget_firefox_session(d):
    """Firefox was killed, not quit, so its next start offers "Open previous tabs?". Its saved
    session goes (cookies, so a site's consent choices, stay)."""
    for root in (os.path.join(d.home, ".mozilla", "firefox"), os.path.join(d.home, ".config", "mozilla", "firefox")):
        for path in glob.glob(os.path.join(root, "*", "sessionstore.jsonlz4")) + \
                glob.glob(os.path.join(root, "*", "sessionstore-backups", "*")):
            try:
                os.unlink(path)
            except OSError:
                pass


def write_notes(d, text):
    path = os.path.join(d.home, "notes.txt")
    tmp = path + ".oos-reset"
    try:
        with open(tmp, "w") as fh:
            fh.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    say("notes.txt has its starting text again")
    return path


def notes_ok(d, text):
    try:
        with open(os.path.join(d.home, "notes.txt")) as fh:
            return fh.read() == text
    except OSError:
        return False


def arrange_for_video(d, notes, term, fox):
    """The video large on the right, the notes and the terminal stacked on the left."""
    x, y, w, h = d.workarea()
    left = int(w * 0.4)
    top = int(h * 0.55)
    for wid, (fx, fy, fw, fh) in ((fox, (x + left, y, w - left, h)), (notes, (x, y, left, top)),
                                  (term, (x, y + top, left, h - top))):
        # wmctrl sizes the window's inside: take the frame (title bar, borders) off the cell.
        rc, out = d.run("xprop", "-id", str(wid), "_NET_FRAME_EXTENTS")
        try:
            el, er, et, eb = (int(v) for v in out.split("=", 1)[1].split(","))
        except (IndexError, ValueError):
            el, er, et, eb = 0, 0, 0, 0
        d.run("wmctrl", "-ir", hex(wid), "-b", "remove,maximized_vert,maximized_horz")
        if GNOME:
            # A header-bar window has no frame; its X window has an invisible border for its shadow
            # instead (left, right, top, bottom), which the cell must not count.
            rc, out = d.run("xprop", "-id", str(wid), "_GTK_FRAME_EXTENTS")
            try:
                gl, gr, gt, gb = (int(v) for v in out.split("=", 1)[1].split(","))
            except (IndexError, ValueError):
                gl, gr, gt, gb = 0, 0, 0, 0
            fx, fy, fw, fh = fx - gl, fy - gt, fw + gl + gr, fh + gt + gb
        d.run("wmctrl", "-ir", hex(wid), "-e", "0,%d,%d,%d,%d" % (fx, fy, fw - el - er, fh - et - eb))


def close_overview(d):
    """GNOME: leave the shell's overview, which hides every window (and slows down how fast a
    closed window leaves the window list)."""
    d.run("gdbus", "call", "--session", "--dest", "org.gnome.Shell", "--object-path", "/org/gnome/Shell",
          "--method", "org.freedesktop.DBus.Properties.Set", "org.gnome.Shell", "OverviewActive", "<false>")


def reset(d, table, protected, uid, text, video):
    if GNOME:
        close_overview(d)
    closed = close_everything(d, table, protected, uid)
    if GNOME:
        reset_text_editor_state(d)
    else:
        reset_mousepad_state(d)
    forget_firefox_session(d)
    write_notes(d, text)
    d.run("wmctrl", "-k", "off")                         # leave "show desktop"
    if GNOME:                                            # and the shell's overview, again
        close_overview(d)
    d.run("xdotool", "set_desktop", "0")
    if d.caps_lock():
        d.run("xdotool", "key", "Caps_Lock")
        say("Caps Lock was on: switched it off")

    # The start-up's order: the notes first, then the terminal, so the window manager places
    # them where it did then.
    notes_path = os.path.join(d.home, "notes.txt")
    editor, editor_name = ("gnome-text-editor", "Text Editor") if GNOME else ("mousepad", "Mousepad")
    if not shutil.which(editor, path=d.env.get("PATH")):
        problem(f"{editor} is not installed")
    d.launch([editor, notes_path])
    notes = wait_for(lambda: next((w for w in d.windows() if is_notes(w) and w["pid"] not in protected), None),
                     15.0 if GNOME else 8.0)
    if not notes:
        stray = [w["title"] for w in d.windows() if instance(w) == editor or (GNOME and "texteditor" in w["cls"].lower())]
        problem(f"the notes did not open in {editor_name}" + (f" (it shows: {stray})" if stray else ""))
    if GNOME and notes:
        time.sleep(1.0)                                  # as the start-up does: the shell places each
    d.launch(TERMINAL)                                   # window where the ones before it leave room
    term = wait_for(lambda: next((w for w in d.windows() if is_terminal(w) and w["pid"] not in protected), None),
                    15.0 if GNOME else 8.0)
    if not term:
        problem("the terminal did not open")
    fox = None
    if video:
        browser = shutil.which("firefox-esr", path=d.env.get("PATH")) or shutil.which("firefox", path=d.env.get("PATH"))
        local = urllib.parse.unquote(urllib.parse.urlsplit(video).path) if video.startswith("file:") else None
        if not browser:
            problem("Firefox is not installed, so the video cannot open")
        elif local is not None and not os.path.isfile(local):
            problem(f"the video {local} is not a file {d.user.pw_name} can open on this desktop")
        else:
            d.launch([browser, video])
            fox = wait_for(lambda: next((w for w in d.windows() if is_firefox(w)), None), 25.0, 0.25)
            if not fox:
                problem("Firefox did not open a window within 25 s")
            elif notes and term:
                time.sleep(0.5)                          # Firefox resizes itself once after mapping
                arrange_for_video(d, notes["id"], term["id"], fox["id"])
                say("Firefox shows " + video + " on the right; notes and terminal on the left")
    if notes:
        def focused():
            d.run("xdotool", "windowactivate", "--sync", str(notes["id"]), timeout=3.0)
            return d.active() == notes["id"]
        if not wait_for(focused, 3.0, 0.3):
            problem("could not focus the notes window")
        else:
            # Mousepad remembers where the cursor was in each file, so after a kill it can come
            # back at the end. Put it at the top, where a fresh boot has it.
            rc, out = d.run("xdotool", "key", "--clearmodifiers", "ctrl+Home")
            if rc != 0:
                problem("could not move the text cursor to the top of the notes: " + out.strip()[-200:])
    opened = ([f"notes.txt in {editor_name}"] if notes else []) + (["a terminal"] if term else []) + \
             (["Firefox"] if fox else [])
    say("opened " + ", ".join(opened) + ("; the notes have the focus, the cursor at the top" if notes else ""))
    return closed


def inspect(d, protected, text, video=None):
    """What a volunteer would see right now, and what is wrong with it. video: True wants one
    Firefox window, False none, None either (a check cannot know whether the demo uses one)."""
    wins = [w for w in d.windows() if not kept(w, protected)]
    notes = [w for w in wins if is_notes(w)]
    terms = [w for w in wins if is_terminal(w)]
    foxes = [w for w in wins if is_firefox(w)]
    others = [w for w in wins if w not in notes and w not in terms and not (video is not False and w in foxes)]
    active = d.active()
    issues = []
    if len(notes) != 1:
        issues.append(f"{len(notes)} notes windows open (want 1)")
    elif unsaved(d, notes[0]):
        issues.append("the notes have unsaved changes")
    if notes and active != notes[0]["id"]:
        issues.append("the notes window does not have the focus")
    if len(terms) != 1:
        issues.append(f"{len(terms)} terminals open (want 1)")
    if video and len(foxes) != 1:
        issues.append(f"{len(foxes)} Firefox windows open (want 1)")
    if others:
        issues.append("other windows open: " + ", ".join(w["title"] or w["cls"] for w in others)[:200])
    if not notes_ok(d, text):
        issues.append("notes.txt is not its starting text")
    if d.current_desktop() not in (0, -1):
        issues.append(f"workspace {d.current_desktop() + 1} is showing, not workspace 1")
    if d.caps_lock():
        issues.append("Caps Lock is on")
    if GNOME:
        rc, out = d.run("gdbus", "call", "--session", "--dest", "org.gnome.Shell", "--object-path", "/org/gnome/Shell",
                        "--method", "org.freedesktop.DBus.Properties.Get", "org.gnome.Shell", "OverviewActive")
        if rc != 0:
            issues.append("GNOME Shell does not answer on the session bus")
        elif "true" in out:
            issues.append("the shell's overview is showing, over every window")
    if terms:
        def shell():
            return any(ppid == terms[0]["pid"] and comm in SHELLS for _, ppid, _, comm in procs().values())
        if not wait_for(shell, 2.0, 0.2):
            issues.append("the terminal has no shell")
    return {"windows": [w["title"] or w["cls"] for w in wins], "issues": issues,
            "notes_window": bool(notes), "terminals": len(terms), "firefox": len(foxes)}


def report_agent(agents):
    """Is the game's agent here, and is it this desktop that holds the game?"""
    if not agents:
        problem("no agent is running on this desktop, so another desktop holds the game")
    for entry in agents:
        who = f"pid {entry['pid']}, as {entry['user']}"
        if entry.get("server"):
            print(f"  ok    the agent runs here ({who}) and is connected to the game server "
                  f"({', '.join(entry['server'])})", flush=True)
        elif entry.get("server") is None:
            print(f"  ok    the agent runs here ({who}); its connection could not be inspected", flush=True)
        else:
            problem(f"the agent runs here ({who}) but is not connected to the game server's port "
                    f"{entry['port']}: another desktop holds the game, or it is still reconnecting")


def user_name(uid):
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


def main():
    args = arg_map(sys.argv[1:])
    mode = args.get("mode", "check")
    text = NOTES.get(args.get("notes", "browser"), NOTES["browser"])
    port = int(args.get("port") or 8080)
    video = base64.b64decode(args["video"]).decode() if args.get("video") else ""
    if video and not video.startswith(("http://", "https://", "file:///")):
        problem("--video needs an http:// or https:// address, or file:///path")
        video = ""
    result = {"mode": mode, "ok": False}

    table = procs()
    wm_pid, uid = session_owner(table)
    agents = agent_pids(table)
    ports = {p: server_port(p) for p in agents}           # as root first: a root agent's
    links = agent_links(agents, ports, port)
    result["agent"] = [{"pid": p, "user": user_name(table[p][0])} for p in agents]
    if wm_pid is None:
        problem("no XFCE session on this desktop (xfwm4 is not running)")
        print("RESULT " + json.dumps(result), flush=True)
        return 1
    if table[wm_pid][3] == "gnome-shell":
        use_gnome()
    user = pwd.getpwuid(uid)
    if os.geteuid() == 0:
        os.setgroups([])
        os.initgroups(user.pw_name, user.pw_gid)
        os.setgid(user.pw_gid)
        os.setuid(user.pw_uid)
    elif os.geteuid() != uid:
        problem(f"run this as root or as {user.pw_name}, not as {pwd.getpwuid(os.geteuid()).pw_name}")
        print("RESULT " + json.dumps(result), flush=True)
        return 1
    os.chdir(user.pw_dir)
    for pid in agents:                                    # and as the user: theirs
        ports[pid] = ports[pid] or server_port(pid)
    for pid, peers in agent_links(agents, ports, port).items():
        if peers is not None:
            links[pid] = peers
    for entry in result["agent"]:
        entry["server"] = links.get(entry["pid"])
        entry["port"] = ports.get(entry["pid"]) or port
    try:
        d = Desktop(user, wm_pid)
    except (OSError, RuntimeError) as exc:
        problem(f"cannot join {user.pw_name}'s session: {exc}")
        print("RESULT " + json.dumps(result), flush=True)
        return 1
    missing = [tool for tool in ("wmctrl", "xdotool", "xset") if not shutil.which(tool, path=d.env.get("PATH"))]
    if missing:
        problem("missing on this desktop: " + ", ".join(missing))
        print("RESULT " + json.dumps(result), flush=True)
        return 1
    protected = descendants(table, agents)
    result["user"], result["display"] = user.pw_name, d.env.get("DISPLAY")

    try:
        if mode == "reset":
            # A clean desktop is no use if another desktop's agent holds the game: the trolls
            # would land there. This FAILs, and tools/demo then keeps the game held.
            report_agent(result["agent"])
            result["closed"] = reset(d, procs(), descendants(procs(), agents), uid, text, video)
            time.sleep(0.3)
            seen = inspect(d, descendants(procs(), agents), text, bool(video))
            for issue in seen["issues"]:
                problem(issue)
        else:
            report_agent(result["agent"])
            seen = inspect(d, protected, text)
            for issue in seen["issues"]:
                print("  WARN  desktop: " + issue + " (tools/demo reset)", flush=True)
            if not seen["issues"]:
                extra = " and Firefox" if seen["firefox"] else ""
                print(f"  ok    desktop: the notes are open and focused, one terminal{extra}, nothing else; "
                      "notes.txt as at the start", flush=True)
        result.update(seen)
    except RuntimeError as exc:
        problem(str(exc))
    except Exception as exc:                              # still report, and fail loudly
        problem(f"unexpected error: {exc!r}")
    result["problems"] = problems
    result["ok"] = not problems
    print("RESULT " + json.dumps(result), flush=True)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
