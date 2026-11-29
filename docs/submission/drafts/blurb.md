# Out of Sync: submission copy

Everything below describes `main` at e639d88 (29 Nov). No test was re-run for this draft. Pieces 1 to 3 have no [CONFIRM] tags inside them, but check the word limits and the troll count (items 1 and 6 at the end) before you paste them. Every [CONFIRM] is collected at the end.

## 1. One-sentence pitch (45 words)

The audience spends fake credits from their phones to knock a Linux desktop on the projector out of sync (keys land late, the mouse runs backwards, windows slide away), while the volunteer at the keyboard fights back by tapping Space in sync with eight beats.

## 2. 50-word description

Out of Sync turns the projector's Linux desktop into a party game. Phones scan a QR code and spend fake credits on trolls: late keystrokes, a mirrored mouse, a fake rm -rf / that "crashes" the machine. The volunteer fights back by tapping eight beats in sync. Nothing is deleted.

*Alternative with a technical hook instead of the rm -rf (also 50 words):* Out of Sync turns the projector's Linux desktop into a party game. Phones scan a QR code and buy trolls with fake credits; an agent inside it then lags or remaps its real keyboard and mouse. The volunteer fights back by tapping eight beats in sync. Every troll times out.

## 3. 150-word description (camhack.org form)

In Out of Sync, the audience knocks a computer out of step with the person using it. A volunteer at a Linux desktop on the projector tries to type one sentence. Everyone else scans a QR code, gets a nickname like "Wobbly Walrus" and fake credits, and spends them on fifteen trolls: keyboard lag, a mirrored mouse, clicks that land where the pointer was. After five trolls, phones unlock a fake rm -rf / that "crashes" and "reboots", then admits it was joking. Nothing is deleted.

To fight back, the volunteer presses F9 and taps Space on eight beats. Tap in sync and the newest troll goes; mash and you lose points.

Inside that desktop, a root process grabs the evdev keyboard and mouse at the kernel's input layer and re-emits every event through uinput, late or remapped. Every troll times out; a dead-man switch and panic chord stop everything.

## 4. Two-minute demo video

One recording serves three purposes:
- the Devpost hero video, also linked under "Try it out" in place of "no hosted demo";
- a 5 to 8 s GIF of shot 8 for the top of the Devpost media;
- the stage backup if the live demo fails.

### Before filming

- **Machine:** film on the guest that `vm/up` builds, not the `tools/mvp` container. Shot 4's kernel line is only true on the `vm/up` guest.
  - On Linux that guest is a QEMU/KVM VM.
  - On a Mac it is the same cloud-init guest, run as a Docker container on Docker Desktop with the same root agent and kernel input path. Don't call it a VM on camera.
- **Test mode off:** with it on, the phone buttons read "free" and the board shows a TEST MODE pill, which contradicts the spoken prices.
  - A wallet starts at 50 credits, gains 1 a second and stops at 100.
  - To afford the 80 for the mirrored mouse right after spending 40, use a second phone that joined at least 30 s earlier, or wait about 70 s.
- **Operator panel:** log in again shortly before filming, and never show the login token.
- **Framing:** keep the volunteer's hands and the screen in one frame for every troll shot. Otherwise lag and mirroring can't be seen.
- **Buy while 2 or fewer trolls run:** main's phone page greys out every buy button once 3 trolls are running, even in a round. Film phone purchases only then, and film each montage clip on its own.
- **Round speed:** set "New troll every" to 10 s for shot 6. The feed line will then say 10 s.
- **Unlocking the rm -rf /:**
  - "Start round" resets the unlock count, so the phones see rm -rf / once 5 trolls have started after it.
  - "Start round" also resets every wallet to 50, so the 80 for the rm -rf takes at least 30 s to save up after it.
  - "End round" does not lock it again, but "New round" does. That matters for retakes.
  - If the phone does not show it, fire it from the operator panel's Fire list instead.
- **Shot order:** keep the resync shot (7) before the rm -rf shot (8). Once its show is over, an idle rm -rf becomes the newest troll, and F9 would target it.
- **Nobody re-syncs during shot 8:** Re-sync ends the oldest troll that has been on for 3 s, and nothing exempts the rm -rf. After End round it is the only troll running, so a single Re-sync from any phone stops the show partway.
  - Have only the filming phone joined, or press Pause audience as soon as it starts. Main's phone page then greys out Re-sync.
  - Reopen the audience afterwards.
- **Time the rm -rf:** time the full sequence with a stopwatch on the filming machine, from the buy until the "jk" terminal closes. The only figure so far is a code comment ("about 41 s"), and both live scripts budget around it.
- **Keep the uncut takes:** an uncut run of the whole video is the stage backup recording.
- **Feed lines:** quote them without the seconds, because the board may show one second less than expected. Round trolls read "(until stopped)".

### Shot list and voice-over

