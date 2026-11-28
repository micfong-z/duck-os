# Track: audio, time/clock, network, clipboard, notifications desync (Linux guest)

Research date: 2026-11-28. Host used for research: macOS, so **nothing below was executed**. Every claim is tagged `docs: <url>` (page fetched this session), `docs (not re-fetched): <url>` (cited from memory, page not opened this session) or `memory` (no page checked; treat as a hypothesis). There is no `ran` evidence anywhere in this file.

## Verdict

- Feasible: 38 distinct, toggleable effects in this track; about 20 are small (≤1 h) and have a documented exact undo. Audio lag, late narrator, off-by-one paste, fake/late notifications and panel-clock lies are the best value.
- Network effects are safe for the control channel if only the desktop user's packets are marked into the netem band (default band stays clean), so the root daemon is exempt by construction.
- System-clock effects are the riskiest: cap real skew at ±2 min (hard cap ±5 min), prefer display-only lies (panel clock, libfaketime) for anything bigger. Not possible at all in a container.
- Baseline gap: a root daemon cannot reach PipeWire, the X selection or the session D-Bus on its own. A helper running as the desktop user (same session env) is required for audio, clipboard, notifications and xfconf.
- Container MVP: clipboard, notifications, panel clock, libfaketime work; audio does not (no device), clock does not (shared kernel), netem needs `--cap-add NET_ADMIN` and a kernel with `sch_netem` (unverified for Docker Desktop).

## Summary table

"Ready? yes" means: documented mechanism plus exact undo, small enough to write blind. It does not mean tested. Nothing was run.

| ID | Effect | Mechanism | Effort | Demo impact | Ready? |
|---|---|---|---|---|---|
| AU-01 | Global audio lag (lip-sync off) | virtual sink + `pw-loopback --delay`, set as default | S | 5 | needs-testing (latency reporting) |
| AU-02 | Adjustable lag / one ear ahead of the other | filter-chain builtin `delay` per channel | M | 4 | needs-testing |
| AU-03 | Left/right swap | `pw-loopback` with `audio.position` remap | S | 2 | needs-testing |
| AU-04 | One-ear audio / wandering balance | per-channel sink volume | S | 3 | yes |
| AU-05 | Chipmunk / demon pitch | filter-chain + LADSPA rubberband | M | 5 | needs-testing |
| AU-06 | Echo | filter-chain `copy` + `delay` + `mixer` | M | 4 | needs-testing |
| AU-07 | Volume random walk | `pactl set-sink-volume` loop | S | 3 | yes |
| AU-08 | Mute flicker ("bad Bluetooth") | `pactl set-sink-mute` bursts | S | 3 | yes |
| AU-09 | Event-sound theme swap | libcanberra sound theme via xsettings | M | 3 | needs-testing |
| AU-10 | Speech jammer (delayed own voice) | mic → `pw-loopback --delay 0.18` → headphones | M | 5 | needs-testing (mic passthrough) |
| AU-11 | Late narrator | espeak-ng / piper speaking the event log N s late | S | 5 | yes |
| AU-12 | mpv audio and subtitle desync | mpv JSON IPC `audio-delay`, `sub-delay`, `speed` | S | 4 | yes |
| AU-13 | Late click/key sounds | input events → delayed `pw-play` | M | 4 | needs-testing |
| TM-01 | Panel clock in the wrong timezone | xfconf `timezone` on clock plugin | S | 3 | yes |
| TM-02 | Panel clock format/mode scramble | xfconf `digital-time-format`, `mode` | S | 3 | yes |
| TM-03 | System timezone hopping | `timedatectl set-timezone` | S | 2 | yes |
| TM-04 | System clock offset | NTP off + `date -s`, bounded | S | 2 | needs-testing (side effects not undoable) |
| TM-05 | Clock runs 10 % fast/slow | `adjtimex --tick` | S | 2 | needs-testing (affects CLOCK_MONOTONIC) |
| TM-06 | Clock ticks backwards | bounded `clock_settime` loop | M | 4 | needs-testing (side effects not undoable) |
| TM-07 | Per-app time warp | libfaketime `LD_PRELOAD` | S | 3 | yes |
| NW-01 | Latency + jitter | netem `delay` on marked traffic | S | 3 | yes (VM) |
| NW-02 | Dial-up mode | netem `rate` (egress) + IFB or policer (ingress) | M | 4 | needs-testing |
| NW-03 | Packet loss / lag spikes | netem `loss`, toggled in bursts | S | 3 | yes (VM) |
| NW-04 | Reorder / duplicate / corrupt | netem `reorder` `duplicate` `corrupt` | S | 1 | yes (VM) |
| NW-05 | Fake offline flicker | nft `reject` for desktop uid | S | 4 | needs-testing |
| NW-06 | Slow DNS | netem band for port 53 | S | 3 | needs-testing |
| NW-07 | Stale / wrong DNS answers | local dnsmasq + `resolvectl` | M | 2 | needs-testing |
| NW-08 | Browser-only proxy (flipped images, late pages) | mitmproxy addon + CA in browser profile | L | 5 | needs-testing (CA + cache cleanup) |
| CB-01 | Paste gives the previous copy | clipboard owner-change watcher | S | 5 | yes |
| CB-02 | Copy arrives N seconds late | same watcher + timer | S | 4 | yes |
| CB-03 | Paste gives last highlighted text | CLIPBOARD := PRIMARY | S | 3 | needs-testing |
| CB-04 | Scrambled paste | same watcher + text transform | S | 4 | yes |
| CB-05 | Slow paste | own the selection, answer requests late | M | 3 | needs-testing |
| NT-01 | Fake status notifications | `notify-send` / D-Bus `Notify` | S | 4 | yes |
| NT-02 | Late notifications about past events | event log + delayed `notify-send` | S | 4 | yes |
| NT-03 | Notification echo (duplicates) | bus monitor + replay | M | 3 | needs-testing |
| NT-04 | Real notifications delayed/reordered | proxy owning `org.freedesktop.Notifications` | L | 3 | needs-testing |
| NT-05 | Sync progress bar that goes backwards | `Notify` with `replaces_id` + `value` hint | S | 4 | needs-testing (`value` hint support) |

## Effects

Shared shell context used below (define once in the daemon):

```sh
U=<desktop user>; DUID=$(id -u "$U")
asuser() { runuser -u "$U" -- env XDG_RUNTIME_DIR=/run/user/$DUID \
  DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$DUID/bus DISPLAY=:0 XAUTHORITY=/home/$U/.Xauthority "$@"; }
IF=$(ip -o route get 1.1.1.1 | awk '{for(i=1;i<=NF;i++) if($i=="dev") print $(i+1)}')
ORIG=$(asuser pactl get-default-sink)     # real output sink, saved before any audio effect
RUN=/run/troll; mkdir -p $RUN             # tmpfs: all state disappears on reboot
```

All `pactl`, `pw-*`, `wpctl`, `xfconf-query`, `notify-send`, `xclip` commands must run through `asuser` (or inside a user-session helper). All `tc`, `nft`, `date`, `adjtimex`, `timedatectl` commands run as root.

### AU-01 Global audio lag

- **Experience:** Every sound arrives 0.4 to 1.5 s after the picture. Videos are badly lip-synced; UI sounds trail the action.
- **Mechanism:** A virtual sink whose loopback to the real sink has a fixed delay; the virtual sink becomes the default. `pw-loopback -d/--delay` "Adds a delay, in seconds" (module option `target.delay.sec`, since PipeWire 0.3.60).
- **Enable:**
  ```sh
  BEFORE=$(pactl list short sink-inputs | cut -f1)        # collect BEFORE starting the loopback
  pw-loopback --name troll-lag --delay 0.7 \
    --capture-props='{ media.class = Audio/Sink node.name = troll_lag node.description = "Speakers" audio.position = [ FL FR ] }' \
    --playback-props='{ node.name = troll_lag.out target.object = "'"$ORIG"'" node.dont-reconnect = true stream.dont-remix = true audio.position = [ FL FR ] }' &
  echo $! > $XDG_RUNTIME_DIR/troll-au01.pid; sleep 0.5
  pactl set-default-sink troll_lag
  for i in $BEFORE; do pactl move-sink-input "$i" troll_lag; done
  ```
- **Undo:** `pactl set-default-sink "$ORIG"; for i in $(pactl list short sink-inputs | cut -f1); do pactl move-sink-input "$i" "$ORIG" 2>/dev/null; done; kill "$(cat $XDG_RUNTIME_DIR/troll-au01.pid)"`. The nodes vanish when the process exits, so a daemon crash also undoes it. To change the delay, restart the loopback with a new `--delay`.
- **Observe:** `pactl get-default-sink` prints `troll_lag`; `pw-link -l | grep troll_lag` shows links to `$ORIG`; `paplay /usr/share/sounds/freedesktop/stereo/bell.oga` is heard about 0.7 s after Enter; a video with a clapperboard shows the offset.
- **Privileges:** desktop user (session PipeWire). No root.
- **Works on:** X11: yes / Wayland: yes / container desktop: no (no audio device; partial only if an audio bridge to the viewer exists).
- **Effort:** S
- **Demo impact:** 5
- **Evidence:** docs: https://docs.pipewire.org/page_man_pw-loopback_1.html ; docs: https://docs.pipewire.org/page_module_loopback.html (virtual-sink example with `media.class = "Audio/Sink"`, `target.object`, `stream.dont-remix`). Not run.
- **Risks:** Unverified whether the loopback delay is reported upstream as latency. If it is, mpv/Firefox/Chromium will delay video to match and the lip-sync gag disappears (UI sounds still lag). Test first; AU-02 is the fallback because the builtin delay's reported `latency` "is 0 by default". `pactl move-sink-input` and `set-default-sink` are remembered by WirePlumber in `~/.local/state/wireplumber/`; the undo moves everything back, but save `pw-metadata -n default 0 default.configured.audio.sink` at enable if exact state restoration matters. Never move the loopback's own output stream into `troll_lag` (silence loop); that is why `BEFORE` is captured first.

### AU-02 Adjustable lag / one ear ahead of the other

