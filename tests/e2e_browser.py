#!/usr/bin/env python3
"""Checks that the desktop has a working web browser (issue #30). Runs inside the desktop
container under tools/mvp test, like e2e.py, and reuses its helpers.

It starts the browser the way the panel's Web Browser launcher does (exo-open, in the panel's own
environment) and observes the desktop, not an exit code:
  * a Firefox window appears within 10 s, alone, on its home page: no first-run page, no dialog;
  * a page served inside the guest loads, and its title shows in the window title;
  * text typed through the VNC path lands in the page's text field (the page copies the field
    into its title, so the window title shows what arrived);
  * closing tabs one at a time proves exactly two were open: the home page and the test page;
  * Firefox itself, asked over its automation port (127.0.0.1 only, and only for this check),
    says the policy file is active and that it draws with software rendering. Without this a
    policy in the wrong folder goes unnoticed: Firefox reads /etc/firefox/policies, not
    /etc/firefox-esr/policies, and ignores the second silently.
The test closes any browser it finds first and leaves none behind.
"""
import asyncio
import http.server
import json
import pwd
import socket
import subprocess
import sys
import threading
import time

sys.path.insert(0, "/opt/oos/tests")
from e2e import ENV, GNOME, Rfb, check, operator, results, x  # noqa: E402

PAGE_TITLE = "oos browser test"
PAGE = f"""<!doctype html><meta charset="utf-8"><title>{PAGE_TITLE}</title>
<textarea autofocus style="position:fixed;inset:0;width:100%;height:100%;font-size:32px"
  oninput="document.title='typed:'+this.value"></textarea>""".encode()
FIRST_RUN_WORDS = ("welcome", "privacy", "terms", "import", "default browser", "restore")


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(PAGE)))
        self.end_headers()
        self.wfile.write(PAGE)

    def log_message(self, *args):
        pass


def windows():
    """[(id, title)] of every Firefox window the window manager shows, dialogs included."""
    rows = []
    for line in x("wmctrl", "-lx").splitlines():
        parts = line.split(None, 4)
        if len(parts) >= 3 and "firefox" in parts[2].lower():
            rows.append((parts[0], parts[4] if len(parts) > 4 else ""))
    return rows


