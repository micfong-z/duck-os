# INPUT track: keyboard and mouse desync on Linux

Research host was macOS with no Linux guest and Docker forbidden, so **no effect was executed on the target platform**. Evidence tags: `docs: <url>` means the page was fetched and read in this session; `docs (search summary): <url>` means only a search-engine summary of the page was seen; `docs (unfetched): <url>` means cited from memory and must be verified; `ran` is used only for the pure-logic self-test described under "Proof-of-concept snippets" (macOS, no devices).

## Verdict

1. Feasible and safe: 34 reversible input effects. Build **one backend-independent event pipeline** (effects are stages) with two thin backends, not 34 separate hacks.
2. VM backend: evdev `EVIOCGRAB` on the real devices + reinjection through `/dev/uinput` with python-evdev (arm64 packages exist on trixie 1.9.1 and noble 1.7.0). It sits below the display server, so it behaves the same on X11 and Wayland. Python is fast enough; no C needed.
3. Container MVP backend: there is no evdev, so use a small asyncio **RFB proxy** between websockify and Xvnc (KeyEvent is 8 bytes, PointerEvent 6 bytes). Same stages, same undo. X-only one-liners (`xinput`, `xset`, `setxkbmap`) are cheap extras, not the foundation.
4. The main risk is visibility, not injection: host- or client-drawn cursors (SPICE client mouse mode in UTM, noVNC local cursor) show where the hand is, not where our transformed pointer is. Budget a 10-minute test and a software-cursor fix first.
5. A daemon crash releases the grab (kernel source confirms); a hang does not, so a systemd watchdog plus a raw-level panic chord are mandatory.

## Summary table

Layer key: **P** = shared pipeline (evdev+uinput backend in the VM, RFB-proxy backend in the container); **X** = X11 client command. Nothing was run on Linux, so every row is `needs-testing` at best.

Effort is **per effect, on top of the shared pipeline**; do not sum the rows without adding the one-off costs: pipeline core S (drafted, logic-tested), VM evdev backend M (drafted, never run), container RFB backend M (drafted, tested only against fake endpoints), control socket S, cursor-visibility fix S to M (see Pitfalls 1). IN-32's sticky-drag variant is excluded: its side effects have no clean undo.

| ID | Effect | Layer | Effort | Demo impact | Ready? |
|---|---|---|---|---|---|
| IN-01 | Typing latency (fixed) | P | S | 4 | needs-testing |
| IN-02 | Rubber-band latency (random, growing) | P | S | 4 | needs-testing |
| IN-03 | Burst typing (batched delivery) | P | S | 4 | needs-testing |
| IN-04 | Transposed keys (adjacent swap) | P | M | 4 | needs-testing |
| IN-05 | Dropped keys | P | S | 3 | needs-testing |
| IN-06 | Stuttering keys (duplicates) | P | S | 3 | needs-testing |
| IN-07 | Fat fingers (neighbour key) | P | S | 4 | needs-testing |
| IN-08 | Layout drift (QWERTY to Dvorak/AZERTY, progressive) | P (or X `setxkbmap`) | S | 5 | needs-testing |
| IN-09 | Mirrored keyboard / inverted arrows | P | S | 3 | needs-testing |
| IN-10 | Sticky modifiers | P | M | 3 | needs-testing |
| IN-11 | SpongeBob case / caps inversion | P | M | 5 | needs-testing |
| IN-12 | Backspace betrayal | P | S | 5 | needs-testing |
| IN-13 | Key repeat chaos | X `xset r rate` (or P) | S | 3 | needs-testing |
| IN-14 | Procrastinating Enter | P | S | 4 | needs-testing |
| IN-15 | Ghost echo (old keystrokes replay) | P | M | 4 | needs-testing |
| IN-16 | Focus lag (typing lands in previous window) | X (xdotool / EWMH) | M | 4 | needs-testing |
| IN-17 | Mouse lag (everything delayed) | P | S | 5 | needs-testing |
| IN-18 | Stale click (lands where cursor was N ms ago) | P | S | 5 | needs-testing |
| IN-19 | Delayed clicks (motion live, buttons late) | P | S | 4 | needs-testing |
| IN-20 | Inverted axes | P (or X matrix) | S | 5 | needs-testing |
| IN-21 | Rotated / slowly rotating axes | P (or X matrix) | S | 4 | needs-testing |
| IN-22 | Slow drift ("wind") | P | S | 4 | needs-testing |
| IN-23 | Jitter / tremor | P | S | 3 | needs-testing |
| IN-24 | Random gain (sensitivity changes) | P | M | 3 | needs-testing |
| IN-25 | Drunk cursor (spring momentum) | P | M | 5 | needs-testing |
| IN-26 | Teleporting cursor | P | S | 4 | needs-testing |
| IN-27 | Stop-motion cursor (2 FPS) / grid snap | P | S | 4 | needs-testing |
| IN-28 | Swapped buttons | P (or X button map) | S | 3 | needs-testing |
| IN-29 | Double-click chaos | P (xfconf variant persists) | S | 3 | needs-testing |
| IN-30 | Reversed scrolling | P (or X) | S | 3 | needs-testing |
| IN-31 | Runaway scrolling | P | S | 4 | needs-testing |
| IN-32 | Butterfingers drag | P | M | 3 | needs-testing |
| IN-33 | Crossed wires (typing kicks cursor, wheel types) | P | M | 4 | needs-testing |
| IN-34 | Input hiccup (freeze, then catch-up) | P | S | 4 | needs-testing |

## Effects

Conventions used below, to keep entries short:

- **Only four stage classes exist as code** (in the PoC section): `Delay`, `PtrMap`, `Drunk`, `Typo`. Every other class name in an Enable line (`GrowingDelay`, `Burst`, `Transpose`, `Remap`, `StickyMods`, `ShiftFlip`, `BackspaceEcho`, `Echo`, `StaleClick`, `Drift`, `Jitter`, `Gain`, `Teleport`, `SampleHold`, `BtnMap`, `DoubleClick`, `ScrollMap`, `ScrollMomentum`, `Butterfingers`, `CrossWires`, `Hiccup`, and helpers such as `rotate_about_centre`, `DVORAK`, `MIRROR`, `QWERTY_NEIGHBOURS`) is a **proposed name for a stage still to be written** against the same three-method API.
- `pipe.enable(name, Stage(...))` / `pipe.disable(name)` are the two calls of the shared pipeline (see "Recommended implementation approach"). `disable` always calls the stage's `flush()`, which delivers or releases everything the stage still holds, so no key stays stuck. The control server would call these over a local socket.
- **Privileges (pipeline, VM):** root, or a user with rw on `/dev/input/event*` and `/dev/uinput`. **Privileges (pipeline, container):** none (a TCP proxy). **Privileges (X commands):** any X client with the session's `DISPLAY`/`XAUTHORITY`.
- **Works on** for pipeline effects is the same unless stated: X11 yes (evdev backend), Wayland yes (evdev backend is below the compositor), container desktop yes through the RFB backend but untested. X commands: X11 yes, Wayland no, container as stated.
- `$PTR` is the X pointer device our effects must target: `oos-virtual-pointer` once the pipeline is grabbing (X no longer hears the QEMU device), otherwise `QEMU QEMU USB Tablet`; in Xvnc it is `TigerVNC pointer`. `xinput list --name-only` shows it.
- Common evidence for every pipeline effect: grab semantics docs: https://github.com/torvalds/linux/blob/master/drivers/input/evdev.c ; uinput docs: https://docs.kernel.org/input/uinput.html ; python-evdev docs: https://python-evdev.readthedocs.io/en/latest/tutorial.html ; RFB framing docs: https://www.rfc-editor.org/rfc/rfc6143.txt

### IN-01 Typing latency (fixed)
- **Experience:** every keystroke appears 300 to 800 ms after it was pressed; the volunteer types ahead of the screen.
- **Mechanism:** pipeline `Delay` stage on `Key` events; FIFO with one constant delay, so order and hold duration are preserved.
- **Enable:** `pipe.enable("kbd.delay", Delay(0.5, kinds=(Key,)))`
- **Undo:** `pipe.disable("kbd.delay")` (flushes queued keys immediately, in order; nothing typed is lost).
- **Observe:** type `hello` in mousepad: letters appear half a second late. Numeric check in the VM: `evtest /dev/input/by-id/*QEMU*kbd` is silent (grabbed) while `evtest` on `oos-virtual-keyboard` shows the events about 500 ms after the key is felt.
- **Privileges:** pipeline.
- **Works on:** X11 yes / Wayland yes / container yes via RFB backend.
- **Effort:** S.
- **Demo impact:** 4.
- **Evidence:** docs: https://python-evdev.readthedocs.io/en/latest/tutorial.html ; logic `ran` (self-test of `Delay`, see PoC section).
- **Risks:** shortcuts also lag (Ctrl+C arrives late). Above about 1 s people stop typing; keep 300 to 800 ms.

### IN-02 Rubber-band latency (random, growing)
- **Experience:** latency wobbles between 50 and 600 ms, or grows by 40 ms per keystroke and snaps back after a pause, like a bad remote desktop.
- **Mechanism:** `Delay(lo, hi)` draws one random delay per key press and reuses it for that key's release; deadlines are forced monotonic so characters never reorder. Growing variant: delay = `min(cap, n_keys_in_burst * step)`, reset after 1.5 s idle.
- **Enable:** `pipe.enable("kbd.rubber", Delay(0.05, 0.6, kinds=(Key,)))` or `pipe.enable("kbd.grow", GrowingDelay(step=0.04, cap=1.5, idle_reset=1.5))`
- **Undo:** `pipe.disable("kbd.rubber")` / `pipe.disable("kbd.grow")` (flush in order).
- **Observe:** hold a steady typing rhythm: text arrives in an uneven rhythm; growing variant visibly falls further behind over a sentence, then catches up when you stop.
- **Privileges:** pipeline.
- **Works on:** X11 yes / Wayland yes / container yes via RFB backend.
- **Effort:** S.
- **Demo impact:** 4.
- **Evidence:** docs: https://docs.kernel.org/input/event-codes.html (press 1 / release 0 semantics); logic `ran` (order-preservation self-test).
- **Risks:** unequal press and release delay stretches a hold; if it exceeds the X repeat delay (500 ms default) the letter auto-repeats. Keep `hi - lo` under 300 ms or reuse the press delay for the release (the PoC does).

### IN-03 Burst typing (batched delivery)
- **Experience:** nothing appears while typing, then a whole chunk lands at once every 2 s (or every 8 keys).
- **Mechanism:** stage buffers `Key` events and releases the buffer on a timer tick or count threshold.
- **Enable:** `pipe.enable("kbd.burst", Burst(period=2.0, max_keys=8))`
- **Undo:** `pipe.disable("kbd.burst")` (flush buffer).
- **Observe:** type a sentence: screen updates in clumps exactly every `period` seconds.
- **Privileges:** pipeline.
- **Works on:** X11 yes / Wayland yes / container yes via RFB backend.
- **Effort:** S.
- **Demo impact:** 4.
- **Evidence:** docs: https://docs.kernel.org/input/event-codes.html
- **Risks:** a key press buffered across the burst boundary without its release would auto-repeat; buffer whole press/release pairs, and release modifiers together with the keys they cover.

### IN-04 Transposed keys (adjacent swap)
- **Experience:** "the" comes out as "teh" every few words, as if fingers were out of sync.
- **Mechanism:** stage holds the most recent non-modifier tap for up to 150 ms; with probability p it emits the next tap first. Swaps whole taps (press+release) and never across a modifier change.
- **Enable:** `pipe.enable("kbd.swap", Transpose(p=0.15, hold=0.15))`
- **Undo:** `pipe.disable("kbd.swap")` (emits the held tap).
- **Observe:** type `the quick brown fox` five times; count transposed pairs (about 1 in 7 letters at p=0.15).
- **Privileges:** pipeline.
- **Works on:** X11 yes / Wayland yes / container yes via RFB backend.
- **Effort:** M (the hold timeout and modifier guard need care).
- **Demo impact:** 4.
- **Evidence:** docs: https://docs.kernel.org/input/event-codes.html
- **Risks:** adds up to `hold` ms latency to every key; fast typists overlap key presses (rollover), so convert overlapping presses into sequential taps before swapping.

### IN-05 Dropped keys
- **Experience:** roughly 1 key in 12 simply does not register.
- **Mechanism:** stage drops a tap's press and remembers the code so the matching release is dropped too. Modifiers, Enter and Backspace are exempt by default.
- **Enable:** `pipe.enable("kbd.typo", Typo(p_drop=0.08))`
- **Undo:** `pipe.disable("kbd.typo")`
- **Observe:** type the alphabet; letters are missing. Log line per drop in the daemon for the audience feed.
- **Privileges:** pipeline.
- **Works on:** X11 yes / Wayland yes / container yes via RFB backend.
- **Effort:** S.
- **Demo impact:** 3.
- **Evidence:** logic `ran` (self-test of `Typo` pairing); docs: https://docs.kernel.org/input/event-codes.html
- **Risks:** dropping a release (not the pair) gives a stuck, auto-repeating key; always pair.

### IN-06 Stuttering keys (duplicates)
- **Experience:** some letters come out doubled or tripled: "helllo".
- **Mechanism:** stage injects extra tap(s) of the same code before the real press. An explicit release must sit between presses because the kernel discards a press for a key that is already down.
- **Enable:** `pipe.enable("kbd.typo", Typo(p_dup=0.10))`
- **Undo:** `pipe.disable("kbd.typo")`
- **Observe:** type `hello world`; doubled letters appear.
- **Privileges:** pipeline.
- **Works on:** X11 yes / Wayland yes / container yes via RFB backend.
- **Effort:** S.
- **Demo impact:** 3.
- **Evidence:** logic `ran`; docs: https://docs.kernel.org/input/event-codes.html
- **Risks:** duplicated Backspace/Enter/Ctrl+Z have larger consequences; exempt non-printing keys.

