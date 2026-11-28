# Effect catalogue

**151 effects** across four areas.

Every effect the research found, one row each. This file is generated from the summary
tables in `docs/research/`; edit those and regenerate rather than editing here.

- **Effort** is per effect, on top of the shared piece it plugs into: S is up to 1 hour, M is 1 to 3 hours, L is more than 3.
- **Demo impact** is 1 to 5: how clearly an audience sees it on a projector.
- **Ready?** `yes` means a documented mechanism with an exact undo. It does not mean tested.
  `needs-testing` names something that must be checked on the real guest first.
  `no clean undo` effects stay out of the audience menu.
- The full entry for each ID (what the volunteer experiences, exact enable and undo commands, how
  to observe it, privileges, X11 / Wayland / container support, risks, sources) is under the same
  ID in the linked research file.

Team ideas from the board are mapped onto these IDs in [PLAN.md](PLAN.md#team-ideas).

## Input: keyboard and mouse

34 effects, IDs `IN`. Details: [research/input.md](research/input.md).

Layer: **P** is the shared input pipeline (kernel evdev and uinput in the VM, a VNC proxy in the
container harness); **X** is an X11 client command.

| ID | Effect | Layer | Effort | Demo impact | Ready? |
|---|---|---|---|---|---|
| IN-01 | Typing latency (fixed) | P | S | 4 | needs-testing |
| IN-02 | Rubber-band latency (random, growing) | P | S | 4 | needs-testing |
| IN-03 | Burst typing (batched delivery) | P | S | 4 | needs-testing |
| IN-04 | Transposed keys (adjacent swap) | P | M | 4 | needs-testing |
| IN-05 | Dropped keys | P | S | 3 | needs-testing |
| IN-06 | Stuttering keys (duplicates) | P | S | 3 | needs-testing |
| IN-07 | Fat fingers (neighbour key) | P | S | 4 | needs-testing |
| IN-08 | Layout drift (QWERTY to Dvorak/AZERTY, progressive) | P (or X `setxkbmap`) | S | 5 | needs-testing |
| IN-09 | Mirrored keyboard / inverted arrows | P | S | 3 | needs-testing |
| IN-10 | Sticky modifiers | P | M | 3 | needs-testing |
| IN-11 | SpongeBob case / caps inversion | P | M | 5 | needs-testing |
| IN-12 | Backspace betrayal | P | S | 5 | needs-testing |
| IN-13 | Key repeat chaos | X `xset r rate` (or P) | S | 3 | needs-testing |
| IN-14 | Procrastinating Enter | P | S | 4 | needs-testing |
| IN-15 | Ghost echo (old keystrokes replay) | P | M | 4 | needs-testing |
| IN-16 | Focus lag (typing lands in previous window) | X (xdotool / EWMH) | M | 4 | needs-testing |
| IN-17 | Mouse lag (everything delayed) | P | S | 5 | needs-testing |
| IN-18 | Stale click (lands where cursor was N ms ago) | P | S | 5 | needs-testing |
| IN-19 | Delayed clicks (motion live, buttons late) | P | S | 4 | needs-testing |
| IN-20 | Inverted axes | P (or X matrix) | S | 5 | needs-testing |
| IN-21 | Rotated / slowly rotating axes | P (or X matrix) | S | 4 | needs-testing |
| IN-22 | Slow drift ("wind") | P | S | 4 | needs-testing |
| IN-23 | Jitter / tremor | P | S | 3 | needs-testing |
| IN-24 | Random gain (sensitivity changes) | P | M | 3 | needs-testing |
| IN-25 | Drunk cursor (spring momentum) | P | M | 5 | needs-testing |
| IN-26 | Teleporting cursor | P | S | 4 | needs-testing |
| IN-27 | Stop-motion cursor (2 FPS) / grid snap | P | S | 4 | needs-testing |
| IN-28 | Swapped buttons | P (or X button map) | S | 3 | needs-testing |
| IN-29 | Double-click chaos | P (xfconf variant persists) | S | 3 | needs-testing |
| IN-30 | Reversed scrolling | P (or X) | S | 3 | needs-testing |
| IN-31 | Runaway scrolling | P | S | 4 | needs-testing |
| IN-32 | Butterfingers drag | P | M | 3 | needs-testing |
| IN-33 | Crossed wires (typing kicks cursor, wheel types) | P | M | 4 | needs-testing |
| IN-34 | Input hiccup (freeze, then catch-up) | P | S | 4 | needs-testing |

## Display, windows and cursor

39 effects, IDs `DS`. Details: [research/display.md](research/display.md).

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

## Audio, time, network, clipboard, notifications

38 effects, IDs `AU TM NW CB NT`. Details: [research/audio-time-network.md](research/audio-time-network.md).

| ID | Effect | Mechanism | Effort | Demo impact | Ready? |
|---|---|---|---|---|---|
| AU-01 | Global audio lag (lip-sync off) | virtual sink + `pw-loopback --delay`, set as default | S | 5 | needs-testing (latency reporting) |
| AU-02 | Adjustable lag / one ear ahead of the other | filter-chain builtin `delay` per channel | M | 4 | needs-testing |
| AU-03 | Left/right swap | `pw-loopback` with `audio.position` remap | S | 2 | needs-testing |
| AU-04 | One-ear audio / wandering balance | per-channel sink volume | S | 3 | yes |
| AU-05 | Chipmunk / demon pitch | filter-chain + LADSPA rubberband | M | 5 | needs-testing |
| AU-06 | Echo | filter-chain `copy` + `delay` + `mixer` | M | 4 | needs-testing |
| AU-07 | Volume random walk | `pactl set-sink-volume` loop | S | 3 | yes |
| AU-08 | Mute flicker ("bad Bluetooth") | `pactl set-sink-mute` bursts | S | 3 | yes |
| AU-09 | Event-sound theme swap | libcanberra sound theme via xsettings | M | 3 | needs-testing |
| AU-10 | Speech jammer (delayed own voice) | mic → `pw-loopback --delay 0.18` → headphones | M | 5 | needs-testing (mic passthrough) |
| AU-11 | Late narrator | espeak-ng / piper speaking the event log N s late | S | 5 | yes |
| AU-12 | mpv audio and subtitle desync | mpv JSON IPC `audio-delay`, `sub-delay`, `speed` | S | 4 | yes |
| AU-13 | Late click/key sounds | input events → delayed `pw-play` | M | 4 | needs-testing |
| TM-01 | Panel clock in the wrong timezone | xfconf `timezone` on clock plugin | S | 3 | yes |
| TM-02 | Panel clock format/mode scramble | xfconf `digital-time-format`, `mode` | S | 3 | yes |
| TM-03 | System timezone hopping | `timedatectl set-timezone` | S | 2 | yes |
| TM-04 | System clock offset | NTP off + `date -s`, bounded | S | 2 | needs-testing (side effects not undoable) |
| TM-05 | Clock runs 10 % fast/slow | `adjtimex --tick` | S | 2 | needs-testing (affects CLOCK_MONOTONIC) |
| TM-06 | Clock ticks backwards | bounded `clock_settime` loop | M | 4 | needs-testing (side effects not undoable) |
| TM-07 | Per-app time warp | libfaketime `LD_PRELOAD` | S | 3 | yes |
| NW-01 | Latency + jitter | netem `delay` on marked traffic | S | 3 | yes (VM) |
| NW-02 | Dial-up mode | netem `rate` (egress) + IFB or policer (ingress) | M | 4 | needs-testing |
| NW-03 | Packet loss / lag spikes | netem `loss`, toggled in bursts | S | 3 | yes (VM) |
| NW-04 | Reorder / duplicate / corrupt | netem `reorder` `duplicate` `corrupt` | S | 1 | yes (VM) |
| NW-05 | Fake offline flicker | nft `reject` for desktop uid | S | 4 | needs-testing |
| NW-06 | Slow DNS | netem band for port 53 | S | 3 | needs-testing |
| NW-07 | Stale / wrong DNS answers | local dnsmasq + `resolvectl` | M | 2 | needs-testing |
| NW-08 | Browser-only proxy (flipped images, late pages) | mitmproxy addon + CA in browser profile | L | 5 | needs-testing (CA + cache cleanup) |
| CB-01 | Paste gives the previous copy | clipboard owner-change watcher | S | 5 | yes |
| CB-02 | Copy arrives N seconds late | same watcher + timer | S | 4 | yes |
| CB-03 | Paste gives last highlighted text | CLIPBOARD := PRIMARY | S | 3 | needs-testing |
| CB-04 | Scrambled paste | same watcher + text transform | S | 4 | yes |
| CB-05 | Slow paste | own the selection, answer requests late | M | 3 | needs-testing |
| NT-01 | Fake status notifications | `notify-send` / D-Bus `Notify` | S | 4 | yes |
| NT-02 | Late notifications about past events | event log + delayed `notify-send` | S | 4 | yes |
| NT-03 | Notification echo (duplicates) | bus monitor + replay | M | 3 | needs-testing |
| NT-04 | Real notifications delayed/reordered | proxy owning `org.freedesktop.Notifications` | L | 3 | needs-testing |
| NT-05 | Sync progress bar that goes backwards | `Notify` with `replaces_id` + `value` hint | S | 4 | needs-testing (`value` hint support) |

## Apps and system: terminal, processes, files, browser, desktop

40 effects, IDs `AP`. Details: [research/apps-system.md](research/apps-system.md).

| ID | Effect | Mechanism | Effort | Demo impact | Ready? |
|---|---|---|---|---|---|
| AP-01 | Terminal output lag | PTY proxy delays shell output | M (builds the proxy) | 4 | needs-testing (ran on macOS) |
| AP-02 | Terminal echo lag | PTY proxy delays only keystroke echo | S (given proxy) | 4 | needs-testing (ran on macOS) |
| AP-03 | Previous command's output | PTY proxy holds output between Enter and prompt marker | S (given proxy) | 5 | needs-testing (ran on macOS) |
| AP-04 | Chewed characters | PTY proxy drops letters/digits outside escape sequences | S (given proxy) | 3 | needs-testing (ran on macOS) |
| AP-05 | Commands answer for each other | bash functions toggled by a prompt hook | S | 4 | needs-testing (logic ran on macOS) |
| AP-06 | Prompt one step behind | PS1 swapped by the prompt hook | S | 3 | needs-testing (logic ran on macOS) |
| AP-07 | Staircase output | `stty -onlcr` from the prompt hook | S | 3 | needs-testing |
| AP-08 | Twin terminals | every new terminal attaches to one tmux session | S | 3 | needs-testing |
| AP-09 | App stutter | SIGSTOP/SIGCONT duty cycle on focused window's process tree | M | 5 | needs-testing |
| AP-10 | Freeze-frame app | cgroup v2 `cgroup.freeze` on a daemon-created cgroup | M | 4 | needs-testing |
| AP-11 | Slow-motion app | cgroup v2 `cpu.max` (or `cpulimit`) | M | 4 | needs-testing |
| AP-12 | App clock at wrong speed | libfaketime preload, rate fixed at launch (live rate file optional) | M | 4 | needs-testing at a fixed rate; live rate change on a running app: no clean undo (relaunch) |
| AP-13 | Stretchy sleep | custom LD_PRELOAD shim on `nanosleep`/`clock_nanosleep` | M | 2 | needs-testing |
| AP-14 | Boomerang file | inotify watcher moves the file back after 2 s | S | 5 | needs-testing |
| AP-15 | Undead trash | watcher restores trashed demo files | S | 4 | needs-testing |
| AP-16 | Laggy folder | FUSE passthrough with delays and shifted mtimes | M | 3 | needs-testing |
| AP-17 | Stale folder listing | FUSE view that lags the real folder by N seconds | L | 4 | needs-testing |
| AP-18 | Lip-sync offset | delayed canvas over the video (or WebAudio delay) | M | 5 | needs-testing (WebAudio variant: no clean undo) |
| AP-19 | Wobbly playback speed | `playbackRate` oscillation, `preservesPitch=false` | S | 4 | needs-testing |
| AP-20 | Scroll lag | wheel events replayed late | S | 4 | needs-testing |
| AP-21 | Typing lag in web inputs | `beforeinput` cancelled and replayed late | S | 4 | needs-testing |
| AP-22 | Clicks hit the previous hover target | click redirected to the element hovered 1 s ago | S | 5 | needs-testing |
| AP-23 | Layout drift | constructable stylesheet with slow transforms | S | 3 | needs-testing |
| AP-24 | Stale page | screenshot of the previous page overlaid after navigation | M | 4 | needs-testing |
| AP-25 | Captions offset | shift `TextTrack` cue times (own page) | S (own page), M (YouTube) | 3 | needs-testing |
| AP-26 | Tab slow motion | CDP `Emulation.setCPUThrottlingRate` | S | 3 | needs-testing |
| AP-27 | Browser clock in the wrong timezone | CDP `Emulation.setTimezoneOverride` | S | 2 | needs-testing |
| AP-28 | Double-click time | xfconf `xsettings /Net/DoubleClickTime` | S | 3 | yes |
| AP-29 | Alt+Tab reversed | xfconf `xfce4-keyboard-shortcuts` swap | S | 3 | needs-testing |
| AP-30 | Focus lags the pointer | xfconf `xfwm4 /general/click_to_focus`, `focus_delay`, `raise_on_focus` | S | 5 | yes |
| AP-31 | Wrong default app | temporary `xfce-mimeapps.list` | S | 4 | needs-testing |
| AP-32 | Launcher mismatch | overriding `.desktop` file in a temporary data dir | S | 4 | needs-testing |
| AP-33 | File manager mood swings | xfconf `thunar /misc-single-click` and friends | S | 3 | needs-testing |
| AP-34 | Lying tray icons | small GTK status-icon process | S | 3 | needs-testing |
| AP-35 | Lying panel clock | xfconf clock plugin `timezone` / format | S | 3 | needs-testing |
| AP-36 | Locale mismatch | `LC_ALL`/`LANG` via prompt hook and wrapper launchers | S (terminal), M (GUI) | 4 | needs-testing |
| AP-37 | Emacs key theme | xfconf `xsettings /Gtk/KeyThemeName` | S | 2 | needs-testing |
| AP-38 | Screen blink | `xset dpms force off/on` | S | 3 | needs-testing |
| AP-39 | Keyboard LEDs out of sync | `/sys/class/leds/*::capslock/brightness` | S | 1 | needs-testing (probably invisible in a VM) |
| AP-40 | Autocorrect from hell | CDP word replacement in web inputs; autokey system-wide | S (web), M (autokey) | 5 | needs-testing |
