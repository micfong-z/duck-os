# Out of Sync: the 3-minute live demo (no slides)

This script is written against main at `e639d88` (Sun 29 Nov, 00:38) and uses only trolls that are on main. The ducks redesign (#43) is open as PR #63. The spoken lines name no prices and never say "greyed out", so they work with or without it; the table after the script lists what changes if it merges. [CONFIRM the commit you demo, and re-time the script after any merge.]

**Cast.** All four of us have a role, so more than one teammate is always demoing. [CONFIRM who plays which role.]

- **Narrator.** Talks to the judges. The only role with scripted lines, including the count-in for the challenge.
- **Volunteer.** A teammate at the stage keyboard. The resync timing needs rehearsal, so offer a judge the keyboard only after the 3 minutes.
- **Operator.** Runs the operator panel on their own laptop or phone. The panel is never on the judges' screens.
- **Runner.** Stands with the judges. At 00:00, puts an already-joined team phone in each judge's hand. From 01:00, runs the metronome and taps the beat on the desk where the judges can see it.
- **Judges.** Use our phones. Scanning the QR code with their own is a bonus, not the plan: hosting is LAN-only, and no real phone has been recorded joining yet.

**Screens.** Two screens are the default. This works on main and after #43. [CONFIRM which machine is the stage, and that we have a second screen.]

- **The screen the judges face:** the desktop. On Linux this is the QEMU window. On a Mac it is the "Desktop only" address that `vm/up` prints.
- **The second screen:** the board, `http://<LAN IP>:8080/board`, full screen beside it.
- **One screen only (Mac, main only):** the "Stage" address that `vm/up` prints puts the desktop and the board side by side. #43 removes it.

**The beat.** Nothing on main shows or plays the resync beat, so a metronome app on the Runner's phone is the cue. [CONFIRM what the room has.]

- **Default:** it plays out loud through the mic or a small wired speaker by the keyboard, so the judges hear what she is tapping to. Use a wired connection: Bluetooth audio can lag by more than the ±120 ms window [CONFIRM in rehearsal].
- **Loud hall:** the Volunteer also wears one wired earbud from the metronome phone. A splitter keeps the speaker going. The judges follow the Runner's taps and the Narrator's count.

**Timing.** At 2.5 spoken words a second, the script runs about 2:50 with the measured line in the punchline, or about 2:43 without it. The Narrator keeps a stopwatch running from 00:00 (their own phone, face up on the desk). The round's clock sets the shape. With Start round at 00:00, The OS adds trolls at 00:30, 01:00 and 01:30. Only a running challenge (it pushes the next troll back) or a STOPPED game changes that. Before 01:00 there are about 10 s of slack (the 00:49 row). After 01:00 nothing is spare.

**Hard marks** (planned / latest):

- F9: 01:15 / 01:27.
- rm -rf / fired: 01:37 / 01:50.
- Panic chord: 02:41 / 02:50.
- From the rm -rf fire to the end is about 74 s: about 41 s of rm -rf [CONFIRM with the stopwatch run], a 2 s laugh, a 21 s punchline with the measured line and a 10 s close. Without the measured line it is about 67 s.

**If you run late:**

1. Before 01:00, cut nothing: the 00:49 row absorbs up to about 10 s. If the Off-by-one row hasn't started by 00:50, skip it.
2. Drop the measured line from the punchline if the "jk" terminal closes after 02:20 on the stopwatch.
3. Shorten the result line (~01:22) to its first sentence.
4. Shorten the 01:06 line to "Now she fights back: eight taps, on the beat."

Never cut the challenge, the rm -rf, the punchline or the close.

## The script

| Time | Who | What they do / what appears | Narrator says (exact words) |
|---|---|---|---|
| 00:00 | Narrator, Operator, Runner, Volunteer | Operator presses **Start round (escalating)** on the Narrator's first word, with **New troll every** set to 30 s. This resets every wallet to 50 and locks rm -rf / again. Board feed: "ROUND STARTED: a new troll every 30 s. Press F9 to fight back". Runner puts a joined team phone in each judge's hand; a judge who would rather scan the QR code may. Volunteer types "the quick brown fox" under the line in notes.txt, and it comes out right. | "Hi, we're Out of Sync. Every troll you buy on those phones knocks this computer out of sync with [Volunteer]'s hands. She has one job: type one sentence. Yours is to stop her." |
| 00:13 | Judges | Each phone shows a generated nickname (adjective + animal) and a wallet that grows by one credit a second. | "You each have a silly name and a wallet that refills every second. Press Colour swap." |
| 00:20 | Judge, Volunteer, Operator | A judge taps Colour swap. Across the whole screen, reds turn blue, greens turn red and blues turn green. Board: "<nickname> unleashed COLOUR SWAP (until stopped)". Volunteer keeps typing (ad lib: "Who did that?"). If nobody has bought it by 00:25, Operator fires Colour swap. | "That's you: your phone recoloured her whole screen, and the board names you. Keep buying, or save up for the green button to help her." (If the Operator fired it: "That's what your phones do: one tap recolours her whole screen. Keep buying, or save up for the green button to help her.") |
| 00:30 | The OS (round), Volunteer | The first round troll lands. Usually it is Drifting windows: every window slides away and bounces off the edges. If a judge already has it, the next in line lands instead, usually Keyboard lag (her typing arrives late). Board: "The OS unleashed ...". | "That one wasn't you. In a round, the computer adds its own troll every 30 seconds, and nothing wears off." |
| 00:39 | Operator, Volunteer | Operator fires **Off-by-one keys** and checks that a new Running row appears within 2 s, because a refused fire is silent. Volunteer types "hello" slowly, and the screen shows "ifmmp". If the fire is refused (a judge's Layout drift holds the same slot), skip this row. | "Off-by-one keys. She typed hello. The computer heard i, f, m, m, p." |
| 00:49 | Judges, Volunteer, Operator | Slack. The room plays and the Volunteer fights the sentence. Operator watches the "next troll in N s" pill. | (Optional: read the newest board line aloud.) |
| 01:00 | The OS, Operator, Volunteer, Runner | The second round troll lands; its name is on the board. Straight away, Operator presses **Pause audience**. It stops phones only: round trolls, the challenge and the Operator's own fires carry on. Then Operator fires **Mirrored mouse**, so it is the newest troll, and checks its Running row. If Mirrored mouse is already running, fire Drunk cursor. If neither lands, fire any troll that isn't running and read its name off the board. Volunteer reaches for the top-left corner, and the pointer goes to the bottom-right. Runner starts the metronome (100 bpm, triplet ticks) and taps the beat on the desk. The audience stays paused until the close. | "Mirrored mouse: left is right and up is down." (Drunk cursor instead: "Drunk cursor: the pointer's on a rubber band.") |
| 01:06 | Narrator | Metronome running. | "Now she fights back. F9 starts a resync: eight beats, she needs six, and every stray press costs a point." |
| 01:14 | Narrator, Volunteer, Runner | Narrator says "Ready" on an accent. Volunteer presses **F9** on the soft tick just before the next accent (Mac keyboard: fn+F9 [CONFIRM]). The challenge's own 2 s lead-in is silent, so the Narrator counts it in: "three, two, one" on the next three accents, then "tap" on the fourth, which is beat 1. Volunteer taps Space on "tap" and on the 7 accents after it. She follows the metronome, not the Narrator. Board: "RESYNC ATTEMPT on MIRRORED MOUSE: tap Space on the beat!" F9 and these Spaces never reach the desktop. | "Ready... three, two, one, tap!" (Then silent while she taps.) |
| ~01:22 | Board, Volunteer | The result appears about 1 s after the last beat. **Pass:** "RESYNCED MIRRORED MOUSE (7/8, off by 48 ms on average)" (example numbers), and the Volunteer shows the pointer behaving. **Fail:** "OUT OF SYNC (3/8, off by 183 ms): PENALTY!", then "Penalty unleashed ...". | Pass: "Back in sync: that troll's gone. Her taps are timed on the real key, before any troll touches it." Fail: "Out of sync: the computer adds a penalty troll. Her taps are timed on the real key, so no excuses." |
| 01:30 | Narrator, Operator | The third round troll may land now; let it. Operator checks that Running has fewer than 8 rows (if not, Stop the oldest). Operator fires **rm -rf /** on the Narrator's last word, "everything", then checks for its Running row. Once 5 trolls have started this round, its card also shows on phones, but the audience is paused. | "Five trolls unlock the big one: R-M dash R-F slash, the command that deletes everything." |
| ~01:37 | Desktop, Volunteer | A new terminal pops up front and centre, types `sudo rm -rf / --no-preserve-root` and presses Enter. Every other troll pauses. Volunteer lifts both hands off the keyboard. | (Silent.) |
| ~01:41 | Desktop | "removed '...'" lines scroll for 4 s: about 180 of them, with real file names. Then "rm: cannot remove '/proc/1/mem': Operation not permitted", then a 3 s pause. | (Silent.) |
| ~01:48 | Desktop, Narrator | A full-screen kernel panic for 8 s. The Volunteer's keys and mouse are ignored, but the panic chord still works. | (Point at "Kernel panic - not syncing".) "Kernel panic. Not syncing." |
| ~01:56 | Desktop, Narrator | A fake restart of about 14 s: SeaBIOS, then GRUB counting down 3, 2, 1, then a boot log with three red [FAILED] lines, then a login that types its own password, then a fade back to the desktop. | (As the red lines appear.) "Read the boot log. Failed to start: Restore User Sanity. Failed to start: Trust In This Computer." |
| ~02:10 | Desktop, Volunteer | The desktop is exactly as it was. 1.5 s later, a terminal pops up saying "jk we got you", stays 4 s and closes. Then the paused trolls come back. | (Silent until the "jk" terminal has closed and the laugh dies. "Nothing was deleted" is answer 1 below.) |
| ~02:20 | Narrator, Volunteer, Operator | Technical punchline, about 21 s (14 s without the measured line). A round troll may land during it; the chord stops that one too. On "Watch", the Volunteer presses **both Shift keys + Esc**, and every troll stops at once. The board shows STOPPED, "PANIC: everything stopped and held" and "Everything is in sync." If nothing stops within 2 s, Operator presses **STOP ALL**. | "None of this is a video: our agent grabs this machine's keyboard and mouse at the kernel's input layer and re-sends every event, late or remapped. With no troll a key gets through within 5 milliseconds; ask for 600 of lag and we measure 605. And both Shifts plus Escape stops everything. Watch." (Drop the measured sentence if the "jk" terminal closed after 02:20 on the stopwatch. It was measured on our Mac backend, so on the QEMU stage start it with "On our Mac build,".) |
| ~02:42 | Narrator, whole team | Narrator points at "Everything is in sync." on the board. If the judges want to keep playing after the 3 minutes, the Operator presses **End round**, **Resume** and **Open audience**. | "We can put her keyboard, mouse and screen back in sync. Your trust in this computer, though: failed to start. We're Out of Sync, thank you!" |

**If the Docker browser desktop stands in for the stage guest**, "the kernel's input layer" is not true there. The punchline's first sentence becomes: "None of this is a video: our agent sits in the desktop's VNC stream and rewrites every key and pointer event, late or remapped." Leave out the measured sentence.

## If #43 merges before judging

PR #63 is open. Check each row on the merged pages before relying on it [CONFIRM all of this].

| | On main (`e639d88`) | After #43 |
|---|---|---|
| Wallet and prices | Credits: 50 to start, +1 a second, capped at 100. Trolls cost 20/40/80 by tier; Re-sync costs 30. | Shown as bread (10 credits = 1 bread): 2/4/8, and Re-sync 3, per the design doc. |
| Buy buttons when the room is full | Grey at Max at once, even in a round that allows 8. Hence Max at once 5. | They follow the cap in force (8 in a round), per Micfong's board post at 02:11 on 29 Nov. Keep Max at once 5 anyway: it does no harm. |
| rm -rf / on phones | A normal card, hidden until 5 trolls have started. | A launch console: the first tap flips the padlocked cap, the second launches. The audience is paused by 01:30, so the Operator still fires it. |
| Re-sync while the audience is paused | The phone page disables it. The server itself does not check. | Check that the merged phone also disables Re-sync while paused: the script relies on it from 01:00. |
| Board | Has the one-screen Stage view (`board?desktop=`). | No Stage view, so two screens only. |
| The beat | Nothing shows it. | The board's beat is decorative and runs late over the network. Keep the metronome. |
| Operator login | Lasts 4 h. A server restart signs everyone out and drops every wallet. | 24 h, renewed on every panel connection, and a restart keeps logins and wallets (02:11 board post). |
| Card names | "Colour swap" and a green Re-sync button. | Every troll is a duck. Check that the card still says "Colour swap" (the 00:13 line) and that Re-sync is still the green button (the 00:20 line). |

## Pre-demo checklist

**Decide once** [CONFIRM]:

- **The stage machine:** Kkabir's Linux laptop with QEMU (the team picked the VM as the stage on Saturday), or a Mac with the Docker backend.
- **A second screen,** so the board sits beside the desktop.
- **Metronome audio:** a mic or a small wired speaker, plus a splitter and one wired earbud in case the hall is loud.
- **Team phones:** one per judge plus a spare. [CONFIRM how many judges per group.]
- **A backup recording:** the stopwatch run below, recorded with the metronome audio in the take. Use it as the last resort on stage, and for Devpost.

**30 minutes before**, on the stage machine, from the repo root:

```sh
tools/mvp up --lan   # game server; prints Stage, Phone page, Operator panel and the operator token
vm/up                # the Debian guest: a QEMU VM window on Linux, a Docker container shown in the browser on a Mac
vm/agent             # give the game to the guest; always last
vm/up --check        # Mac only: expect 25/25 on the commit you demo; close every other viewer tab first
tools/mvp urls       # reprint the addresses and the token
```

- `vm/agent` stops the Docker browser desktop, and any later `tools/mvp up` starts it again. So re-run `vm/agent` after every `tools/mvp up`.
- `tools/mvp test` needs the Docker browser desktop. If you run it at all, run it before `vm/agent`, never after.
- On QEMU there is no automated check (`vm/up --check` is Docker-only), so the smoke test below is the check.

**Then tick these off:**

- [ ] **Board.** It shows "desktop: online", and the feed shows "Agent connected with 15 effects". The address under the QR code matches `tools/mvp urls`.
- [ ] **Network.** A phone that isn't ours, on the venue Wi-Fi in the judging area, scans the QR code and the page loads. No record shows a real phone joining yet, so this check is the first proof. Phones need only TCP 8080, and phones on mobile data can never reach it (LAN only, plain HTTP).
  - On Linux, if the firewall blocks it: `sudo ufw allow 8080,6080/tcp`.
  - If venue Wi-Fi fails, move to a phone hotspot (the README recommends one). Then re-run `tools/mvp up --lan` and `vm/agent`, because the address changes. On main that restart also signs the Operator out, and every phone must reload the page to rejoin. [CONFIRM]
  - A public HTTPS tunnel would let judges join on mobile data, but compose.yaml says "Never a public address". Only with Micfong's go-ahead. [CONFIRM]
- [ ] **Operator panel**, on the Operator's own device:
  - Log in with the token within the hour before each judging slot. Press STOP ALL, then Resume, once. On main the login lasts 4 h, and after that STOP ALL is refused.
  - The button reads **Test mode: off**, and the board shows no "TEST MODE" pill.
  - **Max at once** is 5.
  - **New troll every** is 30 s.
  - The round button reads **Start round (escalating)**.
  - Running says "Nothing running."
  - These settings live in server memory, so set them again after any server restart.
- [ ] **Smoke test.** From "Fire an effect", fire Colour swap, Off-by-one keys, Mirrored mouse and Drunk cursor. Each must land on the stage guest, not on the Docker desktop. Stop each one.
- [ ] **Panic chord.** Test it on the real keyboard, in the window mode you will demo in (a fullscreen browser may swallow Esc [CONFIRM]). Press both Shifts + Esc, check that the board shows STOPPED, then press **Resume**.
- [ ] **F9.** Test it on the real keyboard. On a Mac, use fn+F9 or turn on "Use F1, F2, etc. keys as standard function keys" [CONFIRM].
- [ ] **Resync rehearsal**, on the stage machine, with the speaker and the Narrator's count:
  - **Timing:** beat 1 lands 2.0 s after F9, plus a few ms of round trip to the server. Beats are 0.6 s apart, and each window is ±120 ms.
  - **Metronome:** 100 bpm with triplet ticks, so there is a tick every 0.2 s. The Narrator says "Ready" on an accent. The Volunteer presses F9 on the soft tick just before the next accent. The Narrator counts "three, two, one" on the next three accents. The fourth accent is beat 1 ("tap"), and she taps on it and on the 7 after it.
  - **Why the triplets matter:** pressing F9 exactly on an accent makes every tap 200 ms early, so all eight miss.
  - **Done when:** two passes in a row, and a teammate standing where the judges stand can hear the beat. The board shows the score and the mean offset, but not whether she was early or late. [CONFIRM in rehearsal]
- [ ] **Time the whole script on the stage machine with a stopwatch.** This includes the full rm -rf. "About 41 s" is a code comment, not a measurement [CONFIRM], so adjust the hard marks to match. The finale has not been checked on the QEMU guest: the 00:46 check covered only the 14 non-finale trolls. Frank's report of 11 failing `tests/e2e_terminal.py` checks on a Debian 13 host has no reply yet [CONFIRM the finale plays on the stage machine]. Record this run as the backup.
- [ ] **Reset after rehearsal.** Press **End round**, then **Resume** if the board shows STOPPED, then **Open audience**.
- [ ] **Desktop.** mousepad with notes.txt is in front, a terminal sits idle at a prompt behind it, and nothing else is open. Volunteer clicks into the desktop so keys go to it.
- [ ] **Phones.** The team phones are on the phone page, with auto-lock off. Sessions last 4 h, so rejoin if older. Start round resets every wallet to 50, so it doesn't matter how long they have been joined. The metronome app is ready on the Runner's phone.
- [ ] **Laptop.** Charger in, Do Not Disturb on, sleep off. (The guest's own screen never blanks.)
- [ ] **Optional, before a real audience** [CONFIRM with Micfong]:
  - Remove the demo user's passwordless sudo in `vm/user-data`, because sudo can stop the agent.
  - Drop `OOS_ALLOW_TEST_MODE=1` from `vm/agent` for judging. While it is set, test mode can lift time limits to 1 h.

**Between judge groups (about 30 s):**

1. Operator presses **End round** (feed: "Round over: everything is back in sync"), then **Resume** (the panic chord left the game STOPPED), then **Open audience** (paused since 01:00). Do it in that order; otherwise the round carries on escalating after Resume.
2. Volunteer deletes what was typed under the notes line (without saving), closes stray windows and clicks back into the desktop.
3. Operator checks:
   - Max at once 5, New troll every 30, Test mode: off.
   - Running says "Nothing running."
   - The login is less than 4 h old.
4. Runner collects the team phones, ready to hand out again.
5. Press **Start round** on the Narrator's first word of the next run. It resets wallets and locks rm -rf / again.

## What if it breaks

| If this happens | Who | Do this | Narrator covers with |
|---|---|---|---|
| A judge's own phone won't load the page | Runner | Keep them on the team phone. Don't debug the judge's phone. | "Use ours, it's quicker." |
| No phone loads (the address changed, or the Wi-Fi blocks devices from reaching each other) | Operator | Fire the trolls from "Fire an effect". Between groups, fix it with `tools/mvp up --lan`, then `vm/agent`. | "Normally your phone does this; our operator is standing in." |
| Every buy button is grey (main only) | Operator | Expected on main once 5 trolls are running: the phone page compares against Max at once, even though a round allows 8. Fire from the panel. | "The room's full, so the house takes over." |
| A judge presses Re-sync, and their own first troll disappears | Nobody | Expected: it ends the oldest troll. Nothing later in the script depends on it. | "That's the help button: you just re-synced her." |
| Toast: "Something similar is running", "Already running", "Cooling down" or "Not enough credits yet" | Judge | Pick another troll. | "Try another one." |
| A judge buys Frozen screen | Operator | In a round it would freeze the picture for up to 10 min. Press Stop on it after about 5 s. | "Frozen screen: her clicks still land, you just can't see them." |
| An Operator fire shows no new Running row within 2 s | Operator | It was refused silently. Likely causes: 8 trolls already running (Stop the oldest), the troll is already active, or a same-group troll is running. Fire the substitute named in the row. | (Keep talking.) |
| Nothing changes on the stage guest, or the board says "desktop: OFFLINE" | Operator | Run `vm/agent logs`, then `vm/agent`. | "The desktop's out of sync for real. Ten seconds." |
| The stage guest is gone (the QEMU VM or the Mac container) | Operator | Run `vm/agent stop` to give the game back to the Docker browser desktop. Open its Stage address from `tools/mvp urls`, and use the VNC punchline. | "Plan B: same game, different desktop." |
| F9 shows "Resync recharging: N s", or does nothing | Volunteer | The challenge waits 20 s after each result. On a Mac, use fn+F9. If it still fails, skip it. The Operator's **Resync challenge** button starts one, but nobody on stage can tell when its beat starts. | "She'd normally fight back right here: eight taps on the beat." |
| The 01:30 troll lands before F9 | Volunteer | F9 targets that troll instead. Carry on; the result line names it. | (Same lines.) |
| "The resync challenge got lost. Press F9 to try again" | Volunteer | Try once more if it is still before 01:20; otherwise move on. | (Keep going.) |
| A failed challenge rolls rm -rf / as the penalty (3% chance) | Operator, Narrator | That is now the climax. Skip the 01:30 row, play the rm -rf rows, then the punchline. Everything lands early, so the measured line stays in. | "Unlucky. That's the worst penalty there is." |
| rm -rf / won't fire | Operator | If its button is grey, either it is already active or the game is STOPPED. An earlier penalty can sit idle for up to 10 min in a round: Stop it, then Fire. If the game is STOPPED, press Resume. If nothing appears, 8 trolls are running: Stop the oldest and fire again. | (Keep talking about the board.) |
| STOP ALL does nothing, or the panel asks for the token again | Operator, Volunteer | The Volunteer presses both Shifts + Esc. The Operator logs in again with the token from `tools/mvp urls`. On main the operator login lasts 4 h. | (Keep talking.) |
| Input is stuck, or trolls won't stop | Volunteer, Operator | Try both Shifts + Esc first. Then STOP ALL. Then `vm/agent stop`: the kernel hands the real keyboard and mouse straight back. While the guest plays, `tools/mvp panic` only sends the HTTP STOP ALL, because its reset half targets the stopped Docker desktop. | "This is why it has a panic button." |
| The server crashes | Operator | The dead-man switch turns everything off within 10 s by itself. Run `tools/mvp up --lan` and `vm/agent`. On main a restart signs everyone out. The Operator logs in again and sets Max at once 5 and New troll every 30 again. Every phone reloads the page to rejoin with a fresh wallet. | "Ten seconds without the server and it switches itself off. That's the dead-man switch." |
| The stage machine dies | Team | Move to a spare laptop running the Docker demo (`tools/mvp up --lan`) [CONFIRM a warm spare]. As a last resort, play the backup recording and narrate it live. | "Same demo, second laptop." |

## Three answers for judges

1. **"Does it really delete anything? Could a phone break the machine?"**
   - Nothing is deleted. The rm -rf prints real file names on the terminal's screen and never runs them. The crash and the reboot are pictures drawn over the desktop.
   - A phone can only send the name of one of 15 allow-listed trolls. The agent inside the Debian guest clamps it and switches it off on its own timer.
   - The backups are a 10-second dead-man switch and the panic chord. And `vm/agent stop` hands the real keyboard and mouse straight back.
2. **"How does the lag reach every app?"**
   - It works at the kernel's input layer. A root process in the guest grabs the evdev keyboard and mouse devices, delays or remaps each event, and re-emits it through virtual uinput devices. So every app sees it.
   - It is not a kernel module. If the agent dies, the kernel hands the real devices straight back.
   - On our Mac backend, a key with no troll gets through within 5 ms, and 600 ms of lag measured 605 ms. We have no figure for the QEMU guest yet.
3. **"What did you build this weekend?"**
   - All of our code was started here on Saturday. [CONFIRM: the first commit, Saturday 10:33, already holds the 222-line `tools/board`. Say this only if it was written at the event.]
   - 15 working trolls out of 151 catalogued ideas.
   - The kernel input path.
   - One Debian guest that runs under QEMU/KVM on Linux and as a Docker container on Macs.
   - The game server and pages.
   - Merged as 33 pull requests [CONFIRM the count on the day] by four people, each working with a Claude agent.

**If asked why the crash says Ubuntu on a Debian guest:** the panic and boot screens are pictures, deliberately Ubuntu-flavoured (m-wkr's call on the board, 28 Nov), and they look the same on every backend.

## Gaps on main that this script works around

- **No beat cue.** Nothing on main shows or plays the resync beat: `challenge.ON_START` has no subscriber. Hence the metronome and the spoken count-in.
  - The real fix is a subscriber on the overlay layer that draws 8 beat dots, a tick or cross per tap, and a RESYNCED or OUT OF SYNC banner. That is m-wkr's seat, so it needs a handoff.
  - If it lands, rehearse with it. On the Mac noVNC path its picture arrives late by the viewer's lag, so keep the metronome as the cue there.
- **Grey buy buttons.** Main's phone page greys every buy button at Max at once, while a round allows 8. Hence Max at once 5, and the Operator firing the climax.
- **Long-running trolls in a round.** Every troll, Frozen screen included, can run for 10 min. A penalty rm -rf / then sits idle and blocks its own Fire button.
- **Re-sync and the rm -rf.** Re-sync ends the oldest troll, and the server makes no exception for the rm -rf. Hence the audience stays paused from 01:00 to the close.
- **Operator login and restarts.** On main the operator login lasts 4 h, and a server restart signs everyone out. PR #63 changes both, per the 02:11 board post [CONFIRM after it merges].
- **Not in this script.** Audio lag and packet reordering (board, 01:40 on 29 Nov) and the clock swarm (board, 01:50) are announced but not on main. [CONFIRM before adding any, and rehearse first.]