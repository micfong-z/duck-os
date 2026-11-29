# Remote control UI: structure

What each page shows in each state, and what it may send. This is the fixed part of the redesign: art directions change how it looks, never what is on it. The visual design lives in [remote-ui.md](remote-ui.md) once chosen.

The three pages are the phone page (`web/index.html`), the board (`web/board.html`) and the operator panel (`web/operator.html`). Every state below has a fixture in `web/fixtures/` (see [Fixtures](#fixtures)).

## Who looks at what

| Page | Who | Where | Distance and time | What they need in one glance |
|---|---|---|---|---|
| Phone | Audience members, 1 to 300 | Their own phone, often one-handed, often on mobile data | 30 cm; a few seconds between looks | How many credits I have, what I can buy right now, and what my tap did |
| Board | The whole room | Full screen on a second display or projector, next to the VM window on the main projector | 3 to 15 m; read in about 2 s | How to join, what is running right now and for how long, who did it, and the round and challenge drama |
| Operator | One teammate | A phone or laptop, never on the projector | Under pressure, mid-show | STOP ALL, is the desktop online, what is running, and fire or stop anything |

## Shared rules

- **Single files.** Each page is one HTML file with its CSS and JS inline. The server has no static route, and `desktop.html` is served from another port. Pages may embed inline SVG and data URIs. No CDN, no web fonts, no external images, no emoji (the stage browser runs on Linux and may have no emoji font). Use system font stacks and test with a wide fallback.
- **Readable first.** Contrast at least 4.5:1 for body text and 3:1 for large text. Every number that changes (credits, seconds, scores) uses tabular figures.
- **No flashing.** Nothing may flash more than three times a second (WCAG 2.3.1), and no large area may flip between dark and light. Motion is slow and decorative. Honour `prefers-reduced-motion: reduce` by removing all non-essential movement.
- **The QR code is untouched.** Dark modules on a white field with the full quiet zone. No tint, filter, rotation, glitch or animation on it, or it stops scanning. Decorate around it, not on it.
- **The theme is "out of sync".** Offsets, misregistration and things slightly off their beat are on-theme, but the information itself must be crisp and aligned. Nothing a viewer has to read may be glitched.
- **Times count down locally.** A snapshot's times are relative (`remaining_ms`, `cooldown_ms`, `next_troll_ms`, `first_beat_in_ms`, `ready_in_ms`) and were measured when it was built. A page subtracts the time since that snapshot arrived. More than 300 s remaining means "until stopped", so show that, not a countdown.
- **Beats off the guest are decorative.** The board and phone learn `first_beat_in_ms` over the network, so they can be off by the network delay. They may pulse on the beat but must not ask anyone to tap along to them.

## The data

Every page receives the same `snapshot` (see [contract/protocol.md](../../contract/protocol.md)):

- `room`: `agent_online`, `paused`, `held`, `max_concurrent`, `fix_price`, `test_mode`, `no_expiry`, `players`, `round` (`on`, `step_s`, `next_troll_ms`), `challenge` (`id`, `state`, `by`, `target`, `bpm`, `beats`, `need`, `score`, `hits`, `misses`, `mean_abs_ms`, `penalty`, `first_beat_in_ms`, `interval_ms`, `ready_in_ms`) or null
- `menu[]`: `effect`, `name`, `description`, `category` (`input`, `display`, `system`, `terminal`), `tier` (1 to 3), `price` (20, 40, 80), `duration_ms`, `cooldown_ms`, `active`
- `active[]`: `activation`, `effect`, `name`, `by`, `remaining_ms`. `by` is a nickname, `Operator`, `The OS` (a round troll) or `Penalty`
- `feed[]`: the last 8 lines, oldest first, each `{n, text}`. `n` only grows, so a page can tell which lines are new
- `you` (phone only): `nick`, `credits` (cap 100, plus 1 a second)

## Phone page

**Sends:** `POST /api/join` on load; WebSocket `/ws?role=player`; `{"t":"buy","effect":<id>}`; `{"t":"fix"}`. Shows the `result` codes it gets back. Reconnects on drop and when the tab becomes visible again.

**Always visible**

1. Who I am: my generated nickname.
2. My credits: the biggest number on the screen, rising one a second between snapshots, capped at 100.
3. The room state, in one short line: how many effects are running out of the cap, or why I can't buy.

**The menu: one card per effect**, grouped or ordered so the cheap ones are easy to find. Each card shows the name, the description, the tier (as intensity, not just a number), the duration, and one button. The button is the card's only control, at least 44 px tall, reachable with a thumb. Its state is one of:

| State | Shows | Tappable |
|---|---|---|
| Affordable | the price | yes |
| Too expensive | the price, plus how many seconds until affordable | no |
| Running | ON and seconds left (or "until stopped") | no |
| Cooling down | seconds until available | no |
| Cap reached | "full" or similar, room-wide | no |
| Blocked by room | held, paused or offline (see below) | no |
| Test mode | "free" in place of the price | yes |

**Re-sync**: one button, pinned in reach, that pays `fix_price` to end the oldest effect. Disabled when nothing is running or I can't afford it.

**Feedback after a tap**: a short toast. Map every `result` code to plain words: `insufficient_credits`, `cooldown`, `busy`, `already_active`, `exclusive_conflict`, `paused`, `held`, `agent_offline`, `agent_timeout`, `rate_limited`, `nothing_to_fix`, `not_available`. A successful buy should feel good: the board will announce it, and the phone can say so.

**Room states** replace the status line and disable buying: `held` ("everything is stopped for a moment"), `paused` ("the operator has paused the audience"), offline ("the desktop is offline"), connecting or reconnecting. Test mode is a visible banner ("rehearsal: everything is free").

**Round and challenge** (new): when a round is on, show it ("round on: a new troll every 30 s"). During a challenge, show what is happening: the volunteer is fighting back against `target`, then the result (`RESYNCED` with the score, or `OUT OF SYNC` plus the penalty). The phone does not take part in the challenge.

**Recent feed**: the last few lines, smaller, below the menu.

**Widths**: 320 px to 430 px portrait first; it must also work landscape and on a tablet.

## Board

**Sends:** nothing. Reads `GET /api/info` (`join_url`) and `GET /qr.svg`, and WebSocket `/ws?role=board`. Reconnects forever.

**Standalone, full screen, 1920×1080**, on its own display. It is not beside the desktop: the VM window is on the main projector. (The old `?desktop=` iframe option can stay as a secondary layout but is not the design target.)

**Two layouts, switched automatically:**

- **Join**: the QR code as large as the screen allows (at least 60% of the height), the join address in large text underneath for people whose camera won't scan, the title, and how many phones have joined. Shown when nothing has happened for a while: no effect running, no round, no challenge, for 20 s.
- **Live**: shown as soon as anything is running or a round is on. It must answer, readably from the back of the room:
  1. What is running right now: each active effect's name in big type, who did it, and a countdown (a bar and seconds, or "until stopped"). Up to `max_concurrent` (3) at once, sometimes 4 to 5.
  2. The latest event, as a single big announcement that holds for about 3 s, then joins the feed. "Wobbly Otter unleashed KEYBOARD LAG (15 s)" is the template.
  3. The round, when on: "next troll in 12 s", shown as a countdown.
  4. The challenge, when one runs: what the volunteer is fighting (`target`), the beat (decorative), and then a big result: RESYNCED with the score and average offset, or OUT OF SYNC with the penalty. Results hold for the 6 s the server keeps them.
  5. A smaller QR code and the join address, always, for late joiners.
  6. The feed: the last few lines.
  7. Status: phones joined; desktop online or OFFLINE.

Keyboard shortcuts on the board window (it is run by the team): `J` forces Join, `L` forces Live, `A` returns to automatic.

**Room states:** `held` (a calm, unmissable "PAUSED FOR A MOMENT" or "BACK IN SYNC" state, never alarming); `paused` (small note); offline (clear "desktop offline" banner); test mode (a visible "REHEARSAL" marker, so nobody presents in it).

**Readability gate:** at 30% scale (a 576×324 screenshot) the effect names, countdown seconds and the announcement must still be readable.

## Operator panel

**Sends:** `POST /api/op/login`; WebSocket `/ws?role=operator`; `POST /api/op/stop_all` (STOP ALL, over plain HTTP so it works when the socket is down); and these WebSocket messages, every one of which must stay available: `op.resume`, `op.pause {on}`, `op.reset_round`, `op.test_mode {on}`, `op.config {max_concurrent}`, `op.config {round_step_s}`, `op.round {on}` (the "Start round" button sends `op.reset_round` first, then `op.round`), `op.challenge`, `op.fire {effect}`, `op.disable {activation}`.

**Layout priority**, top to bottom:

1. **STOP ALL**: the largest control, pinned so it is always on screen, red, no confirmation.
2. **Health**: desktop online or OFFLINE, phones joined, and the room state (live, held, paused, test mode, round). Held must be loud, with **Resume** right next to it.
3. **Running now**: each active effect with who, time left, and its own Stop.
4. **Show controls**: Start or End round; round step (10, 20, 30, 45, 60 s); Resync challenge (with the challenge state and result); Pause or open audience; Max at once (1 to 5); New round (reset wallets and cooldowns); Test mode (temporary, visibly different, dashed).
5. **Fire an effect**: every effect, with tier, category, duration and cooldown, one Fire each. Disabled while running, held or offline.
6. **Log**: the feed.

**Login**: one field and one button. A wrong token says so.

**Widths**: works on a phone (430 px) one-handed and on a laptop (1280 px), where it may use two columns.

## Fixtures

`web/fixtures/<name>.json` holds one state each, built by `web/fixtures/make_fixtures.py` from snapshots recorded off a real server (`web/fixtures/captured.jsonl`). `index.json` lists them. A fixture is `{name, title, notes, join_url, snapshot, toast?}`. `toast` is a result code the phone page should show as if a tap had just been refused.

| Fixture | State |
|---|---|
| `idle` | Nothing running, 50 credits, 37 phones |
| `empty` | No phones, empty feed |
| `busy` | 3 of 3 running, cap reached |
| `cooldown` | Four effects cooling down, one running |
| `broke` | 12 credits, nothing affordable, refused tap toast |
| `rich` | 100 credits, the cap |
| `held` | STOP ALL holding |
| `paused` | Audience paused |
| `offline` | Desktop offline |
| `test_mode` | Rehearsal, free, until stopped |
| `round` | Round on, next troll in 12 s, three trolls until stopped |
| `challenge_running` | Challenge starting, beat 0 in 1.2 s |
| `challenge_mid` | The same challenge halfway |
| `challenge_passed` | RESYNCED, score 7, 48 ms |
| `challenge_failed` | OUT OF SYNC, score 3, 183 ms, penalty `rm -rf /` |
| `challenge_lost` | The result never came |
| `crowded` | 287 phones, longest text, cooldowns and a full cap |

**Fixture mode.** Every page accepts `?fixture=<name>`. It then fetches `fixtures/<name>.json` relative to itself, renders that snapshot, freezes the clock (no countdown moves), opens no WebSocket and sends nothing. The board uses `fixtures/qr.svg` and the fixture's `join_url`. `&layout=join` or `&layout=live` forces a board layout. `&t=<ms>` advances the frozen clock by that much, for animation stills. The operator page shows the panel, not the login, unless the fixture is named `login`.

Screenshot sizes: phone 390×844 and 320×640; board 1920×1080; operator 430×932 and 1280×800.