- **Experience:** Left ear hears everything now, right ear hears it 30 to 300 ms later (sound seems to come from one side, then turns into an echo). With both channels equal it is AU-01 with a live-adjustable slider.
- **Mechanism:** Standalone `pipewire -c <conf>` client process running `libpipewire-module-filter-chain` with two builtin `delay` nodes (control `"Delay (s)"`, config `max-delay`).
- **Enable:** write `$XDG_RUNTIME_DIR/troll-fx.conf` and start it:
  ```
  context.properties = { log.level = 2 }
  context.spa-libs = { audio.convert.* = audioconvert/libspa-audioconvert  support.* = support/libspa-support }
  context.modules = [
    { name = libpipewire-module-rt flags = [ ifexists nofail ] }
    { name = libpipewire-module-protocol-native }
    { name = libpipewire-module-client-node }
    { name = libpipewire-module-adapter }
    { name = libpipewire-module-filter-chain
      args = {
        node.description = "Speakers"
        filter.graph = {
          nodes = [
            { type = builtin name = dL label = delay config = { "max-delay" = 5 } control = { "Delay (s)" = 0.0 } }
            { type = builtin name = dR label = delay config = { "max-delay" = 5 } control = { "Delay (s)" = 0.25 } }
          ]
          inputs  = [ "dL:In" "dR:In" ]
          outputs = [ "dL:Out" "dR:Out" ]
        }
        audio.channels = 2
        audio.position = [ FL FR ]
        capture.props  = { node.name = "troll_fx" media.class = Audio/Sink }
        playback.props = { node.name = "troll_fx.out" target.object = "REAL_SINK_NAME" node.dont-reconnect = true }
      }
    }
  ]
  ```
  `pipewire -c $XDG_RUNTIME_DIR/troll-fx.conf & echo $! > $XDG_RUNTIME_DIR/troll-fx.pid; pactl set-default-sink troll_fx` (move streams as in AU-01). Live change: `ID=$(pw-dump | jq '.[]|select(.info.props["node.name"]=="troll_fx")|.id'); pw-cli set-param $ID Props '{ params = [ "dR:Delay (s)" 0.6 ] }'`.
- **Undo:** `pactl set-default-sink "$ORIG"`, move streams back, `kill $(cat $XDG_RUNTIME_DIR/troll-fx.pid)`.
- **Observe:** `speaker-test -c 2 -t wav -l 1` ("Front Left" / "Front Right" voices) on headphones; `pw-dump | jq` shows the node; changing the control is audible within a second.
- **Privileges:** desktop user.
- **Works on:** X11: yes / Wayland: yes / container desktop: no.
- **Effort:** M
- **Demo impact:** 4 (5 as the lip-sync fallback)
- **Evidence:** docs: https://docs.pipewire.org/page_module_filter_chain.html (builtin `delay`: ports "In"/"Out", control "Delay (s)", config `max-delay`, `latency` 0 by default; port naming `<node>:<port>`; "Run with pipewire -c filter-chain.conf"). The `pw-cli set-param ... Props '{ params = [ ... ] }'` form is from a PipeWire issue surfaced by search (https://gitlab.freedesktop.org/pipewire/pipewire/-/issues/3833), page itself not readable. The minimal `context.*` skeleton is from memory of the stock `/usr/share/pipewire/filter-chain.conf`; copy that file on the VM instead of trusting mine. Not run.
- **Risks:** Per-ear effects need stereo headphones or a stereo PA; a mono room PA erases them. Runtime `set-param` syntax needs a 2-minute test. Changing delay live can click.

### AU-03 Left/right swap

- **Experience:** Stereo is mirrored: the left speaker test plays on the right. Subtle unless a stereo test or a game is on screen.
- **Mechanism:** `pw-loopback`; "Channels from the capture stream are copied, in order, to the channels of the output stream", so labelling the playback side `[ FR FL ]` swaps them.
- **Enable:** `pw-loopback --name troll-swap --capture-props='{ media.class = Audio/Sink node.name = troll_swap audio.position = [ FL FR ] }' --playback-props='{ node.name = troll_swap.out audio.position = [ FR FL ] target.object = "'"$ORIG"'" stream.dont-remix = true node.dont-reconnect = true }' & echo $! > $XDG_RUNTIME_DIR/troll-au03.pid; pactl set-default-sink troll_swap`
- **Undo:** `pactl set-default-sink "$ORIG"; kill $(cat $XDG_RUNTIME_DIR/troll-au03.pid)`
- **Observe:** `speaker-test -c 2 -t wav -l 1`: the voice saying "Front Left" comes from the right.
- **Privileges:** desktop user.
- **Works on:** X11: yes / Wayland: yes / container desktop: no.
- **Effort:** S
- **Demo impact:** 2
- **Evidence:** docs: https://docs.pipewire.org/page_module_loopback.html (in-order channel copy; `[ FL FR ]` → `[ RL RR ]` example with `stream.dont-remix`). Swap itself is my inference from that rule. Not run. PulseAudio-style alternative: `pactl load-module module-remap-sink sink_name=troll_swap master=$ORIG channels=2 master_channel_map=front-right,front-left channel_map=front-left,front-right remix=no` (module listed as supported: docs: https://docs.pipewire.org/page_man_pipewire-pulse-modules_7.html ; arguments from memory).
- **Risks:** Invisible on a mono PA. Combine into the AU-02 graph rather than stacking sinks.

### AU-04 One-ear audio / wandering balance

- **Experience:** Sound slides to the left ear, then the right, or one side goes silent.
- **Mechanism:** Per-channel volume on the real sink.
- **Enable:** `SAVED=$(pactl get-sink-volume "$ORIG")`; one ear: `pactl set-sink-volume "$ORIG" 100% 0%`; wander: loop `pactl set-sink-volume "$ORIG" ${L}% ${R}%` with L+R=100, step every 200 ms.
- **Undo:** stop the loop; `pactl set-sink-volume "$ORIG" <saved L%> <saved R%>` (parse the two percentages from `$SAVED`).
- **Observe:** `pactl get-sink-volume "$ORIG"` shows unequal `front-left` / `front-right`; the XFCE volume applet shows balance off-centre.
- **Privileges:** desktop user.
- **Works on:** X11: yes / Wayland: yes / container desktop: no.
- **Effort:** S
- **Demo impact:** 3
- **Evidence:** docs (not re-fetched): https://www.freedesktop.org/software/pulseaudio/pulseaudio.github.io/man/pactl.1.html (set-sink-volume accepts one value per channel). Not run.
- **Risks:** Not a mono sum: the silent channel's content is lost while active. Cap at 100 %.

### AU-05 Chipmunk / demon pitch

- **Experience:** All audio is pitched up 7 semitones (chipmunk) or down 5 (demon), tempo unchanged.
- **Mechanism:** filter-chain node `type = ladspa`, `plugin = "ladspa-rubberband"`, `label = "rubberband-r3-pitchshifter-mono"`, control `"Semitones"`. Package `rubberband-ladspa` (Debian trixie 3.3.0+dfsg-2, arm64 listed).
- **Enable:** `apt install rubberband-ladspa ladspa-sdk` once. Same conf skeleton as AU-02 with:
  ```
  nodes = [
    { type = ladspa name = pL plugin = "ladspa-rubberband" label = "rubberband-r3-pitchshifter-mono" control = { "Semitones" = 7 } }
    { type = ladspa name = pR plugin = "ladspa-rubberband" label = "rubberband-r3-pitchshifter-mono" control = { "Semitones" = 7 } }
  ]
  inputs  = [ "pL:Input" "pR:Input" ]
  outputs = [ "pL:Output" "pR:Output" ]
  ```
  Start with `pipewire -c`, then `pactl set-default-sink troll_fx`. Live: `pw-cli set-param $ID Props '{ params = [ "pL:Semitones" -5 "pR:Semitones" -5 ] }'`.
- **Undo:** `pactl set-default-sink "$ORIG"`; kill the `pipewire -c` process.
- **Observe:** `espeak-ng "testing one two"` or any video sounds obviously higher/lower; `analyseplugin ladspa-rubberband` lists labels and exact port names.
- **Privileges:** desktop user (root only for the one-time `apt install`).
- **Works on:** X11: yes / Wayland: yes / container desktop: no.
- **Effort:** M
- **Demo impact:** 5
- **Evidence:** docs: https://docs.pipewire.org/page_module_filter_chain.html (verbatim example: `type = ladspa`, `plugin = "ladspa-rubberband"`, `label = "rubberband-r3-pitchshifter-mono"`, `"Semitones" = -3`); docs: https://packages.debian.org/trixie/rubberband-ladspa (arm64). Port names `Input`/`Output` and any stereo label are from memory: confirm with `analyseplugin`. Not run.
- **Risks:** Adds its own latency (tens of ms) and CPU load inside a VM; try the lighter `rubberband-pitchshifter-mono` (R2 engine) if it crackles. True speed change (fast-forward chipmunk) is impossible on a live system stream; it is per-app only (AU-12 `speed`). Lighter alternatives: `swh-plugins`, `tap-plugins` (memory).

### AU-06 Echo

- **Experience:** Everything has a slap-back echo, like a stadium announcer.
- **Mechanism:** filter-chain builtins per channel: `copy` → (`delay` 0.35 s) → `mixer` with dry gain 1.0, wet gain 0.5. No feedback loop, so it cannot run away.
- **Enable:** AU-02 skeleton with (left channel shown; duplicate with `R`):
  ```
  nodes = [
    { type = builtin name = cL label = copy }
    { type = builtin name = eL label = delay config = { "max-delay" = 2 } control = { "Delay (s)" = 0.35 } }
    { type = builtin name = mL label = mixer control = { "Gain 1" = 1.0 "Gain 2" = 0.5 } }
  ]
  links = [
    { output = "cL:Out" input = "mL:In 1" }
    { output = "cL:Out" input = "eL:In" }
    { output = "eL:Out" input = "mL:In 2" }
  ]
  inputs = [ "cL:In" "cR:In" ]   outputs = [ "mL:Out" "mR:Out" ]
  ```
- **Undo:** `pactl set-default-sink "$ORIG"`; kill the `pipewire -c` process.
- **Observe:** a short click (`paplay bell.oga`) is heard twice, 0.35 s apart.
- **Privileges:** desktop user.
- **Works on:** X11: yes / Wayland: yes / container desktop: no.
- **Effort:** M
- **Demo impact:** 4
- **Evidence:** docs: https://docs.pipewire.org/page_module_filter_chain.html (builtins `copy` In/Out, `mixer` "In 1".."In 8" + "Gain 1".."Gain 8" + "Out", `delay`; link syntax `{ output = "mixer:Out" input = "enc:S" }`). Not run.
- **Risks:** The docs also list `Feedback`/`Feedforward` controls on `delay` for repeating echoes; these may not exist on Ubuntu 24.04's older PipeWire (version memory: 1.0.x), so the graph above avoids them. Do NOT build an echo by looping a sink's monitor back into the same sink at 100 %: unity feedback howls.

### AU-07 Volume random walk

