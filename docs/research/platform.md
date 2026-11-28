# Platform track: hypervisor, guest OS, session, container desktop, kill switch, demo logistics

Evidence labels used throughout:
- `ran` = executed by me on this Mac on 2026-11-28 (Docker Desktop 29.1.3, LinuxKit kernel 6.12.54, arm64). Raw output is in "Hands-on results".
- `docs: <url>` = read in documentation or a cited article during this session.
- `recall` = my prior knowledge, NOT verified in this session. Treat as a hypothesis and check it with the 2-minute test noted next to it.
- `est.` = estimate, not measured.

No VM was booted in this research (no hypervisor is installed and installing one was out of bounds). Every statement about UTM, QEMU, VMware, Parallels or VirtualBox behaviour is `docs` or `recall`, never `ran`.

## Verdict

1. **Baseline confirmed, with five amendments.** arm64 Debian 13 + Xorg + XFCE + PipeWire + systemd under UTM is the right target.
2. **Pick Debian 13, not Ubuntu 24.04.** On arm64 Debian has real `chromium` and `firefox-esr` debs, `keyd`, picom 12.5 and PipeWire 1.4; Ubuntu 24.04 has snap-transitional browsers, no `keyd`, picom 10.2 and PipeWire 1.0.5 (`ran`).
3. **Pick the UTM QEMU backend, not Apple Virtualization.** Port forwarding, guest-agent exec, input automation and running-state snapshots are QEMU-backend only (`docs`).
4. **Use a non-GL display card first** (`virtio-gpu-pci`, llvmpipe in the guest). UTM calls GL acceleration experimental and says it may crash or freeze the VM (`docs`).
5. **The daemon must grab every pointer device and handle both EV_ABS and EV_REL.** Which one fires depends on hypervisor and capture mode (`recall`, check with `evtest` on first boot).
6. **A container desktop is a dev/CI harness and emergency fallback, not the demo platform.** It has no evdev path for the user's input, no xrandr rotate/reflect, no kernel sound and a shared clock (`ran`).
7. **Two package gaps in Debian 13 arm64:** `mitmproxy` has no install candidate and `evsieve` is not packaged (`ran`). Use pipx and cargo, or drop them.
8. **Blocking decision for the team:** a hypervisor must be installed on this Mac (UTM.dmg is 305 MB, `ran` via GitHub API). I did not install anything.

## Hypervisor comparison

Host: Apple M4 Pro, 24 GB, macOS 27. Homebrew is present at `/opt/homebrew/bin/brew` (`ran`); nothing was installed.

| Option | Pointer / keyboard device in guest | Audio out / mic | Guest GPU | Snapshot / fast revert | Host-to-guest access | Scripting: provisioning, screenshots, synthetic input | Install cost | Verdict |
|---|---|---|---|---|---|---|---|---|
| **UTM, QEMU backend** (v5.0.9, cask `utm`, `ran`: `brew info`) | Emulated USB keyboard, mouse and tablet on the USB bus; "Force PS/2 controller" if USB is off (`docs`: settings-qemu/input). Both a tablet (absolute) and a mouse (relative) exist and capture mode decides which emits (`recall`). With `spice-vdagent` installed the agent may add its own uinput tablet (`recall`). | Emulated sound card; cannot route to different host audio paths (`docs`: settings-qemu/devices/sound). Mic input works after macOS mic permission (`recall`). | `virtio-gpu-pci` (2D) or `virtio-gpu-gl-pci` (VirGL, OpenGL 4.1 via Apple Core OpenGL). GL is "experimental", may crash or freeze the VM. Vulkan desktop rendering does not work (`docs`: guest-support/linux, settings-qemu/devices/display). | AppleScript `create snapshot` / `restore snapshot`; a running QEMU VM is saved with its running state. `start` can skip saving changes (disposable run) (`docs`: scripting/reference). | Port forwarding only in "Emulated VLAN" network mode, TCP/UDP, host side defaults to loopback (`docs`: port-forwarding). | Guest agent: `execute`, file push/pull, `query ip`. Input automation suite (QEMU only): `input keystroke`, `input scan code`, `input mouse click`. No screenshot command documented (`docs`: scripting/reference). `utmctl` covers start/stop/suspend and, per third-party guides, exec/file/ip-address/clone (`docs`: remote-control; skills.sh guide). Custom QEMU arguments can be appended but are "for debugging only" (`docs`: settings-qemu/qemu). | 305 MB DMG (`ran`), about 1 GB installed (`est.`), 2 min. | **Recommended for the demo.** |
| UTM, Apple Virtualization backend | Apple-provided virtio devices; not selectable (`recall`). | Works (`recall`). | Paravirtual GPU, no VirGL (`recall`). | No running-state snapshot documented; "less mature than QEMU", "supports only virtualization" (`docs`: settings-apple). | Apple network settings have no port forwarding (`docs`: scripting/reference). Shared network gives the guest a host-reachable address (`recall`). | Guest-agent commands and input automation are QEMU-only (`docs`: scripting/reference; skills guide). | Same app. | Rejected: loses port forwarding, exec, input automation, snapshots. |
| **Plain QEMU + HVF** (Homebrew `qemu` 11.1.3, bottled, 15 deps, `ran`: `brew info`) | Fully selectable on the command line: `usb-tablet`, `usb-mouse`, `virtio-tablet-pci`, `virtio-mouse-pci`, `usb-kbd`, `virtio-keyboard-pci` (`recall`; `docs`: qemu.org virtio docs). | `-audiodev coreaudio` (`recall`). | Stock Homebrew build has no OpenGL display on macOS; VirGL needs patched forks (`docs`: quickemu wiki, qemu-devel threads). 2D `virtio-gpu-pci` works (`recall`). | qcow2 `savevm`/`loadvm` via QMP `human-monitor-command`, `-snapshot` for throwaway runs (`docs`: qemu-qmp-ref). | `-nic user,hostfwd=tcp:127.0.0.1:2222-:22` (`recall`). | Best in class: QMP `screendump`, `send-key`, `input-send-event`; guest agent `guest-exec` over a virtio-serial socket; serial console on a socket (`docs`: qemu-qmp-ref, qemu-ga-ref). | 0.2 GB download, under 1 GB installed, 2 to 3 min (`est.`). | **Recommended as the scripted test rig** and as the common launcher for Linux/KVM teammates. Rougher fullscreen and no GL. |
| VMware Fusion 13.x (free) | VMware virtual USB mouse/keyboard, not selectable (`recall`). | Works (`recall`). | OpenGL 4.3 for arm64 Linux guests, needs kernel 5.19+ (`docs`: VMware 13.0 release notes, 9to5Mac). | Snapshots; `vmrun` (`recall`). | NAT with port forwarding config (`recall`). | `vmrun` (`recall`). | Download needs a Broadcom account (`docs`: Broadcom KB 368667). 10 to 20 min of friction (`est.`). | Viable plan B. Account sign-up costs time. |
| Parallels Desktop | Not selectable (`recall`). | Works (`recall`). | Good 3D (`recall`). | Snapshots, `prlctl` (`docs`: Parallels CLI guide). | Shared network, guest IP reachable (`recall`). | `prlctl` (`docs`). | Paid; trial needs an account. | Rejected: cost and account. |
| VirtualBox 7.2 | USB tablet or PS/2 mouse, selectable in settings (`recall`). | Works (`recall`). | 3D on macOS Arm hosts is experimental and DXMT (Direct3D to Metal) based (`docs`: 7.2 release notes). | Snapshots; Arm VM snapshots from 7.1 do not load in 7.2 (`docs`). | NAT port forwarding (`recall`). | `VBoxManage controlvm screenshotpng`, `keyboardputscancode` (`recall`). | About 150 MB (`est.`). | Use on x86_64 teammate hosts, not on this Mac. Arm host support is officially scoped to Oracle Linux and Windows 11 Arm guests (`docs`). |
| Lima / Multipass | Headless. A desktop arrives over RDP or VNC, so the user's input never passes through guest evdev (`recall`). | None by default. | None. | Lima has snapshots for the QEMU driver (`recall`). | Automatic SSH forward (`recall`). | cloud-init YAML is first class (`recall`). | Small. | Rejected for the demo. Lima is acceptable for headless tests of network/process effects only. |

