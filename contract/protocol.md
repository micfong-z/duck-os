# Control protocol, as implemented in the MVP

JSON text frames over WebSocket. This is the subset of the design in [docs/research/control.md](../docs/research/control.md#protocol) that the MVP actually speaks. Change this file in the same commit as any change to a message, and post on the board, because three streams depend on it.

Every frame carries `"v": 1` and a type `"t"`. Frames that expect an answer carry an `id` (agent link) or a `cid` (phones and operator). `ts` is the sender's wall clock and is informational: no decision may depend on it.

## Agent to server (`GET /agent`, header `Authorization: Bearer <agent token>`)

| `t` | Fields | Meaning |
|---|---|---|
| `hello` | `agent {name, version}`, `min_epoch`, `manifest {effects[]}`, `state` | First frame after connecting |
| `state` | `seq`, `min_epoch`, `held`, `active[] {activation, effect, params, remaining_ms, paused}` | Sent on every change and every 3 s as the heartbeat. The agent's state always wins. `paused` is true while a solo effect (`terminal.fake_rm`) has the screen to itself: the effect is stopped but still active, its time limit still running, and it starts again when the solo show is over. While a solo show plays, every `enable` is refused with `busy`. When the show is over the solo effect itself ends (`reason: "played"`) |
| `ack` | `re` (the command `id`), `ok`, then `activation`, `applied`, `remaining_ms` or `code`, `msg` | Answer to every command |
| `event` | `kind: "ended"`, `activation`, `effect`, `reason` | `reason` is `ttl`, `disabled`, `stop_all`, `deadman`, `panic`, `shutdown`, or `played` (a solo effect whose show is over) |
| `event` | `kind: "resync_request"` | The volunteer pressed F9 in the desktop. The server decides whether a challenge starts |
| `event` | `kind: "joke"`, `ms` | The desktop shows "jk we got you" (the end of `terminal.fake_rm`) for `ms`. Every phone and the board show JK WE GOT YOU as long (`room.joke_ms`). Sent by an effect through `core.emit` |
| `event` | `kind: "challenge_result"`, `challenge`, `target`, `beats`, `need`, `hits`, `misses`, `score`, `passed`, `mean_abs_ms`, `offsets_ms[]` | A challenge is over. `score` is hits minus misses, so mashing Space does not pay. Taps are timed on the agent's clock, on the true key before any troll transforms it |

A manifest entry:

```json
{ "id": "input.key_lag", "name": "Keyboard lag", "description": "Every keystroke arrives late.",
  "category": "input", "exclusive_group": "key-time", "tier": 2,
  "params": { "delay_ms": { "min": 100, "max": 1500, "default": 600, "unit": "ms" } },
  "default_duration_ms": 15000, "max_duration_ms": 30000, "cooldown_ms": 20000 }
```

An entry may also carry `unlock_after` (optional, default 0): phones only get that effect once this many trolls have run in the room (see Phones). `terminal.fake_rm` has 5. The room's `unlock_after` setting (see Operator) stands in for any value from 1 to 998, so by default (0) the rm -rf is on the phones from the start; 0 and 999 or more (operator-only) are never overridden.

Every entry carries `solo` (true only for `terminal.fake_rm`; a missing field means false): a solo effect has the screen to itself while it plays, and its activation ends by itself once its show is over.

Every entry carries `ambient`: `null` (or missing) for an ordinary troll, `"round"` or `"random"` for one of the OS's own effects, which the server turns on by itself during a round (see Rounds), or `"always"` for one it keeps on all the time, round or not. Phones and the board never get an ambient effect.

`ack` error codes: `unknown_effect`, `busy` (a solo effect, `terminal.fake_rm`, is playing: nothing new starts until it is over), `held`, `stale_epoch`, `exclusive_conflict`, `duplicate_activation` (an `enable` named an activation that is already running: it is refused, never replaced, so the running one stays under every stop path), `plugin_error`, `unknown_type`, `challenge_running`.

## Server to agent

| `t` | Fields | Meaning |
|---|---|---|
| `welcome` | `epoch`, `heartbeat_ms`, `deadman_ms` | Answer to `hello` |
| `enable` | `id`, `epoch`, `activation`, `effect`, `params`, `ttl_ms` | Start an effect. The agent clamps `params` to the manifest ranges and `ttl_ms` to the effect's `max_duration_ms` and to 60 s (10 min during a round). `activation` is `a_<boot>_<n>`: `<boot>` is random per server start, so ids never repeat across a server restart (the agent's effects outlive one). The server waits up to 9 s for an `enable`'s ack (3 s for other commands), since the rm -rf pauses every troll and opens a terminal before it answers. If no ack comes in time, whoever asked is told `agent_timeout` and refunded, and the server sends `disable` for that activation, so it never plays after all |
| `disable` | `id`, `epoch`, `activation` | Stop one activation |
| `stop_all` | `id`, `epoch`, `hold` | Stop everything. The agent raises its `min_epoch` to `epoch` and rejects any later `enable` with a lower one. With `hold`, every `enable` is refused until `resume` |
| `resume` | `id`, `epoch` | Release a hold |
| `pong` | `re` | Answer to a `state` heartbeat |
| `round` | `id`, `on` | A round is on: the agent raises its time limit to 10 min (`ROUND_MAX_TTL_MS`), so trolls stay on until resynced. Off cuts running effects back to their normal limit. Every stop path is unchanged. The agent reports `round` in every `state`. After `hello`, the server sends `round` with its own state when either side has a round on, so an agent left in round mode by a restarted server hears it is over |
| `challenge` | `id`, `challenge`, `target`, `bpm`, `beats`, `tolerance_ms`, `need` | Start a resync challenge: beat 0 comes 2 s after the agent receives it. The ack carries `challenge`, `starts_in_ms`, `lasts_ms`, or the code `challenge_running` or `held`. While it runs, Space presses go to the challenge, not the desktop. Stop-all and panic cancel it with no result |
| `test_mode` | `id`, `on` | Temporary. Raises the agent's time limit to one hour. Refused with `test_mode_not_allowed` unless the agent was started with `OOS_ALLOW_TEST_MODE=1`. Off cuts running effects back to their normal limit. The agent reports `test_mode` in every `state` |

