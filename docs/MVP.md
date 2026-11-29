# The MVP

One vertical slice of [the plan](PLAN.md): a phone buys an effect with fake credits, the control server passes it to an agent inside a Linux desktop, and the desktop goes out of sync for a few seconds. It needs Docker and nothing else.

![The stage page with the mirrored-mouse effect running](img/mvp-mirrored-mouse.jpg)

*Mirrored mouse, seen in Chrome. The mouse is over the text editor at the top left (the arrow there is the screenshot tool's marker, not something a viewer sees); the desktop's own pointer is in the terminal at the bottom right.*

## Run it

```sh
tools/mvp up          # builds the image, starts two containers, prints the addresses
```

| Open | Address |
|---|---|
| Desktop (the projector) | `http://localhost:6080/oos.html?token=…` (`tools/mvp urls` prints it with its token) |
| Board (its own screen, full screen) | `http://localhost:8080/board` |
| Phone page | `http://localhost:8080/` |
| Operator panel | `http://localhost:8080/operator`, with the token `tools/mvp up` prints |

Click into the desktop and type the sentence in the text editor. In another window, buy "Keyboard lag" on the phone page. The board announces the purchase with a countdown, and your typing arrives 600 ms late until it runs out.

To use real phones, run `tools/mvp up --lan`. That publishes the phone page and the operator login on this machine's local network address and puts that address in the QR code. The phones must be on the same network and that network must allow devices to reach each other, which venue Wi-Fi often does not; a phone hotspot does. With `--lan` the desktop is reachable too, but only through its address with the token (`tools/mvp urls`), so give phones the phone page and nothing else. Nothing here is reachable from the internet.

### On stage

- Open the desktop page in kiosk or app mode, so the browser keeps as few shortcuts as possible for itself: `google-chrome --app="<desktop address>"` (or `--kiosk`), or `firefox --kiosk "<desktop address>"`. The page also asks before it closes or reloads, so a stray Ctrl/Cmd+W from the volunteer does not end the show.
- Open the board full screen on its own display (F11), and the operator panel on a phone or laptop that is never projected.

Other commands: `tools/mvp test`, `tools/mvp fire <effect> [ms]`, `tools/mvp panic`, `tools/mvp shot [file]`, `tools/mvp logs`, `tools/mvp down`, and for the kernel input path `tools/mvp up --uinput` with `tools/mvp uinput-check` (see "Building effects" below).

## What is in it

| Effect | Tier, price | What the volunteer gets |
|---|---|---|
| Keyboard lag | 2, 40 credits | Every key arrives 600 ms late |
| Off-by-one keys | 3, 80 | Type `a`, get `b` |
| Mouse lag | 2, 40 | The pointer trails the hand by 500 ms |
| Mirrored mouse | 3, 80 | Left is right and up is down |
| Drifting window | 1, 20 | The window in use slides away and bounces off the screen edges |
| Stuttering app | 2, 40 | The app in front freezes for 350 ms, again and again |

Around them:

- **Phone page.** A generated nickname, a wallet (starts at 50, gains one credit a second, caps at 100), a price per effect, and a "re-sync" button that pays 30 to end the oldest effect.
- **Board.** QR code, what is running with countdown bars, and a feed ("Wobbly Walrus unleashed KEYBOARD LAG").
- **Operator panel.** STOP ALL, resume, pause the audience, fire or stop any effect, new round.
- **Rules the server enforces.** Three effects at once, one per exclusive group, a cooldown per effect, five actions a second per phone.
- **Rules the agent enforces regardless of the server.** Only effects in its own registry, numbers clamped to each effect's range, and a time limit on everything.

This is layer 1 of the game in the plan. Pools, teams and the Desync meter are not built.

![The board after a purchase from the phone page](img/mvp-phone-purchase.jpg)

*After buying keyboard lag on the phone page: the board names the buyer and counts the effect down.*

## Test mode (temporary)

The operator panel has a dashed yellow **Test mode** button for trying effects without waiting. While it is on:

- Buying an effect and re-syncing cost nothing. Wallets are not touched.
- Effects stay on until someone stops them, with the operator's Stop, a phone's re-sync, STOP ALL or the panic chord. The board shows "ON" in place of a countdown and a yellow TEST MODE pill; the phone page says so too.
- Cooldowns, the cap of three at once and exclusive groups still apply. "New round" clears cooldowns.

"Stay on" is a one-hour limit, not none. The agent only accepts it if it was started with `OOS_ALLOW_TEST_MODE=1`, which `compose.yaml` sets for this harness. Without that setting the button still makes things free but time limits stay as they are. The dead-man still applies. Switching test mode off cuts anything still running back to its normal limit.

It is marked `TEMPORARY (test mode)` wherever it touches the code, so it can be found and removed: `grep -rn "TEMPORARY (test mode)" .`

## Stopping it

Five ways, each independent of the ones above it.

| Path | How | Checked by |
|---|---|---|
| Time limit | Every effect ends by itself; the agent counts on the monotonic clock | `tools/mvp test` |
| Operator STOP ALL | The red button, or `POST /api/op/stop_all`. Everything stops, the round ends, and nothing starts until Resume (then Start round to carry on) | `tools/mvp test` |
| Panic chord | Both Shift keys and Esc inside the desktop. The agent reads the chord before any effect touches the keys | `tools/mvp test` |
| Dead-man | No word from the server for 10 seconds and the agent undoes everything | `tools/mvp test` freezes the server to prove it |
| `tools/mvp panic` | The HTTP stop, then `oos-reset` inside the container, which stops the agent and resumes any frozen process without involving the server | Run by hand with keyboard lag and stuttering app on: no process left frozen, the next key arrived in 2 ms, the agent restarted and reconnected, and the browser viewer reconnected unaided |

## What was checked, and how

`tools/mvp test` runs every `tests/test_*.py` and `tests/e2e_*.py` plus the dead-man check. The core of it is 7 checks on the agent's safety core and 44 end-to-end checks in `tests/e2e.py`. None of them trusts an exit code. Keys are typed through the same VNC connection a browser uses, and a logging window records when each one arrives and as what. Pointer positions are read back from the X server. Window positions come from the window manager, process states from `/proc`.

Results from the run on 28 November 2026 (Docker Desktop on an Apple M4 Pro):

| Check | Result |
|---|---|
| Key with no effect | Arrives in 1 to 4 ms |
| Keyboard lag, target 600 ms | Arrives after 638 ms; prompt again after undo |
| Off-by-one keys | `c` arrives as `d`; `c` again after undo |
| Mirrored mouse | A move to (200, 150) lands at (1079, 569) on a 1280 by 720 screen |
| Mouse lag, target 500 ms | Arrives after 510 ms |
| Pointer visibility | In the picture a viewer receives, the pointer is painted at the desktop's position (91 lit pixels there, none at the hand's position under the mirror effect) |
| Drifting window | Moves from (130, 148) to (295, 247) in 1.5 s; back at (130, 148) after undo |
| Stuttering app | Process seen in both sleeping and stopped states; never stopped after undo |
| Time limit | An effect fired for 2 s is gone by itself |
| Phone | Joins with 50 credits; refused a tier 3 effect it cannot afford; buys keyboard lag; the board credits it; an unknown effect id with parameters is refused |
| STOP ALL, hold, resume | Everything off; nothing can start while held |
| Panic chord | Everything off and held; the next key is prompt |
| Test mode | A phone with 50 credits buys an 80-credit effect and keeps its 50; the effect shows 3,599 s left; re-sync is free; switching it off cuts a running effect to 29 s and prices apply again. An agent started without `OOS_ALLOW_TEST_MODE=1` refuses it |
| Dead-man | With the server frozen and an effect holding 30 s, input is back to normal within 13 s |