Sketch of a plain QEMU launch line (not run; verify flags against the installed version):

```sh
qemu-system-aarch64 -machine virt -accel hvf -cpu host -smp 4 -m 4096 \
  -bios "$(brew --prefix)/share/qemu/edk2-aarch64-code.fd" \
  -drive if=virtio,file=oos.qcow2,format=qcow2 \
  -device virtio-gpu-pci -display cocoa,zoom-to-fit=on \
  -device qemu-xhci -device usb-kbd -device usb-mouse \
  -audiodev coreaudio,id=a0 -device intel-hda -device hda-duplex,audiodev=a0 \
  -nic user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:2222-:22 \
  -qmp unix:/tmp/oos-qmp.sock,server=on,wait=off \
  -chardev socket,path=/tmp/oos-qga.sock,server=on,wait=off,id=qga0 \
  -device virtio-serial -device virtserialport,chardev=qga0,name=org.qemu.guest_agent.0 \
  -serial unix:/tmp/oos-serial.sock,server=on,wait=off
```

Recommended VM shape: 4 vCPU, 4 to 6 GB RAM, 20 GB disk, fixed 1280x720 or 1920x1080, Retina mode off (UTM recommends keeping it disabled, `docs`: settings-qemu/devices/display).

Why input automation at the hypervisor matters: QMP `input-send-event` and UTM `input keystroke` enter through the emulated device, so they traverse guest evdev and the daemon's grab pipeline. `xdotool` inside the guest injects through XTEST and bypasses evdev, so it cannot test evdev effects (`recall`).

## Guest OS and session

**Recommendation: Debian 13 "trixie" arm64, Xorg, XFCE 4.20, LightDM autologin, PipeWire, systemd.**

Debian 13 versus Ubuntu 24.04 on arm64 (all `ran`, see table):
- Browsers: Debian ships real debs (`chromium` 156, `firefox-esr` 153.8). Ubuntu's `chromium-browser` and `firefox` are `1snap1` transitional packages that pull snaps. Snap confinement gets in the way of `LD_PRELOAD` (libfaketime), custom profiles and FUSE paths (`recall`).
- `keyd` exists in Debian 13 (2.5.0) and is absent in Ubuntu 24.04.
- Newer stack in Debian: picom 12.5 vs 10.2, PipeWire 1.4.2 vs 1.0.5, XFCE 4.20 vs 4.18, python3-evdev 1.9.1 vs 1.7.0.
- Ubuntu's only wins: `mitmproxy` 8.1.1 is packaged, and `ydotool` exists.

Session choice:
- **XFCE on X11 (recommended).** Familiar desktop for a volunteer, light, X11 is its default session. Its window manager has a built-in compositor, so turn it off before starting picom: `xfconf-query -c xfwm4 -p /general/use_compositing -s false` (`recall`).
- KDE Plasma on X11: `kwin-x11` 6.3.6 is installable on Debian 13 (`ran`). KWin has many built-in effects, but the session is heavier and KWin is its own compositor, so picom cannot be used with it (`recall`).
- openbox or i3 + picom: packaged on both distros (`ran`). Most hackable and lightest, but it does not look like a normal desktop, which weakens the "simple task" premise.
- compiz 0.8.18 is packaged on Debian 13 arm64 (`ran`). It is an option for the display track (wobbly windows and similar), but it replaces both xfwm4 and picom.

State of X11 in current releases:
- GNOME 49 disabled the X11 session by default and GNOME 50 removed it completely (`docs`: theregister.com/2026/03/19/gnome_50, blogs.gnome.org/alatiera).
- Ubuntu 25.10 dropped GNOME on Xorg; Kubuntu 25.10 no longer installs the Plasma X11 session by default (`docs`: discourse.ubuntu.com/t/62538, omgubuntu).
- Ubuntu 26.04 was planned on GNOME 50 (`docs`: The Register), so it has no GNOME X11 session.
- KDE Plasma 6.8 is Wayland-only; 6.7 is the last release with an X11 session, supported until early 2027 (`docs`: blogs.kde.org/2025/11/26).
- Debian 13 still has all of it: xserver-xorg-core 21.1.16, XFCE 4.20.1, kwin-x11 6.3.6 (`ran`). XFCE 4.20's Wayland support is experimental and xfwm4 is X11-only (`recall`; see xfce.org/about/tour420).
- Conclusion: X11 is going away upstream, but on Debian 13 with XFCE it is fully supported today and is the right choice for a hackathon.

