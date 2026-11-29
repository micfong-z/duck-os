#!/usr/bin/env python3
"""Between demos: tools/demo reset must put the game and the desktop back to a fresh start.

Owner: Micfong's seat (assigned overnight, issue #71).

The reset runs on the host and reaches into the containers with docker exec, so this file has two
halves that run in the desktop container around it, like the dead-man check's arm and check:

  python3 /opt/oos/tests/e2e_reset.py --mess [--held]   record the desktop, then wreck it
  tools/demo reset --target browser                       (on the host)
  python3 /opt/oos/tests/e2e_reset.py --verify            is it all back?

tools/mvp test runs the three steps after the dead-man check. Run with no option, as tools/mvp
test's e2e_*.py loop does, it prints SKIP and passes.

--mess does what a previous demo leaves behind. On the game side: a phone spends credits, then
test mode goes on, a round starts, trolls run (drifting windows, frozen apps), the audience is
paused and a resync challenge starts. With --held, STOP ALL holds the game at the end instead.
On the desktop side: typed text is saved into notes.txt and more is left unsaved, Mousepad is left
maximised with a "restore the crashed session?" state, there is a busy second terminal, a frozen
calculator and Firefox, a half-typed command, workspace 2 is showing and Caps Lock is on.

--verify checks what the volunteer would see and use, and what the phones would see: only the
notes and one terminal, where the start-up put them, the notes focused and back to the starting
text, a key typed through the desktop's VNC path landing at the top of the notes (then undone),
nothing drifting or frozen, and a fresh round with every wallet at 50. --verify --paused expects
the audience paused, after tools/demo reset --paused.

tools/mvp test runs tools/demo reset after --mess even when --mess fails, because --mess wrecks
the shared desktop whatever its checks say, and once more at the end.
"""
import asyncio
import json
import os
import pwd
import subprocess
import sys
import time

import aiohttp
from yarl import URL

sys.path.insert(0, "/opt/oos/tests")
from e2e import ENV, GNOME, SERVER, Client, Rfb, check, operator, results, x  # noqa: E402

BASELINE = "/tmp/oos-reset-baseline.json"
NOTES = "/home/demo/notes.txt"
# docker/Dockerfile's starting text (tools/demo.d/desktop.py has the same).
START = "Type this sentence while the audience plays:\n\nthe quick brown fox jumps over the lazy dog\n\n"
XK_CTRL, XK_Z = 0xFFE3, ord("z")


def wait_for(predicate, timeout, step=0.1):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = predicate()
        if value:
            return value
        time.sleep(step)
    return predicate()


def as_demo():
    demo = pwd.getpwnam("demo")
    return dict(user=demo.pw_uid, group=demo.pw_gid, extra_groups=[], cwd=demo.pw_dir)


def session_env():
    """The session's environment (its D-Bus included), read as the desktop user."""
    pid = x("pgrep", "-u", "demo", "-x", "gnome-shell" if GNOME else "xfwm4").split()[0]
    raw = subprocess.run(["cat", f"/proc/{pid}/environ"], capture_output=True, **as_demo()).stdout
    env = dict(item.decode().split("=", 1) for item in raw.split(b"\0") if b"=" in item)
    return {k: v for k, v in env.items() if not k.startswith("OOS_")}


def spawn(*argv):
    subprocess.Popen(argv, env=session_env(), start_new_session=True, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, **as_demo())


def windows():
    """[(id as decimal str, pid, class, title)] of the managed windows, panel and desktop left out."""
    out = []
    for line in x("wmctrl", "-lpx").splitlines():
        f = line.split(None, 5)
        if len(f) < 5 or f[3].split(".")[0].lower() in ("xfce4-panel", "xfdesktop"):
            continue
        out.append((str(int(f[0], 16)), int(f[2]), f[3], f[5] if len(f) > 5 else ""))
    return out


def notes_windows():
    if GNOME:                       # GNOME (docs/GNOME.md): the notes are in gnome-text-editor
        return [w for w in windows() if w[2].lower().startswith("gnome-text-editor") and "notes.txt" in w[3]]
    return [w for w in windows() if w[2].lower().startswith("mousepad") and "notes.txt" in w[3]]


def terminals():
    if GNOME:                       # WM_CLASS "org.gnome.Terminal", "Gnome-terminal"
        return [w for w in windows() if "gnome-terminal" in w[2].lower()]
    return [w for w in windows() if w[2].lower().startswith("xfce4-terminal")]


DRAFTS = "/home/demo/.local/share/org.gnome.TextEditor/drafts"
SLOW = 8 if GNOME else 3            # how long the editor may take to show that the text changed