The agent repeats the stored `ack` for a command `id` it has already seen and does nothing else. With no frame from the server for 10 s it stops everything (`reason: "deadman"`) and keeps reconnecting.

## Phones (`POST /api/join`, then `GET /ws?role=player` with the session cookie)

| Direction | `t` | Fields |
|---|---|---|
| Phone to server | `buy` | `cid`, `effect` |
| Phone to server | `fix` | `cid` |
| Server to phone | `result` | `cid`, `ok`, `code` |
| Server to everyone | `snapshot` | `room`, `menu[]`, `active[]`, `feed[]`, and `you` for phones |

A phone sends an effect id and nothing else. Parameters and durations come from the manifest. A `fix` (Re-sync) ends the oldest troll on screen that has been on for at least 3 s: never one paused for a solo show, never the solo effect itself. While a solo effect is active, or any troll is `paused`, it is refused with `busy` and costs nothing. `result` codes: `ok`, `insufficient_credits`, `cooldown`, `busy`, `already_active`, `exclusive_conflict`, `paused`, `held`, `agent_offline`, `agent_timeout`, `rate_limited`, `nothing_to_fix`, `not_available`.

Locked trolls: a `snapshot`'s `room.trolls` counts the trolls that have started this round, from anyone (phones, the operator, rounds, penalties), except ambient ones. Phones and the board get only the effects whose `unlock_after` is at most `room.trolls`; a phone that buys a locked one gets `not_available`. The operator's menu lists everything, and the operator, rounds and penalties can fire a locked troll. `op.reset_round` sets the count back to 0. Each `menu[]` entry carries its `unlock_after` and `ambient` (only the operator's menu has ambient entries).

JK WE GOT YOU: a `snapshot`'s `room.joke_ms` is how long the pages still show JK WE GOT YOU (0 when nothing is joking), counted from when the snapshot was made. The agent's `event` `kind: "joke"` sets it to its `ms`, capped at 10 s; STOP ALL, panic, `op.reset_round`, a round starting, the end of `terminal.fake_rm`, and the agent going or coming back set it to 0. It is ignored while everything is held.

Page effects: while an effect id is in `active[]` and not `paused`, the phone page adds a class to its `<html>`: `display.color_swap` swaps its colours round (`fx-colour`, the board too), `display.flip` turns it upside down (`fx-flip`), and `input.reverse_typing` makes its text read backwards (`fx-backwards`). The class goes the moment the id leaves `active[]`, the page loses its link, everything is held, or the desktop is offline (it has reverted by then); JK WE GOT YOU goes then too. Never on the operator panel.

Each `active[]` entry in a `snapshot` carries `paused`: true while a solo effect (`terminal.fake_rm`) has the screen to itself and that troll is stopped until it is over (from the agent's `state`). Its countdown keeps running.

Times in a `snapshot` are relative (`remaining_ms`, `cooldown_ms`), measured when it was built. Clients count down locally from the moment they receive it.

Every page's socket has its own sender, so a page that stops reading (a phone out of the hotspot's range) never holds up the others. A page that cannot take one snapshot within 5 s (`SEND_TIMEOUT_S`) is cut off; pages reconnect by themselves.

## Operator (`POST /api/op/login`, then `GET /ws?role=operator`; or a bearer token)

`op.stop_all` (it ends a round too: `room.round.on` goes false, and Resume does not bring the trolls back; start a new round deliberately), `op.resume` (if a round is still on, after the panic chord, the next troll waits a full step), `op.pause {on}`, `op.fire {effect, params?, ttl_ms?}`, `op.disable {activation}`, `op.reset_round` (wallets, cooldowns, the challenge cooldown and the troll count that unlocks locked trolls), `op.config {max_concurrent?, round_step_s?, unlock_after?, challenge_cooldown_s?, cooldown_scale?, solo_rebuy_s?}` (see Console settings below), `op.round {on}`, `op.challenge` (the same as the volunteer pressing F9), and the temporary `op.test_mode {on}` (free purchases and re-syncs; effects stay on if the agent allows it). A `snapshot`'s `room` carries `test_mode` and `no_expiry`, and `cap`: the number of effects that may run at once right now (`max_concurrent`, or 8 during a round). Pages should show fullness against `cap`, not `max_concurrent`. `POST /api/op/stop_all` does the same as `op.stop_all` over plain HTTP.

Console settings (issue #115): four more `op.config` fields, each optional, a JSON number, clamped to its range. They last until changed: `op.reset_round`, a new round, STOP ALL and `tools/demo reset` keep them (a server restart goes back to the defaults). A `snapshot`'s `room` reports each one under the same name.

| Field | Default | Range | What it does |
|---|---|---|---|
| `unlock_after` | 0 | 0-998 | Trolls that must run before a locked troll reaches the phones. It stands in for a manifest `unlock_after` of 1 to 998 (`terminal.fake_rm`'s 5); an entry at 0, or at 999 or more (operator-only), keeps its own. Each `menu[]` entry still carries the manifest's own `unlock_after` |
| `challenge_cooldown_s` | 20 | 0-300 | How long F9 recharges after a passed or failed challenge (the 20 s under Rounds) |
| `cooldown_scale` | 1 | 0-4 | Multiplies each troll's own `cooldown_ms` when it ends: 0 lets phones rebuy at once. The `menu[]` `cooldown_ms` (time left) is the scaled one |
| `solo_rebuy_s` | 180 | 0-900 | In a round, the least wait before phones can buy a solo effect again (`SOLO_ROUND_COOLDOWN_S` under Rounds). Its own `cooldown_ms` times `cooldown_scale` applies too, whichever is longer; 0 leaves only that |

A new value applies to cooldowns and recharges that start after it; New round (`op.reset_round`) clears the running ones. In these four fields anything but a finite number (a string, `true`, `null`, NaN, Infinity) answers `bad_params`, as does a `max_concurrent` or `round_step_s` that cannot be read as a number, or Infinity. A refused `op.config` changes nothing, not even its good fields.

## Rounds and the resync challenge

A round is the volunteer against the OS. Every `round_step_s` (default 30) the server fires the next troll that fits, from `BASE_TROLLS` in `server/oos_server.py` (mildest first), then any other effect in the manifest. If a troll cannot start (`plugin_error` or `unknown_effect`, such as `window.drift` with no window open), the same step tries the next one (up to 4), and rounds and penalties skip that effect for 60 s (`FAILED_REST_S`), or until a new round or `op.reset_round`: a round never stalls on one broken troll. A troll still cooling down, or that the volunteer resynced in the last 120 s (`RESYNC_REST_S`), goes to the back of the order: it only comes back when nothing else fits. During a round every troll, including audience purchases, is asked for `ROUND_TTL_MS`, so it stays on until it is resynced or the round ends. The one-shots that rounds never escalate (`NEVER_ESCALATE`: `display.freeze`, `terminal.fake_rm`) are the exception: the Frozen screen keeps what was asked or its own default (8 s), never more than its own `max_duration_ms`, and a solo effect is the other exception: in a round or test mode too it is asked for no more than its own `max_duration_ms` (55 s for `terminal.fake_rm`, the same for an agent that sends no `solo` flag), and it ends by itself once its show is over. When it ends during a round, phones can buy it again only after `SOLO_ROUND_COOLDOWN_S` (180 s) or `op.reset_round`. Ending a round disables everything, and so does STOP ALL, which ends the round too.

The volunteer presses F9, and the server targets the newest troll on screen (not paused, not a solo effect), leaving out the one-shots in `NEVER_ESCALATE` (the Frozen screen ends by itself before a challenge could) unless nothing else is on. While a solo effect is active, or any troll is `paused` (an agent without the `solo` flag), F9 (and `op.challenge`) is refused with `busy`, and the feed says why once. A pass (score ≥ `need`) disables that troll, and the round's next troll waits a full step after it and is a different one (see above). A fail fires one penalty troll: `terminal.fake_rm` with a 3% chance if the manifest has it, otherwise a random effect that fits. The feed says `PENALTY!` only when one can start (otherwise "no room for a penalty", or "No penalty could start this time" if every try failed). A pick that cannot start, or that a phone's buy turned on in the meantime, gives way to the next one (up to 6); `busy`, `held`, `stale_epoch` or no answer from the agent ends the tries. After a pass or a fail the next challenge waits 20 s, and F9 during that wait puts one "Resync recharging" line in the feed, however often it is pressed; a challenge that was cancelled (STOP ALL, the panic chord) or lost (no result from the agent) does not hold F9 back. The panic chord in the desktop cancels a running challenge on the server too. No new troll escalates while a challenge runs: when one starts in a round, the countdown moves back once by the challenge's length (plus 1 s for the result), and the next troll never lands within 3 s of a challenge ending.

Ambient effects (manifest `ambient`) are the OS's own. Phones and the board never get them (a phone that buys one gets `not_available`); the operator sees them and can fire them. They never count towards `room.trolls`, a round never escalates to one and a penalty never draws one, and F9 and a phone's Re-sync skip them unless nothing else is on. When a round starts, the server turns on every `"round"` one (by The OS, feed "Always on: X") with the round's time limit; one that cannot start (`plugin_error`, `unknown_effect`) is said once in the feed and the round goes on, and one that is only held back (the rm -rf playing, a full room, no answer) comes on as soon as it can. Resume after the panic chord, and an agent that reconnects mid-round, turn them on again. STOP ALL and End round clear them, and the next Start round turns them on again. A `"random"` one comes on (by The OS, worded like any OS troll) at a random moment 20-50 s after Start round, then 90-180 s after it last ended, each time for its own default duration; never while held, while a challenge runs or a solo effect plays, nor in a full room (it tries again 5 s later), and after Resume it waits a full step like the round's next troll. `"round"` and `"random"` ambient effects count towards the round's cap like any troll.

An `"always"` ambient effect (the shell trolls) is on whenever the agent is online, the game isn't held and no solo effect plays, round or not: the server turns it on when the agent connects, after Resume and after End round, and again whenever a time limit ends it (reason `ttl`). STOP ALL, the panic chord and the dead-man (all held) keep it off until Resume; an operator Stop keeps it off until the next of those. It is invisible to the room: never in the player's or board's `active[]`, no feed line, and it takes no slot (neither `room.cap` nor `room.round.full` counts it). The operator's `active[]` lists it, so it can be stopped.

A `snapshot`'s `room` carries:

- `round`: `on`, `step_s`, `next_troll_ms`, and `full` (true while a round is at its cap: a due step adds nothing until a slot frees, so show "waiting for a free slot" rather than the countdown)
- `challenge`: the running one, or the last result for 6 s. Its fields are `id`, `state` (`running`, `passed`, `failed`, `lost` or `cancelled`), `by`, `target`, `bpm`, `beats`, `need`, `score`, `hits`, `misses`, `mean_abs_ms`, `penalty`, `first_beat_in_ms`, `interval_ms` and `ready_in_ms`

`first_beat_in_ms` is the server's estimate of the agent's beat 0, to within the ack's one-way latency, measured when the snapshot was built. A page can draw beats from it. Inside the guest, draw from `agent/oos_agent/challenge.py` instead (one process, one clock).

## Board (`GET /ws?role=board`)

Read-only: it receives `snapshot` and anything it sends is ignored.