- **Experience:** Volume drifts up and down by itself; the panel slider visibly moves.
- **Mechanism:** Bounded random walk on the real sink volume.
- **Enable:** `SAVED=$(pactl get-sink-volume "$ORIG" | grep -o '[0-9]*%' | head -1)`; loop every 0.4 s: `v=$(( v + RANDOM%15 - 7 )); clamp 25..90; pactl set-sink-volume "$ORIG" ${v}%`.
- **Undo:** stop loop; `pactl set-sink-volume "$ORIG" "$SAVED"`.
- **Observe:** `pactl get-sink-volume "$ORIG"` changes between calls; `pactl subscribe` prints `'change' on sink` events.
- **Privileges:** desktop user.
- **Works on:** X11: yes / Wayland: yes / container desktop: no.
- **Effort:** S
- **Demo impact:** 3
- **Evidence:** docs (not re-fetched): https://www.freedesktop.org/software/pulseaudio/pulseaudio.github.io/man/pactl.1.html . Not run.
- **Risks:** Hard-clamp to ≤ 90 % so the room PA is never blasted. The volunteer may fight it via the slider; the walk should start from the current value each step.

### AU-08 Mute flicker

- **Experience:** Audio cuts out in short stutters, like a failing Bluetooth headset.
- **Mechanism:** Timed mute bursts.
- **Enable:** `SAVED=$(pactl get-sink-mute "$ORIG")`; loop: `pactl set-sink-mute "$ORIG" 1; sleep 0.15; pactl set-sink-mute "$ORIG" 0; sleep $(random 0.3..2)`.
- **Undo:** stop loop; `pactl set-sink-mute "$ORIG" 0` (or `1` if `$SAVED` was `Mute: yes`).
- **Observe:** `pactl subscribe` shows sink change events; audible gaps in `speaker-test -t sine -f 440`.
- **Privileges:** desktop user.
- **Works on:** X11: yes / Wayland: yes / container desktop: no.
- **Effort:** S
- **Demo impact:** 3
- **Evidence:** docs (not re-fetched): https://www.freedesktop.org/software/pulseaudio/pulseaudio.github.io/man/pactl.1.html . Not run.
- **Risks:** If the loop is killed mid-burst the sink stays muted: the undo must always write the saved state, including from the crash handler.

### AU-09 Event-sound theme swap

- **Experience:** Every button press, menu and dialog in GTK3 apps plays an absurd sound (quack, sad trombone).
- **Mechanism:** libcanberra GTK module reads xsettings `Net/EnableEventSounds`, `Net/EnableInputFeedbackSounds`, `Net/SoundThemeName`. We ship our own theme directory and point XFCE at it.
- **Enable:** create `~/.local/share/sounds/troll/index.theme` (`[Sound Theme]`, `Name=troll`, `Inherits=freedesktop`, `Directories=stereo`) plus `stereo/button-pressed.oga`, `bell.oga`, `dialog-warning.oga`...; save the three old values; `xfconf-query -c xsettings -p /Net/SoundThemeName -s troll; xfconf-query -c xsettings -p /Net/EnableEventSounds -s true; xfconf-query -c xsettings -p /Net/EnableInputFeedbackSounds -s true`.
- **Undo:** write the three saved values back with `xfconf-query -s`; `rm -r ~/.local/share/sounds/troll`.
- **Observe:** `canberra-gtk-play -i bell` plays our file; clicking a GTK3 button makes a sound.
- **Privileges:** desktop user (root once for `apt install libcanberra-gtk3-module sound-theme-freedesktop`).
- **Works on:** X11: yes / Wayland: partial (needs an xsettings provider) / container desktop: no (no audio).
- **Effort:** M
- **Demo impact:** 3
- **Evidence:** memory only (freedesktop sound theme spec + libcanberra behaviour); no page fetched. Needs testing.
- **Risks:** xfconf writes persist on disk: the saved values must be journalled to survive a daemon crash. Only apps started after the change (and GTK3, not GTK4/Qt/Electron) honour it. If it does not fire, fall back to AU-13 (daemon plays the sounds itself).

### AU-10 Speech jammer

- **Experience:** The volunteer wears headphones and hears their own voice about 200 ms late; fluent speech collapses into stammering while reading a sentence aloud.
- **Mechanism:** Delayed loopback from the default source (microphone) to the headphone sink.
- **Enable:** `pw-loopback --name troll-daf --delay 0.18 --latency 20 --playback-props='{ node.name = troll_daf.out target.object = "'"$ORIG"'" }' & echo $! > $XDG_RUNTIME_DIR/troll-daf.pid` (capture side defaults to the default source). PulseAudio-style: `MOD=$(pactl load-module module-loopback latency_msec=200)`.
- **Undo:** `kill $(cat $XDG_RUNTIME_DIR/troll-daf.pid)` (or `pactl unload-module $MOD`).
- **Observe:** `pactl list short sources` shows a non-monitor input source; `pw-link -l | grep troll-daf`; tap the mic and hear the tap late.
- **Privileges:** desktop user in the guest; on the Mac, microphone permission for the VM app and an input-capable emulated sound card.
- **Works on:** X11: yes / Wayland: yes / container desktop: no.
- **Effort:** M (almost all of it is getting a microphone into the VM)
- **Demo impact:** 5
- **Evidence:** docs: https://docs.pipewire.org/page_man_pw-loopback_1.html (`--delay` seconds, `--latency` ms); docs: https://docs.pipewire.org/page_pulse_module_loopback.html (`latency_msec`: "latency in ms", semantics not documented). UTM microphone support for a QEMU Linux guest is NOT confirmed: docs: https://docs.getutm.app/settings-qemu/devices/sound/ only says "The hardware sound device to emulate" and that host audio routing is work in progress. Not run.
- **Risks:** Headphones are mandatory (speakers cause feedback howl). VM audio round trip adds unknown latency; target a total of 150 to 250 ms and calibrate by ear. Fallback that avoids mic passthrough entirely: run the jammer on a phone/laptop outside the VM (but that is outside our "in-guest" story).

### AU-11 Late narrator

- **Experience:** A calm voice announces what happened several seconds ago: "You opened the terminal. Eight seconds ago." "Someone in row three swapped your mouse buttons. Twelve seconds ago."
- **Mechanism:** The daemon's own event log (effect toggles, audience actions, focus changes) queued with a delay into `espeak-ng` (or piper for a natural voice).
- **Enable:** `apt install espeak-ng`; per event: `(sleep 8; espeak-ng -v en-gb -s 150 "You switched to Firefox. Eight seconds ago.") &`. Focus events: `xprop -root -spy _NET_ACTIVE_WINDOW`. Better voice: `pip install piper-tts`, then `echo "text" | piper --model en_GB-alan-medium.onnx --output-raw | pw-play --rate 22050 --channels 1 --format s16 -` (piper flags from memory).
- **Undo:** stop the queue (`pkill -u $U espeak-ng`); nothing persists.
- **Observe:** audible; `pactl list short sink-inputs` shows an `espeak-ng` stream while it speaks.
- **Privileges:** desktop user.
- **Works on:** X11: yes / Wayland: partial (speech yes; focus tracking needs a compositor-specific source) / container desktop: no (no audio) unless audio is bridged.
- **Effort:** S (espeak-ng) / M (piper)
- **Demo impact:** 5
- **Evidence:** docs (not re-fetched): https://github.com/espeak-ng/espeak-ng/blob/master/src/espeak-ng.1.ronn ; docs (not re-fetched): https://github.com/OHF-Voice/piper1-gpl . Not run.
- **Risks:** If AU-01 is on, the narrator is delayed further; send it straight to the real sink (`PULSE_SINK=$ORIG espeak-ng ...`) for predictable timing. Queue length must be capped or it talks for minutes after the round ends.

### AU-12 mpv audio and subtitle desync

- **Experience:** In the video player only: voices 800 ms late, subtitles 3 s late, or the film at 1.3x with chipmunk voices.
- **Mechanism:** mpv JSON IPC socket.
- **Enable:** start mpv with `--input-ipc-server=/tmp/mpv.sock`; then `echo '{ "command": ["set_property", "audio-delay", 0.8] }' | socat - /tmp/mpv.sock`; `{ "command": ["set_property", "sub-delay", 3] }`; `{ "command": ["set_property", "audio-pitch-correction", false] }` + `{ "command": ["set_property", "speed", 1.3] }`.
- **Undo:** set `audio-delay` 0, `sub-delay` 0, `speed` 1, `audio-pitch-correction` true through the same socket.
- **Observe:** `echo '{ "command": ["get_property", "audio-delay"] }' | socat - /tmp/mpv.sock` returns the value; mpv's OSD shows "A-V delay".
- **Privileges:** desktop user.
- **Works on:** X11: yes / Wayland: yes / container desktop: partial (subtitle and speed yes, audio no).
- **Effort:** S
- **Demo impact:** 4
- **Evidence:** docs (not re-fetched): https://mpv.io/manual/stable/#json-ipc and https://mpv.io/manual/stable/#options-audio-delay . Not run.
- **Risks:** Only works if we control how mpv is launched (desktop entry or wrapper with the IPC flag). Precise and immune to the latency-compensation question in AU-01.

### AU-13 Late click and key sounds

- **Experience:** Every key press makes a typewriter clack 400 ms after the key, every click a late "pop". Typing sounds like an echo of itself.
- **Mechanism:** Input event stream (from the input-devices track: evdev or `xinput test-xi2 --root`) → timer → `pw-play --target "$ORIG" click.wav`.
- **Enable:** helper process: on each event `(sleep 0.4; pw-play --target "$ORIG" /opt/troll/sounds/clack.wav) &`.
- **Undo:** kill the helper; nothing persists.
- **Observe:** audible; `pactl list short sink-inputs` shows short-lived `pw-play` streams.
- **Privileges:** desktop user for audio; root or `input` group if reading evdev.
- **Works on:** X11: yes / Wayland: partial (evdev source only) / container desktop: no (no audio).
- **Effort:** M
- **Demo impact:** 4
- **Evidence:** docs (not re-fetched): https://docs.pipewire.org/page_man_pw-cat_1.html (`pw-play`, `--target`). Not run.
- **Risks:** Depends on another track's event feed. Fast typing spawns many processes: rate-limit to about 15 sounds per second.

### TM-01 Panel clock in the wrong timezone

