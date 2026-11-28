# Control protocol, as implemented in the MVP

JSON text frames over WebSocket. This is the subset of the design in [docs/research/control.md](../docs/research/control.md#protocol) that the MVP actually speaks. Change this file in the same commit as any change to a message, and post on the board, because three streams depend on it.

Every frame carries `"v": 1` and a type `"t"`. Frames that expect an answer carry an `id` (agent link) or a `cid` (phones and operator). `ts` is the sender's wall clock and is informational: no decision may depend on it.

## Agent to server (`GET /agent`, header `Authorization: Bearer <agent token>`)

| `t` | Fields | Meaning |
|---|---|---|
| `hello` | `agent {name, version}`, `min_epoch`, `manifest {effects[]}`, `state` | First frame after connecting |
| `state` | `seq`, `min_epoch`, `held`, `active[] {activation, effect, params, remaining_ms}` | Sent on every change and every 3 s as the heartbeat. The agent's state always wins |
| `ack` | `re` (the command `id`), `ok`, then `activation`, `applied`, `remaining_ms` or `code`, `msg` | Answer to every command |
| `event` | `kind: "ended"`, `activation`, `effect`, `reason` | `reason` is `ttl`, `disabled`, `stop_all`, `deadman`, `panic` or `shutdown` |

A manifest entry:

```json
{ "id": "input.key_lag", "name": "Keyboard lag", "description": "Every keystroke arrives late.",
  "category": "input", "exclusive_group": "key-time", "tier": 2,
  "params": { "delay_ms": { "min": 100, "max": 1500, "default": 600, "unit": "ms" } },
  "default_duration_ms": 15000, "max_duration_ms": 30000, "cooldown_ms": 20000 }
```

`ack` error codes: `unknown_effect`, `held`, `stale_epoch`, `exclusive_conflict`, `plugin_error`, `unknown_type`.

## Server to agent

| `t` | Fields | Meaning |
|---|---|---|
| `welcome` | `epoch`, `heartbeat_ms`, `deadman_ms` | Answer to `hello` |
| `enable` | `id`, `epoch`, `activation`, `effect`, `params`, `ttl_ms` | Start an effect. The agent clamps `params` to the manifest ranges and `ttl_ms` to the effect's `max_duration_ms` and to 60 s |
| `disable` | `id`, `epoch`, `activation` | Stop one activation |
| `stop_all` | `id`, `epoch`, `hold` | Stop everything. The agent raises its `min_epoch` to `epoch` and rejects any later `enable` with a lower one. With `hold`, every `enable` is refused until `resume` |
| `resume` | `id`, `epoch` | Release a hold |
| `pong` | `re` | Answer to a `state` heartbeat |
| `test_mode` | `id`, `on` | Temporary. Raises the agent's time limit to one hour. Refused with `test_mode_not_allowed` unless the agent was started with `OOS_ALLOW_TEST_MODE=1`. Off cuts running effects back to their normal limit. The agent reports `test_mode` in every `state` |

The agent repeats the stored `ack` for a command `id` it has already seen and does nothing else. With no frame from the server for 10 s it stops everything (`reason: "deadman"`) and keeps reconnecting.

## Phones (`POST /api/join`, then `GET /ws?role=player` with the session cookie)

| Direction | `t` | Fields |
|---|---|---|
| Phone to server | `buy` | `cid`, `effect` |
| Phone to server | `fix` | `cid` |
| Server to phone | `result` | `cid`, `ok`, `code` |
| Server to everyone | `snapshot` | `room`, `menu[]`, `active[]`, `feed[]`, and `you` for phones |

A phone sends an effect id and nothing else. Parameters and durations come from the manifest. `result` codes: `ok`, `insufficient_credits`, `cooldown`, `busy`, `already_active`, `exclusive_conflict`, `paused`, `held`, `agent_offline`, `agent_timeout`, `rate_limited`, `nothing_to_fix`, `not_available`.

Times in a `snapshot` are relative (`remaining_ms`, `cooldown_ms`), measured when it was built. Clients count down locally from the moment they receive it.

## Operator (`POST /api/op/login`, then `GET /ws?role=operator`; or a bearer token)

`op.stop_all`, `op.resume`, `op.pause {on}`, `op.fire {effect, params?, ttl_ms?}`, `op.disable {activation}`, `op.reset_round`, `op.config {max_concurrent}`, and the temporary `op.test_mode {on}` (free purchases and re-syncs; effects stay on if the agent allows it). A `snapshot`'s `room` carries `test_mode` and `no_expiry`. `POST /api/op/stop_all` does the same as `op.stop_all` over plain HTTP.

## Board (`GET /ws?role=board`)

Read-only: it receives `snapshot` and anything it sends is ignored.