### IN-07 Fat fingers (neighbour key)
- **Experience:** a neighbouring key fires instead of the intended one: "hello" becomes "hrllo".
- **Mechanism:** stage replaces the code with a random QWERTY neighbour (table keyed by evdev code in the VM, by keysym in the RFB backend); the substitution is remembered until release.
- **Enable:** `pipe.enable("kbd.typo", Typo(p_near=0.08, neighbours=QWERTY_NEIGHBOURS))`
- **Undo:** `pipe.disable("kbd.typo")`
- **Observe:** typed text contains plausible-looking typos; turn p up to 0.3 for an obvious demo.
- **Privileges:** pipeline.
- **Works on:** X11 yes / Wayland yes / container yes via RFB backend (needs the keysym table).
- **Effort:** S.
- **Demo impact:** 4.
- **Evidence:** logic `ran`; docs: https://docs.kernel.org/input/event-codes.html
- **Risks:** none beyond typing errors; keep modifiers exempt.

### IN-08 Layout drift (QWERTY to Dvorak/AZERTY, progressive)
- **Experience:** the layout silently changes; progressive variant remaps one more letter every 5 s until the keyboard is fully Dvorak.
- **Mechanism:** preferred: pipeline keycode-to-keycode map (`Remap`), which works on every backend and undoes exactly. X-only alternative: `setxkbmap`.
- **Enable:** `pipe.enable("kbd.layout", Remap(DVORAK, progressive_every=5.0))`. X-only: `OLD=$(setxkbmap -query | awk '/layout/{print $2}'); OLDV=$(setxkbmap -query | awk '/variant/{print $2}'); setxkbmap us -variant dvorak` (or `setxkbmap fr` for AZERTY).
- **Undo:** `pipe.disable("kbd.layout")`. X-only: `setxkbmap "$OLD" -variant "$OLDV"`.
- **Observe:** type `qwerty`: Dvorak gives `',.pyf`. `setxkbmap -query` shows the active layout for the X variant.
- **Privileges:** pipeline, or X client.
- **Works on:** X11 yes / Wayland: pipeline yes, `setxkbmap` no / container: pipeline (keysym map) yes; `setxkbmap` **no** under keysym-based VNC, because Xvnc reverse-maps each incoming keysym to whatever keycode produces it in the current layout unless started with `-RawKeyboard`.
- **Effort:** S.
- **Demo impact:** 5.
- **Evidence:** docs: https://github.com/TigerVNC/tigervnc/blob/master/unix/xserver/hw/vnc/vncInput.c ; docs: https://tigervnc.org/doc/Xvnc.html ; docs (unfetched): https://manpages.debian.org/trixie/x11-xkb-utils/setxkbmap.1.en.html
- **Risks:** shortcuts move too (Ctrl+C is on another key); xfsettingsd may re-apply its own layout on keyboard hotplug, which is another reason to prefer the pipeline map.

### IN-09 Mirrored keyboard / inverted arrows
- **Experience:** the keyboard is mirrored left to right (Q and P swap, A and ;), or arrow keys and WASD are reversed.
- **Mechanism:** same `Remap` stage with a mirror table or `{UP:DOWN, DOWN:UP, LEFT:RIGHT, RIGHT:LEFT}`.
- **Enable:** `pipe.enable("kbd.mirror", Remap(MIRROR))` or `pipe.enable("kbd.arrows", Remap(ARROWS_INVERTED))`
- **Undo:** `pipe.disable("kbd.mirror")` / `pipe.disable("kbd.arrows")`
- **Observe:** press Left in a text field: the caret moves right. Type `qwert`: get `poiuy`.
- **Privileges:** pipeline.
- **Works on:** X11 yes / Wayland yes / container yes via RFB backend.
- **Effort:** S.
- **Demo impact:** 3 (5 if the task is a game or a terminal with history).
- **Evidence:** docs: https://docs.kernel.org/input/event-codes.html
- **Risks:** none.

### IN-10 Sticky modifiers
- **Experience:** Shift (or Ctrl) stays down for 1.5 s after you let go, so the next letters are capitals or shortcuts fire.
- **Mechanism:** stage delays the release of modifier keys by N s; a re-press cancels the pending release.
- **Enable:** `pipe.enable("kbd.sticky", StickyMods(codes={KEY_LEFTSHIFT, KEY_RIGHTSHIFT}, linger=1.5))`
- **Undo:** `pipe.disable("kbd.sticky")` (emits pending releases immediately).
- **Observe:** type `Hi there`: get `HI There`-style overshoot. `xinput query-state <kbd id>` shows Shift still down after physical release.
- **Privileges:** pipeline.
- **Works on:** X11 yes / Wayland yes / container yes via RFB backend.
- **Effort:** M.
- **Demo impact:** 3.
- **Evidence:** docs: https://docs.kernel.org/input/event-codes.html ; docs (unfetched): https://manpages.debian.org/trixie/xinput/xinput.1.en.html
- **Risks:** sticky Ctrl turns typing into shortcuts (Ctrl+W closes tabs, Ctrl+Q quits apps): default to Shift only; treat Ctrl/Alt as a "spicy" option with a short linger.

### IN-11 SpongeBob case / caps inversion
- **Experience:** letters alternate case "lIkE tHiS", or Shift is inverted (lowercase needs Shift).
- **Mechanism:** stage wraps a letter tap in a synthetic Shift press/release when it wants upper case, or temporarily releases a physically held Shift when it wants lower case, then restores the Shift state. Only letter keys are affected.
- **Enable:** `pipe.enable("kbd.sponge", ShiftFlip(mode="alternate"))` or `mode="invert"` / `mode="random"`
- **Undo:** `pipe.disable("kbd.sponge")` (releases the synthetic Shift if held, restores physical state).
- **Observe:** type `hello world`: `hElLo wOrLd`.
- **Privileges:** pipeline.
- **Works on:** X11 yes / Wayland yes / container yes via RFB backend (simpler there: swap keysym `a` 0x61 for `A` 0x41 and let the server sort out Shift).
- **Effort:** M.
- **Demo impact:** 5.
- **Evidence:** docs: https://github.com/TigerVNC/tigervnc/blob/master/unix/xserver/hw/vnc/vncInput.c (keysym path lets the server pick modifiers) ; docs: https://docs.kernel.org/input/event-codes.html
- **Risks:** do not implement by toggling Caps Lock: lock state has no reliable readback through uinput and can be left inverted. Skip the flip while Ctrl/Alt/Meta is held so shortcuts keep working.

### IN-12 Backspace betrayal
- **Experience:** Backspace types a character, deletes forward, or retypes the letter you were trying to delete.
- **Mechanism:** `Remap` on `KEY_BACKSPACE` (to `KEY_DELETE`, `KEY_SPACE`), or a stage that answers Backspace with the last typed key.
- **Enable:** `pipe.enable("kbd.bksp", Remap({KEY_BACKSPACE: KEY_DELETE}))` or `pipe.enable("kbd.bksp", BackspaceEcho())`. X-only: `xmodmap -e "keycode 22 = Delete"`.
- **Undo:** `pipe.disable("kbd.bksp")`. X-only: `xmodmap -e "keycode 22 = BackSpace"`.
- **Observe:** type `abc` then Backspace: text becomes `abcc` (echo) or the character after the caret disappears.
- **Privileges:** pipeline, or X client.
- **Works on:** X11 yes / Wayland: pipeline yes, xmodmap no / container: pipeline yes (keysym 0xff08), xmodmap no (same keysym reverse-mapping as IN-08).
- **Effort:** S.
- **Demo impact:** 5 (everyone reaches for Backspace as soon as other effects fire: best combo effect).
- **Evidence:** docs: https://docs.kernel.org/input/event-codes.html ; docs (unfetched): https://manpages.debian.org/trixie/x11-xserver-utils/xmodmap.1.en.html
- **Risks:** xmodmap edits are wiped by any later `setxkbmap` or keyboard hotplug, so the X variant can undo itself early; prefer the pipeline.

### IN-13 Key repeat chaos
- **Experience:** keys repeat almost instantly ("heeeeello") or never repeat (holding Backspace deletes one character).
- **Mechanism:** X server software auto-repeat settings. The kernel's own repeat events (value 2) are ignored by libinput/X, so the X setting is what counts. Pipeline alternative for Wayland/container: synthesise release/press pairs while a key is held.
- **Enable:** save: `xset q | grep 'auto repeat delay'` (prints `auto repeat delay:  500    repeat rate:  20` or similar). Then `xset r rate 120 60` (hair trigger) or `xset r off`.
- **Undo:** `xset r rate <saved delay> <saved rate>` and `xset r on`.
- **Observe:** hold `a` for one second in a terminal: about 50 characters instead of about 10; `xset q` shows the new values.
- **Privileges:** X client.
- **Works on:** X11 yes / Wayland no (repeat is client-side there; use the pipeline variant) / container partial (browsers send their own repeated key-downs through noVNC; untested which side wins).
- **Effort:** S.
- **Demo impact:** 3.
- **Evidence:** docs (search summary): https://lists.fedoraproject.org/archives/list/kernel@lists.fedoraproject.org/message/DM6UNVGMTBLPCV3TEQ3WF7FT32VQR5F3/ (libinput ignores value-2 events; X does software repeat) ; docs (unfetched): https://manpages.debian.org/trixie/x11-xserver-utils/xset.1.en.html
- **Risks:** runtime-only, not persisted, but xfsettingsd re-applies its own rate when a keyboard is added. Combined with any latency effect, a 120 ms repeat delay makes normal typing double letters: funny, but tune it.

### IN-14 Procrastinating Enter
- **Experience:** Enter arrives 3 s late; whatever is typed in the meantime gets appended to the line before it is submitted.
- **Mechanism:** `Delay` applied only to `KEY_ENTER`/`KEY_KPENTER` taps; other keys pass through.
- **Enable:** `pipe.enable("kbd.enter", Delay(3.0, kinds=(Key,), only={KEY_ENTER, KEY_KPENTER}))`
- **Undo:** `pipe.disable("kbd.enter")` (pending Enter fires immediately).
- **Observe:** in a chat box or terminal type `ls`, Enter, `abc`: the line `lsabc` is submitted 3 s later.
- **Privileges:** pipeline.
- **Works on:** X11 yes / Wayland yes / container yes via RFB backend.
- **Effort:** S.
- **Demo impact:** 4.
- **Evidence:** logic `ran` (same `Delay` stage); docs: https://docs.kernel.org/input/event-codes.html
- **Risks:** in a terminal this changes which command runs. Keep demo tasks away from destructive shell commands, or exempt terminals by window class.

### IN-15 Ghost echo (old keystrokes replay)
- **Experience:** a phrase typed 10 s ago types itself again in whatever window now has focus.
- **Mechanism:** stage records printable taps in a ring buffer and replays the last N at a set delay (or when triggered by an audience button).
- **Enable:** `pipe.enable("kbd.echo", Echo(delay=10.0, max_keys=12))`
- **Undo:** `pipe.disable("kbd.echo")` (clears the buffer; nothing is replayed after disable).
- **Observe:** type `hello`, switch to another field, wait: `hello` appears there.
- **Privileges:** pipeline.
- **Works on:** X11 yes / Wayland yes / container yes via RFB backend.
- **Effort:** M.
- **Demo impact:** 4.
- **Evidence:** docs: https://python-evdev.readthedocs.io/en/latest/tutorial.html
- **Risks:** the buffer is a keystroke log. Keep it in memory only, never write it to disk or send it to the control server, cap it at a dozen keys, clear it on disable, and never let a volunteer type a real password in the VM. Record only letters/digits/space.

### IN-16 Focus lag (typing lands in the previous window)
- **Experience:** after clicking or Alt-Tabbing to another window, the keyboard keeps typing into the old one for 2 s.
- **Mechanism:** X11 only. A watcher follows `_NET_ACTIVE_WINDOW`; when it changes from A to B, it immediately re-focuses A with `xdotool windowfocus A` and gives focus to B after the delay. This is honest input-focus manipulation, not event forwarding (forwarding with XSendEvent is ignored by many apps).
- **Enable:** `xprop -root -spy _NET_ACTIVE_WINDOW | while read -r _ _ _ _ new; do [ -n "$prev" ] && [ "$new" != "$prev" ] && { xdotool windowfocus "$prev"; (sleep 2; xdotool windowfocus "$new") & }; prev=$new; done &` then save its PID (`echo $! > /run/oos/focuslag.pid`).
- **Undo:** `kill "$(cat /run/oos/focuslag.pid)"; xdotool windowactivate "$(xdotool getactivewindow)"`
- **Observe:** open two mousepad windows, click the second, type at once: first characters appear in the first window. `xdotool getwindowfocus getwindowname` shows the lagging focus.
- **Privileges:** X client.
- **Works on:** X11 yes / Wayland no (no global focus control) / container yes if the WM supports EWMH (xfwm4, openbox do).
- **Effort:** M.
- **Demo impact:** 4.
- **Evidence:** docs (unfetched): https://manpages.debian.org/trixie/xdotool/xdotool.1.en.html
- **Risks:** the one-liner is a sketch; xfwm4 focus-stealing prevention may fight it and the decoration will show B as active while keys go to A (which is the joke, but test it). Text typed into the wrong window stays there. Rate honestly: most likely of all effects to need rework.

