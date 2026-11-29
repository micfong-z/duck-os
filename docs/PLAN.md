# DuckOS: project plan

CamHack 2026, theme "OUT OF SYNC". Name: DuckOS, with "uck" set tiny so it reads DOS.

A volunteer sits at a Linux desktop on the projector and tries to do simple things: type a sentence, move a file, clap along to a video. The audience scans a QR code and spends fake credits to knock parts of that desktop out of sync, the way a stream audience triggers donation alerts. The keyboard lags, the pointer mirrors, the sound trails the picture, the terminal answers the previous command. Everything runs inside our own virtual machine, every effect switches itself off after a few seconds, and an operator can stop all of it from another device.

**Verdict: feasible.** The research found 151 distinct, reversible effects ([EFFECTS.md](EFFECTS.md)), most of them an hour or less each once five shared pieces exist. The parts that carry real risk are not the effects. They are the venue network, the kill switch, and whether the pointer effects are visible at all on the hypervisor we pick. Those three get tested first.

## Decisions for the lead

| # | Decision | Recommendation | Why | Needed by |
|---|---|---|---|---|
| 1 | Demo machine and hypervisor | The Mac, with UTM 5 using its QEMU backend (`brew install --cask utm`, 305 MB) | Port forwarding, guest command execution and running-state snapshots exist only on that backend ([platform notes](research/platform.md)). Nothing is installed yet. | First hour |
| 2 | Guest | Debian 13 arm64, Xorg, XFCE 4.20, PipeWire | Real `chromium` and `firefox-esr` packages, `keyd`, newer picom and PipeWire. Ubuntu 24.04 ships both browsers as snaps and lacks `keyd` (checked with `apt-cache policy` in containers). | First hour |
| 3 | Control server language and host | Cloudflare Worker plus one Durable Object, TypeScript | Free plan allows 100,000 requests a day and documents no connection cap; Firebase, Pusher and Supabase free tiers stop at 100 to 200 connections ([control notes](research/control.md)). The alternative is one Python process on Fly.io, which keeps the team in one language but needs a card. | Hour 2 |
| 4 | Game design | Build in layers: operator-only, then individual purchases, then crowdfunded pools with Team Chaos and Team Sync | Individual purchases work for a judging table but with 300 phones most buyers never see theirs land. Each layer is demo-able alone. | Hour 2 |
| 5 | Short domain | Buy one (a few pounds) and put it on Cloudflare | A shorter URL makes a sparser QR code, and a named tunnel fallback needs a domain. | Before the first venue test |
| 6 | Fake delete only | Yes | The `rm -rf` gag prints real-looking output and hides the demo folder behind an overlay for 10 seconds. A real delete adds nothing the audience can see and a shared folder would make it a host delete. | Now |
| 7 | Who owns what | Decided in part: kkabir-b has Effects 1 and m-wkr has Effects 2 ([the split](#the-split)). The remote and admin seats are open | The VM and the kill switch sit in the open admin seat | As soon as possible |
| 8 | Name | Open | | Before the slides |

## How it works

```mermaid
flowchart LR
  P["Phones<br/>join by QR"] <-->|WSS| S
  O["Operator panel<br/>on a second device"] <-->|WSS| S
  B["Board page<br/>QR, timers, alerts"] <-->|WSS| S
  S[("Control server<br/>credits, pools, caps")]
  subgraph VM["Linux VM on the demo laptop"]
    A["Agent (root)<br/>allow-list, clamps, time limits, dead-man"]
    H["Session helper (desktop user)<br/>audio, clipboard, notifications, X"]
    A --> H
  end
  A -->|"dials out: WSS"| S
  K["Host-side panic<br/>SSH, guest agent, snapshot"] -.-> A
```

Three parts, three owners, one contract between them.

**The agent** runs in the guest and owns the only allow-list that matters. A command from the server is an effect id plus a few numbers. The agent looks the id up in its own code, clamps the numbers to that effect's range, and starts a timer on the monotonic clock. When the timer ends the effect is undone, whether or not the server is still there. If no frame arrives from the server for 10 seconds, everything is undone. A fully compromised server can do no more than the operator panel can: switch on listed effects, within bounds, for at most 60 seconds each.

**The control server** holds the game: who has how many credits, which pools are filling, what is on cooldown, how many effects may run at once. Phones never send numbers that reach the guest and never send text that reaches the projector. They send an effect id and an amount.

**The pages** are three static files with no build step: the phone page, the board for the projector, and the operator panel.

The agent needs two processes in the guest. A root daemon handles input devices, network shaping and process freezing. Audio, the clipboard, notifications and XFCE settings live in the desktop user's session, so a helper running as that user does those ([audio notes](research/audio-time-network.md)).

### Five shared pieces unlock most of the catalogue

| Piece | What it is | Effects it unlocks |
|---|---|---|
| Input pipeline | Grab the real keyboard and mouse (`EVIOCGRAB`), pass events through a chain of stages, re-emit them through `/dev/uinput` | 32 of the 34 input effects: lag, stale clicks, mirrored axes, drunk cursor, layout drift |
| Overlay layer | Small click-through X11 windows drawn above everything | Screen freeze, half-frozen screen, fake lagging cursor, fake alerts, subtitles |
| Session helper | A process in the desktop session with PipeWire, D-Bus and X access | Audio lag, pitch shift, late narrator, off-by-one clipboard, notifications, panel clock |
| Terminal proxy and shell hook | A PTY wrapper set as the terminal's command, plus one sourced bash file | Output lag, previous command's output, commands answering for each other, lying prompt |
| Browser injector | Chromium started with `--remote-debugging-port` on a dedicated profile; the agent injects and removes scripts over DevTools | Lip-sync offset, scroll lag, clicks hitting the previous hover target, autocorrect |

Each piece is installed once, passes everything through by default, and is flipped at runtime. That is what makes an effect cheap: a new one is usually a stage, a drawing function or a script, not a new mechanism.

## Platform

- **Guest:** Debian 13 "trixie" arm64, Xorg, XFCE 4.20 with LightDM autologin, PipeWire, systemd. Every package the effects need is in Debian 13 arm64 except `evsieve` and `mitmproxy`, which we can do without.
- **Why X11:** `xdotool`, `xrandr`, `xinput`, global overlay windows and cursor hiding all need it. GNOME 50 and Plasma 6.8 have dropped their X11 sessions, but Debian 13 with XFCE supports it fully. Under Wayland each compositor needs its own code path. The kernel-level pieces (input pipeline, audio, network, processes) would work unchanged.
- **Hypervisor:** UTM with the QEMU backend, a non-GL `virtio-gpu-pci` display to start (UTM calls GL acceleration experimental), 4 cores, 4 to 6 GB of RAM, "Emulated VLAN" networking with `127.0.0.1:2222` forwarded to the guest's SSH port.
- **Teammates on other hosts:** share one idempotent `provision.sh` that turns a stock Debian 13 install into the demo guest, not disk images. An arm64 image is useless on an x86_64 laptop.
- **Container desktop:** a Debian container with Xvnc and noVNC is our development harness and emergency fallback, not the demo platform. It needs no install beyond Docker, so the web team and the effects team can both work without the VM. What it cannot show: audio (the Docker Desktop kernel has no sound support), screen rotation, real system clock changes, and the volunteer's input passing through kernel devices. The [MVP](MVP.md) runs there, with a VNC proxy standing in for the kernel input path.

Provisioning steps, the UTM settings and a seven-step kill-switch rehearsal are in the [platform notes](research/platform.md).

### Test these on the VM in the first hour

Each one decides whether a group of effects exists at all. None has been run yet.

1. **Is the pointer the guest's or the host's?** If UTM draws the cursor at the real hand position, a lagging or mirrored pointer is invisible. Fixes, in order: turn off the SPICE agent's client mouse mode, force a software cursor in Xorg, or hide the cursor and draw our own in the overlay layer.
2. **Which pointer devices exist?** Run `evtest`. UTM offers an absolute USB tablet and a relative USB mouse, and which one emits depends on capture mode. The pipeline must grab every pointer device and handle both.
3. **Does `xrandr --rotate inverted` work on the virtio display?** The display notes found a QEMU issue reporting a hang. Run it under `timeout 5`.
4. **Is audio lag audible on video?** If `pw-loopback --delay` reports its delay as latency, players compensate and lips stay in sync. The filter-chain `delay` node reports zero latency and is the fallback.
5. **Can a phone on venue Wi-Fi and on mobile data reach the join page, and does the guest hold an outbound WebSocket for 10 minutes?**

## Effects

The catalogue has 151 entries. Effort is per effect once its shared piece exists.

| Area | Count | Shared piece | Strongest candidates |
|---|---|---|---|
| Input | 34 | Input pipeline | Mouse lag, stale click, drunk cursor, inverted axes, backspace betrayal, layout drift |
| Display, windows, cursor | 39 | Overlay layer, `xdotool`, `xrandr` | Screen freeze, half-frozen screen, lagging fake cursor, window that runs from the cursor, rotate and mirror |
| Audio | 13 | Session helper | Global audio lag, late narrator, pitch shift, speech jammer |
| Time | 7 | Session helper, libfaketime | Panel clock lies, one app's clock at the wrong speed |
| Network | 8 | `tc netem` on the desktop user's traffic only | Latency and lag spikes, fake offline flicker |
| Clipboard, notifications | 10 | Session helper | Paste gives the previous copy, backwards progress bar |
| Apps and system | 40 | Terminal proxy, browser injector, `SIGSTOP` | Previous command's output, app stutter, boomerang file, lip-sync offset, wrong app opens |

### First wave: 24 effects

Chosen for impact per hour and for covering every area, so the menu never looks like one trick repeated. MVP marks the six that already run in the container harness ([MVP.md](MVP.md)).

| Effect | ID | Area | Notes |
|---|---|---|---|
| Keyboard lag | IN-01 | Input | MVP |
| Off-by-one keys (type a, get b) | team idea | Input | MVP |
| Mouse lag | IN-17 | Input | MVP |
| Mirrored mouse | IN-20 | Input | MVP |
| Stale click (lands where the cursor was) | IN-18 | Input | Same delay stage, motion only |
| Drunk cursor | IN-25 | Input | Spring filter on coordinates |
| Layout drift | IN-08 | Input | One more key turns Dvorak every few seconds |
| Backspace betrayal | IN-12 | Input | |
| Drifting window | DS-25 | Display | MVP |
| Window runs from the cursor | DS-26 | Display | |
| Screen freeze, input stays live | DS-07 | Display | One screenshot in a click-through window |
| Half the screen is in the past | DS-08 | Display | |
| Lagging fake cursor | DS-01 | Display | Needs first-hour test 1 |
| Rotate or mirror the screen | DS-13, DS-14 | Display | VM only; needs first-hour test 3 |
| Global audio lag | AU-01, AU-02 | Audio | Needs first-hour test 4 |
| Late narrator | AU-11 | Audio | "You opened the browser. Eight seconds ago." |
| Paste gives the previous copy | CB-01 | Clipboard | |
| Sync bar that runs backwards | NT-05 | Notifications | |
| Panel clock lies | TM-01, TM-02 | Time | Display only; the system clock is untouched |
| Previous command's output | AP-03 | Terminal | Needs the PTY proxy |
| Stuttering app | AP-09 | System | MVP |
| Boomerang file | AP-14 | Files | A moved file walks back |
| Lip-sync offset in the browser | AP-18 | Browser | Needs the injector |
| Wrong app opens | AP-31, AP-32 | Desktop | |

### Effects we are not building

- Anything that moves the real system clock by more than about two minutes. It breaks TLS on reconnect, and timestamps written during the skew cannot be undone. Display-only lies and per-app `libfaketime` give the same joke.
- Colour and gamma effects through `xrandr`. Guest gamma is likely a no-op on a virtual display.
- Anything that flashes. WCAG 2.3.1 allows no more than three flashes a second, and a projector fills the field of view. Display effects also get a minimum on-time of 3 seconds so the audience cannot make a strobe by toggling one.
- Real deletes, anything that persists past a reset, anything that leaves the guest.

### Team ideas

From kkabir-b's list on [#4](https://github.com/micfong-z/2026-camhack/issues/4) and the board. "New" means the research had no entry, so it is added here with the mechanism it would use.

| Idea | Lands as | Note |
|---|---|---|
| RGB to RBG channel swap, hue drift | DS-21 | Needs picom's GLX backend; test frame rate on the VM |
| Shift every letter by one | New, in the MVP as `input.key_shift` | A stage in the input pipeline |
| Each command swapped for a random one; flipped results; wrong man pages; shuffled `ls`; reverse autocorrect | AP-05 | One sourced bash file of functions; undo is `unset` |
| `cd` lands in a nearby directory | New, same shell hook | |
| Keystroke lag that grows with each donation | IN-01, IN-02 | The server raises the level; the agent clamps it |
| Click ghost (cursor drawn 40 px from where clicks land) | DS-02 | |
| Ice mouse | IN-25 | |
| Slow rotation of mouse axes | IN-21 | |
| Transposition typos | IN-04 | |
| Layout drift, two keys a minute | IN-08 | |
| Scroll flip | IN-30 | |
| Caps gremlin | IN-11 | |
| Laggy clicks | IN-19 | |
| Display behind input | DS-11 | Effort L: an overlay cannot capture the screen it covers, so it needs a nested X session |
| Split-time screen | DS-08 | |
| Screen tilt, mirror on a donation | DS-13 to DS-15 | VM only |
| Shy windows | DS-26 | |
| Swapped titles | DS-29 | |
| Fake damage (cracked glass, dead pixels); fake update screen | DS-38 | Drawn in the overlay layer |
| Lip-sync drift | AU-01, AP-18 | |
| Late key clicks | AU-13 | |
| Channel drift (left 200 ms behind right) | AU-02 | |
| Off-tempo metronome | New | A `pw-play` loop in the session helper; pairs with the Sync meter |
| Mixed-up sounds | AU-09 | |
| Clocks disagree | TM-01, TM-07, AP-27 | Panel, one app and the browser each lie differently |
| Clock swarm: a new wrong clock every minute, average always exactly right | New | Overlay clocks; each new offset is chosen so the errors still sum to zero. Strong fit for the theme |
| Wrong clock speed | AP-12 | Per app through libfaketime, not the system clock |
| Random `sleep` | AP-13 | |
| Odd timestamps in `ls -l` | New, shell hook | Display only; file times on disk are untouched |
| One command behind | AP-03 | |
| Clipboard one behind | CB-01 | |
| Bad tab completion | New, shell hook | A completion function that offers the neighbouring file |
| Lying `pwd` and prompt | AP-06 | |
| Planted history | New, shell hook | `history` wrapped to print a prepared list; the real history file is untouched |
| Off-by-one open | AP-31, AP-32 | |
| Stuck sync bar | NT-05 | |
| Shuffled view, name swaps | AP-16, AP-17 | FUSE over a demo folder; bytes on disk never change |
| Tab shuffle; backwards downloads | New, browser injector | |
| Out-of-order packets | NW-04 | Low visible impact on its own; latency (NW-01) reads better |
| Wrong sites | NW-07 | Inside the guest only, one harmless page |
| Fake `rm -rf` | New, shell hook plus overlay | Fake only (decision 6) |
| Sync meter; paid resync | Game layer | See below |
| Donation tiers, leaderboard | Game layer | |
| Live typing feed on phones | Open | It shows the audience what the volunteer types; get explicit consent and never run it on a real login |
| Keyboard swap between two VMs | Stretch | Two guests, each pipeline's output wired to the other |
| Language drift: panel, menus, dialogs and each app end up in different languages (kkabir-b) | AP-36 | Level 1, a random `LANG` per launched app, is AP-36 as written and needs the language packs installed. Changing one label at a time is new and would need the overlay layer. Letting the audience pick the next language is a server-side level choice |
| RGB to GBR channel rotation, three states the audience steps through (m-wkr) | DS-21 | One word in the DS-21 shader (`c.gbr`); a stepped effect is a `level` parameter. Same GLX caveat as DS-21 |
| Wrong app opens, in "adjacent" or "arbitrary" mode (m-wkr) | AP-32 | A `mode` parameter on AP-32; undo removes the override launchers |
| Computer-vision ideas: blink-timed changes, a delayed webcam mirror, red light green light, rage meter, button-label swap, crowd tug-of-war by waving (kkabir-b) | New, a sensor input | Listed in `docs/ideas/kkabir-trolls.md` (PR #8). Run the vision on the host or on phones and send only events ("blinked", "looked away") through the control server; camera frames never leave the device. The agent treats an event as a trigger for an effect it already has |

## The audience game

**The mechanic: a tug-of-war donation board.** Each phone has a wallet of fake credits that refills over time. Credits are pledged into a pool per effect. When a pool fills, the effect fires and the board announces "Wobbly Otter + 41 others unleashed MIRRORED MOUSE". Team Chaos funds effects, Team Sync funds fixes, and a Desync meter climbs towards a 12 second finale followed by a forced calm, which is where the pitch goes. kkabir-b's Sync meter idea, where the volunteer taps a beat to hold the meter down, fits on top of this as the volunteer's way to fight back.

Starting numbers, all to be tuned in rehearsal and all adjustable from the operator panel:

| Item | Value |
|---|---|
| Wallet | Start 50, +1 a second, cap 100, tap pledges 10 |
| Tier 1 "nudge" | 20 credits, runs 20 s, 20 s cooldown |
| Tier 2 "glitch" | 40 credits, runs 15 s, 30 s cooldown |
| Tier 3 "meltdown" | 80 credits, runs 10 s, 60 s cooldown |
| Pool goal | Price times `max(1, players / 6)`, so the pace is about six activations a minute at any audience size |
| Caps | 3 effects at once, 1 per category, 3 s between starts |
| Teams | Assigned on join, 2 Chaos to 1 Sync. Sync can fix and shield but cannot drain pools, or nothing ever fires |
| Names | Generated (adjective plus animal). No typed text anywhere on the projector |

The stronger the effect, the shorter it runs, so the volunteer can always make progress.

**Layers, in build order.** Layer 0: the operator fires and stops effects and the board shows timers. Layer 1: wallets and outright purchases. Layer 2: pools with a scale factor. Layer 3: teams, meter, finale. Stop at whichever layer is solid when the code freezes.

**Hosting.** Phones will be on eduroam, guest Wi-Fi and mobile data, and campus Wi-Fi commonly blocks phone-to-laptop traffic, so the join URL must be public HTTPS. The guest dials out to the same server, which works behind the VM's NAT. Fallbacks use the same code with a different URL: tether the laptop if venue Wi-Fi fails; run the server on the laptop behind a named tunnel if the cloud deploy breaks; run it on the laptop's own network with the operator's phone and scripted presets if there is no internet at all.

**Protocol.** JSON over WebSocket with a versioned envelope. The agent opens with `hello` and a manifest of its effects; the server sends `enable {effect, params, ttl_ms, epoch}`, `disable`, `stop_all {epoch, hold}` and `resume`; the agent answers each with `ack` and sends `state` every 3 seconds as its heartbeat. Time limits are relative and counted on the agent's monotonic clock. A stop raises the epoch, and the agent rejects any `enable` with an older one, so commands in flight before a stop cannot bring effects back. After a reconnect the agent's state wins. The full schema with examples is in the [control notes](research/control.md#protocol); it moves to `contract/` and is frozen in the first two hours.

**On the projector.** The VM window takes the left three quarters. A rail on the right, drawn by a host browser page and never inside the guest, shows the QR code, the meter, active effects with shrinking timers, and one alert at a time. The first 30 seconds are a full-screen QR slide.

## Safety and the kill switch

The rules every effect follows:

- It runs only in our VM, and only while someone has consented to sit at it.
- It has an exact undo, and the undo is safe to run twice.
- It has a time limit. There is no "forever".
- It never reaches outside the guest. Network effects shape only the desktop user's own traffic.
- It never flashes.

The kill switch assumes the guest's keyboard, mouse, screen, network and clock are all compromised, because they will be. Each layer works without the one before it.

| Layer | What | Survives |
|---|---|---|
| 0 | Time limit on every effect, on the monotonic clock | A dead server |
| 1 | Dead-man: 10 s without a server frame undoes everything | A dead network |
| 2 | Panic chord (both Shift keys and Esc), read from the raw device before any transform | Scrambled output, no network |
| 3 | STOP ALL on the operator panel, on a second device | Unusable guest input and display |
| 4 | systemd watchdog, with a standalone `oos-reset` as `ExecStopPost` | A hung agent still holding the input grab |
| 5 | `panic.sh` on the host: SSH through the forwarded port, running `oos-reset` | A dead agent |
| 6 | QEMU guest agent over virtio-serial | A broken guest network |
| 7 | Snapshot revert, or a disposable boot | Everything in the guest |

Killing the agent releases its grab on the input devices, so raw input returns at once (kernel source, read by the input track; to be confirmed in rehearsal). A hung agent keeps the grab, which is why layer 4 is not optional.

Two cross-team contracts follow from this. Network effects must never touch the agent's control connection: mark only the desktop user's packets into the shaped band so the root agent is exempt by construction. Nothing that keeps time for safety may read the wall clock.

## Build plan

### The split

Four seats, decided by the lead on 28 November 2026. Two are filled. The owner table in [AGENTS.md](../AGENTS.md) is the authority on who may edit what.

| Seat | Owner | Owns | First job | Then |
|---|---|---|---|---|
| Effects 1, device level | kkabir-b | The input pipeline (`inputpipe.py`, a new kernel backend), `effects/input.py`, `effects/system.py` | The kernel keyboard and mouse path: grab the devices, pass events through `InputState`, re-emit through `/dev/uinput` | Input effects from the first wave, then process and network effects |
| Effects 2, session level | m-wkr | `effects/display.py`, a new overlay layer and session helper | The overlay layer: click-through windows for screen freeze and the fake cursor | Display, audio, clipboard and notification effects; the terminal proxy |
| Remote and UI | Unassigned | `server/`, `web/`, `contract/` | Pools that scale with audience size; the QR join slide and alerts | Teams and the Desync meter; browser effects |
| Admin and hosting | Unassigned | `vm/`, `docker/`, `tools/`, `docs/`, the kill switch | Boot the VM and run the first-hour tests; a public address for the server | Reset script, watchdog, host-side panic; venue tests; rehearsals |

**What the effects seats can do without the other two.** Almost everything:

- A new effect needs no change to the server or the pages. The agent's manifest drives the phone menu, the operator panel and the price.
- The container harness (`tools/mvp up`) runs the whole loop on one laptop. The operator panel's Test mode makes every effect free and keeps it on until stopped.
- Input effects written against `InputState` run today through the VNC proxy.
- The kernel input path can be built against synthetic devices in the container: `tools/mvp up --uinput`, then `tools/mvp uinput-check` (Docker Desktop only).

**What still needs the unassigned seats.** Three things, none of which stops work today:

- **A real VM.** The kernel input path can only be proven end to end on a guest with real input devices, and audio, screen rotation and system clock effects cannot run in a container at all. Until the admin seat is filled, an effects owner who reaches that point boots their own Debian 13 guest; the steps are in the [platform notes](research/platform.md#provisioning-sketch).
- **The root daemon and session helper split.** In the container the agent runs as the desktop user and can do everything. In the VM, input devices need root while audio, clipboard and notifications need the user's session. Effects 2 builds the helper; how the two processes talk is a small agent-core change to agree on the board first.
- **The kill switch beyond the agent.** Time limits, dead-man, panic chord and STOP ALL exist. The reset script for the VM, the watchdog and the host-side panic belong to the admin seat. Every new effect must still have a `stop()` that fully undoes it and is safe to call twice.

**With one person on the remote seat**, keeping the Python server and deploying it to a small host is less work than the Cloudflare rewrite in decision 3. That is a recommendation for whoever takes the seat, not a decision.

### Milestones

This assumes roughly a day of working time. If there is less, cut from the bottom: the order is what matters.

| By | Done when |
|---|---|
| Hour 2 | Contract frozen. VM boots from `provision.sh`. The five first-hour tests have answers. A phone on mobile data loads a page from the public server. |
| Hour 6 | One vertical slice on the real VM: operator panel fires three input effects through the evdev backend; time limits, dead-man, panic chord and STOP ALL each rehearsed once. |
| Hour 12 | Layer 1 game on the public URL with the board. Fifteen effects across five areas. `oos-reset` verified against every one. |
| Hour 18 | Pools, teams and meter. Thirty or more effects. Load test with scripted phones. Demo content in place. |
| Before the demo | Three full run-throughs on the projector with a teammate as volunteer, including one snapshot revert. Code freeze 30 minutes before; a deploy drops every socket. |

### The demo, three to four minutes

| Time | On stage | Operator |
|---|---|---|
| 0:00 | Full-screen QR. Two sentences of explanation. | One mild effect, so the room sees cause and effect |
| 0:30 | Doors open. The volunteer types a sentence, runs `ls` then `date`, moves a file, claps along to the clip. | Watch the pace; raise the tier ceiling after a minute |
| 2:30 | TOTAL DESYNC, then forced calm | Trigger by hand if the meter is short |
| 2:45 | Pitch and architecture, with everything in sync | Calm mode |

The strongest tasks fail visibly within ten seconds and need only local content: a terminal exercise, a lip-sync clip, a file move, a chat message, a reaction game.

## Risks

| Risk | What we do about it |
|---|---|
| Venue network blocks the join page or the guest's socket | Test on every network in the first hour and again in the room. Public server, guest dials out, tether as fallback. |
| Pointer effects are invisible because the host draws the cursor | First-hour test 1. The fake cursor in the overlay layer is the fallback and is a headline effect anyway. |
| A stop that depends on the thing that broke | Eight layers, rehearsed. Dead-man and local panic are built before any audience feature. |
| An effect breaks the control channel or the clock | The two contracts above. Clock effects stay display-only. |
| Too much chaos to watch, or nothing happening | Concurrency cap, one per category, start gap; a pace knob and presets on the operator panel. |
| Free-tier request cap burned by a flood or by our own load tests | Budget the tests; consider the paid Workers plan as insurance (the research put it at about five dollars but did not fetch the pricing page); rehearse the laptop fallback. |
| A hung agent with the input grab | Watchdog. |
| Freezing a process that holds an X grab locks all input | Deny list for the X server, window manager and session; the kill switch never lives in a terminal inside the guest, because every xfce4-terminal window is one process. |
| Strobing by toggling display effects | Minimum on-time and cooldowns enforced in the agent. |

## What this plan rests on

Stated plainly, because most of it is reading, not testing.

- **Run:** the platform track ran six throwaway containers on this Mac. Those results are real: package availability for Debian 13 and Ubuntu 24.04 on arm64; `/dev/uinput` with a create, grab and read round trip in a privileged container; `tc netem` taking a ping from 0.08 ms to 103 ms; `xrandr` rotation, reflection and scaling failing on both Xvfb and Xvnc; cgroup freeze, `SIGSTOP`, FUSE and `faketime` working. The input track ran a logic-only self-test of its pipeline on macOS.
- **Run, in the MVP:** the agent's safety core (allow-list, clamping, time limits, hold, dead-man, panic chord), the control protocol, the layer 1 game and six effects, in a container desktop. 44 end-to-end checks observe the desktop directly: a 600 ms keyboard lag measured at 638 ms, a mirrored pointer landing on the exact opposite pixel, a drifted window returning to its starting position. Details are in [MVP.md](MVP.md). The input source there is a VNC proxy; the kernel input path the VM needs is still unwritten and untested.
- **Read, not run:** everything about UTM, QEMU and the other hypervisors; every audio, clock and display effect; the browser injector; all hosting limits (taken from vendor pages on 28 November 2026). No virtual machine was booted, because none is installed.
- **Estimated:** effort ratings, the game numbers, latency.

Each research file marks its own claims the same way.

## Research

| File | Covers |
|---|---|
| [EFFECTS.md](EFFECTS.md) | All 151 effects in one table |
| [research/input.md](research/input.md) | Keyboard and mouse: the pipeline design, evdev and VNC backends, drafted code |
| [research/display.md](research/display.md) | Screen, windows, cursor: overlays, the fake cursor, `xrandr` limits |
| [research/audio-time-network.md](research/audio-time-network.md) | PipeWire, clocks, `netem`, clipboard, notifications |
| [research/apps-system.md](research/apps-system.md) | Terminal proxy, process freezing, FUSE, browser injection, desktop behaviour, demo tasks |
| [research/platform.md](research/platform.md) | Hypervisors, guest OS, the container harness, provisioning, kill switch, logistics |
| [research/control.md](research/control.md) | Hosting, protocol, game design, layout, operator panel, security |
