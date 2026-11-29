# Demo day

For the team at 09:00 and during judging (14:45 to 16:45: a 3-minute live demo at our table, repeated for each judge). Every fact here comes from the code on main. Four kinds of marker:

- **[PENDING #N]**: true only once that PR merges. The sentence goes if it doesn't.
- **[PENDING #N: until]**: true only until that PR merges. The sentence goes if it does.
- **[CONFIRM ...]**: only a human can check it. Check it before judging.
- **[COUNTS]**: a test pass count, filled in from the final suite run.

The theme has to be obvious without explaining it. Every troll knocks the computer out of sync with the human: keys, mouse, picture, sound, time. The fight-back is literally getting back in sync. The finale's kernel panic says "not syncing".

## 1. The 3-minute demo

**Roles** [CONFIRM names]

- **Narrator**: the only scripted voice. Starts a stopwatch at 0:00 and keeps it face up.
- **Volunteer**: a teammate at the stage keyboard. Types the sentence, presses F9, taps Space and presses the panic keys. A judge gets the keyboard only after the 3 minutes.
- **Operator**: runs the operator panel on their own phone or laptop, never on a screen the judges can see.
- **Runner**: stands with the judges, hands out the team phones, points at Colour swap, collects the phones afterwards.
- **Judges**: buy trolls on our phones. Scanning the QR code with their own phone is a bonus.

**Starting state.** The stage is the QEMU VM (fallbacks in section 4). `tools/demo reset --paused` has printed READY. The notes are in front. The round setting is **New troll every 30 s**, the default. Team phones are on the phone page and joined. Nothing here needs sound.

| Time | Who | On screen | Narrator says |
|---|---|---|---|
| 0:00 | Operator, Runner, Volunteer | Operator: **Open audience**, then **Start round**. Runner hands out joined phones. Volunteer: Ctrl+End, then types the sentence. | "Hi, we're Out of Sync. Every troll you buy on those phones knocks this computer out of sync with [Volunteer]'s hands." |
| 0:09 | Narrator, Judges | Phones show a duck, a nickname and a bread wallet. | "[Volunteer] has one job: type one sentence. Yours is to stop them. Tap Colour swap." |
| 0:15 | Judges, Narrator | A judge taps Colour swap: reds turn blue, greens red, blues green. The board names the buyer. | "That's you: one tap recoloured the whole screen, and the board names you." |
| 0:22 | Judges | Slack, or an optional extra. Judges keep buying. | "Keep buying. Your bread refills every second." |
| 0:30 | The OS, Narrator | Round troll 1 lands, usually Drifting windows: the windows slide off and bounce. | "That one wasn't you. In a round the computer joins in: a new troll every 30 seconds, and nothing wears off." |
| 0:40 | Operator, Narrator | Operator fires **Clock swarm**. The panel clock blanks and wrong clocks multiply. | "Now time. Every clock on that screen is wrong, and getting wronger." (beat) "On average, they're exactly right." |
| 0:50 | Narrator, Volunteer | Volunteer presses **F9** on "F9". The RESYNC card counts 3, 2, 1, then its ring pulses 8 times. | "Now [Volunteer] fights back: get back in sync. F9!" (Then silent.) |
| ~1:01 | Desktop, Board | **Pass:** RESYNCED, and that troll is gone. **Fail:** OUT OF SYNC, penalty!, and a penalty troll lands. | Pass: "Back in sync. Taps are timed on the real key, before any troll touches it." Fail: "Out of sync: penalty troll. Taps are timed on the real key, so no excuses." |
| 1:09 | Narrator, Operator | Banner gone. Operator fires **rm -rf /** on "everything". | "After five trolls, the big one unlocks. R-M dash R-F slash: delete everything." |
| 1:15 | Desktop, Volunteer | A terminal types `sudo rm -rf / --no-preserve-root` and files scroll by as "removed". Volunteer lifts both hands. | (Silent.) |
| ~1:25 | Desktop | Full-screen kernel panic: "Kernel panic - not syncing". | "Kernel panic. Not syncing." |
| ~1:33 | Desktop | Fake reboot: BIOS, GRUB, a boot log with red FAILED lines, then the desktop as it was (~1:49), then "jk we got you". | After the red lines: "Failed to start: Restore User Sanity. Failed to start: Trust In This Computer." Then silent until "jk" has closed and the laugh dies. |
| ~1:58 | Narrator, Volunteer | On "Watch" the Volunteer presses **both Shift keys + Esc**. Every troll stops. Board: "Everything is back in sync." | "None of this is a video. Our agent grabs this machine's keyboard and mouse at the kernel's input layer and re-sends every event: late, mirrored or remapped. Phones only send a troll's name. And both Shifts plus Escape stops everything. Watch." |
| 2:15 | Narrator, whole team | The board stays on "Everything is back in sync." | "We can put [Volunteer]'s keyboard, mouse and screen back in sync. Your trust in this computer, though: failed to start. We're Out of Sync. Thank you!" |

The planned end is about 2:25, which leaves about 25 s of slack.

**Behind the cues**

- **0:00:** Start round resets every wallet to 5 bread and locks the rm -rf again. Board: "ROUND STARTED: a new troll every 30 s. Press F9 to fight back".
- **0:15:** Colour swap costs 4 bread. Board: "*nickname* unleashed COLOUR SWAP (until stopped)". If nobody has bought it by 0:19, the Operator fires it.
- **0:40:** The Operator checks for Clock swarm's Running row. Two clocks appear, then one more every 5 s, up to 10.
- **0:50:** The card names the troll at stake, and marks each tap with a tick or a cross.
- **~1:01:** The result comes about 7 s after F9 and stays 2 s. If Clock swarm was the target, the clocks vanish.
- **1:09:** If Running shows 8 trolls, the Operator stops the oldest first.
- **The show:** about 4 s of "removed '...'" lines with real file names, then "rm: cannot remove '/proc/1/mem'". Every other troll pauses. The panic screen stays 8 s ("Attempted to kill init!"); keys and pointer are ignored, but the panic keys still work. The reboot: BIOS, GRUB counting 3, 2, 1, three red FAILED lines, a login that types itself, a fade to the desktop. 1.5 s after the desktop is back, "jk we got you" shows for 4 s. Then the paused trolls resume.
- **~1:58:** If nothing stops within 2 s, the Operator presses STOP ALL. The board's card reads "PAUSED FOR A MOMENT. Everything is back in sync."

**F9 and the round's clock.** F9 takes the newest troll on screen, and the card names it. Expect Clock swarm. A judge's purchase just before F9 changes the target, which is fine: never name the target aloud. Round trolls land at 0:30, 1:00 and every 30 s after, but none lands while the card is running. If F9 hasn't happened by 0:57, wait for the 1:00 troll to land, then press it.

[PENDING wave2: until] The next round troll lands about 3 s after the result (about 1:04).

**What the round adds.** The panel offers 10, 20, 30, 45 or 60 s per troll; keep 30, so the marks hold. Round trolls come mildest first: Drifting windows, Keyboard lag, Backspace betrayal, Stale click, Lagging cursor, Stuttering app, Layout drift, Mouse lag, Drunk cursor, Off-by-one keys, Wrong-side cursor, Mirrored mouse. The round skips any that is already running, or blocked by a running troll of the same kind, so a judge's purchase moves the next one along.

**The beat.** Tell the Volunteer to tap Space with the ring's pulse. The 3, 2, 1 is free: taps during it don't count. Beats come every 0.6 s (100 bpm). A tap counts within 120 ms of a beat. It takes 6 clean taps out of 8, and every extra press costs one, so mashing loses. There is one attempt: the next F9 waits 20 s. On the QEMU VM a tick sounds on every count and beat.

[PENDING #68] On the Docker VM the tick reaches the speakers through the browser and can be late: one test measured 120 to 150 ms, against a 120 ms window.

[PENDING #68] If rehearsal on the Docker VM shows the tick pulling taps late, switch it off with `OOS_BEAT_SOUND=0` (section 2) and tap to the ring alone.

**The rm -rf.** The Operator's Fire works whether or not it is unlocked. Phones see it once five trolls have run this round, counting everyone's. The show lasts about 41 s by the code [CONFIRM with a stopwatch on the stage machine]. While it plays, F9 and Re-sync answer "busy", and nothing new starts.

**Hard marks**

| Mark | Planned | Latest |
|---|---|---|
| Clock swarm fired | 0:40 | 0:50 |
| F9 | 0:54 | 1:15 (after 0:57, let the 1:00 troll land first) |
| rm -rf fired | 1:15 | 1:30 |
| Panic keys ("Watch") | 2:14 | 2:30 |
| Last word | 2:25 | 2:42 |

**If you run late**, cut in this order:

1. The 0:22 line ("Keep buying...").
2. The clock line shrinks to "Every clock is wrong. On average, exactly right."
3. The second sentence of the result line.
4. "Phones only send a troll's name." in the punchline.

Never cut F9, the rm -rf, "Not syncing", the panic keys or the close. If you run early, let the judges play in the 0:22 slot, or use an extra.

**Optional extras.** Each one goes in the 0:22 slot, and each has a way out.

| Extra | Needs | Who does what | Narrator says | Fallback |
|---|---|---|---|---|
| **Lip-sync fail** | A VM with sound, a hall quiet enough to hear a bonk, and the prop: `tools/demo reset --paused --video file:///opt/oos/agent/oos_agent/media/lipsync.html` opens a ball that bonks as it lands, every 2 s. The Volunteer clicks it once ("Click for sound") before the judge arrives, then clicks back into the notes. | 0:22: Operator fires Lip-sync fail, and the bonk now comes about 0.8 s after the ball lands. By 0:39, before Clock swarm, the Operator presses Stop on it, so it is never running during F9. | "Hear the ball? Now every sound on this machine arrives late. It lands... then bonk." | Operator stops it. "Too loud in here, but trust us: every sound on that machine now arrives late." Never on the browser desktop: it has no sound. |

[PENDING #68] On the Docker VM, someone also clicks once into the desktop page so the browser plays its sound.

[PENDING #66] **Packets out of order**, mention only, in the 0:22 slot or in questions: "One troll we won't show: it delivers [Volunteer]'s network packets late and out of order. Venue Wi-Fi already does that for free."

[PENDING #66] Never fire Packets out of order on stage: venue Wi-Fi makes it unreliable to show.

**Variant: a judge launches the rm -rf.** Rehearse it first. The Runner keeps one joined phone unspent: 30 s after Start round it has the 8 bread the rm -rf costs. Once five trolls have run, phones show NUKE UNLOCKED. The bare spine reaches only four by 1:09 after a pass, so this depends on the judges buying more. At 1:09, only if that phone shows the launch plate, the Runner hands it to a judge: "Flip the cover, then press." If nothing starts within 3 s of "everything", the Operator fires it.

**What changes when the wave2 fixes merge:**

- [PENDING wave2] After a won resync, the next round troll waits a full 30 s, so the troll due at about 1:04 moves to about 1:31 and is refused while the rm -rf plays.
- [PENDING wave2] STOP ALL also ends the round.
- [PENDING wave2] F9 pressed again and again during the 20 s recharge posts one feed line, not one per press.
- [PENDING wave2] A phone-bought Frozen screen keeps its own short time in a round, instead of staying frozen until it is resynced.
- [PENDING wave2] A round troll that fails to start no longer stalls the round.
- [PENDING wave2] Key trolls leave Ctrl, Alt and Super shortcuts alone, and the pointer stops at the screen edges.

## 2. Before the first judge

**Early (needs time or internet)**

- [ ] The stage laptop (Kkabir's Linux laptop) is on the commit we demo [CONFIRM which].
- [ ] If `vm/up` warns that `vm/user-data` has changed, run `vm/up --fresh` now, then `vm/agent`. It needs internet and about 10 minutes, so never do it just before judging.
- [ ] Ubuntu is logged in with **"Ubuntu on Xorg"** (the gear on the login screen). On the default Wayland session GNOME keeps Super and Alt+Tab, and the QEMU window doesn't get them.
- [ ] Charger in, Do Not Disturb on, sleep and screen lock off.

**Start the game** (stage laptop, repo root, on the network the phones will use)

```sh
tools/mvp up --lan     # the game server; the QR code holds this machine's address on this network
vm/up                  # the QEMU window
vm/agent               # give the game to the VM (this stops the browser desktop)
tools/demo check       # preflight: read every line, not just the last
```

- If the QR code shows the wrong address (a VPN can do that), run `OOS_LAN_IP=<address> tools/mvp up --lan`. If other devices can't connect on Ubuntu, run `sudo ufw allow 8080,6080/tcp`.
- A later `tools/mvp up` keeps the browser desktop off while the VM holds the game, so `vm/agent` doesn't need running again. Rerun `vm/agent` only after `agent/` changes.
- `tools/demo check` must show: the agent online, test mode off, not held, no round, no troll running, and "phones join at http://*address*:8080". The menu has 16 trolls on the browser desktop.
- [PENDING #66: until] On a VM the menu has 17 trolls.
- [PENDING #66] On a VM the menu has 18 trolls, with Packets out of order.
- It prints READY even when some lines say WARN. "Phones join at http://localhost:8080" is a WARN, and it means phones can't reach the game: run `tools/mvp up --lan`.
- Don't run `tools/mvp test` on the stage laptop once judging starts. It needs the browser desktop, freezes the game server for 13 s to test the dead-man, and resets the stage.
- `vm/up` on a Mac also prints a "Stage" address (`board?desktop=...`). Ignore it: the board no longer shows the desktop.

**Screens**

- [ ] The desktop goes on the screen the judges face: the QEMU window, maximised [CONFIRM which screen]. It takes the keyboard only while the pointer is over it, so the Volunteer keeps the pointer there.
- [ ] On a Mac (Docker VM or browser desktop), open the desktop page in kiosk or app mode, as docs/MVP.md "On stage" says: `google-chrome --app="<desktop address>"` (or `--kiosk`), or `firefox --kiosk "<desktop address>"`. On a Mac, Chrome is `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --app="<desktop address>"` [CONFIRM]. The address, with its token, comes from `vm/up` or `tools/mvp urls`. Click into it.
- [ ] The board goes on the second screen: `http://<address>:8080/board`, full screen (F11).
- [ ] The operator panel is on the Operator's own device: `http://<address>:8080/operator`, with the token from `tools/mvp urls`. The login lasts a day and renews while the panel stays open.

**Operator panel** (these live in the server's memory: set them again after any server restart)

- [ ] New troll every: **30**.
- [ ] **Test mode: off**, and the board shows no REHEARSAL chip.
- [ ] Press STOP ALL once, then Resume, to prove it works.

**Phones**

- [ ] One team phone per judge, plus the spare (and the launch phone, if you use the variant) [CONFIRM how many judges come at once]. Each is on the stage laptop's network, with the phone page open, a nickname showing and auto-lock off.
- [ ] Join or reload them after about 13:00: a phone's session lasts 4 hours. Reload them again before the 5-minute talk at 17:00.
- [ ] Bonus: a phone that isn't ours scans the board's QR code in the judging area and loads the page. If it can't, the venue Wi-Fi is blocking devices from reaching each other, so use the phone hotspot.
- [ ] On the hotspot: join the stage laptop and every phone to it, run `tools/mvp up --lan` again (the address changes), then reload every phone.
- [ ] Optional: a second tab on each team phone, joined to the fallback Mac's phone page, so moving to rung 2 needs no rejoining [CONFIRM].

**Smoke test on the stage desktop**, then reset

- [ ] From "Fire an effect", fire Colour swap, Clock swarm and Off-by-one keys. Each must land on the stage desktop and show a Running row. Stop each one.
- [ ] F9 on the real keyboard brings up the RESYNC card [CONFIRM the laptop's Fn lock; on a Mac, fn+F9 unless the F-keys act as standard keys].
- [ ] Both Shift keys + Esc on the real keyboard, in the real window mode, puts "PAUSED FOR A MOMENT" on the board [CONFIRM Esc reaches the desktop in kiosk mode on a Mac].
- [ ] Fire rm -rf / once and time it with a stopwatch, from Fire to the "jk" terminal closing [CONFIRM about 41 s]. If it differs by more than 3 s, move the hard marks.
- [ ] Volume: the stage speakers are on and loud enough for the tick (and the bonk, if you use Lip-sync fail) [CONFIRM].
- [ ] Beat rehearsal: the Volunteer passes twice in a row on the stage machine, tapping to the ring.
- [ ] [PENDING #68] If the Docker VM is the stage and its tick pulls taps late, switch the tick off with the command below, then rehearse again.

```sh
# Docker VM: the tick off. The supervisor restarts the agent within 2 s
docker exec oos-vm-docker sh -c "echo OOS_BEAT_SOUND=0 >> /etc/oos/agent.env; pkill -TERM -f 'python3 -m oos_agen[t]'"
# QEMU VM: the same
vm/up --ssh "echo OOS_BEAT_SOUND=0 | sudo tee -a /etc/oos/agent.env >/dev/null; sudo systemctl restart oos-agent"
```

Rerunning `vm/agent` rewrites that file, which turns the tick back on [CONFIRM in rehearsal].

**Last**

- [ ] `tools/demo reset --paused` prints READY.

## 3. Between judges

```sh
tools/demo reset --paused
```

If the next demo uses Lip-sync fail, add the prop: `tools/demo reset --paused --video file:///opt/oos/agent/oos_agent/media/lipsync.html`. The Volunteer then clicks the ball page once and clicks back into the notes. To check without changing anything: `tools/demo check --paused`.

**READY means:**

- STOP ALL was pressed, the round ended and test mode is off.
- Wallets, cooldowns, unlocks and the resync recharge are reset.
- On the desktop that holds the game, every app window is closed, `~/notes.txt` has its starting text, the notes and one terminal are open again, and the notes have the focus with the cursor at the top.
- The game is resumed. The audience stays paused until the Operator presses **Open audience**, which is the first move at 0:00.
- It prints where phones join.

The round setting (New troll every) is untouched by the reset.

**Then:** the Runner collects the phones and keeps them on the phone page. Start round resets their wallets. The Volunteer clicks into the notes. Everyone goes back to their 0:00 places.

**NOT READY:** read the FAIL lines.

| It says | Do |
|---|---|
| the browser desktop is running too, so two agents compete | `docker stop` the container it names, then reset again |
| the agent is offline | `vm/agent logs`, then `vm/agent`, then reset again |
| the game server isn't running | `tools/mvp up --lan`, then reset again |
| the QEMU guest doesn't answer over ssh | `vm/up`, wait for the desktop, then reset again |
| a desktop step failed | The game stays held. Reset again. If it fails twice, Resume in the operator panel lifts the hold and the Volunteer tidies the desktop by hand, or go down a rung (section 4) |
| trolls are still running | `tools/mvp panic`, then reset again |

## 4. If something goes wrong

**Stop everything.** Each of these alone stops every troll, fastest first:

1. **Volunteer: both Shift keys + Esc.** The agent reads it from the raw key, before any troll, so it works even if the server is gone. It holds the game.
2. **Operator: STOP ALL.** It is a plain HTTP request, so it works when the panel's live link is down. It holds the game until **Resume**. [PENDING wave2: until] The round carries on after Resume, so press **End round** too.
3. **Anyone at the stage laptop: `tools/mvp panic`.** The HTTP stop, then a reset inside whichever desktop holds the game, the VM included: frozen apps resumed, and the agent restarted with every troll off.
4. **By itself.** If the agent hears nothing from the server for 10 s while trolls run, it switches everything off. In a round every troll has a 10-minute limit; outside one, at most 60 s.
5. **Last resort: `vm/agent stop`.** The VM's agent stops, the kernel hands the real keyboard and mouse back, and the game moves to the browser desktop.

[PENDING wave2] STOP ALL also ends the round, so End round is no longer needed after it.

Afterwards, `tools/demo reset --paused` puts everything back.

**The stage fallback ladder**

| Rung | Stage | Switch to it with | Phones | What changes |
|---|---|---|---|---|
| 1 | QEMU VM on the Linux stage laptop (Kkabir) | `tools/mvp up --lan`, `vm/up`, `vm/agent` | joined to the laptop | Nothing: the full demo |
| 2 | Docker VM on a Mac: the same guest, as a container, shown in the browser | On the Mac: `tools/mvp up --lan`, `vm/up`, `vm/agent`. Desktop page from `vm/up`, in kiosk mode | A new server: phones open the Mac's phone page (a new QR code) | [PENDING #68: until] No sound: drop Lip-sync fail. |
| 3 | The browser desktop (a container) | `vm/agent stop` on the machine that runs the server. Desktop page from `tools/mvp urls` | Stay joined: same server | No sound: drop Lip-sync fail. Punchline: "Our agent sits in the desktop's VNC stream and rewrites every key and pointer event: late, mirrored or remapped." |

[PENDING #68] On rung 2 the Docker VM's sound plays in the browser after one click into the desktop.

The fastest switch in the middle of a demo is rung 3 on the same machine, because the phones stay joined. Moving to the Mac is a switch to make between judges.

**Quick fixes**

| Symptom | Who | Do | Narrator covers with |
|---|---|---|---|
| The board says the desktop is offline, or trolls don't land | Operator | `vm/agent logs`, then `vm/agent` | "The desktop is out of sync for real. Ten seconds." |
| A judge's own phone won't load the page | Runner | Keep them on the team phone | "Use ours, it's quicker." |
| No phone can buy | Operator | Check the audience is open. If it is, fire from the panel, and fix the network between judges | "Our operator is standing in." |
| A Fire shows no new Running row | Operator | The button says why: running already, its group is running, 8 are running (Stop the oldest) or held (Resume) | (Keep talking.) |
| F9 answers "Resync recharging: N s" | Volunteer | It waits 20 s after each result. Press once, when it is ready. [PENDING wave2: until] Every press adds a feed line. | (Keep talking.) |
| "The resync challenge got lost" | Volunteer | Press F9 again | (Keep talking.) |
| F9 does nothing | Operator | Press **Resync challenge** in the panel: it is the same as F9, and the card's count-in shows when to tap | "Our operator pressed it for you." |
| A judge buys Frozen screen during the round | Operator | [PENDING wave2: until] It stays frozen until resynced, so press Stop on it after a few seconds. | "Frozen screen: the clicks still land, you just can't see them." |
| The penalty is the rm -rf (a 3% chance) | Narrator | That is now the finale: go to the rm -rf rows | "Unlucky: that's the worst penalty there is." |
| rm -rf / won't fire | Operator | "busy": 8 trolls are running, so Stop the oldest. "held": press Resume | (Keep talking.) |
| A troll with nothing to show lands, such as Lip-sync fail with nothing playing | Narrator | Carry on | "That one's invisible. Lucky [Volunteer]." |
| The game server crashed | Operator | The dead-man clears the desktop within 10 s. Run `tools/mvp up --lan`, set New troll every to 30 again, and reload the phones | "Ten seconds without our server and it switches itself off." |

[PENDING wave2] A phone-bought Frozen screen ends by itself after its own short time, even in a round.

[PENDING #66] Packets out of order also shows nothing on screen: carry on.

## 5. Only a human can do this

- [ ] Submit the Devpost before 14:30, with a repo link the judges can open [CONFIRM the repo's visibility].
- [ ] Name the roles for the 3-minute demo and the speakers for the 5-minute talk [CONFIRM].
- [ ] Decide the stage machine and who brings the fallback Mac [CONFIRM].
- [ ] Rehearse the full 3 minutes on the stage machine at least twice, with a stopwatch, and time the rm -rf.
- [ ] Rehearse the beat until the Volunteer passes twice in a row on the stage machine.
- [ ] Ear-check Lip-sync fail on the stage speakers in the hall. Drop it if the bonk is lost.
- [ ] Run `vm/up --fresh` early if `vm/up` asks for it. It needs internet and about 10 minutes.
- [ ] Set up the phone hotspot. Join the stage laptop and every team phone to it, then run `tools/mvp up --lan`.
- [ ] Decide about the volunteer account's passwordless sudo (README): sudo can stop the agent. It matters only if a judge gets the keyboard. Removing it means editing `vm/user-data` and running `vm/up --fresh`. The account `demo` is also in the sudo group with the password `demo`, so drop the group too.
- [ ] Check F9 and the panic keys on the actual stage keyboard, in the actual window mode.
- [ ] Bring the second screen for the board, its cable and every charger [CONFIRM].
- [ ] After the merge freeze, check every [PENDING] line here and fill in [COUNTS].

## 6. The 5-minute shortlist talk

Strict 5 minutes at 17:00. It reuses the demo's spine (section 1) with the same marks, then adds the technical story (for Most technical) and the jokes (for Funniest). A timekeeper signals at 1:09, 2:00, 3:40 and 4:25.

| Time | Segment | Who | What happens |
|---|---|---|---|
| 0:00-0:15 | Hook | Narrator. Operator: Open audience, Start round | The 0:00 and 0:09 lines. Point at the board's QR code [CONFIRM the hall's network lets phones reach the laptop; if not, only the team phones in the front row play]. |
| 0:15-0:50 | The room trolls | Narrator, Runner, Operator | Colour swap (the fast laugh), the 0:30 round troll ("the computer joins in"), Clock swarm at 0:40: "Every clock is wrong. On average, exactly right." |
| 0:50-1:09 | Back in sync | Volunteer | F9 on stage. The card counts in and pulses. A pass removes the troll; a fail brings a penalty troll, which is good theatre too. If the stage laptop's sound reaches the hall, the tick helps here [CONFIRM]. |
| 1:09-1:58 | The finale | Operator fires on "delete everything". Narrator | "Kernel panic. Not syncing." The two boot log lines. Silence through "jk we got you". |
| 2:00-3:40 | How it works | Operator presses End round and Pause audience at 2:00 (a calm desktop), then fires one troll per point. Kkabir, Micfong, others [CONFIRM] | The five points below, about 20 s each. |
| 3:40-4:25 | How we built it, and the jokes | Micfong, Narrator | Four people and their AI agents, coordinating on one GitHub issue used as a message board. [CONFIRM the PR count.] Tests check what really arrives, such as which key and where the pointer lands: [COUNTS]. 151 effect ideas catalogued. [PENDING #66: until] 17 trolls built. [PENDING #66] 18 trolls built, Packets out of order included. Then the joke recap. |
| 4:25-4:50 | Close | Operator fires Colour swap and Drifting windows. Volunteer: both Shift keys + Esc | Board: "Everything is back in sync." Narrator: the 2:15 close. |
| 4:50-5:00 | Spare | | |

**How it works: five points, about 50 words each**

1. **The kernel input path** (Kkabir; the Operator fires Mirrored mouse while he talks): "Every key and mouse movement goes through our agent, a root process inside the Debian VM. It grabs the real keyboard and mouse at the kernel's input layer, runs each event through your trolls, and re-sends it through two virtual devices. If it crashes, the kernel hands the real ones straight back." On the Docker VM, say "inside the Debian guest": it is a container, not a VM. [CONFIRM a latency measured on the stage machine before quoting any number.]
2. **The resync, timed on the true key:** "The fight-back can't be lagged. Taps are judged on the true key, before any troll touches it, on the same clock that draws the ring. Six of eight within 120 milliseconds, and every extra press costs one, so mashing loses."
3. **The clock swarm maths** (the Operator fires Clock swarm again): "Each new clock is born showing the right time, drifting faster than any clock before it. At that instant the slowest clock's drift changes by exactly the opposite amount. So the errors always add up to zero: the average is exact at every instant, while every single clock only gets more wrong."
4. **The audio smart filter** (with the Lip-sync prop, if the hall allows): "Lip-sync fail is a PipeWire filter: two delay lines behind a virtual speaker, started as a WirePlumber smart filter. It slots in front of whatever is playing, even mid-song, and reports no delay, so the browser can't correct for it. The resync tick is pinned to the real speaker, so that troll can't delay the beat."
5. **The safety core:** "Phones only send a troll's name. The agent in the VM holds the only list of trolls, clamps every number and gives every troll a time limit on its own clock. Ten seconds without our server and it switches everything off. Everything it draws belongs to its X connection, so if it dies, the pictures go too."

**Jokes for Funniest**

- "Kernel panic - not syncing" is the real Linux message: even Linux is on theme.
- The boot log: "Failed to start Restore User Sanity." "Failed to start Trust In This Computer."
- "jk we got you."
- Every clock is wrong; on average, exactly right.
- The board names and shames: "Wobbly Walrus unleashed KEYBOARD LAG".
- You pay in bread: 1 bread is 10 credits.
- [PENDING #66] Packets out of order: venue Wi-Fi does that for free.
- The close: "Your trust in this computer, though: failed to start."