### IN-17 Mouse lag (everything delayed)
- **Experience:** cursor, clicks and scrolling all trail the hand by 300 to 700 ms, like a laggy remote desktop.
- **Mechanism:** `Delay` on `Ptr`, `Btn` and `Scroll` together (one queue, so clicks stay consistent with the delayed position). For an absolute tablet this is just replaying the same absolute coordinates later.
- **Enable:** `pipe.enable("ptr.lag", Delay(0.4, kinds=(Ptr, Btn, Scroll)))`
- **Undo:** `pipe.disable("ptr.lag")` (the backlog is delivered at once, in order, so the cursor ends where the hand is).
- **Observe:** move the mouse in a circle and stop: the cursor finishes the circle after you stop.
- **Privileges:** pipeline.
- **Works on:** X11 yes / Wayland yes / container yes via RFB backend, **but** only visible if the cursor is drawn by the guest (see Pitfalls 1).
- **Effort:** S.
- **Demo impact:** 5.
- **Evidence:** logic `ran`; docs: https://www.qemu.org/docs/master/system/devices/usb.html (usb-tablet is absolute)
- **Risks:** above about 800 ms the volunteer cannot hit anything; pair with an auto-expiry.

### IN-18 Stale click (lands where the cursor was N ms ago)
- **Experience:** you see the cursor on the button, click, and the click hits where the cursor was a moment earlier.
- **Mechanism:** two equivalent recipes. (a) Delay motion only and pass buttons immediately: the pointer the click lands on is the lagged one. (b) Keep motion live and, on button press, emit the position from a 300 ms history buffer, the press, then the true position again after release.
- **Enable:** (a) `pipe.enable("ptr.stale", Delay(0.3, kinds=(Ptr,)))`; (b) `pipe.enable("ptr.stale", StaleClick(age=0.3))`
- **Undo:** `pipe.disable("ptr.stale")`
- **Observe:** sweep quickly across a row of desktop icons and click while moving: the icon selected is one or two behind the cursor. `xev` shows ButtonPress coordinates differing from the last MotionNotify.
- **Privileges:** pipeline.
- **Works on:** X11 yes / Wayland yes / container yes via RFB backend.
- **Effort:** S.
- **Demo impact:** 5.
- **Evidence:** logic `ran` (recipe a is the tested `Delay` with `kinds=(Ptr,)`).
- **Risks:** recipe (b) makes the cursor visibly jump back during the click; recipe (a) is cleaner but also shows cursor lag. With a host-drawn cursor (Pitfalls 1) recipe (a) is invisible until the click misses, which is arguably the best version.

### IN-19 Delayed clicks (motion live, buttons late)
- **Experience:** the click registers 500 ms after pressing, wherever the cursor has moved to by then; drags start late and overshoot.
- **Mechanism:** `Delay` on `Btn` only.
- **Enable:** `pipe.enable("ptr.lateclick", Delay(0.5, kinds=(Btn,)))`
- **Undo:** `pipe.disable("ptr.lateclick")` (pending press/release pairs are delivered in order).
- **Observe:** click a menu and move away immediately: the menu under the new position opens instead.
- **Privileges:** pipeline.
- **Works on:** X11 yes / Wayland yes / container yes via RFB backend.
- **Effort:** S.
- **Demo impact:** 4.
- **Evidence:** logic `ran` (same stage).
- **Risks:** a late click can land on something unintended (close buttons); acceptable inside our own VM.

