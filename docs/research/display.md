# Display, windows and cursor desync on Linux (track DS)

## Verdict

1. Feasible. 39 effects are catalogued; about 25 need only a user-level Python agent (python-xlib + GTK3) plus `xdotool`, `wmctrl` and `xfconf-query`, and should work on both Xorg (VM) and Xvnc/Xvfb (container).
2. Best material: fake cursor (XFixes hide + shaped click-through sprite windows), screen freeze with live input, compositor stop/go "low frame rate", window chaos, on-screen alert/subtitle layer.
3. Baseline breaks: Xvfb and Xvnc have no RandR rotate/reflect/transform and ignore gamma (read in the TigerVNC source and in the XLibre fork of the X.Org Xvfb source), so every `xrandr` geometry effect is VM-only. On virtio-gpu, rotation has an old hang report and gamma is probably a no-op: test those three commands on UTM first.
4. A true "screen N seconds behind" replay cannot be done by an overlay on the same display (it captures itself). It needs a nested session (Xephyr) or viewer-side processing (noVNC page): effort L.
5. **Nothing here was executed** (macOS host; no Linux guest, Docker or installs allowed). Every item is `docs:`. "Ready: yes" means "documented mechanism with an exact undo and no known VM-specific unknown", still unrun. Frame rates are estimates.

## Summary table

| ID | Effect | Mechanism | Effort | Demo impact | Ready? |
|---|---|---|---|---|---|
| DS-01 | Lagging fake cursor | XFixes HideCursor + shaped click-through sprite window at delayed position | M | 5 | needs-testing |
| DS-02 | Mirrored / offset / drunk cursor | same sprite, different position function | S (after DS-01) | 5 | needs-testing |
| DS-03 | Decoy cursor swarm | several sprites, real cursor stays visible | S (after DS-01) | 4 | yes |
| DS-04 | Giant or wrong-shape cursor | scaled sprite, or xfconf cursor theme/size | S | 3 | needs-testing |
| DS-05 | Vanishing cursor | XFixes HideCursor for a few seconds at a time | S | 3 | needs-testing |
| DS-06 | Lagging spotlight (tunnel vision) | opaque shaped window with a hole that trails the pointer | S | 4 | yes |
| DS-07 | Screen freeze, input stays live | one screenshot shown in a click-through window, or SIGSTOP picom | S | 5 | yes |
| DS-08 | Partial freeze / tile shuffle | same snapshot window over half the screen or shuffled tiles | S | 5 | yes |
| DS-09 | Low frame rate (slideshow) | SIGSTOP/SIGCONT duty cycle on picom | S | 4 | needs-testing |
| DS-10 | Click-to-refresh screen | freeze layer re-captured only on mouse click | M | 4 | needs-testing |
| DS-11 | Delayed screen replay | nested Xephyr session + ring-buffer presenter | L | 5 | needs-testing |
| DS-12 | Ghost trails / echo | translucent delayed overlay, feedback on purpose | M | 4 | needs-testing |
| DS-13 | Rotate screen | `xrandr --rotate` | S | 5 | needs-testing |
| DS-14 | Mirror / flip screen | `xrandr --reflect` | S | 5 | needs-testing |
| DS-15 | Tilt / skew screen | `xrandr --transform` | S | 4 | needs-testing |
| DS-16 | Shrink / overscan | `xrandr --scale` | S | 3 | needs-testing |
| DS-17 | Magnifier zoom that follows the pointer | xfwm4 compositor zoom (Alt+wheel via XTEST) | S | 4 | needs-testing |
| DS-18 | Resolution drop | `xrandr --mode` / `--fb` | S | 3 | needs-testing |
| DS-19 | Panning oversized desktop | `xrandr --panning` | S | 3 | needs-testing |
| DS-20 | Colour inversion | picom `invert-color` | M | 4 | needs-testing |
| DS-21 | Hue drift / channel swap / greyscale | picom GLSL window shader (glx backend) | M | 4 | needs-testing |
| DS-22 | Tint / night-light drift / dimming | translucent full-screen layer (xrandr gamma as VM-only alternative) | S | 3 | needs-testing |
| DS-23 | Blur ("needs glasses") | picom background blur behind a near-transparent layer | M | 4 | needs-testing |
| DS-24 | Ghost windows | `_NET_WM_WINDOW_OPACITY` | S | 3 | yes |
| DS-25 | Drifting windows | periodic window moves | S | 4 | yes |
| DS-26 | Window runs away from cursor | move window when pointer approaches | S | 5 | yes |
| DS-27 | Window earthquake | small periodic window offsets | S | 3 | yes |
| DS-28 | Window swap / shuffle | exchange geometries of two windows | S | 4 | yes |
| DS-29 | Lying window titles | `xdotool set_window --name` | S | 3 | yes |
| DS-30 | Random minimise / shade / always-on-top | `wmctrl -b`, `xdotool windowminimize` | S | 3 | yes |
| DS-31 | Focus and workspace hijack | `xdotool windowactivate`, `set_desktop` | S | 3 | workspace flip: yes; focus steal: no clean undo |
| DS-32 | Wobbly windows | compiz replaces xfwm4 | L | 4 | no clean undo |
| DS-33 | Wrong-way window animations | picom 12 animations | M | 3 | needs-testing |
| DS-34 | Decoration chaos | xfwm4 xfconf keys (button layout, title font, alignment) | S | 3 | yes |
| DS-35 | Theme / icon flip | xfconf xsettings `/Net/ThemeName`, `/Net/IconThemeName` | S | 3 | yes |
| DS-36 | Font and DPI drift | xfconf xsettings `/Gtk/FontName`, `/Xft/DPI` | S | 4 | yes |
| DS-37 | Wallpaper swap, panel teleport | xfconf `xfce4-desktop`, `xfce4-panel` | S | 2 | needs-testing |
| DS-38 | Fake alerts and out-of-sync subtitles | click-through text windows + `notify-send` | M | 5 | yes |
| DS-39 | Viewer-side transforms (container shortcut) | CSS/canvas on our own noVNC page | S | 4 | needs-testing |

Undo caveats, each repeated in the effect's Risks: **no clean undo** for the focus-steal half of DS-31 (keystrokes that went to the wrong window stay there) and for DS-32 (swapping window managers resets decorations, focus and possibly positions). Undo is exact only with extra journalling for: window geometries after any screen-size change (DS-13 left/right, DS-16 above 1x, DS-18, DS-19), and xfconf keys, which are persistent on disk (DS-04b, DS-34 to DS-37). DS-29's undo is conditional (restore only if the title is still the fake one).

## Effects

Conventions used by every command below (run as the session user, inside the session, so `DISPLAY` and `DBUS_SESSION_BUS_ADDRESS` are inherited):

```sh
OUT=$(xrandr --query | awk '/ connected/{print $1; exit}')   # Virtual-1 on virtio-gpu, VNC-0 on Xvnc, screen on Xvfb: never hardcode
MODE0=$(xrandr --query | awk '/\*/{print $1; exit}')          # current mode, e.g. 1280x800
SIZE0=$(xdpyinfo | awk '/dimensions/{print $2}')
XR_RESET="xrandr --output $OUT --mode $MODE0 --rotate normal --reflect normal --transform none --panning 0x0 --gamma 1:1:1 --brightness 1"
shot(){ xwd -root -silent | convert xwd:- "$1"; }             # x11-apps + imagemagick (or: scrot "$1")
W=$(xdotool getactivewindow)                                  # window effects act on $W unless stated

# xfconf writes are persistent on disk, so every write goes through a journal (unexecuted sketch)
J=${XDG_STATE_HOME:-$HOME/.local/state}/oos/xfconf.journal; mkdir -p "$(dirname "$J")"
xf_set(){   # xf_set CHANNEL PROP TYPE VALUE : record the old value, or that the key was unset, then write
  if old=$(xfconf-query -c "$1" -p "$2" 2>/dev/null)
  then printf '%s\t%s\t%s\tSET\t%s\n' "$1" "$2" "$3" "$old" >> "$J"
  else printf '%s\t%s\t%s\tUNSET\t\n'  "$1" "$2" "$3"        >> "$J"; fi
  xfconf-query -c "$1" -p "$2" -n -t "$3" -s "$4"; }           # -n -t creates the key if it does not exist
xf_undo(){  # xf_undo CHANNEL PROP : restore the FIRST journalled (pre-demo) value, or reset the key if it was unset
  line=$(awk -F'\t' -v c="$1" -v p="$2" '$1==c && $2==p {print; exit}' "$J"); [ -z "$line" ] && return 0
  if [ "$(printf '%s' "$line" | cut -f4)" = UNSET ]
  then xfconf-query -c "$1" -p "$2" -r
  else xfconf-query -c "$1" -p "$2" -n -t "$(printf '%s' "$line" | cut -f3)" -s "$(printf '%s' "$line" | cut -f5-)"; fi
  awk -F'\t' -v c="$1" -v p="$2" '!($1==c && $2==p)' "$J" > "$J.tmp" && mv "$J.tmp" "$J"; }
```

"Wayland: no" means the X11 API used has no effect on a Wayland compositor (at best it touches XWayland clients). Where a compositor-specific equivalent exists it is named.

### DS-01 Lagging fake cursor

