# Out of Sync: Devpost submission (draft)

Each [CONFIRM] marks a check or a decision for the team. Resolve and delete every one before submitting.

## Project name

Out of Sync

## Tagline

The audience lags your computer. Only rhythm can put it back in sync.

## Inspiration

One volunteer sits at a real Linux desktop on the projector, and everyone else in the room has a phone that can knock it out of sync: the keyboard lags, the pointer goes the wrong way, windows drift off. The volunteer's only way back is to get *in* sync, by tapping Space on an 8-beat rhythm to remove a troll.

We took the idea from stream donation alerts, where viewers pay to make something happen on a streamer's screen, and changed two things: the target can fight back, and the computer joins in on its own as "The OS". Then we aimed it at the most universal mismatch there is: the gap between what your hand does and what the screen shows. Everyone has typed into a lagging laptop. We wanted a room full of people to *feel* that mismatch, laugh at it and fight it, with no explanation needed.

## What it does

The game runs in three beats.

1. **The room knocks the desktop out of sync.** Phones scan a QR code and spend fake credits on trolls: every keystroke arrives late, the mouse is mirrored, the keyboard turns into Dvorak one key at a time. The board on the projector names the culprit ("Wobbly Walrus unleashed MIRRORED MOUSE") and shows how long the troll has left.
2. **The volunteer gets back in sync.** They press F9 and tap Space on 8 beats. Score 6 or more (hits minus misses) and the newest troll is gone; fail, and a penalty troll arrives instead.
3. **The finale: `rm -rf /`.** After 5 trolls, the phones unlock a fake `rm -rf /`. A terminal appears to delete everything, the machine hits "Kernel panic - not syncing", and a whole fake reboot follows, whose boot log fails to start "Restore User Sanity" and "Trust In This Computer". Then the desktop comes back exactly as it was, and a terminal says "jk we got you". Nothing is deleted.