What Wayland would cost:
- Lost: `xdotool`/XTEST, `xrandr`, `xinput` properties, global override-redirect overlay windows, XFixes cursor hiding, unrestricted screen capture.
- Compositor-specific replacements: sway IPC (`swaymsg output ... transform`, per-input settings; sway 1.10 is in Debian 13, `ran`), KWin scripts and effects, Hyprland screen shaders and plugins (Hyprland is not packaged on Debian 13 or Ubuntu 24.04, `ran`), `wlr-randr`, layer-shell overlays on wlroots and KWin only.
- Unchanged: evdev grab + uinput, PipeWire, `tc`, cgroups and SIGSTOP, FUSE, Chromium DevTools Protocol, libfaketime.
- Verdict: one code path per compositor versus one code path for X11. Stay on X11.

Package availability, arm64, candidate version from `apt-cache policy` (`ran` in `debian:trixie-slim` and `ubuntu:24.04` containers):

| Package | Debian 13 arm64 | Ubuntu 24.04 arm64 | Note |
|---|---|---|---|
| picom | 12.5-1 | 10.2-3build2 (universe) | |
| xdotool | 3.20160805.1-5.1 | 3.20160805.1-5build1 (universe) | |
| wmctrl | 1.07+git20240228 | 1.07-7ubuntu3 (universe) | |
| xinput | 1.6.4-1+b2 | 1.6.4-1build1 (main) | |
| python3-evdev | 1.9.1-1 | 1.7.0+dfsg-1build1 (universe) | |
| python3-xlib | 0.33-3 | 0.33-2 (universe) | |
| interception-tools | 0.6.8-3+b5 | 0.6.8-3build1 (universe) | |
| keyd | 2.5.0-4 | **ABSENT** | |
| evsieve | **ABSENT** | **ABSENT** | Rust; build with cargo if wanted |
| pipewire | 1.4.2-1 | 1.0.5-1ubuntu3.3 (main) | |
| pipewire-pulse | 1.4.2-1 | 1.0.5-1ubuntu3.3 (main) | |
| wireplumber | 0.5.8-2 | 0.4.17-1ubuntu4.1 (main) | |
| rubberband-ladspa | 3.3.0+dfsg-2+b3 | 3.3.0+dfsg-2build1 (universe) | |
| libfaketime / faketime | 0.9.10+2024-06-05 | 0.9.10-2.1 (universe) | |
| chromium | 156.0.8078.114-1~deb13u1 (security) | **none**; `chromium-browser` is `1snap1` transitional | |
| firefox-esr | 153.8.0esr-1~deb13u1 (security) | **none**; `firefox` is `1snap1` transitional | |
| mitmproxy | **no candidate** | 8.1.1-2 (universe) | On Debian use `pipx install mitmproxy` |
| python3-fusepy | 3.0.1-5 | 3.0.1-5 (universe) | Debian module name is `fusepy`, not `fuse` (`ran`) |
| python3-pyfuse3 | 3.4.0-3+b3 | 3.3.0-0.1 (universe) | |
| espeak-ng | 1.52.0+dfsg-5 | 1.51+dfsg-12build1 (universe) | |
| compiz | 0.8.18-8 | 0.9.14.2 (universe) | Different major lines |
| xfce4 | 4.20.1 | 4.18 (universe) | |
| openbox / i3-wm | 3.6.1-12 / 4.24-1 | 3.6.1-12 / 4.23-1 | |
| kwin-x11 | 6.3.6 | 5.27.11 (universe) | |
| xserver-xorg-core | 21.1.16 | 21.1.12 (main) | |
| xserver-xorg-video-dummy | 0.4.0-1+b2 | 0.4.0-1build1 | |
| xvfb / tigervnc-standalone-server / x11vnc / novnc / websockify | 21.1.16 / 1.15.0 / 0.9.17 / 1.6.0 / 0.12.0 | 21.1.12 / 1.13.1 / 0.9.16 / 1.3.0 / 0.10.0 | Everything for a hand-rolled container desktop |
| qemu-guest-agent / spice-vdagent / cloud-init | 10.0.13 / 0.22.1 / 25.1.4 | 8.2.2 / 0.22.1 / 26.2 | |
| evtest / libinput-tools | 1.35 / 1.28.1 | 1.35 / 1.25.0 | |
| swh-plugins / lsp-plugins-ladspa / sox | present | present | Extra LADSPA material |
| unclutter-xfixes / xserver-xephyr | present | present | |
| kasmvncserver / hyprland | ABSENT / ABSENT | ABSENT / ABSENT | |
| ydotool / wtype / sway | ABSENT / 0.4 / 1.10.1 | 0.1.8 / 0.4 / 1.9 | Wayland-only tools |

