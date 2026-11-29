# GNOME: the stage desktop with GNOME Shell instead of XFCE

An experiment (issue #103). The desktop is chosen with `OOS_DE`: `xfce`, the default, or `gnome`. GNOME here always means GNOME Shell 48 on X11 ("GNOME on Xorg"), never Wayland: the agent is an X11 client.

## Status

As of 29 November 2026, Docker on Linux x86-64. "Run" means it was started and checked, not only read. The sections below have the details.

| Part | Status | How we know |
|---|---|---|
| XFCE, the default | **Unchanged, works** | The default image built from this branch starts XFCE (xfwm4, no `gnome-shell` installed). `vm/user-data` is byte-identical to main. On that image: every `tests/test_*.py` passes, and `e2e_reset.py --mess`, `tools/demo reset`, `--verify` passed twice (10/10, 20/20). |
| Unit tests (`tests/test_*.py`) | **Pass on both images** | 12 files, 419 checks, on the default image and on `oos-gnome:dev` with this tree mounted. `test_vm_sound.py` skips (it is for the Docker VM). |
| Browser desktop on GNOME (`docker/`) | **Works** | Built and run with `docker run`: the shell, Text Editor with the notes, GNOME Terminal, no dialog, noVNC reaches the agent. [Browser desktop](#browser-desktop) |
| Effects on GNOME | **Work in the browser desktop** | The e2e tests, run there. [Effects on GNOME](#effects-on-gnome) |
| `tools/demo reset` and `check` on GNOME | **Work in the browser desktop** | `tools/demo` itself, with `--target browser --control --desktop` naming a throwaway server and GNOME desktop: `e2e_reset.py --mess`, reset, `--verify` passed (10/10, 20/20), three more times with only the two halves. Also with the overview open, and with `--video`. [Below](#toolsdemo-on-gnome) |
| `OOS_DE=gnome tools/mvp up`, `tools/mvp test` | **Untested** | Only their pieces were run (the live stack on this machine uses the same compose project). |
| VM guest on GNOME, both backends | **Untested: never built or booted** | Written and checked without booting. [VM guest](#vm-guest) has the first-boot checklist. |
| Does not work, or is missing | | The real pointer keeps its colours under the colour swap (as on XFCE). The top bar's power menu has nothing behind Log Out and Power Off in the containers (no gnome-session). No calendar events, input-method switcher or screen recording from the shell. The hot corner and the Super key open the overview, which covers the desktop until Esc or a click (`tools/demo reset` closes it, `check` warns). |

### tools/demo on GNOME

`tools/demo` itself is unchanged; its desktop half, `tools/demo.d/desktop.py`, branches when `gnome-shell` (not xfwm4) owns the session. What it does differently, and the GNOME facts it relies on:

- **The overview** is closed first (the shell's `OverviewActive` property set to false over D-Bus) and again before the apps open. While it shows, a closed window can stay in the window list a moment, and `wmctrl -l` fails on it, so on GNOME the list is asked for again. `check` warns when the overview is showing.
- **The apps:** `gnome-text-editor ~/notes.txt`, then, a second later, `gnome-terminal --geometry 72x14+600+360`, the start-up's order and arguments, so the shell puts them where it put them then. `gnome-terminal` is only a launcher: the windows belong to one `gnome-terminal-server` process: that is what the reset kills, and the parent of the shell in the terminal. Text Editor too is one process for all its windows.
- **Text Editor's memory:** it keeps the last session (`~/.local/share/org.gnome.TextEditor/session.gvariant`) and drafts of unsaved text (`drafts/`), and would bring them back if `restore-session` were on (the dconf default says off). The reset deletes both. "Unsaved" is told from a draft file, as the title does not say it.
- **Positions:** windows draw their own title bars (`_GTK_FRAME_EXTENTS`, an invisible shadow border, no `_NET_FRAME_EXTENTS`). `xdotool getwindowgeometry` gives the X window's true position, which the tests compare; `wmctrl -lG` is wrong for these windows. `--video` takes the shadow border into account when it tiles the three windows.

## VM guest

**Nothing in this section has been run.** It was written without booting a guest or building an image. The merge step and the default path were checked (below); the GNOME guest itself needs a first boot on each backend, with the checklist at the end. What the browser desktop needed to start GNOME without systemd (below, [How GNOME is started](#how-gnome-is-started)) has been carried over to the Docker backend; the QEMU guest has systemd and logind and needs none of it.

### Make a GNOME guest

```sh
OOS_DE=gnome vm/up --fresh    # throws the current guest away and makes a GNOME one
vm/agent                      # as usual
```

- QEMU (Linux): about 15 minutes and internet, as for any `--fresh` (GNOME is a bigger download than XFCE). Not just before a demo.
- Docker (macOS): builds a second image, `oos-vm-docker:gnome`, for several minutes the first time. The XFCE image `oos-vm-docker:dev` stays as it is, so going back is quick.
- **A guest keeps the desktop it was made with.** A later plain `vm/up` starts the GNOME guest as GNOME. `OOS_DE` set to the other desktop without `--fresh` prints a note and is ignored.
- **Back to XFCE:** `vm/up --fresh` (no `OOS_DE`, or `OOS_DE=xfce`). `--fresh` always goes by `OOS_DE` alone, so a plain `vm/up --fresh` on a GNOME guest makes an XFCE one.

### How it is chosen

`vm/user-data` is not changed at all, so guests made from main see no "user-data has changed" warning and the default Docker image is not rebuilt.

GNOME's differences are in [`vm/user-data.gnome`](../vm/user-data.gnome). [`vm/merge-user-data`](../vm/merge-user-data) (sh and awk, nothing else) adds its lists to the ends of the same lists in `vm/user-data` and takes its `drop_packages` out of `packages`. The result is one ordinary `#cloud-config`. Both backends use it, only when the desktop is not `xfce`:

| | Default (`xfce`) | `gnome` |
|---|---|---|
| QEMU seed | `vm/user-data` with the SSH key, as before | the merged file with the SSH key |
| QEMU checksum (`vm/images/user-data.sha256`) | of that seed, as before | of the merged seed, so a change to either file warns |
| QEMU: which desktop | no `vm/images/de`, or `xfce` in it | `vm/images/de` holds `gnome` |
| Docker build context | the same files as before, so the same hash | merged `user-data`; the Dockerfile without XFCE in its first layer and with `Dockerfile.gnome` added; `oos-gnome-session` |
| Docker image | `oos-vm-docker:dev` | `oos-vm-docker:gnome` |
| Docker: which desktop | no `oos.de` label on the VM, or `xfce` | the VM's label `oos.de=gnome` |

To see the GNOME guest's definition: `vm/merge-user-data vm/user-data vm/user-data.gnome`.

### What differs in the GNOME guest

Everything not listed is the same guest: `demo` and `ops`, PipeWire, Firefox ESR and its policy, the 1280x720 display script, uinput, the agent service, the panic keys.

- **Packages out:** `xfce4`, `xfce4-terminal`, `mousepad`.
- **Packages in**, installed without recommended packages: `gnome-session`, `gnome-session-xsession`, `gnome-shell`, `gnome-terminal`, `gnome-text-editor`, `dconf-cli`, `dbus-user-session`, `fonts-cantarell`, `libgl1-mesa-dri`, `libglx-mesa0`. Leaving the recommendations out keeps GDM, GNOME Tour, Initial Setup, GNOME Software and the keyring off the guest, so none of them can ask the volunteer anything. (`gnome-shell` depends on `gnome-control-center`, so Settings is there.)
- **Login (QEMU):** LightDM stays, with `autologin-session=gnome-xorg` in `/etc/lightdm/lightdm.conf.d/60-oos-gnome.conf`, which sorts after the default `50-oos.conf`. The session file is `/usr/share/xsessions/gnome-xorg.desktop`, from `gnome-session-xsession` (checked against Debian's file list for trixie). LightDM rather than GDM because it keeps the X cookie in `/home/demo/.Xauthority`, where the agent and its service look. GDM would put it under `/run/user`.
- **Session (Docker):** no systemd, so no gnome-session. [`vm/docker/oos-gnome-session`](../vm/docker/oos-gnome-session) runs `gnome-shell --x11` as `demo` on the session bus `oos-vm-init` already makes (at `/run/user/<uid>/bus`), then the apps. The image build swaps it in for `startxfce4` in `oos-vm-init`, and puts `oos-gnome-session --system` before the session loop: as root, once per container start, it removes `/run/systemd/seats` and starts a system bus, the two things the browser desktop found the shell stops without (`oos-vm-init` starts no system bus of its own). This is the same way the browser desktop starts GNOME (`docker/oos-desktop`): keep the two in step.
- **Apps at login:** `/usr/local/bin/oos-apps-gnome` waits for the shell to open the overview it shows at login, closes it (asking before it has opened does nothing, as the browser desktop found; if it has not opened 5 s after the shell first answers, it carries on), then opens `~/notes.txt` in Text Editor and, 2 s later, a GNOME Terminal (72x14 at +600+360). The same steps as `docker/oos-desktop`. QEMU: `/etc/xdg/autostart/oos-apps-gnome.desktop`, `OnlyShowIn=GNOME`. The XFCE entry is still installed and never runs (`OnlyShowIn=XFCE`).
- **Settings:** system dconf defaults, `/etc/dconf/profile/user` and `/etc/dconf/db/local.d/00-oos`, compiled by `dconf update`. Not locked. The browser desktop has the same keys in `docker/gnome-dconf`: change both together.

| dconf path | Keys |
|---|---|
| `org/gnome/shell` | `welcome-dialog-last-shown-version='999'`, `enabled-extensions=['oos-effects@outofsync']`, `favorite-apps` (Firefox, Terminal, Text Editor) |
| `org/gnome/desktop/session` | `idle-delay=0` |
| `org/gnome/desktop/screensaver` | `lock-enabled=false`, `idle-activation-enabled=false` |
| `org/gnome/desktop/lockdown` | `disable-lock-screen=true` |
| `org/gnome/settings-daemon/plugins/power` | `idle-dim=false`, `sleep-inactive-ac-type='nothing'`, `sleep-inactive-battery-type='nothing'`, both timeouts `0` |
| `org/gnome/desktop/interface` | `enable-animations=false` |
| `org/gnome/mutter` | `check-alive-timeout=0` (no "not responding" dialog) |
| `org/gnome/TextEditor` | `restore-session=false` |
| `org/gnome/software` | updates and their notices off (only matters if GNOME Software is ever installed) |
| `org/gnome/desktop/privacy` | `report-technical-problems=false` |

Also: `~demo/.config/gnome-initial-setup-done`, and on QEMU the sleep, suspend and hibernate targets are masked.

- **The agent's shell extension**, as in the browser image: `/usr/share/gnome-shell/extensions/oos-effects@outofsync` is a link to `/opt/oos/agent/oos_agent/gnome-shell-extension/oos-effects@outofsync` (made by `runcmd`, so on both backends), switched on by the dconf key above. The link dangles until `vm/agent` first copies the agent there, and the shell reads its extensions only when it starts. So `vm/agent`, on a GNOME guest whose running shell has not got the extension (it asks with `GetExtensionInfo` on the session bus), restarts the desktop once before it starts the agent: Docker stops the shell and `oos-vm-init` starts a new session; QEMU restarts LightDM, which logs `demo` in again. If the shell still has not got it, `vm/agent` warns and carries on: the colour swap is then not offered. Changed extension code reaches the shell at the VM's next restart.

### What was checked without booting

- Default seed: `sed "s|@SSH_KEY@|…|" vm/user-data` gives the same sha256 from main's file and from this branch, and `vm/up` runs exactly that command when the desktop is `xfce`.
- Default Docker context: every file `vm/docker/up` copies into it is identical to main (`git diff main` is empty for them), so its hash and the image are unchanged.
- The merged GNOME file starts with `#cloud-config`, parses as YAML, passes `cloud-init schema`, and equals `vm/user-data` plus the overlay's items and minus the three packages when both are compared as YAML. mawk and BusyBox awk give the same bytes. macOS's awk was not tried.
- `bash -n` on `vm/up`, `vm/docker/up`, `vm/agent`; `sh -n` on the new scripts, on `oos-apps-gnome` as the merged file writes it, and on `oos-vm-init` after `Dockerfile.gnome`'s two edits (run on a copy: the `grep` that guards the insertion finds its line exactly once).
- Re-run on 29 November after the changes above: the default seed's sha256 is `2994e78c…8d3103` from main's `vm/user-data` and from this branch's (same test key), and `git diff main` is empty for `vm/user-data` and every file in the default Docker context; the merged file parses as YAML, equals `vm/user-data` plus the overlay, passes `cloud-init schema`, and BusyBox awk gives the same bytes.
- The two D-Bus calls the guest scripts make were run in the browser desktop's GNOME: `OverviewActive` Get and Set, and `org.gnome.Shell.Extensions.GetExtensionInfo` (an `uuid` key for an installed extension, `{}` for an unknown one).
- Package and session names against packages.debian.org for trixie: `gnome-shell` 48.7, `gnome-session` 48.0, `gnome-text-editor` 48.3; GDM is only a recommendation of `gnome-shell`; `gnome-session-xsession` is only a recommendation of `gnome-session`.

### Untested: check these on the first boot

Most likely to need fixing first.

1. **QEMU: does LightDM autologin reach GNOME on Xorg?** After the reboot you should see GNOME's top bar, not a login screen. If it is LightDM's greeter: `vm/up --ssh`, then `ls /usr/share/xsessions` (expect `gnome-xorg.desktop`), `sudo journalctl -b -u lightdm`, and `tail /var/log/cloud-init-output.log` for a failed `apt-get install` (that step is a `runcmd`, and a failure there is only logged). gnome-session 48 under LightDM relies on the systemd user session: `journalctl --user -b` as `demo` shows why it gave up, if it did.
2. **Docker: does `gnome-shell --x11` start on the dummy Xorg?** It needs GLX from that Xorg (Mesa llvmpipe; the VNC module is loaded in the same server) and runs with no systemd, logind or gnome-settings-daemon. `docker exec oos-vm-docker tail -50 /var/log/oos-session.log` and `/var/log/Xorg.0.log`. If the browser desktop's GNOME needed anything extra to start (an environment variable, a package, a settings daemon), `oos-gnome-session` needs the same.
3. **The overview at login.** `oos-apps-gnome` waits to see it open, then sets the shell's `OverviewActive` property to false over D-Bus. If the desktop still starts in the overview, or the apps open behind it, the shell opened it later than 5 s after first answering (raise `answered` in the script).
4. **The agent.** `vm/agent`, then `vm/agent logs`: it should grab the keyboard and tablet and say `connected`. The first time, `vm/agent` should say it restarts the desktop for the extension, then "the shell has the agent's extension"; the log should not say the colour swap is not offered. Docker: `/var/log/oos-dbus-system.log` is empty if the system bus started. Its service waits for `/home/demo/.Xauthority`, which LightDM writes. Effects that talk to XFCE (xfconf, xfwm4, the panel) need the agent's GNOME side.
5. **Rendering speed.** GNOME Shell draws in software on both backends (QEMU's `virtio-vga` has no 3D here). 4 vCPUs and 4 GB should do at 1280x720, with animations off. Watch typing latency in Text Editor, which is GTK 4.
6. **Blanking.** Leave it idle for 15 minutes: no blank, dim, lock or suspend. `oos-display`, the dconf keys and `xset` in `oos-apps-gnome` all say never.
7. **Dialogs.** No welcome dialog, tour, keyring prompt or update notice at login, or when Firefox, Terminal and Text Editor first open. A keyring prompt would mean `gnome-keyring` arrived as a dependency: `dpkg -l gnome-keyring`.
8. **Terminal placement and title.** GNOME Terminal should open 72x14 near +600+360. Its title is `demo@oos: ~`, without the word "Terminal" XFCE's has. `vm/up --check` now accepts either when it waits for the desktop to settle. The rest of that check has not been run against GNOME.
9. **Sound.** PipeWire is unchanged, but `gnome-shell` brings its own PipeWire pieces (`gstreamer1.0-pipewire`). Play something in Firefox, then fire an audio troll.
10. **Docker without gnome-settings-daemon.** Nothing provides XSettings there, so GTK 3 apps (Firefox, the agent's overlays) may use a different theme, font size or cursor than in the QEMU guest. Cosmetic.

Left as GNOME has it: the hot corner (top left opens the overview, which pointer trolls can hit), and the title bar with only a close button.

## Browser desktop

The container desktop of `tools/mvp up` (`docker/Dockerfile`, `docker/oos-desktop`). Unlike the VM section above, **this was built and run** (29 November 2026, Docker on Linux x86-64), as image `oos-gnome:dev` with plain `docker run` and no control server. It has not been run through `tools/mvp up` or `tools/mvp test`: see "Not checked" below.

### Run it

```sh
OOS_DE=gnome tools/mvp up     # builds the GNOME image and starts it
tools/mvp up                  # back to XFCE
```

- `OOS_DE` is read from the shell each time and **not remembered**: a later plain `tools/mvp up` rebuilds and runs XFCE. Both builds are cached after the first, so switching takes seconds.
- Both desktops use the tag `oos-mvp:dev`; the last `up` decides which one it is.
- `tools/mvp` itself is unchanged. `compose.yaml` passes `OOS_DE` as a build argument, the image keeps it as an environment variable, and `docker/oos-desktop` and the agent read it there.
- Any other value of `OOS_DE` fails the build with a message.

### How GNOME is started

There is no systemd in the container, so no gnome-session (48 needs systemd's user session). `docker/oos-desktop` does this instead, after Xtigervnc is up:

1. Removes `/run/systemd/seats`. Installing systemd (a dependency of `gnome-shell`) leaves that folder in the image, and the shell takes it to mean logind is running, then stops at startup when logind does not answer.
2. Starts a **system bus** as root (`dbus-daemon --system --fork`). Without one the shell stops at startup (`endSessionDialog.js`: "Could not connect"). The bus starts colord, accounts-daemon and polkitd by itself when the shell asks for them.
3. Starts a **session bus** as `demo` at the standard address, `$XDG_RUNTIME_DIR/bus` (`/tmp/runtime-demo/bus`), and exports `DBUS_SESSION_BUS_ADDRESS`, `XDG_CURRENT_DESKTOP=GNOME`, `XDG_SESSION_TYPE=x11` and `GDK_BACKEND=x11` to everything started afterwards, the agent included.
4. Runs `gnome-shell --x11` as `demo`. It is window manager, compositor and top bar in one process. It draws with Mesa's llvmpipe through Xtigervnc's GLX. Log: `/tmp/gnome.log`.
5. Waits for the shell's overview to open, closes it (`OverviewActive` set to false over D-Bus), then opens `~/notes.txt` in Text Editor and a GNOME Terminal (`--geometry 72x14+600+360`). The overview shows for a moment at startup. Setting the property before the overview has opened does nothing, which is why the script waits to see it open first.

No gnome-settings-daemon piece is started. Nothing has needed one so far.

### Packages and why

One extra layer, installed only with `OOS_DE=gnome`, without recommended packages:

| Package | Why |
|---|---|
| `gnome-shell` | The desktop. Brings mutter, gjs, gnome-settings-daemon, gnome-control-center (Settings), the gsettings schemas, polkit, accountsservice, colord and systemd (installed, never run) |
| `gnome-terminal` | The terminal |
| `gnome-text-editor` | The editor for `~/notes.txt` |
| `libgl1-mesa-dri`, `libglx-mesa0` | llvmpipe, the software renderer the shell draws with |
| `dconf-cli` | `dconf update`, to compile the defaults below |
| `fonts-cantarell` | GNOME's interface font |

Left out with the recommendations: GDM, GNOME Tour, Initial Setup, the keyring, gnome-session, ibus, GNOME Software. So none of them can ask the volunteer anything. XFCE stays installed and is not started.

Size: 515 MB against 388 MB for the XFCE image as Docker stores them (`docker image inspect`), 2.05 GB against 1.6 GB unpacked (`docker images`).

The layer also:

- installs [`docker/gnome-dconf`](../docker/gnome-dconf) as `/etc/dconf/db/local.d/00-oos` with the profile `/etc/dconf/profile/user`. The same keys as the VM's table above (without the Software and privacy ones), plus `enabled-extensions=['oos-effects@outofsync']`;
- links `/usr/share/gnome-shell/extensions/oos-effects@outofsync` to the agent's extension in `/opt/oos/agent/oos_agent/gnome-shell-extension/`, so the shell loads it at startup.

### Checked by running it

- The image builds. The default build (no `OOS_DE`) also builds and still starts XFCE: xfwm4, the panel, Mousepad with the notes, xfce4-terminal, no `gnome-shell` installed.
- Screenshot (`import -window root`): black top bar with the clock in the middle, the notes in Text Editor, a GNOME Terminal over its bottom right corner, no dialog and no overview. About 4 seconds from container start to both windows.
- `gnome-shell --x11` runs as `demo`. No `xfwm4` or any other XFCE process.
- noVNC: `http://127.0.0.1:<port>/oos.html` answers 200, and the token websocket reaches the agent's proxy and gets the VNC greeting (`RFB 003.008`).
- The agent starts, opens its proxy on 5902 and keeps retrying the control server. With the extension linked it no longer logs "the colour swap is not offered".
- The extension is `ACTIVE` at startup and answers `org.outofsync.Effects.State` on the session bus.
- `xdotool type` into the terminal works, and `wmctrl -l` lists both windows.
- `gsettings` as `demo` shows the defaults applied (`idle-delay 0`, animations off, `check-alive-timeout 0`).
- Idle: under 2% of one CPU for the whole container, about 400 MB of memory. The shell is 270 MB of that. XFCE was not measured for comparison.

### What the shell logs and does not have

All harmless here, all in `/tmp/gnome.log`:

- `Xlib: extension "DPMS" missing`: Xtigervnc has no DPMS, so the screen cannot blank anyway.
- The calendar server, ibus, GeoClue, GDM registration, the screencast service and two polkit actions are missing. So: no events under the clock, no input-method switcher, no screen recording from the shell.
- No NetworkManager, UPower, Bluetooth or sound server, so the top bar's right-hand menu has only the power button. Sound is not set up in this container on XFCE either.
- The power button's "Log Out" and "Power Off" have nothing behind them (no gnome-session). Not tried.

### For effects

| | GNOME | XFCE |
|---|---|---|
| Window manager process | `gnome-shell` (as `demo`) | `xfwm4` |
| Compositor | the shell itself, always on. It cannot be replaced or switched off, and picom cannot run beside it | picom / xfwm4 |
| Terminal window | class `org.gnome.Terminal` / `Gnome-terminal`, title `demo@<host>: ~` | title starts `Terminal - ` |
| Terminal process | `gnome-terminal-server` (one for all terminal windows); `gnome-terminal` is only a launcher and exits | `xfce4-terminal` |
| Editor window | class `gnome-text-editor` / `gnome-text-editor`, title `notes.txt (~/) - Text Editor`, GTK 4 | `~/notes.txt - Mousepad` |
| Editor process | `gnome-text-editor` | `mousepad` |
| Title bars | drawn by the apps themselves (client-side, `_GTK_FRAME_EXTENTS` set, no `_NET_FRAME_EXTENTS`). The X window is bigger than what you see: it includes an invisible shadow border (26 px left and right, 23 top, 29 bottom on the terminal; 61, 61, 55, 67 on the editor). Old X apps get their frame from `mutter-x11-frames` | drawn by xfwm4 |
| Clock | the middle of the top bar, inside the shell: not an X window, no xfconf. The extension hides it | panel plugin |
| Panel | the top bar, about 32 px high, inside the shell: no panel window to find with xdotool | `xfce4-panel` windows |
| Session bus | `unix:path=/tmp/runtime-demo/bus`, in the agent's environment | started by `dbus-launch`; not in the agent's environment |

- A frozen app (SIGSTOP) gets no "not responding" dialog: `check-alive-timeout=0`.
- Animations are off, to keep software rendering light. Remove `enable-animations=false` from `docker/gnome-dconf` to see them.
- The hot corner (top left) and the Super key open the overview, which covers the desktop until a click or Esc.
- `wmctrl -lG` gives wrong positions for these windows (it adds the offset twice). `xdotool getwindowgeometry` is right: editor at 229,61 822x642, terminal at 574,337 716x353, shadow borders included.

### Not checked

- `OOS_DE=gnome tools/mvp up` end to end. The live stack on this machine uses the same compose project, so only the pieces were run: the build with `--build-arg OOS_DE=gnome` and the container with `docker run`. That compose hands `OOS_DE` from the shell to the build was not run.
- `tools/mvp test`, any effect, and the agent connected to a control server.
- A person using it through noVNC: how fast typing and window dragging feel with software rendering.
- More than a few minutes of idling (blanking, dimming and locking are off by settings, not by a long wait).
- Firefox under GNOME, and Docker Desktop on macOS.

## Effects on GNOME

The agent, `tools/demo reset` and the tests ask one question, `oos_agent.session.desktop_env()`: `"gnome"` when the desktop user runs `gnome-shell`, else `"xfce"`. Every GNOME difference is a branch on that answer; the XFCE code is the code main has. Before a window manager is up (the agent can start first), it goes by `OOS_DE`, which the image sets.

### What is different

| Effect or tool | XFCE | GNOME |
|---|---|---|
| Colour swap (`effects/color.py`) | xfwm4's compositor off, picom with a shader | A shader inside the shell (a `Shell.GLSLEffect` on `Main.uiGroup`, so every window and the top bar), put on by the agent's shell extension. Mutter stays the compositor. Run: `e2e_color.py` 22/22, `e2e_color_freeze.py` 21/21, `test_color_paint.py` 9/9, and a screenshot (blue wallpaper shows green with one turn). |
| Frozen screen over a colour swap (`effects/display.py`) | The copy is marked so picom leaves it alone | The copy's channels are turned back before it is shown, because the shell recolours every window |
| Clock swarm (`effects/clocks.py`) | The panel clock is blanked through xfconf, with a restore note on disk | The top bar's clock (`dateMenu`) is hidden by the shell extension; the bar's two ends do not move. Nothing on disk; a restarted agent shows it again at once. Clocks keep off the bar through the work area. Run: `e2e_clocks.py` 59/59 twice, `test_clocks.py` 47/47 (with a stand-in for the extension), and a screenshot. |
| rm -rf / (`effects/terminal.py`) | `xfce4-terminal --disable-server` | A `gnome-terminal-server` of its own (`--app-id org.outofsync.Scare`), so the scare's window is one process the agent owns, as on XFCE. Centred after it maps (mutter ignores `--geometry`), allowing for the invisible shadow border. Run: `e2e_terminal.py` 47/47, `e2e_solo.py` 17/17, `e2e_nuke_round.py` 20/20, `e2e_agent_restart.py` 14/14, and a screenshot (centred, GNOME header bar). |
| Stuttering app (`effects/system.py`) | Never stops xfwm4, the panel, ... | Also never stops `gnome-shell`, `mutter-x11-frames` and the like. Run: `e2e.py`'s stutter checks. |
| Fake restart (`effects/screens.py`) | "Started lightdm.service" | "Started gdm.service" |
| `tools/demo reset` and `check` | Mousepad, xfce4-terminal | Text Editor, GNOME Terminal; closes the shell's overview; removes Text Editor's saved session and drafts |

Everything else (key and mouse effects, drifting windows, cursor effects, the overlay and its override-redirect layers, the resync beat card) is plain X11 and runs unchanged. Drifting windows lists windows with `wmctrl -l` but reads and sets positions with `xdotool`, which is right under mutter. Run on GNOME, each in a freshly started desktop: `e2e.py` 44/44 and its dead-man check (server container paused), `e2e_drift.py` 7/7, `e2e_overlay.py` 21/21, `e2e_input.py` 22/22, `e2e_input_safety.py` 18/18, `e2e_round.py` 32/32, `e2e_beat.py` 48/48, `e2e_unlock.py` 18/18, `e2e_slow_page.py` 5/5, `e2e_browser.py` 10/10. The same changed test files and `e2e_drift.py` pass on XFCE (`oos-mvp:dev`, this tree mounted), except `e2e_browser.py`'s tab count, which fails now and then on XFCE with main's copy of the test too.

### The shell extension

`agent/oos_agent/gnome-shell-extension/oos-effects@outofsync` ships with the agent. GNOME Shell only finds extensions when it starts, so the image must have it at `/usr/share/gnome-shell/extensions/oos-effects@outofsync` (a copy or a link) before the session starts. The agent switches it on (`gnome-extensions enable`) the first time it needs it.

The agent calls it on the shell's own bus connection (`agent/oos_agent/gnome.py`):

```sh
gdbus call --session --dest org.gnome.Shell --object-path /org/outofsync/Effects \
  --method org.outofsync.Effects.ColorSwap 1 6000     # turns (0 is off), lease in ms
gdbus call ... --method org.outofsync.Effects.HideClock true 6000
gdbus call ... --method org.outofsync.Effects.State   # JSON: color_turns, clock_hidden
```

- **Every change is a lease.** The shell undoes it by itself when the lease (6 s) runs out, and the agent renews it every 2 s while the effect runs. An agent that is killed leaves the colours swapped or the clock hidden for at most 6 s; the restarted agent takes both off at once.
- Nothing is written to disk, so there are no restore notes on GNOME. Restarting the shell or disabling the extension also puts everything back.
- Without the extension installed, the colour swap is **not offered** (it is left out of the manifest), and the clock swarm runs with the real clock still showing.
- While the colours are swapped, full-screen windows are kept composited, or a full-screen video would show its true colours.

### Known differences

- **The real pointer keeps its colours** under the colour swap (the X server draws it, not the shell). The same is true of picom on XFCE.
- **A freeze taken over the colour swap that outlives the swap** shows true colours once the swap ends (its copy was turned back for the shader). On XFCE it stays swapped until the freeze ends. Not tested either way.
- **Text Editor does not put "unsaved" in its window title**, only in its header bar. `tools/demo check` and the tests tell from the draft file it keeps in `~/.local/share/org.gnome.TextEditor/drafts`, which appears about 3 s after a change.
- **Windows have invisible borders** for their shadows (`_GTK_FRAME_EXTENTS`), so a drifting window turns back about 25 px before its visible edge reaches the screen edge.
- **The scare's terminal** has the same title as the volunteer's own (`demo@host: ~`). The tests tell them apart by process.
- **The desktop is not black.** The pointer checks in `tests/e2e.py`, `e2e_overlay.py` and `e2e_terminal.py` ("the real pointer is back") count pixels changed from the wallpaper on GNOME instead of lit ones, or they would pass with no pointer at all.

### What was run

In the browser desktop's GNOME image (`oos-gnome:dev`), with a control server beside it, each as `tools/mvp test` runs it: every `tests/test_*.py`, `tests/e2e.py` and every `tests/e2e_*.py`; and `e2e_reset.py --mess`, the two halves of `tools/demo reset` (`game.py` and `desktop.py`, piped in as `tools/demo` does), then `e2e_reset.py --verify`, twice.

Not run: `tools/mvp test` itself (the live stack on this machine uses the same compose project), the dead-man check, and anything in a VM guest. (`tools/demo` itself and `--video` have since been run against a throwaway server and desktop: see [Status](#status).) In a guest the agent runs as root: it reaches the shell as the desktop user, which is written but untested, and the guest needs the extension installed as above.
