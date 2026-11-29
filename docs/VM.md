# The VM: running the stage desktop on any laptop

The VM is the Debian 13 desktop the volunteer uses on stage. It is the real thing the trolls are built for: the agent runs in it as root and grabs the keyboard and mouse at the kernel level (`agent/oos_agent/evdevpipe.py`, `--evdev`), not through VNC like the browser desktop.

There is one guest and one set of commands, with two ways underneath to run it:

| Your machine | What `vm/up` runs | You see the desktop in |
|---|---|---|
| **Linux** with KVM | a QEMU virtual machine | a QEMU window |
| **macOS** (Apple Silicon or Intel) | a Docker container | your browser |
| Windows with Docker Desktop | the Docker container (untested) | your browser |

`vm/up` picks the backend by itself. Both are built from the same file, [`vm/user-data`](../vm/user-data): its packages, users, autostart files and setup commands. A package added there (Firefox for #30, say) lands in both.

Macs can't run the QEMU guest because Docker Desktop has no KVM: QEMU would emulate the CPU in software, far too slowly. The Docker backend gives the Mac the same guest and the same kernel input path, in a container.

## Quick start

On a Mac, with Docker Desktop running, from the repo root:

```sh
tools/mvp up      # the game server (phone page, board, operator panel) and the browser desktop
vm/up             # build and start the VM: first time about 2-5 minutes, then seconds
vm/agent          # give the game to the VM (this stops the browser desktop)
```

`vm/up` prints two addresses and opens the first in your browser:

| Address | What it is |
|---|---|
| `http://localhost:6081/oos.html?token=…` | the VM's desktop, with its sound. Click into it so your keyboard goes to the VM: that click also starts the sound |
| `http://localhost:8080/board` | the board, full screen on its own display. It no longer shows the desktop (the old `?desktop=` stage view is gone): the desktop has its own address, above |

Now buy a troll on the phone page (`http://localhost:8080/`), or fire one from the operator panel, and watch the VM's desktop.

On Linux the commands are the same. `vm/up` opens a QEMU window instead, and the first run downloads Debian and installs the desktop, which takes about 10 minutes (see the README).

To check that everything works:

```sh
vm/up --check     # Docker backend: about a minute, ends with "all VM checks passed (n/n)"
```

It types and moves the pointer through the same path a browser uses, and reads back what arrived. It checks the agent's kernel grab, key lag, off-by-one keys, Shift handling, a burst of fast typing, the mirrored pointer, that a hidden pointer stays hidden, the sound as the desktop page gets it (48 kHz stereo at the full rate, a click played in the VM arriving within a few tens of ms and, if the agent has `audio.lag`, arriving that much later while it is on), that all the trolls start, the panic keys, and that input carries on when the agent stops. It first waits for a freshly started desktop to finish opening its apps. If anything fails, the last line names it.

Keep your mouse off the VM's browser tab while it runs, or close the tab: the tab's mouse reaches the VM too, and moving it can fail the pointer checks. The check warns you when a tab is connected. An open tab also plays the check's test clicks, which are loud: turn the volume down.

## Commands

| Command | What it does |
|---|---|
| `vm/up` | Start the VM, building the image if needed, and print its addresses. If it's already running, just print them |
| `vm/up --stop` | Switch it off. `vm/up` brings it back as it was. (QEMU: the window's close button does nothing, so Alt+F4 can't switch the VM off. Use this, or Machine > Quit in the window's menu, pressing Ctrl+Alt+M there first if the menu is hidden) |
| `vm/up --fresh` | Throw this VM away and start a clean one from `vm/user-data`. Run `vm/agent` again afterwards |
| `vm/up --ssh` | A shell in the VM as `ops`, with passwordless sudo. `vm/up --ssh <command>` runs one command |
| `vm/up --check` | The end-to-end check above (Docker backend; run `vm/agent` first) |
| `vm/agent` | Copy `agent/` into the VM, run it as a service, and give it the game |
| `vm/agent logs` | Follow the agent's log in the VM |
| `vm/agent stop` | Stop the VM's agent and give the game back to the browser desktop. Works even when the VM is down |

The game server takes one desktop at a time. Whichever holds the game is where the trolls land, and `vm/agent` and `vm/agent stop` switch between the two. `vm/agent` records `OOS_GAME=vm` in `.mvp.env` and `vm/agent stop` removes it. While it is there, `tools/mvp up` starts only the game server, `tools/mvp urls` says the VM holds the game, and `tools/mvp panic` resets the VM's agent.

## Hearing the VM (Docker backend)

The container has no sound card, so the VM's sound plays in the desktop page instead: whatever an app in the VM plays (a video in Firefox, say) comes out of the browser showing the desktop. The QEMU guest plays through QEMU's own sound card instead.

- **Click once into the desktop.** Browsers start a page's sound only after a click or key press in it. The click you make to give the VM your keyboard does it. If another page embeds the desktop in a frame, the click must land inside the frame.
- **The page you last clicked into plays it.** Two pages playing would echo, so a click or key press in a desktop page takes the sound, and any other desktop page in the same browser goes quiet until you click into it. That covers the tab `vm/up` opens plus a kiosk window of your own. In a browser that allows sound without a click, a page that starts by itself plays only while no clicked page is playing, so the tab `vm/up` opens after a restart doesn't silence the one on stage. Pages in different browsers, or one at `localhost` and one at the network address, can't tell each other: add `&audio=off` to the address of the extra one. `OOS_VM_NO_OPEN=1 vm/up` stops `vm/up` opening a tab at all.
- **A page that hasn't been clicked takes nothing.** It connects to the sound only while it plays.
- **It is about 120-150 ms behind the VM** (an 80 ms buffer absorbs network and page hiccups). `&audio-ms=40` lowers that to about 90 ms, with more risk of dropouts.
- **Audio trolls are heard.** The page hears the VM's speakers after any troll's delay, so `audio.lag` makes the sound trail the picture in the page too.
- **Project the `localhost` address.** `vm/up` prints and opens the desktop at `localhost` even after `tools/mvp up --lan`. Only `localhost` is a "secure context", where the page plays with an AudioWorklet. At the network address (the "Other devices" line), the browser uses an older player, ScriptProcessor. It is about 10-20 ms slower and stutters when the page is busy drawing the desktop. (`tools/mvp urls` prints the network address after `--lan`; on the machine that shows the desktop, use `localhost` instead.)
- **It mends itself.** If the sound's connection drops or stalls (nothing arrives for 2.5 s), the page connects again by itself within a few seconds, without a reload.
- To see what the page's player is doing, run `await oosAudio.stats()` in the browser console: `state` should be `running` and `fillMs` near 80.

`vm/up --check` checks the sound as the page receives it. To also play it in a real (headless) Firefox, run `docker exec oos-vm-docker python3 /opt/oos/tests/test_vm_sound.py` after a `vm/up --check` (which copies the tests in).

## Working on effects against the VM

1. Edit your effect under `agent/` as usual.
2. Run `vm/agent`. It copies the new code in and restarts the agent, in about 5 seconds.
3. Fire the effect from the operator panel, or `tools/mvp fire <effect>` (that one needs the browser desktop running, so use the operator panel while the VM has the game).
4. `vm/agent logs` shows what the agent did and any traceback.

Useful extras on the Docker backend:

```sh
docker exec oos-vm-docker sh -c 'DISPLAY=:0 XAUTHORITY=/home/demo/.Xauthority import -window root png:-' > vm.png   # screenshot
vm/up --ssh                          # look around as ops; sudo works
docker exec oos-vm-docker ls /var/log # Xorg.0.log, oos-agent.log, oos-session.log, oos-vnc-hw.log, oos-audio.log, ...
```

The agent runs as root with `DISPLAY=:0` and `XAUTHORITY=/home/demo/.Xauthority`, exactly as in the QEMU guest. So effects that need the desktop user (the terminal effects, say) behave the same in both.

The browser desktop stays the development harness for `tools/mvp test`. Keep your effects working in both: the browser desktop is the fallback on the day.

## How the Docker backend works

```
browser (noVNC) ──websocket──▶ websockify :6080 (token) ──▶ oos-vnc-hw :5901
                                                              │  picture: passed through from the VNC server
                                                              │  keys and pointer: written to two uinput devices,
                                                              ▼  "oos-vm-keyboard" and "oos-vm-tablet" (QEMU's usb-kbd/usb-tablet)
                                                         the kernel ──▶ the agent's grab ──▶ trolls ──▶ "oos-keyboard"/"oos-pointer"
                                                                                                          │
              X0tigervnc :5900 (copies the screen, takes no input) ◀── Xorg :0 (dummy screen) ◀── udev ◀──┘

apps in the VM ──▶ PipeWire, default output "speakers" (a null sink) ──monitor──▶ oos-audio-stream :5903
                   (an audio troll's delay sits in front of it)                   │  raw 48 kHz stereo PCM
browser: oos-audio.js in the desktop page ◀──websocket── websockify :6080 ("<token>-audio") ◀──┘
```

- **Xorg** runs on a dummy 1280x720 screen and takes its input from the kernel through udev, as the VM's Xorg does. When the agent restarts and makes new devices, Xorg picks them up.
- **oos-vnc-hw** ([`vm/docker/oos-vnc-hw`](../vm/docker/oos-vnc-hw)) stands in for QEMU's virtual keyboard and tablet. It turns the browser's keys back into US-layout keycodes. If the browser sends a shifted character (`A`, `(`) without a Shift press, it adds one. It paces events like a polled USB device, so a burst of typing never overflows the kernel's buffers.
- **The VNC server** only copies the screen. Its own input, clipboard and resize are switched off, so the only way in is the kernel path.
- **The agent** grabs both devices. If it stops, the kernel releases them and the keyboard and pointer reach Xorg directly, as in the VM.
- **The sound** stands in for QEMU's sound card. [`oos-audio`](../vm/docker/oos-audio) runs PipeWire, WirePlumber and pipewire-pulse as `demo`, as systemd's user units do in the VM, with a null sink called "speakers" as the default output ([`oos-speakers.conf`](../vm/docker/oos-speakers.conf)). [`oos-audio-stream`](../vm/docker/oos-audio-stream) records the speakers and sends the raw sound to every page that connects. Its recording is pinned to the speakers, so an audio troll's delay, which WirePlumber puts in front of them, is heard. [`oos-audio.js`](../vm/docker/oos-audio.js), added to the desktop page when the image is built, plays it. If any part dies, `oos-audio` restarts them all and the page reconnects by itself.
- **oos-vm-init** ([`vm/docker/oos-vm-init`](../vm/docker/oos-vm-init)) is the container's "boot". It mounts devtmpfs so new devices get nodes, then starts udev, Xorg, the sound, the XFCE session as `demo` with its autostart apps, the VNC side, and a supervisor that keeps the agent running while `vm/agent` has it on.

The image is built from [`vm/docker/Dockerfile`](../vm/docker/Dockerfile), and [`vm/docker/apply-user-data`](../vm/docker/apply-user-data) applies `vm/user-data` at build time. If you change either, `vm/up` rebuilds the image and tells you to run `vm/up --fresh`, which makes a new VM from it.

## Safety

- **It refuses to run on Linux with Docker Engine.** Input devices belong to the kernel, not to a container. Where Docker shares your machine's kernel, the VM's virtual keyboard and mouse, and the trolls on them, would act on your real desktop. On macOS, and with Docker Desktop anywhere, containers run in Docker's own Linux VM, so they only reach that VM. Linux uses the QEMU guest, which has a kernel of its own.
- **Not `--privileged`.** The container gets two capabilities: `CAP_SYS_ADMIN` to mount devtmpfs, and `CAP_NET_ADMIN` so udev can tell Xorg about new devices. It can open only input devices and `/dev/uinput`.
- **Token-gated.** The desktop is on `127.0.0.1:6081` and needs the desktop token from `.mvp.env`, like the browser desktop. Its sound needs the same token (the page asks for `<token>-audio`). After `tools/mvp up --lan`, `vm/up --fresh` publishes it on the network, still behind the token.
- **Only one VM at a time.** A second container doing the same would grab the first one's devices. `vm/up` always uses the name `oos-vm-docker`.
- The panic keys (both Shift keys + Esc), STOP ALL in the operator panel and the dead-man all work as in the QEMU guest. The added Shift is always Left Shift, so typing can never press the panic chord by accident.

## Same as the QEMU guest, and different

| | QEMU guest (Linux) | Docker backend (Mac) |
|---|---|---|
| Debian 13, XFCE, `demo` autologin, notes and terminal at login | yes | yes |
| Packages, users and files from `vm/user-data` | cloud-init at first boot | applied at image build |
| Agent: root, `--evdev`, kernel grab, survives restarts until `vm/agent stop` | systemd service | supervised by `oos-vm-init` |
| Display | QEMU window, modesetting GPU | browser via noVNC, dummy screen |
| Keyboard and pointer | QEMU's USB keyboard and tablet | uinput keyboard and tablet fed from the browser |
| Login manager, systemd | LightDM, systemd | none (`oos-vm-init` starts the session and its services) |
| Sound | PipeWire on QEMU's sound card, heard from the QEMU window | PipeWire on a null sink, heard in the desktop page (click into it once); about 120-150 ms behind |
| CPU architecture | x86-64 | arm64 on Apple Silicon |
| Reaches the game server at | `10.0.2.2:8080` | `host.docker.internal:8080` |

So test anything that depends on systemd, LightDM, a real sound card or x86 on the QEMU guest.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Docker isn't running` | Start Docker Desktop and wait for it to say it's running |
| `start the game server first` | `tools/mvp up` once. The desktop token lives in `.mvp.env` |
| The page says "Connecting to the desktop…" forever | Use the full address `vm/up` prints, with `?token=`. Check `docker ps` shows `oos-vm-docker` |
| Port 6081 is taken | `OOS_VM_PORT=6091 vm/up --fresh`. The VM keeps that port, and later `vm/up` runs print it |
| `vm/user-data or vm/docker/ changed` | `vm/up --fresh`, then `vm/agent` |
| QEMU: `WARNING: vm/user-data has changed since this guest was made` | The guest reads `vm/user-data` only on its first boot. `vm/up --fresh` (about 10 minutes, needs internet, so not just before a demo), then `vm/agent` |
| Trolls don't show up on the VM | `vm/agent` (the browser desktop may hold the game), then `vm/agent logs`: it should say `grabbed … oos-vm-keyboard`, `grabbed … oos-vm-tablet` and `connected` |
| No sound from the VM | Click once into the desktop page: browsers start sound only after a click there. Still nothing: reload the page (the desktop page asks whether to leave; confirm) and click again. A VM made before the sound was added needs `vm/up --fresh` (then `vm/agent`). Then `await oosAudio.stats()` in the browser console (`state` should be `running`), and `docker exec oos-vm-docker tail /var/log/oos-audio.log` |
| The sound echoes | Two desktop pages play it: they are in different browsers, or one is at `localhost` and one at the network address, so they can't hand the sound to each other. Close one, or add `&audio=off` to its address |
| A character doesn't arrive | The VM has a US layout. Each character you type is sent as the US key that makes it, so anything a US keyboard has arrives as typed. Characters it lacks (Option-key symbols, accents) are dropped, and `£` arrives as `#` |
| `refusing: this Docker shares this machine's kernel` | You're on Linux: use the QEMU guest (`vm/up` with KVM) |
| Anything else | `docker logs oos-vm-docker`, and the logs in `/var/log/` in the container |

## Known gaps

- **US keyboard layout only.** Characters a US keyboard lacks, such as Mac Option-key symbols, are ignored.
- **After the agent restarts, the first pointer move can jump to an edge** until the hand has moved on both axes. The agent learns the tablet's position only from changes. This happens in the QEMU guest too, and the fix belongs in `evdevpipe.py`.
- **Windows is untested.** Docker Desktop's WSL 2 kernel needs uinput for the Docker backend to work.
- **The page's sound is tested only in headless browsers inside the container:** Firefox ESR 153 (`test_vm_sound.py`: both players, two pages handing the sound over, a stalled connection, a page in another origin's frame) and, once by hand, Chromium 156 (the same, without the frame). Safari, and real speakers on a Mac, are untested. Before a demo, open the desktop in the browser you will present with, click into it, play something in the VM, and check `await oosAudio.stats()` there.