def unsaved():
    """Do the notes have unsaved changes? Mousepad's title starts with '*'. gnome-text-editor
    shows it only inside its header bar, but keeps a draft of the unsaved text on disk, from about
    3 s after the change until it is saved or undone."""
    if GNOME:
        return bool(os.path.isdir(DRAFTS) and os.listdir(DRAFTS))
    return any(w[3].startswith("*") for w in notes_windows())


def geometry(wid):
    vals = dict(line.split("=", 1) for line in x("xdotool", "getwindowgeometry", "--shell", wid).splitlines()
                if "=" in line)
    try:
        return [int(vals[k]) for k in ("X", "Y", "WIDTH", "HEIGHT")]
    except (KeyError, ValueError):
        return None


def proc_state(pid):
    try:
        with open(f"/proc/{pid}/stat") as fh:
            return fh.read().rsplit(")", 1)[1].split()[0]
    except OSError:
        return "gone"


def frozen_demo_processes():
    return [pid for pid in x("pgrep", "-u", "demo").split() if proc_state(pid) == "T"]


def type_into(wid, text):
    x("xdotool", "windowactivate", "--sync", wid)
    time.sleep(0.3)
    x("xdotool", "type", "--delay", "15", text)


def clipboard():
    """The CLIPBOARD selection, trailing newlines kept (x() strips them)."""
    try:
        return subprocess.run(["xclip", "-o", "-selection", "clipboard"], env=ENV, capture_output=True,
                              text=True, timeout=3).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def gsettings(code):
    """Run Gio code as the desktop user, in the session (Mousepad keeps its state in dconf)."""
    return subprocess.run(["python3", "-c", "from gi.repository import Gio\n" + code], env=session_env(),
                          capture_output=True, text=True, **as_demo())


# ---- --mess -------------------------------------------------------------------

def mess_desktop():
    notes, terms = notes_windows(), terminals()
    base = {"notes": geometry(notes[0][0]) if len(notes) == 1 else None,
            "terminal": geometry(terms[0][0]) if len(terms) == 1 else None}
    print(f"baseline: notes at {base['notes']}, terminal at {base['terminal']}", flush=True)
    if not notes:
        spawn("gnome-text-editor" if GNOME else "mousepad", NOTES)
        notes = wait_for(notes_windows, 8) or []
    check("mess: the notes window to type into", bool(notes))
    if notes:
        type_into(notes[0][0], "GARBAGE FROM THE LAST DEMO ")
        x("xdotool", "key", "ctrl+s")
        time.sleep(0.5)
        x("xdotool", "type", "--delay", "15", "and unsaved words")
        x("xdotool", "key", "ctrl+End")                 # the cursor left at the end, not the top
        check("mess: notes.txt saved with other text, more typed unsaved",
              wait_for(lambda: open(NOTES).read() != START and unsaved(), SLOW))
        x("wmctrl", "-ir", hex(int(notes[0][0])), "-b", "add,maximized_vert,maximized_horz")
    if GNOME:
        # What gnome-text-editor leaves when it is killed: a draft of the unsaved text and a saved
        # session that names it (the window's size too), which it is then told to bring back.
        done = gsettings("Gio.Settings.new('org.gnome.TextEditor').set_boolean('restore-session', True)\n"
                         "Gio.Settings.sync()\n")
        check("mess: Text Editor has a draft of the unsaved text and will restore its session",
              done.returncode == 0 and wait_for(unsaved, SLOW), done.stderr[-200:])
    else:
        # What Mousepad leaves after a crash, and a remembered maximised window.
        autosave = "/home/demo/.local/share/Mousepad"
        subprocess.run(["sh", "-c", f"mkdir -p {autosave} && echo 'GARBAGE' > {autosave}/autosave-0"], **as_demo())
        done = gsettings(
            "Gio.Settings.new('org.xfce.mousepad.state.window').set_boolean('maximized', True)\n"
            "Gio.Settings.new('org.xfce.mousepad.state.application').set_strv('session', "
            "['1;file:///home/demo/.local/share/Mousepad/autosave-0;+file:///home/demo/notes.txt'])\n"
            "Gio.Settings.sync()\n")
        check("mess: Mousepad remembers a crashed session and a maximised window", done.returncode == 0, done.stderr[-200:])
    if terms:
        type_into(terms[0][0], "echo half-typed command")
    if GNOME:
        spawn("gnome-terminal", "--title=busy terminal", "--", "sh", "-c", "sleep 600")
    else:
        spawn("xfce4-terminal", "--disable-server", "--title=busy terminal", "-x", "sh", "-c", "sleep 600")
    spawn("galculator")
    spawn("firefox-esr", "about:blank")
    calc = wait_for(lambda: [w for w in windows() if w[2].lower().startswith("galculator")], 8)
    if calc:
        os.kill(calc[0][1], 19)                              # SIGSTOP: a frozen app
    fox = wait_for(lambda: [w for w in windows() if "firefox" in w[2].lower()], 25, 0.25)
    busy = wait_for(lambda: [w for w in windows() if "busy terminal" in w[3]], 5)
    check("mess: Firefox, a frozen calculator and a busy terminal are open", bool(fox and calc and busy),
          f"{len(windows())} windows")
    x("xdotool", "key", "Caps_Lock")
    x("xdotool", "set_desktop", "1")
    if GNOME:                                            # the shell switches workspace a moment later
        wait_for(lambda: x("xdotool", "get_desktop") == "1", 3)
    caps = "Caps Lock:   on" in x("xset", "q")
    check("mess: workspace 2 is showing and Caps Lock is on", x("xdotool", "get_desktop") == "1" and caps)
    return base


