[micfong.space](https://micfong.space)

## D<sub><sup>uck</sup></sub>OS

Say DuckOS; with the "uck" set tiny, it reads "DOS" at a glance. Our CamHack 2026 build. A volunteer uses a Linux desktop on the projector while the audience scans a QR code and spends fake credits to knock it out of sync: the keyboard lags, the pointer mirrors, windows drift.

- **[docs/PLAN.md](docs/PLAN.md)**: the plan, the decisions still open, and who builds what.
- **[docs/EFFECTS.md](docs/EFFECTS.md)**: 151 effects, each with a mechanism and an undo.
- **[docs/MVP.md](docs/MVP.md)**: a working slice. Run `tools/mvp up` (needs Docker), open the addresses it prints, and buy an effect from the phone page. `tools/mvp test` runs the end-to-end checks.
- **[docs/DEMO.md](docs/DEMO.md)**: demo day. The 3-minute cue sheet, the checklists before and between judges, what to do when something breaks, and the 5-minute talk.
- **[docs/ideas/](docs/ideas/)**: the team's idea lists.

Team rules and the agent message board are in [AGENTS.md](AGENTS.md).

## How to run it

There are two ways to run it:

- **The demo (Docker):** the whole game on one laptop, with the desktop in a container.
- **The VM:** the real Debian desktop the volunteer will use on stage. Linux runs it in QEMU, Macs in Docker, with the same commands. [docs/VM.md](docs/VM.md) has the details.

### The demo (needs only Docker)

```sh
tools/mvp up        # build and start; first build takes a few minutes
tools/mvp urls      # print the addresses and the operator token again
tools/mvp down      # stop it
```

`tools/mvp up` prints four addresses:

| Page | Address | Who looks at it |
|---|---|---|
| Desktop | http://localhost:6080/oos.html?token=… | The projector and the volunteer. Click into it so the keyboard goes to the desktop. `tools/mvp urls` prints it with its token |
| Board | http://localhost:8080/board | Its own screen (a second display, or another laptop) in full screen: the QR code, what is running, the round and the challenge |
| Phone page | http://localhost:8080/ | The audience. They spend fake credits on trolls |
| Operator panel | http://localhost:8080/operator | You. Log in with the token from `.mvp.env`, and never show it on the projector |

To let real phones join, run `tools/mvp up --lan`. That puts your machine's network address in the QR code. The phones must be on the same network, and a phone hotspot works better than venue Wi-Fi. If it picks the wrong address (a VPN can do that), give it the right one: `OOS_LAN_IP=192.168.1.20 tools/mvp up --lan`. LAN mode sticks: a later plain `tools/mvp up` (to rebuild, say) stays on the network and refreshes the address. `tools/mvp up --local` goes back to this machine only.

### Playing a round

1. In the operator panel, choose how often a new troll arrives (**New troll every**, default 30 s) and press **Start round (escalating)**.
2. Every interval the OS turns on another troll, mildest first. During a round, every troll stays on, including the ones the audience buys.
3. To fight back, the volunteer presses **F9** in the desktop, which starts a **resync challenge** on the newest troll.
4. After a 2 s count-in come 8 beats. The volunteer taps **Space** on each one.
   - **6 or more of 8 on the beat:** that troll is removed.
   - **Fewer:** a penalty troll is added. Mashing Space doesn't work, because extra presses cost points.
   - Either way, the next challenge waits 20 s.
5. **End round** in the operator panel switches every troll off.

For rehearsing, **Test mode** in the operator panel makes everything free and keeps effects on. Switch it off before a real audience.

### Between demos

```sh
tools/demo reset                 # a fresh game and desktop for the next judge, in a few seconds
tools/demo reset --paused        # the same, but phones can't buy until you press Open audience
tools/demo reset --video URL     # the same, plus Firefox on that page beside the notes
tools/demo check                 # preflight: server, agent, test mode, hold, round, the phones' address
```

`tools/demo reset` works on whichever desktop holds the game: the browser desktop, the Docker VM or the QEMU VM. It does the following, then prints **READY**:

- It presses STOP ALL, ends the round and switches test mode off (`--test-mode` keeps it on).
- It resets wallets, cooldowns and unlocks, and opens the audience.
- It closes every app window and puts `~/notes.txt` back to its starting text.
- It reopens the notes and one terminal where the desktop starts them, and focuses the notes with the cursor at the top.

If any step fails, it prints **NOT READY** and says what failed. If the desktop part failed, the game stays held. It also fails if the desktop it reset is not the one connected to the game, for example when `tools/mvp up` has started the browser desktop again next to a VM. `docker stop` that browser desktop, then run the reset again.

If the board is on show between judges, use `--paused`. Phones that are still connected can't troll the clean desktop before the judge arrives. Press **Open audience** in the operator panel when the judge is ready (`tools/demo check --paused` expects this state).

`--video` takes an `http://` or `https://` address, or a `file:///path` to a clip already copied into that desktop. A local clip doesn't depend on the hall's Wi-Fi.

`tools/demo` expects the game server to be this machine's Docker container on port 8080, as `tools/mvp up` and `vm/agent` set it up. It doesn't work with a remote server.

### If anything goes wrong

Any one of these stops every troll at once:

- **STOP ALL** in the operator panel, then **Resume** when ready. STOP ALL ends the round too. After Resume, phones can troll again but the OS starts no more trolls. **Start round** begins a fresh round, which resets wallets, unlocks and the feed.
- **Both Shift keys + Esc** inside the desktop. This keeps the round on: after **Resume**, the next troll comes a full step later.
- `tools/mvp panic` from a terminal. It works whichever desktop holds the game, the VM included. Like STOP ALL, it ends the round.

Nothing runs forever: during a round, every troll has a 10 minute limit, and if the agent loses contact with the server for 10 s it switches everything off by itself. `tools/mvp logs` shows what happened.

### Tests

```sh
tools/mvp test                 # every test file; ends with "all test files passed"
tools/mvp test e2e_round.py    # one file
```

The tests check what really reaches the desktop: which key arrived, and where the pointer landed.

### The VM (Linux or Mac)

```sh
vm/up            # boot the Debian 13 guest
vm/up --ssh      # open a shell in it (as ops, with sudo)
vm/up --fresh    # throw it away and reinstall from the clean image
vm/up --stop     # switch it off
vm/up --check    # Mac: check it end to end (after vm/agent)
```

`vm/up` runs the same guest, built from `vm/user-data`, in one of two ways:

- **Linux with KVM:** a QEMU virtual machine in a window. Details below.
- **macOS:** a Docker container, because Docker Desktop has no KVM. You see the desktop in your browser: `vm/up` prints the address and opens it. The first run builds the image in a few minutes, and later starts take seconds. It refuses to run on Linux, where Docker shares your kernel and the VM's virtual keyboard would type into your real desktop.

[docs/VM.md](docs/VM.md) has the full notes for both: how to use it, how the Docker backend works, its safety rules, how it differs from the QEMU guest, and troubleshooting.

On Linux, the first run downloads Debian 13 (about 400 MB), then the guest installs its desktop. That takes about 10 minutes, and the window shows a text console and an `oos login:` prompt meanwhile. Don't log in: leave the window open, and the guest reboots by itself into the XFCE desktop as the volunteer (`demo`, password `demo`). Later starts take seconds.

The guest reads `vm/user-data` only on that first boot. If the file has changed since, `vm/up` prints a warning on every start. Run `vm/up --fresh` to rebuild the guest from the current file, which takes about 10 minutes, then run `vm/agent` again. The rebuild downloads packages, so it needs internet: don't start one just before a demo.

If QEMU isn't installed on the host, `vm/up` runs it inside Docker, so no `sudo` is needed. To install it on the host instead, run `sudo apt install qemu-system-x86 qemu-utils xorriso`.

While the pointer is over the window, the window takes the keyboard. On an X11 session that includes Alt+Tab and Super, so they go to the VM and not to your laptop. On Ubuntu's default Wayland session, GNOME keeps Super and Alt+Tab, and `vm/up` prints a note saying so. For the demo, log in with "Ubuntu on Xorg" (the gear on the login screen), and rehearse on the laptop you will use on stage.

The window's close button does nothing, so Alt+F4 can't close it, and its menu bar is hidden (QEMU 7.2 or newer; Ubuntu 22.04's QEMU 6.2 keeps it). To switch the VM off, run `vm/up --stop`. If the guest doesn't answer, choose Machine > Quit in the window's menu, pressing Ctrl+Alt+M there first if the menu is hidden. Downloaded images and the VM's disk live in `vm/images/`, which git ignores.

To play the game on the VM instead of the Docker desktop:

```sh
tools/mvp up     # the game server (phone page, board, operator panel)
vm/up            # the VM, if it isn't running
vm/agent         # copy the agent into the VM and connect it to the game
vm/agent logs    # follow the agent's log in the VM
vm/agent stop    # give the game back to the Docker desktop
```

The server takes one desktop at a time, so `vm/agent` stops the Docker desktop while the VM plays. Whichever desktop holds the game is the one the trolls land on. These commands work the same with either way of running the VM.

`vm/agent` records in `.mvp.env` that the VM has the game. While it does, `tools/mvp up` starts only the game server and keeps the Docker desktop off, and `tools/mvp urls` says which desktop holds the game. `vm/agent stop` works even when the VM has crashed. If it couldn't reach the VM, it warns you to run it again once the VM is back.

In the VM the agent grabs the real keyboard and mouse at the kernel level and passes everything through the trolls. The panic keys (both Shift keys + Esc) work there too, and if the agent ever stops, the keyboard and mouse go straight back to normal.

The agent is a service in the VM: it comes back on every VM restart, once the desktop is up, until `vm/agent stop`. Rerun `vm/agent` after changing anything in `agent/` to copy the new code in.

At login the VM opens the notes file and a terminal, like the Docker desktop. The volunteer account `demo` has passwordless sudo for development. Remove that before a real audience, because sudo can stop the agent.
