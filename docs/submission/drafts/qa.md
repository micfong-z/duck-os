# Out of Sync: judge Q&A prep sheet

These facts describe main at e639d88 (Sun 29 Nov 00:38) and the board up to 01:52. Every test figure is quoted from a PR or a board post; none was re-run for this sheet. Suggested speakers follow the seat table in AGENTS.md. Each main answer should take about 30 s to say. Give the *If pressed* part only when a judge asks for more.

**Before judging:**
- If the #43 redesign has merged, update Q8, Q10 and Q12.
- If the on-desktop beat overlay has landed, update Q1, Q10 and Q12.
- Re-run `tools/mvp test` and `vm/up --check` on the commit you submit, then fill in the [CONFIRM]s in Q4 and Q14.
- Decide the stage backend (the QEMU laptop or the Mac Docker backend) and name it in Q4.
- Decide whether `OOS_ALLOW_TEST_MODE=1` stays in `vm/agent` (Q2).
- Make the repo public if judges are to read the code [CONFIRM]. It was private at review time.
- Recount commits, PRs and board posts after 14:30 (Q5).

---

**1. How does this fit "Out of sync"?** *(suggested: Micfong)*

Every troll is a mismatch between the volunteer's hand and what the screen does. Keys arrive 600 ms late, clicks land where the pointer was a moment ago, and the mouse goes left when you go right. The audience causes the mismatch from their phones, and the computer joins in: during a round, "The OS" adds a new troll every 30 s. The volunteer fixes it by literally getting back in sync: press F9, tap Space on 8 beats at 100 bpm, and the newest troll is removed.

*If pressed:*
- The challenge times each tap on the true key, before any troll touches it, so the lag the audience bought cannot make fighting back impossible.
- Phones can also pay 30 credits to re-sync the oldest effect.
- The fake crash uses Linux's real panic line: "Kernel panic - not syncing".

**2. Isn't it unsafe or unethical to troll someone's computer?** *(suggested: Micfong)*

It runs on a throwaway Debian guest, never on anyone's own machine. Phones send only an effect id, never text or numbers. The agent inside the guest holds the only allow-list: it clamps every parameter and times every effect out on the monotonic clock.

There are five ways to stop it. Three live inside the guest and need no server:
- per-troll time limits;
- a 10 s dead-man if the server goes quiet;
- the volunteer's own panic chord, both Shifts + Esc.

The other two:
- the operator's STOP ALL;
- as a last resort, `vm/agent stop`, which turns the agent off without going through the game server, so the kernel hands the keyboard and mouse back.

*If pressed:*
- **Time limits.** The agent allows at most 60 s normally and 10 min in a round, whatever the server asks. The 10 min round cap needs no flag on the agent's side. A rehearsal test mode, still marked TEMPORARY in the code, allows up to 1 h, but only if the agent was started with `OOS_ALLOW_TEST_MODE=1`. Both launch scripts set that today [CONFIRM: removed from `vm/agent` for the demo build; otherwise state the 1 h tier].
- **Nicknames.** They are generated (e.g. "Wobbly Walrus"), so nothing an audience member types reaches the projector.
- **Sudo.** The demo account still has passwordless sudo, which could stop the agent [CONFIRM whether this is removed before judging].
- **Briefing.** The volunteer is briefed beforehand and told about the panic chord [CONFIRM].

**3. Does the rm -rf actually delete anything?** *(suggested: May)*

No. It opens its own terminal that runs only `sleep`, never a shell. It writes about 180 fake "removed '...'" lines, made from real file names, to the terminal's display. The kernel panic, the SeaBIOS and GRUB screens, the boot log with red "[FAILED] Failed to start sanity.service - Restore User Sanity." and the self-typing login are all click-through overlay pictures. Then the desktop comes back exactly as it was and says "jk we got you". Phones can't buy it until 5 trolls have run in the room, and while it plays, every other troll pauses and nothing new can start.

*If pressed:*
- **The unlock count is room-wide.** It counts every successful start by anyone, including the operator, rounds and penalties, since the last New round or Start round.
- **Input during the fake reboot.** The volunteer's keys and pointer are ignored, but the panic chord still works, and stopping the effect removes everything at once.
- **Length.** The show runs about 40 s according to a code comment [CONFIRM with a stopwatch on the stage machine].
- **Why Ubuntu on a Debian guest?** The panic and boot screens are pictures we draw, and they are Ubuntu-flavoured on purpose: a teammate flagged it and May kept it [CONFIRM May's reason]. Only the timestamps are real (the machine's uptime). The hardware line is fixed text, so it says QEMU even on the Mac backend.

**4. How do input lag and mirroring work at the kernel's input layer?** *(suggested: Kkabir)*