arm64 versus x86_64: Debian builds `main` for both architectures, so the same package list should apply on amd64 (`recall`; confirm once with `apt-cache policy` on a teammate's VM). Known differences: Google Chrome has no Linux arm64 build, so standardise on `chromium` (`recall`); the serial console is `ttyAMA0` on the arm64 `virt` machine and `ttyS0` on x86 (`recall`); arm64 guests have no PS/2 devices (`recall`).

## Container desktop: what it can and cannot show

Recommended approach if the team wants a zero-install MVP on this Mac: a hand-rolled image from `debian:trixie-slim` with `tigervnc-standalone-server` + `novnc` + `websockify` + `xfce4` (or `openbox`) + `picom` + `dbus-x11`. All of these are in Debian 13 arm64 (`ran`). Reasons to hand-roll:
- `linuxserver/webtop` is now based on the Selkies base image, whose stack uses labwc with "Openbox in X11 fallback mode" and has a Wayland mode switch (`PIXELFLUX_WAYLAND=true`) (`docs`: docs.linuxserver.io/images/docker-baseimage-selkies). The session type is a moving target, which is bad for X11 hacks.
- KasmVNC is not packaged in Debian or Ubuntu (`ran`), so it means a third-party image.
- I did not pull or test webtop, KasmVNC or accetto images (out of bounds). Their one real advantage is audio in the browser: the Selkies base bundles PulseAudio and Opus audio (`docs`, same page).

Run command sketch (not run as a whole; each component was started separately, see hands-on):

```sh
# after the team builds its own image "oos-desktop" FROM debian:trixie-slim
docker run -d --name oos-desktop --privileged --shm-size=1g \
  -p 127.0.0.1:6080:6080 oos-desktop

# entrypoint inside the image
Xtigervnc :1 -geometry 1280x720 -depth 24 -SecurityTypes None -localhost=1 &
DISPLAY=:1 dbus-launch --exit-with-session startxfce4 &
websockify --web /usr/share/novnc 6080 localhost:5901
```

Variant for a true server-side cursor: `Xvfb :1 -screen 0 1280x720x24` plus `x11vnc -display :1 -nocursorshape -cursor most -forever -shared -localhost`. x11vnc then writes the cursor into the framebuffer instead of sending a cursor shape to the client (`docs`: x11vnc man page; the "written directly to the framebuffer" behaviour is the man page's wording for viewers without the cursor-shape extension). Xvfb cannot resize (`ran`).

Less-privileged alternative (not run): `--cap-add NET_ADMIN --cap-add SYS_ADMIN --device /dev/uinput --device /dev/fuse` instead of `--privileged`. A default container has none of `/dev/uinput`, `/dev/input`, `/dev/fuse` (`ran`).

| Effect class | In a container desktop on Docker Desktop | Evidence |
|---|---|---|
| evdev grab + uinput re-injection | **Mechanism works, user path does not.** `/dev/uinput` exists with `--privileged`; kernel has `CONFIG_INPUT_UINPUT=y`, `CONFIG_INPUT_EVDEV=y`. A uinput device was created, grabbed with EVIOCGRAB and read back. But the volunteer's input arrives VNC client -> X server ("TigerVNC pointer", "TigerVNC keyboard") and never passes through evdev, so the daemon has nothing real to grab. New event nodes do not appear in the container's `/dev`; I had to `mknod` from sysfs (13:64). | `ran` |
| Bridging VNC input into evdev | Possible on paper: x11vnc `-pipeinput UINPUT:...` injects through uinput, but it is documented for the `-rawfb` Linux console case and "only does US keyboards". Would also need Xorg + dummy video + libinput with static config (no udev). Not recommended in hackathon time. | `docs`: x11vnc man page; not run |
| X-level input effects (xinput, xmodmap, XTEST) | Available. XInputExtension and XTEST are present on Xvfb and Xtigervnc. `xinput set-prop "TigerVNC pointer" "Coordinate Transformation Matrix" ...` and `set-button-map` returned rc=0. Visible effect not checked (no viewer attached). | `ran` (rc only) |
| xrandr rotate / reflect / scale / transform | **Not available.** Fails on both Xvfb and Xtigervnc. | `ran` |
| xrandr resolution change | Xvfb: no (single fixed mode). Xtigervnc: yes (`-s 800x600` and `--fb 1024x768` rc=0). | `ran` |
| xrandr gamma / brightness | rc=0 on both servers, but there is no hardware LUT behind a virtual framebuffer, so expect no visible change. | `ran` (rc only); visibility is `recall` |
| picom | Starts and stays alive with `--backend xrender` on Xvfb and Xtigervnc, and with `--backend glx` on Xvfb (software GL). Liveness only, 2 to 3 s; no visual check. | `ran` |
| Click-through overlay window | Composite, SHAPE, XFIXES, RENDER, DAMAGE are present on both servers, so the usual technique applies. Not exercised. | `ran` (extension list) |
| XFixes cursor hiding, pointer warps | **Risky with noVNC.** noVNC draws the cursor locally in the browser at the real mouse position, so a server-side warp, lag or inversion is not what the user sees. `showDotCursor` is the noVNC option that shows a dot when the remote cursor is invisible; leave it off so a hidden cursor stays hidden. Whether XFixes hiding reaches the client differs per server and is untested. Use the x11vnc `-nocursorshape` variant when cursor position must be honest. | `docs` for the option names (noVNC API.md, x11vnc man page); local-cursor behaviour is `recall` and untested. Needs a 10-minute test with a real browser before relying on it. |
| Audio | **No.** Kernel has `# CONFIG_SOUND is not set`, no `/dev/snd`. PipeWire graphs can only run against null sinks, silently. Audible audio needs a streaming image (Selkies or KasmVNC). No microphone. | `ran` (kernel config); streaming is `docs` |
| `tc netem` | **Works** with only `--cap-add NET_ADMIN`: `CONFIG_NET_SCH_NETEM=y`; 100 ms +/- 20 ms and 5% loss applied; ping went from 0.08 ms to 103 ms average. `CONFIG_IFB` is not set, so no ingress shaping through ifb. Warning: netem on `eth0` also delays the VNC stream itself. | `ran` |
| Clock | **System clock: no.** `date -s` without `CAP_SYS_TIME` fails; with it you would move the clock of the whole Docker VM and every other container (not run, do not do it). `faketime` per process works. A time namespace shifts only monotonic/boot time. | `ran` |
| FUSE | **Works** with `--privileged`: mounted a fusepy filesystem, read a file, unmounted. | `ran` |
| cgroup freeze / SIGSTOP / throttling | **Works** with `--privileged`: cgroup v2 `cgroup.freeze` gave `frozen 1`; SIGSTOP gave state `T`; `cpu.max` present. | `ran` |
| Chromium DevTools Protocol | Should work; Chromium in a container usually needs `--no-sandbox` or a relaxed seccomp profile. | `recall` |
| systemd units, `systemctl`, `timedatectl`, `systemd-run` | Not present unless the image runs systemd as PID 1. Kill-switch logic built on systemd will not carry over. | `recall` |

Bottom line: a container can show X-level input tricks, picom, overlays, netem, process freezing, FUSE and browser tricks. It cannot show the headline evdev pipeline on a real user, screen rotation, any audio, or system clock changes. It is a good place to unit-test the evdev/uinput code with synthetic devices.

## Hands-on results

Docker was available: server 29.1.3, kernel `6.12.54-linuxkit`, `linux/aarch64`. Six throwaway containers were run, all with `--rm` and names starting `oos-research-`, no bind mounts, no published ports, no host network. Only `debian:trixie-slim` and `ubuntu:24.04` were pulled; both remain in the local image cache (142 MB and 141 MB). `docker ps -a --filter name=oos-research-` returns nothing. No volumes were created (all existing volumes are dated 2025).

**1. Kernel and device nodes** — `docker run --rm --name oos-research-kern --privileged debian:trixie-slim sh -c 'uname -a; ls -l /dev/uinput /dev/input /dev/fuse /dev/snd /dev/dri /dev/fb0 /dev/kvm; zcat /proc/config.gz | grep ...; cat /proc/bus/input/devices; ls /sys/fs/cgroup; grep -E "uinput|fuse" /proc/misc'`

```
Linux 1030cc39719d 6.12.54-linuxkit #1 SMP Tue Nov  4 21:21:47 UTC 2025 aarch64 GNU/Linux
ls: cannot access '/dev/snd': No such file or directory
ls: cannot access '/dev/dri': No such file or directory
ls: cannot access '/dev/fb0': No such file or directory
ls: cannot access '/dev/kvm': No such file or directory
crw-rw-rw- 1 root root 10, 229 Nov 28 11:46 /dev/fuse
crw-rw-rw- 1 root root 10, 223 Nov 28 11:46 /dev/uinput
/dev/input:
crw-rw-rw- 1 root root 13, 63 Nov 28 11:46 mice
CONFIG_CGROUPS=y
CONFIG_CGROUP_FREEZER=y
CONFIG_TIME_NS=y
CONFIG_USER_NS=y
CONFIG_NET_SCH_HTB=y
CONFIG_NET_SCH_TBF=y
CONFIG_NET_SCH_NETEM=y
CONFIG_NET_ACT_MIRRED=y
# CONFIG_IFB is not set
CONFIG_INPUT_EVDEV=y
CONFIG_INPUT_UINPUT=y
CONFIG_VT=y
CONFIG_DRM=y
# CONFIG_DRM_VKMS is not set
# CONFIG_SOUND is not set
CONFIG_HID=y
# CONFIG_UHID is not set
CONFIG_FUSE_FS=y
(/proc/bus/input/devices: empty)
/sys/fs/cgroup: cgroup.freeze cgroup.kill cpu.max ... (cgroup v2)
/proc/misc: 223 uinput, 229 fuse
```

**2. Package candidates** — `docker run --rm --name oos-research-pkg-deb debian:trixie-slim sh -c 'apt-get update; for p in ...; do apt-cache policy $p; done'` and the same as `oos-research-pkg-ubu` on `ubuntu:24.04`. Output header lines: `### Debian GNU/Linux 13 (trixie) arm64` and `### Ubuntu 24.04.5 LTS arm64`. Full results are the table in "Guest OS and session".

**3. netem with minimal capability, default device nodes** — `docker run --rm -i --name oos-research-netadmin --cap-add NET_ADMIN debian:trixie-slim sh -s` (script: install iproute2, list devices, add/show/delete netem, try `date -s`)

```
CapEff:	00000000a80435fb
ls: cannot access '/dev/uinput': No such file or directory
ls: cannot access '/dev/input': No such file or directory
ls: cannot access '/dev/fuse': No such file or directory
netem add with NET_ADMIN only rc=0
qdisc netem 8001: root refcnt 15 limit 1000 delay 100ms seed 14367237315916180801
del rc=0
date: cannot set date: Operation not permitted
```

**4. Combined checks** — `docker run --rm -i --name oos-research-hands --privileged debian:trixie-slim sh -s` (script installed `iproute2 iputils-ping xvfb tigervnc-standalone-server x11-xserver-utils xinput xdotool x11-utils python3-evdev python3-fusepy fuse3 picom faketime procps util-linux`, then ran sections A to H)

```
===== A. tc netem (privileged)
3 packets transmitted, 3 received, 0% packet loss, time 2057ms
rtt min/avg/max/mdev = 0.056/0.083/0.114/0.023 ms
tc add rc=0
qdisc netem 8002: root refcnt 15 limit 1000 delay 100ms  20ms loss 5% seed 9786023583189034256
5 packets transmitted, 4 received, 20% packet loss, time 4023ms
rtt min/avg/max/mdev = 83.207/102.828/118.502/12.875 ms
tc del rc=0
===== B. Xvfb xrandr          (Xvfb :1 -screen 0 1280x720x24)
Screen 0: minimum 1 x 1, current 1280 x 720, maximum 1280 x 720
screen connected 1280x720+0+0 0mm x 0mm
   1280x720       0.00*
xrandr --output screen --rotate inverted -> rc=1 xrandr: output screen cannot use rotation "inverted" reflection "none"
xrandr --output screen --reflect x -> rc=1 xrandr: output screen cannot use rotation "normal" reflection "X axis"
xrandr -s 800x600 -> rc=1 Size 800x600 not found in available modes
xrandr --output screen --gamma 1:0.5:0.5 -> rc=0
xrandr --output screen --brightness 0.5 -> rc=0
xrandr --output screen --scale 1.5x1.5 -> rc=1 xrandr: screen cannot be larger than 1280x720 (desired size 1920x1080)
xrandr --output screen --transform 1,0.2,0,0,1,0,0,0,1 -> rc=1 xrandr: screen cannot be larger than 1280x720 (desired size 1424x720)
xrandr --fb 1024x768 -> rc=1 ... screen cannot be larger than 1280x720 (desired size 1024x768)
Composite DAMAGE GLX MIT-SHM RANDR RENDER SHAPE XFIXES XInputExtension XKEYBOARD XTEST XVideo
  Virtual core XTEST pointer (id=4), Xvfb mouse (id=6), Virtual core XTEST keyboard (id=5), Xvfb keyboard (id=7)
picom xrender ALIVE
picom glx ALIVE
===== C. Xtigervnc xrandr     (Xtigervnc :2 -geometry 1280x720 -depth 24 -SecurityTypes None -localhost=1)
Screen 0: minimum 32 x 32, current 1280 x 720, maximum 32768 x 32768
VNC-0 connected 1280x720+0+0 0mm x 0mm
   1280x720      59.86*+   1920x1200  1920x1080  1600x1200 ...
xrandr --output VNC-0 --rotate inverted -> rc=1 xrandr: output VNC-0 cannot use rotation "inverted" reflection "none"
xrandr --output VNC-0 --reflect x -> rc=1 xrandr: output VNC-0 cannot use rotation "normal" reflection "X axis"
xrandr -s 800x600 -> rc=0
xrandr --output VNC-0 --gamma 1:0.5:0.5 -> rc=0
xrandr --output VNC-0 --brightness 0.5 -> rc=0
xrandr --output VNC-0 --scale 1.5x1.5 -> rc=1 X Error of failed request:  BadValue ... Major opcode of failed request:  140 (RANDR)
xrandr --fb 1024x768 -> rc=0
Composite DAMAGE GLX MIT-SHM RANDR RENDER SHAPE XFIXES XInputExtension XKEYBOARD XTEST
  Virtual core XTEST pointer (id=4), TigerVNC pointer (id=6), Virtual core XTEST keyboard (id=5), TigerVNC keyboard (id=7)
Device 'TigerVNC pointer': Coordinate Transformation Matrix (118): 1.000000, 0.000000, 0.000000, ...
set CTM rc=0
button-map rc=0
picom xrender on Xvnc ALIVE
===== E. uinput + evdev round trip   (python3-evdev: UInput -> mknod -> InputDevice.grab -> write -> read)
proc devices has it: True
/dev/input now: ['mice']
mknod /dev/input/event0 13 64
node: /dev/input/event0
EVIOCGRAB ok on oos-research-virt
events read back: [(1, 30, 1), (1, 30, 0), (2, 0, 7), (0, 0, 0)]
===== F. cgroup freeze + SIGSTOP
mkdir cgroup ok
move rc=0
freeze rc=0
populated 1
frozen 1
populated 1
frozen 0
 2172 T    sleep 300
===== G. time
Sat Nov 28 11:52:29 UTC 2026
Sat Jan  1 00:00:00 UTC 2000        (faketime '2000-01-01 00:00:00' date -u)
faketime rc=0
100682.72 9385.03                    (cat /proc/uptime inside unshare --time --boottime 100000)
timens rc=0
682.72 9385.04                       (cat /proc/uptime outside)
CapEff:	000001ffffffffff
===== H. FUSE
ModuleNotFoundError: No module named 'fuse'      (my script bug: Debian names the module fusepy)
```

Limits of test 4: picom was checked for liveness only, with no viewer attached. The xinput property changes were checked for return code only. The visual result of the gamma and brightness calls was not observed.

**5. FUSE re-run with the right module name** — `docker run --rm -i --name oos-research-fuse --privileged debian:trixie-slim sh -s`

```
/usr/lib/python3/dist-packages/fusepy.py
crw-rw-rw- 1 root root 10, 229 Nov 28 11:53 /dev/fuse
-r--r--r-- 1 root root 13 Jan  1  1970 hello
out of sync!
fuse read rc=0
H /mnt/f fuse rw,nosuid,nodev,relatime,user_id=0,group_id=0 0 0
umount rc=0
```

**6. Host metadata, read-only** — `brew info --cask utm` gave `utm (UTM): 5.0.9-2 ... Not installed`; `brew info qemu` gave `qemu: stable 11.1.3 (bottled) ... Not installed`, 15 required dependencies. GitHub releases API: `UTM.dmg` size 304699821 bytes, tag `v5.0.9-2`, published 2026-11-18. Debian cloud directory lists `debian-13-generic-arm64.qcow2`, `debian-13-genericcloud-arm64.qcow2`, `debian-13-nocloud-arm64.qcow2` and the amd64 equivalents.

Not tested: anything inside a real VM; noVNC cursor behaviour; webtop, KasmVNC and accetto images; changing the system clock (deliberately skipped, it would move the shared Docker VM clock).

## Kill switch and reset

Design principle: the guest keyboard, mouse, display, audio, network and clock are all assumed compromised. Each layer below must work without the layer above it.

Two kernel facts carry most of the safety (`recall` for the first; test it in rehearsal):
- An EVIOCGRAB is released and a uinput device disappears when the owning process exits. Killing the daemon always returns raw input. The container round trip confirmed grab and read-back work as expected (`ran`), not the release-on-kill path.
- A hung daemon that still holds the grab is the dangerous case. Cover it with a systemd watchdog.

| Layer | Mechanism | Independent of | Notes |
|---|---|---|---|
| 0. Daemon self-limits | Every effect is a lease with a TTL. Global cap on concurrent effects. All timers on `CLOCK_MONOTONIC`, never wall clock, because the clock effect moves wall time. | Operator | The audience can never produce a permanent state. |
| 1. Dead-man | Control connection heartbeat. If it drops or goes quiet for N seconds, revert everything. | Operator | Exempt the control connection from netem and any network effect. |
| 2. Panic chord | Daemon reads the raw grabbed device before any transform, so a chord such as both Shift keys + Esc held 2 s always works. | Network, display | Tell the volunteer about it. |
| 3. Operator panel | "PANIC" button on a second device through the control server. | Guest input and display | Depends on network and a live daemon. |
| 4. systemd | `oos.service` with `WatchdogSec=5` and `ExecStopPost=/usr/local/bin/oos-reset`. `systemctl stop oos` or a `SIGKILL` both end in the reset script. | Daemon health | `oos-reset` is idempotent and standalone (see below). |
| 5. SSH from host | Forwarded port `127.0.0.1:2222 -> guest:22`, key-only, one host script `panic.sh` running `ssh -p 2222 ops@127.0.0.1 sudo oos-reset`. | Guest input, display, daemon | UTM: needs "Emulated VLAN" mode (`docs`). Keep netem filters off port 22 and off the gateway address. |
| 6. Guest agent | `utmctl exec` / AppleScript `execute`, or QMP guest agent `guest-exec` on the qga socket, running `oos-reset`. | Guest network | Travels over virtio-serial, so it survives broken routing or firewall state (`docs`: scripting/reference, qemu-ga-ref). |
| 7. Serial console | A serial port with `serial-getty@ttyAMA0` and a root autologin, opened in a UTM terminal window or a socket. | X, input, network, agent | Last interactive resort. |
| 8. Snapshot revert | UTM `restore snapshot`, or plain QEMU `loadvm clean`, or simply run the VM disposable and restart it. | Everything in the guest | Seconds for a running-state snapshot, 15 to 30 s for a cold boot with autologin (`est.`). |
| 9. Host | Release capture (UTM's uncapture key), quit the VM app. | Everything | Projector shows the host desktop, so keep a holding slide ready. |

`oos-reset` should do, in order, each step tolerant of failure: SIGKILL the daemon and helpers; `tc qdisc del dev <if> root`; thaw cgroups and `kill -CONT` everything it froze; unmount FUSE mounts; `timedatectl set-ntp true` and step the clock; kill picom and the overlay, `xrandr --auto` plus the saved baseline mode; reset xinput properties and `setxkbmap`; restart PipeWire user services; print a pass/fail list. Baseline values are captured to a file at provisioning time.

Rehearsal plan:
1. For each effect: enable it at maximum intensity, fire layers 2, 3, 5, 6 in turn, and time how long until `oos-reset --verify` passes.
2. `kill -9` the daemon mid-effect with keyboard and mouse effects active; confirm raw input returns at once.
3. `kill -STOP` the daemon (simulated hang); confirm the watchdog kills it within the window.
4. Pull the host's network; confirm the dead-man reverts within N seconds.
5. Turn on netem at its worst setting and confirm SSH panic still completes in under 3 s.
6. Jump the clock and confirm TTLs still expire on time and the control connection survives.
7. Run the whole thing three times on the real projector with a teammate as volunteer, including one snapshot revert.

## Demo logistics

Projection:
- Preferred: extended desktop, VM fullscreen on the projector, operator panel and a terminal with `panic.sh` on the laptop screen. Give the volunteer an external USB keyboard and mouse so the laptop's own keyboard area stays with the operator. Note that both keyboards still feed the same macOS input stream, so whichever window has focus gets the keys; the operator should use a second laptop or phone for the panel during the run.
- Simpler: mirror the displays and run the VM fullscreen; the operator works entirely from a second device. Then the SSH kill switch must also be reachable from that device, or be replaced by layers 3 and 6.
- Set a fixed guest resolution that matches the projector's native mode (often 1920x1080) and keep Retina mode off (`docs`). Test picom frame rate at that size on llvmpipe before committing; fall back to 1280x720.
- Disable guest screen lock, screensaver and DPMS. Disable macOS notifications and sleep on the host for the session.
- Passing a USB keyboard or mouse through to the guest as a real USB device would be elegant, but macOS tends to keep HID devices for itself (`recall`). Do not plan on it.

Alert / "donation" overlay:
- **In the guest (recommended for MVP):** the daemon's own click-through, always-on-top X11 window. No host install, same code on every teammate's machine, and audio alerts can use the guest's PipeWire. It will be rotated or distorted by display effects unless excluded in picom rules; xrandr-level effects hit it regardless, which is arguably on theme.
- **On the host (stretch):** OBS with a window capture of the VM plus a browser source pointing at the control server's alert page, fullscreen-projected to the external display. Alerts stay readable whatever happens in the guest, but it needs OBS installed on the Mac, adds a frame or two of latency, and adds one more thing to fail.
- The phone UI should also show the live feed, so alerts are never the only feedback channel.

Venue network:
- University Wi-Fi such as eduroam commonly isolates clients and blocks inbound connections, and phones on mobile data cannot reach a laptop's private address at all (`recall`; confirm on site in the first hour).
- Therefore host the audience control server on the public internet with HTTPS, and have the guest daemon open an **outbound** WebSocket to it. Outbound from guest NAT through host through campus Wi-Fi normally works.
- Fallbacks, in order: a phone hotspot for the laptop; a tunnel (cloudflared or similar) run inside the guest so nothing is installed on the Mac; a fully local mode where the operator's own phone on the hotspot drives the effects.
- Put the QR code on a slide and on the in-guest overlay. Keep the URL short enough to type.
- Rate-limit and cap per-phone actions on the server; a lecture hall can produce hundreds of taps per second.

## Provisioning sketch

One idempotent bash script, `provision.sh`, that turns a stock Debian 13 install into the demo guest. Share the script, not disk images: an arm64 image cannot run at usable speed on x86_64 hosts, images are several GB, and each hypervisor wants different guest tools. Bash over Ansible: no extra dependency, and cloud-init can run it directly.

1. **Host (decision needed):** install UTM (`brew install --cask utm`, 305 MB). Optional: `brew install qemu` for the scripted test rig.
2. **Base image, pick one path:**
   - Scripted (Mac/UTM, Linux/KVM): download `debian-13-generic-arm64.qcow2` (or `-amd64`) from cloud.debian.org. Use `generic`, not `genericcloud`: the latter has "a reduced set of hardware drivers in the kernel" (`docs`: cloud.debian.org/images/cloud) and a desktop guest needs sound, DRM, USB HID and uinput. Build a NoCloud seed ISO labelled `cidata` containing `user-data` and `meta-data`; on macOS `hdiutil makehybrid -iso -joliet -default-volume-name cidata -o seed.iso seed/` needs no install (`recall`). Grow the disk to 20 GB.
   - Manual (VirtualBox, VMware, Hyper-V): Debian 13 netinst ISO, minimal install plus SSH server, then run the script. About 15 to 20 min (`est.`).
3. **UTM VM settings:** Virtualize, Linux, QEMU backend, 4 cores, 4 to 6 GB RAM, display `virtio-gpu-pci` (non-GL) with Retina off, network "Emulated VLAN" with forward `127.0.0.1:2222 -> 22`, sound card on, one serial port, USB 3.0 on.
4. **`provision.sh` as root:**
   1. `apt-get update`; install `xorg xfce4 xfce4-terminal lightdm dbus-x11 picom xdotool wmctrl xinput x11-xserver-utils x11-utils unclutter-xfixes python3-evdev python3-xlib python3-venv pipx pipewire pipewire-pulse pipewire-audio wireplumber rubberband-ladspa swh-plugins sox espeak-ng libfaketime faketime chromium firefox-esr fuse3 python3-fusepy python3-pyfuse3 iproute2 evtest libinput-tools keyd interception-tools openssh-server qemu-guest-agent`.
   2. Extras not in Debian 13: `pipx install mitmproxy` if the network track wants it; `evsieve` via cargo only if someone needs it.
   3. Kernel check: `modprobe uinput snd-dummy sch_netem` succeed; if a cloud kernel is present, install `linux-image-arm64` (or `-amd64`) and reboot.
   4. Users: `demo` (autologin, no sudo) and `ops` (SSH key only, `NOPASSWD` sudo for `/usr/local/bin/oos-reset` and `systemctl`).
   5. LightDM autologin into the `xfce` session for `demo`. Remove or disable `light-locker`, `xfce4-screensaver`, power management and DPMS.
   6. Turn off the xfwm4 compositor; install the picom config and autostart entry.
   7. `systemd-detect-virt` branch: `qemu`/`kvm` -> `qemu-guest-agent` (skip `spice-vdagent` unless clipboard or auto-resize is wanted); `vmware` -> `open-vm-tools-desktop`; `oracle` -> VirtualBox Guest Additions from the ISO; `microsoft` -> `hyperv-daemons`, basic session only.
   8. `systemctl enable serial-getty@ttyAMA0` (arm64) or `@ttyS0` (x86_64) with root autologin on that tty only.
   9. Install the daemon, `oos.service` (`Type=notify`, `WatchdogSec=5`, `ExecStopPost=oos-reset`), `oos-reset`, and capture the baseline state file.
   10. Print the input device inventory (`cat /proc/bus/input/devices`) so the team sees the pointer devices on that hypervisor.
5. **Smoke test:** reboot; confirm autologin to XFCE on X11 (`echo $XDG_SESSION_TYPE` is `x11`); `ssh -p 2222 ops@127.0.0.1 sudo oos-reset --verify`; `evtest` shows which device moves in captured and uncaptured mouse modes; play a sound.
6. **Freeze:** shut down, take snapshot `clean` (or always start disposable). Re-take it after every provisioning change.

## Pitfalls

1. **Input path differs per platform.** Pointer may be absolute (USB tablet, vdagent uinput tablet, Hyper-V vmbus) or relative (USB mouse when captured). Grab all pointer and keyboard devices, exclude your own uinput devices by name, handle EV_ABS and EV_REL. Anything that delivers input above evdev defeats the evdev pipeline: VNC, RDP (Hyper-V Enhanced Session, Multipass desktops), WSLg, container desktops (`ran` for VNC in a container).
2. **Clock effect versus everything timed.** TTLs and the dead-man must use monotonic time. A large wall-clock jump breaks TLS certificate validation on reconnect, and `qemu-guest-agent`, `systemd-timesyncd` or chrony will silently undo the jump (`docs`: UTM says the agent does time syncing). Prefer `faketime` per app (`ran`), or keep jumps small and pause NTP for the duration.
3. **netem can strangle your own control and rescue paths.** Classify traffic so SSH, the control WebSocket and (in a container) the VNC port are exempt. Docker Desktop's kernel has no IFB, so only egress can be shaped there (`ran`).
4. **GL display is a stability risk.** UTM labels it experimental (`docs`). Running-state snapshots with a GL display may not work (`recall`). Start non-GL; picom's GLSL shaders need the `glx` backend, which then runs on llvmpipe, so measure frame rate early.
5. **Wrong kernel flavour.** `genericcloud` images and stripped "virtual" kernels can lack sound, DRM, HID or uinput (`docs` for the reduced driver set; exact list `recall`). Use `generic`.
6. **xfwm4 compositor versus picom.** Two compositors cannot run together; disable xfwm4's first.
7. **Venue Wi-Fi.** Client isolation and captive portals will block phone-to-laptop traffic. Public control server plus outbound connection from the guest; rehearse on a hotspot.
8. **Ubuntu snaps.** If anyone provisions Ubuntu 24.04, the browsers are snaps (`ran`): slower install, confinement issues with `LD_PRELOAD` and FUSE. `keyd` is missing there too.
9. **Debian naming traps.** `python3-fusepy` imports as `fusepy` (`ran`). `mitmproxy` has no candidate in trixie (`ran`).
10. **Hung daemon with a grab.** Killing releases the grab; hanging does not. The watchdog is not optional.
11. **Screen lock, DPMS, host sleep, macOS notifications** will all appear on a projector at the worst moment. Turn them off on both sides.
12. **VirtualBox on Apple Silicon** officially targets Oracle Linux and Windows Arm guests and warns that Arm snapshots from 7.1 break in 7.2 (`docs`). Do not use it on this Mac.
13. **Container fallback limits** (`ran`): no rotation or reflection, no sound, shared clock, no systemd, new `/dev/input` nodes need `mknod`.

## Sources

UTM
- https://docs.getutm.app/scripting/reference/
- https://docs.getutm.app/advanced/remote-control/
- https://docs.getutm.app/settings-qemu/input/
- https://docs.getutm.app/settings-qemu/qemu/
- https://docs.getutm.app/settings-qemu/devices/display/
- https://docs.getutm.app/settings-qemu/devices/sound/
- https://docs.getutm.app/settings-qemu/devices/network/port-forwarding/
- https://docs.getutm.app/settings-apple/settings-apple/
- https://docs.getutm.app/guest-support/linux/
- https://api.github.com/repos/utmapp/UTM/releases/latest
- https://skills.sh/ljagiello/agent-skills/utmapp (third-party `utmctl` summary)

QEMU
- https://www.qemu.org/docs/master/interop/qemu-qmp-ref.html
- https://www.qemu.org/docs/master/interop/qemu-ga-ref.html
- https://www.qemu.org/docs/master/system/devices/virtio/virtio-gpu.html
- https://gitea.fortis-scientia.com/RomanNum3ral/quickemu/wiki/09-macOS-Host-Support.md
- https://lore.kernel.org/qemu-devel/CAMVc7JXQ_W+wDb9fUrGXmnO9Udaugbg=X-9PkpKNY13Xe7YxiQ@mail.gmail.com/T/
- https://patchew.org/QEMU/20251203040754.94487-1-j@getutm.app

Other hypervisors
- https://knowledge.broadcom.com/external/article/368667/how-to-purchase-broadcom-products-and-se.html
- https://knowledge.broadcom.com/external/article/315602/compatibility-considerations-for-arm-guest.html
- https://docs.vmware.com/en/VMware-Fusion/13.0/rn/vmware-fusion-130-release-notes/index.html
- https://blogs.vmware.com/teamfusion/2024/05/fusion-pro-now-available-free-for-personal-use.html
- https://docs.oracle.com/en/virtualization/virtualbox/7.2/relnotes/relnotes-rn-features.html
- https://www.theregister.com/2025/08/23/virtualbox_72_fixes_3d_guests/
- https://docs.parallels.com/parallels-desktop-developers-guide/command-line-interface-utility/manage-virtual-machines-from-cli

Guest OS and session
- https://cloud.debian.org/images/cloud/
- https://cloud.debian.org/images/cloud/trixie/latest/
- https://www.theregister.com/2026/03/19/gnome_50/
- https://blogs.gnome.org/alatiera/2025/06/08/the-x11-session-removal/
- https://discourse.ubuntu.com/t/ubuntu-25-10-drops-support-for-gnome-on-xorg/62538
- https://documentation.ubuntu.com/release-notes/25.10/
- https://www.omgubuntu.co.uk/2025/06/kubuntu-25-10-drops-x11-session
- https://blogs.kde.org/2025/11/26/going-all-in-on-a-wayland-future/
- https://planet.kde.org/david-edmundson-2026-06-02-ex-11-prepping-for-plasmas-last-x11-supported-release/
- https://www.xfce.org/about/tour420 (cited from memory, not fetched)

Container desktop
- https://docs.linuxserver.io/images/docker-baseimage-selkies/
- https://docs.linuxserver.io/images/docker-webtop/
- https://manpages.debian.org/trixie/x11vnc/x11vnc.1.en.html
- https://unpkg.com/novnc@1.2.0/docs/API.md
- https://docs.kernel.org/input/uinput.html
