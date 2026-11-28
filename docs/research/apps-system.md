# Apps and system desync on Linux (track: apps-system)

Research date 2026-11-28. Nothing here was executed on the Linux target. Two proofs of concept were executed on the macOS host (Darwin 27 arm64, Python 3.15, bash 3.2) and are labelled `ran (macOS host, not the Linux target)`. Everything else is `docs:` (page opened or search-confirmed this session) or `docs, from memory:` (the URL is where the claim is documented, but I did not re-open it this session, so treat it as unverified).

## Verdict

- Feasible and cheap: 40 effects below, about 25 of them S effort once four shared pieces exist (PTY proxy, bash prompt hook, Chromium DevTools injector, xfconf set/restore helper).
- Best value per hour: the PTY proxy (4 effects, all pass on macOS), the CDP injector (10 browser effects), the inotify "boomerang file", xfwm4 focus lag, and the SIGSTOP stutter.
- Use Debian 13, not Ubuntu 24.04: Ubuntu ships Chromium and Firefox only as snaps (no snapd in a plain container, LD_PRELOAD does not reach them, no firefox-esr deb at all).
- Chromium needs `--remote-debugging-port` together with a non-default `--user-data-dir` (Chrome 136+ ignores the port on the default profile). Firefox ESR 140 has no CDP: WebDriver BiDi only.
- XFCE does not appear to put each app in its own systemd scope, so cgroup effects must use a daemon-created cgroup; in a container expect cgroupfs to be read-only (use SIGSTOP there).

## Summary table

Legend for "Ready?": `yes` = one documented set/restore command, still needs a smoke test on the target; `needs-testing` = mechanism is sound but something specific must be confirmed on the target; `no clean undo` = flagged, do not ship as is.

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

## Effects

Shared conventions used in the commands below (not run on the target):

```bash
# Run something as the desktop user inside its X session and session bus.
U=demo; UIDN=$(id -u $U)
AU="sudo -u $U env DISPLAY=:0 XAUTHORITY=/home/$U/.Xauthority DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$UIDN/bus"
# In a container without systemd-logind there is no /run/user/N/bus: read the address from the session instead:
#   tr '\0' '\n' < /proc/$(pgrep -u $U -o xfce4-session)/environ | grep ^DBUS_SESSION_BUS_ADDRESS=

# Process tree of a PID (used by AP-09 to AP-11).
tree() { local c; echo "$1"; for c in $(pgrep -P "$1"); do tree "$c"; done; }

# xfconf set with exact undo. The journal is on disk on purpose: xfconfd writes changes to
# ~/.config/xfce4/xfconf/, so they survive a power-off and the daemon must be able to undo them at next start.
J=/var/lib/desync/journal; mkdir -p $J
xf_key() { printf '%s' "$1$2" | md5sum | cut -c1-16; }
xf_set() {            # xf_set <channel> <property> <type> <value>
  local f="$J/$(xf_key "$1" "$2")"
  if [ ! -e "$f" ]; then
    if $AU xfconf-query -c "$1" -p "$2" > "$f.val" 2>/dev/null; then echo set > "$f"; else echo absent > "$f"; fi
    printf '%s\n%s\n' "$1" "$2" > "$f.meta"
  fi
  $AU xfconf-query -c "$1" -p "$2" -n -t "$3" -s "$4"
}
xf_restore() {        # xf_restore <channel> <property>
  local f="$J/$(xf_key "$1" "$2")"; [ -e "$f" ] || return 0
  if [ "$(cat "$f")" = set ]; then $AU xfconf-query -c "$1" -p "$2" -s "$(cat "$f.val")"
  else $AU xfconf-query -c "$1" -p "$2" -r; fi
  rm -f "$f" "$f.val" "$f.meta"
}
```

### AP-01 Terminal output lag
- **Experience:** Everything the shell prints (including what you type) appears 0.5 to 1 s late, like a satellite link.
- **Mechanism:** `desync_pty.py` (see snippets) sits between xfce4-terminal and bash. It is always installed as the terminal's command and is a pass-through until the daemon sends a state line on a Unix socket. Output chunks from the PTY master are queued with a release time.
- **Enable:** one-time hookup: `xf_set xfce4-terminal /custom-command string /opt/desync/bin/desync-shell; xf_set xfce4-terminal /run-custom-command bool true` (new terminals/tabs only). Live toggle: daemon writes `{"delay_ms": 700}\n` to every connected proxy.
- **Undo:** daemon writes `{}\n` (proxy flushes its queue at once and passes through). Remove hookup: `xf_restore xfce4-terminal /run-custom-command; xf_restore xfce4-terminal /custom-command`. Killing the daemon also reverts every proxy.
- **Observe:** `time echo x` shows real 0.00 s while the character appears ~0.7 s later; harness measured 0.706 s for a 700 ms setting and 0.0006 s after undo.
- **Privileges:** desktop user only.
- **Works on:** X11 yes / Wayland yes (terminal-agnostic; only the hookup command is xfce4-terminal specific) / container desktop yes.
- **Effort:** M for the proxy (written, about 230 lines), then S per mode.
- **Demo impact:** 4.
- **Evidence:** ran (macOS host, not the Linux target). Property names `run-custom-command`, `custom-command`, channel `xfce4-terminal`: docs: https://gitlab.xfce.org/apps/xfce4-terminal/-/raw/master/terminal/terminal-preferences.c ; xfconf storage since 1.1.0: docs: https://docs.xfce.org/apps/xfce4-terminal/advanced
- **Risks:** Only new terminals get the proxy. If the proxy crashes the terminal tab closes. Full-screen programs (vim, htop) become sluggish but stay correct.

### AP-02 Terminal echo lag
- **Experience:** Typed characters show up 400 ms late while command output arrives on time, so people over-type and backspace too much.
- **Mechanism:** Same proxy. A chunk of at most 8 bytes that arrives within 80 ms of a keystroke is treated as echo and delayed. This is a heuristic: echo is ordinary master-side output and cannot be told apart for certain.
- **Enable:** `{"echo_ms": 400}\n` on the control socket.
- **Undo:** `{}\n`.
- **Observe:** Type one letter: it appears after ~0.4 s (harness: 0.401 s). `seq 1 5` still prints instantly.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland yes / container desktop yes.
- **Effort:** S (given proxy).
- **Demo impact:** 4.
- **Evidence:** ran (macOS host, not the Linux target).
- **Risks:** Short fast output (a 1-character prompt) can be misclassified as echo. Ordering is preserved (the queue never reorders).

### AP-03 Previous command's output
- **Experience:** `ls` prints nothing; the next command prints the `ls` listing; every answer is one question late.
- **Mechanism:** Proxy "swap" mode. From Enter until the prompt marker `ESC ] 133 ; D BEL` (printed by `PROMPT_COMMAND`) output is captured; at the marker the proxy shows the previously captured block and keeps the new one for next time. Gives up and passes through after 2 s or when a full-screen app starts (`ESC [ ? 1049 h`).
- **Enable:** rcfile adds `PROMPT_COMMAND='printf "\033]133;D\007"'`; then `{"swap": true}\n`.
- **Undo:** `{}\n` (held output is flushed, history of held block dropped).
- **Observe:** Run `echo 1`, `echo 2`, `echo 3`: screen shows nothing, `1`, `2`. Harness asserted exactly this.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland yes / container desktop yes.
- **Effort:** S (given proxy).
- **Demo impact:** 5.
- **Evidence:** ran (macOS host with bash 3.2, not the Linux target).
- **Risks:** Needs bash with our rcfile (zsh/fish need their own precmd hook). Commands that run longer than 2 s fall back to live output. Pasting a multi-line command captures the typed text too.

### AP-04 Chewed characters
- **Experience:** Random letters and digits are missing from what the terminal shows; the commands still run correctly.
- **Mechanism:** Proxy drops a fraction of ASCII letters/digits on the output path only, with a small escape-sequence parser so colours and cursor moves are never corrupted. Input to the shell is untouched, so nothing destructive can be typed by accident.
- **Enable:** `{"drop": 0.15}\n`.
- **Undo:** `{}\n`.
- **Observe:** `printf 'Q%.0s' {1..200}` shows clearly fewer than 200 characters (harness: about 90 to 103 of 201 at 0.5).
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland yes / container desktop yes.
- **Effort:** S (given proxy).
- **Demo impact:** 3.
- **Evidence:** ran (macOS host, not the Linux target).
- **Risks:** What is on screen no longer matches reality, so the volunteer may retype working commands. Keep the rate low (0.1 to 0.2).

### AP-05 Commands answer for each other
- **Experience:** `ls` prints the date, `date` lists files, `pwd` says your user name, `whoami` prints a path.
- **Mechanism:** `hook.sh` (see snippets) is sourced by the rcfile. A `PROMPT_COMMAND` function re-reads `/run/desync/shell/active` at every prompt, first undoes everything, then defines shell functions for the listed effects.
- **Enable:** `echo swap > /run/desync/shell/active` (takes effect at the next prompt in every hooked shell).
- **Undo:** `: > /run/desync/shell/active` (hook runs `unset -f ls date pwd whoami`).
- **Observe:** `type ls` reports "ls is a function"; after undo it reports the binary again.
- **Privileges:** desktop user (file is written by the daemon).
- **Works on:** X11 yes / Wayland yes / container desktop yes.
- **Effort:** S.
- **Demo impact:** 4.
- **Evidence:** ran the hook logic non-interactively (macOS host, bash 3.2, 14 assertions pass; not the Linux target, and the interactive `PROMPT_COMMAND` path was simulated by calling the function).
- **Risks:** Only read-only commands are swapped. Never wrap `rm`, `mv`, `cp`, `cd` or anything that writes. Scripts started from the shell are unaffected (functions are not exported).

### AP-06 Prompt one step behind
- **Experience:** After `cd Documents` the prompt still shows the old directory; it updates one command late.
- **Mechanism:** The hook saves `PS1` and replaces it with one that prints `$__dsy_show`, the directory from one prompt earlier (home shown as `~`).
- **Enable:** `echo staleprompt > /run/desync/shell/active` (effects can be combined: `echo "swap staleprompt" > ...`).
- **Undo:** `: > /run/desync/shell/active` (hook restores the saved `PS1` string exactly).
- **Observe:** `cd /tmp` then Enter: prompt shows the previous directory while `builtin pwd` shows `/tmp`.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland yes / container desktop yes.
- **Effort:** S.
- **Demo impact:** 3.
- **Evidence:** ran the hook logic (macOS host, not the Linux target).
- **Risks:** A fancy distro `PS1` (colours, git status) is replaced by a plain one while active.

### AP-07 Staircase output
- **Experience:** Each new line starts where the previous one ended, so output walks diagonally across the terminal.
- **Mechanism:** `stty -onlcr` (newline no longer adds a carriage return), applied from the prompt hook so bash/readline keeps it. Saved state comes from `stty -g`.
- **Enable:** `echo staircase > /run/desync/shell/active`.
- **Undo:** `: > /run/desync/shell/active` (hook runs `stty "$saved"` with the exact `stty -g` string).
- **Observe:** `stty -a | grep -o '\-\?onlcr'` prints `-onlcr`; `seq 1 5` prints a staircase.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland yes / container desktop yes.
- **Effort:** S.
- **Demo impact:** 3.
- **Evidence:** docs, from memory: https://man7.org/linux/man-pages/man1/stty.1.html (not run; the non-tty test skipped this branch).
- **Risks:** `stty -echo` is not useful at a bash prompt because readline does its own echo. Setting stty from outside (`stty -F /dev/pts/N`) races with readline restoring its saved settings; use the hook. Same effect is also trivial inside the proxy (replace CR LF with LF) if the hook proves flaky.