### IN-20 Inverted axes
- **Experience:** moving right moves the cursor left, and/or up is down.
- **Mechanism:** pipeline: `x' = 1 - x` in normalised absolute space (exact for an absolute tablet; for a relative mouse negate the deltas). X-only alternative: the `Coordinate Transformation Matrix` device property.
- **Enable:** `pipe.enable("ptr.invert", PtrMap(lambda x, y, t: (1 - x, y)))`. X-only: `xinput set-prop "$PTR" "Coordinate Transformation Matrix" -1 0 1 0 1 0 0 0 1` (X axis); `1 0 0 0 -1 1 0 0 1` (Y axis); `-1 0 1 0 -1 1 0 0 1` (both).
- **Undo:** `pipe.disable("ptr.invert")`. X-only: `xinput set-prop "$PTR" "Coordinate Transformation Matrix" 1 0 0 0 1 0 0 0 1` (or the value saved from `xinput list-props "$PTR"`).
- **Observe:** push the mouse to the left edge: the cursor sits at the right edge. `xinput list-props "$PTR" | grep Matrix` shows the matrix.
- **Privileges:** pipeline, or X client.
- **Works on:** X11 yes / Wayland: pipeline yes, xinput no / container: pipeline yes; xinput matrix on `TigerVNC pointer` untested (Xvnc queues motion as `POINTER_ABSOLUTE`, so the server-side matrix should apply, but verify).
- **Effort:** S.
- **Demo impact:** 5.
- **Evidence:** docs (search summary): https://lists.freedesktop.org/pipermail/xorg/2015-January/057072.html (for relative devices only the rotation/scale part applies, translation column is dropped) ; docs: https://github.com/TigerVNC/tigervnc/blob/master/unix/xserver/hw/vnc/vncInput.c ; docs (unfetched): https://wiki.archlinux.org/title/Calibrating_Touchscreen
- **Risks:** known X bug: pointer jumps after a warp when a non-identity matrix is set on a relative device (https://gitlab.freedesktop.org/xorg/xserver/issues/600). With a host-drawn cursor the two cursors visibly disagree (Pitfalls 1).

### IN-21 Rotated / slowly rotating axes
- **Experience:** the mouse is rotated 90 degrees (up moves right), or the rotation angle creeps a few degrees per second so the hand has to keep re-learning.
- **Mechanism:** pipeline: rotate the normalised point about the screen centre by angle `a(t)`. X-only static version: rotation matrix.
- **Enable:** `pipe.enable("ptr.rot", PtrMap(rotate_about_centre(deg_per_s=6)))`. X-only 90 degrees clockwise: `xinput set-prop "$PTR" "Coordinate Transformation Matrix" 0 -1 1 1 0 0 0 0 1`; counter-clockwise: `0 1 0 -1 0 1 0 0 1`.
- **Undo:** `pipe.disable("ptr.rot")`. X-only: identity matrix `1 0 0 0 1 0 0 0 1`.
- **Observe:** draw a horizontal line with the hand: the cursor draws a slanted or vertical one.
- **Privileges:** pipeline, or X client.
- **Works on:** X11 yes / Wayland: pipeline yes / container: pipeline yes.
- **Effort:** S.
- **Demo impact:** 4.
- **Evidence:** docs (search summary): https://lists.freedesktop.org/pipermail/xorg/2015-January/057072.html ; docs (unfetched): https://wiki.archlinux.org/title/Calibrating_Touchscreen
- **Risks:** on a non-square screen a rotation about the centre pushes corners off-screen (clamped), so some areas become unreachable at 90 degrees: correct for aspect ratio and auto-expire.

### IN-22 Slow drift ("wind")
- **Experience:** the cursor slides steadily in one direction; the volunteer keeps correcting.
- **Mechanism:** pipeline adds an offset `o(t) = v * t` to the absolute position, capped at about 15 % of the screen and slowly oscillating; a 100 Hz tick re-emits the position so it drifts even when the hand is still.
- **Enable:** `pipe.enable("ptr.drift", Drift(vx=0.02, vy=0.008, cap=0.15))` (units: screen fractions per second)
- **Undo:** `pipe.disable("ptr.drift")` (re-emits the true position, offset zero).
- **Observe:** let go of the mouse: the cursor keeps sliding. `xdotool getmouselocation` in a loop shows x increasing with no hand motion.
- **Privileges:** pipeline.
- **Works on:** X11 yes / Wayland yes / container yes via RFB backend.
- **Effort:** S.
- **Demo impact:** 4.
- **Evidence:** docs: https://www.qemu.org/docs/master/system/devices/usb.html (absolute device: offsets must be added to coordinates, a relative nudge would be overwritten by the next absolute event)
- **Risks:** with an absolute host pointer the user cannot compensate past the window edge, so an uncapped offset makes part of the screen unreachable: keep the cap.

### IN-23 Jitter / tremor
- **Experience:** the cursor shakes by a few pixels, making small targets hard to hit.
- **Mechanism:** pipeline adds band-limited noise (random walk pulled back to zero) to the absolute position on every tick.
- **Enable:** `pipe.enable("ptr.jitter", Jitter(amplitude=0.006, hz=12))`
- **Undo:** `pipe.disable("ptr.jitter")`
- **Observe:** hold the mouse still: the cursor trembles. `xinput test "$PTR"` prints a stream of motion with no hand movement.
- **Privileges:** pipeline.
- **Works on:** X11 yes / Wayland yes / container yes via RFB backend (extra PointerEvents cost little).
- **Effort:** S.
- **Demo impact:** 3.
- **Evidence:** docs: https://python-evdev.readthedocs.io/en/latest/tutorial.html
- **Risks:** jitter during a press can turn clicks into tiny drags (text selections, moved icons); freeze the noise while a button is down.

### IN-24 Random gain (sensitivity changes)
- **Experience:** the mouse is suddenly twice as fast, then half as fast, changing every few seconds.
- **Mechanism:** pipeline keeps its own virtual cursor: `out += gain(t) * (in - in_prev)`, clamped to the screen, with a slow leak back toward the true position. Relative mice: multiply deltas. X-only for relative devices: `libinput Accel Speed`.
- **Enable:** `pipe.enable("ptr.gain", Gain(choices=(0.4, 1.0, 2.5), every=4.0, leak=0.3))`. X-only (relative device only): `xinput set-prop "$PTR" "libinput Accel Speed" -1` (or `1`).
- **Undo:** `pipe.disable("ptr.gain")` (snaps back to the true position). X-only: `xinput set-prop "$PTR" "libinput Accel Speed" 0` (or the saved value).
- **Observe:** the same hand movement covers visibly different distances a few seconds apart.
- **Privileges:** pipeline, or X client.
- **Works on:** X11 yes / Wayland: pipeline yes / container: pipeline yes; `libinput Accel Speed` does not exist on Xvnc/Xvfb devices and is expected to be absent on the absolute QEMU tablet (untested).
- **Effort:** M.
- **Demo impact:** 3.
- **Evidence:** docs: https://manpages.debian.org/trixie/xserver-xorg-input-libinput/libinput.4.en.html (Accel Speed is one float in -1..1, flat/adaptive profile only)
- **Risks:** with an absolute source, gain below 1 makes screen edges unreachable until the leak catches up; needs tuning on the real VM.

### IN-25 Drunk cursor (spring momentum)
- **Experience:** the cursor chases the hand on a rubber band: it overshoots, swings back and settles.
- **Mechanism:** pipeline simulates an under-damped spring between the real position (target) and the emitted position, integrated on a 100 to 200 Hz tick. Works identically for absolute and relative sources because the pipeline works in absolute space.
- **Enable:** `pipe.enable("ptr.drunk", Drunk(k=60.0, c=4.0))`
- **Undo:** `pipe.disable("ptr.drunk")` (snaps to the true position).
- **Observe:** flick the mouse and stop: the cursor overshoots and wobbles for about a second.
- **Privileges:** pipeline.
- **Works on:** X11 yes / Wayland yes / container yes via RFB backend.
- **Effort:** M.
- **Demo impact:** 5.
- **Evidence:** logic `ran` (spring converges to target in the self-test).
- **Risks:** a tick starved for more than 50 ms makes the integrator jump; clamp `dt`. Requires a guest-drawn cursor to be seen (Pitfalls 1).

### IN-26 Teleporting cursor
- **Experience:** every few seconds the cursor blinks to a random place, then (absolute pointer) snaps back as soon as the hand moves.
- **Mechanism:** pipeline injects one `Ptr` at a random position; variant "portal" adds a persistent offset so the cursor stays displaced. X-only: `xdotool mousemove X Y`.
- **Enable:** `pipe.enable("ptr.teleport", Teleport(every=(3, 8), mode="blip"))`. X-only: `xdotool mousemove $((RANDOM % 1280)) $((RANDOM % 800))`.
- **Undo:** `pipe.disable("ptr.teleport")` (re-emits the true position). X-only: nothing to undo; the next real motion restores an absolute pointer.
- **Observe:** hands off the mouse: the cursor jumps on its own.
- **Privileges:** pipeline, or X client.
- **Works on:** X11 yes / Wayland: pipeline yes, xdotool no / container: both yes.
- **Effort:** S.
- **Demo impact:** 4.
- **Evidence:** docs (unfetched): https://manpages.debian.org/trixie/xdotool/xdotool.1.en.html
- **Risks:** never teleport while a button is held (it becomes a drag across the screen).

### IN-27 Stop-motion cursor (2 FPS) / grid snap
- **Experience:** the cursor updates only twice a second, or moves in 64-pixel steps like a chess piece.
- **Mechanism:** pipeline sample-and-hold: remember the latest position and emit it only every `period`; or quantise `x, y` to a grid.
- **Enable:** `pipe.enable("ptr.fps", SampleHold(period=0.5))` or `pipe.enable("ptr.grid", PtrMap(lambda x, y, t: (round(x * 20) / 20, round(y * 12) / 12)))`
- **Undo:** `pipe.disable("ptr.fps")` / `pipe.disable("ptr.grid")`
- **Observe:** move smoothly: the cursor hops. Count hops per second against `period`.
- **Privileges:** pipeline.
- **Works on:** X11 yes / Wayland yes / container yes via RFB backend.
- **Effort:** S.
- **Demo impact:** 4.
- **Evidence:** docs: https://docs.kernel.org/input/event-codes.html
- **Risks:** buttons must be emitted after the pending position so clicks land where the cursor is shown.

### IN-28 Swapped buttons
- **Experience:** left click opens context menus, right click selects.
- **Mechanism:** pipeline `Btn` map 1 to 3 and 3 to 1, or the X button map.
- **Enable:** `pipe.enable("ptr.swap", BtnMap({1: 3, 3: 1}))`. X-only: `xinput get-button-map "$PTR"` (save), then `xinput set-button-map "$PTR" 3 2 1`.
- **Undo:** `pipe.disable("ptr.swap")`. X-only: `xinput set-button-map "$PTR" 1 2 3` (or the saved map).
- **Observe:** left-click the desktop: the context menu opens. `xinput get-button-map "$PTR"` prints `3 2 1 ...`.
- **Privileges:** pipeline, or X client.
- **Works on:** X11 yes / Wayland: pipeline yes / container: both yes.
- **Effort:** S.
- **Demo impact:** 3.
- **Evidence:** docs (unfetched): https://manpages.debian.org/trixie/xinput/xinput.1.en.html ; docs: https://manpages.debian.org/trixie/xserver-xorg-input-libinput/libinput.4.en.html (`libinput Left Handed Enabled` is the driver-level equivalent)
- **Risks:** if toggled while a button is held, the release maps to the other button: the sink's state tracking releases both.

### IN-29 Double-click chaos
- **Experience:** every single click becomes a double-click (files open when you only wanted to select), or real double-clicks never register.
- **Mechanism:** pipeline: after each left tap inject a second press/release 80 ms later; or stretch the gap between two quick clicks beyond the toolkit's double-click time. XFCE alternative: change `Net/DoubleClickTime`.
- **Enable:** `pipe.enable("ptr.dbl", DoubleClick(mode="always", gap=0.08))` or `mode="never"`. XFCE: `OLD=$(xfconf-query -c xsettings -p /Net/DoubleClickTime); xfconf-query -c xsettings -p /Net/DoubleClickTime -s 60`
- **Undo:** `pipe.disable("ptr.dbl")`. XFCE: `xfconf-query -c xsettings -p /Net/DoubleClickTime -s "$OLD"`
- **Observe:** single-click a file in Thunar: it opens. With `mode="never"`, double-clicking only selects.
- **Privileges:** pipeline, or the desktop user's session bus for xfconf.
- **Works on:** X11 yes / Wayland: pipeline yes / container: pipeline yes; xfconf only if XFCE runs there.
- **Effort:** S.
- **Demo impact:** 3.
- **Evidence:** docs (unfetched): https://docs.xfce.org/xfce/xfconf/xfconf-query
- **Risks:** the xfconf variant is written to the user's config on disk and **survives a daemon crash**; it breaks the "nothing persistent" rule unless the undo runs, so use the pipeline variant. `mode="always"` opens whatever is clicked: fine in our VM.

### IN-30 Reversed scrolling
- **Experience:** the wheel scrolls the wrong way.
- **Mechanism:** pipeline negates `Scroll.dy` (and the hi-res wheel value). X-only: libinput natural scrolling, or a button map that swaps 4 and 5.
- **Enable:** `pipe.enable("ptr.revscroll", ScrollMap(lambda dx, dy: (dx, -dy)))`. X-only (libinput devices): `xinput set-prop "$PTR" "libinput Natural Scrolling Enabled" 1`. X-only (Xvnc): `xinput set-button-map "$PTR" 1 2 3 5 4 7 6`.
- **Undo:** `pipe.disable("ptr.revscroll")`. X-only: `xinput set-prop "$PTR" "libinput Natural Scrolling Enabled" 0` / `xinput set-button-map "$PTR" 1 2 3 4 5 6 7`.
- **Observe:** wheel down in a browser: the page moves up.
- **Privileges:** pipeline, or X client.
- **Works on:** X11 yes / Wayland: pipeline yes / container: pipeline yes (RFB wheel is buttons 4/5), button map yes, libinput property no.
- **Effort:** S.
- **Demo impact:** 3.
- **Evidence:** docs: https://manpages.debian.org/trixie/xserver-xorg-input-libinput/libinput.4.en.html ; docs: https://www.rfc-editor.org/rfc/rfc6143.txt (wheel up/down = press and release of buttons 4/5)
- **Risks:** the 4/5 button-map trick does not affect GTK3/Qt apps that read XI2 smooth-scroll valuators on a libinput device. Mac users are used to natural scrolling, so the host may already invert once: check direction on the real setup.

### IN-31 Runaway scrolling
- **Experience:** one wheel notch keeps scrolling for two seconds like a flywheel, or scrolls 10 lines.
- **Mechanism:** pipeline multiplies detents, or keeps a decaying velocity and emits extra `Scroll` events on the tick.
- **Enable:** `pipe.enable("ptr.runaway", ScrollMomentum(boost=3, friction=1.5))`
- **Undo:** `pipe.disable("ptr.runaway")` (stops emitting immediately; no queue to flush).
- **Observe:** one notch in a long page scrolls many screens and coasts.
- **Privileges:** pipeline.
- **Works on:** X11 yes / Wayland yes / container yes via RFB backend.
- **Effort:** S.
- **Demo impact:** 4.
- **Evidence:** docs: https://docs.kernel.org/input/event-codes.html (REL_WHEEL in detents; REL_WHEEL_HI_RES 120 per detent)
- **Risks:** Ctrl+wheel zooms; runaway zoom is funny but stop the flywheel when a modifier is held if it gets annoying.

### IN-32 Butterfingers drag
- **Experience:** while dragging a window or selecting text, the button "slips" and the drag ends early.
- **Mechanism:** pipeline injects a button release at a random moment during a held drag (and swallows the real release later).
- **Enable:** `pipe.enable("ptr.butter", Butterfingers(p_per_s=0.5, min_hold=0.4))`
- **Undo:** `pipe.disable("ptr.butter")`
- **Observe:** drag a window across the screen: it gets dropped halfway.
- **Privileges:** pipeline.
- **Works on:** X11 yes / Wayland yes / container yes via RFB backend.
- **Effort:** M.
- **Demo impact:** 3.
- **Evidence:** docs: https://docs.kernel.org/input/event-codes.html
- **Risks:** dropping a file drag in a file manager moves the file wherever the cursor is. The opposite "sticky drag" variant (release delayed by 1 s) drags things the user did not intend to move: its toggle is clean but the side effects are not undoable, so **do not ship sticky drag**; flagged `no clean undo`.

### IN-33 Crossed wires (typing kicks the cursor, wheel types)
- **Experience:** each keystroke knocks the cursor a few pixels (typewriter carriage), and the scroll wheel types arrow keys or letters.
- **Mechanism:** only possible because keyboard and pointer share one pipeline: a stage converts `Key` presses into small `Ptr` offsets, and `Scroll` into `Key` taps.
- **Enable:** `pipe.enable("x.cross", CrossWires(kick=0.01, wheel_keys=(KEY_UP, KEY_DOWN)))`
- **Undo:** `pipe.disable("x.cross")` (resets the offset, re-emits the true position).
- **Observe:** type a sentence with hands off the mouse: the cursor walks across the screen and jumps back at Enter.
- **Privileges:** pipeline.
- **Works on:** X11 yes / Wayland yes / container yes via RFB backend.
- **Effort:** M.
- **Demo impact:** 4.
- **Evidence:** docs: https://python-evdev.readthedocs.io/en/latest/tutorial.html (one process can read several devices and write several uinput devices)
- **Risks:** cap the accumulated offset as in IN-22.

### IN-34 Input hiccup (freeze, then catch-up)
- **Experience:** keyboard and mouse both freeze for 1.5 s every 8 s, then everything that was done during the freeze plays back in a rush.
- **Mechanism:** pipeline gate stage: during a stall window all events are queued; at the end they are replayed in order (pointer motion collapsed to a few points). X-only crude version without catch-up: `xinput disable`.
- **Enable:** `pipe.enable("x.hiccup", Hiccup(stall=1.5, every=8.0))`. X-only: `xinput disable "$PTR"; sleep 1.5; xinput enable "$PTR"`.
- **Undo:** `pipe.disable("x.hiccup")` (flush). X-only: `xinput enable "$PTR"`.
- **Observe:** move and type continuously: regular freezes followed by a burst.
- **Privileges:** pipeline, or X client.
- **Works on:** X11 yes / Wayland: pipeline yes / container: both yes.
- **Effort:** S.
- **Demo impact:** 4.
- **Evidence:** docs (unfetched): https://manpages.debian.org/trixie/xinput/xinput.1.en.html
- **Risks:** `xinput disable` without a guaranteed re-enable is a lock-out if the script dies between the two commands: the pipeline version cannot do that because the panic chord is read before the gate.

## Recommended implementation approach

### Which layer to build on

| Layer | Use it for | Why / why not |
|---|---|---|
| **Kernel: evdev grab + uinput reinjection** (python-evdev) | Primary backend in the VM, all 30+ pipeline effects | Sees raw physical events before anything else (so the panic chord is trustworthy), can delay/drop/reorder/transform anything, identical on X11 and Wayland, exact undo (unplug the stage). Needs root and real evdev devices, so it does not exist in the container. |
| **RFB proxy** (asyncio, about 150 lines) | Primary backend in the VNC container MVP | The only place in a container desktop where input can be delayed or reordered. Same stages as the VM. Needs a plaintext RFB hop and exact client-message framing. |
| **X properties and settings** (`xinput set-prop`, `set-button-map`, `xset r rate`, `setxkbmap`, xfconf) | A handful of S-effort extras (IN-13, static IN-20/21/28/30) and the focus effect (IN-16) | One-liners with documented undo, but static (no timing effects), X11 only, device-name dependent, several are silently re-applied or reset by xfsettingsd, and layout tricks do nothing under keysym-based VNC. |
| **XTest / xdotool injection** | Teleport blips, focus changes | Can add events but cannot intercept real ones. On an absolute pointer any injected move is overwritten by the next real motion. |
| **XGrabKeyboard/XGrabPointer + reinject** | Avoid | Reinjected XTest events are delivered back to the grabbing client; the workarounds (ungrab-inject-regrab, or XSendEvent whose events are flagged synthetic and ignored by some apps) are racy. If an X-only interception backend is ever needed, the cleaner design is `xinput float <device>` + read XI2 raw events + reinject with XTest, undo `xinput reattach <device> <master>`; untested, and more work than the RFB proxy. docs (unfetched): https://manpages.debian.org/trixie/xinput/xinput.1.en.html |

Existing tools (arm64 availability checked with the Debian and Ubuntu madison services in this session):

| Tool | trixie arm64 | noble arm64 | Verdict |
|---|---|---|---|
| python3-evdev | 1.9.1-1 | 1.7.0 (universe) | **Build on this.** asyncio read loop, `grab()`, `UInput`. |
| python3-libevdev | 0.11-2 | 0.5-3 | Alternative binding; no reason to prefer it. |
| interception-tools (+ caps2esc) | 0.6.8-3 | 0.6.8-3build1 (universe) | Packaged on both. Copy the pattern `intercept -g $DEVNODE \| filter \| uinput -d $DEVNODE` and udevmon hotplug matching; the static YAML pipeline cannot toggle effects at runtime. |
| keyd | 2.5.0-4 | no package returned | Precedent for a built-in panic sequence (`backspace+escape+enter` terminates keyd). Remapper only. |
| evremap | 0.0~git20240617 | no package returned | Remapper only. |
| evsieve, kanata, kmonad | no package returned | no package returned | Would need cargo/stack builds on arm64 during a hackathon: skip. |
| evtest, evemu-tools, xinput, xdotool | yes | yes | Debugging and X extras. |
| tigervnc-standalone-server | 1.15.0 | 1.13.1 | Container X server. Version differs between the two baselines. |
| novnc / websockify | 1.6.0 / 0.12.0 | 1.3.0 / 0.10.0 | Container front end. |
| spice-vdagent | 0.22.1 | 0.22.1 | Present in typical UTM guests; creates its own uinput pointer (see Pitfalls 2). |

docs: https://qa.debian.org/madison.php ; docs: https://people.canonical.com/~ubuntu-archive/madison.cgi ; docs: https://github.com/rvaiya/keyd ; docs (unfetched): https://gitlab.com/interception/linux/tools

### Process model

- One process, one thread, one asyncio loop: a reader task per grabbed device (VM) or per RFB connection (container), a 5 ms ticker that drives every time-based stage, and a local control socket (Unix socket or localhost HTTP) on which the audience control server calls `enable(id, params)` / `disable(id)` / `all_off()`.
- Run it as a systemd service in the VM (`Type=notify`, `WatchdogSec=3`, `Restart=on-failure`, start-limit so a crash loop ends with the daemon stopped and the real devices live). In the container it is a normal unprivileged process next to websockify.
- X-command effects are run by the same daemon through a tiny helper as the desktop user (`runuser -u <user> -- env DISPLAY=:0 XAUTHORITY=/home/<user>/.Xauthority xinput ...`). Before changing any X setting, save the old value under `/run/oos/` (tmpfs); on disable, on shutdown (`ExecStopPost=`) and at next start, restore from there. `ExecStopPost=` also runs when the service exited unexpectedly. docs: https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html

### One shared event pipeline

- **Event model:** `Key(code, down, t)`, `Ptr(x, y, t)` with x, y normalised to 0..1 (always absolute), `Btn(button, down, t)`, `Scroll(dx, dy, t)`. Backends translate to and from evdev frames or RFB messages. Relative mice are integrated into the same virtual absolute position, so every pointer effect is written once, in absolute terms (invert is `1 - x`, drift is an offset, stale click is a history lookup).
- **Stage API:** `feed(ev, emit)`, `tick(now, emit)`, `flush(emit)`. `enable` appends a stage; `disable` calls `flush` (deliver or release whatever the stage holds) and unplugs it. That is the exact-undo contract for every pipeline effect.
- **Fixed order of stage classes** (give each effect a priority rather than using insertion order): raw input, then panic chord, then content stages (remap, typo, case flip, button map, geometry), then dynamics (spring, jitter, sample-hold), then timing (delay, burst, hiccup), then the sink.
- **Sink:** tracks which keys and buttons are down on the *output*. It drops releases without a press, and `release_all()` lifts everything on panic, disable-all, SIGTERM and client disconnect.
- **Auto-expiry:** give every effect a TTL (30 to 60 s) enforced by the daemon, so a control-server outage cannot leave an effect on.
- Two backends plug into the same pipeline: `oos_evdev` (VM) and `oos_rfb` (container). Per-backend tables are needed only for key identity (evdev codes vs X keysyms): neighbour map, Dvorak map, modifier set.

### Panic chord

- **Chord:** hold both Shift keys and tap Esc three times within 2 s (all present on a MacBook keyboard; nobody types it by accident). A softer audience-proof variant: Esc five times in 2 s.
- **Where:** in `Pipeline.feed`, on the raw event from the grabbed device, before any stage. Dropped, delayed, remapped or reordered output cannot hide it. Count only real down transitions (ignore kernel value-2 repeats and RFB repeated key-downs).
- **What it does:** disable every stage (flush), release everything held on the output, notify the control server ("volunteer tapped out"), and keep running in passthrough. It does not need the grab to be released to make the machine usable again.
- **Never block the loop:** stages must schedule (deadline queue + tick), never `sleep`. A stage that sleeps would also delay chord detection.
- **Crash while holding EVIOCGRAB: the grab is released. Yes.** A grab belongs to the open file; `evdev_release()` calls `evdev_ungrab()`, and the kernel closes all file descriptors of a dead process. docs: https://github.com/torvalds/linux/blob/master/drivers/input/evdev.c . The uinput devices disappear the same way (`uinput_release()` then `uinput_destroy_device()` then `input_unregister_device()`), and the kernel synthesises key-up events for keys still pressed on a device being unregistered ("so that handlers are not left with stuck keys"). docs: https://github.com/torvalds/linux/blob/master/drivers/input/misc/uinput.c ; docs: https://github.com/torvalds/linux/blob/master/drivers/input/input.c . X/libinput never closed the real device, so its events simply start flowing again.
- **Hang (process alive but stuck): the grab is NOT released.** Mitigations, all cheap: `WatchdogSec=3` with a `WATCHDOG=1` ping from the ticker (a stuck loop stops pinging, systemd sends SIGABRT, the grab drops); `Restart=on-failure` with `StartLimitBurst=3` so repeated crashes end in "daemon off, input normal"; an SSH session from the Mac as the out-of-band kill (`systemctl stop oos-input`); the control server's own ALL OFF button.
- **Grab hygiene:** wait until no key is physically down before grabbing (otherwise X saw the press and never sees the release); create the uinput devices about 1 s before grabbing so Xorg has added them; on SIGTERM flush, release, ungrab, close.
- **Test before the demo:** `kill -9` the daemon mid-typing (input must keep working), `kill -STOP` it (watchdog must free the input within 3 s), and run the chord with the worst effect stack enabled.

Suggested unit file (not executed):

```ini
[Unit]
Description=OUT OF SYNC input daemon
StartLimitIntervalSec=60
StartLimitBurst=3

[Service]
Type=notify
NotifyAccess=main
ExecStart=/usr/bin/python3 /opt/oos/oos_evdev.py
WatchdogSec=3
Restart=on-failure
RestartSec=1
ExecStopPost=/opt/oos/restore-x-settings.sh
```

### Latency budget and implementation notes

- **Python is enough.** The floor is set by the device and the display, not the interpreter: a USB HID pointer is polled every few ms and the screen refreshes every 16.7 ms at 60 Hz, while a read-transform-write in CPython is expected to cost well under 1 ms (estimate, not measured). The ticker's 5 ms granularity is below one frame. Budget for passthrough: under 5 ms added. C or Rust would only matter for a relative gaming mouse at 1000 Hz, which this is not.
- **Useful ranges:** under about 50 ms nobody notices; 100 to 200 ms feels "off"; 300 to 700 ms is the comedy zone; above 1 s the volunteer gives up (use only in short bursts).
- **Timestamps:** stamp each event with `time.monotonic()` at read time and schedule on that. Do not use the event's own timestamp or the wall clock: evdev timestamps default to the realtime clock, and the time-desync track may be moving it. On the output side the kernel only honours a userspace timestamp if it lies within the last 10 s and not in the future; otherwise it stamps the event itself, which is what we want. docs: https://github.com/torvalds/linux/blob/master/drivers/input/misc/uinput.c
- **SYN_REPORT:** treat everything up to a `SYN_REPORT` as one atomic frame (a tablet frame can carry X, Y and a button together). Emit motion first, then buttons, and end every output write with `syn()`. The kernel drops unchanged values, so a frame may contain only X or only Y: keep the last known position. On `SYN_DROPPED`, discard the partial frame and resync held keys from `active_keys()`. docs: https://docs.kernel.org/input/event-codes.html ; docs: https://github.com/torvalds/linux/blob/master/drivers/input/input.c
- **Kernel auto-repeat (value 2):** drop it at the reader. libinput and X ignore it and do their own software repeat from the press duration. docs (search summary): https://lists.fedoraproject.org/archives/list/kernel@lists.fedoraproject.org/message/DM6UNVGMTBLPCV3TEQ3WF7FT32VQR5F3/
- **Modifiers when dropping or reordering:** exempt modifiers from drop/duplicate/swap; operate on whole taps (press plus release), never on single edges; keep one FIFO with monotonic deadlines for anything delayed so a modifier and the key it covers cannot change order; reuse the press delay for the release so hold times (and therefore auto-repeat) are unchanged.
- **Stuck keys on disable:** output state is tracked in the sink, separately from physical state. Disable flushes the stage; panic and shutdown also call `release_all()`. A physical release that arrives after its key was already released on the output is dropped by the sink.
- **Duplicating a key:** a second press of a key that is already down is ignored by the kernel, so emit release then press.

### Container desktop (VNC) backend: honest assessment

- Topology: `browser (noVNC) -> websockify :6080 -> oos_rfb :5901 -> Xvnc :5900`, with Xvnc started with `-SecurityTypes None` and bound to localhost inside the container so the proxied hop is plaintext. The default `TLSVnc,VncAuth` cannot be parsed. docs: https://tigervnc.org/doc/Xvnc.html
- Feasibility is good: only the client-to-server half needs parsing and its messages are tiny and length-prefixed (KeyEvent 8 bytes, PointerEvent 6). Besides the RFC 6143 set, noVNC sends: SetDesktopSize (251), ClientFence (248), EnableContinuousUpdates (150), xvp (250), QEMU extended key event (255/0, 12 bytes), extended clipboard inside ClientCutText (negative length), and a 7-byte pointer event when the server offers ExtendedMouseButtons. The PoC handles all of these and falls back to transparent byte copying on anything unknown. docs: https://www.rfc-editor.org/rfc/rfc6143.txt ; docs: https://github.com/novnc/noVNC/blob/master/core/rfb.js
- What was verified: framing and transformations against a fake client and fake server on localhost (`ran`). What was **not** verified: a real noVNC talking to a real Xvnc through it.
- Keys arrive as keysyms, not keycodes, so layout tables are keysym tables, and X-side layout changes do not affect typing (Xvnc looks up a keycode for each keysym in the current layout) unless Xvnc runs with `-RawKeyboard`. docs: https://github.com/TigerVNC/tigervnc/blob/master/unix/xserver/hw/vnc/vncInput.c
- Wheel is buttons 4/5 (6/7 horizontal), so scroll effects are button-mask edits.
- X device names in Xvnc are `TigerVNC pointer` and `TigerVNC keyboard`; with Xvfb + x11vnc, input is injected through XTEST instead (`Virtual core XTEST pointer`), so `xinput` one-liners need the right target and are untested there. libinput properties do not exist in either.

### VM specifics (UTM/QEMU on Apple Silicon)

- UTM's QEMU command line adds `usb-tablet`, `usb-mouse` and `usb-kbd` on the USB bus for normal machines, so the guest has **both** an absolute tablet and a relative mouse. docs: https://github.com/utmapp/UTM/blob/main/Configuration/UTMQemuConfiguration%2BArguments.swift
- `usb-tablet` is "a pointer device that uses absolute coordinates (like a touchscreen)", which lets the host position the pointer without capturing the mouse. docs: https://www.qemu.org/docs/master/system/devices/usb.html . In the guest it is an `EV_ABS` device with `ABS_X`/`ABS_Y` and mouse buttons; udev classifies ABS + mouse buttons without touch as `ID_INPUT_MOUSE`. docs: https://github.com/systemd/systemd/blob/main/src/udev/udev-builtin-input_id.c
- Which device emits depends on the mode: uncaptured (normal window use) is expected to go through the absolute path, captured input through the relative `usb-mouse`. Untested here: confirm with `evtest`.
- If spice-vdagent runs in the guest, pointer position can arrive through a third device, `spice vdagent tablet`, which is itself a uinput device created by `spice-vdagentd`. docs (search summary): https://bbs.archlinux.org/viewtopic.php?id=261619 ; docs (search summary): https://man.archlinux.org/man/spice-vdagentd.1.en
- **Absolute vs relative, effect by effect:** delay, invert, rotate, grid snap and stale click are *easier* on an absolute pointer (replay or transform the coordinates). Drift, jitter, gain and momentum cannot be done by nudging (the next absolute event overwrites the nudge); they must be done as an offset or filter on the absolute coordinates, re-emitted on a timer. Accel-speed style X properties are meaningful only for relative devices.
- **Finding the nodes robustly:** do not hard-code `eventN`. Classify by capability (keyboard = has `KEY_A`, `KEY_Z`, `KEY_ENTER`; pointer = `BTN_LEFT` plus `ABS_X/ABS_Y` or `REL_X/REL_Y`), skip only our own outputs by name, and re-scan every second for hotplug. Useful checks: `ls -l /dev/input/by-id/` (expect `usb-QEMU_QEMU_USB_Tablet-*-event-mouse`, `...Keyboard-*-event-kbd`), `cat /proc/bus/input/devices`, `udevadm info -q property /dev/input/eventN | grep ID_INPUT`, `evtest` (lists every device with its name), `libinput list-devices`.

## Proof-of-concept snippets

What was actually executed (on the macOS research host, Python 3, no Linux, no X, no VNC server):

- `ran`: `selftest.py` (logic only) passes. It checks: fixed delay timing and order; 300 random-delay taps never reorder; disable flushes the backlog in order with nothing held; a delay restricted to one key (Enter) lets later keys overtake it; the panic chord fires on raw events while a 30 s delay and an inversion are active, and afterwards no key is down on the output; auto-repeat and slow taps do not trigger the chord; drop/duplicate/neighbour typos keep press and release paired, including when disabled mid-press; motion-only delay makes a click land at the old position; inversion and its undo; the spring overshoots then settles; the RFB proxy forwards a scripted client session byte-for-byte (minus the stripped pseudo-encodings), mirrors X when inversion is on, and holds keys back while a key delay is on.
- `ran`: `python3 -m py_compile oos_evdev.py` (syntax only). **`oos_evdev.py` has never been run**: no evdev on the research host. Treat it as a careful draft.
- Not run anywhere: any real device, Xorg, libinput, Xvnc, noVNC, UTM.

The four files are reproduced in full below.

### PoC 1: shared pipeline core (`oos_core.py`) with Delay (IN-01/02/14/17/18/19), PtrMap (IN-20/21/27), Drunk (IN-25), Typo (IN-05/06/07), panic chord and sink

```python
"""oos_core.py: backend-independent event model, stage pipeline, panic chord, stuck-key-safe sink.
Standard library only. All times are time.monotonic() seconds (never the wall clock)."""
import random
from collections import deque
from dataclasses import dataclass


@dataclass
class Key:              # code = evdev key code (VM backend) or X keysym (RFB backend)
    code: int
    down: bool
    t: float


@dataclass
class Ptr:              # absolute position, normalised to 0..1 on both axes
    x: float
    y: float
    t: float


@dataclass
class Btn:              # 1 = left, 2 = middle, 3 = right
    button: int
    down: bool
    t: float


@dataclass
class Scroll:           # wheel detents; dy > 0 is up, dx > 0 is right
    dx: int
    dy: int
    t: float


class Stage:
    def feed(self, ev, emit): emit(ev)      # called per event; call emit() zero or more times
    def tick(self, now, emit): pass         # called every ~5 ms; emit whatever is now due
    def flush(self, emit): pass             # called on disable: emit or release everything still held


class Delay(Stage):
    """Latency for the chosen event kinds. Order-preserving (deadlines are monotonic).
    A key release reuses its press's delay, so hold time (and X auto-repeat) is unchanged."""
    def __init__(self, lo, hi=None, kinds=(Key,), only=None):
        self.lo, self.hi, self.kinds, self.only = lo, lo if hi is None else hi, kinds, only
        self.q, self.last, self.per_key = deque(), 0.0, {}

    def feed(self, ev, emit):
        if not isinstance(ev, self.kinds) or (self.only and getattr(ev, "code", None) not in self.only):
            return emit(ev)
        d = random.uniform(self.lo, self.hi)
        if isinstance(ev, Key):
            d = self.per_key.setdefault(ev.code, d) if ev.down else self.per_key.pop(ev.code, d)
        self.last = max(self.last, ev.t + d)
        self.q.append((self.last, ev))

    def tick(self, now, emit):
        while self.q and self.q[0][0] <= now:
            emit(self.q.popleft()[1])

    def flush(self, emit):                  # nothing typed is lost: deliver the backlog now, in order
        while self.q:
            emit(self.q.popleft()[1])


class PtrMap(Stage):
    """Pure transform of the absolute position, fn(x, y, t) -> (x, y): invert, rotate, grid snap."""
    def __init__(self, fn):
        self.fn, self.true = fn, None

    def feed(self, ev, emit):
        if not isinstance(ev, Ptr):
            return emit(ev)
        self.true = ev
        x, y = self.fn(ev.x, ev.y, ev.t)
        emit(Ptr(x, y, ev.t))

    def flush(self, emit):                  # put the cursor back where the hand really is
        if self.true:
            emit(self.true)


class Drunk(Stage):
    """Cursor follows the hand through an under-damped spring: overshoot and wobble."""
    def __init__(self, k=60.0, c=4.0):
        self.k, self.c = k, c
        self.target = self.pos = self.t = None
        self.vx = self.vy = 0.0

    def feed(self, ev, emit):
        if not isinstance(ev, Ptr):
            return emit(ev)
        self.target = (ev.x, ev.y)
        if self.pos is None:
            self.pos, self.t = (ev.x, ev.y), ev.t

    def tick(self, now, emit):
        if self.pos is None:
            return
        dt, self.t = min(max(now - self.t, 0.0), 0.05), now     # clamp dt: a starved tick must not explode
        (x, y), (tx, ty) = self.pos, self.target
        self.vx += (self.k * (tx - x) - self.c * self.vx) * dt
        self.vy += (self.k * (ty - y) - self.c * self.vy) * dt
        nx, ny = x + self.vx * dt, y + self.vy * dt
        if abs(nx - x) + abs(ny - y) > 1e-5:
            emit(Ptr(nx, ny, now))
        self.pos = (nx, ny)

    def flush(self, emit):
        if self.target:
            emit(Ptr(self.target[0], self.target[1], self.t))


class Typo(Stage):
    """Per key tap: drop it, hit a neighbour, or stutter. Whole taps only; `exempt` codes untouched."""
    def __init__(self, p_drop=0.0, p_near=0.0, p_dup=0.0, neighbours=None, exempt=()):
        self.p_drop, self.p_near, self.p_dup = p_drop, p_near, p_dup
        self.near, self.exempt, self.sub = neighbours or {}, set(exempt), {}

    def feed(self, ev, emit):
        if not isinstance(ev, Key) or ev.code in self.exempt:
            return emit(ev)
        if ev.down:
            if ev.code not in self.sub:                         # first press (not an auto-repeat)
                r, out = random.random(), ev.code
                if r < self.p_drop:
                    out = None
                elif r < self.p_drop + self.p_near and ev.code in self.near:
                    out = random.choice(self.near[ev.code])
                self.sub[ev.code] = out
                if out is not None and random.random() < self.p_dup:
                    emit(Key(out, True, ev.t))                  # extra tap: a release must sit between presses
                    emit(Key(out, False, ev.t))
            out = self.sub[ev.code]
        else:
            out = self.sub.pop(ev.code, ev.code)                # release whatever was actually pressed
        if out is not None:
            emit(Key(out, ev.down, ev.t))

    def flush(self, emit):
        for out in self.sub.values():
            if out is not None:
                emit(Key(out, False, 0.0))
        self.sub.clear()


class PanicChord:
    """True on the `times`-th tap of `tap` within `window` s while every `hold` key is physically down.
    Fed with RAW physical key events, before any stage, so scrambled output cannot hide it."""
    def __init__(self, tap, hold=(), times=3, window=2.0):
        self.tap, self.hold, self.times, self.window = tap, set(hold), times, window
        self.down, self.taps = set(), []

    def see(self, ev):
        was_down = ev.code in self.down
        (self.down.add if ev.down else self.down.discard)(ev.code)
        if ev.down and not was_down and ev.code == self.tap and self.hold <= self.down:
            self.taps = [t for t in self.taps if ev.t - t <= self.window] + [ev.t]
            if len(self.taps) >= self.times:
                self.taps = []
                return True
        return False


class Sink:
    """Last hop before the backend. Remembers what is held on the OUTPUT so it can always be released."""
    def __init__(self, write, repeat_ok=False):
        self.write, self.repeat_ok, self.keys, self.btns = write, repeat_ok, set(), set()

    def __call__(self, ev):
        if isinstance(ev, Key):
            if not ev.down and ev.code not in self.keys:
                return                                          # release without press: drop
            if ev.down and ev.code in self.keys and not self.repeat_ok:
                return                                          # press while down: the kernel would drop it too
            (self.keys.add if ev.down else self.keys.discard)(ev.code)
        elif isinstance(ev, Btn):
            if ev.down == (ev.button in self.btns):
                return
            (self.btns.add if ev.down else self.btns.discard)(ev.button)
        self.write(ev)

    def release_all(self, now):
        for code in list(self.keys):
            self(Key(code, False, now))
        for button in list(self.btns):
            self(Btn(button, False, now))


class Pipeline:
    def __init__(self, write, panic=None, repeat_ok=False, on_panic=None):
        self.sink, self.panic, self.on_panic = Sink(write, repeat_ok), panic, on_panic
        self.names, self.order = {}, []

    def _emit_from(self, i):
        if i >= len(self.order):
            return self.sink
        return lambda ev: self.order[i].feed(ev, self._emit_from(i + 1))

    def feed(self, ev):                     # backends call this with RAW events
        if isinstance(ev, Key) and self.panic and self.panic.see(ev):
            self.all_off(ev.t)
            if self.on_panic:
                self.on_panic()
            return
        self._emit_from(0)(ev)

    def tick(self, now):
        for i, stage in enumerate(list(self.order)):
            stage.tick(now, self._emit_from(i + 1))

    def enable(self, name, stage):
        self.disable(name)
        self.names[name] = stage
        self.order.append(stage)

    def disable(self, name):                # exact undo: flush what the stage holds, then unplug it
        stage = self.names.pop(name, None)
        if stage is None:
            return
        stage.flush(self._emit_from(self.order.index(stage) + 1))
        self.order.remove(stage)

    def all_off(self, now):                 # panic / shutdown path
        for name in list(self.names):
            self.disable(name)
        self.sink.release_all(now)
```

### PoC 2: VM backend (`oos_evdev.py`): grab real devices, delayed/transformed reinjection through uinput

```python
"""oos_evdev.py: VM backend (Linux guest, root). apt install python3-evdev
Grabs every real keyboard/pointer, feeds the shared pipeline, re-injects through two uinput devices.
NOT executed in this research session (no Linux host): syntax-checked only."""
import asyncio
import os
import signal
import socket
import time

import evdev
from evdev import AbsInfo, UInput, ecodes as e

from oos_core import Btn, Delay, Key, PanicChord, Pipeline, Ptr, PtrMap, Scroll

AMAX = 32767                                  # same range as the QEMU USB tablet
GAIN = 1 / 1500                               # relative mouse: counts -> screen fraction
BTN = {e.BTN_LEFT: 1, e.BTN_MIDDLE: 2, e.BTN_RIGHT: 3}
BTN_OUT = {v: k for k, v in BTN.items()}
POS = [0.5, 0.5]                              # shared virtual cursor (relative sources integrate into it)


def classify(dev):
    if dev.name.startswith("oos-"):
        return None                           # never grab our own outputs (name, not "is virtual":
    caps = dev.capabilities()                 #  the spice-vdagent tablet is uinput too and must be grabbed)
    keys = set(caps.get(e.EV_KEY, []))
    absx = {code for code, _info in caps.get(e.EV_ABS, [])}
    rel = set(caps.get(e.EV_REL, []))
    if {e.KEY_A, e.KEY_Z, e.KEY_ENTER} <= keys:
        return "kbd"
    if e.BTN_LEFT in keys and ({e.ABS_X, e.ABS_Y} <= absx or {e.REL_X, e.REL_Y} <= rel):
        return "ptr"
    return None


def make_outputs():
    kbd = UInput({e.EV_KEY: list(range(1, 249))}, name="oos-virtual-keyboard")
    ptr = UInput({
        e.EV_KEY: list(BTN),
        e.EV_ABS: [(e.ABS_X, AbsInfo(0, 0, AMAX, 0, 0, 0)), (e.ABS_Y, AbsInfo(0, 0, AMAX, 0, 0, 0))],
        e.EV_REL: [e.REL_WHEEL, e.REL_HWHEEL],
    }, name="oos-virtual-pointer")            # ABS + BTN_LEFT, no BTN_TOUCH: udev tags it ID_INPUT_MOUSE

    def write(ev):
        if isinstance(ev, Key):
            kbd.write(e.EV_KEY, ev.code, int(ev.down))
            kbd.syn()
        elif isinstance(ev, Ptr):
            ptr.write(e.EV_ABS, e.ABS_X, round(min(max(ev.x, 0.0), 1.0) * AMAX))
            ptr.write(e.EV_ABS, e.ABS_Y, round(min(max(ev.y, 0.0), 1.0) * AMAX))
            ptr.syn()
        elif isinstance(ev, Btn):
            ptr.write(e.EV_KEY, BTN_OUT[ev.button], int(ev.down))
            ptr.syn()
        elif isinstance(ev, Scroll):
            if ev.dy:
                ptr.write(e.EV_REL, e.REL_WHEEL, ev.dy)
            if ev.dx:
                ptr.write(e.EV_REL, e.REL_HWHEEL, ev.dx)
            ptr.syn()
    return kbd, ptr, write


async def pump(dev, kind, pipe):
    while dev.active_keys():                  # never grab while a key is held: X would never see its release
        await asyncio.sleep(0.05)
    dev.grab()                                # EVIOCGRAB: we are now the only reader of this device
    absinfo = dict(dev.capabilities().get(e.EV_ABS, []))
    frame, moved = [], False
    try:
        async for ev in dev.async_read_loop():
            now = time.monotonic()
            if ev.type == e.EV_KEY and ev.value != 2:            # value 2 = kernel auto-repeat: X ignores it too
                if kind == "kbd":
                    frame.append(Key(ev.code, bool(ev.value), now))
                elif ev.code in BTN:
                    frame.append(Btn(BTN[ev.code], bool(ev.value), now))
            elif ev.type == e.EV_ABS and ev.code in (e.ABS_X, e.ABS_Y):
                a = absinfo[ev.code]                             # normalise by THIS device's own range
                POS[ev.code == e.ABS_Y] = (ev.value - a.min) / max(a.max - a.min, 1)
                moved = True
            elif ev.type == e.EV_REL and ev.code in (e.REL_X, e.REL_Y):
                i = int(ev.code == e.REL_Y)
                POS[i] = min(max(POS[i] + ev.value * GAIN, 0.0), 1.0)
                moved = True
            elif ev.type == e.EV_REL and ev.code == e.REL_WHEEL:
                frame.append(Scroll(0, ev.value, now))
            elif ev.type == e.EV_REL and ev.code == e.REL_HWHEEL:
                frame.append(Scroll(ev.value, 0, now))
            elif ev.type == e.EV_SYN and ev.code == e.SYN_DROPPED:
                frame.clear()                                    # kernel buffer overflowed: discard the partial frame
            elif ev.type == e.EV_SYN and ev.code == e.SYN_REPORT:
                if moved:                                        # one frame = one atomic update: motion first
                    pipe.feed(Ptr(POS[0], POS[1], now))
                for item in frame:
                    pipe.feed(item)
                frame.clear()
                moved = False
    except OSError:
        pass                                  # device unplugged (spice-vdagent re-creates its tablet on resize)
    finally:
        try:
            dev.ungrab()
        except OSError:
            pass
        dev.close()


def sd_notify(msg):
    addr = os.environ.get("NOTIFY_SOCKET")
    if addr:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.sendto(msg.encode(), "\0" + addr[1:] if addr[0] == "@" else addr)


async def main():
    kbd, ptr, write = make_outputs()
    await asyncio.sleep(1.0)                  # let udev/Xorg pick up the new devices before we grab the real ones
    pipe = Pipeline(write, PanicChord(tap=e.KEY_ESC, hold={e.KEY_LEFTSHIFT, e.KEY_RIGHTSHIFT}),
                    on_panic=lambda: print("PANIC chord: all input effects off", flush=True))
    pipe.enable("kbd.delay", Delay(0.4, kinds=(Key,)))                    # IN-01 demo
    pipe.enable("ptr.invert", PtrMap(lambda x, y, t: (1 - x, y)))         # IN-20 demo

    stop = asyncio.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        asyncio.get_running_loop().add_signal_handler(sig, stop.set)

    async def ticker():
        while True:
            pipe.tick(time.monotonic())
            sd_notify("WATCHDOG=1")           # a hung loop stops pinging -> systemd kills us -> grab is released
            await asyncio.sleep(0.005)

    tick_task, pumps = asyncio.create_task(ticker()), {}
    sd_notify("READY=1")
    while not stop.is_set():                  # hotplug by polling: new or re-created devices get grabbed too
        for path in evdev.list_devices():
            if path in pumps and not pumps[path].done():
                continue
            try:
                dev = evdev.InputDevice(path)
            except OSError:
                continue
            kind = classify(dev)
            if kind:
                pumps[path] = asyncio.create_task(pump(dev, kind, pipe))
            else:
                dev.close()
        try:
            await asyncio.wait_for(stop.wait(), 1.0)
        except asyncio.TimeoutError:
            pass

    pipe.all_off(time.monotonic())            # flush queues, release every key/button we hold on the outputs
    for task in (tick_task, *pumps.values()):
        task.cancel()
    await asyncio.gather(tick_task, *pumps.values(), return_exceptions=True)   # pumps ungrab in `finally`
    kbd.close()
    ptr.close()


if __name__ == "__main__":
    asyncio.run(main())
```

Run in the VM: `sudo apt install python3-evdev evtest && sudo python3 oos_evdev.py`. Expected: typing lags by 400 ms and the pointer is mirrored horizontally; Shift+Shift+Esc x3 restores normal input; Ctrl+C or `kill` restores it too. Verify with `sudo evtest` (pick `oos-virtual-keyboard`) and `xinput list` (the two `oos-virtual-*` devices appear).

### PoC 3: container backend (`oos_rfb.py`): RFB proxy between websockify and Xvnc

```python
"""oos_rfb.py: container backend. noVNC -> websockify -> THIS (:5901) -> Xvnc (:5900).
Needs a plaintext RFB hop: run Xvnc with -SecurityTypes None -localhost inside the container.
Only the client->server half is parsed; server->client bytes are copied blindly.
Any message it does not know switches the connection to transparent copying (fail open)."""
import asyncio
import struct
import time

from oos_core import Btn, Delay, Key, PanicChord, Pipeline, Ptr, PtrMap, Scroll

FIXED = {0: 20, 3: 10, 150: 10, 250: 4}     # SetPixelFormat, FramebufferUpdateRequest, EnableContinuousUpdates, xvp
STRIP = {-239, -240, -314, 0x574D5664,      # cursor pseudo-encodings: without them the server paints the REAL
         -258}                              # pointer into the framebuffer; -258 = QEMU ext key (keep keysyms)
XK_ESCAPE, XK_SHIFT_L, XK_SHIFT_R = 0xFF1B, 0xFFE1, 0xFFE2


async def copy(r, w):
    try:
        while data := await r.read(65536):
            w.write(data)
            await w.drain()
    except ConnectionError:
        pass
    finally:
        w.close()


async def handle(cr, cw, target, size, setup):
    sr, sw = await asyncio.open_connection(*target)
    W, H = size
    out = {"mask": 0, "x": 0, "y": 0}

    def ptr_msg(mask=None):
        return struct.pack("!BBHH", 5, out["mask"] if mask is None else mask, out["x"], out["y"])

    def write(ev):                           # pipeline output -> RFB bytes
        if isinstance(ev, Key):
            sw.write(struct.pack("!BBxxI", 4, int(ev.down), ev.code))
        elif isinstance(ev, Ptr):
            out["x"] = min(max(round(ev.x * (W - 1)), 0), 65535)
            out["y"] = min(max(round(ev.y * (H - 1)), 0), 65535)
            sw.write(ptr_msg())
        elif isinstance(ev, Btn):
            bit = 1 << (ev.button - 1)
            out["mask"] = out["mask"] | bit if ev.down else out["mask"] & ~bit
            sw.write(ptr_msg())
        elif isinstance(ev, Scroll):         # wheel = press+release of buttons 4/5 (vertical), 6/7 (horizontal)
            for n, bit in ((ev.dy, 8 if ev.dy > 0 else 16), (ev.dx, 64 if ev.dx > 0 else 32)):
                for _ in range(abs(n)):
                    sw.write(ptr_msg(out["mask"] | bit) + ptr_msg())

    pipe = Pipeline(write, PanicChord(tap=XK_ESCAPE, hold={XK_SHIFT_L, XK_SHIFT_R}), repeat_ok=True)
    setup(pipe)

    async def ticker():
        while True:
            pipe.tick(time.monotonic())
            await asyncio.sleep(0.005)

    async def up():
        rd = cr.readexactly
        ver = await rd(12)                                       # b"RFB 003.008\n"
        sw.write(ver)
        if ver[4:11] != b"003.003":                              # 3.7 / 3.8: the client picks the security type
            sec = await rd(1)
            sw.write(sec)
            if sec == b"\x02":
                sw.write(await rd(16))                           # VNC auth response
            elif sec != b"\x01":
                return await copy(cr, sw)                        # encrypted types: cannot parse, stay transparent
        sw.write(await rd(1))                                    # ClientInit
        prev, pos = 0, None
        while True:
            t = (await rd(1))[0]
            now = time.monotonic()
            if t == 4:                                           # KeyEvent: down(1) pad(2) keysym(4)
                down, keysym = struct.unpack("!BxxI", await rd(7))
                pipe.feed(Key(keysym, bool(down), now))
            elif t == 5:                                         # PointerEvent: mask(1) x(2) y(2)
                mask, x, y = struct.unpack("!BHH", await rd(5))
                if mask & 0x80:                                  # ExtendedMouseButtons: one more byte follows
                    await rd(1)
                    mask &= 0x7F
                if (x, y) != pos:
                    pos = (x, y)
                    pipe.feed(Ptr(x / (W - 1), y / (H - 1), now))
                for b in (1, 2, 3):
                    bit = 1 << (b - 1)
                    if (mask ^ prev) & bit:
                        pipe.feed(Btn(b, bool(mask & bit), now))
                for bit, dx, dy in ((8, 0, 1), (16, 0, -1), (32, -1, 0), (64, 1, 0)):
                    if mask & bit and not prev & bit:
                        pipe.feed(Scroll(dx, dy, now))
                prev = mask
            elif t == 2:                                         # SetEncodings: pad(1) n(2) n*S32
                n = struct.unpack("!xH", await rd(3))[0]
                encs = [x for x in struct.unpack(f"!{n}i", await rd(4 * n)) if x not in STRIP]
                sw.write(struct.pack(f"!BxH{len(encs)}i", 2, len(encs), *encs))
            elif t in FIXED:
                sw.write(bytes([t]) + await rd(FIXED[t] - 1))
            elif t == 6:                                         # ClientCutText: pad(3) S32 len (negative = extended)
                hdr = await rd(7)
                sw.write(bytes([t]) + hdr + await rd(abs(struct.unpack("!xxxi", hdr)[0])))
            elif t == 248:                                       # ClientFence: pad(3) flags(4) len(1) payload
                hdr = await rd(8)
                sw.write(bytes([t]) + hdr + await rd(hdr[7]))
            elif t == 251:                                       # SetDesktopSize: pad w(2) h(2) nscreens(1) pad, 16*n
                hdr = await rd(7)
                sw.write(bytes([t]) + hdr + await rd(16 * hdr[5]))
            elif t == 255:                                       # QEMU client message; subtype 0 = extended key event
                sub = await rd(1)
                if sub != b"\x00":
                    sw.write(bytes([t]) + sub)
                    return await copy(cr, sw)
                down, keysym, _xt = struct.unpack("!HII", await rd(10))
                pipe.feed(Key(keysym, bool(down), now))
            else:                                                # unknown message type: fail open
                sw.write(bytes([t]))
                return await copy(cr, sw)
            await sw.drain()

    tasks = [asyncio.create_task(copy(sr, cw)), asyncio.create_task(ticker())]
    try:
        await up()
    except (asyncio.IncompleteReadError, ConnectionError):
        pass
    finally:
        pipe.all_off(time.monotonic())       # client vanished mid-press: release everything on the X side
        for task in tasks:
            task.cancel()
        sw.close()
        cw.close()


async def serve(listen=5901, target=("127.0.0.1", 5900), size=(1280, 800), setup=lambda pipe: None, host="0.0.0.0"):
    return await asyncio.start_server(lambda r, w: handle(r, w, target, size, setup), host, listen)


if __name__ == "__main__":
    def demo(pipe):
        pipe.enable("kbd.delay", Delay(0.4, kinds=(Key,)))                 # IN-01
        pipe.enable("ptr.invert", PtrMap(lambda x, y, t: (1 - x, y)))      # IN-20

    async def main():
        async with await serve(setup=demo) as server:
            await server.serve_forever()

    asyncio.run(main())
```

Run in the container: `Xvnc :0 -geometry 1280x800 -SecurityTypes None -localhost -rfbport 5900 &`, `python3 oos_rfb.py &`, `websockify --web /usr/share/novnc 6080 localhost:5901`. Pass the real framebuffer size as `size=`; disable remote resizing in noVNC so it stays fixed.

Limitation of this PoC: it builds a new `Pipeline` per connection inside `handle()` and configures it once through `setup`, so nothing outside can toggle effects at runtime. The real daemon needs one long-lived shared pipeline (owned by the control socket) whose sink writes to the current connection.

### PoC 4: X-only one-liners (no daemon) for the first smoke test

```sh
PTR=$(xinput list --name-only | grep -m1 -iE 'oos-virtual-pointer|QEMU USB Tablet|TigerVNC pointer')
xinput list-props "$PTR" | grep 'Coordinate Transformation Matrix'            # save this line first
xinput set-prop "$PTR" "Coordinate Transformation Matrix" -1 0 1 0 1 0 0 0 1   # IN-20 mirror X
xinput set-prop "$PTR" "Coordinate Transformation Matrix" 1 0 0 0 1 0 0 0 1    # undo
xinput set-button-map "$PTR" 3 2 1; xinput set-button-map "$PTR" 1 2 3         # IN-28 and undo
xset q | grep 'auto repeat delay'; xset r rate 120 60; xset r rate 500 20      # IN-13 and undo (use saved values)
```

Not executed. This is the fastest way to answer the visibility question in Pitfalls 1 on the real VM.

### Self-test used for the `ran` claims (`selftest.py`)

```python
"""Logic-only self-test (no evdev, no X, no VNC server). Run: python3 selftest.py"""
import asyncio
import random
import struct

from oos_core import Btn, Delay, Drunk, Key, PanicChord, Pipeline, Ptr, PtrMap, Scroll, Typo
import oos_rfb

random.seed(7)
A, B, SHL, SHR, ESC = 30, 48, 42, 54, 1


def rec():
    out = []
    return out, out.append


# 1. fixed delay: nothing early, everything in order, hold time preserved
out, w = rec()
p = Pipeline(w)
p.enable("d", Delay(0.5))
p.feed(Key(A, True, 0.00)); p.feed(Key(A, False, 0.05)); p.feed(Key(B, True, 0.10)); p.feed(Key(B, False, 0.15))
p.tick(0.49); assert out == []
p.tick(0.50); assert [(k.code, k.down) for k in out] == [(A, True)]
p.tick(0.70); assert [(k.code, k.down) for k in out] == [(A, True), (A, False), (B, True), (B, False)]

# 2. random delay never reorders
out, w = rec()
p = Pipeline(w)
p.enable("d", Delay(0.05, 0.6))
seq, t = [], 0.0
for i in range(300):
    code = 2 + i % 40
    for down in (True, False):
        t += random.uniform(0.0, 0.08)
        seq.append((code, down)); p.feed(Key(code, down, t))
p.tick(t + 10)
assert [(k.code, k.down) for k in out] == seq

# 3. disable flushes the backlog in order and leaves nothing held
out, w = rec()
p = Pipeline(w)
p.enable("d", Delay(10.0))
p.feed(Key(A, True, 0.0)); p.feed(Key(A, False, 0.1))
p.disable("d")
assert [(k.code, k.down) for k in out] == [(A, True), (A, False)] and not p.sink.keys and not p.order

# 3b. `only=`: just the chosen key is late (procrastinating Enter); later keys overtake it
ENTER = 28
out, w = rec()
p = Pipeline(w)
p.enable("enter", Delay(3.0, only={ENTER}))
p.feed(Key(A, True, 0.0)); p.feed(Key(A, False, 0.1)); p.feed(Key(ENTER, True, 0.2)); p.feed(Key(ENTER, False, 0.3))
p.feed(Key(B, True, 0.4)); p.feed(Key(B, False, 0.5)); p.tick(1.0)
assert [(k.code, k.down) for k in out] == [(A, True), (A, False), (B, True), (B, False)]
p.tick(3.4)
assert [(k.code, k.down) for k in out][-2:] == [(ENTER, True), (ENTER, False)] and not p.sink.keys

# 4. panic chord: detected on RAW events while output is delayed; everything ends released
out, w = rec()
fired = []
p = Pipeline(w, PanicChord(tap=ESC, hold={SHL, SHR}), on_panic=lambda: fired.append(1))
p.enable("d", Delay(30.0)); p.enable("inv", PtrMap(lambda x, y, t: (1 - x, y)))
p.feed(Key(A, True, 0.0))                          # a key stuck in the 30 s queue
p.feed(Key(SHL, True, 1.0)); p.feed(Key(SHR, True, 1.0))
for i in range(3):
    assert not fired
    p.feed(Key(ESC, True, 1.1 + i * 0.2)); p.feed(Key(ESC, False, 1.15 + i * 0.2)) if i < 2 else None
assert fired == [1] and p.order == [] and p.names == {}
assert not p.sink.keys, p.sink.keys               # A, both Shifts and Esc all released on the output
downs = [k.code for k in out if k.down]; ups = [k.code for k in out if not k.down]
assert sorted(downs) == sorted(ups)
# chord needs the held keys and real taps: auto-repeat downs and slow taps do not count
c = PanicChord(tap=ESC, hold={SHL, SHR})
assert not any(c.see(Key(ESC, True, i * 0.1)) for i in range(10))            # no Shift held, repeats only
c = PanicChord(tap=ESC, hold={SHL})
c.see(Key(SHL, True, 0))
hits = []
for i in range(3):
    hits.append(c.see(Key(ESC, True, i * 1.5))); c.see(Key(ESC, False, i * 1.5 + 0.1))
assert not any(hits)                                                         # 3 taps but spread over 3 s

# 5. Typo: taps stay paired
for kw, check in (
    (dict(p_drop=1.0), lambda o: o == []),
    (dict(p_dup=1.0), lambda o: o == [(A, True), (A, False), (A, True), (A, False)]),
    (dict(p_near=1.0, neighbours={A: [B]}), lambda o: o == [(B, True), (B, False)]),
):
    out, w = rec()
    p = Pipeline(w)
    p.enable("t", Typo(**kw))
    p.feed(Key(A, True, 0)); p.feed(Key(A, False, 0.1))
    assert check([(k.code, k.down) for k in out]), (kw, out)
    assert not p.sink.keys
out, w = rec()
p = Pipeline(w)
p.enable("t", Typo(p_near=1.0, neighbours={A: [B]}))
p.feed(Key(A, True, 0)); p.disable("t"); p.feed(Key(A, False, 0.1))          # disabled mid-press
assert [(k.code, k.down) for k in out] == [(B, True), (B, False)] and not p.sink.keys

# 6. pointer: motion-only delay = stale click; invert; flush restores the true position
out, w = rec()
p = Pipeline(w)
p.enable("stale", Delay(0.3, kinds=(Ptr,)))
p.feed(Ptr(0.1, 0.1, 0.0)); p.tick(0.31); p.feed(Ptr(0.9, 0.9, 0.4)); p.feed(Btn(1, True, 0.41))
assert isinstance(out[-1], Btn) and (out[-2].x, out[-2].y) == (0.1, 0.1)     # click lands at the OLD position
out, w = rec()
p = Pipeline(w)
p.enable("inv", PtrMap(lambda x, y, t: (1 - x, y)))
p.feed(Ptr(0.25, 0.5, 0)); assert (out[-1].x, out[-1].y) == (0.75, 0.5)
p.disable("inv"); assert (out[-1].x, out[-1].y) == (0.25, 0.5)

# 7. drunk spring overshoots, then settles on the target
out, w = rec()
p = Pipeline(w)
p.enable("drunk", Drunk())
p.feed(Ptr(0.2, 0.5, 0.0)); p.feed(Ptr(0.8, 0.5, 0.0))
for i in range(1, 2001):
    p.tick(i * 0.005)
xs = [e.x for e in out]
assert max(xs) > 0.85 and abs(xs[-1] - 0.8) < 1e-3, (max(xs), xs[-1])


# 8. RFB proxy framing against a fake server and a fake client on localhost
async def rfb_case(setup, wait=0.15):
    got = bytearray()

    async def fake_server(r, w):
        while data := await r.read(65536):
            got.extend(data)
    srv = await asyncio.start_server(fake_server, "127.0.0.1", 0)
    sport = srv.sockets[0].getsockname()[1]
    prox = await oos_rfb.serve(listen=0, target=("127.0.0.1", sport), size=(1280, 800), setup=setup, host="127.0.0.1")
    r, w = await asyncio.open_connection("127.0.0.1", prox.sockets[0].getsockname()[1])
    ptr = lambda mask, x, y: struct.pack("!BBHH", 5, mask, x, y)
    key = lambda down, sym: struct.pack("!BBxxI", 4, down, sym)
    hs = b"RFB 003.008\n" + b"\x01" + b"\x01"
    spf = bytes([0]) + bytes(range(19))
    fbur = struct.pack("!BBHHHH", 3, 1, 0, 0, 1280, 800)
    cut = struct.pack("!Bxxxi", 6, -4) + b"\x00\x00\x00\x01"
    fence = struct.pack("!BxxxIB", 248, 0x80000001, 2) + b"ab"
    dsz = struct.pack("!BxHHBx", 251, 1280, 800, 1) + bytes(16)
    pointer = [ptr(0, 100, 200), ptr(1, 100, 200), ptr(0, 100, 200), ptr(8, 100, 200), ptr(0, 100, 200)]
    sent = [hs, spf, struct.pack("!BxH4i", 2, 4, 0, -239, -258, -223), fbur, key(1, 0x61), key(0, 0x61),
            *pointer, cut, fence, dsz, struct.pack("!BBHII", 255, 0, 1, 0x62, 0x30), key(0, 0x62), fbur]
    for chunk in sent:                          # dribble bytes to exercise the framing
        for i in range(0, len(chunk), 3):
            w.write(chunk[i:i + 3]); await w.drain()
    await asyncio.sleep(wait)
    snapshot = bytes(got)
    w.close(); await asyncio.sleep(0.05)
    prox.close(); srv.close()
    return snapshot, dict(hs=hs, spf=spf, fbur=fbur, key=key, ptr=ptr, cut=cut, fence=fence, dsz=dsz, tail=bytes(got))


async def rfb_tests():
    # passthrough: identical bytes except SetEncodings loses the cursor / QEMU-key pseudo-encodings
    got, m = await rfb_case(lambda pipe: None)
    key, ptr = m["key"], m["ptr"]
    pointer = [ptr(0, 100, 200), ptr(1, 100, 200), ptr(0, 100, 200), ptr(8, 100, 200), ptr(0, 100, 200)]
    want = b"".join([m["hs"], m["spf"], struct.pack("!BxH2i", 2, 2, 0, -223), m["fbur"], key(1, 0x61), key(0, 0x61),
                     *pointer, m["cut"], m["fence"], m["dsz"], key(1, 0x62), key(0, 0x62), m["fbur"]])
    assert got == want, (got.hex(), want.hex())
    # invert X: 100 -> 1279 - 100
    got, m = await rfb_case(lambda pipe: pipe.enable("inv", PtrMap(lambda x, y, t: (1 - x, y))))
    assert ptr(1, 1179, 200) in got and ptr(8, 1179, 200) in got and ptr(1, 100, 200) not in got
    # key delay: keys arrive after the later non-input messages, pointer is untouched
    got, m = await rfb_case(lambda pipe: pipe.enable("d", Delay(0.3)), wait=0.15)
    assert key(1, 0x61) not in got and m["fbur"] in got and ptr(1, 100, 200) in got
    got, m = await rfb_case(lambda pipe: pipe.enable("d", Delay(0.3)), wait=0.6)
    assert got.endswith(key(1, 0x61) + key(0, 0x61) + key(1, 0x62) + key(0, 0x62))
    # client disconnects with nothing held: the proxy's release-all sends nothing extra
    got, m = await rfb_case(lambda pipe: None)
    assert m["tail"] == got

asyncio.run(rfb_tests())
print("ALL SELF-TESTS PASSED")
```

## Pitfalls

1. **The visible cursor may not be ours (highest risk, affects every pointer effect).** With an absolute pointer the cursor image is often drawn by the *viewer* at the host mouse position: SPICE draws the cursor client-side in client mouse mode, and noVNC draws a local cursor when the server offers a cursor pseudo-encoding. A transformed or delayed guest pointer is then invisible: the user sees a normal cursor and only the clicks and hovers are wrong. Not verified on UTM in this session; test it first with PoC 4. Fixes: in the container, strip the cursor pseudo-encodings from the client's SetEncodings so Xvnc paints the real pointer into the framebuffer (the RFB PoC does this; noVNC's reaction is untested); in the VM, force a software cursor in Xorg (`Option "SWcursor" "on"` in a `Device` section under `/etc/X11/xorg.conf.d/`, untested with virtio-gpu on arm64), or use captured (relative) mouse mode, or have the display track draw a fake cursor. This overlaps the display track.
2. **Three pointer devices, not one.** UTM gives the guest a USB tablet and a USB mouse, and spice-vdagent adds a uinput tablet. Grab every pointer-capable device; do not filter out "virtual" devices (that would skip the vdagent tablet); exclude only our own outputs by name; normalise each device by its own `AbsInfo` range. Expect the vdagent tablet to disappear and reappear (handle `ENODEV`, re-scan). If it causes trouble, stopping `spice-vdagentd` removes that path at the cost of clipboard sharing and auto-resize.
3. **A hang is a lock-out; a crash is not.** See the panic chord section: watchdog, start limit, SSH kill switch. Never ship a stage that blocks.
4. **Stuck keys.** Grabbing while a key is down, dropping a release, or disabling a stage mid-press all leave a key held and auto-repeating. Wait for no keys down before grabbing, operate on whole taps, flush on disable, `release_all()` on every exit path. The kernel releases keys of a destroyed uinput device, but only for the crash path.
5. **X targets change once we grab.** After the grab, X only hears `oos-virtual-pointer` / `oos-virtual-keyboard`; any `xinput` command aimed at `QEMU QEMU USB Tablet` silently does nothing. Give the output devices fixed names and always resolve `$PTR` at call time. Also create the outputs about 1 s before grabbing, or the first events are lost while Xorg is still adding the devices. docs: https://docs.kernel.org/input/uinput.html
6. **Absolute pointer and edges.** Offsets, gain and rotation can make parts of the screen unreachable because the host cursor stops at the window edge. Cap offsets, let them leak back, and auto-expire.
7. **uinput absolute device details.** The PoC declares `ABS_X/ABS_Y` 0..32767 with resolution 0, the same shape as a VM tablet. If libinput or the X driver rejects it, create the output with `UInput.from_device(real_tablet, name="oos-virtual-pointer")` to copy the real capabilities. Do not add `BTN_TOUCH` or `BTN_TOOL_PEN`, or it becomes a touchscreen/tablet instead of a mouse. Untested on arm64.
8. **Keyboard shortcuts and host keys.** macOS and UTM swallow some chords before the guest sees them (Cmd+Tab, Cmd+Q, possibly Ctrl+Alt combinations). Pick a panic chord made of plain keys and test it through UTM. Remaps and sticky modifiers also move or trigger shortcuts.
9. **RFB proxy desync.** One mis-sized client message and every later byte is misparsed. The PoC fails open on unknown types, but test with the exact noVNC and TigerVNC versions (1.13 on noble vs 1.15 on trixie negotiate different extensions). Framebuffer resizes change the pointer scale: fix the geometry.
10. **Key repeat over VNC.** Browsers send their own repeated key-downs; the sink must let them through in the RFB backend (`repeat_ok=True`) and the chord detector must not count them.
11. **Clock games from the time track.** If another effect steps the system clock, anything scheduled on wall time misfires. Use monotonic time only.
12. **Keystroke buffers are sensitive.** Latency, burst and echo stages hold typed text in memory. Keep buffers short, never log or transmit key contents (the audience feed should show "key dropped", not which key), and keep real credentials out of the VM.
13. **arm64.** Nothing here is architecture-specific (evdev and uinput are generic kernel interfaces, python3-evdev has arm64 builds on both baselines), but the guest kernel must have `CONFIG_INPUT_UINPUT` (`modprobe uinput`; check `ls -l /dev/uinput`). Untested.
14. **Wayland.** The evdev backend is unaffected. Every X command in this document does nothing for native Wayland apps, and there is no global focus control (IN-16 is X11 only).