async def mess_game(held):
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    check("mess: agent online with a manifest", bool(snap))
    if not snap:
        return {}
    if snap["room"]["held"]:
        await op.call(t="op.resume")
    await op.call(t="op.round", on=False)
    await op.call(t="op.test_mode", on=False)
    await op.clear()
    await op.call(t="op.reset_round")
    await op.call(t="op.pause", on=False)                # an operator may have left phones paused
    menu = {m["effect"]: m for m in snap["menu"]}

    phone = await Client("player").open()
    sid = phone.http.cookie_jar.filter_cookies(URL(SERVER)).get("oos_sid")
    buyable = [m for m in snap["menu"] if m["tier"] == 2 and not m["unlock_after"]
               and m["effect"] not in ("app.stutter", "window.drift", "terminal.fake_rm")]
    bought = await phone.call(t="buy", effect=buyable[0]["effect"]) if buyable else "nothing to buy"
    spent = await phone.until(lambda s: s.get("you", {}).get("credits", 50) < 30, 3)
    check("mess: a phone buys a troll and has credits spent", bought == "ok" and spent,
          f"{bought}, credits {(spent or phone.snap).get('you', {}).get('credits')}")
    await phone.close()

    await op.call(t="op.test_mode", on=True)
    await op.call(t="op.round", on=True)
    for effect in ("window.drift", "app.stutter"):
        if effect in menu:
            code = await op.call(t="op.fire", effect=effect)
            check(f"mess: fire {effect}", code == "ok", code)
    await op.call(t="op.pause", on=True)
    challenge = await op.call(t="op.challenge")
    if held:
        await op.call(t="op.stop_all")
    snap = await op.until(lambda s: True, 2) or op.snap
    room = snap["room"]
    want_active = 0 if held else 2
    check("mess: round on, test mode on, audience paused, trolls running" + (", then held (round over)" if held else ""),
          room["round"]["on"] != held and room["test_mode"] and room["paused"] and room["trolls"] >= 2
          and len(snap["active"]) >= want_active and room["held"] == held,
          f"round {room['round']['on']}, test {room['test_mode']}, paused {room['paused']}, held {room['held']}, "
          f"{len(snap['active'])} running, {room['trolls']} trolls so far, challenge {challenge}")
    await op.close()
    return {"sid": sid.value if sid else None}


# ---- --verify ------------------------------------------------------------------