### AP-08 Twin terminals
- **Experience:** Open a second terminal and it shows the first one; typing in either appears in both, and resizing one resizes the other's usable area.
- **Mechanism:** The terminal command attaches every new terminal to one tmux session on a dedicated server socket.
- **Enable:** when active, `desync-shell` runs `exec tmux -L desync new-session -A -s twin` instead of bash (decided by a flag file at terminal start).
- **Undo:** remove the flag (new terminals are normal); `tmux -L desync kill-server` closes the twins. Nothing else on the system uses that socket.
- **Observe:** `tmux -L desync list-clients` lists one client per terminal window.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland yes / container desktop yes.
- **Effort:** S.
- **Demo impact:** 3.
- **Evidence:** docs, from memory: https://man7.org/linux/man-pages/man1/tmux.1.html (not run).
- **Risks:** Already-open twins end when the server is killed (any running command in them dies). Needs `tmux` installed. Not live-toggleable for existing terminals.

### AP-09 App stutter
- **Experience:** The focused app freezes for 300 ms every second: video judders, typing arrives in bursts, dragging feels like stop-motion. With Chromium, stopping only the browser process freezes the picture while the audio (other processes) keeps going.
- **Mechanism:** Find the focused window's PID (`xdotool getwindowfocus getwindowpid`, which reads `_NET_WM_PID`), walk its children, send SIGSTOP, sleep, send SIGCONT.
- **Enable:** `desync-stutter` loop (see snippets), started by the daemon.
- **Undo:** stop the loop; its exit trap sends SIGCONT. Universal safety net, harmless to running processes: `sudo -u demo kill -CONT -1`.
- **Observe:** during a stop window `ps -o pid,stat,comm -p $PID` shows state `T`; after undo `grep State /proc/$PID/status` shows `S (sleeping)` or `R`.
- **Privileges:** same user as the app, or root.
- **Works on:** X11 yes / Wayland no (no generic focused-window-to-PID lookup) / container desktop yes.
- **Effort:** M (deny list, tree walk, watchdog).
- **Demo impact:** 5.
- **Evidence:** docs, from memory: https://man7.org/linux/man-pages/man7/signal.7.html and https://manpages.debian.org/trixie/xdotool/xdotool.1.en.html (not run).
- **Risks:** Never stop Xorg/Xvnc, xfwm4, xfce4-session, xfsettingsd, xfconfd, dbus-daemon, the audio server, the daemon, or the VNC/noVNC bridge. All xfce4-terminal windows normally share one process, so stuttering a terminal also freezes the kill-switch terminal: deny-list it. A stopped client holding an X pointer or keyboard grab (open menu, drag in progress) locks input for the whole desktop until resumed: keep stops under 300 ms and run an independent watchdog that sends SIGCONT if the loop's heartbeat goes stale. A foreground job of an interactive shell that is stopped shows "Stopped" and is pushed to the background.