## Sources

Fetched and read in this session:

- Linux evdev handler (grab, release on close): https://github.com/torvalds/linux/blob/master/drivers/input/evdev.c
- Linux uinput driver (device destroyed on close, timestamp validation): https://github.com/torvalds/linux/blob/master/drivers/input/misc/uinput.c
- Linux input core (key release on unregister, unchanged values dropped): https://github.com/torvalds/linux/blob/master/drivers/input/input.c
- Kernel docs, event codes: https://docs.kernel.org/input/event-codes.html
- Kernel docs, uinput: https://docs.kernel.org/input/uinput.html
- python-evdev tutorial: https://python-evdev.readthedocs.io/en/latest/tutorial.html
- RFC 6143 (RFB protocol): https://www.rfc-editor.org/rfc/rfc6143.txt
- noVNC `core/rfb.js` (client messages actually sent): https://github.com/novnc/noVNC/blob/master/core/rfb.js
- TigerVNC `vncInput.c` (device names, absolute motion, keysym mapping): https://github.com/TigerVNC/tigervnc/blob/master/unix/xserver/hw/vnc/vncInput.c
- Xvnc manual (RawKeyboard, SecurityTypes): https://tigervnc.org/doc/Xvnc.html
- xf86-input-libinput man page (device properties): https://manpages.debian.org/trixie/xserver-xorg-input-libinput/libinput.4.en.html
- libinput absolute axes: https://wayland.freedesktop.org/libinput/doc/latest/absolute-axes.html
- QEMU USB devices (usb-tablet, usb-mouse, usb-kbd): https://www.qemu.org/docs/master/system/devices/usb.html
- UTM QEMU argument builder: https://github.com/utmapp/UTM/blob/main/Configuration/UTMQemuConfiguration%2BArguments.swift
- UTM input settings: https://docs.getutm.app/settings-qemu/input/
- systemd udev input_id builtin: https://github.com/systemd/systemd/blob/main/src/udev/udev-builtin-input_id.c
- systemd.service (WatchdogSec, ExecStopPost, Restart): https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html
- keyd README (panic sequence): https://github.com/rvaiya/keyd
- Debian madison (package and architecture lookup): https://qa.debian.org/madison.php
- Ubuntu madison: https://people.canonical.com/~ubuntu-archive/madison.cgi

