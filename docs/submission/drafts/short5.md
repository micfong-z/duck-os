# Out of Sync: the 5-minute shortlist presentation

Written against `main` at e639d88 (Sun 29 Nov, 00:38). The duck redesign (#43) is not merged. Everything below runs on main today unless it is marked. Check every [CONFIRM] in rehearsal or after hacking ends at 14:30.

**The shape:** a live show with no slides. A teammate types four words and they come out wrong. The room knocks the computer out of sync from their phones, and he wins one troll back by tapping on the beat. Then the whole machine gets fake-deleted, we explain how it works, and one key chord switches everything off.

**What each part is for:**
- Concept (30%): the theme lands in the first 20 seconds, when typed text visibly comes out wrong. It lands again at 1:30, when the only way to fix the computer is to get back in sync with a beat.
- Execution (50%): it runs live on a real Linux desktop, with our agent working at the kernel's input layer and strangers in control. We say one measured number, and the close shows the safety stop working.
- Presentation (20%): the whole room takes part, and the talk has one arc: out of sync, fight back, the big scare, back in sync.

## Roles [CONFIRM names]

| Role | Suggested | Job |
|---|---|---|
| MC | Micfong | Talks the room through it, reads the feed aloud, counts in the resync challenge, starts the close on time |
| Volunteer at the keyboard | Kkabir | Types, does the F9 challenge, explains the input path, presses the panic chord in the close |
| Operator | May | Runs the operator panel on her own phone or laptop (never on the projector): fires the cold open, sets up the challenge, runs the backstop finale and the close, gives the one-liners, explains the rm -rf |
| Room runner and timekeeper | Frank | Helps people join in the aisle, holds the metronome to the mic for the challenge, holds the stopwatch, signals at 1:30, 2:25, 2:40, 4:17 and 4:30 |

A teammate sits at the keyboard because bringing up a stranger costs 15 to 20 seconds, and whoever is at the keyboard must know the panic keys and the F9 count-in. Use an audience volunteer only if rehearsal finishes under 4:20, and even then Kkabir does the F9 challenge and the panic chord [CONFIRM]. At least two of us are visibly working at every moment.

## Before you go on (10 to 15 minutes)

1. Connect the stage laptop to the projector in extended mode, not mirrored, so nothing on the laptop's own screen can reach the projector.
2. Join the venue Wi-Fi, then run `tools/mvp up --lan`. The QR code encodes this machine's address on whatever network it is on, so run this at the venue and not at your desk. If the firewall asks, allow incoming TCP 8080 so phones can connect.
3. Start the desktop with `vm/up`, then `vm/agent`. The pill on the board must say the desktop is online. [CONFIRM the stage machine: QEMU on Kkabir's Linux laptop, or the Mac Docker backend, which runs the same Debian guest as a container on Docker Desktop.]
4. Set up the screens. The default is two windows, which works whether or not #43 merges:
   - The desktop goes on the projector. On QEMU that is the QEMU window. On the Mac Docker backend, open the **Desktop only** address that `vm/up` prints. Don't type a `localhost` address by hand, because the desktop only connects with the token that the printed address carries.
   - The board (`http://localhost:8080/board`) goes full screen on a second display the room can see [CONFIRM there is one]. With only one projector, put the desktop on the left two thirds and the board on the right third.
   - On main only, `vm/up` also prints a **Stage** address that puts both in one window. #43 removes it if it merges.
   - Put every browser window in full screen before it reaches the projector. The desktop's address carries its token, and anyone who copies it can use the desktop.
5. On the projector display, keep a browser tab open at `http://localhost:8080/qr.svg` for the join moment, ready to bring to the front. The QR card on the board may be too small to scan from the back of a big room [CONFIRM from the back row]. Zoom the tab if the code doesn't fill it. The tab shows only the code; the address is printed under the QR card on the board.
6. On the operator's device, log in to the operator panel within the hour before the slot. The login lasts 4 hours, and after that STOP ALL stops working. Then set it up:
   - **Test mode OFF.** In test mode every troll asks to stay on for an hour, and the agent allows it because `vm/agent` starts it with `OOS_ALLOW_TEST_MODE=1`. Five purchases would fill the desktop and refuse every phone after that.
   - **Max at once: 5.** Phones grey out every buy button once this many trolls are running.
   - **Don't start a round.** In a round every troll stays on for up to 10 minutes and the computer adds one of its own every 30 seconds, so the desktop fills and stays full.
   - Press STOP ALL once to check it works, then Resume.
7. Put mousepad with `notes.txt` in front, with the cursor on a fresh empty line at the end and the font enlarged for the back row [CONFIRM the size]. Click into the desktop so the keyboard goes to it.
8. Metronome: the runner sets a metronome app to 100 bpm with triplets (three clicks per beat, the first one accented). Check the room can hear it held to the MC's mic [CONFIRM a mic or a speaker]. Nothing on main shows or plays the beat to the volunteer, so this metronome is the only beat anyone hears. With no mic, Kkabir wears one wired earbud from the metronome phone, and the runner taps the beat on the desk where the room can see it.
9. Smoke test with two phones on the venue Wi-Fi, not a team hotspot, and make at least one of them a phone that isn't ours. No real phone is on record as having scanned the QR code and joined over the LAN [CONFIRM one has before the day]. Scan the code, then buy Drifting windows (20). If either phone can't load the page, switch to fallback rung 2 now rather than on stage.
10. **Press New round last.** It puts every wallet back to 50, clears cooldowns and locks the rm -rf again.
11. While the room settles, the runner asks everyone who wants to play to join the venue Wi-Fi now, before the clock starts.
12. Say it out loud as a team: both Shift keys + Esc on the keyboard, STOP ALL on the operator panel, and nobody presses F9 while the rm -rf plays.

## Run sheet

| Time | Segment | On the projector | Who |
|---|---|---|---|
| 0:00–0:20 | Cold open | The desktop with mousepad in front | MC talks; Volunteer types; Operator fires Off-by-one keys on "Watch" |
| 0:20–0:50 | Everyone joins | The full-screen QR tab, then back to the desktop at 0:45 | MC; Volunteer switches windows; Runner helps in the aisle |
| 0:50–1:30 | The room trolls | The desktop going wrong; on the board, the Running now rows and the feed with nicknames | MC reads the feed; Operator gives one-liners; Volunteer keeps typing |
| 1:30–2:00 | Fighting back, with the audience paused | Colour swap, then the challenge result in the feed | Operator pauses and fires the target; Runner holds the metronome to the mic; MC explains and counts in; Volunteer presses F9 and taps |
| 2:00–2:25 | The unlock, with the audience open again | The desktop going wrong | Operator presses Open audience; MC announces the rm -rf card |
| any time from about 0:55 | The room fires rm -rf / (about 45 s) | Terminal, kernel panic, fake reboot, desktop back, "jk we got you" | Rule 1 |
| 2:25–3:15 | Backstop finale, only if the rm -rf hasn't played | The full rm -rf sequence | Operator fires it on the MC's cue |
| 3:15–4:17 | How it works, from whenever the show ends | A calm desktop, with Mirrored mouse during Kkabir's lines | May, Kkabir, Micfong; add the extras if it starts before 3:00 |
| 4:17–4:43 | Close | Two trolls, then the panic chord, then the board reading "Everything is in sync." | Operator fires; Volunteer presses the chord; MC closes |
| 4:43–5:00 | Spare | | |

**The worst case is the backstop path.** The operator fires at about 2:30, and the show ends at about 3:15 if it takes the 45 seconds budgeted. How it works is about 155 spoken words, so about 62 seconds, and the close takes about 26. That ends the talk at about 4:43 and leaves about 17 seconds.

The rm -rf card appears on every phone once five trolls have run, counting the whole room, and it costs 80. A phone that joined at 0:25 and saves can afford it by about 0:55, so the room may fire it at any time. The MC only announces it at 2:00, after the fight-back, so that the scare is more likely to come third.

**Rule 1:** whenever the rm -rf starts, three things happen:
- Whoever is talking stops.
- The operator presses Pause audience at once, if the room isn't already paused.
- Nobody presses F9 or mentions the green Re-sync button until "jk we got you" closes.

The reason: the phone's Re-sync ends the oldest troll, and the server doesn't skip the rm -rf. The trolls it pauses keep their timers running and expire during the show, so the rm -rf soon becomes the oldest, and one Re-sync would end it mid-panic. F9 aims at the newest troll, which is the rm -rf when it starts. When "jk we got you" closes before 2:40, press Open audience and carry on with the next segment you haven't done. Otherwise the room stays paused for the rest of the talk.

**Rule 2:** the room never stays open after 2:40. A room-bought rm -rf comes off cooldown about 110 seconds after it starts (50 s on, then a 60 s cooldown), and a second 45-second show in the middle of the talk would break the five minutes.

## Script

Stage directions are in italics. The spoken lines are written to be said aloud.

### 0:00 Cold open (20 s)

*The volunteer is at the keyboard with mousepad in front. The operator has Off-by-one keys ready in the Fire list.*

**MC:** This is a normal Linux desktop. Kkabir is going to type four words. Watch.

*On "Watch", the operator fires Off-by-one keys (10 s). The volunteer waits one second, then types `the quick brown fox`. It comes out as `uif rvjdl cspxo gpy`, and the feed shows "Operator unleashed OFF-BY-ONE KEYS". Keep to four words: the troll lasts 10 seconds, and a slow typist would finish a long sentence after it had gone.*

**MC:** He types A, the computer types B. That's a computer out of sync with the hands using it. Your turn.

### 0:20 Everyone joins (30 s)

*The volunteer brings the full-screen QR tab to the front.*

**MC:** Phones out. Join the venue Wi-Fi, not mobile data, and scan this. You get a made-up name and 50 credits, plus one more every second. Every card on your phone is a troll you can fire at Kkabir's desktop. The cheapest costs 20, the nastiest 80.

*Leave the code up in silence while people scan. The runner helps anyone who can't scan by showing them the address on his own phone; nobody reads it out. At 0:45 the volunteer switches back to the desktop and clicks into it.*

**MC:** *(the number on the board's pill)* phones. Go.

### 0:50 The room trolls (until 1:30)

*The volunteer keeps typing whatever happens. The MC reads nicknames and troll names off the feed as they land, and the operator follows each one with its one-liner from the table below.*

**MC (read whatever is really on the feed):** Wobbly Walrus unleashed Mirrored mouse.

**Operator:** Left is right and up is down.

**MC, once buy buttons start going grey:** If your buttons go grey, the desktop is full: five at a time. Wait for one to run out.

**MC, at about 1:15:** Feeling sorry for Kkabir? The green button costs 30 and puts the oldest troll back in sync.

| Troll (price) | One-liner |
|---|---|
| Drifting windows (20) | Every window wanders off and bounces off the edges. They all come back exactly where they were. |
| Keyboard lag (40) | Every key arrives more than half a second late. |
| Mouse lag (40) | The pointer follows his hand half a second late. |
| Stale click (40) | Clicks land where the pointer was a moment ago. |
| Backspace betrayal (40) | Backspace types the last letter again instead of deleting it. |
| Frozen screen (40) | The picture is frozen, but his typing is still landing underneath. |
| Lagging cursor (40) | The arrow you see trails his hand. Clicks land where his hand really is. |
| Stuttering app (40) | The app in front keeps freezing for a moment, again and again. |
| Colour swap (40) | Reds turn blue, greens turn red, blues turn green. That's one line of shader code. |
| Off-by-one keys (80) | Type A, get B. |
| Mirrored mouse (80) | Left is right and up is down. |
| Drunk cursor (80) | The pointer is on a rubber band: it overshoots and wobbles. |
| Layout drift (80) | The keyboard is turning into Dvorak one key at a time, most-used letters first. |
| Wrong-side cursor (80) | The arrow is drawn on the opposite side of the screen. |

### 1:30 Fighting back (30 s, audience paused)

*At 1:25 the runner comes to the front and starts the metronome. At 1:30 the operator presses Pause audience, then Stops one troll if five are running. Pause first: F9 waits behind any purchase the server is still processing, and even a fraction of a second's wait puts the count off the beat.*

**MC:** Phones down for this one. To fix his computer, Kkabir has to get back in sync: F9, then Space on eight beats of that click. Mashing loses points, and we time each tap before any troll touches the keyboard. Six clean taps, and the newest troll is gone.

*On "the newest troll", the operator fires Colour swap, or Drifting windows if Colour swap is already running. If both are running, she Stops Colour swap and fires it again. Either one's 20 seconds outlast the challenge, and a pass visibly puts the screen back. The runner holds the metronome to the MC's mic.*

*Once the colours have changed, the volunteer presses F9 on the last soft click before an accent. The MC counts the next three accents aloud: "Three, two, one." The volunteer taps Space on the fourth accent and the seven after it, one tap per accent. This works because F9 starts a silent 2-second lead-in: 0.2 s to the first accent plus 1.8 s, which is three beats at 100 bpm, puts beat one on the fourth accent. The feed shows "RESYNC ATTEMPT on COLOUR SWAP: tap Space on the beat!"*

*Optional, only if rehearsal shows the clapping doesn't drift:* **MC:** Team Sync, clap on the beat.

*If it passes, the colours come back and the feed shows "RESYNCED COLOUR SWAP (score/8, off by N ms on average)".* **MC:** Back in sync.

*If it fails, the feed shows "OUT OF SYNC (score/8, off by N ms): PENALTY!" and a penalty troll lands even with the audience paused.* **MC:** Out of sync. Penalty troll, on the house.

*There is one attempt: the next one waits 20 seconds. If no "RESYNC ATTEMPT" line appears, skip straight to the unlock. A failed challenge has a 3% chance of picking the rm -rf as its penalty. If that happens, it is the finale: follow rule 1 and keep the audience paused.*

*If a beat display on the desktop is merged to main and rehearsed [CONFIRM], keep everything above the same. The metronome stays, so the room still hears the beat.*

### 2:00 The unlock (until 2:25)

*The operator presses Open audience. If the rm -rf has already played, the MC says only "Phones back on" and the room trolls until 2:40.*

**MC:** Phones back on. One more thing: after five trolls, a new card unlocked. It's called R M dash R F slash, and it costs 80. Whoever saved up: you know what to do.

### The finale: rm -rf / (about 45 s, whenever it starts)

*The operator presses Pause audience the moment it starts (rule 1). If it hasn't played by 2:25, the operator fires it as the backstop. First Pause audience. Then, if five trolls are running, Stop any one of them, because the limit of five applies to the operator too. Then fire rm -rf / on the MC's last word:*

**MC:** We've paused your phones. There's one troll we always keep for last.

*On either path, nobody speaks once it starts, except for two lines. The terminal types `sudo rm -rf / --no-preserve-root`, file names scroll past as "removed", and the screen turns into a kernel panic. The machine appears to restart (BIOS, GRUB, a boot log), a login types itself, and the desktop comes back exactly as it was. Finally a terminal says "jk we got you".*

- *On the kernel panic screen:* **MC:** "Kernel panic, not syncing." That's the real Linux message. Even Linux is on theme.
- *On the boot log, as the red lines appear (say them from memory; they go by fast):* **MC:** "Failed to start: Restore User Sanity." "Failed to start: Trust In This Computer."

*Then silence until the "jk we got you" terminal has closed and the laugh has died. The closing line calls back to the second red line.*

*Budget 45 seconds for the show. The only source for its length is a code comment that says about 41 [CONFIRM with a stopwatch on the stage machine]. Nothing else can start while it plays. The volunteer's keys are ignored during the fake crash and reboot, but both Shift keys + Esc still stop everything.*

### 3:15 How it works (about 60 s; up to 95 s if the show ended early)

*The desktop is calm. The trolls that were running when the rm -rf began were paused with their timers still running, so most have ended.*

**May:** Nothing was deleted, nothing restarted, and nothing reached a shell. The crash and the reboot were pictures over the desktop.

*As Kkabir starts, the operator fires Mirrored mouse (10 s). While he talks, Kkabir sweeps the mouse toward the top-left corner a few times, and the pointer heads for the bottom right.*

**Kkabir:** Every key and mouse movement goes through our agent, at the kernel's input layer. It grabs the real keyboard and mouse, runs each event through your trolls, and re-sends it through virtual devices. With no troll, a key gets through within five milliseconds. Ask for 600 milliseconds of lag, and we measure 605.

*Those figures were measured on the Mac Docker backend (PR #49, Apple M4 Pro) and have not been re-run. If QEMU is the stage, Kkabir puts "On our Mac build," in front of "with no troll" [CONFIRM, or measure on the QEMU guest before judging].*

**Kkabir:** The pointer trolls were invisible at first: the viewer drew its own arrow at your real hand, so a mirrored pointer looked normal. Now the machine draws its own, and on our Mac build a check proves a hidden pointer leaves the screen identical to bare wallpaper.

**Micfong:** That's why it's safe with strangers. Phones only send a troll's name, never text or numbers. Every troll has a timer, and if the machine loses our server for ten seconds, it switches everything off.

*If the show runs on the Docker demo desktop instead (fallback rung 4), Kkabir's first line becomes: "Every key and mouse movement goes through our agent, which sits in the connection between the viewer and the desktop. With no troll, a key gets through within five milliseconds. Ask for 600 milliseconds of lag, and we measure 638." In the pointer line, replace everything after "looked normal" with: "Now the desktop paints the pointer into the picture itself."*

*Extras, only if How it works starts before 3:00. They go after Micfong's line:*

**Kkabir:** And nothing depends on cleanup code. If our agent crashes mid-troll, the kernel hands back the keyboard and mouse, and the X server deletes every picture we drew.

**Micfong:** Our four Claude agents coordinated on one GitHub issue that we used as a message board.

*Optional insert [CONFIRM: only if the clock swarm is merged to main and rehearsed; it has been announced on the board but isn't built]: the operator fires it during Micfong's line, and Micfong adds: "Every clock on that screen is wrong, and their average is exactly the right time."*

### 4:17 Close (about 26 s)

*By now every troll has run out, so give the stop something to undo.*

**MC:** Last one.

*The operator fires Colour swap, then Drifting windows. The screen recolours and the windows start to wander.*

**MC:** And the off switch: both Shift keys and Escape.

*Kkabir presses both Shift keys + Esc where the front row can see. The colours come back, every window returns to its place, the board's pill says STOPPED, and Running now reads "Everything is in sync." [CONFIRM in rehearsal on the stage path, and that Esc doesn't knock the browser out of full screen and show the desktop's token.] If nothing stops within 2 seconds, the operator presses STOP ALL.*

**MC:** We're Micfong, Kkabir, May and Frank, each with a Claude agent, and this was Out of Sync. We can put your keyboard, your mouse and your screen back in sync. Your trust in this computer, though: failed to start.

*If the rm -rf never played, the callback has nothing to land on. Use this instead: "Thanks for trolling with us. Everything is back in sync. For now."*

*After the slot, the operator presses Resume and then New round, so the next demo starts clean.*

*The longer story of how four people and their agents worked through one message board belongs to Q&A Q5.*

## Getting the whole room in

- **One action for everyone:** scan and tap. There is no typing and no account. Names are generated, so nothing a stranger types ever reaches the projector.
- **Names on the big screen:** every purchase puts the buyer's made-up name on the board ("Wobbly Walrus unleashed MIRRORED MOUSE"). Reading those aloud is where the laughs are.
- **The phone count:** the pill on the board counts phones. Say the number when it peaks.
- **A race:** only five trolls run at once, so buy buttons go grey while the desktop is full, and a troll that has just ended shows a cooldown. Call it a race for the slots.
- **Saving up:** the rm -rf costs 80, so someone has to hold their credits for about 30 seconds. Its card appears on every phone once five trolls have run, often within seconds of "Go", and nothing stops an early buyer. Whoever buys it gets their name on the board as the person who deleted the computer. The MC holds the announcement until 2:00, after the fight-back.
- **Picking a side:** the green Re-sync button costs 30 and helps the volunteer. The MC mentions it at about 1:15 and never while the rm -rf plays.
- **The beat:** with the metronome on the mic, the whole room hears the volunteer's rhythm test, and Team Sync can clap along if rehearsal says that helps.
- **The runner** walks the aisle and helps anyone whose phone won't join.

## If it goes wrong

### The network: a fallback ladder

The spoken script stays the same on every rung. Only the person pressing the buttons changes.

1. **Venue Wi-Fi (plan A).** Phones and the stage laptop must be on the same network, and the network must let phones reach the laptop. Many venue networks block that, and only the smoke test will tell you. Phones on mobile data can never reach it.
2. **A team hotspot.** Put the stage laptop and the four team phones on one phone's hotspot. Rerun `tools/mvp up --lan` after switching so the QR code shows the new address. If that restarts the game server [CONFIRM], the operator panel is logged out and every phone gets a new name and a fresh 50 credits: log in again and reload the team phones. The desktop's address changes too, so reopen the one that gets printed (on the Mac Docker backend, `vm/up` prints it) [CONFIRM whether `vm/agent` must be rerun too]. A hotspot takes only a handful of devices [CONFIRM the limit], so the room shouts instead of scanning. Skip the QR tab and give the join segment's 30 seconds to the trolling.
   **MC:** Your phones can't reach us, so shout. Mirrored mouse or drunk cursor?
   *Team phones buy the loudest answer, and the operator fires from the Fire list.*
3. **No network at all.** Everything runs on the stage laptop: `tools/mvp up` without `--lan`, with the operator panel at `http://localhost:8080/operator` in a window on the laptop's own screen, never on the projector. The room shouts and the operator fires. [CONFIRM in rehearsal with Wi-Fi switched off.]
4. **The stage machine dies.** Play a backup recording of the cold open and the finale from another laptop and narrate the same script. [TO DO before 14:30: this recording doesn't exist yet. Record one full run on the stage machine with a stopwatch going; the same take can serve as the 2-minute Devpost video.] If only the VM fails and there is a minute to spare, `vm/agent stop` hands the game back to the Docker desktop; then open the Stage address that `tools/mvp urls` prints [CONFIRM this works with the VM down].

### Other problems

- **Something is stuck on screen:** press both Shift keys + Esc on the keyboard, or STOP ALL on the operator panel. Then press Resume.
- **STOP ALL does nothing:** the operator login has probably expired, because it lasts 4 hours. Use the panic chord, then log in again.
- **The board says the desktop is OFFLINE:** the agent switches every troll off by itself after 10 seconds without the server. If the desktop isn't back within 15 seconds, go to rung 4.
- **The game server restarts:** it logs the operator panel out and forgets every wallet. Log in again, and phones reload to rejoin with new names.

## Cut points

- **1:30 and you are behind:** do Fighting back anyway, because it is the theme, but drop "Mashing loses points, and we time each tap before any troll touches the keyboard."
- **2:25:** if the rm -rf hasn't played, the operator fires it now (Pause audience, Stop one, Fire).
- **2:40:** the room closes, whatever is happening (rule 2).
- **The rm -rf ends after 3:20:** in How it works, skip the pointer paragraph.
- **How it works starts before 3:00:** add the extras.
- **4:30:** whatever is happening, the MC starts the close. From 4:30 on, use the short close: skip "Last one" and the two trolls, go straight to "And the off switch", the chord and the closing line (about 20 s). The closing line is the last thing said before 5:00.

## Variant: if the duck redesign (#43) is merged and demoed [CONFIRM each line]

Use this wording only if main serves the new pages. Today it serves the plain ones.

- Credits show as bread, at 10 credits to 1 bread. The join line becomes: "You get 5 bread, and one more every ten seconds. The cheapest duck costs 2, the nastiest 8." The green button line becomes "costs 3 bread". The unlock line becomes "it costs 8 bread".
- Every troll is a duck. The rm -rf is a launch console with a clear cap: the first tap flips the cap and the second launches. The unlock line gains: "Flip the cap, then press." In the working copy, phones also show a "NUKE UNLOCKED" stamp when the card first appears.
- The redesigned board is a standalone full-screen page with no desktop frame, so the two-window layout in step 4 stays the default and the Stage address goes away.
- The redesigned board has a challenge panel whose beat is decorative and arrives late. Keep the metronome, and don't tell the volunteer to watch the board.
- Check that the redesigned phone still greys out at Max at once, and reword the "buttons go grey" line to match what it shows. Check that the operator panel still has every button this script names: Pause audience, Open audience, Stop, Fire, STOP ALL, Resume and New round.

## Confirm before going on

- Roles and names.
- The stage machine, a second display for the board, and the layout.
- A mic for the metronome, and that F9 passes twice in a row on the stage machine with this script's set-up (audience paused, Colour swap as the target, the triplet count-in).
- Whether a beat display for F9 is on main. If it is, keep the metronome anyway.
- That the panic chord works through the stage path, and that Esc doesn't drop the browser out of full screen.
- Whether the duck redesign is on main.
- That the rm -rf plays in full on the stage machine, and how long it takes by stopwatch. The QEMU check at 00:46 covered only the 14 other trolls, and Frank's report of 11 failing `e2e_terminal` checks on a Debian 13 host with Docker Engine 26.1 has no reply yet. Record that run as the backup.
- That the board reads "Everything is in sync." after the chord, and that Colour swap and Drifting windows both undo.
- The venue Wi-Fi name, and that a phone that isn't ours can open the address on it.
- A fresh operator login within the hour before the slot, with STOP ALL tested.
- The hotspot's device limit, whether rerunning `tools/mvp up --lan` restarts the server, and whether `vm/agent` needs rerunning after the address changes.
- An offline run with Wi-Fi switched off.
- The backup recording.
- An editor font readable from the back row.
- Kkabir's measured numbers: they come from the Mac Docker backend (PR #49) and were not re-run. On a QEMU stage, keep "On our Mac build" or measure there first.
- Any numbers you add to the script. As of 00:38 Sunday: 15 trolls on main, 33 merged pull requests, 77 commits. Audio lag, packet reordering and the clock swarm have been announced on the board but aren't on main. Recount after 14:30.