- Experience: the arrow on screen trails 0.3 to 1 s behind the hand. Clicks land where the real (invisible) pointer is, so the volunteer overshoots every target.
- Mechanism: `XFixesHideCursor(root)` hides the real cursor; a small override-redirect window, shaped to an arrow with XShape (bounding) and with an empty XShape input region, is moved every 16 ms to where `XQueryPointer` reported the pointer `LAG` seconds ago. No compositor needed.
- Enable: `python3 fake_cursor.py lag` (see Proof-of-concept snippets).
- Undo: SIGTERM the process; it calls `root.xfixes_show_cursor()` and destroys the sprite. If it is killed uncleanly the X server deletes the hide request itself when the connection closes.
- Observe: `shot a.png` contains the sprite (it is a window; the real cursor is never in screenshots). Compare the sprite position from `xwininfo -root -tree | grep oos-fake-cursor` with `xdotool getmouselocation` while moving: they must differ. By eye: one arrow only, trailing.
- Privileges: session user. No root.
- Works on: X11 yes / Wayland no (no global pointer position or cursor hiding for clients) / container desktop partial (Xvnc + noVNC: the cursor is drawn by the browser from the server's cursor shape; hiding should send a transparent cursor, and noVNC shows nothing for it unless `showDotCursor` is set: needs-testing).
- Effort: M
- Demo impact: 5
- Evidence: docs: https://xorg.freedesktop.org/archive/X11R7.7/doc/fixesproto/fixesproto.txt ("When a client with outstanding cursor hiding requests terminates its connection these requests will be deleted"); docs: https://raw.githubusercontent.com/python-xlib/python-xlib/master/Xlib/ext/xfixes.py ; docs: https://raw.githubusercontent.com/python-xlib/python-xlib/master/Xlib/ext/shape.py ; docs: https://github.com/novnc/noVNC/blob/master/docs/API.md (the `showDotCursor` description reached me through a search summary of this page, not through my own fetch of it)
- Risks: under UTM (SPICE, absolute tablet) the cursor is drawn by the host from the guest's cursor shape, not into the guest framebuffer. Whether a guest-side hide makes the host arrow disappear is unverified: if the macOS arrow stays visible the effect degrades into DS-03. Fallback: force a guest-drawn cursor with modesetting `Option "SWcursor" "true"` (X restart, provisioning step). Menus mapped later can cover the sprite: re-raise every tick.

### DS-02 Mirrored / offset / drunk cursor

- Experience: the arrow moves left when the hand moves right, or sits 90 px away from where clicks land, or wobbles in a slow circle around the true position.
- Mechanism: DS-01 with a different position function: mirror `(W-1-x, y)`, offset `(x+90, y+60)`, wobble `(x + r cos t, y + r sin t)`.
- Enable: `python3 fake_cursor.py mirror` or `python3 fake_cursor.py offset`.
- Undo: SIGTERM the process (same as DS-01).
- Observe: `xdotool mousemove 100 300; sleep 0.2; xwininfo -root -tree | grep oos-fake-cursor` shows the sprite near x = W-101 in mirror mode. By eye: arrow moves the opposite way.
- Privileges: session user.
- Works on: X11 yes / Wayland no / container desktop partial (same cursor-hiding caveat as DS-01).
- Effort: S once DS-01 exists
- Demo impact: 5
- Evidence: docs: same as DS-01.
- Risks: mirror mode is close to unusable for the volunteer: give it a short TTL (10 to 15 s). Same host-drawn-cursor caveat as DS-01.

### DS-03 Decoy cursor swarm

- Experience: five identical arrows orbit or trail the real one; the volunteer cannot tell which is theirs.
- Mechanism: several DS-01 sprites with different lags, mirrors or orbits. The real cursor is left visible, so this does not depend on cursor hiding working.
- Enable: `python3 fake_cursor.py swarm`
- Undo: SIGTERM the process; all sprite windows are destroyed with the connection.
- Observe: `xwininfo -root -tree | grep -c oos-fake-cursor` equals the decoy count; `shot` shows them.
- Privileges: session user.
- Works on: X11 yes / Wayland no / container desktop yes.
- Effort: S once DS-01 exists
- Demo impact: 4
- Evidence: docs: https://raw.githubusercontent.com/python-xlib/python-xlib/master/Xlib/ext/shape.py ; docs: https://shallowsky.com/blog/2017/Apr/06 [search summary only] (empty input shape gives click-through)
- Risks: decoys are plain white arrows; if the real cursor uses a different theme it is easy to spot. Upgrade: copy the live cursor pixels with `xfixes_get_cursor_image`.

### DS-04 Giant or wrong-shape cursor

- Experience: the pointer becomes 4x larger, or is always a text I-beam or a "busy" watch whatever it hovers over.
- Mechanism: (a) preferred, non-persistent: DS-01 sprite drawn 4x, or drawn with a fixed wrong glyph. (b) settings-based: `xfconf-query` `/Gtk/CursorThemeSize` and `/Gtk/CursorThemeName` (xsettings channel); applications pick the new size up as they next load cursors.
- Enable: (b) `xf_set xsettings /Gtk/CursorThemeSize int 96`
- Undo: (b) `xf_undo xsettings /Gtk/CursorThemeSize`; (a) SIGTERM the sprite process.
- Observe: (b) `xfconf-query -c xsettings -p /Gtk/CursorThemeSize` returns 96 and the arrow over a GTK window is visibly larger; cursors are not in guest screenshots, so check by eye or with a host-side capture.
- Privileges: session user (needs the session D-Bus for xfconf).
- Works on: X11 yes / Wayland partial (cursor size is a compositor setting there) / container desktop partial (noVNC draws whatever cursor image the server sends; large cursors may be clipped: needs-testing).
- Effort: S
- Demo impact: 3
- Evidence: docs: https://gitlab.xfce.org/xfce/xfce4-settings/-/raw/master/xfsettingsd/xsettings.xml (`Gtk/CursorThemeName` default empty, `Gtk/CursorThemeSize` default 0)
- Risks: (b) is written to disk by xfconf (persistent): only through the `xf_set`/`xf_undo` journal helpers. Already-running apps may only change on their next cursor load, so the size can be inconsistent between windows (which is on theme).

### DS-05 Vanishing cursor

- Experience: the pointer disappears for 2 to 4 s at random moments while still working.
- Mechanism: `XFixesHideCursor(root)` then `XFixesShowCursor(root)` on a timer.
- Enable: `python3 -c "import time; from Xlib import display; d=display.Display(); d.xfixes_query_version(); r=d.screen().root; r.xfixes_hide_cursor(); d.sync(); time.sleep(4); r.xfixes_show_cursor(); d.sync()"`
- Undo: automatic at the end of the sleep; if the process dies, the server restores the cursor.
- Observe: by eye or host-side capture (the cursor is not in guest screenshots). This one-liner is also the first test to run on UTM: it tells you whether guest-side hiding reaches the host-drawn cursor.
- Privileges: session user.
- Works on: X11 yes / Wayland no / container desktop partial (noVNC: needs-testing).
- Effort: S
- Demo impact: 3
- Evidence: docs: https://xorg.freedesktop.org/archive/X11R7.7/doc/fixesproto/fixesproto.txt
- Risks: FLASH: do not blink the cursor quickly; keep each hidden period at least 2 s (0.25 Hz). `ShowCursor` without an outstanding hide raises BadMatch: track state.

### DS-06 Lagging spotlight (tunnel vision)

- Experience: the screen is black except a 220 px disc, and the disc follows the pointer half a second late.
- Mechanism: full-screen opaque override-redirect window with empty input shape; its XShape bounding region is "screen minus a disc", updated at 30 Hz from the delayed pointer position. No compositor needed.
- Enable: in the overlay agent: `layer.get_window().shape_combine_region(region, 0, 0)` each tick, where `region` is a `cairo.Region` of the screen with the disc's scanline rectangles subtracted.
- Undo: destroy the window.
- Observe: `shot a.png`: more than 80% of pixels are black and the bright disc centre differs from `xdotool getmouselocation` while moving.
- Privileges: session user.
- Works on: X11 yes / Wayland no (wlroots only: layer-shell surface with an input region) / container desktop yes.
- Effort: S
- Demo impact: 4
- Evidence: docs: https://www.x.org/releases/X11R7.6/doc/xextproto/shape.html (bounding and input shapes; page found by search, not read in full); docs: https://shallowsky.com/blog/2017/Apr/06 [search summary only]
- Risks: FLASH: entering and leaving is one large luminance change; rate-limit toggles (see Pitfalls). Moving the hole exposes the windows underneath, which costs redraws in a software-rendered guest: 20 to 30 updates per second is an estimate.

### DS-07 Screen freeze, input stays live

- Experience: the picture stops while keyboard and mouse keep acting on the real desktop underneath. The volunteer types blind and sees the result all at once when it thaws.
- Mechanism: two interchangeable routes. (a) Snapshot: capture the root window once, then map a full-screen click-through window showing the capture (capture first, map second, so there is no feedback loop). (b) Compositor stop: if picom is the compositing manager, `SIGSTOP` it; all windows are redirected off-screen and only the compositor paints, so the screen stops updating while X keeps delivering input. The server-drawn cursor keeps moving in (b).
- Enable: (a) `python3 overlay.py freeze` ; (b) `pkill -STOP -x picom`
- Undo: (a) SIGTERM the process (window destroyed); (b) `pkill -CONT -x picom`
- Observe: start `xclock -update 1`; take `shot a.png`, wait 3 s, `shot b.png`: with the freeze on, `compare -metric AE a.png b.png null:` reports 0 over the clock; with it off it does not.
- Privileges: session user (signals go to the user's own picom).
- Works on: X11 yes / Wayland no / container desktop yes for (a); (b) needs picom running in the container.
- Effort: S
- Demo impact: 5
- Evidence: docs: https://manpages.debian.org/trixie/libxcomposite-dev/Xcomposite.3.en.html (redirected windows live in off-screen storage; manual redirection leaves painting to the compositing manager); docs: https://shallowsky.com/blog/2017/Apr/06 [search summary only] . Route (b) is my inference from those semantics, not a documented recipe.
- Risks: (b) do not stop `xfwm4` instead of picom: xfwm4 holds click-to-focus button grabs, so stopping it can freeze pointer input until it continues. (a) the snapshot shows no cursor (screenshots never contain it), so the live cursor glides over a dead picture, which is the joke. Give it a TTL (10 to 20 s).

### DS-08 Partial freeze / tile shuffle

- Experience: the left half of the screen is stuck in the past while the right half is live; or the screen is cut into a 4x3 grid and three tiles are frozen or swapped.
- Mechanism: DS-07 route (a) with a smaller window (or several), each showing a crop of one capture, optionally drawn at another tile's position.
- Enable: `python3 overlay.py freeze-left` (PoC), or in the agent `freeze(x, y, w, h)` per tile.
- Undo: destroy the windows.
- Observe: as DS-07 but with the clock placed once in a frozen region (no change) and once in a live region (changes).
- Privileges: session user.
- Works on: X11 yes / Wayland no / container desktop yes.
- Effort: S
- Demo impact: 5
- Evidence: docs: same as DS-07 (a).
- Risks: windows dragged across the boundary look cut in half (intended). Swapped tiles hide the real content under them: clicks land on what is really there, not on what is shown.

### DS-09 Low frame rate (slideshow)

- Experience: the whole desktop updates twice a second; input is instant but the picture is a slideshow.
- Mechanism: duty-cycle the compositor: `SIGCONT` picom for about 60 ms, `SIGSTOP` for about 440 ms, repeat. No capture, no feedback loop, real pixels.
- Enable: `touch /run/user/$UID/oos-lowfps; while [ -e /run/user/$UID/oos-lowfps ]; do pkill -CONT -x picom; sleep 0.06; pkill -STOP -x picom; sleep 0.44; done; pkill -CONT -x picom`
- Undo: `rm /run/user/$UID/oos-lowfps` (the loop exits and sends a final `SIGCONT`); panic: `pkill -CONT -x picom`.
- Observe: run `glxgears` or drag a window: motion is visibly stepped. Scripted: 10 screenshots 100 ms apart of `xclock -update 1 -digital` with seconds show only about 2 distinct frames per second of any moving content.
- Privileges: session user.
- Works on: X11 yes / Wayland no / container desktop yes if picom is the compositor there (needs-testing).
- Effort: S
- Demo impact: 4
- Evidence: docs: https://manpages.debian.org/trixie/libxcomposite-dev/Xcomposite.3.en.html ; docs: https://manpages.debian.org/trixie/picom/picom.1.en.html . The stop/go trick itself is inference: needs-testing.
- Risks: requires picom as the compositor (xfwm4 compositing off), which conflicts with DS-17. Content updating at 2 Hz is not a luminance flash, but do not go to a regime where the screen alternates between two very different images faster than 3 Hz. If picom takes long to catch up after `SIGCONT` on software rendering, lengthen the run window.

### DS-10 Click-to-refresh screen

- Experience: the screen only updates when the volunteer clicks; between clicks it is a still photo.
- Mechanism: DS-07 route (a); the agent polls `XQueryPointer` button mask and, on a press, destroys the layer, waits about 100 ms, re-captures and re-maps.
- Enable: agent sketch: `if root.query_pointer().mask & X.Button1Mask: thaw(); GLib.timeout_add(100, refreeze)`
- Undo: destroy the layer and stop the poll.
- Observe: `xclock -update 1` stays unchanged across screenshots until `xdotool click 1` is sent, then changes once.
- Privileges: session user.
- Works on: X11 yes / Wayland no / container desktop yes.
- Effort: M
- Demo impact: 4
- Evidence: docs: same as DS-07 (a).
- Risks: FLASH: every refresh shows the live screen for about 100 ms; cap refreshes at 2 per second so rapid clicking cannot produce flicker above 3 Hz.

### DS-11 Delayed screen replay

- Experience: everything on screen is exactly 3 s behind reality: type a word, see it appear three seconds later.
- Mechanism: the overlay cannot capture the display it covers (capturing root returns the overlay). Run the volunteer's XFCE session in a nested server (`Xephyr :1`) shown on the real display `:0`; an agent on `:0` captures `:1`'s root (which cannot contain the overlay), keeps a ring buffer of frames, and paints the frame from `DELAY` seconds ago in a click-through window on top of the Xephyr window. Input goes through the click-through layer straight into Xephyr, so no input forwarding is needed.
- Enable: provisioning: `Xephyr :1 -screen $SIZE0 -no-host-grab -ac &` then `DISPLAY=:1 dbus-run-session startxfce4 &`; effect: `python3 replay.py 3` (see PoC 6).
- Undo: SIGTERM the replay process (layer destroyed, live Xephyr window visible again).
- Observe: inside `:1` run `xclock -update 1 -digital`; a screenshot of `:0` (`shot`) shows a time `DELAY` seconds older than a screenshot of `:1` taken at the same moment (`DISPLAY=:1 xwd -root ...`).
- Privileges: session user; choosing the nested layout is a VM/container provisioning decision.
- Works on: X11 yes (with the nested layout) / Wayland no / container desktop yes (outer Xvnc `:0` + inner Xephyr or Xvfb `:1`).
- Effort: L
- Demo impact: 5
- Evidence: docs: https://manpages.debian.org/trixie/xserver-xephyr/Xephyr.1.en.html ; docs: https://ffmpeg.org/ffmpeg-devices.html (x11grab draws the mouse itself, i.e. raw captures do not contain it); docs: https://gstreamer.freedesktop.org/documentation/ximagesrc/index.html
- Risks: architecture change that affects every other track (their effects must target `DISPLAY=:1`, while device-level input tricks act on `:0`). Memory: 1280x800 RGB is about 3 MB per frame, so 3 s at 10 fps is about 90 MB. Estimated 10 to 20 fps in a guest without GPU. Xephyr man page: "Keyboard handling is basic but works". Captures lack the cursor: draw one from `query_pointer` on `:1` (live or delayed). Unverified alternative for zero code: `ffmpeg -f x11grab ... -i :1` piped to `ffplay` with a `tpad` delay.

### DS-12 Ghost trails / echo

- Experience: every moving thing leaves fading after-images, like a long-exposure photograph.
- Mechanism: a full-screen ARGB layer at about 50% alpha shows a capture taken 300 ms earlier. The capture includes the layer itself, so each frame is a blend of live and previous output: a decaying echo. Here the self-capture feedback is the effect. Needs a compositing manager.
- Enable: agent: `Layer(0, 0, W, H-1, draw_prev_frame, opacity=0.5)` with a 100 ms re-capture timer.
- Undo: destroy the layer.
- Observe: drag a window, `shot a.png`: several fading copies of the window edge are visible; pixel diff against a no-effect screenshot is large along the motion path.
- Privileges: session user.
- Works on: X11 yes (compositor required) / Wayland no / container desktop yes if a compositor runs (xfwm4's or picom).
- Effort: M
- Demo impact: 4
- Evidence: docs: https://manpages.debian.org/trixie/libxcomposite-dev/Xcomposite.3.en.html (overlay output sits above all windows) plus inference; needs-testing.
- Risks: full-screen alpha blending and full-screen capture every 100 ms on software rendering: expect about 10 fps (estimate). Blend weight must stay below 1 or the image never clears. Layer is 1 px short of full height to avoid compositor unredirection (see Pitfalls).

### DS-13 Rotate screen

- Experience: the desktop turns upside down or on its side; the mouse stays consistent with the rotated picture.
- Mechanism: RandR CRTC rotation.
- Enable: `xrandr --output $OUT --rotate inverted` (or `left`, `right`)
- Undo: `xrandr --output $OUT --rotate normal` (or `$XR_RESET`)
- Observe: `xrandr --query | grep "^$OUT"` shows `inverted`/`left`; for left/right `xdpyinfo | grep dimensions` swaps width and height. The rotation is applied at scan-out, so confirm by eye or a host-side capture, not only a guest screenshot.
- Privileges: session user.
- Works on: X11 yes on Xorg (needs-testing on virtio-gpu) / Wayland no (wlroots: `wlr-randr --output X --transform 180`) / container desktop no (Xvfb advertises `RR_Rotate_0` only with the comment "Don't support rotations"; Xvnc registers no rotation or transform support).
- Effort: S
- Demo impact: 5
- Evidence: docs: https://manpages.debian.org/trixie/x11-xserver-utils/xrandr.1.en.html ; docs: https://raw.githubusercontent.com/X11Libre/xserver/master/hw/vfb/InitOutput.c ; docs: https://raw.githubusercontent.com/TigerVNC/tigervnc/master/unix/xserver/hw/vnc/xvnc.c ; docs: https://gitlab.com/qemu-project/qemu/-/issues/884
- Risks: QEMU issue 884 reports `xrandr -o left` hanging with a virtio display (QEMU 4.1, x86_64 and aarch64 guests; fine with VGA): test on UTM before relying on it. Left/right changes the screen size, so the WM re-fits windows and the undo does not move them back: journal window geometries and restore them. FLASH: a mode change may blank the screen for a frame; rate-limit. Inside a nested Xephyr (DS-11 layout) rotation may work in the container (`DISPLAY=:1 xrandr -o inverted`; man page: "Rotated displays are currently updated via full blits"): needs-testing.

### DS-14 Mirror / flip screen

- Experience: the whole desktop is mirrored left-to-right: text reads backwards and the pointer moves the "wrong" way.
- Mechanism: RandR reflection.
- Enable: `xrandr --output $OUT --reflect x` (or `y`, `xy`)
- Undo: `xrandr --output $OUT --reflect normal`
- Observe: `xrandr --query | grep "^$OUT"` shows `X axis`. A guest screenshot shows the unreflected framebuffer, so verify by eye or host capture.
- Privileges: session user.
- Works on: X11 yes on Xorg (needs-testing on virtio-gpu) / Wayland no (wlroots: `wlr-randr --transform flipped`) / container desktop no (same source evidence as DS-13).
- Effort: S
- Demo impact: 5
- Evidence: docs: https://manpages.debian.org/trixie/x11-xserver-utils/xrandr.1.en.html ; container limits as DS-13.
- Risks: same virtio-gpu uncertainty as DS-13. Screen size is unchanged, so window positions survive the undo. FLASH: rate-limit toggles.

### DS-15 Tilt / skew screen

- Experience: the desktop hangs 3 degrees crooked, or leans like italic text.
- Mechanism: RandR CRTC transform, a 3x3 matrix `a,b,c,d,e,f,g,h,i` mapping output to framebuffer coordinates.
- Enable: shear: `xrandr --output $OUT --transform 1,0.12,0,0,1,0,0,0,1` ; 3 degree tilt: `xrandr --output $OUT --transform 0.9986,-0.0523,0,0.0523,0.9986,0,0,0,1`
- Undo: `xrandr --output $OUT --transform none`
- Observe: `xrandr --verbose | grep -A3 Transform` shows the matrix; picture verified by eye or host capture (not in guest screenshots).
- Privileges: session user.
- Works on: X11 yes on Xorg (needs-testing on virtio-gpu without GL) / Wayland no / container desktop no (no transform support in Xvfb or Xvnc source).
- Effort: S
- Demo impact: 4
- Evidence: docs: https://manpages.debian.org/trixie/x11-xserver-utils/xrandr.1.en.html ("a b c / d e f / g h i"; `none` restores the unit matrix)
- Risks: FLASH: every CRTC reconfiguration may blank the screen for a frame; same rate limit as DS-13. Matrix values above are illustrative and unexecuted. Parts of the desktop fall off-screen; keep the skew small so the volunteer can still reach everything. Transformed scan-out goes through a software shadow path: slower redraw.

### DS-16 Shrink / overscan

- Experience: the desktop shrinks into the top-left with everything tiny, or zooms so only the top-left quarter is visible.
- Mechanism: `xrandr --scale` (a transform). Man page: "Values larger than 1 lead to a compressed screen", "values less than 1 lead to a zoom in on the output".
- Enable: `xrandr --output $OUT --scale 1.5x1.5` (compressed) or `--scale 0.6x0.6` (zoomed)
- Undo: `xrandr --output $OUT --scale 1x1` (equivalently `--transform none`)
- Observe: `xdpyinfo | grep dimensions` changes for values above 1 (larger framebuffer); `xrandr --verbose | grep -A3 Transform`.
- Privileges: session user.
- Works on: X11 yes on Xorg (needs-testing on virtio-gpu) / Wayland partial (per-output scale exists but means HiDPI scaling) / container desktop no.
- Effort: S
- Demo impact: 3
- Evidence: docs: https://manpages.debian.org/trixie/x11-xserver-utils/xrandr.1.en.html
- Risks: FLASH: CRTC reconfiguration may blank briefly; rate-limit. Scale above 1 enlarges the framebuffer; the WM may rearrange windows and the undo will not move them back (journal geometries). `--scale` and `--transform` are the same mechanism: one at a time.

### DS-17 Magnifier zoom that follows the pointer

- Experience: the screen zooms in 3x and pans with the mouse, like an accessibility magnifier turned on by someone else.
- Mechanism: xfwm4's own compositor has a desktop zoom driven by the "easy click" modifier (Alt) + mouse wheel (`zoom_desktop=true`, `zoom_pointer=true`, `easy_click=Alt` are the defaults). Synthesize the gesture with XTEST.
- Enable: `xdotool keydown alt click --repeat 5 --delay 40 4 keyup alt`
- Undo: `xdotool keydown alt click --repeat 40 --delay 10 5 keyup alt` (zooming out stops at 1:1, so over-scrolling is exact)
- Observe: `shot a.png` before and after: the after image is a magnified crop (large pixel diff; UI elements several times bigger).
- Privileges: session user.
- Works on: X11 yes with xfwm4 compositing on / Wayland no (GNOME and KWin have their own magnifiers) / container desktop yes if xfwm4 compositing runs on Xvnc (needs-testing).
- Effort: S
- Demo impact: 4
- Evidence: docs: https://gitlab.xfce.org/xfce/xfwm4/-/raw/master/defaults/defaults (the three defaults). The Alt+wheel binding and the 1:1 floor are from memory; the xfwm4 docs page does not describe them: needs-testing.
- Risks: needs xfwm4's compositor, so it cannot run together with the picom-based effects (DS-07b, DS-09, DS-20 to DS-23). If the volunteer holds Alt or scrolls during the synthetic gesture the zoom level ends up off; the undo over-scrolls to compensate.

### DS-18 Resolution drop

- Experience: the desktop drops to 800x600 and everything is chunky and cramped.
- Mechanism: RandR mode change (Xorg, Xvnc) or screen resize (Xvfb).
- Enable: `xrandr --output $OUT --mode 800x600` (Xvfb: `xrandr --fb 800x600`)
- Undo: `xrandr --output $OUT --mode $MODE0` (Xvfb: `xrandr --fb $SIZE0`)
- Observe: `xdpyinfo | grep dimensions` reports 800x600; screenshot size changes.
- Privileges: session user.
- Works on: X11 yes / Wayland no / container desktop yes (both Xvfb and Xvnc implement screen resize; Xvfb only up to its start-up size).
- Effort: S
- Demo impact: 3
- Evidence: docs: https://raw.githubusercontent.com/X11Libre/xserver/master/hw/vfb/InitOutput.c (`rrScreenSetSize`, size range up to the initial size); docs: https://raw.githubusercontent.com/TigerVNC/tigervnc/master/unix/xserver/hw/vnc/xvnc.c (`rrScreenSetSize`, `rrCrtcSet`, "We have no hardware so any mode works")
- Risks: the WM moves and resizes windows to fit and does not restore them on undo: journal geometries. UTM's dynamic-resolution feature (SPICE agent) may fight or revert the change: turn automatic resizing off for the demo. FLASH: mode switch may blank briefly.

### DS-19 Panning oversized desktop

- Experience: the desktop becomes twice as big as the screen and the view slides around as the mouse nears an edge.
- Mechanism: RandR panning. Man page: "As soon as panning is enabled, the CRTC position can change with every pointer move."
- Enable: `xrandr --output $OUT --panning 2560x1600`
- Undo: `xrandr --output $OUT --panning 0x0; xrandr --fb $SIZE0`
- Observe: `xdpyinfo | grep dimensions` shows 2560x1600 while the mode stays `$MODE0`; moving to the right edge scrolls the view.
- Privileges: session user.
- Works on: X11 yes on Xorg (needs-testing on virtio-gpu) / Wayland no / container desktop no (panning is a CRTC feature the virtual servers do not implement).
- Effort: S
- Demo impact: 3
- Evidence: docs: https://manpages.debian.org/trixie/x11-xserver-utils/xrandr.1.en.html
- Risks: FLASH: CRTC reconfiguration may blank briefly; rate-limit. Panel and wallpaper re-layout to the larger screen; maximised windows become huge. Undo shrinks the screen again and the WM re-fits windows (journal geometries).

### DS-20 Colour inversion

- Experience: every window is shown in negative.
- Mechanism: picom paints matching windows inverted (`invert-color-include`, or `invert-color = true` in a v12 rule). picom must be the compositing manager (xfwm4 compositing off).
- Enable: write our own config, e.g. `/run/user/$UID/oos-picom.conf` containing `backend = "xrender"; invert-color-include = [ "bounding_shaped || !bounding_shaped" ];`, with picom started as `picom --config /run/user/$UID/oos-picom.conf`, then `pkill -USR1 -x picom` (man page: "picom reinitializes itself upon receiving SIGUSR1").
- Undo: rewrite the config without the invert line, `pkill -USR1 -x picom`.
- Observe: `shot a.png` before and after: mean brightness flips (`convert a.png -colorspace Gray -format "%[fx:mean]" info:` goes from about 0.8 to about 0.2 on a light theme).
- Privileges: session user.
- Works on: X11 yes / Wayland no (KWin has an Invert effect; GNOME needs an extension) / container desktop yes with picom xrender on Xvnc (needs-testing).
- Effort: M
- Demo impact: 4
- Evidence: docs: https://raw.githubusercontent.com/yshui/picom/next/man/picom.1.adoc ("Specify a list of conditions of windows that should be painted with inverted color"; "Resource-hogging, and is not well tested"); docs: https://manpages.debian.org/trixie/picom/picom.1.en.html
- Risks: FLASH: inversion is the largest possible luminance change; hard-limit to one toggle per 2 s whatever the audience does. The match-all condition is my construction, unexecuted. Whether the xrender backend inverts is not stated explicitly in the man page (it only says glx is much faster at it): needs-testing. Reinitialising picom repaints the screen once.

### DS-21 Hue drift / channel swap / greyscale

- Experience: colours slowly rotate through the rainbow, or red and blue swap, or the desktop fades to grey.
- Mechanism: picom custom GLSL fragment shader per window (`window-shader-fg`), with uniforms `tex`, `time` (ms), `opacity`, and the helper `default_post_processing()`. glx backend only.
- Enable: config `backend = "glx"; window-shader-fg = "/run/user/UID/oos.glsl";` with e.g. `#version 330` / `in vec2 texcoord; uniform sampler2D tex; uniform float time; vec4 default_post_processing(vec4 c); vec4 window_shader(){ vec4 c = texelFetch(tex, ivec2(texcoord), 0); float k = 0.5 + 0.5*sin(time/8000.0); c.rgb = mix(c.rgb, c.brg, k); return default_post_processing(c); }` then `pkill -USR1 -x picom`.
- Undo: remove the `window-shader-fg` line, `pkill -USR1 -x picom`.
- Observe: `shot` twice 4 s apart: the same static pixel changes hue; channel means differ.
- Privileges: session user.
- Works on: X11 yes if GLX works (llvmpipe: needs-testing) / Wayland no / container desktop partial (needs software GLX on Xvnc/Xvfb: needs-testing).
- Effort: M
- Demo impact: 4
- Evidence: docs: https://raw.githubusercontent.com/yshui/picom/next/man/picom.1.adoc ("The xrender backend doesn't support shader at all"; glx "requires proper OpenGL 3.3 support"); docs: https://www.github.com/yshui/picom/issues/1218 [search summary only] (redraw bugs with glx on llvmpipe in a VM); docs: https://bbs.archlinux.org/viewtopic.php?id=268883 [search summary only]
- Risks: without GL acceleration the glx backend runs on llvmpipe and has known redraw glitches; this is the effect most likely to fail on the baseline. Shader text above is unexecuted. Ubuntu 24.04 ships picom 10.2 and Debian 13 ships 12.5: confirm the shader option exists in 10.2 before choosing Ubuntu. Slow drift only: never animate colour faster than 3 Hz.

### DS-22 Tint / night-light drift / dimming

- Experience: over a minute the screen creeps towards orange, or gets dimmer, so slowly nobody notices until it is absurd.
- Mechanism: (a) portable: full-screen ARGB click-through layer filled with `rgba(255,120,0,a)` or `rgba(0,0,0,a)`, with `a` ramped slowly; needs a compositor. (b) VM-only alternative: `xrandr --output $OUT --gamma 1:0.8:0.6 --brightness 0.8`.
- Enable: (a) agent: `Layer(0, 0, W, H-1, fill_rgba, opacity=0.99)` with a timer raising alpha by 0.01 per second; (b) the xrandr command above.
- Undo: (a) destroy the layer; (b) `xrandr --output $OUT --gamma 1:1:1 --brightness 1`
- Observe: (a) `shot`: red/blue channel mean ratio rises compared with the baseline screenshot. (b) `xrandr --verbose | grep -E "Gamma|Brightness"` shows the values, but the picture must be checked by eye or host capture, because the virtual servers accept gamma and ignore it.
- Privileges: session user.
- Works on: X11 yes for (a) with a compositor; (b) unlikely on virtio-gpu / Wayland no (compositors have their own night light) / container desktop yes for (a) with a compositor; (b) no (Xvnc: "We don't actually support gamma, but xrandr complains when it is missing"; Xvfb: "Set gamma to avoid xrandr complaints").
- Effort: S
- Demo impact: 3
- Evidence: docs: https://raw.githubusercontent.com/TigerVNC/tigervnc/master/unix/xserver/hw/vnc/xvnc.c ; docs: https://raw.githubusercontent.com/X11Libre/xserver/master/hw/vfb/InitOutput.c ; docs: https://gitlab.freedesktop.org/virgl/virglrenderer/issues/71 [search summary only] (guest gamma changes are not applied on the host side) ; docs: https://manpages.debian.org/trixie/x11-xserver-utils/xrandr.1.en.html (`--brightness` is "a software only modification" of gamma)
- Risks: (b) contradicts the baseline: do not plan on gamma, `xcalib`, redshift or gammastep in a VM or container. (a) full-screen alpha blending in software costs frame rate. FLASH: ramp, never toggle dim/bright quickly.

### DS-23 Blur ("needs glasses")

- Experience: the desktop goes out of focus, optionally everywhere except near the pointer.
- Mechanism: picom blurs whatever is behind semi-transparent/ARGB windows (`blur-background`). Map an almost fully transparent full-screen click-through layer; everything under it is blurred. Shape a hole in the layer for a "clear spot".
- Enable: config `blur-method = "box"; blur-size = 9; blur-background = true;` + `pkill -USR1 -x picom`, then agent `Layer(0, 0, W, H-1, fill_rgba(0,0,0,0.02), opacity=0.99)`.
- Undo: destroy the layer; remove the blur lines; `pkill -USR1 -x picom`.
- Observe: `shot`: edge energy collapses (`convert a.png -edge 1 -format "%[fx:mean]" info:` drops sharply against the baseline).
- Privileges: session user.
- Works on: X11 yes (needs-testing for speed) / Wayland no / container desktop yes with picom (needs-testing).
- Effort: M
- Demo impact: 4
- Evidence: docs: https://manpages.debian.org/trixie/picom/picom.1.en.html (methods none, gaussian, box, kernel, dual_kawase; `--blur-background` is "Bad in performance")
- Risks: FLASH: reinitialising picom (`SIGUSR1`) repaints the whole screen once; rate-limit toggles. Full-screen blur on software rendering may fall to single-digit fps (estimate). Without an exclude rule, other translucent windows blur too. picom 10.2 (Ubuntu) restricts some blur methods to the then-experimental backends.

### DS-24 Ghost windows

- Experience: the active window (or all inactive ones) fades to 30% so text from the window behind bleeds through.
- Mechanism: EWMH `_NET_WM_WINDOW_OPACITY` (cardinal, 0 to 0xFFFFFFFF), honoured by xfwm4's compositor and by picom.
- Enable: `xprop -id $W -f _NET_WM_WINDOW_OPACITY 32c -set _NET_WM_WINDOW_OPACITY 0x4CCCCCCC`
- Undo: `xprop -id $W -remove _NET_WM_WINDOW_OPACITY`
- Observe: `xprop -id $W _NET_WM_WINDOW_OPACITY` prints the value; `shot` shows the background through the window (pixel diff inside the window rectangle).
- Privileges: session user.
- Works on: X11 yes with any compositor / Wayland no / container desktop yes with a compositor.
- Effort: S
- Demo impact: 3
- Evidence: docs: https://manpages.debian.org/trixie/picom/picom.1.en.html (picom-trans and opacity handling); docs: https://gitlab.xfce.org/xfce/xfwm4/-/raw/master/defaults/defaults (`inactive_opacity`, `frame_opacity`, `move_opacity`, `popup_opacity` for global variants)
- Risks: non-persistent (the property dies with the window). The global variant via `xfconf-query -c xfwm4 -p /general/inactive_opacity -s 40` is written to disk: journal and restore. No effect at all without a compositor.

### DS-25 Drifting windows

- Experience: the window the volunteer is working in slides slowly across the screen, a pixel or two per tick, and has to be chased.
- Mechanism: periodic `ConfigureWindow` via `xdotool windowmove --relative` (or python-xlib).
- Enable: `eval "$(xdotool getwindowgeometry --shell $W)"; X0=$X; Y0=$Y; touch /run/user/$UID/oos-drift; while [ -e /run/user/$UID/oos-drift ]; do xdotool windowmove --relative $W 2 1; sleep 0.05; done`
- Undo: `rm /run/user/$UID/oos-drift` then move back to the recorded position with the decoration-offset calibration from PoC 3.
- Observe: `xdotool getwindowgeometry $W` twice, 1 s apart: position differs by about 40 px; after undo it equals the recorded `X0,Y0`.
- Privileges: session user.
- Works on: X11 yes / Wayland no (clients cannot position other windows) / container desktop yes.
- Effort: S
- Demo impact: 4
- Evidence: docs: https://manpages.debian.org/trixie/xdotool/xdotool.1.en.html (`windowmove [options] [window] x y`, `--relative`, `--sync`)
- Risks: maximised windows do not move: unmaximise first (`wmctrl -i -r $W -b remove,maximized_vert,maximized_horz`) and re-add on undo. Clamp to the screen so the window cannot leave it. Exact undo needs the frame-offset calibration (see Pitfalls).

### DS-26 Window runs away from cursor

- Experience: whenever the pointer gets within 250 px of the window, the window jumps away.
- Mechanism: poll pointer and window geometry at 20 Hz; if close, move the window a step directly away, clamped to the screen.
- Enable: `runaway.sh` in PoC 3.
- Undo: remove the flag file; the script restores the recorded position.
- Observe: `xdotool mousemove` onto the window centre, then `xdotool getwindowgeometry $W` shows a new position within 100 ms.
- Privileges: session user.
- Works on: X11 yes / Wayland no / container desktop yes.
- Effort: S
- Demo impact: 5
- Evidence: docs: https://manpages.debian.org/trixie/xdotool/xdotool.1.en.html (`getmouselocation [--shell]`, `getwindowgeometry --shell`, `windowmove`)
- Risks: makes the window unusable; use a short TTL or let it "tire" after a few escapes. A cornered window oscillates: add a cooldown so it moves at most 3 times per second.

### DS-27 Window earthquake

- Experience: every window trembles a few pixels, as if the desk were shaking.
- Mechanism: apply small alternating offsets to each managed window, then return it to its recorded position.
- Enable: `for i in 1 2 3 4 5 6; do for w in $(wmctrl -l | awk '{print $1}'); do xdotool windowmove --relative $w $(( (i%2)*12-6 )) 0; done; sleep 0.35; done`
- Undo: loop ends by itself; restore each window to its journalled geometry.
- Observe: geometry samples during the loop alternate by 6 px; after it, they equal the journal.
- Privileges: session user.
- Works on: X11 yes / Wayland no / container desktop yes.
- Effort: S
- Demo impact: 3
- Evidence: docs: https://manpages.debian.org/trixie/xdotool/xdotool.1.en.html ; docs: https://manpages.debian.org/trixie/wmctrl/wmctrl.1.en.html
- Risks: FLASH/motion: keep the oscillation at or below 3 Hz (0.35 s per step above) and the amplitude small; high-contrast edges shaking fast are uncomfortable to watch. Odd numbers of relative steps leave a residual offset: always restore from the journal.

### DS-28 Window swap / shuffle

- Experience: the two windows the volunteer is using trade places and sizes mid-task.
- Mechanism: read both geometries, apply each to the other with `wmctrl -e`.
- Enable: `A=$(wmctrl -lG | awk 'NR==1{print $1" "$3","$4","$5","$6}')` (same for B), then `wmctrl -i -r $IDA -e 0,$GEOM_B; wmctrl -i -r $IDB -e 0,$GEOM_A`
- Undo: apply the journalled original geometries the same way.
- Observe: `wmctrl -lG` shows the two rows' geometry columns exchanged.
- Privileges: session user.
- Works on: X11 yes / Wayland no / container desktop yes.
- Effort: S
- Demo impact: 4
- Evidence: docs: https://manpages.debian.org/trixie/wmctrl/wmctrl.1.en.html (`-e g,x,y,w,h`; `-1` keeps a value; `-i` numeric id)
- Risks: `wmctrl -lG` positions can be offset by the decoration size relative to what `-e` expects: calibrate once (Pitfalls). Maximised or tiled windows ignore moves.

### DS-29 Lying window titles

- Experience: the browser is titled "Mousepad", the terminal says "(Not Responding)", two windows swap names.
- Mechanism: overwrite `WM_NAME`/`_NET_WM_NAME`.
- Enable: `OLD=$(xdotool getwindowname $W); xdotool set_window --name "Terminal (Not Responding)" $W`
- Undo: `[ "$(xdotool getwindowname $W)" = "Terminal (Not Responding)" ] && xdotool set_window --name "$OLD" $W` (restore only if the title is still our fake one; if the application has already rewritten it there is nothing left to undo)
- Observe: `xdotool getwindowname $W` and the title bar and panel task button show the new text (`shot`).
- Privileges: session user.
- Works on: X11 yes / Wayland no / container desktop yes.
- Effort: S
- Demo impact: 3
- Evidence: docs: https://manpages.debian.org/trixie/xdotool/xdotool.1.en.html (`set_window [options] [windowid=%1]`, `--name newname`); docs: https://manpages.debian.org/trixie/wmctrl/wmctrl.1.en.html (`-N`, `-T`)
- Risks: applications rewrite their own title (browser tab change, editor save), which silently ends the effect and makes the recorded `OLD` stale; that is why the undo is conditional. An unconditional restore would itself write a wrong title.

### DS-30 Random minimise / shade / always-on-top

- Experience: the working window rolls up into its title bar, vanishes to the panel, or an unrelated window pins itself on top.
- Mechanism: EWMH state changes.
- Enable: `wmctrl -i -r $W -b add,shaded` ; `wmctrl -i -r $OTHER -b add,above` ; `xdotool windowminimize $W`
- Undo: `wmctrl -i -r $W -b remove,shaded` ; `wmctrl -i -r $OTHER -b remove,above` ; `xdotool windowmap --sync $W` (or `xdotool windowactivate $W`)
- Observe: `xprop -id $W _NET_WM_STATE` lists `_NET_WM_STATE_SHADED` / `_NET_WM_STATE_ABOVE` / `_NET_WM_STATE_HIDDEN`; `shot` shows the rolled-up or missing window.
- Privileges: session user.
- Works on: X11 yes / Wayland no / container desktop yes.
- Effort: S
- Demo impact: 3
- Evidence: docs: https://manpages.debian.org/trixie/wmctrl/wmctrl.1.en.html (properties "modal, sticky, maximized_vert, maximized_horz, shaded, skip_taskbar, skip_pager, hidden, fullscreen, above and below"); docs: https://manpages.debian.org/trixie/xdotool/xdotool.1.en.html
- Risks: FLASH: a large window vanishing and reappearing under toggle-spam is a big luminance change; at most one state change per 2 s. Record the previous state so the undo does not clear a state the user set themselves. Restoring a minimised window also changes focus.

### DS-31 Focus and workspace hijack

- Experience: focus jumps to another window mid-sentence, or the whole desktop flips to an empty workspace and back.
- Mechanism: `_NET_ACTIVE_WINDOW` and `_NET_CURRENT_DESKTOP` requests.
- Enable: `PREV=$(xdotool getactivewindow); xdotool windowactivate $(wmctrl -l | awk '{print $1}' | shuf -n1)` ; `CUR=$(xdotool get_desktop); xdotool set_desktop $(( (CUR+1) % $(xdotool get_num_desktops) ))`
- Undo: `xdotool windowactivate $PREV` ; `xdotool set_desktop $CUR`
- Observe: `xdotool getactivewindow` / `xdotool get_desktop` change and change back.
- Privileges: session user.
- Works on: X11 yes / Wayland no / container desktop yes.
- Effort: S
- Demo impact: 3
- Evidence: docs: https://manpages.debian.org/trixie/xdotool/xdotool.1.en.html (`windowactivate`, `set_desktop`, `get_desktop`, `get_num_desktops`)
- Risks: NO CLEAN UNDO for the focus-steal half: keystrokes typed during the hijack go to the wrong window (possibly a terminal) and stay there; restoring focus does not take them back. Only steal focus to a harmless decoy window of our own, or drop that half. The workspace flip is cleanly reversible. Overlaps with the input track: coordinate. FLASH: do not cycle workspaces faster than once per 2 s. xfwm4 defaults to 4 workspaces; with 1 workspace the switch is a no-op.

### DS-32 Wobbly windows

- Experience: windows wobble like jelly when dragged.
- Mechanism: replace xfwm4 with compiz and its wobbly plugin.
- Enable: `compiz --replace ccp &` (wobbly plugin enabled in the compiz profile beforehand)
- Undo: `xfwm4 --replace &`
- Observe: `wmctrl -m` reports the window manager name (Compiz, then Xfwm4); drag a window and watch.
- Privileges: session user; packages installed at provisioning.
- Works on: X11 partial (needs working GL; llvmpipe only on the baseline) / Wayland no (KWin and Wayfire have their own wobbly effects) / container desktop no in practice (software GLX in Xvnc/Xvfb, untested).
- Effort: L
- Demo impact: 4
- Evidence: docs: https://packages.debian.org/trixie/compiz-core (2:0.8.18-8, arm64 listed, depends on libgl1); docs: https://packages.ubuntu.com/noble/compiz-core (0.9.14.2, universe, arm64 listed)
- Risks: NO CLEAN UNDO: swapping window managers resets decorations, focus and possibly window positions, and `xfwm4 --replace` does not restore them exactly. FLASH: each swap repaints the whole screen. The swap is slow and compiz on llvmpipe may be unusable. Not recommended; listed for completeness.

### DS-33 Wrong-way window animations

- Experience: new windows fly in from the wrong side in slow motion and take two seconds to close.
- Mechanism: picom 12 `animations` with presets `slide-in`, `slide-out`, `fly-in`, `fly-out`, `appear`, `disappear` and a `duration`.
- Enable: config `animations = ({ triggers = ["open","show"]; preset = "fly-in"; direction = "right"; duration = 1.5; }, { triggers = ["close","hide"]; preset = "slide-out"; direction = "up"; duration = 2; });` + `pkill -USR1 -x picom`
- Undo: remove the block; `pkill -USR1 -x picom`.
- Observe: open `xterm` while taking screenshots 200 ms apart: the window is at intermediate positions.
- Privileges: session user.
- Works on: X11 yes on Debian 13 (picom 12.5); no on Ubuntu 24.04 (picom 10.2 predates this animation system) / Wayland no / container desktop yes with picom 12 (needs-testing).
- Effort: M
- Demo impact: 3
- Evidence: docs: https://raw.githubusercontent.com/yshui/picom/next/man/picom.1.adoc (triggers open, close, show, hide, ...; presets slide-in/out, fly-in/out, appear/disappear); docs: https://packages.debian.org/trixie/picom (12.5-1); docs: https://packages.ubuntu.com/noble/picom (10.2-3build2)
- Risks: FLASH: reinitialising picom repaints the whole screen once; rate-limit toggles. Config syntax above is from the next-branch man page and unexecuted against 12.5. Software rendering makes animations choppy (which arguably suits the theme).

### DS-34 Decoration chaos

- Experience: close/minimise/maximise buttons jump to the other side, titles become huge or right-aligned.
- Mechanism: xfwm4 xfconf keys (`/general/button_layout`, `/general/title_font`, `/general/title_alignment`, `/general/theme`); xfwm4 applies them live.
- Enable: `xf_set xfwm4 /general/button_layout string "CMH|O"` ; `xf_set xfwm4 /general/title_font string "Sans Bold 26"`
- Undo: `xf_undo xfwm4 /general/button_layout` ; `xf_undo xfwm4 /general/title_font`
- Observe: `xfconf-query -c xfwm4 -p /general/button_layout` and a `shot` crop of a title bar differ from the baseline.
- Privileges: session user with the session D-Bus.
- Works on: X11 yes / Wayland no (xfwm4 is X11-only) / container desktop yes if xfconfd runs (session bus present).
- Effort: S
- Demo impact: 3
- Evidence: docs: https://gitlab.xfce.org/xfce/xfwm4/-/raw/master/defaults/defaults (`button_layout=O|SHMC`, `title_font=Sans Bold 9`, `title_alignment=center`, `theme=Default`)
- Risks: PERSISTENT: xfconf writes to the user's config on disk, so a crash leaves the change in place after reboot. Use the `xf_set`/`xf_undo` helpers (journal on disk, reset with `-r` if the key was unset) and replay the journal at agent start. Client-side-decorated (GTK header bar) windows ignore xfwm4 decoration settings.

### DS-35 Theme / icon flip

- Experience: the whole desktop flips between light and dark, or all icons change to another set.
- Mechanism: xfconf `xsettings` channel, pushed to applications live over XSETTINGS by xfsettingsd.
- Enable: `xf_set xsettings /Net/ThemeName string Adwaita-dark` ; icons: `xf_set xsettings /Net/IconThemeName string <installed theme>`
- Undo: `xf_undo xsettings /Net/ThemeName` ; `xf_undo xsettings /Net/IconThemeName`
- Observe: `shot` mean brightness changes strongly; `xfconf-query -c xsettings -p /Net/ThemeName` returns the new name.
- Privileges: session user with the session D-Bus.
- Works on: X11 yes / Wayland partial (xfsettingsd is X11; other desktops use gsettings) / container desktop yes if xfsettingsd runs.
- Effort: S
- Demo impact: 3
- Evidence: docs: https://gitlab.xfce.org/xfce/xfce4-settings/-/raw/master/xfsettingsd/xsettings.xml (`Net/ThemeName` default Adwaita, `Net/IconThemeName` default Adwaita)
- Risks: PERSISTENT (journal as DS-34). FLASH: a light/dark flip changes the luminance of the whole screen: at most one flip per 2 s. Only themes installed in the image can be selected; non-GTK apps do not follow.

### DS-36 Font and DPI drift

- Experience: the interface font turns into a large italic serif, or all text grows a little every few seconds until nothing fits.
- Mechanism: xfconf `xsettings` `/Gtk/FontName` and `/Xft/DPI`.
- Enable: `for d in 104 112 120 128 136; do xf_set xsettings /Xft/DPI int $d; sleep 5; done` ; `xf_set xsettings /Gtk/FontName string "Serif Italic 13"`
- Undo: `xf_undo xsettings /Xft/DPI` ; `xf_undo xsettings /Gtk/FontName` (restores the first journalled value, i.e. the pre-demo one)
- Observe: `shot` crop of a menu: text height grows; `xrdb -query | grep dpi` and `xfconf-query` reflect the value.
- Privileges: session user with the session D-Bus.
- Works on: X11 yes / Wayland partial (different settings daemon) / container desktop yes if xfsettingsd runs.
- Effort: S
- Demo impact: 4
- Evidence: docs: https://gitlab.xfce.org/xfce/xfce4-settings/-/raw/master/xfsettingsd/xsettings.xml (`Gtk/FontName` default "Sans 10", `Xft/DPI` default 96, type int)
- Risks: PERSISTENT (journal as DS-34). Each step relayouts every GTK app (CPU spike in a software-rendered guest): 5 s between steps. `/Xft/DPI` may be unset on a fresh profile: `xf_undo` then resets it with `-r` instead of writing a value.

### DS-37 Wallpaper swap, panel teleport

- Experience: the wallpaper changes to something else; the panel jumps from the top edge to the bottom.
- Mechanism: xfconf `xfce4-desktop` (`.../last-image`) and `xfce4-panel` (`/panels/panel-1/position`).
- Enable: `P=$(xfconf-query -c xfce4-desktop -l | grep last-image | head -1); xf_set xfce4-desktop $P string /usr/share/backgrounds/other.png` ; panel: `xf_set xfce4-panel /panels/panel-1/position string "p=8;x=0;y=0"`
- Undo: `xf_undo xfce4-desktop $P` ; `xf_undo xfce4-panel /panels/panel-1/position`
- Observe: `shot` differs over the whole background; the panel strip moves from the top rows to the bottom rows of the screenshot.
- Privileges: session user with the session D-Bus.
- Works on: X11 yes / Wayland no for this mechanism / container desktop yes if xfdesktop and xfce4-panel run.
- Effort: S
- Demo impact: 2
- Evidence: property paths and the `p=...` position codes are from memory, no page fetched this session: needs-testing (discover real paths with `xfconf-query -c xfce4-desktop -l` and `xfconf-query -c xfce4-panel -lv`).
- Risks: PERSISTENT (journal as DS-34). FLASH: a wallpaper change alters the luminance of most of the screen; same 2 s rate limit. The monitor part of the wallpaper property path contains the output name, which differs between virtio-gpu, Xvnc and Xvfb. A locked panel ignores position changes.

### DS-38 Fake alerts and out-of-sync subtitles

- Experience: a banner announces "xX_Row3_Xx spent 500 credits: MIRROR CURSOR"; subtitles describe what the volunteer did three seconds ago; a notification warns "Battery 2%" on a VM.
- Mechanism: click-through text windows drawn with Pango/cairo (bottom subtitle bar, top alert banner), plus real desktop notifications through `notify-send` (xfce4-notifyd).
- Enable: `python3 overlay.py subtitle "[types the wrong password, confidently]"` ; `notify-send -t 4000 -i battery-caution "Battery critically low" "2% remaining"`
- Undo: layers destroy themselves after their timeout (or on SIGTERM); notifications expire after `-t` ms.
- Observe: `shot` contains the banner text region (non-background pixels in the bottom strip); `xwininfo -root -tree | grep oos-layer`.
- Privileges: session user.
- Works on: X11 yes / Wayland partial (`notify-send` works anywhere; the overlay needs layer-shell on wlroots) / container desktop yes.
- Effort: M
- Demo impact: 5
- Evidence: docs: https://shallowsky.com/blog/2017/Apr/06 [search summary only] (click-through via input shape); `notify-send` usage from memory (libnotify-bin), not fetched this session.
- Risks: keep fake alerts obviously comedic; no fake password or security prompts. This layer doubles as the on-projector "alert board", so give it a fixed screen region that other effects (freeze tiles, spotlight) do not cover. Delayed subtitles need an action feed from the input track.

### DS-39 Viewer-side transforms (container shortcut)

- Experience: in the container MVP, the desktop seen in the browser rotates, skews, blurs, inverts, hue-shifts or runs seconds late.
- Mechanism: the container desktop is viewed through our own noVNC page. CSS on the noVNC canvas (`transform: rotate(180deg) skewX(8deg)`, `filter: blur(2px) hue-rotate(90deg) invert(1)`, slow `transition`s) and a second canvas showing frames from a JavaScript ring buffer give the geometry, colour and delay effects that Xvnc/Xvfb cannot do with RandR.
- Enable: in the page: `const c = document.querySelector('canvas'); c.style.transition = 'transform 2s, filter 20s'; c.style.transform = 'rotate(180deg)'; c.style.filter = 'hue-rotate(120deg)';`
- Undo: `c.style.transform = ''; c.style.filter = '';`
- Observe: visible in the browser; `getComputedStyle(c).transform` is not `none`. Guest-side screenshots are unchanged by design.
- Privileges: none in the guest; JavaScript in our own viewer page.
- Works on: X11 no (not a guest mechanism) / Wayland no / container desktop yes (only when viewed through our noVNC page; also applies to the VM if the projector shows it through noVNC).
- Effort: S
- Demo impact: 4
- Evidence: docs: https://github.com/novnc/noVNC/blob/master/docs/API.md (RFB properties such as `scaleViewport`, `viewOnly`; the cursor is rendered client-side); standard CSS behaviour otherwise, not fetched.
- Risks: SCOPE FLAG: this runs in the viewer's browser, not in the guest display stack. It only reaches our own page, but the lead should decide whether it fits "inside the VM". Pointer mapping under CSS rotation/skew is probably wrong in noVNC (it maps from the canvas bounding box), which turns into an unplanned input desync: needs-testing. FLASH: `invert` and brightness filters need the same rate limit.

## Recommended implementation approach

**One user-level "display agent" process, many small windows, three optional tiers.**

- **Process model.** A single Python 3 agent started inside the X session as the session user (XFCE autostart or a `systemd --user` unit), so it inherits `DISPLAY`, `XAUTHORITY` and `DBUS_SESSION_BUS_ADDRESS`. The audience control server (other track) talks to it over a Unix socket with JSON lines: `{"effect":"DS-01","on":true,"params":{...},"ttl":15}`. If the main daemon is root, it should not open X itself.
- **Toolkit.** GTK 3 through PyGObject (`python3-gi`, `gir1.2-gtk-3.0`, `python3-gi-cairo`) for anything that draws pictures or text (snapshots, banners, subtitles, tints): it gives cairo, Pango, a main loop and one-call root capture. python-xlib (`python3-xlib`) for protocol-level work: XFixes cursor hide, shaped sprite windows, pointer polling, EWMH window moves. Subprocess calls to `xrandr`, `xfconf-query`, `xdotool`, `wmctrl`, `pkill` for the rest. All are stock Debian/Ubuntu arm64 packages.
- **Layers, not one big overlay.** Each visual effect owns its own override-redirect window with an empty input shape, sized to what it draws (22 px cursor sprite, subtitle bar, frozen tile). This works with no compositor at all, costs nothing when idle, and avoids both full-screen alpha blending and compositor "unredirect full-screen window" behaviour. Only the translucent effects (DS-12, DS-22, DS-23) need a full-screen ARGB layer and therefore a compositor.
- **Screen capture: options and realistic rates (estimates, nothing measured).** A 1280x800 frame is about 4 MB as BGRA. What matters is whether the pixels travel through the X socket or through shared memory, and whether the tool adds the cursor.
  - `Gdk.pixbuf_get_from_window` (used in the PoCs): one call, no extra dependency, an `XGetImage`-style transfer. Fine for one-shot captures (freeze family) and probably 10 to 20 fps for continuous use.
  - XShm (`XShmGetImage` through ctypes/cffi, or a wrapper package): avoids copying through the socket; the fastest in-process option and the one to move to if Gdk is too slow. python-xlib `get_image` + Pillow is the slowest route (pure-Python parsing of 4 MB replies; XShm support in python-xlib was not checked): avoid it for continuous capture.
  - `ffmpeg -f x11grab` (`-framerate`, `-video_size`, `-draw_mouse`, `-window_id`): a separate process that captures and draws the pointer itself; good for piping a stream to a viewer, awkward for per-frame effects inside our own process.
  - GStreamer `ximagesrc` (`use-damage=true` and `show-pointer=true` by default, `xid=` for one window): uses XDamage to fetch only changed regions, the most CPU-friendly choice for a mostly static desktop, at the price of a GStreamer dependency.
  - None of these excludes our own windows from the picture (Pitfall 3); they differ only in cost.
- **Pointer tracking: poll, do not subscribe.** `XQueryPointer` at 60 Hz is one tiny round trip per tick, returns absolute root coordinates plus the button mask, and keeps working while another client holds a pointer grab. XInput2 raw motion delivers relative deltas (not positions) and needs event-loop plumbing; it adds nothing for drawing a sprite.
- **Effect interface.** Every effect is an object with `enable(params)`, `disable()`, `verify()` (the Observe check, used by tests and by the control UI to show "active"), a `group` (mutual exclusion: `crtc` for DS-13 to DS-16, DS-18, DS-19; `compositor` for DS-17 against DS-07b/09/20/21/23; `cursor` for DS-01, 02, 04, 05), a `flash_class` flag, and a default TTL after which it disables itself.
- **Journal and panic reset.** Before changing anything that outlives our X connection (xfconf keys, xrandr state, window geometry/state/title, compositor signals), append the previous value to a journal on disk in our own state directory. `disable()` replays that entry. At start-up the agent replays any leftover journal. A single `panic` command runs: `pkill -CONT -x picom`, `$XR_RESET`, destroy all layers, show cursor, restore all journalled windows and xfconf keys. State that lives in our X connection (windows, cursor hides) is removed by the server when the agent exits, which makes crashes self-healing.
- **Tiers.**
  - Tier 0 (MVP; Xorg VM and Xvnc/Xvfb container; no compositor needed): cursor family DS-01 to DS-06, freeze family DS-07a, DS-08, DS-10, window family DS-25 to DS-31, settings family DS-34 to DS-36, alert layer DS-38.
  - Tier 1 (Xorg in the VM only): `xrandr` family DS-13 to DS-16, DS-18, DS-19. Gate each behind a start-up probe (`xrandr --verbose` rotations list, one dry run with immediate reset).
  - Tier 2 (picom as the session compositor, xrender backend, provisioned once with xfwm4 compositing off): DS-07b, DS-09, DS-20, DS-23, DS-24, DS-33; DS-21 only if GLX on llvmpipe behaves.
  - Tier 3 (nested Xephyr session, or viewer-side DS-39 in the container): DS-11 true replay, and whole-screen geometry in the container.
- **Graceful degradation without GPU.** Sprite and snapshot windows are static X windows: essentially free. The xrandr effects are done by the X server. The compositor stop/go trick uses no extra rendering at all. Continuous capture-and-repaint (DS-11, DS-12) and full-screen blur/shader effects are the only expensive ones; run the guest at 1280x800 and expect roughly 10 to 20 fps from them (estimate, to be measured). Apple Silicon with hardware virtualisation gives near-native CPU speed, so software rendering is tolerable, but it is the first thing to benchmark.

## Proof-of-concept snippets

All snippets are **unexecuted sketches** written from the API documentation cited above. Expect small fixes on first run.

### PoC 1: fake cursor (lag, mirror, offset, swarm) with python-xlib

```python
#!/usr/bin/env python3
"""fake_cursor.py lag|mirror|offset|swarm   (apt: python3-xlib)   UNEXECUTED SKETCH
The real pointer keeps working; only what is displayed is wrong."""
import sys, time, math, signal, collections
from Xlib import X, display
from Xlib.ext import shape                      # shape_* methods are registered on windows

MODE = sys.argv[1] if len(sys.argv) > 1 else "lag"
LAG, HZ, SIZE = 0.6, 60, 22
ARROW = [(0, 0), (0, 16), (4, 12), (7, 19), (10, 18), (7, 11), (12, 11)]   # hotspot at 0,0

d = display.Display()
scr = d.screen(); root = scr.root
W, H = scr.width_in_pixels, scr.height_in_pixels
assert d.has_extension("XFIXES") and d.has_extension("SHAPE")
d.xfixes_query_version()                        # must precede any other XFIXES request

def make_sprite():
    w = root.create_window(-100, -100, SIZE, SIZE, 0, scr.root_depth, X.InputOutput, X.CopyFromParent,
                           background_pixel=scr.white_pixel, override_redirect=True,
                           event_mask=X.ExposureMask)
    w.set_wm_name("oos-fake-cursor")
    mask = w.create_pixmap(SIZE, SIZE, 1)       # 1-bit mask: which pixels of the window exist
    g0 = mask.create_gc(foreground=0); mask.fill_rectangle(g0, 0, 0, SIZE, SIZE)
    g1 = mask.create_gc(foreground=1)
    mask.fill_poly(g1, X.Nonconvex, X.CoordModeOrigin, ARROW)
    mask.poly_line(g1, X.CoordModeOrigin, ARROW + [ARROW[0]])
    w.shape_mask(shape.SO.Set, shape.SK.Bounding, 0, 0, mask)                   # visible shape = arrow
    w.shape_rectangles(shape.SO.Set, shape.SK.Input, X.Unsorted, 0, 0, [])      # empty input = click-through
    w.map()
    return w

sprites = [make_sprite() for _ in range(5 if MODE == "swarm" else 1)]
outline = sprites[0].create_gc(foreground=scr.black_pixel, line_width=2)
hide_real = MODE != "swarm"
if hide_real:
    root.xfixes_hide_cursor()                   # server undoes this itself if we die
d.sync()

hist = collections.deque()                      # (time, x, y)
def target(now, x, y, i):
    if MODE == "mirror": return W - 1 - x, y
    if MODE == "offset": return x + 90, y + 60
    if MODE == "swarm":
        a = now * 1.3 + i * 1.26; r = 50 + 22 * i
        return x + int(r * math.cos(a)), y + int(r * math.sin(a))
    while len(hist) > 1 and hist[1][0] <= now - LAG:       # lag: position LAG seconds ago
        hist.popleft()
    return hist[0][1], hist[0][2]

running = True
def stop(*_):
    global running; running = False
signal.signal(signal.SIGTERM, stop); signal.signal(signal.SIGINT, stop)

try:
    while running:
        now = time.monotonic()
        p = root.query_pointer()
        hist.append((now, p.root_x, p.root_y))
        for i, w in enumerate(sprites):
            tx, ty = target(now, p.root_x, p.root_y, i)
            w.configure(x=tx, y=ty, stack_mode=X.Above)     # move and keep on top
        while d.pending_events():
            ev = d.next_event()
            if ev.type == X.Expose:
                ev.window.poly_line(outline, X.CoordModeOrigin, ARROW + [ARROW[0]])
        d.flush()
        time.sleep(1.0 / HZ)
finally:
    for w in sprites: w.destroy()
    if hide_real: root.xfixes_show_cursor()
    d.sync()
```

Upgrade path: copy the live cursor image with `d.xfixes_get_cursor_image(root)` (fields `width`, `height`, `xhot`, `yhot`, `cursor_image` as premultiplied ARGB) and build the mask from its alpha channel, so the sprite matches the real theme and shape.

### PoC 2: click-through layers, screen freeze, subtitles (GTK 3)

```python
#!/usr/bin/env python3
"""overlay.py freeze | freeze-left | subtitle "text"   UNEXECUTED SKETCH
apt: python3-gi gir1.2-gtk-3.0 python3-gi-cairo"""
import sys, signal, gi, cairo
gi.require_version("Gtk", "3.0"); gi.require_version("Gdk", "3.0"); gi.require_version("PangoCairo", "1.0")
from gi.repository import Gtk, Gdk, GLib, Pango, PangoCairo

class Layer(Gtk.Window):
    """Borderless, always-on-top window that never receives input."""
    def __init__(self, x, y, w, h, draw_fn, translucent=False):
        super().__init__(type=Gtk.WindowType.POPUP)          # POPUP = override-redirect, WM ignores it
        self.set_title("oos-layer")
        scr = self.get_screen()
        if translucent and scr.is_composited():
            self.set_visual(scr.get_rgba_visual())           # alpha needs a running compositor
        self.set_app_paintable(True); self.set_accept_focus(False)
        self.connect("draw", lambda _w, cr: (draw_fn(cr), True)[1])
        self.move(x, y); self.resize(w, h)
        self.show_all()
        self.get_window().input_shape_combine_region(cairo.Region(), 0, 0)   # empty input shape
        GLib.timeout_add(500, self._keep_on_top)
    def _keep_on_top(self):
        if self.get_window(): self.get_window().raise_()
        return True

def screen_size():
    s = Gdk.Screen.get_default(); return s.get_width(), s.get_height()

def grab(x, y, w, h):
    """One capture of the root window (no cursor in it). Call BEFORE mapping the layer that will show it."""
    return Gdk.pixbuf_get_from_window(Gdk.get_default_root_window(), x, y, w, h)

def freeze(x, y, w, h):
    pb = grab(x, y, w, h)
    def draw(cr):
        Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0); cr.paint()
    return Layer(x, y, w, h, draw)                           # undo: .destroy()

def subtitle(text, secs=5):
    W, H = screen_size()
    def draw(cr):
        cr.set_source_rgb(0, 0, 0); cr.paint()
        lay = PangoCairo.create_layout(cr)
        lay.set_font_description(Pango.FontDescription("Sans Bold 22")); lay.set_text(text, -1)
        cr.set_source_rgb(1, 1, 0.35); cr.move_to(16, 10); PangoCairo.show_layout(cr, lay)
    layer = Layer(W // 8, H - 96, W * 3 // 4, 60, draw)
    GLib.timeout_add_seconds(secs, Gtk.main_quit)
    return layer

if __name__ == "__main__":
    W, H = screen_size()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "freeze"
    if cmd == "freeze":        keep = freeze(0, 0, W, H - 1)     # 1 px short: see Pitfalls (unredirect)
    elif cmd == "freeze-left": keep = freeze(0, 0, W // 2, H)
    else:                      keep = subtitle(" ".join(sys.argv[2:]) or "[out of sync]")
    for sig in (signal.SIGTERM, signal.SIGINT):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, Gtk.main_quit)
    Gtk.main()                                               # exit destroys the window = exact undo
```

### PoC 3: window runs away from the cursor, with exact position restore (shell)

```sh
#!/bin/sh
# runaway.sh   UNEXECUTED SKETCH   (apt: xdotool)   stop with: rm /run/user/$(id -u)/oos-runaway
FLAG=/run/user/$(id -u)/oos-runaway; touch "$FLAG"
W=$(xdotool getactivewindow)
eval "$(xdotool getwindowgeometry --shell "$W")"; X0=$X; Y0=$Y
# calibrate the offset this window manager adds between "get" and "move" coordinates
xdotool windowmove --sync "$W" "$X0" "$Y0"
eval "$(xdotool getwindowgeometry --shell "$W")"; DX=$((X - X0)); DY=$((Y - Y0))
mv_to() { xdotool windowmove "$W" $(( $1 - DX )) $(( $2 - DY )); }
mv_to "$X0" "$Y0"
SW=$(xdpyinfo | awk '/dimensions/{split($2,a,"x"); print a[1]}')
SH=$(xdpyinfo | awk '/dimensions/{split($2,a,"x"); print a[2]}')
while [ -e "$FLAG" ]; do
  eval "$(xdotool getmouselocation --shell)"; MX=$X; MY=$Y
  eval "$(xdotool getwindowgeometry --shell "$W")"
  CX=$((X + WIDTH / 2)); CY=$((Y + HEIGHT / 2))
  if [ $(( (MX-CX)*(MX-CX) + (MY-CY)*(MY-CY) )) -lt $((260*260)) ]; then
    NX=$X; NY=$Y
    [ "$CX" -ge "$MX" ] && NX=$((X + 60)) || NX=$((X - 60))
    [ "$CY" -ge "$MY" ] && NY=$((Y + 45)) || NY=$((Y - 45))
    [ "$NX" -lt 0 ] && NX=$((SW - WIDTH)); [ "$NX" -gt $((SW - WIDTH)) ] && NX=0      # wrap at edges
    [ "$NY" -lt 30 ] && NY=$((SH - HEIGHT)); [ "$NY" -gt $((SH - HEIGHT)) ] && NY=30
    mv_to "$NX" "$NY"; sleep 0.35                         # at most ~3 jumps per second
  fi
  sleep 0.05
done
mv_to "$X0" "$Y0"                                         # exact undo
```

### PoC 4: whole-screen freeze and low frame rate by pausing the compositor (shell)

```sh
# UNEXECUTED SKETCH. Prerequisite (provisioning, once): picom is the compositing manager:
#   xfconf-query -c xfwm4 -p /general/use_compositing -s false
#   picom --backend xrender --config /run/user/$(id -u)/oos-picom.conf &
pkill -STOP -x picom          # freeze: picture stops, input and the cursor stay live
pkill -CONT -x picom          # undo

# 2 fps slideshow
F=/run/user/$(id -u)/oos-lowfps; touch "$F"
while [ -e "$F" ]; do pkill -CONT -x picom; sleep 0.06; pkill -STOP -x picom; sleep 0.44; done
pkill -CONT -x picom          # undo: rm "$F"  (loop exits and resumes picom)
```

### PoC 5: xrandr effects with probe, verification and reset (shell)

```sh
#!/bin/sh
# xr.sh rotate|mirror|tilt|reset   UNEXECUTED SKETCH
OUT=$(xrandr --query | awk '/ connected/{print $1; exit}')
STATE=/run/user/$(id -u)/oos-xrandr.mode
[ -e "$STATE" ] || xrandr --query | awk '/\*/{print $1; exit}' > "$STATE"     # journal the original mode once
MODE0=$(cat "$STATE")
reset() { xrandr --output "$OUT" --mode "$MODE0" --rotate normal --reflect normal --transform none \
                 --panning 0x0 --gamma 1:1:1 --brightness 1; }
can_rotate() { xrandr --verbose | grep -A1 "^$OUT" | grep -q inverted; }      # server lists supported rotations
case "$1" in
  rotate) can_rotate || { echo "rotation unsupported on $OUT (Xvfb/Xvnc?)"; exit 2; }
          timeout 5 xrandr --output "$OUT" --rotate inverted || { reset; exit 3; } ;;   # timeout: QEMU issue 884
  mirror) timeout 5 xrandr --output "$OUT" --reflect x || { reset; exit 3; } ;;
  tilt)   timeout 5 xrandr --output "$OUT" --transform 0.9986,-0.0523,0,0.0523,0.9986,0,0,0,1 || { reset; exit 3; } ;;
  reset)  reset ;;
esac
xrandr --query | grep "^$OUT"            # Observe: shows "inverted" / "X axis"; confirm the picture from the host side
```

### PoC 6: delayed screen replay on a nested session (GTK 3)

```python
#!/usr/bin/env python3
"""replay.py SECONDS   UNEXECUTED SKETCH.  Runs on the OUTER display (:0); the volunteer's session runs in
Xephyr :1, whose window sits at 0,0 on :0.  Shows :1 as it was SECONDS ago; input falls through to Xephyr."""
import sys, time, collections, signal, gi, cairo
gi.require_version("Gtk", "3.0"); gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk, GLib

DELAY = float(sys.argv[1]) if len(sys.argv) > 1 else 3.0
FPS = 10
inner = Gdk.Display.open(":1")                          # capture source: can never contain our own window
src = inner.get_default_screen().get_root_window()
W, H = src.get_width(), src.get_height()
frames = collections.deque()                            # (timestamp, pixbuf): about 3 MB each at 1280x800
current = None

win = Gtk.Window(type=Gtk.WindowType.POPUP); win.set_title("oos-replay"); win.set_app_paintable(True)
def draw(_w, cr):
    if current is not None:
        Gdk.cairo_set_source_pixbuf(cr, current, 0, 0); cr.paint()
    return True
win.connect("draw", draw); win.move(0, 0); win.resize(W, H); win.show_all()
win.get_window().input_shape_combine_region(cairo.Region(), 0, 0)

def tick():
    global current
    now = time.monotonic()
    frames.append((now, Gdk.pixbuf_get_from_window(src, 0, 0, W, H)))
    while len(frames) > 1 and frames[1][0] <= now - DELAY:
        frames.popleft()
    if frames[0][0] <= now - DELAY + 1.0 / FPS:         # only start showing once the buffer is DELAY deep
        current = frames[0][1]; win.queue_draw()
    return True
GLib.timeout_add(int(1000 / FPS), tick)
for sig in (signal.SIGTERM, signal.SIGINT):
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, Gtk.main_quit)
Gtk.main()
```

## Pitfalls

1. **Container servers lack most RandR features.** Xvfb reports `RR_Rotate_0` only ("Don't support rotations") and has no transform code; Xvnc (TigerVNC) registers no rotation, transform or gamma callbacks. Both set a 256-entry gamma size only so `xrandr` does not complain, and ignore the values. Both support resizing. Outputs are named `screen` and `VNC-0`. So DS-13 to DS-16, DS-19 and gamma do not exist in the container MVP; use DS-39 or a nested Xephyr there.
2. **virtio-gpu is unproven for rotate/transform/gamma.** QEMU issue 884 reports `xrandr -o left` hanging on a virtio display; a virglrenderer issue says guest gamma changes are not applied on the host. Probe at start-up, wrap calls in `timeout`, and keep `$XR_RESET` on a panic key.
3. **An overlay cannot capture what it covers.** Capturing the root window returns the composited result including our own layer. Unmap-capture-remap flickers. Options: capture once before mapping (freeze family), pause the compositor (DS-07b, DS-09), use the feedback deliberately (DS-12), or capture a different display (DS-11).
4. **The cursor is special.** It is never in `XGetImage`/`xwd`/`scrot` captures (tools like ffmpeg and GStreamer add it themselves through XFixes), so screenshot diffs cannot prove cursor effects: check the sprite window and use host-side capture. Under UTM/SPICE with an absolute pointing device the host draws the cursor from the guest's shape; under noVNC the browser draws it. Whether a guest-side hide removes the host/browser arrow must be tested first (DS-05 one-liner). Fallback: modesetting `Option "SWcursor" "true"` in an `xorg.conf.d` snippet so the guest draws the cursor into the framebuffer.
5. **XFIXES needs `QueryVersion` first.** Requests newer than the negotiated version (HideCursor is version 4) fail unless the client has called `xfixes_query_version()`.
6. **xfconf is persistent.** Every `xfconf-query -s` is saved to the user's config on disk. Journal the old value to disk first; restore the recorded value (or `-r` if it was unset), never a guessed default; replay the journal at start-up. Compare with the X-connection state (windows, cursor hides), which the server removes automatically when the agent exits.
7. **Flashing.** Risk sources: inversion (DS-20), theme flip (DS-35), spotlight on/off (DS-06), mode switches (DS-13, DS-18), compositor reinitialisation, click-to-refresh (DS-10), cursor blinking (DS-05), window shake (DS-27), and above all audience toggle-spam. Enforce in the agent, not in the UI: any `flash_class` effect may change state at most once every 2 s (0.5 Hz) globally, periodic effects stay at or below 3 Hz, and slow ramps are preferred to switches.
8. **One compositing manager at a time.** xfwm4's compositor, picom and compiz are mutually exclusive. Decide at provisioning (recommended: picom xrender, xfwm4 compositing off) instead of swapping at runtime; a swap repaints the whole screen and loses DS-17.
9. **Do not SIGSTOP xfwm4.** It holds click-to-focus button grabs; stopping it can freeze pointer delivery until it resumes. Stop picom only.
10. **Full-screen override-redirect windows may be unredirected.** xfwm4 (`unredirect_overlays=true` by default) and picom (`unredir-if-possible`, "Known to cause flickering") can bypass compositing for a full-screen top window, which breaks translucency. Make full-screen layers 1 px short, or disable those options.
11. **Stacking.** Override-redirect menus and tooltips mapped after our layer appear above it; re-raise layers periodically. Our layers also cover real notifications.
12. **Window undo is not automatically exact.** `xdotool getwindowgeometry` and `windowmove` can disagree by the decoration size under a reparenting WM: calibrate once per window (PoC 3). Screen-size changes (rotate left/right, mode change, scale, panning) make the WM re-fit windows without restoring them: snapshot all geometries first. Maximised windows ignore moves.
13. **picom version split.** Debian 13 has 12.5 (rules, animations, modern backends); Ubuntu 24.04 has 10.2 (no such animations, different option set). Shaders need the glx backend, which on llvmpipe has known redraw bugs. Prefer Debian 13 if picom effects matter.
14. **Environment for a root daemon.** `xrandr`, `xdotool` and X clients need `DISPLAY` and `XAUTHORITY`; `xfconf-query` and `notify-send` need the session bus address. In a container without systemd the bus comes from `dbus-run-session`/`dbus-launch` and exists only inside the session's process tree. Running the display agent inside the session avoids all of this.
15. **UTM dynamic resolution.** The SPICE agent can resize or revert guest modes when the UTM window changes (reports of xrandr changes being reverted exist for SPICE guests). Fix the VM resolution and turn automatic resize off for the demo. The exact UTM setting name was not verified.
16. **Output names differ per platform.** `Virtual-1` (virtio-gpu), `VNC-0` (Xvnc), `screen` (Xvfb); the wallpaper xfconf path embeds the name too. Always derive it.
17. **Screensaver and DPMS.** Blanking or a lock screen during the demo looks like an effect gone wrong and can hide layers: `xset s off -dpms` at provisioning.
18. **Memory and CPU for replay.** Uncompressed frames are about 3 MB each at 1280x800; cap the ring buffer by time and frame rate.

## Sources

Fetched and read this session:

- https://packages.debian.org/trixie/picom (picom 12.5-1, arm64)
- https://packages.ubuntu.com/noble/picom (picom 10.2-3build2, arm64)
- https://packages.debian.org/trixie/compiz and https://packages.debian.org/trixie/compiz-core (0.8.18-8, arm64, libgl1)
- https://packages.ubuntu.com/noble/compiz-core (0.9.14.2, universe, arm64)
- https://raw.githubusercontent.com/yshui/picom/next/man/picom.1.adoc (shader interface, rules, animations)
- https://manpages.debian.org/trixie/picom/picom.1.en.html (SIGUSR1, blur methods, backends, unredir-if-possible, D-Bus note)
- https://github.com/yshui/picom/releases/tag/v10 (no detail on shaders: inconclusive)
- https://manpages.debian.org/trixie/xserver-xorg-core/modesetting.4.en.html (`SWcursor`, `AccelMethod`, `ShadowFB`, `UseGammaLUT`)
- https://manpages.debian.org/trixie/x11-xserver-utils/xrandr.1.en.html (rotate, reflect, transform, scale, panning, gamma, brightness)
- https://raw.githubusercontent.com/TigerVNC/tigervnc/master/unix/xserver/hw/vnc/xvnc.c (Xvnc RandR: `VNC-0`, gamma comment, no transform)
- https://raw.githubusercontent.com/X11Libre/xserver/master/hw/vfb/InitOutput.c (Xvfb RandR: `RR_Rotate_0`, gamma comment, `screen`; this is the XLibre fork of the X.Org server, read because freedesktop GitLab blocked the fetch, so confirm against the distro's Xvfb)
- https://gitlab.com/qemu-project/qemu/-/issues/884 (xrandr rotation hang with virtio display)
- https://xorg.freedesktop.org/archive/X11R7.7/doc/fixesproto/fixesproto.txt (HideCursor, ShowCursor, GetCursorImage)
- https://raw.githubusercontent.com/python-xlib/python-xlib/master/Xlib/ext/xfixes.py and https://raw.githubusercontent.com/python-xlib/python-xlib/master/Xlib/ext/shape.py
- https://manpages.debian.org/trixie/libxcomposite-dev/Xcomposite.3.en.html
- https://manpages.debian.org/trixie/xserver-xephyr/Xephyr.1.en.html
- https://manpages.debian.org/trixie/xdotool/xdotool.1.en.html
- https://manpages.debian.org/trixie/wmctrl/wmctrl.1.en.html
- https://gitlab.xfce.org/xfce/xfwm4/-/raw/master/defaults/defaults
- https://gitlab.xfce.org/xfce/xfce4-settings/-/raw/master/xfsettingsd/xsettings.xml
- https://docs.xfce.org/xfce/xfwm4/wmtweaks (compositor tab is a screenshot only: no text on zoom)
- https://ffmpeg.org/ffmpeg-devices.html (x11grab options, `draw_mouse`)
- https://gstreamer.freedesktop.org/documentation/ximagesrc/index.html (`show-pointer`, `use-damage`, XDamage/XFixes)
- https://raw.githubusercontent.com/novnc/noVNC/master/docs/API.md and https://github.com/novnc/noVNC/blob/master/docs/API.md (`showDotCursor`, `scaleViewport`, `viewOnly`)

Seen as search-result summaries only (not opened):

- https://gitlab.freedesktop.org/virgl/virglrenderer/issues/71 (guest gamma not applied on the host)
- https://www.github.com/yshui/picom/issues/1218 (glx backend redraw problems on llvmpipe in a VM)
- https://bbs.archlinux.org/viewtopic.php?id=268883 (xrender works, glx freezes on llvmpipe)
- https://shallowsky.com/blog/2017/Apr/06 [search summary only] (click-through windows with X11 input shapes)
- https://www.x.org/releases/X11R7.6/doc/xextproto/shape.html (Shape extension protocol)
- https://lists.gnu.org/archive/html/qemu-devel/2019-02/msg05822.html (client versus server mouse mode: who draws the cursor)
- https://bugzilla.redhat.com/show_bug.cgi?id=993789 and https://lists.freedesktop.org/archives/spice-devel/2017-October/040548.html (SPICE guests and xrandr resolution changes)
- https://bugzilla.xfce.org/show_bug.cgi?id=9314 (xfwm4 unredirects only override-redirect full-screen windows)