### AP-10 Freeze-frame app
- **Experience:** On an audience trigger one app stops dead for 3 s, then carries on as if nothing happened (buffered keystrokes land all at once).
- **Mechanism:** cgroup v2 freezer. The daemon creates its own cgroup, moves the app's process tree in, writes `1` to `cgroup.freeze`, later `0`, then moves the processes back to the cgroup they came from.
- **Enable:** `CG=/sys/fs/cgroup/desync-victim; mkdir -p $CG; ORIG=$(awk -F: '$1==0{print $3}' /proc/$PID/cgroup); for p in $(tree $PID); do echo $p > $CG/cgroup.procs; done; echo 1 > $CG/cgroup.freeze`
- **Undo:** `echo 0 > $CG/cgroup.freeze; for p in $(cat $CG/cgroup.procs); do echo $p > /sys/fs/cgroup$ORIG/cgroup.procs; done; rmdir $CG`
- **Observe:** `cat $CG/cgroup.events` shows `frozen 1`, then `frozen 0`; `cat /proc/$PID/cgroup` shows the original path after undo.
- **Privileges:** root.
- **Works on:** X11 yes / Wayland partial (the freeze works; finding the focused app's PID does not) / container desktop no by default (cgroupfs is normally mounted read-only; needs `--privileged` or a writable cgroup mount).
- **Effort:** M.
- **Demo impact:** 4.
- **Evidence:** docs: https://docs.kernel.org/admin-guide/cgroup-v2.html ("Writing "1" to the file causes freezing of the cgroup and all descendant cgroups", "Processes in the frozen cgroup can be killed by a fatal signal", `cgroup.events` has `frozen`). Not run.
- **Risks:** Same X-grab and deny-list risks as AP-09. Moving processes out of a systemd-managed scope behind systemd's back is tolerated but unsupported; always move them back. Unlike SIGSTOP the freezer should not trigger shell job control (docs, from memory; the page read this session does not state it). Do not use `systemctl --user freeze` on the session scope: XFCE apps appear to live together in the session scope, so that would freeze the whole desktop (see Pitfalls).

### AP-11 Slow-motion app
- **Experience:** One app runs as if on a 20-year-old PC: menus crawl, scrolling drops frames, a web game runs at 3 fps.
- **Mechanism:** `cpu.max` on the same daemon-created cgroup as AP-10. Alternative without cgroups: `cpulimit -p $PID -l 10 -i`, which is itself a SIGSTOP/SIGCONT loop.
- **Enable:** (after moving the tree in as in AP-10) `echo "10000 100000" > $CG/cpu.max` (10 ms of CPU per 100 ms). Requires `cpu` in `/sys/fs/cgroup/cgroup.subtree_control`: `echo +cpu > /sys/fs/cgroup/cgroup.subtree_control`.
- **Undo:** `echo "max 100000" > $CG/cpu.max`, then move the processes back and `rmdir $CG` as in AP-10.
- **Observe:** `cat $CG/cpu.stat` shows `nr_throttled` and `throttled_usec` increasing; `top` shows the app capped near 10 %.
- **Privileges:** root.
- **Works on:** X11 yes / Wayland partial (as AP-10) / container desktop no by default (read-only cgroupfs); `cpulimit` variant yes.
- **Effort:** M.
- **Demo impact:** 4.
- **Evidence:** docs: https://docs.kernel.org/admin-guide/cgroup-v2.html (`cpu.max` format "$MAX $PERIOD", default "max 100000"). `cpulimit` and `systemctl set-property --runtime ... CPUQuota=`: docs, from memory: https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control.html . Not run.
- **Risks:** Throttling Chromium's browser process does not throttle its renderers unless the whole tree is moved. If apps are instead launched by us with `systemd-run --user --scope --unit=desync-app -- app`, then `systemctl --user set-property --runtime desync-app.scope CPUQuota=10%` and `CPUQuota=` (empty) is the supported route, but the user manager must have the `cpu` controller delegated: check `cat /sys/fs/cgroup/user.slice/user-$UIDN.slice/user@$UIDN.service/cgroup.controllers`.

### AP-12 App clock at wrong speed
- **Experience:** A stopwatch or clock app counts three seconds per real second; animations driven by wall time rush or crawl; `sleep 3` should return after about one second (sleep interception is from memory: see Observe for how to tell).
- **Mechanism:** libfaketime preloaded into chosen apps by wrapper launchers. The rate is read from a file so the daemon can change it for running processes.
- **Enable:** launcher: `env LD_PRELOAD=/usr/lib/aarch64-linux-gnu/faketime/libfaketime.so.1 FAKETIME_TIMESTAMP_FILE=/run/desync/faketime FAKETIME_CACHE_DURATION=1 xclock -update 1`. File content `+0 x1` when off; daemon writes `+0 x3` (fast) or `+0 x0.3` (slow; the README's own example writes the fraction as `x0,5`, so check which separator the target accepts). Do not set the `FAKETIME` variable: it always wins over the file. Simplest safe form: fix the rate at launch and never change it while the app runs.
- **Undo:** close the app and relaunch it without the wrapper (exact). Writing `+0 x1` to the file stops the drift for running apps but makes their clock jump, so it is not a clean undo: flagged. Remove the wrapper launcher to stop preloading new processes.
- **Observe:** time one preloaded process from a normal shell: `time env LD_PRELOAD=$LIB FAKETIME='+0 x3' sleep 3`. About 1 s real means sleeps are scaled as well as clock reads; about 3 s means only clock reads are faked (then clocks run fast but waits do not shorten). For a GUI app compare its seconds against a phone stopwatch for 10 s: at x3 it advances 30. Check the library is loaded: `grep faketime /proc/$PID/maps`.
- **Privileges:** desktop user (package `faketime` / `libfaketime` installed once).
- **Works on:** X11 yes / Wayland yes / container desktop yes.
- **Effort:** M.
- **Demo impact:** 4.
- **Evidence:** docs: https://raw.githubusercontent.com/wolfcw/libfaketime/master/README (rate needs an offset: `"+1y x2"`; file can change a running process, cached 10 s by default, `FAKETIME_NO_CACHE=1` / `FAKETIME_CACHE_DURATION`; env var "always has priority over the files"; `FAKETIME_DONT_FAKE_MONOTONIC`). Library path and sleep/timer interception: docs, from memory (confirm with `dpkg -L libfaketime | grep '\.so'`). Not run.
- **Risks:** Changing the rate of a running process makes its clock jump (possibly backwards), which can hang GTK main loops: for running processes this is not a clean undo, so relaunch. Does not work on static binaries, setuid binaries, or Go programs; Java and Tokio need `FAKETIME_DONT_FAKE_MONOTONIC`. Do not preload it into browsers. Does not reach Ubuntu snaps at all.

### AP-13 Stretchy sleep
- **Experience:** Anything that waits takes three times as long: `sleep 1` takes 3 s, a countdown script drags, a terminal animation crawls, while clocks stay correct.
- **Mechanism:** A 40-line C shim built in the image (`gcc -shared -fPIC -o libstretch.so stretch.c -ldl`) that wraps `nanosleep`, `clock_nanosleep` and `usleep`, multiplying the duration by a factor read from `/run/desync/stretch` (re-read at most once a second). Factor 1 = pass-through.
- **Enable:** terminals: the proxy's rcfile exports `LD_PRELOAD=/opt/desync/lib/libstretch.so` always; daemon writes `3` to `/run/desync/stretch`.
- **Undo:** write `1` (affects the next sleep call of running processes); remove the export for full removal.
- **Observe:** `time sleep 1` reports about 3 s real; `grep libstretch /proc/$$/maps` shows the shim.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland yes / container desktop yes.
- **Effort:** M.
- **Demo impact:** 2.
- **Evidence:** docs, from memory: https://man7.org/linux/man-pages/man8/ld.so.8.html (not written or run).
- **Risks:** GUI toolkits wait with `poll`/`epoll`, not `nanosleep`, so this mostly affects CLI programs. `LD_PRELOAD` is ignored for setuid programs. Overlaps with AP-12; build only if time is left.

### AP-14 Boomerang file
- **Experience:** Drag `report.txt` into `Done/`; two seconds later it slides back to where it was. Rename it and the old name returns.
- **Mechanism:** A watcher on the demo folder (inotify via `python3-watchdog`, or `inotifywait -m -r`) receives move events with source and destination and, after a delay, renames the file back. Only renames inside the demo folder, never overwrites.
- **Enable:** start `desync-boomerang ~/Desync-Demo` (see snippets).
- **Undo:** stop the process. It holds no state; files stay wherever they are at that moment (all still present).
- **Observe:** `inotifywait -m -r ~/Desync-Demo` in another terminal shows `MOVED_FROM`/`MOVED_TO` twice per user move; `ls` confirms the file is back at the source path.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland yes / container desktop yes.
- **Effort:** S.
- **Demo impact:** 5.
- **Evidence:** docs, from memory: https://man7.org/linux/man-pages/man7/inotify.7.html (move events are paired by cookie). Not run.
- **Risks:** Must ignore its own renames (otherwise it ping-pongs forever). Moves out of the watched tree arrive as a bare `MOVED_FROM` without a destination and cannot be reversed: ignore them. Use `os.link`+`os.unlink` or `renameat2(RENAME_NOREPLACE)` so an existing file is never replaced.

### AP-15 Undead trash
- **Experience:** Delete a file from the demo folder; a moment later it is back.
- **Mechanism:** Watch `~/.local/share/Trash/info/` for new `*.trashinfo`; if its `Path=` is inside the demo folder, restore it after 2 s with `gio trash --restore`.
- **Enable:** start the watcher; on event: `gio trash --restore "trash:///$name"`.
- **Undo:** stop the watcher. Files already restored stay restored (that is the non-destructive direction).
- **Observe:** `gio trash --list` no longer lists the file and `ls ~/Desync-Demo` shows it again.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland yes / container desktop yes.
- **Effort:** S.
- **Demo impact:** 4.
- **Evidence:** docs, from memory: https://manpages.debian.org/trixie/libglib2.0-bin/gio.1.en.html (`gio trash --list`, `--restore`; confirm the option exists in the target's GLib). Not run.
- **Risks:** Shift+Delete in Thunar bypasses the trash and is a real delete: the demo folder should be a disposable copy that the daemon can re-seed. If the original path is occupied the restore fails: skip it.

### AP-16 Laggy folder
- **Experience:** Opening the demo folder takes 2 s, saving a file hangs the editor briefly, and "modified" times are a day off or in the future.
- **Mechanism:** FUSE passthrough of a backing copy (`~/.desync/backing`) mounted at `~/Desync-Demo`, written with `python3-fusepy`. `readdir`, `read`, `write` sleep for a configurable time; `getattr` adds an offset to `st_mtime`. All knobs default to zero and are changed live.
- **Enable:** `python3 /opt/desync/lagfs.py ~/.desync/backing ~/Desync-Demo -o allow_other,default_permissions` then set knobs via the daemon.
- **Undo:** set knobs to zero (live), or `fusermount -u ~/Desync-Demo` (the backing copy holds the true contents and times).
- **Observe:** `mount | grep Desync-Demo` shows a `fuse` filesystem; `time ls ~/Desync-Demo` shows the configured delay; `stat -c %y` differs between mount and backing folder by the configured offset.
- **Privileges:** desktop user can mount with `fusermount` (package `fuse` / `fuse3`); root if `allow_other` is needed and `user_allow_other` is not set.
- **Works on:** X11 yes / Wayland yes / container desktop partial (needs `--device /dev/fuse --cap-add SYS_ADMIN`, and usually `--security-opt apparmor:unconfined`).
- **Effort:** M.
- **Demo impact:** 3.
- **Evidence:** docs: https://packages.debian.org/trixie/python3-fusepy (3.0.1-5, architecture all, depends on libfuse2t64). `python3-pyfuse3` is a different binding for libfuse 3 with an async API: docs: https://packages.debian.org/trixie/arm64/python3-pyfuse3 . Container requirements: docs, from memory. Not run.
- **Risks:** A slow or crashed FUSE process hangs every app that touches the mount (Thunar included): cap delays at about 2 s, and make the panic path `fusermount -uz`. Do not mount over the user's real folders.

### AP-17 Stale folder listing
- **Experience:** A file you just created is not in the folder for 5 s; a renamed file keeps its old name for a while; a deleted file lingers.
- **Mechanism:** The FUSE layer of AP-16 serves a snapshot of names and attributes that is N seconds old. Lookups must agree with the snapshot (new names return ENOENT, removed names still stat) or file managers see through it.
- **Enable:** set `stale_s=5` in the running FUSE process.
- **Undo:** set `stale_s=0` (live view again) or unmount.
- **Observe:** `touch ~/Desync-Demo/new; ls ~/Desync-Demo` does not list it, while `ls ~/.desync/backing` does; after 5 s both agree.
- **Privileges:** as AP-16.
- **Works on:** X11 yes / Wayland yes / container desktop partial (as AP-16).
- **Effort:** L.
- **Demo impact:** 4.
- **Evidence:** docs, from memory: https://github.com/fusepy/fusepy (not run).
- **Risks:** Editors that write a temp file and rename it will misbehave against a stale view (save errors). Kernel attribute/entry caching has to be set to match (`attr_timeout`, `entry_timeout`). This is the most fragile item in the list: build AP-14 first, it gives a similar gag for 5 % of the effort.

### AP-18 Lip-sync offset
- **Experience:** In a talking-head or clapping video the picture lags the sound by 0.7 s.
- **Mechanism:** Preferred: injected JS covers each `<video>` with a `<canvas>` that paints frames from N ms ago (`requestVideoFrameCallback` + `createImageBitmap` ring buffer); the audio is untouched. Alternative: route the element through WebAudio (`createMediaElementSource` to `DelayNode`) so the sound lags instead.
- **Enable:** CDP injector `on("video_lag")` (see snippets).
- **Undo:** canvas variant: `off("video_lag")` removes the canvas and frees the bitmaps: exact. WebAudio variant: set `delayTime` to 0; the element cannot be detached from the audio graph until the page reloads, so that variant has no clean undo.
- **Observe:** `Runtime.evaluate("document.querySelectorAll('canvas').length")` goes up by the number of videos; visually, pause the video: the picture stops late.
- **Privileges:** desktop user (browser started with the debug port).
- **Works on:** X11 yes / Wayland yes / container desktop yes (Chromium in an unprivileged container needs `--no-sandbox`).
- **Effort:** M.
- **Demo impact:** 5.
- **Evidence:** docs, from memory: https://developer.mozilla.org/en-US/docs/Web/API/HTMLVideoElement/requestVideoFrameCallback and https://developer.mozilla.org/en-US/docs/Web/API/AudioContext/createMediaElementSource (not run).
- **Risks:** DRM video cannot be captured (black canvas). Overlay does not follow the video into fullscreen. WebAudio variant: cross-origin media without CORS goes silent, and a suspended `AudioContext` mutes the video until a user gesture. Use a local demo clip.

### AP-19 Wobbly playback speed
- **Experience:** Music and video drift between 88 % and 112 % speed with the pitch bending like a worn cassette.
- **Mechanism:** Injected JS sets `playbackRate` on every media element on a slow sine and sets `preservesPitch = false`.
- **Enable:** CDP injector `on("wobble")`.
- **Undo:** `off("wobble")` restores each element's saved `playbackRate` and `preservesPitch`.
- **Observe:** `Runtime.evaluate("document.querySelector('video').playbackRate")` changes between calls; returns the saved value after undo.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland yes / container desktop yes.
- **Effort:** S.
- **Demo impact:** 4.
- **Evidence:** docs, from memory: https://developer.mozilla.org/en-US/docs/Web/API/HTMLMediaElement/playbackRate (not run).
- **Risks:** Some players reset the rate; the 250 ms timer simply re-applies it.

### AP-20 Scroll lag
- **Experience:** The page scrolls 600 ms after the wheel moves, so people overshoot and yo-yo.
- **Mechanism:** Capture-phase non-passive `wheel` listener cancels the event and replays it with `scrollBy` after a timeout.
- **Enable:** CDP injector `on("scroll_lag")`.
- **Undo:** `off("scroll_lag")` removes the listener.
- **Observe:** scroll once: `window.scrollY` is unchanged immediately and changed 600 ms later.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland yes / container desktop yes.
- **Effort:** S.
- **Demo impact:** 4.
- **Evidence:** docs, from memory: https://developer.mozilla.org/en-US/docs/Web/API/Element/wheel_event (not run).
- **Risks:** Only wheel/touchpad scrolling; keyboard and scrollbar dragging stay instant. Nested scroll containers scroll the page instead.

### AP-21 Typing lag in web inputs
- **Experience:** In any text box on a web page each character appears 700 ms after the key press.
- **Mechanism:** Capture-phase `beforeinput` listener cancels `insertText` and replays it with `document.execCommand('insertText')` after a delay (keeps undo history and fires normal input events).
- **Enable:** CDP injector `on("type_lag")`.
- **Undo:** `off("type_lag")` removes the listener; characters already queued still arrive.
- **Observe:** type `abc` quickly: the field is empty for 0.7 s, then fills.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland yes / container desktop yes.
- **Effort:** S.
- **Demo impact:** 4.
- **Evidence:** docs, from memory: https://developer.mozilla.org/en-US/docs/Web/API/Element/beforeinput_event (not run).
- **Risks:** Rich editors that handle keys themselves (Google Docs, canvas-based editors) ignore it. If focus moves before the replay, text lands in the new field (funny, but know it).

### AP-22 Clicks hit the previous hover target
- **Experience:** You click the green button but the red one you passed over a second ago is the one that gets pressed.
- **Mechanism:** A `mousemove` listener records the element under the pointer with timestamps; a capture-phase `click` listener cancels the real click and calls `.click()` on the element recorded 1 s earlier.
- **Enable:** CDP injector `on("old_click")`.
- **Undo:** `off("old_click")` removes both listeners.
- **Observe:** on a test page with two buttons that log their name, hover A, move to B, click: the log shows A.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland yes / container desktop yes.
- **Effort:** S.
- **Demo impact:** 5.
- **Evidence:** docs, from memory: https://developer.mozilla.org/en-US/docs/Web/API/HTMLElement/click (not run).
- **Risks:** Could press something unintended on a real site (a "delete" or "buy" button): enable only on the local demo pages (check `location.hostname`).

### AP-23 Layout drift
- **Experience:** The page very slowly tilts and slides; text and buttons are no longer where they were a minute ago.
- **Mechanism:** A constructable stylesheet pushed to `document.adoptedStyleSheets` with a long transition on `body { transform: rotate(1.5deg) translateX(14px) }`. CSSOM changes are not blocked by page CSP.
- **Enable:** CDP injector `on("drift")`.
- **Undo:** `off("drift")` removes the sheet from `adoptedStyleSheets`.
- **Observe:** `getComputedStyle(document.body).transform` is not `none`.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland yes / container desktop yes.
- **Effort:** S.
- **Demo impact:** 3.
- **Evidence:** docs, from memory: https://developer.mozilla.org/en-US/docs/Web/API/Document/adoptedStyleSheets (not run).
- **Risks:** `transform` on `body` changes how `position: fixed` children are laid out on some sites. Overlaps with the display track: coordinate.

### AP-24 Stale page
- **Experience:** You navigate to a new page; the address bar shows the new URL but the content is still the previous page for 3 s.
- **Mechanism:** The daemon takes a `Page.captureScreenshot` of each tab every 2 s and keeps the last one in memory. A script registered with `Page.addScriptToEvaluateOnNewDocument` adds a full-viewport fixed `<img>` with that screenshot at document start and removes it after a timeout.
- **Enable:** per tab: register the new-document script with the latest screenshot embedded as a data URL; re-register after each capture.
- **Undo:** `Page.removeScriptToEvaluateOnNewDocument(identifier)`, stop capturing, and evaluate a snippet that removes any overlay still on screen.
- **Observe:** after navigation `document.getElementById('__dsy_stale')` exists for 3 s, then is gone.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland yes / container desktop yes.
- **Effort:** M.
- **Demo impact:** 4.
- **Evidence:** docs, from memory: https://chromedevtools.github.io/devtools-protocol/tot/Page/ (the page did not load this session; not run).
- **Risks:** Screenshots hold whatever was on screen: keep them in memory only and never write them to disk. Capturing every 2 s costs CPU on a software-rendered VM.

### AP-25 Captions offset
- **Experience:** Subtitles appear 2 s after the line is spoken.
- **Mechanism:** On our own demo page (a `<video>` with a WebVTT `<track>`), shift every cue: `for (const c of track.cues) { c.startTime += 2; c.endTime += 2; }`. On YouTube captions are DOM nodes, so it needs a MutationObserver that hides the real caption window and re-shows the text late.
- **Enable:** CDP injector `on("cue_shift")`.
- **Undo:** subtract the same offset from every cue (exact).
- **Observe:** `video.textTracks[0].cues[0].startTime` is 2 s larger than in the .vtt file.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland yes / container desktop yes.
- **Effort:** S on our own page; M and fragile on YouTube.
- **Demo impact:** 3.
- **Evidence:** docs, from memory: https://developer.mozilla.org/en-US/docs/Web/API/VTTCue (not run).
- **Risks:** YouTube's DOM changes without notice and needs the network: prefer the local page.

### AP-26 Tab slow motion
- **Experience:** One tab runs at an eighth of its normal CPU speed: a JS game or reaction test becomes a slideshow while the rest of the desktop is fine.
- **Mechanism:** CDP `Emulation.setCPUThrottlingRate`.
- **Enable:** `Emulation.setCPUThrottlingRate {"rate": 8}` on the tab's session.
- **Undo:** `{"rate": 1}`. Closing the DevTools connection also clears it.
- **Observe:** `Runtime.evaluate` a busy loop (`let t=performance.now(); for(let i=0;i<3e7;i++); performance.now()-t`): about 8 times slower.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland yes / container desktop yes.
- **Effort:** S.
- **Demo impact:** 3.
- **Evidence:** docs, from memory: https://chromedevtools.github.io/devtools-protocol/tot/Emulation/ (not run).
- **Risks:** Chromium only (not available over Firefox BiDi).

### AP-27 Browser clock in the wrong timezone
- **Experience:** A web clock or calendar shows a time hours away from the panel clock; "today" may be tomorrow.
- **Mechanism:** CDP `Emulation.setTimezoneOverride` (and `Emulation.setLocaleOverride` for date and number formats).
- **Enable:** `Emulation.setTimezoneOverride {"timezoneId": "Pacific/Kiritimati"}`.
- **Undo:** `Emulation.setTimezoneOverride {"timezoneId": ""}`.
- **Observe:** `Runtime.evaluate("Intl.DateTimeFormat().resolvedOptions().timeZone")` returns the override, then the system zone.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland yes / container desktop yes.
- **Effort:** S.
- **Demo impact:** 2.
- **Evidence:** docs, from memory: https://chromedevtools.github.io/devtools-protocol/tot/Emulation/ (not run).
- **Risks:** Only visible on pages that show local time; pair it with the stopwatch/clock demo task.

### AP-28 Double-click time
- **Experience:** With 60 ms nobody can double-click any more (folders will not open); with 2500 ms two unrelated clicks become a double-click and things open by themselves.
- **Mechanism:** XSETTINGS `Net/DoubleClickTime`, served live to GTK apps by xfsettingsd.
- **Enable:** `xf_set xsettings /Net/DoubleClickTime int 60`
- **Undo:** `xf_restore xsettings /Net/DoubleClickTime`
- **Observe:** `$AU xfconf-query -c xsettings -p /Net/DoubleClickTime` prints 60; double-clicking a folder in Thunar only selects it.
- **Privileges:** desktop user (session bus).
- **Works on:** X11 yes / Wayland no (XSETTINGS) / container desktop yes (needs xfsettingsd and a session bus).
- **Effort:** S.
- **Demo impact:** 3.
- **Evidence:** docs: https://gitlab.xfce.org/xfce/xfce4-settings/-/raw/master/xfsettingsd/xsettings.xml (channel `xsettings`, `Net/DoubleClickTime` int, default 400; `Net/DoubleClickDistance` int, default 5). Not run.
- **Risks:** Non-GTK apps (Chromium page content) use their own timing.

### AP-29 Alt+Tab reversed
- **Experience:** Alt+Tab goes backwards through the windows and Alt+Shift+Tab forwards, so a quick "switch back" lands in the wrong window.
- **Mechanism:** xfwm4 reads its key bindings from the `xfce4-keyboard-shortcuts` channel.
- **Enable:** `xf_set xfce4-keyboard-shortcuts '/xfwm4/custom/<Alt>Tab' string cycle_reverse_windows_key; xf_set xfce4-keyboard-shortcuts '/xfwm4/custom/<Alt><Shift>Tab' string cycle_windows_key`
- **Undo:** `xf_restore` both properties.
- **Observe:** `$AU xfconf-query -c xfce4-keyboard-shortcuts -l -v | grep -i tab` shows the swapped actions; with three windows, Alt+Tab selects the least recently used one.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland no / container desktop yes (the VNC client must pass Alt+Tab through to the guest).
- **Effort:** S.
- **Demo impact:** 3.
- **Evidence:** docs (search summary, pages not opened): https://forum.xfce.org/viewtopic.php?id=11422 and https://mail.xfce.org/pipermail/xfce/2016-September/035219.html (bindings live under `/xfwm4/custom/`, actions `cycle_windows_key` / `cycle_reverse_windows_key`). Not run.
- **Risks:** On a fresh profile the bindings may exist only under `/xfwm4/default/`: list first. Reports of xfwm4 not picking up a change until `xfwm4 --replace`. On a Mac host Alt+Tab may be taken by the host or by UTM before the guest sees it.

### AP-30 Focus lags the pointer
- **Experience:** Keyboard focus follows the mouse, 1.5 s late, and without raising the window: you click in the editor, drift the pointer away, and your typing lands in whichever window the pointer was over.
- **Mechanism:** xfwm4 focus model properties, applied live.
- **Enable:** `xf_set xfwm4 /general/click_to_focus bool false; xf_set xfwm4 /general/focus_delay int 1500; xf_set xfwm4 /general/raise_on_focus bool false`
- **Undo:** `xf_restore` the three properties.
- **Observe:** `$AU xfconf-query -c xfwm4 -p /general/click_to_focus` prints `false`; hover a second window without clicking and `xdotool getwindowfocus getwindowname` changes after 1.5 s.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland no (xfwm4 is X11 only) / container desktop yes.
- **Effort:** S.
- **Demo impact:** 5.
- **Evidence:** docs: https://gitlab.xfce.org/xfce/xfwm4/-/raw/master/defaults/defaults (`click_to_focus=true`, `focus_delay=250`, `focus_new=true`, `raise_on_focus=false`, `raise_delay=250`: so `raise_on_focus` is already off by default and setting it only guards against a changed profile). That xfwm4 applies these live: docs, from memory. Not run.
- **Risks:** Also redirects typing away from the kill-switch terminal: the kill switch must not depend on keyboard focus (phone UI or a global hotkey). Variant: `/general/focus_new false` so new windows open without focus.

### AP-31 Wrong default app
- **Experience:** Double-clicking `notes.txt` opens the image viewer (which complains); a `.png` opens in the text editor as binary noise.
- **Mechanism:** A desktop-specific `xfce-mimeapps.list` in the user's config dir takes precedence over `mimeapps.list`. The file does not normally exist, so creating and deleting it never touches the user's own associations.
- **Enable:** `printf '[Default Applications]\ntext/plain=org.xfce.ristretto.desktop\nimage/png=org.xfce.mousepad.desktop\n' > /home/$U/.config/xfce-mimeapps.list` (refuse if the file already exists).
- **Undo:** `rm /home/$U/.config/xfce-mimeapps.list`
- **Observe:** `$AU gio mime text/plain` reports ristretto as the default; after undo it reports the editor again.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland yes (needs `XDG_CURRENT_DESKTOP=XFCE`) / container desktop yes.
- **Effort:** S.
- **Demo impact:** 4.
- **Evidence:** docs, from memory: https://specifications.freedesktop.org/mime-apps-spec/latest/ (desktop-specific `$desktop-mimeapps.list` lookup). Not run.
- **Risks:** Running apps cache associations; Thunar normally notices the change through file monitoring but confirm. Desktop file names differ per release (`org.xfce.mousepad.desktop` vs `mousepad.desktop`): look them up with `ls /usr/share/applications`.

### AP-32 Launcher mismatch
- **Experience:** Clicking "Firefox" in the applications menu opens the file manager; "Terminal" opens the calculator.
- **Mechanism:** A `.desktop` file with the same file name in a data dir that comes earlier in the lookup order overrides the system one. Either an overlay dir that is on `XDG_DATA_DIRS` from session start and empty when off (`/run/desync/xdg/applications`, on tmpfs), or `~/.local/share/applications/` if we do not control session start.
- **Enable:** `sed 's|^Exec=.*|Exec=thunar|' /usr/share/applications/firefox-esr.desktop > /run/desync/xdg/applications/firefox-esr.desktop`
- **Undo:** `rm /run/desync/xdg/applications/firefox-esr.desktop`
- **Observe:** `$AU gtk-launch firefox-esr` opens Thunar instead of the browser; the applications menu entry still says Firefox. After undo the same command opens the browser.
- **Privileges:** desktop user for the file; root once to put the overlay dir on the session's `XDG_DATA_DIRS`.
- **Works on:** X11 yes / Wayland yes / container desktop yes (set `XDG_DATA_DIRS` in the session start script).
- **Effort:** S.
- **Demo impact:** 4.
- **Evidence:** docs, from memory: https://specifications.freedesktop.org/desktop-entry-spec/latest/ (desktop file ID precedence). Not run.
- **Risks:** `XDG_DATA_DIRS` is read at process start, so the overlay dir must be configured before login. xfce4-panel launcher buttons keep their own copy of the `.desktop` file under `~/.config/xfce4/panel/launcher-N/` and are not affected (docs, from memory): use the applications menu, the app finder or desktop icons in the demo. `~/.config/environment.d` is not read by a lightdm/Xsession XFCE login; use `/etc/X11/Xsession.d/` or the container's start script.

### AP-33 File manager mood swings
- **Experience:** Thunar suddenly opens things on a single click, so every habitual double-click opens two windows or two copies of the app; hidden files appear and disappear.
- **Mechanism:** Thunar preferences in the `thunar` xfconf channel.
- **Enable:** `xf_set thunar /misc-single-click bool true` (optional: `xf_set thunar /last-show-hidden bool true`)
- **Undo:** `xf_restore thunar /misc-single-click` (and the other property).
- **Observe:** `$AU xfconf-query -c thunar -p /misc-single-click` prints `true`; one click on a folder enters it.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland yes / container desktop yes.
- **Effort:** S.
- **Demo impact:** 3.
- **Evidence:** docs, from memory: https://docs.xfce.org/xfce/thunar/hidden-settings (not run).
- **Risks:** Confirm that a running Thunar applies the change without restart. Single-click on a script or launcher runs it: keep the demo folder free of executables.

### AP-34 Lying tray icons
- **Experience:** The panel shows "battery 3 %, charging" on a VM with no battery, Wi-Fi "disconnected" while pages load, volume "muted" while music plays, layout "DE" while typing US.
- **Mechanism:** A small Python GTK 3 process creating `Gtk.StatusIcon`s (XEmbed tray) with themed icon names and tooltips, optionally animated.
- **Enable:** `$AU python3 -c "import gi; gi.require_version('Gtk','3.0'); from gi.repository import Gtk; i=Gtk.StatusIcon.new_from_icon_name('battery-caution-charging'); i.set_tooltip_text('Battery 3% (charging)'); Gtk.main()" &`
- **Undo:** kill that process (the icons disappear with it).
- **Observe:** the icon is visible in the panel; `xwininfo -root -tree | grep -i python` shows the tray window.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland no for `Gtk.StatusIcon` (a StatusNotifierItem via AyatanaAppIndicator would work) / container desktop yes (panel needs the status tray plugin).
- **Effort:** S.
- **Demo impact:** 3.
- **Evidence:** docs, from memory: https://docs.gtk.org/gtk3/class.StatusIcon.html (not run).
- **Risks:** Small on a projector: use the tooltip plus a notification, or scale the panel. Icon names depend on the icon theme.

### AP-35 Lying panel clock
- **Experience:** The panel clock shows Tokyo time, or minutes where hours should be, while `date` and the phone in your hand disagree.
- **Mechanism:** xfce4-panel clock plugin properties (`timezone`, `digital-time-format`) in the `xfce4-panel` channel.
- **Enable:** `N=$($AU xfconf-query -c xfce4-panel -l -v | awk '$2=="clock"{print $1}')`; then `xf_set xfce4-panel $N/timezone string Asia/Tokyo` or `xf_set xfce4-panel $N/digital-time-format string '%M:%H'`
- **Undo:** `xf_restore xfce4-panel $N/timezone` (and the format property).
- **Observe:** `$AU xfconf-query -c xfce4-panel -l -v | grep "$N/"` shows the new values; panel time differs from `date +%H:%M`.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland yes / container desktop yes.
- **Effort:** S.
- **Demo impact:** 3.
- **Evidence:** docs, from memory: https://docs.xfce.org/xfce/xfce4-panel/clock (not run).
- **Risks:** Property names changed between panel versions (4.16 used `digital-format`): list the plugin's properties on the target first. This is the panel display only; the system clock belongs to the time track.

### AP-36 Locale mismatch
- **Experience:** `date` answers in German, error messages too, a newly opened Thunar has a German menu with Japanese dates, the calculator wants a decimal comma.
- **Mechanism:** Terminal: the prompt hook exports `LC_ALL`. GUI apps: wrapper launchers (AP-32 overlay) with `Exec=env LANG=de_DE.UTF-8 LC_TIME=ja_JP.UTF-8 LC_NUMERIC=fr_FR.UTF-8 thunar`.
- **Enable:** terminal: `echo locale > /run/desync/shell/active` (locale from `DESYNC_LOCALE`, default `de_DE.UTF-8`). GUI: write the wrapper `.desktop` file.
- **Undo:** terminal: `: > /run/desync/shell/active` (hook restores or unsets `LC_ALL`). GUI: remove the wrapper; apps already running keep their locale until relaunched.
- **Observe:** `locale` in the terminal shows the override; `date` prints German month names; `tr '\0' '\n' < /proc/$PID/environ | grep ^LC_` for a GUI app.
- **Privileges:** desktop user; root once at image build to generate locales (`locale-gen`, or install `locales-all` on Debian).
- **Works on:** X11 yes / Wayland yes / container desktop yes (locales must be in the image).
- **Effort:** S (terminal), M (GUI wrappers).
- **Demo impact:** 4.
- **Evidence:** terminal part: ran the hook logic (macOS host, not the Linux target; the locale itself was not exercised). Rest: docs, from memory: https://man7.org/linux/man-pages/man7/locale.7.html
- **Risks:** If the locale is not generated nothing visible changes (and bash prints a warning). Ubuntu ships translations in separate `language-pack-*` packages.

### AP-37 Emacs key theme
- **Experience:** In GTK text fields Ctrl+A jumps to the start of the line instead of selecting all, Ctrl+K deletes to end of line, Ctrl+W cuts: the copy-paste exercise falls apart.
- **Mechanism:** XSETTINGS `Gtk/KeyThemeName`.
- **Enable:** `xf_set xsettings /Gtk/KeyThemeName string Emacs`
- **Undo:** `xf_restore xsettings /Gtk/KeyThemeName`
- **Observe:** `$AU xfconf-query -c xsettings -p /Gtk/KeyThemeName` prints `Emacs`; in Mousepad Ctrl+A moves the cursor and selects nothing.
- **Privileges:** desktop user.
- **Works on:** X11 yes (GTK 3 apps) / Wayland no / container desktop yes.
- **Effort:** S.
- **Demo impact:** 2.
- **Evidence:** property exists (`Gtk/KeyThemeName`, string, default empty): docs: https://gitlab.xfce.org/xfce/xfce4-settings/-/raw/master/xfsettingsd/xsettings.xml . What the Emacs theme rebinds: docs, from memory: https://docs.gtk.org/gtk3/property.Settings.gtk-key-theme-name.html . Not run.
- **Risks:** GTK 4 removed key themes. A true copy/paste shortcut swap is not possible through xfconf: those shortcuts belong to each toolkit and app, not to XFCE; XFCE's shortcut channel only binds window-manager actions and commands. It has to be a key remap, which is the input track's area.

### AP-38 Screen blink
- **Experience:** The whole screen goes black for a third of a second at random moments, like a loose cable.
- **Mechanism:** DPMS forced off and on.
- **Enable:** `$AU sh -c 'xset dpms force off; sleep 0.3; xset dpms force on'`
- **Undo:** `$AU xset dpms force on` (any key or pointer movement also wakes it). If DPMS was disabled before (`xset q | grep "DPMS is"`), restore with `xset -dpms`.
- **Observe:** `$AU xset q | grep "Monitor is"` reports `Off` during the pulse and `On` after.
- **Privileges:** desktop user.
- **Works on:** X11 yes / Wayland no / container desktop partial (Xvfb/Xvnc may have no DPMS extension, or accept it with no visible change).
- **Effort:** S.
- **Demo impact:** 3.
- **Evidence:** docs, from memory: https://manpages.debian.org/trixie/x11-xserver-utils/xset.1.en.html (not run).
- **Risks:** May trigger a screen locker: disable light-locker/xfce4-screensaver in the demo image. Whether a virtio-gpu display under UTM actually blanks needs testing; the display track's black overlay window is the fallback.

### AP-39 Keyboard LEDs out of sync
- **Experience:** The Caps Lock light is on while typing is lower case.
- **Mechanism:** Write the LED directly: `/sys/class/leds/input*::capslock/brightness`. `xset led named "Scroll Lock"` works for LEDs not bound to keyboard state; `setleds` only works on a text console, not under X.
- **Enable:** `for f in /sys/class/leds/*::capslock/brightness; do cat $f > /run/desync/led.$(basename $(dirname $f)); echo 1 > $f; done`
- **Undo:** write each saved value back to its `brightness` file.
- **Observe:** `cat /sys/class/leds/*::capslock/brightness` prints 1 while `xset q | grep "Caps Lock"` says `off`.
- **Privileges:** root.
- **Works on:** X11 yes / Wayland yes / container desktop no (no input LED devices).
- **Effort:** S.
- **Demo impact:** 1.
- **Evidence:** docs, from memory: https://docs.kernel.org/leds/leds-class.html (not run).
- **Risks:** In a VM the guest LED state usually never reaches the Mac's physical keyboard, and the audience cannot see a keyboard anyway. Listed for completeness; an on-screen fake indicator (AP-34) does the same job visibly.

### AP-40 Autocorrect from hell
- **Experience:** In a chat box "the" becomes "teh", "hello" becomes "jello", "meeting" becomes "melting" the moment you press space.
- **Mechanism:** Web inputs: injected JS watches `input` events and replaces the word before the cursor from a dictionary (`setRangeText` or `execCommand('insertText')`). System-wide on X11: `autokey-gtk` with a phrase folder in a throwaway `XDG_CONFIG_HOME`.
- **Enable:** CDP injector `on("autocorrect")`; or `$AU env XDG_CONFIG_HOME=/run/desync/autokey-config autokey-gtk &`
- **Undo:** `off("autocorrect")`; or kill the autokey process. Text already replaced stays replaced (it is the volunteer's demo text).
- **Observe:** type `the ` in a textarea: its `.value` ends with `teh `.
- **Privileges:** desktop user.
- **Works on:** web variant: X11 yes / Wayland yes / container desktop yes. autokey: X11 yes / Wayland no / container desktop yes.
- **Effort:** S (web variant), M (autokey).
- **Demo impact:** 5.
- **Evidence:** espanso has no arm64 Linux build (v2.4.1 assets: `espanso-debian-x11-amd64.deb`, `espanso-debian-wayland-amd64.deb`, `Espanso-X11.AppImage`): docs: https://api.github.com/repos/espanso/espanso/releases/latest . autokey is a Python X11 application ("will not function 100% on distributions that default to using Wayland"): docs: https://pypi.org/project/autokey/ ; packaged in Debian as `autokey-gtk`/`autokey-qt`: docs: https://packages.debian.org/sid/source/autokey . Not run.
- **Risks:** Never apply word replacement to terminal input: it could turn a harmless command into a harmful one. An IBus engine would work on both X11 and Wayland but is L effort. Building espanso from source (Rust) on arm64 is not worth the time.

## Demo tasks

| # | Task for the volunteer | What the audience sees go wrong | Effect families exposed |
|---|---|---|---|
| 1 | Terminal: "run `ls`, then `date`, then `cd Documents` and tell us where you are" | late echo, answers to the wrong question, stale prompt | AP-01 to AP-08, AP-36 |
| 2 | Play the lip-sync clip (person counting and clapping) and clap along | picture behind sound, pitch wobble, late captions | AP-18, AP-19, AP-25, AP-26 |
| 3 | "Tell us when 10 seconds are up" with a stopwatch app next to the panel clock | app clock too fast, panel clock in Tokyo, web clock tomorrow | AP-12, AP-13, AP-27, AP-35 |
| 4 | File manager: "move report.txt into Done, rename it, delete the draft" | file walks back, trash returns it, folder lags | AP-14 to AP-17, AP-28, AP-33 |
| 5 | "Open notes.txt in the text editor, then start the browser" | wrong app opens, launcher starts something else | AP-31, AP-32, AP-30 |
| 6 | Local chat page: "send the message: hello, the meeting is at three" | typing lag, autocorrect, focus drifts to another window | AP-21, AP-40, AP-30, AP-37 |
| 7 | Local reaction game: "click the green button as soon as it lights" | click lands on the previous target, tab in slow motion, app stutters | AP-22, AP-26, AP-09, AP-10 |
| 8 | "Scroll to the paragraph about penguins and read the first line" | scroll overshoots, page tilts, old page still showing | AP-20, AP-23, AP-24 |
| 9 | Paint app or browser canvas: "draw a circle" | stutter turns the circle into a polygon, slow motion | AP-09, AP-10, AP-11 |
| 10 | "Copy line 3 from the left editor into the right one and switch back" | Alt+Tab goes the wrong way, Ctrl+A misbehaves, focus lags | AP-29, AP-30, AP-37 |

Tasks 1, 2, 4, 6 and 7 are the strongest: each fails visibly within 10 seconds, is readable from the back of a room, and needs only local content (a clip, a chat page, a reaction page and a demo folder shipped with the daemon), so nothing depends on the network.

## Recommended implementation approach

1. One pattern for every effect: "always installed, pass-through by default, flipped at runtime". The PTY proxy, the bash hook, the XDG overlay dir, the FUSE mount, any preload shim and the DevTools connection are all set up once (at session or app start) and do nothing until the daemon changes a state file or sends a message. This is what makes effects live-toggleable even though the hookups only reach newly started processes.
2. Effect interface in the daemon: `enable(params)`, `disable()`, `observe()` (returns evidence, for example the value read back or `cgroup.events`), and `panic()`. Each `enable` records the prior value before changing anything (`stty -g`, the old xfconf value or "absent", the original cgroup path, saved `playbackRate`). `disable` restores that record, never a hard-coded default.
3. Four shared pieces unlock about 30 effects: (a) `desync_pty.py` plus control socket: AP-01 to AP-04, AP-08; (b) `hook.sh` with one "active" file: AP-05 to AP-07, AP-36; (c) a CDP supervisor that attaches to every page target and keeps a `name -> identifier` map: AP-18 to AP-27, AP-40; (d) `xf_set`/`xf_restore` with an on-disk journal: AP-28 to AP-30, AP-33, AP-35, AP-37.
4. Fail-safe by construction where possible: the PTY proxy reverts when the socket closes (tested); CDP `Emulation.*` overrides end when the connection closes; injected page scripts should check a heartbeat the daemon refreshes every 2 s and tear themselves down if it stops. SIGSTOP and the freezer are not fail-safe, so they get an independent watchdog process whose only job is `kill -CONT` / `cgroup.freeze 0` when the daemon's heartbeat file is older than 2 s.
5. Panic order: resume processes first (SIGCONT, thaw, `cpu.max` back to max), then `{}` to all proxies, clear the shell "active" file, detach the browser (run every teardown, remove every new-document script), replay the xfconf journal, remove overlay files, `fusermount -uz`. Wire the same script to the systemd unit's `ExecStopPost=` and to service start (undo-on-boot for anything a power-off left behind).
6. Build order for the container MVP: (a), (b), (c), AP-14 and (d) all work in a Debian container desktop. Leave cgroups, FUSE, DPMS and LEDs for the VM.
7. Browser choice: Chromium from Debian with CDP. Start it from our own launcher with `--remote-debugging-port=9222 --user-data-dir=<dedicated dir>`; the port listens on 127.0.0.1 only. Firefox ESR 140 would need WebDriver BiDi (`script.addPreloadScript` / `script.removePreloadScript` / `script.evaluate`), has no CPU throttle, and is a second code path: skip unless required. A preloaded extension survives daemon restarts and gets a clean `document_start` hook, but needs its own message plumbing to the daemon, an install step (`--load-extension` or Debian's `/usr/share/chromium/extensions`), and cannot do `Emulation.*`: CDP is less work and has cleaner attach/detach semantics. (BiDi command names and the extension comparison are from memory: https://w3c.github.io/webdriver-bidi/ ; not run.)

## Proof-of-concept snippets

Snippets 1 and 2 were executed on the macOS host. Snippets 3 to 5 and the hookup files were only syntax-checked (`compile()`, `bash -n`, `node --check` on the six JS effects); a syntax check is not a test, so they are labelled "not run".

### 1. PTY proxy (`desync_pty.py`): AP-01 to AP-04

Evidence: ran (macOS host, Darwin 27 arm64, Python 3.15, bash 3.2; not the Linux target). A harness ran the proxy inside a PTY, played the daemon on the control socket and asserted: pass-through latency under 1 ms; window size forwarded (`stty size` = `33 111` after `TIOCSWINSZ`); 700 ms delay measured 0.706 s and 0.0006 s after undo; echo lag 400 ms measured 0.401 s; swap showed nothing, then output 1, then output 2, and live output after undo; drop 0.5 showed about half the characters; closing the daemon socket reverted to pass-through; exit status 7 propagated. Two bugs found and fixed by running it: on macOS the master does not reliably report EOF when the shell exits (now handled with a SIGCHLD wakeup pipe), and `tcsetattr(TCSADRAIN)` on exit could fail with EINTR (now `TCSANOW`). On Linux the master read fails with EIO at child exit, which is handled but was not exercised.

```python
#!/usr/bin/env python3
"""desync-pty: transparent PTY proxy with live-toggled desync modes.

Usage:  desync_pty.py [cmd ...]            (default: $SHELL)
Control: connects as a client to the Unix stream socket $DESYNC_PTY_SOCK
(default /run/desync/pty.sock) and reads newline-delimited JSON, each line
being the COMPLETE desired state:
    {"delay_ms": 0, "echo_ms": 0, "drop": 0.0, "swap": false}
Undo for everything = send {} (or close the socket / kill the daemon):
the proxy flushes anything it is holding and becomes a plain pass-through.
"swap" (show the previous command's output) needs the shell to print the
marker ESC ] 133 ; D BEL at every prompt (PROMPT_COMMAND, see rcfile).
"""
import collections, errno, fcntl, json, os, pty, random, select, signal
import socket, sys, termios, time, tty

SOCK = os.environ.get("DESYNC_PTY_SOCK", "/run/desync/pty.sock")
MARK = b"\x1b]133;D\x07"
CAP_TIMEOUT = 2.0          # give up holding output after this long


class State:
    def __init__(self):
        self.apply({})

    def apply(self, d):
        self.delay = float(d.get("delay_ms", 0)) / 1000.0
        self.echo = float(d.get("echo_ms", 0)) / 1000.0
        self.drop = float(d.get("drop", 0.0))
        self.swap = bool(d.get("swap", False))


def write_all(fd, data):
    while data:
        try:
            n = os.write(fd, data)
        except InterruptedError:
            continue
        data = data[n:]


def main():
    argv = sys.argv[1:] or [os.environ.get("SHELL", "/bin/bash")]
    pid, master = pty.fork()
    if pid == 0:
        os.environ["DESYNC_PTY"] = "1"
        os.execvp(argv[0], argv)

    stdin, stdout = sys.stdin.fileno(), sys.stdout.fileno()
    old = None
    if os.isatty(stdin):
        old = termios.tcgetattr(stdin)
        tty.setraw(stdin)

    def winch(*_):
        try:
            ws = fcntl.ioctl(stdin, termios.TIOCGWINSZ, b"\0" * 8)
            fcntl.ioctl(master, termios.TIOCSWINSZ, ws)
        except OSError:
            pass
    signal.signal(signal.SIGWINCH, winch)
    winch()
    # wake select() when the child exits (macOS does not always report EOF
    # on the master; on Linux the read fails with EIO instead)
    wake_r, wake_w = os.pipe()
    os.set_blocking(wake_r, False); os.set_blocking(wake_w, False)
    signal.set_wakeup_fd(wake_w, warn_on_full_buffer=False)
    signal.signal(signal.SIGCHLD, lambda *_: None)

    st = State()
    outq = collections.deque()      # (release_time, bytes)
    esc = 0                          # escape-sequence parser state for drop
    capturing, cur, prev, cap_start = False, b"", b"", 0.0
    last_key = 0.0
    ctl, ctl_buf, next_try = None, b"", 0.0

    def drop_filter(data):
        nonlocal esc
        out = bytearray()
        for b in data:
            if esc == 0:
                if b == 0x1b:
                    esc = 1
                elif (0x30 <= b <= 0x39 or 0x41 <= b <= 0x5a or 0x61 <= b <= 0x7a) \
                        and random.random() < st.drop:
                    continue
            elif esc == 1:
                if b == 0x5b: esc = 2                       # CSI
                elif b in (0x5d, 0x50, 0x5e, 0x5f): esc = 3  # OSC/DCS/PM/APC
                elif 0x20 <= b <= 0x2f: esc = 5              # intermediates
                else: esc = 0
            elif esc == 2:
                if 0x40 <= b <= 0x7e: esc = 0
            elif esc == 3:
                if b == 0x07: esc = 0
                elif b == 0x1b: esc = 4
            elif esc == 4:
                esc = 0
            elif esc == 5:
                if not 0x20 <= b <= 0x2f: esc = 0
            out.append(b)
        return bytes(out)

    def emit(data, key_recent=False):
        if not data:
            return
        if st.drop > 0:
            data = drop_filter(data)
        d = st.delay
        if st.echo > 0 and key_recent and len(data) <= 8:
            d = max(d, st.echo)
        if d <= 0 and not outq:
            write_all(stdout, data)
            return
        t = time.monotonic() + d
        if outq and t < outq[-1][0]:
            t = outq[-1][0]          # never reorder
        outq.append((t, data))

    def flush_all():
        nonlocal capturing, cur, prev
        while outq:
            write_all(stdout, outq.popleft()[1])
        if cur:
            write_all(stdout, cur.replace(MARK, b""))
        capturing, cur, prev = False, b"", b""

    def connect():
        try:
            s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            s.settimeout(0.2)
            s.connect(SOCK)
            s.setblocking(False)
            return s
        except OSError:
            return None

    status = 0
    try:
        while True:
            now = time.monotonic()
            if ctl is None and now >= next_try:
                ctl, next_try = connect(), now + 1.0
            while outq and outq[0][0] <= now:
                write_all(stdout, outq.popleft()[1])
            timeout = 0.5
            if outq:
                timeout = max(0.0, min(timeout, outq[0][0] - now))
            if capturing:
                timeout = min(timeout, 0.2)
                if now - cap_start > CAP_TIMEOUT:   # long-running command: let go
                    emit(cur); cur, capturing = b"", False
            fds = [stdin, master, wake_r] + ([ctl] if ctl else [])
            r, _, _ = select.select(fds, [], [], timeout)
            now = time.monotonic()

            if wake_r in r:
                try:
                    os.read(wake_r, 512)
                except BlockingIOError:
                    pass
                done, st_ = os.waitpid(pid, os.WNOHANG)
                if done:
                    status = os.waitstatus_to_exitcode(st_)
                    os.set_blocking(master, False)
                    try:                        # drain what the child left
                        while True:
                            tail = os.read(master, 65536)
                            if not tail:
                                break
                            emit(tail.replace(MARK, b""))
                    except OSError:
                        pass
                    break

            if ctl is not None and ctl in r:
                try:
                    chunk = ctl.recv(4096)
                except BlockingIOError:
                    chunk = None
                except OSError:
                    chunk = b""
                if chunk == b"":               # daemon gone => fail safe
                    ctl.close(); ctl, ctl_buf = None, b""
                    st.apply({}); flush_all()
                elif chunk:
                    ctl_buf += chunk
                    *lines, ctl_buf = ctl_buf.split(b"\n")
                    for line in lines:
                        try:
                            new = json.loads(line or b"{}")
                        except ValueError:
                            continue
                        flush_all()            # state change = clean slate
                        st.apply(new)

            if stdin in r:
                data = os.read(stdin, 4096)
                if not data:
                    break
                last_key = now
                if st.swap and not capturing and (b"\r" in data or b"\n" in data):
                    capturing, cur, cap_start = True, b"", now
                write_all(master, data)

            if master in r:
                try:
                    data = os.read(master, 65536)
                except OSError as e:           # Linux: EIO when child exits
                    if e.errno != errno.EIO:
                        raise
                    data = b""
                if not data:
                    break
                if st.swap and capturing:
                    cur += data
                    i = cur.find(MARK)
                    if i >= 0:
                        pre, post = cur[:i], cur[i + len(MARK):]
                        emit((prev or b"\r\n") + post)
                        prev, cur, capturing = pre, b"", False
                    elif b"\x1b[?1049h" in cur:   # full-screen app: let go
                        emit(cur); cur, capturing = b"", False
                else:
                    emit(data.replace(MARK, b""), key_recent=(now - last_key) < 0.08)
    finally:
        try:
            flush_all()
        except OSError:
            pass
        signal.signal(signal.SIGCHLD, signal.SIG_DFL)
        if old is not None:
            try:                    # TCSANOW: TCSADRAIN can block or get EINTR
                termios.tcsetattr(stdin, termios.TCSANOW, old)
            except (termios.error, OSError):
                pass
        try:
            _, st_ = os.waitpid(pid, 0)
            status = os.waitstatus_to_exitcode(st_)
        except ChildProcessError:
            pass
    sys.exit(status if status >= 0 else 128 - status)


if __name__ == "__main__":
    main()
```

Hookup files (not run; they need xfce4-terminal and a Linux bash):

```sh
#!/bin/sh
# /opt/desync/bin/desync-shell : set as xfce4-terminal's custom command (AP-01 Enable)
if [ -e /run/desync/shell/twin ]; then exec tmux -L desync new-session -A -s twin; fi   # AP-08
exec /usr/bin/python3 /opt/desync/desync_pty.py /bin/bash --rcfile /opt/desync/bashrc -i
```

```bash
# /opt/desync/bashrc : keeps the user's own ~/.bashrc untouched and adds our hooks on top
[ -f ~/.bashrc ] && . ~/.bashrc
PROMPT_COMMAND='printf "\033]133;D\007"'"${PROMPT_COMMAND:+;$PROMPT_COMMAND}"   # prompt marker for AP-03
. /opt/desync/hook.sh
```

Daemon side of the control socket, minimal (not run in this form; the test harness did the same thing):

```python
import json, os, socket
srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
os.makedirs("/run/desync", exist_ok=True)
srv.bind("/run/desync/pty.sock"); os.chmod("/run/desync/pty.sock", 0o666); srv.listen(16)
proxies = []                                  # accept() in a thread: proxies.append(conn)
def set_pty_state(state):                     # {} = everything off
    line = (json.dumps(state) + "\n").encode()
    for c in proxies[:]:
        try: c.sendall(line)
        except OSError: proxies.remove(c)
```

### 2. Bash prompt hook (`hook.sh`): AP-05, AP-06, AP-07, AP-36

Evidence: ran the logic non-interactively (macOS host, bash 3.2; not the Linux target): 14 assertions pass covering define, swap behaviour, the stale prompt text (including home shown as a literal `~`), saved and restored `PS1`, `LC_ALL` set and unset, "missing file means off". The `stty` branch and the real interactive `PROMPT_COMMAND` path were not exercised.

```bash
# desync shell hook: source this from the rcfile the PTY wrapper hands to bash
#   (bash --rcfile /opt/desync/bashrc, which sources ~/.bashrc first, then this).
# The daemon toggles effects by writing a space-separated list of names to
#   $DESYNC_SHELL_DIR/active   (empty or missing file = everything off).
# Every prompt re-reads it; any change first undoes ALL effects, then applies.
__dsy_dir=${DESYNC_SHELL_DIR:-/run/desync/shell}
__dsy_on=""
__dsy_prevdir=$PWD
__dsy_curdir=$PWD
__dsy_show=$PWD

__dsy_undo() {
  unset -f ls date pwd whoami 2>/dev/null
  if [ -n "${__dsy_ps1+x}" ]; then PS1=$__dsy_ps1; unset __dsy_ps1; fi
  if [ -n "${__dsy_stty+x}" ]; then stty "$__dsy_stty" 2>/dev/null; unset __dsy_stty; fi
  if [ -n "${__dsy_lc+x}" ]; then
    if [ "$__dsy_lc" = "-" ]; then unset LC_ALL; else LC_ALL=$__dsy_lc; fi
    unset __dsy_lc
  fi
}

__dsy_tick() {
  __dsy_prevdir=$__dsy_curdir; __dsy_curdir=$PWD
  local want="" e rest
  __dsy_show=$__dsy_prevdir            # what the stale prompt displays (home shown as ~)
  case $__dsy_show in "$HOME"*) rest=${__dsy_show#"$HOME"}; __dsy_show="~$rest" ;; esac
  [ -r "$__dsy_dir/active" ] && want=$(cat "$__dsy_dir/active")
  [ "$want" = "$__dsy_on" ] && return 0
  __dsy_undo
  for e in $want; do
    case $e in
      swap)        # commands answer for each other
        ls()     { command date; }
        date()   { command ls "$@"; }
        pwd()    { command whoami; }
        whoami() { builtin pwd; } ;;
      staleprompt) # prompt shows the directory you were in one command ago
        __dsy_ps1=$PS1; PS1='${__dsy_show}\$ ' ;;
      staircase)   # newlines stop returning the carriage
        __dsy_stty=$(stty -g 2>/dev/null) && stty -onlcr ;;
      locale)      # dates and messages in another language (locale must exist)
        __dsy_lc=${LC_ALL--}; export LC_ALL=${DESYNC_LOCALE:-de_DE.UTF-8} ;;
    esac
  done
  __dsy_on=$want
}
PROMPT_COMMAND="__dsy_tick${PROMPT_COMMAND:+;$PROMPT_COMMAND}"
```

### 3. Chromium DevTools injector: AP-18 to AP-23, AP-40

Evidence: not run (no Chromium was started with a debug port on this machine). Protocol method names are from memory of https://chromedevtools.github.io/devtools-protocol/ ; the launch flags are confirmed by docs: https://developer.chrome.com/blog/remote-debugging-port

```python
#!/usr/bin/env python3
"""desync-cdp: keep a set of JS effects installed in every Chromium tab.  NOT RUN.
Needs: apt install python3-websocket      (the websocket-client library)
Start Chromium with:
  chromium --remote-debugging-port=9222 --user-data-dir=/home/demo/.desync/chromium-profile
The daemon writes effect names (space separated) to /run/desync/browser/active.
"""
import json, sys, time, urllib.request
import websocket

PORT, ACTIVE = 9222, "/run/desync/browser/active"
PRE = "const D = (window.__dsy ??= {off: {}});"
LOCAL = r"/^(localhost|127\.0\.0\.1)?$/.test(location.hostname)"
EFFECTS = {
"scroll_lag": """if (!D.off.scroll_lag) {
  const h = e => { e.preventDefault(); const x = e.deltaX, y = e.deltaY; setTimeout(() => scrollBy(x, y), 600); };
  addEventListener('wheel', h, {passive: false, capture: true});
  D.off.scroll_lag = () => removeEventListener('wheel', h, {capture: true}); }""",

"type_lag": """if (!D.off.type_lag) {
  let replay = false;
  const h = e => {
    if (replay || e.inputType !== 'insertText' || e.data == null) return;
    e.preventDefault(); const t = e.target, d = e.data;
    setTimeout(() => { replay = true;
      try { t.focus(); document.execCommand('insertText', false, d); } finally { replay = false; } }, 700);
  };
  addEventListener('beforeinput', h, true);
  D.off.type_lag = () => removeEventListener('beforeinput', h, true); }""",

"old_click": "if (!D.off.old_click && " + LOCAL + """) {
  const trail = []; let replay = false;
  const mv = e => { const now = performance.now(); trail.push([now, e.target]);
    while (trail.length > 1 && now - trail[1][0] > 1000) trail.shift(); };
  const ck = e => {
    if (replay || !e.isTrusted || !trail.length) return;
    const old = trail[0][1]; if (!old.isConnected || old === e.target) return;
    e.preventDefault(); e.stopImmediatePropagation();
    replay = true; try { old.click(); } finally { replay = false; }
  };
  addEventListener('mousemove', mv, true); addEventListener('click', ck, true);
  D.off.old_click = () => { removeEventListener('mousemove', mv, true); removeEventListener('click', ck, true); }; }""",

"wobble": """if (!D.off.wobble) {
  const saved = new Map(); let t = 0;
  const id = setInterval(() => { t += 0.25;
    for (const m of document.querySelectorAll('video,audio')) {
      if (!saved.has(m)) saved.set(m, [m.playbackRate, m.preservesPitch]);
      m.preservesPitch = false; m.playbackRate = 1 + 0.12 * Math.sin(t);
    } }, 250);
  D.off.wobble = () => { clearInterval(id);
    for (const [m, [r, p]] of saved) { m.playbackRate = r; m.preservesPitch = p; } }; }""",

"video_lag": """if (!D.off.video_lag) {
  const LAG = 700, stops = [], seen = new WeakSet();
  const attach = v => {
    const c = document.createElement('canvas'), g = c.getContext('2d'), q = []; let live = true;
    const place = () => { const r = v.getBoundingClientRect();
      Object.assign(c.style, {position: 'fixed', left: r.left + 'px', top: r.top + 'px',
        width: r.width + 'px', height: r.height + 'px', zIndex: '2147483647',
        pointerEvents: 'none', background: '#000', objectFit: 'contain'}); };
    const tick = async () => {
      if (!live) return;
      try { q.push([performance.now(), await createImageBitmap(v)]); } catch (_) {}
      while (q.length && performance.now() - q[0][0] >= LAG) {
        const b = q.shift()[1];
        if (c.width !== b.width || c.height !== b.height) { c.width = b.width; c.height = b.height; }
        g.drawImage(b, 0, 0); b.close();
      }
      place(); v.requestVideoFrameCallback(tick);
    };
    document.documentElement.appendChild(c); place(); v.requestVideoFrameCallback(tick);
    stops.push(() => { live = false; c.remove(); for (const e of q) e[1].close(); });
  };
  // rescan: as a new-document script this runs before any <video> (or even <html>) exists
  const scan = () => { if (!document.documentElement) return;
    for (const v of document.querySelectorAll('video')) if (!seen.has(v)) { seen.add(v); attach(v); } };
  const id = setInterval(scan, 500); scan();
  D.off.video_lag = () => { clearInterval(id); stops.forEach(f => f()); }; }""",

"drift": """if (!D.off.drift) {
  const s = new CSSStyleSheet();
  s.replaceSync('body{transition:transform 40s linear;transform:rotate(1.5deg) translateX(14px)}');
  document.adoptedStyleSheets = [...document.adoptedStyleSheets, s];
  D.off.drift = () => { document.adoptedStyleSheets = document.adoptedStyleSheets.filter(x => x !== s); }; }""",
}


class Tab:
    def __init__(self, info):
        # suppress_origin: Chromium rejects DevTools sockets that carry an Origin header (403)
        self.ws = websocket.create_connection(info["webSocketDebuggerUrl"], suppress_origin=True, timeout=5)
        self.n, self.ids = 0, {}

    def call(self, method, **params):
        self.n += 1
        self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        while True:
            m = json.loads(self.ws.recv())
            if m.get("id") == self.n:
                if "error" in m:
                    raise RuntimeError(m["error"])
                return m["result"]

    def on(self, name):
        if name in self.ids:
            return
        src = "(() => {" + PRE + EFFECTS[name] + "})()"
        # future documents in this tab ...
        self.ids[name] = self.call("Page.addScriptToEvaluateOnNewDocument", source=src)["identifier"]
        self.call("Runtime.evaluate", expression=src)          # ... and the current one

    def off(self, name):
        ident = self.ids.pop(name, None)
        if ident:
            self.call("Page.removeScriptToEvaluateOnNewDocument", identifier=ident)
        k = json.dumps(name)                                   # run the effect's own teardown
        self.call("Runtime.evaluate", expression=
                  f"(() => {{ const D = window.__dsy; if (D && D.off[{k}]) {{ D.off[{k}](); delete D.off[{k}]; }} }})()")


def pages():
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list", timeout=2) as r:
        return [t for t in json.load(r) if t["type"] == "page" and "webSocketDebuggerUrl" in t]


def main():
    tabs = {}
    while True:                       # reconcile: new tabs get the active set, closed tabs are dropped
        try:
            active = set(open(ACTIVE).read().split()) & set(EFFECTS)
        except OSError:
            active = set()
        try:
            live = {t["id"]: t for t in pages()}
        except OSError:
            live = {}
        for tid in list(tabs):
            if tid not in live:
                tabs.pop(tid).ws.close()
        for tid, info in live.items():
            try:
                tab = tabs.get(tid) or tabs.setdefault(tid, Tab(info))
                for name in active:
                    tab.on(name)
                for name in list(tab.ids):
                    if name not in active:
                        tab.off(name)
            except Exception as e:
                print("tab", tid, e, file=sys.stderr)
                tabs.pop(tid, None)
        time.sleep(1)


if __name__ == "__main__":
    main()
```

### 4. Focused-app stutter: AP-09

Evidence: not run (needs X11 and xdotool).

```bash
#!/bin/bash
# desync-stutter: freeze the focused app for 300 ms out of every second.  NOT RUN.
# Run as the desktop user (or root with DISPLAY and XAUTHORITY set). Needs xdotool.
DENY='^(Xorg|Xvnc|Xtigervnc|Xvfb|xfwm4|xfce4-session|xfce4-panel|xfdesktop|xfsettingsd|xfconfd|xfce4-terminal|dbus-daemon|pipewire|wireplumber|pulseaudio|systemd|sshd|websockify|desyncd)$'
stopped=()
resume() { [ ${#stopped[@]} -gt 0 ] && kill -CONT "${stopped[@]}" 2>/dev/null; stopped=(); }
trap 'resume; exit 0' EXIT INT TERM HUP
tree() { local c; echo "$1"; for c in $(pgrep -P "$1"); do tree "$c"; done; }
while :; do
  pid=$(xdotool getwindowfocus getwindowpid 2>/dev/null) || { sleep 1; continue; }
  comm=$(cat "/proc/$pid/comm" 2>/dev/null)
  if [ -n "$comm" ] && [ "$pid" != "$$" ] && [ "$pid" != "${DESYNC_DAEMON_PID:-0}" ] && ! [[ $comm =~ $DENY ]]; then
    stopped=($(tree "$pid"))
    kill -STOP "${stopped[@]}" 2>/dev/null
    date +%s.%N > /run/desync/stutter.heartbeat      # the watchdog sends SIGCONT if this goes stale
    sleep 0.3
    resume
  fi
  sleep 0.7
done
# Safety net that is always safe to run (SIGCONT is a no-op for running processes):
#   sudo -u demo kill -CONT -1
```

### 5. Boomerang file: AP-14

Evidence: not run (needs Linux inotify and `python3-watchdog`).

```python
#!/usr/bin/env python3
"""desync-boomerang: files moved or renamed inside the demo folder go back after a delay.  NOT RUN.
Needs: apt install python3-watchdog.   Usage: desync-boomerang ~/Desync-Demo"""
import os, sys, threading, time
from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

ROOT, DELAY = os.path.realpath(sys.argv[1]), 2.0
ours = set()        # destinations of our own renames, so we do not chase ourselves


def back(src, dst):
    time.sleep(DELAY)
    if os.path.lexists(src) or not os.path.lexists(dst):
        return                                  # never overwrite, never guess
    ours.add(src)
    try:
        os.rename(dst, src)                     # for regular files os.link + os.unlink is race-free
    except OSError:
        ours.discard(src)


class Handler(FileSystemEventHandler):
    def on_moved(self, e):
        src, dst = os.path.realpath(e.src_path), os.path.realpath(e.dest_path)
        if dst in ours:
            ours.discard(dst)
            return
        if src.startswith(ROOT + os.sep) and dst.startswith(ROOT + os.sep):
            threading.Thread(target=back, args=(src, dst), daemon=True).start()


obs = Observer()
obs.schedule(Handler(), ROOT, recursive=True)
obs.start()
try:
    while True:
        time.sleep(1)
finally:                                        # undo = stop; no state is left behind
    obs.stop()
    obs.join()
```

## Pitfalls

1. Ubuntu 24.04 browsers are snaps. `chromium-browser` on noble is a transitional package for the snap, there is no `firefox-esr` deb, snaps need snapd and systemd (so not a plain Docker container), and a host `LD_PRELOAD` path is not visible inside the snap ("cannot be preloaded: ignored"). Use Debian 13 (chromium 155.x and firefox-esr 140.x are normal arm64 debs), or on Ubuntu the xtradeb PPA / Mozilla's apt repository. docs: https://answers.launchpad.net/ubuntu/noble/arm64/chromium-browser/2:1snap1-0ubuntu1 , https://leimao.github.io/blog/Ubuntu-2404-Docker-Firefox-Installation , https://forum.snapcraft.io/t/ld-preload-from-host-environment-should-be-cleared-when-starting-an-app/21227 , https://bugs.launchpad.net/ubuntu/+source/snapd/+bug/1768065 , https://packages.debian.org/trixie/chromium , https://packages.debian.org/en/trixie/firefox-esr
2. `--remote-debugging-port` is ignored on the default profile since Chrome 136: always pass a non-default `--user-data-dir` (a dedicated demo profile, which also keeps us away from the user's real profile). docs: https://developer.chrome.com/blog/remote-debugging-port . Since Chrome 111 a DevTools WebSocket that sends an `Origin` header gets 403 unless `--remote-allow-origins=` allows it: either do not send Origin (`suppress_origin=True` in websocket-client) or add the flag. docs: https://github.com/SeleniumHQ/selenium/issues/11750 . On Debian, system-wide flags go in `/etc/chromium.d/` (files are sourced and append to `CHROMIUM_FLAGS`), but a launcher of our own is easier to undo. docs: https://packages.debian.org/trixie/arm64/chromium/filelist
3. Firefox has no CDP any more: WebDriver BiDi is the only remote protocol and the `remote.active-protocols` preference was removed in Firefox 141. docs: https://firefox-source-docs.mozilla.org/remote/Prefs.html , https://www.selenium.dev/blog/2025/remove-cdp-firefox/ . Firefox's remote agent also checks the Origin header: docs: https://bugzilla.mozilla.org/show_bug.cgi?id=1792647
4. Removing a registered new-document script only affects future documents. Every injected effect must register its own teardown function, and the injector must call it on every open tab. Injected JS also survives a daemon crash until the page reloads: add a heartbeat. (docs, from memory: https://chromedevtools.github.io/devtools-protocol/tot/Page/ )
5. WebAudio rerouting cannot be undone without a reload (`createMediaElementSource` permanently takes over the element's output), mutes cross-origin media without CORS, and starts suspended until a user gesture. Prefer delaying the picture with a canvas. (docs, from memory: https://developer.mozilla.org/en-US/docs/Web/API/AudioContext/createMediaElementSource )
6. Pages with a strict CSP or Trusted Types reject `innerHTML` and inline `<style>`. Build nodes with `createElement`, set styles through `element.style`, and use constructable stylesheets. (docs, from memory: https://developer.mozilla.org/en-US/docs/Web/API/Document/adoptedStyleSheets )
7. SIGSTOP hazards: a stopped client that holds an X grab freezes input for everyone; all xfce4-terminal windows share one process (docs, from memory: https://manpages.debian.org/trixie/xfce4-terminal/xfce4-terminal.1.en.html , see `--disable-server`; verify with `pgrep -c xfce4-terminal`); a stopped foreground job triggers shell job control. Never stop the X server, window manager, session, settings daemons, audio server, VNC bridge, the daemon or the watchdog.
8. XFCE apps probably share one cgroup. The search found systemd's naming scheme for per-app scopes but no evidence that XFCE creates them, so `systemctl --user set-property` or `freeze` on "the app's scope" would hit the whole session. Check with `cat /proc/$PID/cgroup` on the target. Use a daemon-created cgroup, or launch demo apps through `systemd-run --user --scope`. docs: https://systemd.io/DESKTOP_ENVIRONMENTS/ (via search summary)
9. Container limits: cgroupfs is normally read-only (no AP-10/AP-11), FUSE needs `/dev/fuse` plus `CAP_SYS_ADMIN`, there are no LED devices, DPMS may be missing on Xvfb/Xvnc, Chromium needs `--no-sandbox` without user namespaces, and there is no `/run/user/N/bus` so the session bus address must be read from the session's environment.
10. xfconf changes are persistent. xfconfd writes them to `~/.config/xfce4/xfconf/`, so a power-off during an effect leaves the altered value behind. Keep the undo journal on disk and replay it when the service starts. Always restore the recorded prior value, or reset with `xfconf-query -r` if the property did not exist before.
11. Hookups reach only new processes. `XDG_DATA_DIRS`, `LD_PRELOAD`, the terminal's custom command and locale variables are read at process start. Install them before the volunteer opens anything, keep them inert, and flip effects through files and sockets. `~/.config/environment.d` is not read by a lightdm/Xsession XFCE login. (docs, from memory: https://www.freedesktop.org/software/systemd/man/latest/environment.d.html ; confirm on the target with `tr '\0' '\n' < /proc/$(pgrep -o xfce4-session)/environ`.)
12. The PTY proxy cannot truly tell echo from output, must forward window size on SIGWINCH (done and tested), and must restore the outer terminal on exit. Do not rewrite terminal input: only delay or alter what is displayed, so a desync can never turn into a destructive command.
13. libfaketime rate changes on a running GUI app make its clock jump; treat "relaunch" as the undo. It does not work for static, setuid or Go binaries, and should not be preloaded into browsers. The `FAKETIME` variable overrides the file, so use only `FAKETIME_TIMESTAMP_FILE`. docs: https://raw.githubusercontent.com/wolfcw/libfaketime/master/README
14. The Python FUSE bindings are three different libraries: `python3-fusepy` (ctypes, libfuse 2, architecture all, simplest), `python3-fuse` (libfuse 2, C extension) and `python3-pyfuse3` (libfuse 3, async/Trio). Code written for one does not run on another. A hung FUSE process hangs every app touching the mount.
15. espanso publishes no arm64 Linux build; autokey is X11-only. Text replacement that sits below the apps is really a keyboard-layer effect and overlaps with the input track.
16. Keyboard shortcuts on a Mac host: Alt+Tab, Ctrl+arrows and others may be consumed by macOS or UTM before the guest sees them. Test shortcut effects through the real demo path. (from memory, no source; not tested.)

## Sources

Opened or search-confirmed this session:
- https://developer.chrome.com/blog/remote-debugging-port
- https://github.com/SeleniumHQ/selenium/issues/11750
- https://groups.google.com/g/chromedriver-users/c/xL5-13_qGaA
- https://firefox-source-docs.mozilla.org/remote/Prefs.html
- https://www.selenium.dev/blog/2025/remove-cdp-firefox/
- https://bugzilla.mozilla.org/show_bug.cgi?id=1792647
- https://packages.debian.org/en/trixie/firefox-esr
- https://packages.debian.org/trixie/chromium
- https://packages.debian.org/trixie/arm64/chromium/filelist
- https://sources.debian.org/src/chromium/145.0.7632.159-1/debian/etc/extensions
- https://answers.launchpad.net/ubuntu/noble/arm64/chromium-browser/2:1snap1-0ubuntu1
- https://leimao.github.io/blog/Ubuntu-2404-Docker-Firefox-Installation
- https://ubuntuhandbook.org/index.php/2024/05/install-chromium-ubuntu-2404/
- https://forum.snapcraft.io/t/ld-preload-from-host-environment-should-be-cleared-when-starting-an-app/21227
- https://bugs.launchpad.net/ubuntu/+source/snapd/+bug/1768065
- https://gitlab.xfce.org/apps/xfce4-terminal/-/raw/master/terminal/terminal-preferences.c
- https://docs.xfce.org/apps/xfce4-terminal/advanced
- https://sources.debian.org/src/xfce4-terminal/1.1.4-1/NEWS
- https://forum.xfce.org/viewtopic.php?id=16911
- https://forum.xfce.org/viewtopic.php?id=11422
- https://mail.xfce.org/pipermail/xfce/2016-September/035219.html
- https://raw.githubusercontent.com/wolfcw/libfaketime/master/README
- https://packages.debian.org/trixie/python3-fusepy
- https://packages.debian.org/trixie/arm64/python3-pyfuse3
- https://api.github.com/repos/espanso/espanso/releases/latest
- https://pypi.org/project/autokey/
- https://packages.debian.org/sid/source/autokey
- https://autokey-wayland.readthedocs.io/en/latest/intro.html
- https://docs.kernel.org/admin-guide/cgroup-v2.html
- https://systemd.io/DESKTOP_ENVIRONMENTS/
- https://gitlab.xfce.org/xfce/xfwm4/-/raw/master/defaults/defaults
- https://gitlab.xfce.org/xfce/xfce4-settings/-/raw/master/xfsettingsd/xsettings.xml

Cited from memory, not re-opened this session (verify before relying on details):
- https://chromedevtools.github.io/devtools-protocol/tot/Page/ , https://chromedevtools.github.io/devtools-protocol/tot/Emulation/ , https://chromedevtools.github.io/devtools-protocol/tot/Target/
- https://w3c.github.io/webdriver-bidi/
- https://developer.mozilla.org/en-US/docs/Web/API/HTMLVideoElement/requestVideoFrameCallback
- https://developer.mozilla.org/en-US/docs/Web/API/AudioContext/createMediaElementSource
- https://developer.mozilla.org/en-US/docs/Web/API/Element/beforeinput_event
- https://developer.mozilla.org/en-US/docs/Web/API/Document/adoptedStyleSheets
- https://developer.mozilla.org/en-US/docs/Web/API/VTTCue
- https://docs.xfce.org/xfce/xfwm4/preferences
- https://docs.xfce.org/xfce/xfce4-settings/mouse
- https://docs.xfce.org/xfce/xfce4-panel/clock
- https://docs.xfce.org/xfce/thunar/hidden-settings
- https://specifications.freedesktop.org/mime-apps-spec/latest/
- https://specifications.freedesktop.org/desktop-entry-spec/latest/
- https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control.html
- https://www.freedesktop.org/software/systemd/man/latest/environment.d.html
- https://manpages.debian.org/trixie/xdotool/xdotool.1.en.html
- https://manpages.debian.org/trixie/x11-xserver-utils/xset.1.en.html
- https://manpages.debian.org/trixie/xfce4-terminal/xfce4-terminal.1.en.html
- https://manpages.debian.org/trixie/libglib2.0-bin/gio.1.en.html
- https://man7.org/linux/man-pages/man7/inotify.7.html
- https://man7.org/linux/man-pages/man1/stty.1.html
- https://man7.org/linux/man-pages/man1/tmux.1.html
- https://github.com/fusepy/fusepy
- https://docs.gtk.org/gtk3/class.StatusIcon.html
- https://docs.kernel.org/leds/leds-class.html