def verify_desktop(base):
    if GNOME:                                            # --mess asked Text Editor to restore sessions
        gsettings("Gio.Settings.new('org.gnome.TextEditor').reset('restore-session')\nGio.Settings.sync()\n")
    notes, terms = notes_windows(), terminals()
    rest = [w for w in windows() if w not in notes and w not in terms]
    check("only the notes and one terminal are open", len(notes) == 1 and len(terms) == 1 and not rest,
          f"notes {len(notes)}, terminals {len(terms)}, others {[w[3] or w[2] for w in rest]}")
    if notes:
        check("the notes are unmodified (no '*', no restore dialog)", not unsaved(), notes[0][3])
    with open(NOTES) as fh:
        text = fh.read()
    check("notes.txt has its starting text", text == START, repr(text[:60]))
    check("notes.txt still belongs to demo", os.stat(NOTES).st_uid == pwd.getpwnam("demo").pw_uid)
    active = x("xdotool", "getactivewindow")
    check("the notes window has the focus", bool(notes) and active == notes[0][0], f"active {active}")
    check("workspace 1 is showing", x("xdotool", "get_desktop") == "0")
    check("Caps Lock is off", "Caps Lock:   off" in x("xset", "q"))
    for name, wins in (("notes", notes), ("terminal", terms)):
        if not wins:
            continue
        now, then = geometry(wins[0][0]), base.get(name)
        if then:
            close = now and all(abs(a - b) <= 30 for a, b in zip(now, then))
            check(f"the {name} window is where the start-up put it", close, f"{now} vs {then}")
        else:
            print(f"(no baseline for the {name} window: it was not open before --mess)", flush=True)
    if terms:
        shell = x("pgrep", "-P", str(terms[0][1]), "-x", "bash")
        check("the terminal sits at a shell prompt", bool(shell))
    if notes:
        first = geometry(notes[0][0])
        time.sleep(1.0)
        check("nothing drifts the windows any more", first == geometry(notes[0][0]), f"{first}")
    frozen = wait_for(lambda: not frozen_demo_processes(), 1.5)
    check("no app of the volunteer's is frozen", frozen, str(frozen_demo_processes()))
    if notes:
        # A key typed through the desktop's own VNC path, as the volunteer types, lands in the notes,
        # at the top of the text, where a fresh boot has the cursor (--mess left it at the end).
        rfb = Rfb()
        rfb.tap(XK_Z)
        typed = wait_for(unsaved, SLOW)
        check("a key typed on the desktop lands in the notes", typed)
        if typed:
            x("xdotool", "key", "--clearmodifiers", "ctrl+a", "ctrl+c")
            text = wait_for(lambda: clipboard().startswith("z") and clipboard(), 2) or clipboard()
            # gnome-text-editor keeps a file's last newline out of the text it shows and copies.
            want = ("z" + START, "z" + START[:-1]) if GNOME else ("z" + START,)
            check("the text cursor was at the top of the notes", text in want, repr(text[:50]))
        rfb.key(XK_CTRL, True)
        rfb.tap(XK_Z)
        rfb.key(XK_CTRL, False)                          # undo it, so the notes stay as they were
        undone = wait_for(lambda: not unsaved(), SLOW)
        x("xdotool", "key", "--clearmodifiers", "ctrl+Home")    # drop the selection; the cursor back on top
        check("the typed key is undone (the notes unmodified again)", undone)


async def verify_game(sid, paused):
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 10)
    check("agent online", bool(snap))
    if not snap:
        return
    room = snap["room"]
    cooling = [m["effect"] for m in snap["menu"] if m["cooldown_ms"] > 0]
    check("not held, audience " + ("paused" if paused else "open") + ", no round, nothing running",
          not room["held"] and room["paused"] == paused and not room["round"]["on"] and not snap["active"],
          f"held {room['held']}, paused {room['paused']}, round {room['round']['on']}, "
          f"running {[a['effect'] for a in snap['active']]}")
    check("test mode off", not room["test_mode"] and not room.get("no_expiry"))
    check("fresh round: unlocks locked again, no cooldowns",
          room["trolls"] == 0 and not cooling and (room["challenge"] or {}).get("state") != "running",
          f"trolls {room['trolls']}, cooling {cooling}, challenge {(room['challenge'] or {}).get('state')}")
    await op.close()
    if sid:
        async with aiohttp.ClientSession(cookies={"oos_sid": sid}) as http:
            ws = await http.ws_connect(SERVER.replace("http", "ws", 1) + "/ws?role=player")
            msg = (await ws.receive(timeout=5)).json()
            credits = msg.get("you", {}).get("credits", -1)
            check("the phone's wallet is back to 50", 50 <= credits <= 75, f"{credits} credits")
            await ws.close()


async def main():
    if "--mess" in sys.argv:
        base = mess_desktop()
        base.update(await mess_game("--held" in sys.argv))
        with open(BASELINE, "w") as fh:
            json.dump(base, fh)
    elif "--verify" in sys.argv:
        try:
            with open(BASELINE) as fh:
                base = json.load(fh)
        except (OSError, ValueError):
            base = {}
            check("--mess ran first", False, f"no {BASELINE}")
        verify_desktop(base)
        await verify_game(base.get("sid"), "--paused" in sys.argv)
    else:
        print("SKIP  e2e_reset.py: tools/demo reset runs on the host, so tools/mvp test runs this as\n"
              "      e2e_reset.py --mess, tools/demo reset --target browser, e2e_reset.py --verify")
        sys.exit(0)
    sys.exit(0 if results and all(results) else 1)


asyncio.run(main())