Seen only as search-result summaries in this session (not opened):

- libinput ignores kernel auto-repeat (P. Hutterer): https://lists.fedoraproject.org/archives/list/kernel@lists.fedoraproject.org/message/DM6UNVGMTBLPCV3TEQ3WF7FT32VQR5F3/
- Transformation matrix on relative devices: https://lists.freedesktop.org/pipermail/xorg/2015-January/057072.html
- Pointer jumps with a matrix on a relative device: https://gitlab.freedesktop.org/xorg/xserver/issues/600
- `spice vdagent tablet` next to `QEMU QEMU USB Tablet` in a guest: https://bbs.archlinux.org/viewtopic.php?id=261619
- spice-vdagentd man page: https://man.archlinux.org/man/spice-vdagentd.1.en

Cited from memory, not fetched (verify before relying on them):

- xinput(1): https://manpages.debian.org/trixie/xinput/xinput.1.en.html
- xset(1), xmodmap(1): https://manpages.debian.org/trixie/x11-xserver-utils/xset.1.en.html
- setxkbmap(1): https://manpages.debian.org/trixie/x11-xkb-utils/setxkbmap.1.en.html
- xdotool(1): https://manpages.debian.org/trixie/xdotool/xdotool.1.en.html
- Arch Wiki, transformation matrix examples: https://wiki.archlinux.org/title/Calibrating_Touchscreen
- Ubuntu wiki, InputCoordinateTransformation (returned 404 to the fetcher): https://wiki.ubuntu.com/X/InputCoordinateTransformation
- xfconf-query: https://docs.xfce.org/xfce/xfconf/xfconf-query
- interception-tools: https://gitlab.com/interception/linux/tools
- websockify: https://github.com/novnc/websockify