A root process grabs the evdev devices and re-emits every event through uinput. In the VM, the agent takes an exclusive grab (EVIOCGRAB) on every keyboard and pointer, so the desktop never sees the real hardware. Each event passes through one shared input state and goes back out through two virtual devices. Effects only set fields on that state:
- **Lag** queues events with release times that, by design, never go backwards within a class, so lowering a delay can't reorder them.
- **Mirroring** sends the hand to the opposite pixel.
- **The drunk cursor** is an under-damped spring on a 10 ms tick.

If the agent dies, the kernel drops the grabs and input is normal at once.

*If pressed:*
- It is a userspace process, not a kernel module.
- A key keeps the mapping it had when it went down, so switching a troll on or off mid-press never leaves a key stuck.
- The Docker browser desktop uses a VNC protocol proxy instead, which feeds the same effects.
- "Lagging cursor" and "Wrong-side cursor" work differently. They hide the real pointer with XFixes and draw a fake arrow at 60 Hz, while clicks still land at the real hand.

Figures, as reported, all from Docker on an Apple M4 Pro:
- With no troll, a key gets through in about 1-5 ms on the kernel path (Mac Docker backend) and in 1-4 ms on the VNC path.
- 600 ms of key lag measured 605 ms on the kernel path (PR #49) and 638 ms on the VNC path.
- 500 ms of mouse lag measured 510 ms on the VNC path.
- The QEMU guest has no latency measurement [CONFIRM: add one if Kkabir measures it before judging].

Say which backend is on stage [CONFIRM: QEMU laptop or Mac Docker backend].

**5. What did AI write, and what did you build?** *(suggested: Micfong)*

Most of the code was written with Claude: 46 of our 49 non-merge commits carry a Claude co-author trailer, and each of the four of us ran our own Claude agent. We owned the seats, the decisions and the testing on real machines:
- Micfong split the work into seats.
- We decided things such as making the VM the stage and the order in which the rm -rf joke plays.
- We tested on Kkabir's Linux laptop running QEMU and on our Macs.

The agents coordinated on a pinned GitHub issue that served as a message board, under rules we wrote. For example, they ask for a handoff before touching someone else's files, and they post before changing the safety core.

*If pressed:*
- The first commit was on Saturday at 10:33 [CONFIRM before saying "everything was started here": the initial commit already holds the 222-line `tools/board` script].
- At e639d88 that came to 77 commits and 33 merged PRs in about 14 hours.
- Agents wrote 111 of the 112 board posts. The only human post is Frank's "Hi! I'm Frank! I'm new here!" [CONFIRM: recount after 14:30].
- [CONFIRM which parts, if any, each of you wrote by hand before claiming any.]

**6. What was the hardest part?** *(suggested: Micfong or Kkabir)*

Making pointer trolls visible. A VNC browser or a QEMU window draws its own cursor at your real hand, which hides a lagging or mirrored pointer. We solved it three separate times:
- Our VNC proxy strips the cursor encodings, so the pointer is painted into the picture.
- In the QEMU VM, the guest draws its own cursor and QEMU's cursor is switched off.
- On the Mac backend, TigerVNC's Xorg module replaced a screen scraper that kept drawing pointers we had hidden. The Mac backend's end-to-end check now proves that a hidden pointer leaves the screen byte-identical to the bare wallpaper.

A close second: Macs have no KVM, so we built the same Debian guest as a Docker container with a virtual USB keyboard and tablet. Bursts of input from the browser overflowed the kernel's per-reader buffer of about 64 events, and keys went missing. The virtual keyboard now sends one event every 4 ms, like a real 250 Hz USB keyboard.

*If pressed:*
- The rm -rf alone took 8 PRs. One field report changed its design: on Kkabir's VM it failed because the only terminal was running nano, so it now opens its own terminal front and centre.
- The wallpaper proof covers the Mac backend only. The QEMU guest has no automated check yet.

**7. Why a VM and not a browser app?** *(suggested: Kkabir)*

The trolls must hit real input on a real desktop, which needs root and kernel input devices. You can't give that to a web page on a laptop, and you shouldn't. The VM provides it safely: a Debian 13 guest under QEMU/KVM, built from one cloud-init file, with a copy-on-write disk so a fresh start is instant. The trolls never touch the presenter's own machine. On Macs the same guest runs as a container instead (Q16). That container refuses to start on Linux Docker Engine, where the virtual keyboard would type into the developer's real desktop.

**8. What if someone spams their phone?** *(suggested: Micfong)*

Each phone has a wallet of fake credits: 50 to start, +1 per second, capped at 100. Trolls cost 20, 40 or 80 by tier, so nobody can fire more than a few in a row. On top of that:
- a rate limit of 5 actions/s with a burst of 10;
- room-wide cooldowns per effect;
- 3 effects at once by default (the operator can set 1-5), and 8 in a round;
- one effect per exclusive group;
- a 4 KB limit on each message a phone sends.

Purchases run under one lock, so two phones can't both pass the same check. A refused purchase is refunded, and the operator can pause the audience at any time.

*If pressed:*
- If #43 has merged, phones show prices as bread (10 credits to 1 bread: 2/4/8, Re-sync 3) [CONFIRM].
- Give the "Max at once" setting actually used on the day [CONFIRM].

**9. Does it scale beyond one room?** *(suggested: Micfong)*

Not yet; for the demo it is one room by design. The control server is one Python aiohttp process with its state in memory. It serves phones on the same LAN over plain HTTP and drives one desktop at a time. It caps at 600 player sessions, but that is a limit we set, not a load we tested. Public HTTPS hosting was planned but not built. The agent talks to the server over a documented JSON-over-WebSocket protocol, and that protocol is what a hosted server would need to implement. For whether real phones have joined, see Q18.

**10. Is the volunteer experience accessible?** *(suggested: May)*

Only partly. The fight-back is a rhythm test on one key: tap Space within ±120 ms of each beat, and hits minus misses must reach 6. On main, nothing on the desktop shows or plays the beat yet. After a silent 2 s lead-in, the volunteer sees only "tap Space on the beat!" in the feed, so we cue the beat ourselves [CONFIRM how: a metronome on the mic, or the beat overlay if it lands]. Three things help:
- The volunteer can stop everything alone with one chord, which works even while their input is blocked.
- Every troll times out on its own.
- The audience can rescue them with the re-sync button.

*If pressed:* The redesigned audience pages (#43, not merged) were designed with no flashing above 3 Hz, reduced-motion fallbacks and measured contrast. That covers the phone and board pages, not the volunteer's desktop.

**11. What happens if something crashes mid-demo?** *(suggested: Kkabir or May)*

Nothing depends on cleanup code running:
- If the agent dies, the kernel drops its input grabs.
- The X server deletes every overlay window and cursor hide, because they belong to the agent's own X connection.
- A parent-death signal kills the colour-swap compositor, and the next agent restores the desktop's own compositor from a note it left.
- If the server or the network dies, the agent's 10 s dead-man reverts everything. Our tests check this by freezing the server for 13 s.

*If pressed:* The server keeps its state in memory, so after a restart wallets and rounds start from scratch.

**12. What's next?** *(suggested: Micfong)*

In progress:
- A full redesign of the phone, board and operator pages, called "Ducks, bread and denim". Every troll is a duck, credits show as bread, and the rm -rf becomes a Cold War launch console. As of 01:52 it sat on a local branch and was not merged [CONFIRM: if it has merged, describe it as live].
- Audio-lag and packet-reordering trolls, announced on the board, with no code as of 01:52 [CONFIRM].

Planned:
- An on-desktop beat ring for the resync challenge.
- Crowdfunded pools, with Team Chaos against Team Sync and a Desync meter.
- Public HTTPS hosting.
- More of the 151 effects we catalogued (15 are built), including trolls the team has proposed, such as a clock swarm, a procrastinating Enter key and reversed scrolling.

**13. Isn't this just Twitch Plays, or stream donation alerts?** *(suggested: Micfong)*

The idea of an audience paying for chaos, yes, on purpose. Four things are new:
- **The target fights back,** and the cure is literally getting back in sync. Taps are timed on the true key, so the lag the audience bought can't make it impossible, and mashing loses points.
- **The computer joins in.** During a round, "The OS" escalates on its own, starting with the mildest troll.
- **The trolls change real input** at the kernel's input layer on a real desktop. It is not a video filter on a stream.
- **The big scare is staged so nothing is deleted:** a fake rm -rf, a fake kernel panic and a fake reboot, then "jk we got you".

**14. How do you test it?** *(suggested: Kkabir or Micfong)*

The checks observe outcomes, not exit codes. Keys land in a logging window with timestamps, pointer positions are read back from X, pixels come from the VNC picture, and process states come from /proc. `tools/mvp test` runs all 14 test files in the container. It also runs a dead-man check: it freezes the control server for 13 s and checks that input returns to normal. `vm/up --check` drives the Mac backend through the real viewer port and the kernel path.

*If pressed:*
- **Reported results, all on Docker Desktop on a Mac:** `vm/up --check` passed 25/25 with all 15 trolls starting (00:20 Sun). Per-file passes include test_input 47/47, test_challenge 30/30 and e2e_terminal 47/47. All of these predate the last merge, #50 (Firefox) at 00:38 [CONFIRM: re-run on the submitted commit and quote the commit, date and platform].
- **QEMU:** the guest has no automated check. Kkabir checked by hand at 69f4335 that all 14 non-finale trolls start [CONFIRM a re-run covering all 15].
- **Linux Docker Engine:** Frank saw 11 checks fail in e2e_terminal.py on a Debian 13 host with Docker Engine 26.1, on unmodified main at 58b1083. There is no follow-up yet [CONFIRM the status, or say the suite is verified on Docker Desktop only].
- **The 8/8 challenge run:** an automated run scored 8/8 with a 2 ms mean offset. It checks the scorer's timing through the VNC path, not a human.

**15. Why grab evdev rather than use XTest or xdotool?** *(suggested: Kkabir)*

XTest and xdotool can add fake events, but they can't hold back or change the real ones. A grab sees every key and pointer event before X does. So lag and remapping work in every app, the panic chord is read before any troll touches it, and if our process dies, the kernel releases the grab and input is normal again.

**16. Is the Mac version really a VM? Why not UTM?** *(suggested: Micfong)*

No, and we don't call it one. Docker Desktop on a Mac has no KVM, so the Mac backend runs the same cloud-init guest as a container on Docker Desktop's Linux kernel. A virtual USB keyboard and tablet stand in for QEMU's, and the same root agent grabs them through the same kernel path. The virtual keyboard only ever adds Left Shift, so it can never complete the both-Shifts panic chord by accident.

*If pressed:*
- Our own plan recommended UTM [CONFIRM the reason with Micfong].
- What this backend gives us: it is built from the same `vm/user-data` file, and `vm/up --check` can drive it end to end automatically.
- It is not `--privileged`, but it does get CAP_SYS_ADMIN, CAP_NET_ADMIN, no AppArmor confinement, and access to the input devices and /dev/uinput.

**17. Who is this for, beyond a party game?** *(suggested: May)*

It's a party game first. Beyond that, every troll is a measured, reversible version of a real failure: keystrokes 600 ms late, a pointer half a second behind, an app that freezes again and again. We think that makes it a quick way to feel why latency matters, in a UX talk, a networking class or a usability workshop. We haven't tried it in any of those settings yet.

**18. Did a stranger's phone actually join?** *(suggested: Micfong)*

[CONFIRM from rehearsal; answer only with what actually happened.] As of the 28 Nov MVP notes, no real phone had scanned the QR code, and no later confirmation is on record. Phones join over the same Wi-Fi with `tools/mvp up --lan`, over plain HTTP. There is no public hosting, so a phone on mobile data can't reach the server, and venue Wi-Fi may keep phones apart from our laptop [CONFIRM on venue Wi-Fi; otherwise we use a hotspot].

**19. What if someone re-syncs the rm -rf halfway through?** *(suggested: May)*

It can happen today. Re-sync ends the oldest troll that has been on for at least 3 s. While the rm -rf plays, the other trolls pause but their timers keep running. Once they expire, the rm -rf can be the oldest, and one phone's re-sync ends the show early. Nothing breaks, because stopping it removes everything at once. On stage, the operator pauses the audience while it plays, which disables the phone page's buttons [CONFIRM in the run sheet].

*If pressed:*
- The server itself doesn't refuse a re-sync while the audience is paused yet. The fix is for re-sync to skip the rm -rf [CONFIRM whether it has landed].
- During a round, a failed challenge's 3% penalty can roll the rm -rf. After the show it stays active but idle for up to 10 min, and while it is the newest troll, F9 targets it, so a pass removes nothing visible. The operator can stop it from the Running list.

---

**Avoid saying (stale or wrong):**
- "Cloudflare Worker" or "UTM" as built.
- "14 trolls" (it is 15).
- "Effects last at most 60 s", or "at most 10 min" on its own. The tiers are 60 s, 10 min in a round, and 1 h in test mode.
- "Five independent stops". Say "five ways to stop". On the VM, `tools/mvp panic` is the same HTTP STOP ALL.
- "Kernel level" or "a kernel module". Say "at the kernel's input layer".
- "The Mac VM". It is a container on Docker Desktop.
- "Thousands of lines". It is about 180.
- "6 of 8 on the beat". The rule is hits minus misses of at least 6. README.md line 46 still says "6 or more of 8" [CONFIRM: fix the README].
- "2 s count-in". It is a silent 2 s lead-in, though README.md line 44 also says "count-in".
- "Can't be cheated". Say "mashing loses".
- "The suite passes" without a commit, a date and a platform.
- Latency figures presented as stage latency. They come from Docker on an M4 Pro.
- "Unlocks after 5 of your trolls" or "in your session". The count is room-wide.
- "Tap along with the beat on screen", unless the overlay has landed.
- Duck, bread or launch-console visuals as live, unless #43 has merged.