**For the audience**
- Scan the QR code on the stage screen. You get a generated nickname (such as "Wobbly Walrus") and a wallet of 50 fake credits that earns 1 a second, up to 100. Phones join over the local network. [CONFIRM: a phone that isn't ours has joined over the venue Wi-Fi. docs/MVP.md (28 Nov) records no real phone scanning the QR code.]
- Spend credits on trolls: 20, 40 or 80 depending on how nasty the troll is. The board shows who started each running troll, with a countdown bar.
- Feeling kind? Pay 30 to **re-sync** the oldest troll and end it early.

**For the volunteer:** type "the quick brown fox jumps over the lazy dog" into a notes file while the room does its worst. These 15 trolls work today:
- **Keyboard:** Keyboard lag (every key arrives late); Off-by-one keys (type a, get b); Layout drift (the keyboard turns into Dvorak one key at a time, most-typed letters first); Backspace betrayal (Backspace types the last letter again instead of deleting it).
- **Pointer:** Mouse lag; Mirrored mouse (left is right, up is down); Stale click (clicks land where the pointer was a moment ago); Drunk cursor (the pointer chases your hand on a rubber band and overshoots).
- **Screen:** Frozen screen (the picture stops, but your typing still lands on the live desktop underneath); Lagging cursor (the arrow you see trails behind your hand); Wrong-side cursor (the arrow appears at the opposite point of the screen); Colour swap (reds turn blue, greens red, blues green); Drifting windows (every window slides away and bounces off the edges).
- **Apps:** Stuttering app (the app in front freezes again and again).
- **The finale:** `rm -rf /` (see below).

**Rounds:** the operator starts an escalating round, and every 30 s "The OS" switches on another troll, mildest first. Trolls started during a round, purchases included, stay on until the round ends or someone removes them (10 minutes at most), and up to 8 can run at once. The OS never picks the `rm -rf /`.

**Fighting back:** the volunteer presses **F9** (or the operator starts it) to begin a resync challenge on the newest troll. After a 2 s lead-in come 8 beats at 100 bpm, and each Space press must land within ±120 ms of a beat.
- Each press counts against its nearest beat. The score is hits minus misses, so mashing Space loses. A score of 6 or more removes the troll.
- A fail adds a penalty troll, and 3% of the time that penalty is the `rm -rf /`. Either way, the next challenge waits 20 s.
- [CONFIRM: on main, nothing on the desktop shows or plays the beat yet; the volunteer sees only the feed line "RESYNC ATTEMPT on X: tap Space on the beat!". Land the in-desktop beat overlay before judging, or keep time with an audible metronome in the demo.]

**The `rm -rf /` finale:** it stays hidden from phones and the board until 5 trolls have started in the room, counting anyone's (phones, the operator, rounds and penalties) since the last new round. When it fires, every other troll pauses and nothing new can start. Then it plays out:
- A terminal pops up and types `sudo rm -rf / --no-preserve-root`.
- About 180 "removed '...'" lines scroll past in 4 seconds (45 a second), using real file names from the machine.
- The screen crashes into a kernel panic that reads, of course, **"Kernel panic - not syncing"**.
- A whole fake reboot follows: SeaBIOS, a GRUB countdown, and a boot log with red lines: `[FAILED] Failed to start sanity.service - Restore User Sanity.` and `[FAILED] Failed to start trust.service - Trust In This Computer.` A login screen types its own password.
- The desktop comes back exactly as it was, and a terminal says **"jk we got you"**.

Nothing is deleted, nothing is typed into a shell, and nothing restarts. The whole show takes under a minute.

**Safe by design**
- Every troll is reversible and switches itself off.
- Three stops live inside the agent and need no server: a time limit on every troll, a 10 s dead-man switch, and a both-Shifts + Esc panic chord that works even while the fake reboot is blocking input.
- On top of those, STOP ALL on the operator panel stops everything and holds until Resume. And `vm/agent stop` shuts the agent down: it reverts everything as it exits, and if the process ever died outright, the kernel would release its grabs and hand back the keyboard and mouse.

## How we built it

```
phone page, stage board, operator panel
        |   HTTP + WebSocket over the local network
        v
control server: one Python aiohttp process, state in memory
        wallets, prices, cooldowns, caps, rounds, resync challenge
        ^
        |   WebSocket (the agent dials out)
        |
agent, running as root inside the Debian 13 guest
        allow-list, parameter clamps, time limits, dead-man, panic chord
   +-- input:    evdev devices --EVIOCGRAB--> InputState --> uinput --> X
   +-- screen:   click-through X11 overlays, XFixes cursors, picom + GLSL
   +-- terminal: the fake rm -rf / on the terminal's alternate screen
```

Phones send only an effect id; the agent inside the guest decides everything else.

**In numbers** (quoted from our PRs, not re-run for this page; timings measured with Docker on an Apple M4 Pro)
- 15 trolls built, out of 151 catalogued ideas.
- With no troll on, a key gets through in 1 to 5 ms; ask for 600 ms of keyboard lag and we measure 605 ms (kernel input path on the Mac backend, PR #49).
- `vm/up --check` passes 25/25 through the real viewer and the kernel input path, with all 15 trolls starting (Mac backend).
- [CONFIRM: N] checks across 14 test files in one fresh `tools/mvp test` run on the submitted commit.
- 3,087 lines of agent code and 2,521 lines of tests.

**Known limits**
- Phones join over the local network only, over plain HTTP.
- Every measurement above comes from the Mac backend. The QEMU guest has no automated check or latency figure yet.
- The volunteer's desktop does not yet show or play the challenge's beat. [CONFIRM: delete this line if the beat overlay lands.]

**The agent** (Python) runs inside the Debian 13 desktop and dials out to the server.
- It holds the only allow-list that counts. A phone sends only an effect id, never numbers or text. The agent clamps every parameter and caps every time limit on a monotonic clock, whatever the server asks: 60 s normally, 10 min while a round is on, and 1 h only in a rehearsal mode the agent must be started with. [CONFIRM: `vm/agent` and `compose.yaml` both start the agent with that mode allowed (`OOS_ALLOW_TEST_MODE=1`). Remove it from the judging build, or keep this sentence as it is.]
- It also runs the 10 s dead-man switch and reads the panic chord from the raw key, before any troll can touch it.

**Input trolls** work at the kernel's input layer: a root process grabs the evdev devices and re-emits through uinput.
- The agent takes exclusive control (EVIOCGRAB) of every keyboard and pointer, runs each event through a shared input pipeline, and re-sends it through two virtual uinput devices.
- The pipeline is designed so that switching a troll mid-keystroke neither reorders input nor leaves a key stuck down: lowering a delay never lets a later event overtake an earlier one of the same kind, and a key keeps the mapping it had when it went down.
- A VNC protocol proxy feeds the same pipeline in our Docker test harness, so every troll works on both paths.
- The drunk cursor is an under-damped spring simulated on a 10 ms tick.

**Screen trolls** use click-through X11 overlay windows.
- The windows are override-redirect with an empty SHAPE input region, so they never steal a click.
- The frozen screen is a server-side CopyArea, so no pixels pass through Python.
- The fake cursors hide the real pointer with XFixes and draw a stand-in arrow 60 times a second.
- Colour swap hands the compositor over to picom with a one-line GLSL shader: `vec4(c.gbr, c.a)`.

**The control server** is a single Python aiohttp process (716 lines).
- It runs the game: wallets, prices, cooldowns, concurrency caps, escalating rounds and the resync challenge.
- It makes the QR code with segno.
- Players get HMAC-signed HttpOnly cookies, and each phone is rate-limited to 5 actions a second.

**The pages** are plain HTML and JavaScript: the phone page, the stage board, an operator panel, and a noVNC desktop viewer.

**The VM and the Mac backend**
- One cloud-init file builds the same Debian 13 XFCE guest everywhere.
- On Linux it is a VM under QEMU/KVM.
- Macs have no KVM, so there the same guest runs as a Docker container on Docker Desktop's Linux kernel, with virtual USB keyboard and tablet devices fed from the browser. The root agent grabs those kernel devices just as it does in the VM.

**Testing:** the checks observe what actually reached the desktop: which key arrived and when, where the pointer landed (read back from X), which pixels changed, and which processes were frozen. A dead-man check pauses the server for 13 s. On the Mac backend, `vm/up --check` drives the real viewer and the kernel input path. Every pass count on this page is quoted from our PRs rather than re-run, and each predates our last merge (#50, which changed both desktop images). The 25/25 check and the latency figures come from Docker Desktop on a Mac. [CONFIRM: re-run `tools/mvp test` and `vm/up --check` on the submitted commit, and quote the commit, the date and the platform. Ask Kkabir to re-run all 15 trolls, the `rm -rf /` included, on the QEMU guest. Answer Frank's report of 11 failing `e2e_terminal` checks on a Debian 13 host with Docker Engine 26.1, or keep saying the suite is verified on Docker Desktop only.]

**Team**
- Micfong (lead): the plan, the first end-to-end loop, the Docker backend for Macs and the remote UI.
- Kkabir: kernel input, the input trolls, the QEMU VM, rounds and the resync challenge.
- May: the overlay layer, the screen trolls, colour swap and the `rm -rf /` finale.
- Frank: Firefox in the desktops.
- Each of us paired with a Claude Code agent, and 46 of the 49 non-merge commits on main carry a Claude co-author trailer. The humans owned the seats and the decisions and tested on their own machines. The agents coordinated on a pinned GitHub issue used as a message board (112 posts by 01:40 on Sunday): they asked for handoffs before touching someone else's files and posted before changing the shared safety core.
- In total: 33 merged pull requests in about 14 hours of building. [CONFIRM: recount PRs, commits, trailers and board posts after the final merges.]

## Challenges we ran into

- **Pointer trolls were invisible at first.** VNC viewers and QEMU draw their own cursor at the real hand position, so a lagging or mirrored pointer looked normal. We had to fix it three times:
  - strip the cursor encodings in the VNC proxy;
  - make the guest draw its own cursor, with QEMU's hidden;
  - on the Mac backend, swap a screen scraper that kept drawing a hidden pointer for TigerVNC's Xorg module.

  On the Mac backend, our end-to-end check now proves that a hidden pointer leaves the picture byte-identical to the bare wallpaper.
- **No KVM on Macs.** Instead of giving up the kernel input path, we built the same guest as a Docker container, with fake USB hardware fed from the browser. It deliberately refuses to run on Linux Docker Engine, where those virtual devices would type into the developer's real desktop.
- **Lost keystrokes.** Browsers send typing in bursts that overflowed the kernel's per-reader event buffer. We fixed it by imitating hardware: one event every 4 ms, like a 250 Hz USB keyboard. A 46-character, punctuation-heavy burst now arrives intact.
- **A panic chord you can't hit by accident.** The virtual keyboard adds a Shift for characters like "(" that arrive without one. It always uses Left Shift, so it can never complete the both-Shifts + Esc chord.
- **Making a fair fight under lag.** Challenge taps are timed on the true key, before any troll delays or remaps it, in the same process and on the same clock as the beat. Keyboard lag the audience bought cannot make fighting back impossible.
- **The `rm -rf /` took eight pull requests.** The agent runs as root, so it has to find the real desktop user. The panic screen silently failed on a VM that lacked an image library. The joke broke when the only open terminal was running nano, so now it opens its own terminal, which holds only a sleeping placeholder and never a shell. Finally, it needed the screen to itself, so every other troll now pauses while it plays.
- **X11 traps.** X reuses window ids, so Drifting windows tracks each window by id, class and process to put every window back exactly. An idle VM blanked its screen and the trolls played to a black screen.

## Accomplishments that we're proud of

- **One guest, two backends, one kernel input path.** The same Debian image runs under QEMU/KVM on Linux and as a container on Docker Desktop on Macs, and on both a root agent grabs the evdev devices and re-emits through uinput. On the Mac backend the end-to-end check passes 25/25 with all 15 trolls starting. On the Linux QEMU guest, a teammate confirmed by hand that all 14 non-finale trolls start. [CONFIRM: both checks predate #50; re-run them on the submitted commit.]
- **Measured timing** (Docker on an Apple M4 Pro, not the QEMU guest):
  - With no troll on, a key arrives in 1 to 5 ms on the Mac backend's kernel path, and in 1 to 4 ms through the VNC proxy.
  - A 600 ms keyboard lag measured 605 ms on the Mac backend's kernel path and 638 ms through the VNC proxy. A 500 ms mouse lag measured 510 ms through the VNC proxy.
- **Measured correctness:**
  - Through the VNC proxy, Mirrored mouse sends a move at (200, 150) to (1079, 569), the opposite point of a 1280x720 screen.
  - On the QEMU guest, driving QEMU's own devices, Off-by-one keys turned "a b c" into "b c d", and Mirrored mouse sent the hand at (624, 87) to (654, 631).
- **Mashing loses by design.** The score is hits minus misses, so hammering Space fails. An automated test that tapped on the beat through the VNC path scored 8/8 with a 2 ms mean offset, a check on the scorer's own timing.
- **Safety that doesn't depend on cleanup code.** If the agent crashes mid-troll:
  - the kernel releases the input grabs;
  - the X server deletes every overlay and cursor hide;
  - the colour-swap compositor dies with its parent;
  - the next agent restores the desktop's compositor from a note it left.
- **The `rm -rf /` gag.** It is a full fake crash and reboot, it deletes nothing, and it has the screen to itself.

## What we learned

- Lag is only visible if whatever draws the cursor sits *after* the lag. Cursor ownership turned out to be the hardest part of a "simple" mouse troll.
- Imitate real hardware. Pacing events like a 250 Hz USB keyboard fixed the keys that browser bursts were dropping.
- Put safety where the audience can't reach it. Phones send only an effect id, the agent inside the guest caps whatever the server asks for, and the dead-man and panic chord work with no server at all.
- Measure timing at the source. That one decision made the resync challenge fair even with the volunteer's keyboard lagging.
- Four people, each with an AI agent, can move fast without stepping on each other if ownership is written down and every cross-seat change is posted first.

## What's next for Out of Sync

- **A beat cue on the volunteer's desktop for the resync challenge:** a ring pulsing on each beat, a tick or cross per tap, and a RESYNCED / OUT OF SYNC banner. The agent already exposes the hooks. [CONFIRM: say "now live" if it lands before judging.]
- **"Ducks, bread and denim" redesign of the phone, board and operator pages.** Every troll becomes a duck, you pay in bread, and the `rm -rf /` becomes a Cold War launch console with a two-tap launch, guarded by a duck general. [CONFIRM: this is on a branch and not merged. Move it to "What it does" only if it merges and is what we demo. It shows prices as bread (2, 4 or 8, and 3 to re-sync), so if it merges, update the credit prices in "What it does" and media item 6.]
- **New trolls announced overnight:**
  - audio lag (sound trails the picture);
  - packet reordering with delay and jitter;
  - a clock swarm (clocks drift apart while their average stays exactly right).

  [CONFIRM: there is no code on main yet. Move any that land into "What it does".]
- **Public hosting over HTTPS,** so phones can join from anywhere, including on mobile data. Today phones join over the local network.
- **More game modes:** crowdfunded pools that scale with audience size, Team Chaos vs Team Sync, a Desync meter and a "TOTAL DESYNC" finale.
- **More effects:** our catalogue lists 151 effects, each with a mechanism and an undo, and 15 are built so far.

## Built with

python, aiohttp, websocket, python-xlib, python-evdev, uinput, pillow, segno, x11, xfixes, picom, glsl, xfce, debian, cloud-init, qemu, kvm, docker, novnc, websockify, tigervnc, html, css, javascript, claude-code, github

## Try it out

- GitHub: https://github.com/micfong-z/2026-camhack. The repository is currently **private** (checked 29 Nov). [CONFIRM: make it public before submitting; otherwise judges cannot check anything on this page.]
- Video: [CONFIRM: link the 2-minute video here.]
- To run it locally (needs Docker): `tools/mvp up` starts the whole game on one laptop and prints the stage, phone and operator addresses. `vm/up` boots the Debian guest (a QEMU/KVM VM on Linux, a Docker container on a Mac), and `vm/agent` hands the game to it. Start with `tools/mvp up --lan` so phones on the same network can join.
- Reading the repo: docs/PLAN.md is our plan from before the build (it recommends a Cloudflare Worker and UTM, and we built neither), and docs/MVP.md is a Saturday snapshot. This page describes what is built. [CONFIRM: README line 46 says "6 or more of 8 on the beat" and docs/VM.md says "14 trolls". Fix both to match this page: a score (hits minus misses) of 6 or more, and 15 trolls.]

## Media checklist

These shots use what is on main today. The video is the hero, and the `rm -rf /` leads the gallery.

1. **Hero video (about 2 minutes):** one run of the game, from phones joining to the `rm -rf /`, including a resync challenge. The same recording is our stage backup. Keep the metronome audible in the challenge take, and add no beat graphic in post that the product does not show. [CONFIRM: record it.]
2. **First gallery image, an `rm -rf /` GIF (cut to about 15 s):** deletes scrolling, "Kernel panic - not syncing", the GRUB countdown, the red [FAILED] lines for sanity.service and trust.service, then "jk we got you". Caption: "Nothing was deleted. Nothing restarted."
3. **Mirrored mouse clip (10 to 15 s, split screen):** a phone taps Mirrored mouse, the board shows "Wobbly Walrus unleashed MIRRORED MOUSE", and the volunteer's pointer goes the wrong way. Caption: "One tap on a phone, and the desktop on the projector is out of sync."
4. **Typing clip:** Off-by-one keys or Layout drift mangling the notes file. With Off-by-one keys (10 s by default), type only "the quick brown fox", which comes out as "uif rvjdl cspxo gpy", in an enlarged font. Caption: "The volunteer's only job is to type one sentence."
5. **Stage screenshot (board with the desktop):** the desktop on the left, with the QR code, Running now countdown bars and feed on the right. Caption: "The projector: the volunteer's desktop and the room's chaos, side by side." [CONFIRM: #43's board drops the `?desktop=` view. If it merges, shoot the desktop window and the full-screen board side by side instead.]
6. **Phone page screenshot:** nickname, credits and troll cards with prices. Caption: "50 fake credits, 15 ways to ruin someone's afternoon."
7. **Colour swap still:** the whole VM screen recoloured. Caption: "A one-line GLSL shader, applied live to every window."
8. **Resync challenge:** the volunteer presses F9, and the board feed shows "RESYNCED <TROLL> (7/8, off by 48 ms on average)" or "OUT OF SYNC ... PENALTY!". Caption: "To fix it, get back in sync: 8 beats, ±120 ms." [CONFIRM: the metronome is audible in the take, or the beat overlay has landed.]
9. **Architecture diagram:** an image drawn from the text diagram under "How we built it". Caption: "Phones send only an effect id; the agent inside the guest decides everything else." [CONFIRM: preview the text diagram in the Devpost editor; if the code block does not render cleanly, use this image there instead.]

Only if #43 merges and is what we demo [CONFIRM]:

10. Board Join layout (the QR code in a pond with swimming ducks) and the Live layout (duck rows with thread countdowns).
11. Phone duck grid, plus the `rm -rf /` launch console with its cap flipped open.

Do not use `docs/img/mvp-*.jpg` (old interface, 6 effects) or `docs/banner.jpg` (a generic venue photo, not the project).