Checked by hand in Chrome, on the same day:

- The stage page with the mirror effect on (the screenshot at the top), and a purchase from the phone page.
- The operator panel: token login, firing an effect, STOP ALL (the board showed STOPPED and nothing could start), then Resume.
- LAN mode: `tools/mvp up --lan` put this machine's network address in the join address, and the phone page joined and bought through that address. Going back to `tools/mvp up` returned port 8080 to `127.0.0.1`.

Not checked: no real phone scanned the QR code, and nothing here has run in a virtual machine.

## What a container cannot show

This runs in a container desktop because that needs no hypervisor. It is a development harness, not the demo platform, and the difference matters in four places.

- **The input path is not the real one.** In a virtual machine the keyboard and mouse are kernel devices, and the plan is to grab them and re-emit them through `/dev/uinput`. A container has no such devices: input arrives over VNC. So here the agent runs a small VNC proxy (`rfbproxy.py`) that delays and transforms key and pointer messages. The effects only set fields on a shared `InputState`, so they will work unchanged with a kernel backend, but that backend is not written yet.
- **No sound card.** The desktop's sound plays in the desktop page instead, with the Docker VM's pieces (docs/VM.md "Hearing the VM"): PipeWire plays into a null sink and the page plays that stream once you click into it. So Lip-sync fail and the resync tick work here too, about 120-150 ms behind the desktop.
- **No screen rotation, mirroring or scaling.** `xrandr` refuses them on a virtual display.
- **No system clock changes.** The clock belongs to the kernel all containers share.

