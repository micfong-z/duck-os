# Demo day

For the team at 09:00 and during judging (14:45 to 16:45: a 3-minute live demo at our table, repeated for each judge). Every fact here comes from the code on main (5edea87). Markers:

- **[CONFIRM ...]**: only a human can check it. Check it before judging.

Checked overnight on a fresh Docker VM: `vm/up --check` passed 35 of 35, `tools/demo reset` printed READY in 2 s, and Lip-sync fail, set to 800 ms, was heard about 832 ms late through the browser. The cue sheet below was then played twice on that VM by a script (a pass and a fail, `tools/demo reset --paused` between): F9 to result 7.3 s both times, the rm -rf show 40.3 s from Fire to its end, and the panic keys stopped everything and kept the round. Known glitch: when Clock swarm starts while Colour swap is on, the panel clock can stay visible (stale) and the dock can jump to the top left until the next reset. The QEMU guest has not been checked since #66 and #68 merged (section 2).

**Changed since that rehearsal** (29 November, before the 14:00 freeze; folded in below, and not yet played through as one run, so rehearse the marks again):

- **Clock swarm arrives by itself**, at a random moment 20 to 50 s into a round. It is off the phones, the round never escalates to it, and F9 passes over it.
- **The rm -rf is on the phones from the start** unless the Operator sets **Nuke unlocks after** (section 2). For this script, set it to 5.
- **The audience gets trolled too.** Phones (and the board) swap colours with Colour swap, phones turn upside down with Upside down and read backwards with Backwards typing, and JK WE GOT YOU fills every phone and the board when the rm -rf ends.
- **New trolls:** Upside down, Backwards typing, the two shell trolls that are always on, Duck invasion, and (once merged) Skipping audio and Laggy windows. See "New trolls" below.

The theme has to be obvious without explaining it. Every troll knocks the computer out of sync with the human: keys, mouse, picture, sound, time. The fight-back is literally getting back in sync. The finale's kernel panic says "not syncing".

## 1. The 3-minute demo

**Roles** [CONFIRM names]

- **Narrator**: the only scripted voice. Starts a stopwatch at 0:00 and keeps it face up.
- **Volunteer**: a teammate at the stage keyboard. Types the sentence, presses F9, taps Space and presses the panic keys. A judge gets the keyboard only after the 3 minutes.
- **Operator**: runs the operator panel on their own phone or laptop, never on a screen the judges can see. Runs the reset between judges (section 3).
- **Runner**: stands with the judges and hands each one a joined team phone as they arrive, before 0:00. Points at Colour swap, collects the phones afterwards.
- **Judges**: buy trolls on our phones. Scanning the QR code with their own phone is a bonus.

**Starting state.** The stage is the QEMU VM (fallbacks in section 4). `tools/demo reset --paused` has printed READY. The notes are in front. The round setting is **New troll every 30 s**, the default, and **Nuke unlocks after** is **5** (section 2). Nothing here needs sound. A time is when its line starts; actions land on the cue word (Hard marks below).