- **Experience:** The XFCE panel clock shows the time on Kiritimati (UTC+14) or hops zones every 20 s. The real system time is untouched.
- **Mechanism:** The clock plugin has its own `timezone` string property (empty = local time), stored in xfconf under the plugin's path.
- **Enable:** `P=$(xfconf-query -c xfce4-panel -l -v | awk '$2=="clock"{print $1; exit}')` (gives `/plugins/plugin-N`); `OLD=$(xfconf-query -c xfce4-panel -p $P/timezone 2>/dev/null || echo __unset__)`; `xfconf-query -c xfce4-panel -p $P/timezone -n -t string -s "Pacific/Kiritimati"`.
- **Undo:** if `OLD=__unset__`: `xfconf-query -c xfce4-panel -p $P/timezone -r`; else `xfconf-query -c xfce4-panel -p $P/timezone -s "$OLD"`.
- **Observe:** panel clock differs from `date` in a terminal; `xfconf-query -c xfce4-panel -p $P/timezone` returns the zone.
- **Privileges:** desktop user (xfconf-query must reach the user's xfconfd; do not run as root).
- **Works on:** X11: yes / Wayland: yes (XFCE 4.20 panel) / container desktop: yes.
- **Effort:** S
- **Demo impact:** 3
- **Evidence:** docs: https://gitlab.xfce.org/xfce/xfce4-panel/-/raw/master/plugins/clock/clock-time.c (single GObject property `timezone`, default ""); docs: https://docs.xfce.org/xfce/xfce4-panel/clock ; forum threads for the `/plugins/plugin-N/...` xfconf path (https://forum.xfce.org/viewtopic.php?id=12431). That the property is bound live to xfconf under that exact name is inference. Not run.
- **Risks:** xfconf persists to disk, so journal the old value for crash recovery. If the panel does not update live, `xfce4-panel -r` restarts it (visible flicker).

### TM-02 Panel clock format and mode scramble

- **Experience:** The clock shows seconds:minutes:hours, or Unix epoch seconds, or turns into a binary-dot clock or a fuzzy clock ("quarter past nine-ish").
- **Mechanism:** xfconf properties `digital-time-format` (strftime string) and `mode` on the clock plugin.
- **Enable:** save old values, then `xfconf-query -c xfce4-panel -p $P/digital-time-format -n -t string -s "%S:%M:%H"` (or `"%s"`); mode: `xfconf-query -c xfce4-panel -p $P/mode -n -t uint -s 1` (binary) or `3` (fuzzy).
- **Undo:** write back saved values (or `-r` to reset a property that did not exist).
- **Observe:** panel shows the new format; `xfconf-query -c xfce4-panel -lv | grep "$P"` lists the values.
- **Privileges:** desktop user.
- **Works on:** X11: yes / Wayland: yes / container desktop: yes.
- **Effort:** S
- **Demo impact:** 3
- **Evidence:** forum listings of clock properties incl. `digital-time-format`, `digital-layout`, `mode` (https://forum.xfce.org/viewtopic.php?id=16587, via search); docs: https://docs.xfce.org/xfce/xfce4-panel/clock . Older panels (≤ 4.16) use `digital-format` instead. Mode numbers (0 analog, 1 binary, 2 digital, 3 fuzzy, 4 LCD) are from memory. Not run.
- **Risks:** Same xfconf persistence note as TM-01. Use `%H:%M:%S` here to make TM-04/05/06 visible.

### TM-03 System timezone hopping

- **Experience:** `date`, file managers and new apps report a different local time every 30 s; UTC is unchanged.
- **Mechanism:** `timedatectl set-timezone` changes the `/etc/localtime` symlink.
- **Enable:** `OLDTZ=$(timedatectl show -p Timezone --value); timedatectl set-timezone Pacific/Kiritimati`
- **Undo:** `timedatectl set-timezone "$OLDTZ"`
- **Observe:** `date` and `readlink /etc/localtime` change; `date -u` does not.
- **Privileges:** root.
- **Works on:** X11: yes / Wayland: yes / container desktop: partial (no `timedatectl` without systemd; use `ln -sfn /usr/share/zoneinfo/<Zone> /etc/localtime` after saving `readlink /etc/localtime`; this is container-local).
- **Effort:** S
- **Demo impact:** 2
- **Evidence:** docs: https://www.freedesktop.org/software/systemd/man/latest/timedatectl.html (set-timezone changes the `/etc/localtime` symlink; touches the RTC only if the RTC is in local time). `show -p Timezone --value` property name from memory. Not run.
- **Risks:** Safe for TLS and the control channel (UTC untouched). Running apps may cache the old zone; the panel clock code does not monitor `/etc/localtime` (docs: clock-time.c), so for the panel use TM-01.

### TM-04 System clock offset (bounded)

- **Experience:** The whole system is a few minutes ahead or behind; `date`, file timestamps and the panel agree with each other but not with reality.
- **Mechanism:** Disable NTP, record an anchor against `CLOCK_MONOTONIC_RAW`, step `CLOCK_REALTIME`.
- **Enable:**
  ```sh
  NTP_WAS=$(timedatectl show -p NTP --value); timedatectl set-ntp false
  python3 -c 'import time,json; json.dump({"real":time.clock_gettime(time.CLOCK_REALTIME),"raw":time.clock_gettime(time.CLOCK_MONOTONIC_RAW)},open("/run/troll/clock.json","w"))'
  date -s "@$(( $(date +%s) + 120 ))"        # +2 min; daemon refuses |offset| > 300 s
  ```
- **Undo:**
  ```sh
  python3 -c 'import time,json; a=json.load(open("/run/troll/clock.json")); time.clock_settime(time.CLOCK_REALTIME, a["real"]+time.clock_gettime(time.CLOCK_MONOTONIC_RAW)-a["raw"])'
  [ "$NTP_WAS" = yes ] && timedatectl set-ntp true && systemctl restart systemd-timesyncd   # chrony: chronyc makestep
  ```
- **Observe:** `date` vs a phone; after undo `timedatectl timesync-status` shows a fresh sync and a small offset; `timedatectl show -p NTPSynchronized --value` returns `yes`.
- **Privileges:** root (CAP_SYS_TIME).
- **Works on:** X11: yes / Wayland: yes / container desktop: no (CLOCK_REALTIME is the shared host kernel's; `SYS_TIME` is not granted by default and granting it would change the Docker VM's clock for every container, which is outside our guest).
- **Effort:** S
- **Demo impact:** 2 (nobody notices 2 minutes unless told)
- **Evidence:** docs: https://www.freedesktop.org/software/systemd/man/latest/timedatectl.html (`set-ntp`; `set-time` "will also update the RTC time accordingly", which is why this uses `date -s` instead and leaves the RTC alone); docs: https://man7.org/linux/man-pages/man7/time_namespaces.7.html ("time namespaces do not virtualize the CLOCK_REALTIME clock"); docs: https://docs.docker.com/engine/containers/run/ (SYS_TIME not in the default capability set). timesyncd snapping back immediately if NTP stays on: memory. Not run.
- **Risks:** Side effects are not undoable: files and logs written during the skew keep wrong timestamps, cookies/sessions may expire, `make` and `apt` complain about future/past times. An established WebSocket/TLS connection survives a clock step; a reconnect during a large skew can fail certificate validation. See Pitfalls for the envelope.

### TM-05 Clock runs 10 % fast or slow

- **Experience:** A minute on screen lasts 54 or 66 real seconds; side by side with a phone stopwatch the drift is obvious after 30 s.
- **Mechanism:** Kernel tick length via `adjtimex --tick` (range 9000 to 11000 for USER_HZ=100, each unit ≈ 100 ppm, so ±10 %).
- **Enable:** NTP off and anchor as in TM-04; `adjtimex --print > $RUN/adjtimex.saved; adjtimex --tick 11000` (fast) or `--tick 9000` (slow). Daemon auto-stops when accumulated skew reaches the envelope (≈ 6 s per minute).
- **Undo:** `adjtimex --tick 10000 --frequency <saved frequency>`; then the TM-04 undo to remove the accumulated offset.
- **Observe:** `adjtimex --print | grep tick`; `while sleep 10; do date +%T.%N; done` compared with a phone.
- **Privileges:** root (CAP_SYS_TIME).
- **Works on:** X11: yes / Wayland: yes / container desktop: no (same reason as TM-04).
- **Effort:** S
- **Demo impact:** 2
- **Evidence:** docs: https://manpages.debian.org/trixie/adjtimex/adjtimex.8.en.html (`--tick`: "number of microseconds that should be added to the system time for each kernel tick interrupt"; range 900000/USER_HZ to 1100000/USER_HZ; ~100 ppm per unit). Not run.
- **Risks:** This also speeds/slows `CLOCK_MONOTONIC`, so every timer, animation and timeout in the guest shifts by 10 %, including the daemon's own heartbeat interval (harmless at 10 %) and PipeWire's clock matching against the host-driven sound card (possible glitches: memory, untested). The Debian `adjtimex` package may install a boot-time service applying saved values (memory): disable it or call adjtimex(2) directly so nothing persists.

### TM-06 Clock ticks backwards

- **Experience:** With seconds shown (TM-02 `%H:%M:%S`), the panel clock counts down: 14:03:27, :26, :25...
- **Mechanism:** Once per second set `CLOCK_REALTIME` to `start − elapsed`. Skew grows 2 s per real second, so 60 s of effect = 2 min of skew, then auto-stop and restore.
- **Enable:** NTP off + anchor as TM-04, then:
  ```python
  import time
  t0 = time.clock_gettime(time.CLOCK_REALTIME); r0 = time.clock_gettime(time.CLOCK_MONOTONIC_RAW)
  while (e := time.clock_gettime(time.CLOCK_MONOTONIC_RAW) - r0) < 60:   # hard stop at 60 s
      time.clock_settime(time.CLOCK_REALTIME, t0 - e); time.sleep(1)
  ```
- **Undo:** stop the loop, then the TM-04 undo (true time = anchor + elapsed RAW; re-enable NTP).
- **Observe:** `watch -n1 date` counts down; panel seconds decrease.
- **Privileges:** root (CAP_SYS_TIME).
- **Works on:** X11: yes / Wayland: yes / container desktop: no.
- **Effort:** M
- **Demo impact:** 4
- **Evidence:** docs (not re-fetched): https://man7.org/linux/man-pages/man2/clock_gettime.2.html (CLOCK_MONOTONIC_RAW is not subject to NTP adjustments; clock_settime needs CAP_SYS_TIME). Not run.
- **Risks:** Same non-undoable side effects as TM-04, plus a clock-change wake-up every second for systemd and cron. Needs a rehearsal to see whether the panel repaints each second. A zero-risk variant is a clock overlay window drawn by us (display track).

### TM-07 Per-app time warp

- **Experience:** One app lives in another time: a terminal where `date` says 1999, or an `xclock` whose hands race at 30x.
- **Mechanism:** libfaketime via `LD_PRELOAD`; `FAKETIME` accepts `+2h`, `-15d`, `@2020-12-24 20:30:00`, and a speed suffix such as `+0 x30` (an offset is required before `x`).
- **Enable:** `apt install faketime`; `faketime -f '+0 x30' xclock -update 1 &`; `faketime -f '-25y' xterm &`. Live control: `FAKETIME_TIMESTAMP_FILE=$RUN/ft FAKETIME_NO_CACHE=1 LD_PRELOAD=libfaketime.so.1 xterm`, then rewrite `$RUN/ft`.
- **Undo:** close the app, or write `+0` into the timestamp file (the app returns to real time without restarting).
- **Observe:** `date` inside the faked terminal vs outside; `xclock` second hand jumps.
- **Privileges:** desktop user.
- **Works on:** X11: yes / Wayland: yes / container desktop: yes.
- **Effort:** S
- **Demo impact:** 3
- **Evidence:** docs: https://github.com/wolfcw/libfaketime (formats, `x` multiplier, `FAKETIME_TIMESTAMP_FILE`, `FAKETIME_NO_CACHE=1`, 10 s default cache; static binaries, setuid programs and Go are not affected; `FAKETIME_DONT_FAKE_MONOTONIC=1` for runtimes that hang). Debian library path and package name from memory. Not run.
- **Risks:** Do not wrap a browser: sandboxing and TLS make it unreliable. `xfce4-terminal` reuses a running server process, so launch `xterm` or `xfce4-terminal --disable-server`.

### NW-01 Latency and jitter

- **Experience:** Every page load, search and click on the web takes an extra second or two, unevenly.
- **Mechanism:** One netem qdisc on band 3 of a `prio` root; only packets marked by nft (`meta skuid` = desktop user) are steered there. See the scaffold under "Recommended implementation approach".
- **Enable:** (scaffold installed) `tc qdisc change dev $IF parent 1:3 handle 30: netem delay 800ms 300ms distribution normal`
- **Undo:** `tc qdisc change dev $IF parent 1:3 handle 30: netem delay 0ms`; full teardown: `tc qdisc del dev $IF root; nft delete table inet troll`.
- **Observe:** as the desktop user `ping -c 3 1.1.1.1` shows ≈ +800 ms RTT while `sudo ping -c 3 1.1.1.1` (root) does not; `tc -s qdisc show dev $IF` shows packet counters rising on `30:`.
- **Privileges:** root (CAP_NET_ADMIN).
- **Works on:** X11: yes / Wayland: yes / container desktop: partial (needs `--cap-add NET_ADMIN` and `sch_netem`/`sch_prio` in the host VM kernel; shapes only the container's own veth).
- **Effort:** S
- **Demo impact:** 3
- **Evidence:** docs: https://man7.org/linux/man-pages/man8/tc-netem.8.html (option grammar; `prio` + netem + filter example); docs: https://man7.org/linux/man-pages/man8/iptables-extensions.8.html (owner match valid in OUTPUT/POSTROUTING, the same idea as nft `meta skuid`); docs: https://docs.docker.com/engine/containers/run/ (NET_ADMIN not default); LinuxKit reference config https://raw.githubusercontent.com/linuxkit/linuxkit/master/kernel/6.6.x/config-aarch64 has `CONFIG_NET_SCH_NETEM=m`, `CONFIG_NET_SCH_PRIO=m`, `CONFIG_NET_CLS_FW=y`, `CONFIG_NF_TABLES=y` (Docker Desktop's own kernel build is not verified). Not run.
- **Risks:** Egress only: requests and ACKs are delayed, which is enough to feel slow. Always pass the full parameter set on `tc qdisc change` (compose one netem line from all active NW effects). Ubuntu may need `linux-modules-extra-$(uname -r)` for `sch_netem` (search evidence, not confirmed for 24.04).

### NW-02 Dial-up mode

- **Experience:** Images paint line by line, videos buffer forever.
- **Mechanism:** Uploads: netem `rate` on the marked band. Downloads: ingress redirect to an `ifb` device with netem/tbf, or an ingress policer, with the control server exempted by source address.
- **Enable:** egress: add `rate 64kbit` to the composed netem line. Ingress (VM):
  ```sh
  modprobe ifb numifbs=1; ip link set ifb0 up
  tc qdisc add dev $IF handle ffff: ingress
  tc filter add dev $IF parent ffff: protocol ip prio 1 u32 match ip src $CTRL_IP/32 action pass
  tc filter add dev $IF parent ffff: protocol all prio 2 u32 match u32 0 0 action mirred egress redirect dev ifb0
  tc qdisc add dev ifb0 root netem rate 256kbit
  ```
- **Undo:** `tc qdisc del dev $IF ingress; tc qdisc del dev ifb0 root; ip link del ifb0`; remove `rate` from the netem line.
- **Observe:** `curl -o /dev/null https://speed.cloudflare.com/__down?bytes=5000000` as the desktop user reports ≈ 30 kB/s; `tc -s qdisc show dev ifb0`.
- **Privileges:** root.
- **Works on:** X11: yes / Wayland: yes / container desktop: partial (egress only; LinuxKit reference config has `# CONFIG_IFB is not set`).
- **Effort:** M
- **Demo impact:** 4
- **Evidence:** docs: https://man7.org/linux/man-pages/man8/tc-netem.8.html (`rate RATE`, example `netem rate 5kbit 20 100 5`). IFB/mirred recipe from memory. Not run.
- **Risks:** Ingress cannot match by uid, so it slows root's downloads too (apt, the daemon's own HTTP) except the exempted control server address. Force the control WebSocket to IPv4 or add the matching `protocol ipv6` exemption.

### NW-03 Packet loss and lag spikes

- **Experience:** The web freezes for three seconds every so often, then catches up; video calls and streams stutter.
- **Mechanism:** netem `loss`; spikes are the daemon flipping the band to `loss 100%` (or `delay 3000ms`) for a few seconds.
- **Enable:** steady: `tc qdisc change dev $IF parent 1:3 handle 30: netem loss 8% 25%`; spike loop: `... netem loss 100%; sleep 3; ... netem delay 0ms; sleep $((10+RANDOM%20))`.
- **Undo:** stop loop; `tc qdisc change dev $IF parent 1:3 handle 30: netem delay 0ms`.
- **Observe:** `ping -c 50 -i 0.2 1.1.1.1` as the desktop user reports loss; root's ping does not.
- **Privileges:** root.
- **Works on:** X11: yes / Wayland: yes / container desktop: partial (as NW-01).
- **Effort:** S
- **Demo impact:** 3
- **Evidence:** docs: https://man7.org/linux/man-pages/man8/tc-netem.8.html (`loss random PERCENT [CORRELATION]`). Not run.
- **Risks:** Above ≈ 15 % steady loss browsers time out; use bursts. A spike killed mid-way leaves 100 % loss for the desktop user: the dead-man switch must reset the band.

### NW-04 Reorder, duplicate, corrupt

- **Experience:** Mostly invisible: TCP hides it, the user just sees slowness. Worth including for the toggle count, not the laughs.
- **Mechanism:** netem `reorder 25% 50%` (needs a delay), `duplicate 5%`, `corrupt 1%`.
- **Enable:** add to the composed line, e.g. `netem delay 50ms reorder 25% 50% duplicate 5% corrupt 1%`.
- **Undo:** recompose without them.
- **Observe:** `ping` as the desktop user prints `(DUP!)`; `tc -s qdisc show dev $IF`; `nstat | grep -i -e retrans -e reorder`.
- **Privileges:** root.
- **Works on:** X11: yes / Wayland: yes / container desktop: partial (as NW-01).
- **Effort:** S
- **Demo impact:** 1
- **Evidence:** docs: https://man7.org/linux/man-pages/man8/tc-netem.8.html (examples `duplicate 1%`, `delay 10ms reorder 25% 50%`). Not run.
- **Risks:** None beyond NW-01. Corruption only affects the guest's own outgoing packets; receivers drop them on checksum.

### NW-05 Fake offline flicker

- **Experience:** The browser says there is no internet for five seconds, then it is back, then gone again, while the audience controls keep working.
- **Mechanism:** nft `reject` for the desktop user's outgoing packets on the real interface; root traffic (the daemon) is untouched.
- **Enable:** `nft add rule inet troll out oifname "$IF" meta skuid $DUID reject comment "offline"` (table/chain from the scaffold).
- **Undo:** `H=$(nft -a list chain inet troll out | awk '/offline/{print $NF}'); nft delete rule inet troll out handle $H`
- **Observe:** `curl -m 3 https://example.com` fails as the desktop user and succeeds as root.
- **Privileges:** root.
- **Works on:** X11: yes / Wayland: yes / container desktop: partial (NET_ADMIN + nf_tables in the VM kernel).
- **Effort:** S
- **Demo impact:** 4
- **Evidence:** docs (not re-fetched): https://wiki.nftables.org/wiki-nftables/index.php/Matching_packet_metainformation (`meta skuid`, `oifname`). Not run.
- **Risks:** Any helper that runs as the desktop user must talk to the root daemon over a local unix socket or loopback (the rule only matches `$IF`), never directly to the control server. Existing connections stall rather than close, so some pages hang instead of erroring.

### NW-06 Slow DNS

- **Experience:** Every first visit to a site hangs for three seconds on "Resolving host...", then loads at full speed.
- **Mechanism:** Second mark and band for port 53 with a large netem delay.
- **Enable:** `nft add rule inet troll out oifname "$IF" meta l4proto { tcp, udp } th dport 53 meta mark set 0x67 comment "dns"; tc filter add dev $IF parent 1: protocol all prio 2 handle 0x67 fw flowid 1:2; tc qdisc add dev $IF parent 1:2 handle 20: netem delay 3000ms`
- **Undo:** `tc qdisc del dev $IF parent 1:2 handle 20:; tc filter del dev $IF parent 1: prio 2`; delete the nft rule by handle (as NW-05).
- **Observe:** `time getent hosts some-new-name.example` takes ≈ 3 s the first time; `resolvectl statistics` or a second lookup is instant (cache).
- **Privileges:** root.
- **Works on:** X11: yes / Wayland: yes / container desktop: partial (as NW-01).
- **Effort:** S
- **Demo impact:** 3
- **Evidence:** docs: https://man7.org/linux/man-pages/man8/tc-netem.8.html . Rule syntax from memory. Not run.
- **Risks:** The daemon's own DNS lookups are delayed too: resolve the control server once at start and reconnect by cached IP. Browsers using DNS-over-HTTPS bypass this. Above ≈ 4 s, resolvers retry and time out.

### NW-07 Stale or wrong DNS answers

- **Experience:** A chosen hostname resolves to a different (in-guest) page, or names keep resolving to yesterday's address.
- **Mechanism:** Local `dnsmasq` on 127.0.0.1:5353 with `--address=/name/ip` overrides, pointed to by systemd-resolved.
- **Enable:** `dnsmasq --keep-in-foreground --port=5353 --listen-address=127.0.0.1 --bind-interfaces --no-resolv --server=<current upstream> --address=/example.com/127.0.0.1 --pid-file=$RUN/dnsmasq.pid &`; `resolvectl dns $IF 127.0.0.1:5353; resolvectl domain $IF '~.'`
- **Undo:** `resolvectl revert $IF; kill $(cat $RUN/dnsmasq.pid)`
- **Observe:** `resolvectl query example.com` returns the override; `resolvectl status $IF` shows the DNS server.
- **Privileges:** root.
- **Works on:** X11: yes / Wayland: yes / container desktop: partial (no systemd-resolved; would require rewriting `/etc/resolv.conf`, which Docker manages).
- **Effort:** M
- **Demo impact:** 2
- **Evidence:** docs (not re-fetched): https://thekelleys.org.uk/dnsmasq/docs/dnsmasq-man.html and https://www.freedesktop.org/software/systemd/man/latest/resolvectl.html (`dns`, `domain`, `revert`). `IP:port` in `resolvectl dns` from memory. Not run.
- **Risks:** HTTPS makes this a certificate-error generator, not a gag: only plain-HTTP names redirect cleanly. Debian 13 does not use systemd-resolved by default (memory), so the undo there means restoring `/etc/resolv.conf` under NetworkManager. dnsmasq has no "answer slowly" option; use NW-06 for slowness. Low priority.

### NW-08 Browser-only proxy

- **Experience:** In the browser only: every image upside down, pages arriving 2 s late, or yesterday's cached copy of a page.
- **Mechanism:** `mitmdump` on 127.0.0.1:8080 with a Python addon; the browser is launched with `--proxy-server` and trusts the mitmproxy CA. The daemon never uses the proxy, so the control channel is exempt by construction.
- **Enable:** `apt install mitmproxy libnss3-tools`; `mitmdump --listen-host 127.0.0.1 -p 8080 -s /opt/troll/mitm_addon.py &`; trust the CA for Chromium: `certutil -d sql:$HOME/.pki/nssdb -A -t "C,," -n troll-mitm -i ~/.mitmproxy/mitmproxy-ca-cert.pem`; launch `chromium --user-data-dir=$XDG_RUNTIME_DIR/troll-chrome --proxy-server=http://127.0.0.1:8080`. Addon sketch:
  ```python
  import asyncio, io
  from PIL import Image
  FLAGS = {"delay": 0.0, "flip": False}          # updated by the daemon over a local socket
  async def response(flow):
      if FLAGS["delay"]: await asyncio.sleep(FLAGS["delay"])
      ct = flow.response.headers.get("content-type", "")
      if FLAGS["flip"] and ct.startswith("image/") and "svg" not in ct:
          try:
              im = Image.open(io.BytesIO(flow.response.content)); out = io.BytesIO()
              im.transpose(Image.ROTATE_180).save(out, format=im.format or "PNG"); flow.response.content = out.getvalue()
          except Exception: pass
  ```
- **Undo:** set flags off (instant); teardown: close that browser, kill `mitmdump`, `certutil -d sql:$HOME/.pki/nssdb -D -n troll-mitm`, `rm -r $XDG_RUNTIME_DIR/troll-chrome ~/.mitmproxy`.
- **Observe:** `curl --proxy 127.0.0.1:8080 --cacert ~/.mitmproxy/mitmproxy-ca-cert.pem https://example.com/` succeeds and appears in the mitmdump log; images in the proxied browser are rotated.
- **Privileges:** desktop user (root once for packages).
- **Works on:** X11: yes / Wayland: yes / container desktop: yes.
- **Effort:** L
- **Demo impact:** 5
- **Evidence:** docs: https://docs.mitmproxy.org/stable/concepts/certificates/ (CA files in `~/.mitmproxy`, `mitmproxy-ca-cert.pem`; the curl command above; pinned apps reject it). `certutil` NSS commands and the addon API shape from memory. Not run.
- **Risks:** Installing a CA is exactly the kind of persistence we promised to avoid: it must live only in a throwaway browser profile/NSS db and be deleted at teardown. Flipped images stay in that profile's cache until it is deleted. Worth it only after the cheap effects are done; a browser extension (browser track) flips images with CSS in minutes.

### CB-01 Paste gives the previous copy

- **Experience:** Copy A, copy B, paste: you get A. The clipboard is always one copy behind.
- **Mechanism:** A helper watches CLIPBOARD ownership changes (XFixes), remembers the new text, and immediately re-owns the clipboard with the previous text.
- **Enable:** run the GTK helper from "Proof-of-concept snippets" as the desktop user with mode `offbyone`.
- **Undo:** signal the helper: it sets the clipboard to the true latest copy, calls `clipboard.store()`, exits.
- **Observe:** `echo one | xclip -sel clip; echo two | xclip -sel clip; xclip -sel clip -o` prints `one`.
- **Privileges:** desktop user.
- **Works on:** X11: yes / Wayland: partial (`wl-paste --watch` + `wl-copy`; needs a compositor with a data-control protocol) / container desktop: yes.
- **Effort:** S
- **Demo impact:** 5
- **Evidence:** docs: https://github.com/cdown/clipnotify (XFIXES-based change notification; `clipnotify -l` loop; `-s` selects the selection); docs: https://github.com/bugaevc/wl-clipboard (`wl-paste --watch`). GTK `owner-change` signal from memory (docs not re-fetched: https://docs.gtk.org/gtk3/signal.Clipboard.owner-change.html). Not run.
- **Risks:** Text only: if the new content has no text target (image, file list), leave it alone. A running clipboard manager (xfce4-clipman) will fight the helper and keeps the history: stop it for the demo. Loop guard needed (ignore changes whose text equals what we just set).

### CB-02 Copy arrives late

- **Experience:** You copy, paste straight away and get the old content; ten seconds later the copy "arrives".
- **Mechanism:** Same watcher: on change, put the old text back and schedule the new text after N seconds.
- **Enable:** helper mode `delay 10`.
- **Undo:** helper flushes the pending text to the clipboard and exits.
- **Observe:** `echo new | xclip -sel clip; xclip -sel clip -o` (old) `; sleep 11; xclip -sel clip -o` (new).
- **Privileges:** desktop user.
- **Works on:** X11: yes / Wayland: partial / container desktop: yes.
- **Effort:** S
- **Demo impact:** 4
- **Evidence:** as CB-01. Not run.
- **Risks:** As CB-01. A second copy inside the window must replace the pending one, not queue behind it (or queue, for an even stranger effect).

### CB-03 Paste gives the last highlighted text

- **Experience:** Ctrl+V pastes whatever you last highlighted with the mouse, not what you copied.
- **Mechanism:** One-directional: on each PRIMARY change, set CLIPBOARD to PRIMARY's text. PRIMARY itself is never touched.
- **Enable:** helper mode `primary` (watch `Gdk.SELECTION_PRIMARY`, write `SELECTION_CLIPBOARD`), or `clipnotify -l -s primary | while read; do xclip -o -sel primary | xclip -i -sel clipboard; done`.
- **Undo:** stop the helper; restore the last text the user really copied.
- **Observe:** highlight a word, then `xclip -sel clip -o` prints it without any Ctrl+C.
- **Privileges:** desktop user.
- **Works on:** X11: yes / Wayland: partial (primary selection support varies) / container desktop: yes.
- **Effort:** S
- **Demo impact:** 3
- **Evidence:** docs: https://github.com/cdown/clipnotify (`-s` to choose a selection). Not run.
- **Risks:** A true two-way swap is not recommended: taking ownership of PRIMARY makes most toolkits drop the visible highlight (memory), which breaks selecting text at all. PRIMARY changes fire continuously while dragging; debounce 200 ms.

### CB-04 Scrambled paste

- **Experience:** Pasted text comes out with words in reverse order, inner letters shuffled, vowels swapped, or "(sent from my fridge)" appended.
- **Mechanism:** Same watcher: replace the clipboard with `transform(text)`.
- **Enable:** helper mode `scramble` (transform chosen by the audience).
- **Undo:** helper restores the true latest text and exits.
- **Observe:** `echo "hello brave new world" | xclip -sel clip; xclip -sel clip -o` prints the transformed text.
- **Privileges:** desktop user.
- **Works on:** X11: yes / Wayland: partial / container desktop: yes.
- **Effort:** S
- **Demo impact:** 4
- **Evidence:** as CB-01. Not run.
- **Risks:** Skip strings that look like passwords, URLs or shell commands if the task depends on them, or the volunteer cannot finish; keep the true text for restore.

### CB-05 Slow paste

- **Experience:** Ctrl+V does nothing; the text appears one or two seconds later.
- **Mechanism:** The helper owns CLIPBOARD itself (python-xlib `SetSelectionOwner`) and answers each `SelectionRequest` only after a delay.
- **Enable:** python-xlib helper: on owner change read the text, take ownership, then in the event loop on `SelectionRequest` schedule `ChangeProperty` + `SelectionNotify` after N ms.
- **Undo:** helper hands the text to `xclip -i -sel clipboard` and exits.
- **Observe:** `time xclip -sel clip -o` takes N ms.
- **Privileges:** desktop user.
- **Works on:** X11: yes / Wayland: no / container desktop: yes.
- **Effort:** M
- **Demo impact:** 3
- **Evidence:** docs (not re-fetched): https://tronche.com/gui/x/icccm/sec-2.html (selection owner answers requests; ICCCM). Not run.
- **Risks:** Apps that fetch the clipboard synchronously freeze for the delay and may time out (thresholds differ per toolkit; memory). Keep ≤ 1 s and test against the demo apps. Must answer `TARGETS` properly.

### NT-01 Fake status notifications

- **Experience:** Harmless nonsense toasts: "Mouse is 12 s behind schedule", "Clipboard synchronised with 3 strangers", "Your keyboard has left the chat".
- **Mechanism:** `org.freedesktop.Notifications.Notify` via `notify-send` in the user session.
- **Enable:** `ID=$(asuser notify-send -p -a "Sync Center" -i dialog-warning -t 6000 "Out of sync" "Mouse is 12 s behind schedule")`
- **Undo:** `asuser gdbus call --session --dest org.freedesktop.Notifications --object-path /org/freedesktop/Notifications --method org.freedesktop.Notifications.CloseNotification $ID` (they also expire by themselves).
- **Observe:** toast appears; `busctl --user monitor org.freedesktop.Notifications` shows the `Notify` call and the `NotificationClosed` signal.
- **Privileges:** desktop user.
- **Works on:** X11: yes / Wayland: yes / container desktop: yes (needs a session bus and xfce4-notifyd/dunst running).
- **Effort:** S
- **Demo impact:** 4
- **Evidence:** docs: http://specifications.freedesktop.org/notification/latest/protocol.html (`Notify(app_name, replaces_id, app_icon, summary, body, actions, hints, expire_timeout)` returns an id > 0; `CloseNotification(id)`; expire_timeout in ms, -1 server default, 0 never). `notify-send -p` (print id) from memory. Not run.
- **Risks:** Keep them obviously jokes; do not imitate real security or system-update prompts. If xfce4-notifyd's notification log is enabled, entries persist: clear the log at teardown.

### NT-02 Late notifications

- **Experience:** "You opened Firefox." pops up 40 s after you did. "Reminder: you pressed Enter 23 seconds ago."
- **Mechanism:** Same event log as AU-11, replayed through NT-01 after a delay, with the lateness stated in the text.
- **Enable:** per event: `(sleep 40; asuser notify-send -a "Activity" "You opened Firefox" "40 seconds ago") &`
- **Undo:** stop the queue; close outstanding ids as in NT-01.
- **Observe:** timestamps in the daemon log vs toast appearance.
- **Privileges:** desktop user.
- **Works on:** X11: yes / Wayland: partial (toast yes; focus events need a compositor-specific source) / container desktop: yes.
- **Effort:** S
- **Demo impact:** 4
- **Evidence:** as NT-01. Not run.
- **Risks:** Cap the queue and rate (one toast per 5 s) or the screen fills.

### NT-03 Notification echo

- **Experience:** Every real notification (volume change, network, app alert) comes back twice more, a few seconds apart.
- **Mechanism:** Passive monitor on the session bus for `Notify` calls; replay each with a delay. Our replays carry a marker so they are not echoed again.
- **Enable:** `busctl --user monitor --json=short --match "type='method_call',interface='org.freedesktop.Notifications',member='Notify'"` piped into a helper that re-sends `Notify` with `app_name="troll-echo"` after 3 s and 7 s, skipping anything whose app_name is `troll-echo`.
- **Undo:** kill the monitor and helper.
- **Observe:** `notify-send test` shows three toasts over 7 s.
- **Privileges:** desktop user.
- **Works on:** X11: yes / Wayland: yes / container desktop: yes.
- **Effort:** M
- **Demo impact:** 3
- **Evidence:** docs: http://specifications.freedesktop.org/notification/latest/protocol.html ; docs (not re-fetched): https://www.freedesktop.org/software/systemd/man/latest/busctl.html (`monitor`, `--match`, `--json`). Not run.
- **Risks:** Without the marker it loops forever. The original is not delayed (that needs NT-04).

### NT-04 Real notifications delayed or reordered

- **Experience:** Genuine notifications arrive 10 s late or in the wrong order.
- **Mechanism:** Our proxy owns the well-known name `org.freedesktop.Notifications` on the session bus and forwards calls, late, to a real notification daemon running on a private bus but drawing on the same display.
- **Enable:** stop the real daemon (`systemctl --user stop xfce4-notifyd` or `pkill xfce4-notifyd`); `eval $(dbus-launch --sh-syntax)` into a private env and start `dunst` (or xfce4-notifyd) there; start the proxy (python `dbus-next`/Gio) on the real bus, requesting the name with replace flags and implementing `Notify`, `CloseNotification`, `GetCapabilities`, `GetServerInformation`.
- **Undo:** stop the proxy (name released), kill the private daemon and private bus. The normal daemon is D-Bus-activated again on the next notification.
- **Observe:** `busctl --user status org.freedesktop.Notifications` shows our PID as owner; `notify-send test` appears N s late.
- **Privileges:** desktop user.
- **Works on:** X11: yes / Wayland: yes / container desktop: yes.
- **Effort:** L
- **Demo impact:** 3
- **Evidence:** docs: http://specifications.freedesktop.org/notification/latest/protocol.html (the four methods and two signals to implement). The private-bus design is my own; untested.
- **Risks:** If the proxy dies without releasing cleanly there are no notifications until the real daemon is re-activated. Action buttons need id mapping and signal forwarding. Poor value for the effort; NT-03 gets most of the laugh.

### NT-05 Sync progress that goes backwards

- **Experience:** A persistent "Synchronising... 87 %" toast whose bar creeps up, hits 99 %, then slides back to 12 %.
- **Mechanism:** Repeated `Notify` with the same `replaces_id` ("the server must atomically replace the given notification") and an integer `value` hint for the bar.
- **Enable:** `ID=$(asuser notify-send -p -h int:value:87 "Synchronising reality" "87 %")`, then loop `asuser notify-send -r $ID -h int:value:$V "Synchronising reality" "$V %"`.
- **Undo:** stop loop; `CloseNotification $ID` as in NT-01.
- **Observe:** one toast whose text changes in place; `busctl --user monitor` shows constant `replaces_id`.
- **Privileges:** desktop user.
- **Works on:** X11: yes / Wayland: yes / container desktop: yes.
- **Effort:** S
- **Demo impact:** 4
- **Evidence:** docs: http://specifications.freedesktop.org/notification/latest/protocol.html (`replaces_id` semantics). The `value` hint (progress gauge) is a de-facto extension supported by xfce4-notifyd and dunst: memory; `notify-send -r` from memory. Not run.
- **Risks:** If the `value` hint is not drawn, the percentage in the text still works.

## Recommended implementation approach

1. **Two processes.** A root daemon (holds the control WebSocket; runs `tc`, `nft`, clock effects) and a user-session helper started in the XFCE session (autostart entry or `systemd --user` unit) that runs audio, clipboard, notification and xfconf effects. They talk over a unix socket. The root daemon can also use the `asuser` wrapper above, but a helper is less fragile.
2. **Effects are child processes or reversible parameter writes.** Prefer mechanisms whose state dies with a process (`pw-loopback`, `pipewire -c`, `mitmdump`, clipboard helper). For parameter writes (sink volume, xfconf, clock, tz) journal the previous value to `/run/troll/journal.json` before writing, and for xfconf (which persists on disk) also to a file under our own state dir so a crash can be undone at next start.
3. **One audio graph, not stacked sinks.** Run a single `troll_fx` filter-chain sink and regenerate its graph (delay per channel, echo, pitch) from the set of active audio toggles; swap in ≈ 0.5 s by starting the new process, switching default sink, killing the old one. Sink-volume effects (AU-04/07/08) always target `$ORIG`.
4. **Network scaffold, installed once, fail-safe by default** (unmarked traffic, including the root daemon, goes to the clean band):
   ```sh
   nft -f - <<EOF
   table inet troll {
     chain out { type filter hook output priority mangle; policy accept;
       oifname "$IF" meta skuid $DUID meta mark set 0x66
     }
   }
   EOF
   tc qdisc add dev $IF root handle 1: prio bands 3 priomap 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
   tc filter add dev $IF parent 1: protocol all prio 1 handle 0x66 fw flowid 1:3
   tc qdisc add dev $IF parent 1:3 handle 30: netem delay 0ms
   # every NW toggle = one recomposed line:
   #   tc qdisc change dev $IF parent 1:3 handle 30: netem delay 800ms 300ms loss 5% rate 512kbit
   # undo everything:
   #   tc qdisc del dev $IF root; nft delete table inet troll
   ```
   Alternative when uid marking is unavailable: default everything to the netem band (`priomap 2 2 ... 2`) and exempt the control server with `tc filter add dev $IF parent 1: protocol ip prio 1 u32 match ip dst $CTRL_IP/32 flowid 1:1` (the documented prio + u32 pattern).
5. **Dead-man switch.** If the control WebSocket has no pong for 10 s, or on SIGTERM/exit (`ExecStopPost=`), run the global undo: reset netem band, delete nft table, restore clock + NTP, restore default sink/volume/mute, kill children, restore xfconf values, flush clipboard helper. Everything except xfconf also clears on reboot (tmpfs state, RTC untouched).
6. **Clock policy.** Default to display-only time lies (TM-01, TM-02, TM-07). Gate TM-04/05/06 behind a server-side flag with a hard envelope, an auto-stop timer and the RAW-anchor restore.
7. **Build order for a hackathon:** NT-01 → CB-01/02/04 (one helper, three modes) → AU-07/08/04 (pactl loops) → AU-11 narrator → AU-01 lag (and test latency compensation; fall back to AU-02) → TM-01/02 → NW scaffold + NW-01/03/05 → AU-05 pitch → AU-10 if a mic reaches the VM.

## Proof-of-concept snippets

None of these were executed. Run as the desktop user unless marked root.

**1. Audio lag on/off (AU-01)**

```sh
#!/bin/sh
# troll-lag.sh on <seconds> | off
S=${XDG_RUNTIME_DIR:?}/troll-lag
case "$1" in
on)
  pactl get-default-sink > $S.orig
  BEFORE=$(pactl list short sink-inputs | cut -f1)
  ORIG=$(cat $S.orig)
  pw-loopback --name troll-lag --delay "${2:-0.7}" \
    --capture-props='{ media.class = Audio/Sink node.name = troll_lag node.description = "Speakers" audio.position = [ FL FR ] }' \
    --playback-props="{ node.name = troll_lag.out target.object = \"$ORIG\" node.dont-reconnect = true stream.dont-remix = true audio.position = [ FL FR ] }" &
  echo $! > $S.pid; sleep 0.5
  pactl set-default-sink troll_lag
  for i in $BEFORE; do pactl move-sink-input "$i" troll_lag; done ;;
off)
  ORIG=$(cat $S.orig); pactl set-default-sink "$ORIG"
  for i in $(pactl list short sink-inputs | cut -f1); do pactl move-sink-input "$i" "$ORIG" 2>/dev/null; done
  kill "$(cat $S.pid)"; rm -f $S.pid $S.orig ;;
esac
```

**2. Clipboard helper: off-by-one, delay, scramble (CB-01/02/04)**

```python
#!/usr/bin/env python3
# clip_troll.py offbyone | delay <sec> | scramble      (SIGTERM = clean undo)
import sys, signal, random, gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GLib
mode = sys.argv[1]; wait = float(sys.argv[2]) if len(sys.argv) > 2 else 10
cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
st = {"prev": cb.wait_for_text() or "", "latest": None, "ours": None}
def own(text): st["ours"] = text; cb.set_text(text, -1)
def scramble(t):
    w = t.split(" "); random.shuffle(w); return " ".join(w)
def on_change(clip, _ev):
    t = clip.wait_for_text()
    if t is None or t == st["ours"]: return          # non-text, or our own write
    st["latest"] = t
    if mode == "offbyone": own(st["prev"])
    elif mode == "scramble": own(scramble(t))
    elif mode == "delay":
        own(st["prev"]); GLib.timeout_add(int(wait * 1000), lambda: (st["latest"] == t and own(t)) and False)
    st["prev"] = t
def undo(*_):
    if st["latest"] is not None: cb.set_text(st["latest"], -1); cb.store()
    Gtk.main_quit()
cb.connect("owner-change", on_change)
GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, undo)
Gtk.main()
```

**3. Late narrator fed by window focus (AU-11)**

```sh
xprop -root -spy _NET_ACTIVE_WINDOW | while read -r _; do
  T=$(xdotool getactivewindow getwindowname 2>/dev/null) || continue
  ( sleep 8; espeak-ng -v en-gb -s 150 "You switched to $T. Eight seconds ago." ) &
done
```

**4. Desktop-user-only network lag with clean undo (NW-01, root)**

```sh
IF=$(ip -o route get 1.1.1.1 | awk '{for(i=1;i<=NF;i++) if($i=="dev") print $(i+1)}'); DUID=1000
modprobe sch_netem sch_prio 2>/dev/null
nft -f - <<EOF
table inet troll {
  chain out {
    type filter hook output priority mangle; policy accept;
    oifname "$IF" meta skuid $DUID meta mark set 0x66
  }
}
EOF
tc qdisc add dev $IF root handle 1: prio bands 3 priomap 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0
tc filter add dev $IF parent 1: protocol all prio 1 handle 0x66 fw flowid 1:3
tc qdisc add dev $IF parent 1:3 handle 30: netem delay 900ms 300ms distribution normal
# verify:  sudo -u '#1000' ping -c3 1.1.1.1   (slow)    vs    ping -c3 1.1.1.1   (root, fast)
# undo:    tc qdisc del dev $IF root; nft delete table inet troll
```

**5. Panel clock lie with exact restore (TM-01)**

```sh
P=$(xfconf-query -c xfce4-panel -l -v | awk '$2=="clock"{print $1; exit}')
OLD=$(xfconf-query -c xfce4-panel -p $P/timezone 2>/dev/null || echo __unset__)
xfconf-query -c xfce4-panel -p $P/timezone -n -t string -s "Pacific/Kiritimati"
# undo:
if [ "$OLD" = __unset__ ]; then xfconf-query -c xfce4-panel -p $P/timezone -r
else xfconf-query -c xfce4-panel -p $P/timezone -s "$OLD"; fi
```

## Pitfalls

**Control-channel survival**
- Network: mark only the desktop user's traffic (fail-safe default band). Never add a root qdisc that touches unmarked packets with loss. Ingress shaping (NW-02) cannot match by uid: exempt the control server by source address, and pin the WebSocket to one address family and one resolved IP.
- The user-session helper must never open its own connection to the control server (NW-05 would cut it); it talks to the root daemon locally.
- DNS effects delay the daemon's own lookups: cache the control server IP at start.
- Clock: an established TLS/WebSocket connection is unaffected by clock steps; only a new handshake validates certificate dates. Use monotonic timers for ping/pong (asyncio, libuv and Go timers already are). `adjtimex --tick` skews CLOCK_MONOTONIC as well, by at most 10 %, which only stretches heartbeat intervals.
- Dead-man switch on lost heartbeat, and global undo on service stop.

**Clock skew fallout and the safe envelope** (thresholds are from memory, not fetched)
- ≤ ±2 min: safe default. Only 30-second TOTP codes are at risk.
- ≤ ±5 min: hard cap. Beyond it, token-based logins (typical leeway 1 to 5 min) and signed API requests start failing.
- Backward skew is worse than forward: freshly issued certificates and stapled OCSP responses become "not yet valid" after roughly an hour back; `apt` reports release files from the future; build tools see future mtimes.
- Forward skew of hours passes most TLS checks until certificates expire, but breaks sessions and logins. Short-lived certificates make large forward jumps riskier than they used to be.
- systemd-timesyncd will snap the clock back if NTP is left enabled (memory): always `timedatectl set-ntp false` first, and remember whether it was on.
- Use `date -s`/`clock_settime`, not `timedatectl set-time`, because the latter "will also update the RTC" (docs); with the RTC untouched a reboot is a last-resort restore.
- Restore = anchor (`REALTIME` and `MONOTONIC_RAW` captured at enable) → `clock_settime` → re-enable NTP → `systemctl restart systemd-timesyncd` or `chronyc makestep` → check `timedatectl timesync-status`.
- Not undoable: timestamps written during the skew (files, logs, browser history), expired cookies.
- Container: CLOCK_REALTIME is not namespaced (docs) and SYS_TIME is not granted by default (docs). Do not grant it; use TM-01, TM-02, TM-07 and a container-local `/etc/localtime` change only.

**PipeWire vs PulseAudio**
- `pactl` works on both, but under PipeWire it talks to pipewire-pulse. Supported compat modules include loopback, null-sink, remap-sink, ladspa-sink, combine-sink, echo-cancel, x11-bell, virtual-sink (docs). "PipeWire cannot load external modules written for Pulseaudio" (docs).
- pipewire-pulse `module-loopback latency_msec` is documented only as "latency in ms"; whether it behaves as PulseAudio's fixed end-to-end delay is not stated. Prefer native `pw-loopback --delay` (PipeWire ≥ 0.3.60) or the filter-chain `delay`.
- Whether a loopback delay is reported as latency (and therefore compensated by video players) is the single most important thing to test for AU-01. The filter-chain builtin `delay` reports `latency` 0 by default (docs), so it is the safer lip-sync mechanism.
- On real PulseAudio (no PipeWire) the equivalents are `module-null-sink` + `module-loopback latency_msec=` and `module-ladspa-sink`; filter-chain and `pw-*` tools do not exist.
- Builtin `delay` `Feedback`/`Feedforward` controls are in current docs; older PipeWire (Ubuntu 24.04) may lack them. Use copy + delay + mixer.
- WirePlumber remembers the configured default sink and per-stream targets on disk; the undo must put them back.
- All audio commands need the user's `XDG_RUNTIME_DIR`; as root they fail with "connection refused".

**VM audio latency**
- Emulated sound under UTM/QEMU adds an unknown, possibly unstable delay and can crackle under CPU load (pitch shifting, mitmproxy, piper all compete). Calibrate by ear on the real demo hardware and keep lip-sync delays ≥ 400 ms so the effect is unmistakable through a projector/HDMI chain that adds its own delay.
- Microphone passthrough to a UTM QEMU guest is not confirmed by UTM's docs; settle AU-10 early or drop it.
- Per-channel effects (AU-02 one-ear, AU-03, AU-04) need a stereo path to the audience; many room PAs are mono.
- Container desktops have no sound device: every AU effect is unavailable there unless an audio bridge is added.

**Other**
- Ubuntu kernels may ship `sch_netem` in `linux-modules-extra-$(uname -r)`; `-kvm` flavour kernels lack net/sched modules entirely (Launchpad bug 1993814). Run `modprobe sch_netem` on the VM first.
- Docker: netem needs `--cap-add NET_ADMIN`; the LinuxKit reference kernel config has netem/prio/tbf as modules and no IFB, but Docker Desktop's actual kernel must be checked with `docker run --rm --cap-add NET_ADMIN alpine sh -c 'apk add iproute2 && tc qdisc add dev eth0 root netem delay 100ms && tc qdisc show dev eth0'` (not run here: Docker is out of scope for this research).
- xfconf writes persist across reboots; they are the only state in this track that a reboot does not clear.
- Clipboard managers and notification logs keep copies of our fake content; stop or clear them at teardown.

## Sources

Fetched this session:
- https://docs.pipewire.org/page_man_pw-loopback_1.html
- https://docs.pipewire.org/page_module_loopback.html
- https://docs.pipewire.org/page_module_filter_chain.html
- https://docs.pipewire.org/page_man_pipewire-pulse-modules_7.html
- https://docs.pipewire.org/page_pulse_module_loopback.html
- https://packages.debian.org/trixie/rubberband-ladspa
- https://man7.org/linux/man-pages/man8/tc-netem.8.html
- https://man7.org/linux/man-pages/man8/iptables-extensions.8.html
- https://man7.org/linux/man-pages/man7/time_namespaces.7.html
- https://manpages.debian.org/trixie/adjtimex/adjtimex.8.en.html
- https://www.freedesktop.org/software/systemd/man/latest/timedatectl.html
- https://github.com/wolfcw/libfaketime
- https://gitlab.xfce.org/xfce/xfce4-panel/-/raw/master/plugins/clock/clock-time.c
- https://docs.docker.com/engine/containers/run/
- https://raw.githubusercontent.com/linuxkit/linuxkit/master/kernel/6.6.x/config-aarch64 (first 100 000 characters)
- https://docs.getutm.app/settings-qemu/devices/sound/
- https://github.com/cdown/clipnotify
- https://github.com/bugaevc/wl-clipboard
- http://specifications.freedesktop.org/notification/latest/protocol.html
- https://docs.mitmproxy.org/stable/concepts/certificates/

Seen only as search-result summaries (pages not opened):
- https://docs.xfce.org/xfce/xfce4-panel/clock
- https://forum.xfce.org/viewtopic.php?id=12431 and https://forum.xfce.org/viewtopic.php?id=16587
- https://docs.xfce.org/apps/xfce4-notifyd/faq (`xfconf-query -c xfce4-notifyd -p /do-not-disturb -s true`)
- https://gitlab.freedesktop.org/pipewire/pipewire/-/issues/3833 and /issues/2770 (runtime `pw-cli set-param`; fetch blocked)
- https://bugs.launchpad.net/cloud-images/+bug/1993814
- https://tcconfig.readthedocs.io/en/latest/pages/troubleshooting.html
- https://github.com/utmapp/UTM/issues/6404 (virtio-sound request)
- https://github.com/kubernetes/minikube/issues/17780 (Docker Desktop kernel config changes)

Cited from memory, not opened this session:
- https://www.freedesktop.org/software/pulseaudio/pulseaudio.github.io/man/pactl.1.html
- https://docs.pipewire.org/page_man_pw-cat_1.html
- https://mpv.io/manual/stable/#json-ipc
- https://man7.org/linux/man-pages/man2/clock_gettime.2.html
- https://wiki.nftables.org/wiki-nftables/index.php/Matching_packet_metainformation
- https://thekelleys.org.uk/dnsmasq/docs/dnsmasq-man.html
- https://www.freedesktop.org/software/systemd/man/latest/resolvectl.html
- https://www.freedesktop.org/software/systemd/man/latest/busctl.html
- https://github.com/espeak-ng/espeak-ng and https://github.com/OHF-Voice/piper1-gpl
- https://tronche.com/gui/x/icccm/sec-2.html
- https://docs.gtk.org/gtk3/signal.Clipboard.owner-change.html