def wait_for(predicate, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = predicate()
        if value:
            return value
        time.sleep(0.1)
    return predicate()


def as_demo():
    demo = pwd.getpwnam("demo")
    return dict(user=demo.pw_uid, group=demo.pw_gid, extra_groups=[], cwd=demo.pw_dir)


def panel_env():
    """The environment the panel's launchers run in (session bus included). Read as the desktop
    user: root in a container may not look into another user's process."""
    pid = x("pgrep", "-u", "demo", "-x", "gnome-shell" if GNOME else "xfce4-panel").split()[0]
    raw = subprocess.run(["cat", f"/proc/{pid}/environ"], capture_output=True, **as_demo()).stdout
    return dict(item.decode().split("=", 1) for item in raw.split(b"\0") if b"=" in item)


def launch(*url):
    """What the panel's Web Browser launcher runs (xfce4-web-browser.desktop), as the desktop user."""
    argv = ["exo-open", "--launch", "WebBrowser", *url]
    if GNOME:           # GNOME: what the dash's Firefox icon runs, its desktop file (docs/GNOME.md)
        argv = ["gio", "launch", "/usr/share/applications/firefox-esr.desktop", *url]
    subprocess.Popen(argv, env=panel_env(), start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **as_demo())


def running():
    return bool(x("pgrep", "-u", "demo", "-x", "firefox-esr"))


def quit_browser():
    for wid, _ in windows():
        x("wmctrl", "-ic", wid)
    if not wait_for(lambda: not running(), 5):
        subprocess.run(["pkill", "-u", "demo", "-x", "firefox-esr"])
        wait_for(lambda: not running(), 5)


def close_tabs():
    """Ctrl+W until the window is gone (closing the last tab closes it). Returns how many it took."""
    count = 0
    while count < 8:
        now = windows()
        if not now:
            break
        wid, title = now[0]
        x("xdotool", "windowactivate", "--sync", wid)
        if GNOME:                               # the shell hands over the keyboard a moment later
            time.sleep(0.3)
        x("xdotool", "key", "ctrl+w")
        count += 1
        wait_for(lambda: [t for _, t in windows()] != [title], 3)
    return count


PROBE = """
const p = Services.policies, w = Services.wm.getMostRecentWindow("navigator:browser");
return {active: p.status === Ci.nsIEnterprisePolicies.ACTIVE, policies: Object.keys(p.getActivePolicies() || {}),
        layers: w.windowUtils.layerManagerType, tabs: w.gBrowser.tabs.map(t => t.linkedBrowser.currentURI.spec)};
"""


def ask_firefox():
    """Start Firefox with Marionette on, run PROBE inside it, quit it. Returns PROBE's answer."""
    subprocess.Popen(["firefox-esr", "--marionette", "--remote-allow-system-access"], env=panel_env(),
                     start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **as_demo())

    def connect():
        try:
            return socket.create_connection(("127.0.0.1", 2828), timeout=10)
        except OSError:
            return None
    sock = wait_for(connect, 20)
    if not sock:
        return {}
    stream, sent = sock.makefile("rb"), 0

    def read():                                 # frames are "<length>:<json>"
        size = b""
        while not size.endswith(b":"):
            size += stream.read(1) or b":"
        return json.loads(stream.read(int(size[:-1] or 0)) or "null")

    def call(name, **params):
        nonlocal sent
        sent += 1
        body = json.dumps([0, sent, name, params])
        sock.sendall(f"{len(body)}:{body}".encode())
        error, answer = read()[2:4]
        if error:
            raise RuntimeError(error)
        return answer
    try:
        read()                                  # Marionette's greeting
        call("WebDriver:NewSession")
        call("Marionette:SetContext", value="chrome")
        time.sleep(3)                           # anything that opens at startup is open by now
        answer = call("WebDriver:ExecuteScript", script=PROBE, args=[])["value"]
        call("Marionette:Quit", flags=["eForceQuit"])
        return answer
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        return {"error": str(exc)}
    finally:
        sock.close()


async def run():
    installed = x("dpkg-query", "-W", "-f=${Status}", "chromium")
    check("Chromium is not installed", "ok installed" not in installed, installed)

    op = await operator()                      # nothing may bend the keys while we type
    await op.clear()
    await op.close()
    quit_browser()

    t0 = time.monotonic()
    launch()
    first = wait_for(windows, 20)
    took = time.monotonic() - t0
    check("the Web Browser launcher opens Firefox in under 10 s", bool(first) and took < 10, f"{took:.1f} s")
    if not first:
        return
    time.sleep(5)                               # first-run pages and prompts would be up by now
    now = windows()
    calm = len(now) == 1 and not any(word in now[0][1].lower() for word in FIRST_RUN_WORDS)
    check("one window on the home page, no first-run page or dialog", calm, repr([t for _, t in now]))

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    launch(f"http://127.0.0.1:{server.server_port}/")
    page = wait_for(lambda: [w for w in windows() if w[1].startswith(PAGE_TITLE)], 15)
    check("a page served in the guest loads; its title is the window's", bool(page), repr([t for _, t in windows()]))
    if page:
        wid = page[0][0]
        x("xdotool", "windowactivate", "--sync", wid)
        geo = dict(line.split("=", 1) for line in x("xdotool", "getwindowgeometry", "--shell", wid).splitlines() if "=" in line)
        cx, cy = int(geo["X"]) + int(geo["WIDTH"]) // 2, int(geo["Y"]) + int(geo["HEIGHT"]) * 2 // 3
        rfb = Rfb()                             # the volunteer's own path: click the page, then type
        rfb.pointer(cx, cy)
        rfb.pointer(cx, cy, 1)
        rfb.pointer(cx, cy)
        time.sleep(0.5)
        for char in "sync":
            rfb.tap(ord(char))
            time.sleep(0.08)
        typed = wait_for(lambda: [t for _, t in windows() if t.startswith("typed:sync")], 5)
        check("text typed through the VNC path lands in the page's field", bool(typed), repr([t for _, t in windows()]))

    tabs = close_tabs()
    check("exactly two tabs were open: home and the test page", tabs == 2 and not windows(), f"{tabs} closed")
    check("Firefox exits when its last tab closes", wait_for(lambda: not running(), 8))
    server.shutdown()

    told = ask_firefox()
    wanted = {"DisableTelemetry", "DontCheckDefaultBrowser", "OverrideFirstRunPage", "Preferences"}
    check("Firefox says the policy file is active", told.get("active") and wanted <= set(told.get("policies", [])),
          told.get("error") or f"{len(told.get('policies', []))} policies")
    check("it starts with one tab and draws with software rendering",
          told.get("tabs") == ["about:home"] and "Software" in told.get("layers", ""),
          f"{told.get('tabs')} {told.get('layers')}")
    check("Firefox is gone afterwards", wait_for(lambda: not running(), 8))


if __name__ == "__main__":
    try:
        asyncio.run(run())
    finally:
        quit_browser()
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