| Time | Who | On screen | Narrator says |
|---|---|---|---|
| 0:00 | Operator, Volunteer | Operator: **Start round**, then **Open audience** once it says done ("not sent": tap again). Board: "Everything is in sync". Volunteer: Ctrl+End, types. | "Hi, we're DuckOS. That board says everything is in sync. Your phones are about to knock this computer out of sync with [Volunteer]'s hands." |
| 0:11 | Narrator, Judges | Phones show a duck, a nickname and a bread wallet. | "[Volunteer] has one job: type one sentence. Yours is to stop them. Tap Colour swap." |
| 0:17 | Judges, Narrator | A judge taps Colour swap: reds turn blue, greens red, blues green, on the desktop and on every phone and the board. The feed names the buyer. | "That was you, [nickname from the board]: one tap recoloured the whole screen." |
| 0:24 | Judges | Slack, or an optional extra. Judges keep buying. | "Everyone else: your turn." |
| 0:30 | The OS, Narrator | Round troll 1 lands, usually Drifting windows: the windows slide off and bounce. | "That one wasn't you. In a round the computer joins in: a new troll every 30 seconds, and nothing wears off." |
| 0:20 to 0:50 | The OS, Narrator (Operator at 0:50) | **Clock swarm** arrives by itself: the panel clock multiplies down the screen, each copy a different date and time (1970 at the top, then 2083, 3000 and so on). If it has not come by 0:50, the Operator fires it. | Whenever the third clock is up, between other lines: "Now time. Every clock on that screen is wrong, and getting wronger." (Beat.) "On average, they're exactly right." Optional, once #130 is on the stage machine: "Check your phone's clock too." |
| 0:45 | Operator | Operator presses **Stop** on Colour swap, silently: the true colours come back before the RESYNC card. | (Nothing: carry on with the clock line or the 0:24 slack.) |
| 0:51 | Narrator, Volunteer | Volunteer presses **F9** on "F9". The RESYNC card counts 3, 2, 1, then its ring pulses 8 times. | "Now [Volunteer] fights back: get back in sync. F9!" (Then silent.) |
| ~1:02 | Desktop, Board | **Pass:** RESYNCED, and that troll is gone. **Fail:** OUT OF SYNC, penalty!, and a penalty troll lands. | Pass: "Back in sync. Taps are timed on the real key, before any troll touches it." Fail: "Out of sync: penalty troll. Taps are timed on the real key, so no excuses." |
| 1:09 | Narrator, Operator | Banner gone. Operator fires **rm -rf /** on "everything". | "Now the big one. R-M dash R-F slash: delete everything." |
| 1:14 | Desktop, Volunteer | A terminal types `sudo rm -rf / --no-preserve-root` by itself; files scroll by as "removed". Volunteer: hands up on "Hands off". | "Hands off the keyboard. That's not [Volunteer] typing." Then silent. |
| ~1:23 | Desktop | Full-screen kernel panic: "Kernel panic - not syncing". | "Kernel panic: not syncing. That's the real Linux error. Even Linux is on theme." |
| ~1:31 | Desktop | Fake reboot: BIOS, GRUB, a boot log with red FAILED lines, then the desktop as it was (~1:47), then "jk we got you": in the terminal, and JK WE GOT YOU across every phone and the board. | After the red lines: "Failed to start: Restore User Sanity. Failed to start: Trust In This Computer." Then silent until "jk" has closed and the laugh dies. |
| ~1:58 | Narrator, Volunteer | On "Watch" the Volunteer presses **both Shift keys + Esc**. Every troll stops. Board: "Everything is back in sync." | "None of this is a video. Our agent grabs this desktop's keyboard and mouse at the kernel's input layer and re-sends every event: late, mirrored or remapped. Phones only send a troll's name. And both Shifts plus Escape stops everything. Watch." |
| 2:15 | Narrator, whole team | The board stays on "Everything is back in sync." | "We can put [Volunteer]'s keyboard, mouse and screen back in sync. Your trust in this computer, though: failed to start. We're DuckOS, forever out of sync. Thank you!" |

The planned end is about 2:25, which leaves about 35 s of slack (18 s after the latest last word, 2:42).

**Behind the cues**

- **0:00:** The Volunteer types "i am perfectly in sync with this computer" after Ctrl+End, so the trolls mangle a sentence about being in sync [CONFIRM the notes are readable from where the judges stand]. Start round lands before the Narrator's first word. It resets every wallet to 5 bread and locks the rm -rf again. The board goes live: its ribbon shows the round starting, and with nothing running its main panel reads "Everything is in sync". Point at it on "That board". The panic keys at the end turn it into "Everything is back in sync". [CONFIRM in rehearsal that the ribbon doesn't cover it at 0:00.]
- **0:17:** Colour swap costs 4 bread. The feed says "*nickname* unleashed COLOUR SWAP (until stopped)". If nobody has bought it by 0:21, the Operator fires it, and the Narrator drops "That was you, [nickname]". The phones and the board swap their own colours for as long as it runs, with no warning in the app: let the judges notice. On the Mac's Docker VM the desktop shows every colour inverted, not the channel swap (picom's glx backend freezes the picture there, #121): say "recoloured", which is true of both. Once the stronger Colour swap merges (#123), the desktop gets neon colours with a rainbow washed over everything, text included, not a plain channel swap: the 0:17 row's "reds turn blue" then undersells it, and the notes may be too hard to read for the typing to show [CONFIRM in rehearsal].
- **0:24:** The judge who bought Colour swap has about 3 bread, so only Drifting windows (2 bread) is lit for them until about 0:30. The others have about 7, enough for any 4-bread troll. A phone that says "That one is already running" lost the race: pick another duck.
- **Clock swarm (0:20 to 0:50):** It is ambient now: the round starts it by itself at a random moment 20 to 50 s in, phones can't buy it, and the round never escalates to it. The Narrator holds the clock line until it shows and says it in the next gap; it can land before or after the 0:30 troll, so rehearse both orders [CONFIRM in rehearsal how many clocks are up, and how fast they come, before "exactly right"]. The Operator watches for its Running row and fires it at 0:50 if it has not come: the panel can still fire it. With #130, the phones get it too: a column of wrong clocks (1970, 2083, 3000 and so on) down the right edge of the phone page, under the header, for as long as it runs. The Narrator's "Check your phone's clock too" is for then; drop it if #130 did not make the freeze [CONFIRM on the stage machine].
- **0:45:** The stronger Colour swap (#123: neon colours and a rainbow over everything, text included) can make the RESYNC card and the typed sentence unreadable from the judges' seats, so the Operator stops it before F9. The phones and the board get their colours back at the same moment. If rehearsal in the hall shows the card and the sentence read fine with it on, leave it running and skip this cue [CONFIRM in rehearsal]. If a judge buys it again after 0:45, stop it again before F9, or let F9 take it: it is then the newest troll.
- **0:51:** The card names the troll at stake, and marks each tap with a tick or a cross.
- **~1:02:** The result comes about 7 s after F9 and stays 2 s. Clock swarm is not the target (F9 passes over it), so the clocks stay through the result. A fail always shows "penalty!", but with 8 trolls running the feed says "no room for a penalty" and none lands. On a VM the penalty is often Lip-sync fail (it was in the overnight rehearsal), which shows nothing unless a video plays: use the "nothing to show" line in Quick fixes.
- **1:09:** If Running shows 8 trolls, the Operator stops the oldest first. With **Nuke unlocks after** left at 0 the phones have had the launch plate since 0:00, and any phone with 8 bread (about 30 s in) may fire it before this line: that is why the script sets 5. If the spare phone shows NUKE UNLOCKED, say instead: "Your phones just unlocked the big one. R-M dash R-F slash: delete everything."
- **The show:** about 4 s of "removed '...'" lines with real file names, then "rm: cannot remove '/proc/1/mem'". Every other troll pauses. The panic screen stays 8 s ("Attempted to kill init!"); keys and pointer are ignored, but the panic keys still work. The reboot: BIOS, GRUB counting 3, 2, 1, three red FAILED lines, a login that types itself, a fade to the desktop. 1.5 s after the desktop is back, "jk we got you" shows for 4 s, and at that moment JK WE GOT YOU fills every phone and the board. Then the paused trolls resume.
- **~1:58:** If nothing stops within 2 s, the Operator presses STOP ALL (it also ends the round). The board's card reads "PAUSED FOR A MOMENT. Everything is back in sync."
- **~2:02 to ~2:08:** One more round troll lands during the punchline: about 2:02 after a pass, about 2:08 after a fail (the board says "The OS unleashed ..."). Carry on: the panic keys stop it too.

**F9 and the round's clock.** F9 takes the newest troll on screen, and the card names it. Expect the 0:30 round troll or a judge's latest purchase. A judge's purchase just before F9 changes the target, which is fine: never name the target aloud. F9 passes over the ambient trolls (Clock swarm and the two shell trolls), Frozen screen and Packets out of order unless nothing else is on. With no troll on screen, F9 does nothing at all. Round trolls land at 0:30 and 1:00, but none lands while the card is running: F9 before 1:00 moves the 1:00 troll back by the card's length, to about 1:08. If F9 hasn't happened by 0:57, wait for the 1:00 troll to land, then press it.

- **After a pass**, the next round troll waits a full 30 s from the result (about 1:31). It is refused while the rm -rf plays and is not retried, so the next lands about 2:02.
- **After a fail**, the round troll lands at about 1:08, before the rm -rf, and the next at about 2:08.

**What the round adds.** The panel offers 10, 20, 30, 45 or 60 s per troll; keep 30, so the marks hold. Round trolls come mildest first: Drifting windows, Keyboard lag, Backspace betrayal, Stale click, Lagging cursor, Stuttering app, Layout drift, Mouse lag, Drunk cursor, Off-by-one keys, Wrong-side cursor, Mirrored mouse. The round skips any that is already running, or blocked by a running troll of the same kind, so a judge's purchase moves the next one along. A troll the Volunteer resynced stays out for 2 minutes, unless nothing else fits. A troll that fails to start is skipped for 60 s, and each step tries up to 4 before it gives up.

Key trolls leave Ctrl, Alt and Super shortcuts alone, and the pointer stops at the screen edges, so Drunk cursor can no longer break the browser desktop's input at the top or left edge.

**New trolls** (since the overnight rehearsal; none is in the spine, but judges can buy them and the round can draw some)

- **Upside down:** the whole desktop turns upside down for 15 s, and every phone turns upside down with it. Phones can buy it; the round never escalates to it and a penalty never draws it, and it keeps its 15 s even in a round. It is offered only where the screen can rotate: on the QEMU VM, not on the browser desktop [CONFIRM on the Docker VM]. The RESYNC card and the rm -rf would be upside down too while it runs, so wait it out before F9.
- **Backwards typing:** everything typed comes out reversed ("hello" reads "olleh"), and the text on every phone reads backwards while it runs. An ordinary troll: bought, escalated and drawn as a penalty like the rest.
- **The shell trolls** (Wandering cd, Duck in the shell): on all the time, round or not, from the moment the agent is online (#128). They are DuckOS's own quirks, not trolls anyone bought: the phones and the board never list them, they take no slot and post no feed line, and only the operator panel shows them (and can Stop one). In a terminal, `cd` can land in the parent or a child of where it was asked to go, and half of all command lines print an ASCII duck and don't run. The spine never types a shell command, so they show only if a judge opens the terminal afterwards; and whoever uses the stage desktop's terminal for anything real will meet them, so run stage commands over ssh or on the host. STOP ALL, the panic keys and the dead-man clear them until Resume. End round switches them off with everything else, but the server turns them back on within about half a second, so they never seem to stop. The Operator's Stop on one keeps it off until the next Resume, End round or agent reconnect: use that if the terminal is needed for real.
- **Skipping audio** (once #104 merges): the sound sticks and repeats like a scratched CD. Like Lip-sync fail, it shows nothing unless something is playing: use the "nothing to show" line in Quick fixes.
- **Laggy windows** (once #120 merges): moving windows leave a trail of copies that fade after about a second. With Drifting windows on, they smear across the screen.
- **Duck invasion:** ducks walk across the screen, over the windows. [CONFIRM in rehearsal whether the round draws it.]

**The beat.** Tell the Volunteer to tap Space with the ring's pulse. The 3, 2, 1 is free: taps during it don't count. Beats come every 0.6 s (100 bpm). A tap counts within 120 ms of a beat. It takes 6 clean taps out of 8, and every extra press costs one, so mashing loses. There is one attempt: the next F9 waits 20 s. A tick sounds on every count and beat. On the QEMU VM it plays through QEMU's sound, if QEMU has sound (section 2). On the Docker VM it plays in the desktop page after one click into it. That stream runs about 120 to 150 ms behind the VM, so the agent plays the tick 100 ms early there. If the tick pulls the Volunteer's taps late in rehearsal, switch it off (section 2) and tap to the ring alone.

**The rm -rf.** The Operator's Fire works whether or not it is unlocked. Phones see it once as many trolls have run this round as **Nuke unlocks after** says, counting everyone's but not the ambient ones (Clock swarm, the shell trolls). The default is 0, so it is on the phones from the start; this script sets 5. The show lasts about 41 s by the code (time it in the smoke test, section 2). While it plays, F9 and Re-sync answer "busy", and nothing new starts.

**Hard marks**

| Mark | Planned | Latest |
|---|---|---|
| Clock swarm on screen | by itself, 0:20 to 0:50 | 0:50: the Operator fires it |
| Colour swap stopped | 0:45 | 0:50, before F9 |
| F9 | 0:54 | 1:15 (after 0:57, let the 1:00 troll land first) |
| rm -rf fired | 1:13 | 1:30 |
| Panic keys ("Watch") | 2:14 | 2:30 |
| Last word | 2:25 | 2:42 |

**If you run late**, cut in this order:

1. The 0:24 line ("Everyone else: your turn.").
2. The clock line shrinks to "Every clock is wrong. On average, exactly right."
3. The second sentence of the result line.
4. "Phones only send a troll's name." in the punchline.
5. "That's the real Linux error. Even Linux is on theme.", only if the panic screen has already gone.

Never cut F9, the rm -rf, "Not syncing", the panic keys or the close. If you run early, let the judges play in the 0:24 slot, or use an extra.

**Optional extras.** Each one has a way out.

| Extra | Needs | Who does what | Narrator says | Fallback |
|---|---|---|---|---|
| **Cold open: Keyboard lag** | The last 3 or so letters must visibly land after the hands lift, from where the judges stand [CONFIRM in rehearsal] | 0:00: Operator: Start round, Open audience, then Fire **Keyboard lag** (after Start round, so it stays on until resynced). Volunteer: Ctrl+End, a fast burst of typing, then both hands up while the last letters land. | Instead of the 0:00 line: "Hi, we're DuckOS. Watch [Volunteer]'s hands." (Hands up.) "Hands off, still typing. This computer is out of sync with them, and every troll you buy on those phones makes it worse." Pass line: "Back in sync. Keyboard lag is still on, and it never touched a tap." | Letters not visible: skip it and use the table's 0:00 line. |
| **Lip-sync fail** | A VM with sound, a hall quiet enough to hear a bonk, and the prop: `tools/demo reset --paused --video file:///opt/oos/agent/oos_agent/media/lipsync.html` opens a ball that bonks as it lands, every 2 s. The Volunteer clicks it once ("Click for sound") before the judge arrives, then clicks back into the notes. | 0:24: Operator fires Lip-sync fail, and the bonk now comes about 0.8 s after the ball lands. By 0:39, before Clock swarm, the Operator presses Stop on it, so it is never running during F9. Stopping the troll doesn't stop the ball: it keeps bonking every 2 s, off the beat, through F9 and the fake crash. | "Hear the ball? Now every sound on this machine arrives late. It lands... then bonk." | Operator stops it. "Too loud in here, but trust us: every sound on that machine now arrives late." On the browser desktop the sound plays in the desktop page, as on the Docker VM, after one click into it (#119). If the ball's bonk pulls the Volunteer's taps or jars in the crash, leave the prop out [CONFIRM in rehearsal]. |

With the cold open, F9 still takes the newest bought or round troll, not Keyboard lag, and a phone's Re-sync ends Keyboard lag first (Re-sync takes the oldest troll). The board no longer reads "Everything is in sync" at 0:00. Four trolls have run by 1:09 after a pass, so the variant below needs one more purchase; after a fail the penalty makes five at about 1:02.

Lip-sync fail on the Docker VM: the Volunteer's click on the ball, in the projected desktop page, also starts the browser's sound.

**Packets out of order**, mention only, in the 0:24 slot or in questions: "One troll we won't show: it delivers [Volunteer]'s network packets late and out of order. Venue Wi-Fi already does that for free."

Never fire Packets out of order on stage: it shows only when the Volunteer uses the network, and venue Wi-Fi makes that unreliable. It runs only on a VM, and only the Operator can fire it: phones and the board never list it, and the round and penalties never draw it.

**Variant: a judge launches the rm -rf.** Rehearse it first. The Runner keeps one joined phone unspent: 30 s after Start round it has the 8 bread the rm -rf costs. Once five trolls have run, phones show NUKE UNLOCKED. After a pass the bare spine reaches only three trolls by 1:09, so the judges must buy two more. After a fail, the penalty (about 1:02) and the round troll (about 1:08) make five, if a penalty landed. At 1:09, only if that phone shows the launch plate, the Runner hands it to a judge: "Flip the cover, then press." If a judge launches it first, the Operator does not fire: go to the 1:14 row. If nothing starts within 3 s of "everything", the Operator fires it.

## 2. Before the first judge

**Early (needs time or internet)**

- [ ] The stage laptop (Kkabir's Linux laptop) is on the commit we demo [CONFIRM which].
- [ ] The QEMU guest needs `vm/up --fresh` once, now: #66 added the packages Packets out of order needs to `vm/user-data`, and a guest never rereads that file. It needs internet and about 10 minutes, so never do it just before judging. Then start the game as below: `tools/demo check` must show 18 trolls [CONFIRM the QEMU guest then passes the smoke test: nobody has checked it since #66 and #68 merged]. Later, if `vm/up` warns that `vm/user-data` has changed, do the same again.
- [ ] The fallback Mac, on the commit we demo, with internet: `tools/mvp up --lan`, then `vm/up` (if it says `vm/user-data` or `vm/docker/` changed, `vm/up --fresh`), then `vm/agent`, then `tools/demo check`. `vm/up` rebuilds the VM image by itself after such a change, which needs internet and a few minutes, so do it now, not when rung 2 is needed. Leave Docker running.
- [ ] Ubuntu is logged in with **"Ubuntu on Xorg"** (the gear on the login screen). On the default Wayland session GNOME keeps Super and Alt+Tab, and the QEMU window doesn't get them.
- [ ] Charger in, Do Not Disturb on, sleep and screen lock off.

**Start the game** (stage laptop, repo root, on the network the phones will use)

```sh
tools/mvp up --lan     # the game server; the QR code holds this machine's address on this network
vm/up                  # the QEMU window; it keeps this terminal until the VM is switched off
```

Wait for the XFCE desktop in the window, then in a second terminal:

```sh
vm/agent               # give the game to the VM (this stops the browser desktop)
tools/demo check       # preflight: read every line, not just the last
```

- If the QR code shows the wrong address (a VPN can do that), run `OOS_LAN_IP=<address> tools/mvp up --lan`. If other devices can't connect on Ubuntu, run `sudo ufw allow 8080,6080/tcp`.
- `vm/agent` waits up to 25 s for the VM's agent to connect and must end with "the VM has the game". If it says FAILED, it has given the game back to the browser desktop and printed the agent's log: fix that, then run `vm/agent` again.
- A later `tools/mvp up` keeps the browser desktop off while the VM holds the game, so `vm/agent` doesn't need running again. Rerun `vm/agent` only after `agent/` changes, with the same tick setting if you use one (below).
- `tools/demo check` must show: the agent online, test mode off, not held, no round, no troll running (the two always-on shell trolls don't count), and "phones join at http://*address*:8080". Its "trolls on the menu" is the operator's menu. The overnight counts (18 on a VM, 16 on the browser desktop) are out of date: today's trolls add to them, and Lip-sync fail is now on the browser desktop too. Run it on the stage VM after the last merge and write the number here: [CONFIRM] on the QEMU VM. Phones see fewer: never Packets out of order, Clock swarm or the shell trolls, and the rm -rf only once Nuke unlocks after is reached.
- Fewer on a VM means its guest is older than the packages some trolls need: `vm/up --fresh` (internet, about 10 minutes), then `vm/agent`.
- It prints READY even when some lines say WARN. "Phones join at http://localhost:8080" is a WARN, and it means phones can't reach the game: run `tools/mvp up --lan`.
- Don't run `tools/mvp test` on the stage laptop once judging starts. It needs the browser desktop, freezes the game server for 13 s to test the dead-man, and resets the stage.

**Screens**

- [ ] The desktop goes on the screen the judges face: the QEMU window, in full screen, so the pointer has nowhere else to go [CONFIRM which screen]. Ctrl+Alt+F toggles full screen; if it does nothing, Ctrl+Alt+M shows QEMU's hidden menu, then View > Fullscreen, then Ctrl+Alt+M hides the menu again [CONFIRM on the stage laptop]. The window takes the keyboard only while the pointer is over it. A pointer that leaves it takes F9, the Space taps and the panic keys with it, so if the laptop's own screen extends the desktop, mirror it or switch it off [CONFIRM].
- [ ] On a Mac (Docker VM or browser desktop), open the desktop page in kiosk or app mode, as docs/MVP.md "On stage" says: `google-chrome --app="<desktop address>"` (or `--kiosk`), or `firefox --kiosk "<desktop address>"`. On a Mac, Chrome is `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --app="<desktop address>"`. Click into it. The address carries the desktop's token. On the Docker VM, use the `localhost` address that `vm/up` prints, not the network address `tools/mvp urls` prints after `--lan`: only `localhost` gets the smooth sound player. On the browser desktop, it comes from `tools/mvp urls`.
- [ ] On the Docker VM only the desktop page clicked last plays sound, and only within one browser. Close the tab `vm/up` opened (or start the VM with `OOS_VM_NO_OPEN=1 vm/up`), add `&audio=off` to any other desktop page, and click into the projected page last.
- [ ] The board goes on a second screen, full screen (F11), at `http://<address>:8080/board`, shown from another device (the Operator's laptop or the fallback Mac) so the stage pointer can't reach it [CONFIRM].
- [ ] The operator panel is on the Operator's own device: `http://<address>:8080/operator`, with the token from `tools/mvp urls`. The login lasts a day and renews while the panel stays open.

**Operator panel** (these live in the server's memory: set them again after any server restart)

- [ ] New troll every: **30**.
- [ ] Nuke unlocks after: **5** for the scripted run. The default, 0, puts the rm -rf on the phones from the start, and a phone can afford its 8 bread about 30 s into a round: an early nuke moves every mark after it.
- [ ] Resync recharge, Buy cooldowns and Nuke rebuy wait: leave the defaults, unless rehearsal says otherwise [CONFIRM]. A Resync recharge other than 20 s changes "the next F9 waits 20 s" in section 1 and in Quick fixes.
- [ ] **Test mode: off**, and the board shows no REHEARSAL chip.
- [ ] Press STOP ALL once, then Resume, to prove it works. Do it with no round on: STOP ALL also ends the round.

**Phones**

- [ ] One team phone per judge, plus the spare (and the launch phone, if you use the variant) [CONFIRM how many judges come at once]. Each is on the stage laptop's network, with the phone page open, a nickname showing and auto-lock off.
- [ ] Join or reload them after about 13:00: a phone's session lasts 4 hours. Reload them again before the 5-minute talk at 17:00.
- [ ] Bonus: a phone that isn't ours scans the board's QR code in the judging area and loads the page. If it can't, the venue Wi-Fi is blocking devices from reaching each other, so use the phone hotspot.
- [ ] On the hotspot: join the stage laptop and every phone to it, run `tools/mvp up --lan` again (the address changes), then reload every phone.
- [ ] Optional: a second tab on each team phone, joined to the fallback Mac's phone page, so moving to rung 2 needs no rejoining [CONFIRM].

**Smoke test on the stage desktop**, then reset

- [ ] From "Fire an effect", fire Colour swap, Clock swarm and Off-by-one keys. Each must land on the stage desktop and show a Running row.
- [ ] With Off-by-one keys still running (stop the other two first; F9 passes over Clock swarm while anything else is on), press F9 on the real keyboard: the RESYNC card comes up and names it [CONFIRM the laptop's Fn lock; on a Mac, fn+F9 unless the F-keys act as standard keys]. With nothing running, F9 does nothing at all, not even a board line.
- [ ] Stop every troll.
- [ ] Both Shift keys + Esc on the real keyboard, in the real window mode, puts "PAUSED FOR A MOMENT" on the board [CONFIRM Esc reaches the desktop in kiosk mode on a Mac]. Resume.
- [ ] Start round (it also clears the resync recharge, and in a round trolls stay on). Fire Mirrored mouse and Wrong-side cursor, make big mouse moves, then press F9: the card must still come up. Then fire Colour swap, Clock swarm and one more troll, then rm -rf /. Note the panel's answer [CONFIRM "done", not "did not answer in time"]. Time the show with a stopwatch, from Fire to the "jk" terminal closing [CONFIRM about 41 s]. If it differs by more than 3 s, move the hard marks. Then End round.
- [ ] The tick is heard on the stage VM, loud enough for the hall (and the bonk, if you use Lip-sync fail) [CONFIRM]. No tick on the Docker VM: click into the projected page. No tick on the QEMU VM: check that `qemu-system-x86_64 -audiodev help` lists `pa` (for QEMU in Docker, that the logged-in session has a Pulse socket), then restart `vm/up` from the logged-in desktop session [CONFIRM].
- [ ] Beat rehearsal, in a round (Start round, so trolls stay on): the Volunteer passes twice in a row on the stage machine, tapping to the ring. Fire a troll before each attempt (a pass removes it), wait out the 20 s recharge between attempts, then End round.
- [ ] If the tick pulls the Volunteer's taps late (most likely on the Docker VM), switch it off, or play it earlier, then rehearse again. On either VM:

```sh
OOS_BEAT_SOUND=0 vm/agent             # the tick off
OOS_BEAT_AUDIO_LEAD_MS=200 vm/agent   # or the tick 200 ms early (0 to 300)
```

`vm/agent` passes the setting to the VM's agent and prints it ("beat tick, from this shell"). Each run writes the settings afresh, so every later `vm/agent` needs the same setting again, or the tick goes back to its default: 100 ms early on the Docker VM, on time on the QEMU VM.

**Last**

- [ ] `tools/demo reset --paused` prints READY.

## 3. Between judges

**Operator**, in a terminal on the stage laptop: over ssh from the Operator's own laptop, or on the stage laptop's own screen if it is not mirrored to the judges' screen [CONFIRM which]. It needs that laptop's Docker and the VM's ssh key, and never the Volunteer's keyboard.

```sh
tools/demo reset --paused
```

READY took 2 s on the Docker VM overnight, panel clock restored. On the stage machine it takes [CONFIRM] s ([CONFIRM] s with `--video`, which waits up to 25 s for Firefox). `tools/demo` prints its own time: write it here after rehearsal.

If the next demo uses Lip-sync fail, add the prop: `tools/demo reset --paused --video file:///opt/oos/agent/oos_agent/media/lipsync.html`. The Volunteer then clicks the ball page once and clicks back into the notes. To check without changing anything: `tools/demo check --paused`.

**READY means:**

- STOP ALL was pressed, the round ended and test mode is off.
- Wallets, cooldowns, unlocks and the resync recharge are reset.
- On the desktop that holds the game, every app window is closed, `~/notes.txt` has its starting text, the notes and one terminal are open again, and the notes have the focus with the cursor at the top.
- The game is resumed. The audience stays paused until the Operator presses **Open audience**, right after Start round at 0:00.
- It prints where phones join.

The reset keeps the Operator's console settings: New troll every, Nuke unlocks after, Resync recharge, Buy cooldowns and Nuke rebuy wait. A server restart does not: set them again (section 2).

**Then:** the Runner collects the phones, keeps them on the phone page, and hands one to each new judge as they arrive. Start round resets their wallets. The Volunteer clicks into the notes. Everyone goes back to their 0:00 places.

**NOT READY:** read the FAIL lines.

| It says | Do |
|---|---|
| WARN: the browser desktop is running too, so two agents compete (with a FAIL about the VM's agent) | `docker stop` the container it names, then reset again |
| the agent is offline | `vm/agent logs`, then `vm/agent`, then reset again |
| the game server isn't running | `tools/mvp up --lan`, then reset again |
| vm/agent gave the VM the game, but no VM answers; or the QEMU guest doesn't answer over ssh | `vm/up`, wait for the desktop, then reset again |
| the VM answered that its agent is off (after `vm/up --fresh`, say) | `vm/agent`, then reset again |
| a desktop step failed | The game stays held. Reset again. If it fails twice, Resume in the operator panel lifts the hold and the Volunteer tidies the desktop by hand, or go down a rung (section 4) |
| trolls are still running | `tools/mvp panic`, then reset again |

## 4. If something goes wrong

**Stop everything.** Each of these alone stops every troll, fastest first:

1. **Volunteer: both Shift keys + Esc.** The agent reads it from the raw key, before any troll, so it works even if the server is gone. It holds the game. The round stays on: after **Resume**, the next troll comes a full step later.
2. **Operator: STOP ALL.** It is a plain HTTP request, so it works when the panel's live link is down. It holds the game until **Resume**, and it ends the round: after Resume phones can buy again, but the OS starts no trolls until **Start round**.
3. **Operator, in the stage laptop's terminal: `tools/mvp panic`.** The HTTP stop (so it ends the round too), then a reset inside whichever desktop holds the game, the VM included: frozen apps resumed, and the agent restarted with every troll off.
4. **By itself.** If the agent hears nothing from the server for 10 s while trolls run, it switches everything off. In a round every troll has a 10-minute limit; outside one, at most 60 s.
5. **Last resort: `vm/agent stop`.** The VM's agent stops, the kernel hands the real keyboard and mouse back, and the game moves to the browser desktop.

Afterwards, `tools/demo reset --paused` puts everything back.

**The stage fallback ladder**

| Rung | Stage | Switch to it with | Phones | What changes |
|---|---|---|---|---|
| 1 | QEMU VM on the Linux stage laptop (Kkabir) | `tools/mvp up --lan`, `vm/up`, `vm/agent` | joined to the laptop | Nothing: the full demo |
| 2 | Docker VM on a Mac: the same guest, as a container, shown in the browser | On the Mac: `tools/mvp up --lan`, `vm/up`, `vm/agent`. Desktop page from `vm/up`, in kiosk mode | A new server: phones open the Mac's phone page (a new QR code) [CONFIRM the Mac's firewall lets phones reach port 8080] | Sound plays in the desktop page after one click into it (section 2, Screens). Colour swap shows inverted colours there, not the channel swap. Upside down may not be on the menu [CONFIRM] |
| 3 | The browser desktop (a container) | `vm/agent stop` on the machine that runs the server. Desktop page from `tools/mvp urls` | Stay joined: same server | Its sound plays in the desktop page, as on the Docker VM (click into the page once): Lip-sync fail and the resync tick work. No Packets out of order. Punchline: "Our agent sits in the desktop's VNC stream and rewrites every key and pointer event: late, mirrored or remapped." |
| 4 | The recorded demo video [CONFIRM recorded] on a laptop or a phone | Play it | Phones still work if the server runs | Narrate it live and say it is a recording. Then hand over the team phones, or show the operator panel, if the server is up |

Make every rung switch between judges. Mid-demo, cover with the quick fixes. If the desktop is gone, finish on the board and the phones, then switch [CONFIRM how long rung 3 takes].

**Quick fixes**

| Symptom | Who | Do | Narrator covers with |
|---|---|---|---|
| The board says the desktop is offline, or trolls don't land | Operator | `vm/agent logs`, then `vm/agent` | "The desktop is out of sync for real. Ten seconds." |
| A judge's own phone won't load the page | Runner | Keep them on the team phone | "Use ours, it's quicker." |
| No phone can buy | Operator | Check the audience is open. If it is, fire from the panel, and fix the network between judges | "Our operator is standing in." |
| A Fire shows no new Running row | Operator | The button says why: running already, its group is running, no free slot (8 are running: Stop the oldest) or held (Resume) | (Keep talking.) |
| F9 answers "Resync recharging: N s" | Volunteer | It waits 20 s after each result. Press once, when it is ready. Pressing again posts no more feed lines. | (Keep talking.) |
| "The resync challenge got lost" | Volunteer | Press F9 again | (Keep talking.) |
| F9 or the panic keys do nothing | Volunteer, Operator | The pointer may have left the VM window: move the mouse back over the desktop and press again. Operator: **Resync challenge** in the panel (the same as F9), or STOP ALL (it also ends the round) | "Our operator pressed it for you." |
| A judge buys Frozen screen during the round | Operator | Nothing: it ends by itself after 8 s, even in a round | "Frozen screen: the clicks still land, you just can't see them." |
| A judge buys Upside down | Volunteer, Narrator | Nothing: it turns back by itself after 15 s, even in a round. The pointer moves against the hand while it lasts. Hold F9 until it is over | "Upside down, and so is your phone." |
| The penalty is the rm -rf (a 3% chance) | Narrator, Operator | That is now the finale: go to the rm -rf rows. Operator: do not fire rm -rf / again | "Unlucky: that's the worst penalty there is." |
| rm -rf / won't fire | Operator | "no free slot": 8 trolls are running, so Stop the oldest. "held": press Resume | (Keep talking.) |
| rm -rf / says "did not answer in time" | Operator | The server waited 9 s, then took it back, so a show that starts late ends at once. Fire once more | (Keep talking.) |
| rm -rf / says "failed on the desktop" | Operator | Fire once more. If it fails again, the Narrator jumps to the ~1:58 punchline | "We were about to delete everything. Instead:" |
| A troll with nothing to show lands, such as Lip-sync fail with nothing playing | Narrator | Carry on | "That one's invisible. Lucky [Volunteer]." |
| The game server crashed | Operator | The dead-man clears the desktop within 10 s. Run `tools/mvp up --lan`, set New troll every to 30 and Nuke unlocks after to 5 again, and reload the phones | "Ten seconds without our server and it switches itself off." |

Packets out of order never lands by itself: only the Operator can fire it. If it was fired by mistake, press Stop on it: F9 passes over it while any other troll is on.

## 5. Only a human can do this

- [ ] Submit the Devpost before 14:30, with a repo link the judges can open [CONFIRM the repo is public: it was still private on the morning of 29 Nov].
- [ ] Name the roles for the 3-minute demo and the speakers for the 5-minute talk [CONFIRM].
- [ ] Decide the stage machine and who brings the fallback Mac [CONFIRM].
- [ ] Decide where the Operator types `tools/demo reset` and `tools/mvp panic`: over ssh, or on the stage laptop's own screen [CONFIRM].
- [ ] Rehearse the full 3 minutes on the stage machine at least twice, with a stopwatch, and time the rm -rf.
- [ ] Time `tools/demo reset --paused` on the stage machine, with and without `--video`, and write both times in section 3.
- [ ] Rehearse the beat until the Volunteer passes twice in a row on the stage machine.
- [ ] Ear-check Lip-sync fail on the stage speakers in the hall. Drop it if the bonk is lost.
- [ ] Record the 2-minute demo video on the stage machine and keep a copy on two devices (rung 4).
- [ ] Run `vm/up --fresh` on the QEMU guest early (it has not had one since #66), and again whenever `vm/up` asks for it. It needs internet and about 10 minutes. Then check the guest (section 2).
- [ ] Set up the phone hotspot. Join the stage laptop and every team phone to it, then run `tools/mvp up --lan`.
- [ ] Decide about the volunteer account's passwordless sudo (README): sudo can stop the agent. It matters only if a judge gets the keyboard. Removing it means editing `vm/user-data` and running `vm/up --fresh`. The account `demo` is also in the sudo group with the password `demo`, so drop the group too.
- [ ] Check F9 and the panic keys on the actual stage keyboard, in the actual window mode.
- [ ] Bring the second screen for the board, its cable and every charger [CONFIRM].

## 6. The 5-minute shortlist talk

Strict 5 minutes at 17:00. It reuses the demo's spine (section 1) with the same marks, then adds the technical story (for Most technical) and the jokes (for Funniest). A timekeeper (the Runner [CONFIRM]) signals at 1:09, 2:00, 3:40 and 4:25.

| Time | Segment | Who | What happens |
|---|---|---|---|
| 0:00-0:17 | Hook | Narrator. Operator: Start round, then Open audience | The 0:00 and 0:11 lines. Point at the board's QR code [CONFIRM the hall's network lets phones reach the laptop; if not, only the team phones in the front row play]. |
| 0:17-0:50 | The room trolls | Narrator, Runner, Operator | Colour swap (the fast laugh), the 0:30 round troll ("the computer joins in"), Clock swarm when it arrives (0:20 to 0:50): "Every clock is wrong. On average, exactly right." |
| 0:50-1:09 | Back in sync | Volunteer | F9 on stage. The card counts in and pulses. A pass removes the troll; a fail brings a penalty troll, which is good theatre too. If the stage laptop's sound reaches the hall, the tick helps here [CONFIRM]. |
| 1:09-1:58 | The finale | Operator fires on "delete everything". Narrator | "Kernel panic: not syncing. That's the real Linux error. Even Linux is on theme." The two boot log lines. Silence through "jk we got you". |
| 2:00-3:40 | How it works | Operator presses End round and Pause audience at 2:00 (a calm desktop), then fires one troll per point. Kkabir, Micfong, others [CONFIRM] | The five points below, about 20 s each. |
| 3:40-4:25 | How we built it | Micfong | Four people and their AI agents, coordinating on one GitHub issue used as a message board. 51 pull requests merged by Sunday morning, and more by the freeze [CONFIRM the count on the final main]. Tests check what really arrives, such as which key and where the pointer lands: 939 checks at midday, all passing [CONFIRM on the final main]. 151 effect ideas catalogued. 18 trolls built by Sunday morning, Packets out of order included, and more since [CONFIRM the final count]. Any time left here is slack: the talk is strict. |
| 4:25-4:50 | Close | Operator fires Colour swap and Drifting windows. Volunteer: both Shift keys + Esc | Board: "Everything is back in sync." Narrator: the 2:15 close. |
| 4:50-5:00 | Spare | | |

**How it works: five points, about 50 words each**

1. **The kernel input path** (Kkabir; the Operator fires Mirrored mouse while he talks): "Every key and mouse movement goes through our agent, a root process inside the Debian VM. It grabs the real keyboard and mouse at the kernel's input layer, runs each event through your trolls, and re-sends it through two virtual devices. If it crashes, the kernel hands the real ones straight back." On the Docker VM, say "inside the Debian guest": it is a container, not a VM. [CONFIRM a latency measured on the stage machine before quoting any number.]
2. **The resync, timed on the true key:** "The fight-back can't be lagged. Taps are judged on the true key, before any troll touches it, on the same clock that draws the ring. Six of eight within 120 milliseconds, and every extra press costs one, so mashing loses."
3. **The clock swarm maths** (the Operator fires Clock swarm again): "Each new clock is born showing the right time, drifting faster than any clock before it. At that instant the slowest clock's drift changes by exactly the opposite amount. So the errors always add up to zero: the average is exact at every instant, while every single clock only gets more wrong."
4. **The audio smart filter** (with the Lip-sync prop, if the hall allows): "Lip-sync fail is a PipeWire filter: two delay lines behind a virtual speaker, started as a WirePlumber smart filter. It slots in front of whatever is playing, even mid-song, and reports no delay, so the browser can't correct for it. The resync tick is pinned to the real speaker, so that troll can't delay the beat."
5. **The safety core:** "Phones only send a troll's name. The agent in the VM holds the only list of trolls, clamps every number and gives every troll a time limit on its own clock. Ten seconds without our server and it switches everything off. Everything it draws belongs to its X connection, so if it dies, the pictures go too."

**Jokes for Funniest** (a reference for the speakers: most are already in the spine, so don't recap them)

- "Kernel panic - not syncing" is the real Linux message: even Linux is on theme.
- The boot log: "Failed to start Restore User Sanity." "Failed to start Trust In This Computer."
- "jk we got you."
- Every clock is wrong; on average, exactly right.
- The board names and shames: "Wobbly Walrus unleashed KEYBOARD LAG".
- You pay in bread: 1 bread is 10 credits.
- Packets out of order: venue Wi-Fi does that for free.
- The close: "Your trust in this computer, though: failed to start."
