# Out of Sync: the Devpost submission

Written against `main` at 13a181a (29 Nov 2026). Paste each section into the Devpost field of the same name.

Markers to resolve before pasting:

- `[PENDING #68: ...]`, `[PENDING #66: ...]` and `[PENDING wave2: ...]` hold one whole sentence that is only true once that work merges. If it merged, keep the sentence and drop the brackets and the label. If not, delete the whole marker.
- `[COUNTS]` is a test total. Fill it in from the final `tools/mvp test` run on the submitted commit.
- `[CONFIRM: ...]` is something only a person can check. Settle it, then delete the marker.

Word count: the main fields (Inspiration to What's next, headings included, without the diagram and the CONFIRM notes) come to 1,176 words with every pending sentence kept, and 1,041 with none. Counting each part of a hyphenated word, they are 1,197 and 1,062. Keep them under 1,200 if you add anything.

---

## Project name

Out of Sync

## Tagline

The audience's phones knock a computer out of sync with its user. The only way back is to tap in sync.

[CONFIRM: Devpost's tagline limit. This line is 102 characters. If the limit is 150 or more, use the more concrete version (146 characters): "The audience's phones knock a computer out of sync with its user: late keys, a backwards mouse, lying clocks. The only way back is to tap in sync."]

## Inspiration

Everyone has typed into a laptop that lags: the hand moves, and the screen catches up later. That is "out of sync" at its most literal, and we wanted a whole room to feel it, laugh at it and fight it.

Our plan started from stream donation alerts, where viewers pay to change a streamer's screen. Kkabir added the twist: the volunteer fights back by tapping a beat. The cure for being out of sync is getting back in sync.

## What it does

A volunteer types one sentence into a Debian desktop on the projector. Everyone else buys trolls on their phone, and each troll knocks the computer out of sync with the volunteer's hands: keys land late, the pointer goes the wrong way, the clocks lie. To win it back, the volunteer taps Space in sync with a beat. Five trolls in, phones unlock a fake `rm -rf /` that ends in Linux's real last words: "Kernel panic - not syncing".

1. **The room trolls.** Phones scan a QR code, get a nickname like "Wobbly Walrus" and fake credits shown as bread, and buy trolls drawn as ducks. They can also buy a Re-sync, which ends the oldest troll.
2. **The OS joins in.** In a round, "The OS" adds a troll every 30 s, and trolls stay on until resynced.
3. **The volunteer resyncs.** F9 puts a RESYNC card on the desktop: a 3-2-1 count-in, then 8 beats on a pulsing ring. Score 6 or more (hits minus misses, each within ±120 ms) and the newest troll goes. Fall short, and a penalty troll arrives.
4. **The finale.** A fake wipe, the panic, a fake reboot, then "jk we got you".

**The trolls**, by what they put out of sync. 16 run on every desktop; the rest need a VM.

- **Keys:** Keyboard lag, Off-by-one keys, Layout drift, Backspace betrayal.
- **Hand and pointer:** Mouse lag, Mirrored mouse, Stale click, Drunk cursor, Lagging cursor, Wrong-side cursor.
- **Picture:** Frozen screen, Drifting windows, Colour swap, Stuttering app.
- **Time:** Clock swarm. Every clock is wrong, but on average exactly right.
- **Sound:** Lip-sync fail. Lips move first, words follow. It needs a VM with sound, such as the QEMU VM. [PENDING #68: On a Mac, the VM's sound plays in the viewer page after one click into the desktop.] [CONFIRM: someone has heard Lip-sync fail work on the QEMU VM on the stage laptop.]
- [PENDING #66: **Network:** Packets out of order delays and shuffles the desktop user's outgoing traffic. Operator only; VM only, as it needs root.]
- **Finale:** `rm -rf /`.

**Safe by design.** Nothing is deleted: the `rm -rf /` only draws on the screen. A phone sends a troll's id and nothing more. The agent inside the desktop holds the only allow-list, clamps every number and limits every troll to at most 60 s, 10 min in a round, or 1 h in a rehearsal mode it must be started to allow. STOP ALL, both Shift keys + Esc, `tools/mvp panic` and a 10 s dead-man switch each stop everything. [PENDING wave2: STOP ALL also ends the round.]

[CONFIRM: `vm/agent` and `compose.yaml` start the agent with `OOS_ALLOW_TEST_MODE=1`, so the 1 h mode is allowed on the stage VM. Drop it from `vm/agent` for judging, or keep the sentence above as it is.]

## How we built it

```
phone page, board, operator panel          plain HTML and JavaScript
        |  HTTP + WebSocket, local network only
        v
control server                             one Python aiohttp process
  wallets, prices, cooldowns, caps, rounds, the resync challenge
        ^
        |  WebSocket: the agent dials out
        |
agent, inside the Debian 13 XFCE desktop   Python
  safety core   allow-list, clamps, time limits, dead-man, panic chord
  input (VM)    evdev grab -> InputState -> uinput -> Xorg
  input (browser desktop)  noVNC -> VNC proxy -> InputState -> VNC server
  screen        click-through X11 overlays, XFixes, picom + GLSL
  sound (VM)    PipeWire delay filter
  [PENDING #66: network (VM)  tc netem + nftables]
```

- **Server** (`server/oos_server.py`): one aiohttp process, state in memory. Cookies are signed with HMAC, and each phone gets 5 actions a second.
- **Agent** (`agent/oos_agent/`): Python inside the desktop, dialling out. Its safety core (`core.py`) enforces the limits above on the monotonic clock, whether or not the server answers.
- **Input: two paths, one pipeline.** In the VM, a root process grabs every kernel keyboard and pointer (evdev, EVIOCGRAB) and re-emits each event through uinput. The browser desktop uses a VNC proxy instead, which also strips the cursor encodings so a lagging pointer shows. Input trolls only set fields on a shared `InputState`, so each works on both paths. [PENDING wave2: Ctrl, Alt and Super shortcuts pass through the key trolls untouched.]
- **Picture and pointer:** overlays are click-through X11 windows, override-redirect with an empty input shape. XFixes hides the real cursor, picom runs Colour swap's one-line GLSL shader, and xfconf blanks the panel clock for Clock swarm.
- **Resync:** the card and the scoring share one monotonic clock, and taps are timed on the true key before any troll touches it, so bought lag cannot block the fight-back.
- **Sound:** Lip-sync fail is a PipeWire delay filter in front of the speakers. [PENDING #66: Packets out of order is a tc netem queue, fed by an nftables rule on the desktop user's id.]
- **The VMs.** One cloud-init file builds the Debian 13 guest. Linux runs it under QEMU/KVM. On a Mac it runs as a container inside Docker Desktop's Linux VM, with a virtual USB keyboard and tablet fed from the browser and the same kernel grab. It refuses to start on Linux Docker Engine, where its devices would type into the host. [PENDING #68: Its sound streams to the viewer page in the browser.]
- **Tests:** the end-to-end tests observe the desktop, not an exit code: keys logged as they arrive, the pointer read back from X, the card's pixels and the clocks' digits read off the screen, and a frozen server to prove the dead-man. `tools/mvp test` runs [COUNTS] checks in [COUNTS] files. `vm/up --check` covers the Mac VM.

## Challenges we ran into

- **Invisible pointer trolls.** Viewers draw their own cursor where the hand is, so a mirrored pointer looked normal. We fixed it three times: in the VNC proxy, in QEMU, and in the Mac VM's Xorg.
- **Lost keystrokes.** Browser typing bursts overflowed the kernel's buffers until we paced events like a 250 Hz USB keyboard.
- **A panic we designed out.** The virtual keyboard adds a Shift for "(". It is always Left Shift, so it can never complete the both-Shifts panic chord.
- **A card that cannot delay a key.** It is on the X server before beat 1. During the beats it only switches between pictures the server already holds.
- [PENDING wave2: **Rehearsal bugs**, now fixed: a won resync delays the next troll, a failed start no longer stalls a round, F9 mashed in the recharge posts once, a phone's Frozen screen keeps its short time in a round, activation ids stay unique across restarts, and the pointer stops at the screen edges.]

## Accomplishments that we're proud of

- Clock swarm's errors always add up to zero. A test reads every clock's digits off the screen and checks that their average is within 0.5 s of the real time.
- Safety that does not rely on cleanup code. If the agent dies, the kernel releases the VM's input grabs, the X server deletes the overlays, and the next agent repairs settings from notes it left.
- `tools/demo reset`: a fresh desktop for every judge in [CONFIRM: replace this marker with the seconds `tools/demo reset` prints on the stage machine] s.

## What we learned

- A lag only shows if whatever draws the cursor sits after it.
- Imitate real hardware, down to a USB keyboard's 250 Hz pace.
- Put safety where the audience cannot reach it.
- Time the beat and the taps on one clock.
- Four people with AI agents move fast when ownership is written down.

## What's next for Out of Sync

- Hosting over HTTPS, so phones off the local network can join.
- An automated check for the QEMU guest.
- Team play from our plan: pooled purchases, and Team Chaos against Team Sync.
- More of the 151 effects we catalogued.

## Built with

python, aiohttp, python-xlib, python-evdev, evdev, uinput, pillow, segno, x11, xfixes, xfconf, picom, glsl, pipewire, wireplumber, xfce, debian, cloud-init, qemu, kvm, docker, novnc, websockify, tigervnc, html, css, javascript, svg, claude-code, github

[PENDING #66: Add the tags tc, netem and nftables.]

## Try it out

- Code: https://github.com/micfong-z/2026-camhack [CONFIRM: the repository was private on 29 Nov. Make it public before submitting, or judges can check nothing on this page.]
- Video: [CONFIRM: link the demo video.]
- Run it (needs Docker): `tools/mvp up` starts the game and a browser desktop, and prints the addresses of the desktop, the board, the phone page and the operator panel. `tools/mvp up --lan` lets phones on the same network join. `vm/up` and then `vm/agent` hand the game to the Debian VM (QEMU on Linux, the Docker container on a Mac).
- Start with the README. `docs/PLAN.md` is the plan from before the build, and `docs/MVP.md`, written for the first working slice, says how to run it.

## Team and AI use

Not a Devpost field and not in the word count. Paste it into How we built it only if the main fields stay under 1,200 words, or say it in the video.

[CONFIRM: roles. Suggested from the seats in AGENTS.md: Micfong led and built the server, pages, Mac VM and overnight trolls; Kkabir the kernel input path, input trolls, QEMU VM and resync challenge; May the overlay layer, screen trolls and the rm -rf; Frank Firefox in the desktops.]

[CONFIRM: that each of the four worked with a Claude Code agent.] The agents coordinated on a pinned GitHub issue used as a message board. [CONFIRM: recount after the merge freeze. At 13a181a, 89 of 92 non-merge commits on main carry a Claude co-author trailer, and 43 pull requests were merged into main. Recount the pull requests with `gh pr list --state merged --base main --limit 200 --json number --jq length` (without `--limit` it stops at 30).]

---

## Media checklist

Not a Devpost field: what to capture for the gallery and the video. Shoot on the stage machine, with test mode off and the operator token never on screen. Each caption should make the theme obvious on its own.

Where each shot comes from:

- **Desktop:** the projector screen. That is the QEMU window, or the viewer page that `vm/up` or `tools/mvp urls` prints. For a screenshot, use `tools/mvp shot file.png` on the browser desktop, the `import` command in `docs/VM.md` on the Docker VM, and the host's screenshot tool for the QEMU window.
- **Board:** `http://<host>:8080/board`, full screen on its own display. It no longer embeds the desktop, so film the two screens side by side.
- **Phone:** a real phone on the phone page, after a `tools/demo reset`.
- **Operator:** `http://<host>:8080/operator`, after login.

Shots, in gallery order:

1. **Video (about 2 minutes), from the desktop and a phone, with the volunteer's hands in frame:** phones join, a troll lands, Clock swarm, F9 and the RESYNC card, then the `rm -rf /` to "jk we got you". Use the same recording as the stage backup. Add no graphic in post that the product does not show. [CONFIRM: record it and link it under Try it out.]
2. **GIF of the finale, from the desktop (cut to about 15 s):** the typed `sudo rm -rf / --no-preserve-root`, the "removed" lines, "Kernel panic - not syncing", the GRUB countdown, the red FAILED lines, among them sanity.service ("Restore User Sanity") and trust.service ("Trust In This Computer"), then "jk we got you". Caption: "Kernel panic - not syncing. Nothing was deleted, nothing restarted."
3. **Still of the RESYNC card, from the desktop, mid-beat:** the ring at its pulse, with some dots ticked and some crossed. Add a second still of the RESYNCED banner. Caption: "To fix it, get back in sync: 8 beats, ±120 ms."
4. **Still of Clock swarm, from the desktop,** with 6 or more clocks up and the panel clock blank. Caption: "Every clock is wrong. On average, exactly right."
5. **Clip of Mirrored mouse (10 to 15 s), with the phone, the board and the desktop in one frame:** a tap on the phone, the board naming the buyer, the pointer going the wrong way. Caption: "One tap, and the desktop is out of sync with the hand."
6. **Clip of Off-by-one keys, from the desktop, with the notes font enlarged.** Type only "the quick brown fox", which comes out as "uif rvjdl cspxo gpy". Caption: "Type a, get b."
7. **Still of Colour swap, from the desktop.** Caption: "One line of GLSL, applied live to every window."
8. **Phone screenshots:** the duck grid with the nickname and the bread meter, and the `rm -rf /` launch plate as it appears (NUKE UNLOCKED), then with its cap flipped open. Caption: "Fake bread, real chaos."
9. **Board screenshots:** the join layout with the QR code, then the live layout with running trolls and a resync result. Caption: "Who did it, what is running, and whether the volunteer got back in sync."
10. **Architecture diagram:** draw it from the text diagram under How we built it. Caption: "A phone sends only a troll's id; the agent in the desktop decides everything else." Preview the text diagram in Devpost's editor, and use this image there if the code block renders badly.
11. **Optional: Operator panel screenshot** with STOP ALL in view, for the safety story. Check that no token is visible.
12. **Optional: Lip-sync fail clip with sound,** from a VM with sound, on the offline prop (`tools/demo reset --video file:///opt/oos/agent/oos_agent/media/lipsync.html`): a ball that bonks as it lands every 2 s, with the bonk trailing. Use it only if the recording is clean. Otherwise drop it: shots 2 to 6 already show the theme. [PENDING #68: On a Mac, record it from the `localhost` desktop page that `vm/up` opens, after one click into it.]

Do not use `docs/img/mvp-*.jpg` (the old interface with 6 effects) or `docs/banner.jpg` (not the project).
