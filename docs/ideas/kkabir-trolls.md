# Troll ideas (Kkabir)

Brainstormed effects for OUT OF SYNC. These are ideas, not specs: [PLAN.md](../PLAN.md) and [EFFECTS.md](../EFFECTS.md) are the source of truth for what gets built. Every effect has to be reversible (see #4). ⭐ marks the strongest fits for the "out of sync" theme.

## Original list
- RGB → RBG colour channel swap
- Shift every ASCII code by 1 (type `a`, get `b`)
- Click-timing game: click on the beat or face a 3% chance of `rm -rf`. The plan settled on a **fake delete**: real-looking output, with the demo folder hidden behind an overlay and restored after 10 s.
- Each command you run gets swapped for a random one
- `cd` lands in a random nearby directory, picked from a normal distribution around where you are

## Input
- ⭐ **Keystroke lag**: keys arrive 0.3–2 s late. Every audience donation adds more delay.
- ⭐ **Click ghost**: the cursor is drawn 40 px away from where clicks actually land.
- **Ice mouse**: the cursor keeps sliding with momentum after you stop moving.
- **Slow rotation**: mouse axes rotate 5° more each minute, until up is left.
- **Transposition typos**: two keys you type close together sometimes swap ("teh").
- **Layout drift**: two letter keys swap every minute, so the keyboard slowly scrambles.
- **Scroll flip**: scroll direction reverses on every scroll.
- **Caps gremlin**: Caps Lock toggles itself at random.
- **Laggy clicks**: a click fires 1 s late, at wherever the cursor is by then.

## Display / UI
- ⭐ **Display behind input**: the screen shows what happened 2 s ago, so you're always reacting to the past.
- ⭐ **Split-time screen**: the top half is live and the bottom half is delayed, so windows tear apart when you drag them.
- ⭐ **Language drift**: the interface switches language part by part, so the taskbar, menus, dialogs and every app each end up in a different language. Ways to escalate:
  1. each app opens in a random language;
  2. one menu item or button label changes language at a time;
  3. the audience donates to pick the next language.

  Undo: put everything back in its original language.
- **Hue drift**: the colour palette rotates slowly. Builds on RGB→RBG.
- **Screen tilt**: the screen rotates 1° per minute, or mirrors horizontally on a donation.
- **Shy windows**: windows dodge away from the cursor.
- **Swapped titles**: windows trade title bars with each other.
- **Fake damage**: a cracked-glass overlay or fake dead pixels.

## Audio
- ⭐ **Lip-sync drift**: video audio plays 1.5 s out of sync and drifts further over time.
- **Late key clicks**: typing sounds play out of time with the keys.
- **Channel drift**: the left channel runs 200 ms behind the right.
- **Off-tempo metronome**: a faint background tick that's slightly off-beat, to wreck your rhythm. Pairs with the click game.
- **Mixed-up sounds**: the error sound plays on success and the success sound on errors.

## Time
- ⭐ **Clock swarm**: every minute a new clock appears on the desktop. Every one of them is wrong, but their average is always exactly right. Each new clock's offset is chosen so all the errors still add up to zero, so they get further apart as more appear while the average never moves. Optional extra: each clock also runs at its own wrong speed, and the speeds still average to normal.
- ⭐ **Clocks disagree**: the taskbar clock, `date` and the browser each show a different time.
- **Wrong speed**: the system clock runs at 1.1× or counts backwards.
- **Random sleep**: `sleep 1` takes anywhere from 0.1 to 5 s.
- **Odd timestamps**: `ls -l` shows dates in 1970 or in the future.

## Shell / terminal
- ⭐ **One command behind**: each command shows the previous command's output.
- ⭐ **Clipboard one behind**: paste gives you the previous copy.
- **Reverse autocorrect**: correct commands get "autocorrected" into typos (`git` → `gti`, `ls` → `sl`).
- **Bad tab completion**: completes to a neighbouring file.
- **Lying `pwd`**: `pwd` and the prompt show the wrong directory (or `root@`, for the scare).
- **Planted history**: `history` lists embarrassing commands you never ran.
- **Flipped results**: successful commands print error-looking messages, and errors print "done".
- **Wrong man pages**: `man ls` opens the page for `cat`.
- **Shuffled `ls`**: files come out in random order, or with backwards names.

## Files / apps
- ⭐ **Off-by-one open**: opening a file or app opens the one next to it in the list or menu.
- ⭐ **Stuck sync**: a fake "Syncing your files… 99%" bar that never finishes and goes backwards on each donation.
- **Shuffled view**: files display with shuffled lines in the editor, while the bytes on disk stay untouched.
- **Name swaps**: file names swap with their neighbours and swap back later.
- **Fake update**: a fake "Installing updates, do not turn off" screen.
- **Tab shuffle**: browser tabs reorder themselves.

## Network (inside the VM only)
- ⭐ **Out-of-order packets**: real packet reordering and 2 s of latency, so pages load in the wrong order.
- **Backwards downloads**: download progress bars run backwards.
- **Wrong sites**: every site redirects to one harmless page, set by the audience.

## Computer vision
Face, hand and pose tracking (e.g. MediaPipe) runs in real time on a laptop CPU or in a phone browser.

### Victim's webcam
- ⭐ **Blink edits**: the screen only changes while your eyes are closed. A window moves, a word changes, or the clock jumps. People usually miss changes made during a blink.
- ⭐ **Mirror lag**: a small webcam window shows the victim 3 s late, so they're out of sync with themselves. Each donation adds delay.
- ⭐ **Red light, green light**: when the victim looks away, the desktop acts up (types, moves windows, scrolls). When they look back, it freezes. Head direction is enough to detect this, so it doesn't need precise eye tracking.
- ⭐ **Rage meter**: a furrowed brow or open mouth reads as frustration, which adds typing lag. A smile pops up "glad you're enjoying it" and steps the effects up. The audience sees the meter.
- **Delayed voice**: when the camera sees the victim's mouth moving, their voice plays back 200 ms late through the speakers. Hearing yourself that late makes most people stammer.
- **Counter-tilt**: the screen rotates opposite to the victim's head tilt, so it never looks level.
- **Lean zoom**: text shrinks as the victim leans toward the screen and grows when they lean back.
- **Backwards nods**: confirm dialogs are answered by head movement, but reversed. A nod means No and a shake means Yes.
- **Gesture swap**: a thumbs up closes the window and an open palm opens a random app.
- **Shy target**: the button the victim faces drifts away from where they're looking.
- **Slouch punishment**: posture tracking triggers an effect whenever the victim slumps.

### The VM's own screen
- ⭐ **Button swap**: read the text on screen and swap button labels in an overlay, so "Save" reads "Delete" and "OK" trades places with "Cancel". The button still does what it really does.
- **Reading scrambler**: combine head direction with on-screen text detection to scramble only the line the victim is reading.
- **Video face offset**: detect faces in any video playing in the VM and shift them half a second out of sync with the rest of the frame.

### Audience phones
- ⭐ **Crowd tug-of-war**: each phone counts its holder's arm waves or claps as "donations" for the Sync meter.
- **Mexican wave**: a wave detected across many phones triggers a big effect.
- **Pose voting**: the audience votes for the next effect by doing a pose at their phone camera.

### Things to check first
- **Getting the webcam into the VM**: either pass the USB webcam through to the VM, or run the vision on the host and send only events into the VM ("blink", "looked away"). The second is easier and keeps effects inside the VM, because the host only reads the camera.
- **Privacy**: process all video locally and never send camera frames to the server, especially from audience phones.

## Audience / game layer
- ⭐ **Sync meter**: the victim taps on a beat to keep the meter in sync while the audience donates to push it out. The more out of sync it gets, the more effects stack. This is the click game turned into the core mechanic.
- **Paid resync**: the victim earns an undo for one effect by winning a short rhythm minigame.
- **Donation tiers**: small donations buy small trolls and big donations buy big ones, with a live donor leaderboard and a victim cam.
- **Live typing feed**: phones show what the victim is typing, delayed, as a feed.
- **Keyboard swap**: with two VMs, each player's keyboard and mouse control the other machine.