The pointer is drawn by the desktop because the proxy removes the "client draws the cursor" options from the connection. On UTM the equivalent question, whether the host or the guest draws the pointer, is still open and is first-hour test 1 in the plan.

## How the code maps to the plan

| Path | What | Carries over to the VM? |
|---|---|---|
| `agent/oos_agent/core.py` | Effect registry, clamping, time limits, epochs, hold | Yes |
| `agent/oos_agent/__main__.py` | Control connection, dead-man, panic wiring | Yes |
| `agent/oos_agent/inputpipe.py` | The state every input effect sets; mapping, ordering, flush | Yes |
| `agent/oos_agent/effects/` | The six effects, one module per family (`input.py`, `display.py`, `system.py`) | Yes |
| `agent/oos_agent/rfbproxy.py` | VNC proxy input source | Container only; the VM needs an evdev source that feeds the same `InputState` |
| `server/oos_server.py` | Control server, layer 1 of the game | As a reference and as the no-internet fallback; the plan's show server is a Cloudflare Worker |
| `web/` | Phone page, board, operator panel, viewer | Yes |
| `contract/protocol.md` | The messages actually implemented | Yes; freeze it before splitting the work |
| `docker/`, `compose.yaml`, `tools/mvp` | The harness | As the development harness |
| `tests/e2e.py` | The checks above | The method carries over; the VM needs input injected at the hypervisor |

## Adding an effect

Subclass `Effect` in the module for its family under `agent/oos_agent/effects/` (or a new module there), set the class attributes, implement `start` and `stop`, and add it to your family's line in `build()` in `effects/__init__.py`. The manifest, the phone menu, the operator panel and the price all follow from that. `stop` must fully undo `start` and be safe to call twice.

```python
class SwapButtons(Effect):
    id, name = "input.swap_buttons", "Swapped buttons"
    description = "Left click is right click."
    category, group, tier = "input", "ptr-buttons", 1

    def __init__(self, state):
        self.state = state

    async def start(self, params):
        self.state.swap_buttons = True

    async def stop(self):
        self.state.swap_buttons = False
```

## Building effects

For the two effects seats. Who owns which file is in [AGENTS.md](../AGENTS.md).

The loop: edit, `tools/mvp up` (rebuilds in a few seconds once the image is cached), open the stage page, switch on **Test mode** in the operator panel so effects are free and stay on, and fire yours. `tools/mvp fire <effect id> [ms]` does the same from a terminal, and `tools/mvp logs` shows the agent's log, including any exception from `start` or `stop`.

- **You do not need the server or the pages to change.** The class attributes of an `Effect` become the manifest, and the phone menu, operator panel and price follow from it.
- **A package your effect needs** goes in the "Packages that effects need" block in `docker/Dockerfile`, one per line. GTK for Python (`python3-gi`) and `xclip` are already there for overlays and clipboard work.
- **The agent runs as the desktop user here**, so X, the clipboard and notifications are reachable directly. In the VM it will be a root daemon plus a helper in the user's session; keep session-level effects free of anything that needs root.
- **Input effects** set fields on `InputState` (`inputpipe.py`) and work through whichever input source is running. Add a field and its mapping there, then a small `Effect` that sets it.
- **The kernel input path** can be developed in the container against synthetic devices. `tools/mvp up --uinput` gives the desktop container `/dev/uinput` (Docker Desktop only: on a Linux host that device is the host's own, and the launcher refuses). `tools/mvp uinput-check` proves the create, grab, write and read-back round trip works, and its `node_for()` shows how to get an event node without udev. What a container cannot give you is the volunteer's real input arriving on a kernel device; that needs the VM.
- **Tests**: add a file under `tests/` that observes the result (a pixel, a position, a process state, a timestamp), the way `tests/e2e.py` does. An effect whose `start` returns without error has not been shown to do anything. Name it `test_*.py` if it needs only the container, or `e2e_*.py` if it drives the running system through the operator connection, and `tools/mvp test` runs it with the rest. `tools/mvp test <file>` runs just one.

## Known limits

- Server state is in memory. Restarting the server resets wallets.
- Cookies are not marked `Secure`, because the MVP is served over plain HTTP on localhost or a LAN. A public deployment needs HTTPS and that flag.
- The operator token is printed by `tools/mvp up` and stored in `.mvp.env`, which is ignored by git. Do not show the operator panel on the projector.
- `tools/mvp up --lan` lets anyone on that network open the phone page and try the operator login. Run it only on a network you control, and `tools/mvp down` afterwards.