**1. 0:00–0:07 · Cold open**
- Picture: wide shot of the volunteer typing into the notes file on the projector, hands and screen in one frame.
- On screen: "Type this sentence while the audience plays: the quick brown fox jumps over the lazy dog"
- Voice-over: "Our volunteer has one job: type one sentence."

**2. 0:07–0:16 · The room joins**
- Picture: the QR code on the board, a phone scanning it, then the phone page showing its nickname and credits counting up.
- Voice-over: "Everyone else scans this code. Each phone gets a random nickname and fifty fake credits, with one more every second."

**3. 0:16–0:28 · Keyboard lag**
- Picture: a thumb taps Keyboard lag. Cut to the board feed, then to a split of the volunteer's hands typing beside letters arriving late.
- On screen: "<nickname> unleashed KEYBOARD LAG"
- Caption, Mac backend only: "600 ms set · 605 ms measured" for 2 s. That figure was measured on the Mac backend (PR #49). Leave the caption out if you film on QEMU, which has no measurement.
- Voice-over: "Forty credits buys keyboard lag. Every key now lands more than half a second late."

**4. 0:28–0:42 · Mirrored mouse**
- Picture: Mirrored mouse bought from a phone. The hand moves right and the pointer goes left; the hand moves up and the pointer goes down.
- On screen: "<nickname> unleashed MIRRORED MOUSE", then a small caption: "evdev → trolls → uinput"
- Voice-over: "Eighty buys a mirrored mouse. Left is right, and up is down. This is not a video filter: a root process grabs the keyboard and mouse at the kernel's input layer."

**5. 0:42–0:51 · Montage, about 2 s each**
- Picture:
  - Off-by-one keys: typing "hello" gives "ifmmp".
  - Drunk cursor overshooting and wobbling.
  - Drifting windows bouncing off the screen edges.
  - Colour swap turning the whole screen's colours wrong.
- Voice-over: "There are fifteen trolls. Off-by-one keys. A drunk cursor on a spring. Windows that wander off. Every colour swapped."

**6. 0:51–1:02 · The computer joins in**
- Picture: the operator presses "Start round (escalating)". The board feed fills with trolls credited to "The OS".
- On screen: "ROUND STARTED: a new troll every 10 s. Press F9 to fight back", then, for example, "The OS unleashed DRIFTING WINDOWS (until stopped)"
- Voice-over: "Then the computer joins in. In a round, it adds a troll of its own on a timer, mildest first, and they all stay on."

**7. 1:02–1:23 · Fighting back** [CONFIRM: beat cue]
- Setup: nothing on main shows or plays the beat, so a teammate runs a metronome.
  - Set it to 100 bpm with triplet ticks: an accent every 0.6 s, soft ticks 0.2 s apart.
  - The volunteer presses F9 on the soft tick just before an accent. The 2 s silent lead-in then puts beat 1 on the 4th accent, counting the accent right after F9 as the 1st. Tap Space on that accent and the next seven.
  - Play the metronome through a speaker near the camera mic, so viewers hear what the volunteer hears.
  - Add a small caption such as "Beat: a teammate's metronome". Do not add a beat graphic in the edit: the product shows none.
  - F9 goes to the server and back before the beats are scheduled, so rehearse on the filming machine until it passes twice in a row. A retake waits 20 s; F9 meanwhile posts "Resync recharging".
  - If an in-desktop beat overlay lands before filming, film that instead and drop the metronome.
- Picture: the volunteer presses F9, then a close-up of the hand tapping Space with the metronome audible. Cut to the board feed result. If the take fails, the penalty troll shows the other outcome.
- On screen: "RESYNC ATTEMPT on <NEWEST TROLL>: tap Space on the beat!", then "RESYNCED <TROLL> (<score>/8, off by <N> ms on average)" or "OUT OF SYNC (<score>/8, off by <N> ms): PENALTY!"
- Voice-over, before F9: "To fight back, the volunteer presses F9 and taps Space in sync with eight beats to remove the newest troll."
- Silence through the taps.
- Voice-over, over the result: "Mash and you lose points. The taps are timed before any troll touches them."

**8. 1:23–1:48 · rm -rf / (cut the real sequence to 25 s)**
- Before this shot, press End round so the desktop comes back clean.
- Picture, in order:
  - A phone buys "rm -rf /" (1 s).
  - A terminal opens front and centre and types `sudo rm -rf / --no-preserve-root` (3 s).
  - "removed '...'" lines scroll past (3 s).
  - The kernel panic screen with "Kernel panic - not syncing: Attempted to kill init!" (3 s).
  - The SeaBIOS screen and the GRUB countdown (2 s).
  - The boot log, closed in on the two red lines (4 s; freeze the frame in the edit if needed):
    - "[FAILED] Failed to start sanity.service - Restore User Sanity."
    - "[FAILED] Failed to start trust.service - Trust In This Computer."

    Shot 9's last line calls back to the second.
  - The login screen typing its own password (2 s).
  - The desktop back exactly as it was (1 s).
  - "jk we got you" in the terminal (3 s).
  - The calm desktop after that terminal closes (3 s).
- On screen: "<nickname> unleashed RM -RF /"
- Voice-over:
  - At the buy: "After five trolls, the phones unlock one more."
  - Then silence through the whole sequence, "jk we got you" included, until that terminal closes.
  - Over the calm desktop: "Nothing was deleted, and nothing restarted."

**9. 1:48–2:00 · Safety and end card**
- Picture:
  - First fire one or two visible trolls from the operator panel, such as Drunk cursor or Drifting windows.
  - The volunteer holds both Shift keys and presses Esc, and everything snaps back.
  - The board feed reads "PANIC: everything stopped and held", and Running now reads "Everything is in sync."
  - The panic holds, so press Resume afterwards.
- End card: Out of Sync · CamHack 2026 · Micfong, Kkabir, May, Frank · github.com/micfong-z/2026-camhack [CONFIRM: repo visibility]
- Voice-over: "Every troll times out, and both Shift keys plus Escape put everything back in sync. Your trust in this computer, though: failed to start. Out of Sync."

### Script for recording (193 words)

Our volunteer has one job: type one sentence.

Everyone else scans this code. Each phone gets a random nickname and fifty fake credits, with one more every second.

Forty credits buys keyboard lag. Every key now lands more than half a second late.

Eighty buys a mirrored mouse. Left is right, and up is down. This is not a video filter: a root process grabs the keyboard and mouse at the kernel's input layer.

There are fifteen trolls. Off-by-one keys. A drunk cursor on a spring. Windows that wander off. Every colour swapped.

Then the computer joins in. In a round, it adds a troll of its own on a timer, mildest first, and they all stay on.

To fight back, the volunteer presses F9 and taps Space in sync with eight beats to remove the newest troll.

(silence: the metronome and the taps)

Mash and you lose points. The taps are timed before any troll touches them.

After five trolls, the phones unlock one more.

(silence until the "jk" terminal closes)

Nothing was deleted, and nothing restarted.

Every troll times out, and both Shift keys plus Escape put everything back in sync. Your trust in this computer, though: failed to start. Out of Sync.

### [CONFIRM] before using

1. **Word limits:** check the real limits on camhack.org and Devpost. The counts above split on spaces, so "rm -rf /" counts as three words. On that count piece 1 is 45 words, both versions of piece 2 are 50, and piece 3 is 150.
2. **Beat cue (shot 7):** nothing on main shows or plays the beat to the volunteer.
   - The challenge is a silent 2 s lead-in, then 8 beats at 100 bpm. A tap counts within ±120 ms. The score is hits minus misses, and a pass needs 6.
   - The only prompt is the feed line "tap Space on the beat!".
   - The in-desktop overlay was assigned to m-wkr and is not built.
   - Shot 7 uses the metronome until it is built. If neither works on the day, cut the shot.
3. **Which UI gets filmed:** the shots assume main's plain dark pages. PR #63, the ducks-and-bread redesign, was open and not merged at this pass. If it merges first:
   - Re-shoot the phone and board shots.
   - Check whether the "2 or fewer trolls" note still applies.
   - Swap three voice-over lines to match the bread prices (10 credits = 1 bread):
     - Shot 2: "Each phone gets a random nickname and five bread, with one more every ten seconds."
     - Shot 3: "Four bread buys keyboard lag."
     - Shot 4: "Eight buys a mirrored mouse."
4. **Real phones:** docs/MVP.md (28 Nov) says no real phone had scanned the QR code yet. Confirm that a phone joins over the LAN before filming shot 2.
5. **Repo visibility:** the repo was private at review time, and the end card shows its address. Make it public before submitting, or take the address off the end card.
6. **Troll count:** "fifteen" (piece 3 and shot 5) is the count on main at e639d88. Recount if audio lag, packet reordering or other new trolls land before filming or submitting.

Sources checked in this pass, read-only, at e639d88:
- `/Users/micfong/Hub/Development/Competitions/2026-camhack/.claude/worktrees/46-vm-docker/server/oos_server.py`:
  - the feed line formats;
  - `_fix` picks from every troll that has been on for 3 s, with no exemption for the rm -rf.
- `/Users/micfong/Hub/Development/Competitions/2026-camhack/.claude/worktrees/46-vm-docker/web/index.html`: Re-sync greys out while the audience is paused.
- `/Users/micfong/Hub/Development/Competitions/2026-camhack/.claude/worktrees/46-vm-docker/agent/oos_agent/challenge.py`: the 2.0 s lead-in and the 0.6 s beat spacing behind the metronome method.
- `/Users/micfong/Hub/Development/Competitions/2026-camhack/.claude/worktrees/46-vm-docker/agent/oos_agent/effects/terminal.py` and `screens.py`:
  - 45 lines a second for 4 s, then 1.5 s of calm and a 4 s joke;
  - the "about 41 s" comment;
  - the two red boot lines.
- `gh pr list`: PR #63 is open.