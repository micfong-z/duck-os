# Remote control and audience system: research findings

Track: architecture, protocol, hosting, fake donation board, on-screen alerts, security.
Researched 2026-11-28. Evidence labels used throughout:

- `docs: <url>` = the vendor page was fetched in this session and the number comes from it.
- `(third-party)` = blog or community source, fetched or seen in search snippets only.
- `(unverified)` = from memory or inference, not checked in this session. Test before relying on it.
- `(est.)` = my estimate or arithmetic.

## Verdict

1. **Architecture:** one authoritative "room" server on the public internet. The agent in the VM dials OUT to it over WSS; phones, projector board and operator panel connect to the same origin. The agent re-validates everything (allow-list, clamps, TTL, dead-man) and never trusts the server.
2. **Hosting, primary:** Cloudflare Worker + ONE SQLite-backed Durable Object (free plan), serving the static pages and the WebSocket from one origin. No documented connection cap, no cold start, TLS on 443. PartyKit's hosted platform is dead (shut down 23 Oct 2026), so use plain Durable Objects.
3. **Fallback ladder (same code, only URL and QR change):** (a) venue Wi-Fi bad: phones use mobile data, laptop tethers, still the cloud server; (b) free quota exhausted or a bad deploy: same Worker under `wrangler dev` on the laptop behind a cloudflared named tunnel; (c) no internet or Cloudflare down: laptop LAN, operator phone plus scripted presets only.
4. **Stack:** TypeScript server (room logic as a pure module), three no-build static pages (phone, board, operator), Python agent client, a Python fake agent, and a `contract/` folder (JSON Schema + fixtures) frozen in hour 1.
5. **Protocol:** plain JSON over WebSocket everywhere. Relative `ttl_ms` counted on the agent's monotonic clock, idempotency ids, a stop `epoch` so stop-all is sticky, and "agent state wins" on reconnect.
6. **Game:** "Tug-of-war donation board". Fake credits (start 50, +1/s, cap 100) are pledged into per-effect pools whose goal scales with audience size; tiers cost 20/40/80 for 20/15/10 s; max 3 concurrent and 1 per category; Team Chaos funds effects, Team Sync funds fixes; a Desync meter ends in a 12 s finale then forced calm.
7. **Presentation:** a host-side browser "board" page beside the VM window, never inside the guest. Full-screen QR join slide first, auto-assigned nicknames, no login, no free text.
8. **Safety:** phones can only pick an effect id from a fixed list (no parameters, no text); secrets never in the QR URL; stop-all has a cloud path AND a local path; nothing that flashes more than 3 times per second is purchasable.

## Hosting comparison

The audience will be on mixed networks (eduroam, guest Wi-Fi, 4G/5G), so the join URL must be public HTTPS on port 443. That alone rules out LAN-only as the primary.

### (a) Cloud-hosted control server

| Option | Free-tier numbers | 300 phones? | Setup (est.) | Stage failure modes | Verdict |
|---|---|---|---|---|---|
| **Cloudflare Workers + Durable Objects** | Workers Free: 100,000 requests/day, 10 ms CPU per HTTP request, resets 00:00 UTC, over-limit gives Error 1027. docs: https://developers.cloudflare.com/workers/platform/limits/ . Durable Objects Free: 100,000 requests/day, 13,000 GB-s duration/day, SQLite backend only, 5 M rows read/day, 100,000 rows written/day, 5 GB. Each WebSocket connect = 1 request; incoming WS messages billed 20:1; outgoing messages and protocol pings free. docs: https://developers.cloudflare.com/durable-objects/platform/pricing/ . Soft limit 1,000 requests/s per object; WS message size 32 MiB; DO CPU 30 s per request. docs: https://developers.cloudflare.com/durable-objects/platform/limits/ . "Requests to static assets are free and unlimited." docs: https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/ | Pass. No per-object connection cap is documented (the docs say "thousands of clients per instance"; exact maximum not stated: unverified). | 30 to 45 min to first deploy | Daily request cap can be burned by a flood or by heavy load-testing on demo day; a deploy drops every socket; in-memory state is lost on eviction unless persisted | **Primary** |
| PartyKit (hosted) | Docs state "Deploys stop on 16 October and the platform shuts down on 23 October 2026." docs: https://docs.partykit.io/ | n/a | n/a | Already shut down as of today | **Dead.** PartyServer on your own Cloudflare account is the successor; plain Durable Objects are enough for one room |
| Fly.io | Fetch summary of the pricing page: free plan includes "$5 of usage every month" once a card is added; shared-cpu-1x 256 MB "$2.19/month". docs: https://docs.fly.io/about/pricing (summarised by the fetch tool, not re-read; verify) | Pass (plain process, your own connection limits) | 30 to 60 min (Dockerfile, card) | Machine restart loses memory state; needs a card | Best choice if the team insists on a Python server |
| Render (free web service) | Spins down after 15 min without inbound traffic, about 1 min to spin up, 750 instance hours/month, 0.1 CPU / 512 MB. WebSocket messages count as traffic. docs: https://render.com/docs/free | Unverified. 0.1 CPU is the risk; must load-test | 20 to 40 min | Cold start on stage; CPU starvation during fan-out | Not recommended |
| Railway | Trial: one-time $5 grant. Free: $1 usage/month, 0.5 GB RAM, 1 vCPU. Hobby: $5/month including $5 usage. docs: https://docs.railway.com/reference/pricing/plans | Pass on Hobby (unverified at 300) | 20 to 40 min | Credit runs out; restart loses state | Acceptable paid alternative |
| Vercel Functions | "WebSockets are available on all plans". A connection is pinned to one instance; "New WebSocket connections are not guaranteed to reach the same Vercel Function instance"; state must live in an external store; connections close at the function's maximum duration. docs: https://vercel.com/docs/functions/websockets (last updated 2026-08-10) | Fails the design: one room needs shared memory, so it needs Redis as well | 45+ min with Redis | Clients split across instances see different state | Not recommended |
| Firebase Realtime DB (Spark) | 100 simultaneous connections. docs: https://firebase.google.com/docs/database/usage/limits | **Fail** | n/a | Phone 101 cannot connect | No |
| Supabase Realtime (Free) | 200 concurrent connections, 100 messages/s, 100 channel joins/s. docs: https://supabase.com/docs/guides/realtime/limits | **Fail** at 300 | n/a | Connections refused above 200 | No |
| Ably (free) | Fetch summary: 6,000,000 messages/month, 500 concurrent connections, 500 channels. docs: https://ably.com/docs/platform/pricing/free (summarised, not re-read) | Pass on count | 30 min | Fan-out multiplies message count; third moving part | Not needed |
| Pusher Channels (Sandbox) | 100 concurrent connections, 200k messages/day; one publish to 50 subscribers counts as 51. docs: https://pusher.com/channels/pricing/ | **Fail** | n/a | Phone 101 refused | No |

Managed pub/sub (Firebase, Supabase, Ably, Pusher) does not remove the server: credits, rate limits, the allow-list and the agent link still need one authoritative process.

### (b) Server on the demo laptop behind a tunnel

| Option | Limits | 300 phones? | Stage failure modes | Verdict |
|---|---|---|---|---|
| cloudflared **quick tunnel** (trycloudflare.com) | "Each Quick Tunnel supports up to 200 in-flight requests" (then 429); "Quick Tunnels do not support Server-Sent Events (SSE)"; "no uptime guarantee"; hostname changes every start; no account needed. docs: https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/trycloudflare/ | **Unverified, likely fail.** The docs do not say whether an open WebSocket counts as an in-flight request. Assume it does until load-tested | Random long URL; new QR every restart; 429s above the cap | Emergency only, small audience |
| cloudflared **named tunnel** on your own domain | Needs a domain on Cloudflare. The 200 in-flight cap is documented for quick tunnels specifically; that it does not apply to named tunnels is my inference (unverified) | Probably pass (unverified; load-test) | Whole audience path depends on the laptop's uplink | **Fallback (b)** |
| ngrok free | 1 GB transfer out/month, 20,000 HTTP requests/month, 5,000 TCP connections/month, 4,000 HTTP requests/min, 3 online endpoints, one dev domain. Browser GETs get an interstitial page until "Visit" is clicked. docs: https://ngrok.com/docs/pricing-limits/free-plan-limits/ | **Fail**: the interstitial breaks the 10-second join and the monthly quota is small | Interstitial on every phone | No |
| Tailscale Funnel | Ports 443, 8443, 10000 only; DNS name under `tailnet-name.ts.net`; "non-configurable bandwidth limits" (no numbers given); available on all plans. docs: https://tailscale.com/kb/1223/funnel . WebSocket support is not stated on that page (unverified) | Unverified | Unknown bandwidth cap; long URL | No |

### (c) LAN only

| Option | Reality | Verdict |
|---|---|---|
| Venue Wi-Fi LAN | Client isolation is a standard feature on guest and BYOD networks and blocks phone-to-laptop traffic (vendor description: https://documentation.meraki.com/MR/Firewall_and_Traffic_Shaping/Wireless_Client_Isolation ). Whether this venue enables it is unknown; assume yes. Captive-portal guest SSIDs and mobile-data users cannot reach a LAN address at all | Fail as primary |
| Phone hotspot LAN | Apple: the number of devices "depends on your carrier and iPhone model" (https://support.apple.com/en-uk/HT204023 ); community reports say 3 to 5 (third-party). Android caps not verified. Either way far below 100 | Last-resort only, a handful of phones |

### University Wi-Fi realities (what to test on arrival)

- From a phone on each network the audience will use (eduroam, guest SSID, 4G/5G): load the join page, confirm the WebSocket connects (the page shows a green dot), measure tap-to-board latency.
- From the demo laptop and from inside the VM: confirm an outbound WSS connection to the server stays up for 10 minutes.
- Assume client isolation and do not plan any phone-to-laptop traffic on venue Wi-Fi.
- Outbound WSS on 443 to a large CDN is the path most likely to be allowed (inference, unverified for this venue). Tunnel domains such as `trycloudflare.com` are more likely to be filtered on campus networks (unverified).

### Latency (qualitative, unverified: measure tap-to-board on site)

- **Cloud edge (Workers, Fly London, Railway, Render):** one hop from each phone to a nearby point of presence; expect tens of milliseconds on Wi-Fi and 50 to 150 ms on mobile data. The agent adds one more hop from the VM. Well under the 1 s that makes an alert feel "caused by my tap". Give the Durable Object a western-Europe location hint so it is not created far away (unverified detail; check the Durable Objects data-location docs).
- **Laptop behind a tunnel:** every phone packet goes edge -> tunnel -> laptop uplink and back. Adds the venue uplink twice and makes the laptop's Wi-Fi the bottleneck for 300 sockets. Still sub-second when the uplink is healthy; worst when it is not.
- **LAN:** lowest latency (single-digit ms) but reachable by almost nobody.
- For this demo latency is not the deciding factor: all three are fast enough. Reachability and connection caps decide.

### Recommended primary and fallback ladder

The rule: every rung runs the **same server code**; only the base URL changes, and the board page generates the QR from `location.origin`, so it follows automatically.

| Rung | Trigger | What runs where | What the audience does |
|---|---|---|---|
| 0. Primary | Normal | Worker + Durable Object on Cloudflare; agent dials out from the VM | Scan QR on any network |
| 1. Wi-Fi bad | Venue Wi-Fi or captive portal fails | Unchanged. Laptop tethers to a team phone (only the agent socket and the board page need it: a few kB/s) | Use mobile data |
| 2. Quota exhausted or a bad deploy | Error 1027, broken production deploy | `wrangler dev` on the laptop (same code in the local runtime; listening on all interfaces needs the `--ip` flag: unverified, check `wrangler dev --help`) + cloudflared named tunnel. Note: the tunnel is also Cloudflare, so this rung does NOT cover a Cloudflare-wide incident; for that go to rung 3 | Scan the new QR |
| 3. No internet at all, or Cloudflare down | No signal in the room | `wrangler dev` on the laptop, travel router or hotspot, plain `http://` and `ws://`. Needs a `LAN_MODE` config flag that omits the cookie's `Secure` attribute, otherwise browsers drop the session cookie and joins fail silently | Operator phone and a few front-row phones; run the scripted presets |
| 4. Nothing works | | Pre-recorded 60 s video of a rehearsal | Watch |

Pre-demo tasks for the ladder: buy the short domain and put it on Cloudflare (needed for the named tunnel and for the short QR URL), create the named tunnel once, and rehearse rungs 2 and 3 once each.

Insurance worth $5: the Workers Paid plan removes the daily request cap problem (pricing not fetched in this session: verify on https://developers.cloudflare.com/workers/platform/pricing/ ). Decide before demo day, not on stage.

Request budget on the free plan (est.): each phone costs about 2 Worker requests and 2 Durable Object requests (join POST + WS upgrade), plus 1 request per 20 messages it sends. 300 phones sending 60 taps each is roughly 600 + 900 = 1,500 requests per counter. A full-scale rehearsal is cheap; an HTTP flood is what burns the cap.

Duration budget (est.): 13,000 GB-s/day divided by 0.128 GB is about 28 hours of one object being awake per day, assuming billing at 128 MB (unverified). A 3.5 hour session costs about 1,600 GB-s. Do not leave agents connected to several rooms around the clock.

## Architecture

```mermaid
flowchart LR
  subgraph AUD["Audience"]
    P["Phones x 100-300<br/>index.html"]
  end
  subgraph CF["Public server (Cloudflare edge, primary)"]
    W["Worker<br/>static pages, /api/join, token checks, routes /ws and /agent"]
    R[("Durable Object: room<br/>sessions, credits, pools, rate limits,<br/>active effects, operator config")]
    W --> R
  end
  subgraph HOST["Demo laptop, host OS (projected)"]
    B["Board page<br/>QR, alerts, timers, meter"]
    K["Local panic path<br/>host hotkey or VM pause"]
    subgraph VM["Linux VM (guest)"]
      A["Agent daemon<br/>allow-list, clamp, TTL, dead-man"]
      E["Effect plugins<br/>(other tracks)"]
      A --> E
    end
    K -.-> A
  end
  O["Operator phone<br/>panel + STOP"]
  FA["Fake agent<br/>(dev and CI only)"]
  P <-->|"WSS /ws role=player, signed cookie"| W
  B <-->|"WSS /ws role=board, read-only"| W
  O <-->|"WSS /ws role=operator, operator token"| W
  A -->|"dials out: WSS /agent, agent token"| W
  FA -.->|"same protocol"| W
```

Components and responsibilities:

| Component | Owns | Never does |
|---|---|---|
| Agent (in VM, Python) | The effect registry (the only allow-list that matters), parameter clamping, TTL timers on a monotonic clock, dead-man, local panic, the manifest | Accept an effect id it does not have in code; run anything derived from a message string |
| Room server (one Durable Object) | Sessions, credits, pools, cooldowns, concurrency cap, rate limits, operator config, the alert feed, translating `effect + level` into bounded params | Forward raw client JSON to the agent |
| Phone page | Join, show menu and wallet, send `pledge` / `sync` | Send parameters, text, or secrets |
| Board page (host browser) | QR, active-effect timers, alert queue, meter, leaderboard | Send anything (read-only socket) |
| Operator panel (another device) | Enable/disable, ceilings, pause, stop-all, presets, calm mode | Live in the VM |

Design rules that follow from the hard limits:

- **Two independent stop paths.** Cloud path: operator panel -> server -> agent `stop_all`. Local path: something on the host that does not need the internet (a host hotkey that signals the agent, or simply pausing/resetting the VM). The local path is a contract for the VM-platform and input tracks.
- **Agent state wins.** After any reconnect the agent reports what is actually running and the server adopts it. The server never replays a missed `enable` late.
- **One origin.** Pages and WebSocket come from the same origin; the server checks the `Origin` header on upgrade and uses `SameSite` cookies.
- **Cross-track contracts** (please pass on):
  1. Network effects must exempt the agent's control connection (separate cgroup, mark or port exclusion).
  2. The clock effect must not move the real system clock far enough to break TLS certificate validation on reconnect, and must not affect the agent's TTL timers (the agent uses `time.monotonic()`).
  3. Input effects must leave a raw panic chord readable by the agent before any remapping.
  4. Every plugin exposes `start(params)`, `stop()` and is idempotent on `stop()`.

## Protocol

Plain JSON text frames over WebSocket. Every message has an envelope:

```json
{ "v": 1, "t": "enable", "id": "c_01JD8Z3K7Q", "ts": 1764331200123 }
```

- `v`: protocol version. A mismatch closes the socket with code 4400.
- `t`: message type.
- `id`: unique per message. Command ids are idempotency keys: the receiver keeps the last 256 and answers a repeat with the original ack without acting again.
- `ts`: sender wall-clock in ms. Informational only. **No decision may depend on it**, because one effect changes the VM clock.

### Agent -> server

`hello` (first frame; the agent token is sent in the `Authorization: Bearer` header of the upgrade request, not in the URL):

```json
{
  "v": 1, "t": "hello", "id": "m_1",
  "agent": { "name": "desync-agent", "version": "0.3.0", "boot": "b_7f3a" },
  "min_epoch": 12,
  "manifest": {
    "rev": "sha256:9c1e...",
    "effects": [
      {
        "id": "input.keyboard_lag",
        "name": "Keyboard lag",
        "description": "Keystrokes arrive late",
        "category": "input",
        "exclusive_group": "keyboard",
        "tier": 2,
        "params": {
          "delay_ms": { "type": "int", "min": 50, "max": 800, "default": 300, "unit": "ms" }
        },
        "levels": [
          { "id": "mild",  "label": "150 ms", "params": { "delay_ms": 150 } },
          { "id": "spicy", "label": "400 ms", "params": { "delay_ms": 400 } }
        ],
        "default_duration_ms": 15000,
        "max_duration_ms": 30000,
        "min_on_ms": 3000,
        "cooldown_ms": 30000,
        "price": 40,
        "safety": { "audience_allowed": true, "photosensitive": false, "loud": false }
      }
    ]
  },
  "state": { "seq": 0, "active": [] }
}
```

`ack` (reply to every command, `re` is the command id):

```json
{ "v": 1, "t": "ack", "id": "m_2", "re": "c_01JD8Z3K7Q", "ok": true,
  "activation": "a_981", "applied": { "delay_ms": 300 }, "remaining_ms": 15000 }
```

```json
{ "v": 1, "t": "ack", "id": "m_3", "re": "c_01JD8Z3K7R", "ok": false,
  "code": "stale_epoch", "msg": "enable epoch 11 < min_epoch 12" }
```

Error codes: `unknown_effect`, `bad_params`, `stale_epoch`, `held`, `busy`, `exclusive_conflict`, `plugin_error`. If a value was clamped, `ok` is true and `applied` shows the real value.

`state` (full snapshot; sent on every change and every 3 s as the heartbeat):

```json
{ "v": 1, "t": "state", "id": "m_9", "seq": 42, "min_epoch": 12, "held": false,
  "active": [
    { "activation": "a_981", "effect": "input.keyboard_lag",
      "params": { "delay_ms": 300 }, "remaining_ms": 11250 }
  ],
  "health": { "plugins_failed": [] } }
```

`event` (edge notifications so the server can free a slot immediately):

```json
{ "v": 1, "t": "event", "id": "m_10", "kind": "ended",
  "activation": "a_981", "effect": "input.keyboard_lag",
  "reason": "ttl" }
```

`reason` is one of `ttl`, `disabled`, `stop_all`, `deadman`, `panic`, `error`.

### Server -> agent

```json
{ "v": 1, "t": "welcome", "id": "s_1", "epoch": 12, "heartbeat_ms": 3000, "deadman_ms": 10000 }
```

```json
{ "v": 1, "t": "enable", "id": "c_01JD8Z3K7Q", "epoch": 12, "activation": "a_981",
  "effect": "input.keyboard_lag", "params": { "delay_ms": 300 }, "ttl_ms": 15000 }
```

```json
{ "v": 1, "t": "disable", "id": "c_01JD8Z3K80", "epoch": 12, "activation": "a_981" }
```

```json
{ "v": 1, "t": "stop_all", "id": "c_01JD8Z3K81", "epoch": 13, "hold": true }
```

```json
{ "v": 1, "t": "resume", "id": "c_01JD8Z3K82", "epoch": 13 }
```

```json
{ "v": 1, "t": "pong", "id": "s_7", "re": "m_9" }
```

Agent rules (the safety core; these hold even against a hostile server):

1. Unknown `effect` -> nack. Params clamped to the registry's `min`/`max`. `ttl_ms` clamped to the effect's `max_duration_ms` and to a global 60 s. `ttl_ms` is mandatory: there is no "forever".
2. TTLs run on `time.monotonic()`. They fire with or without a connection.
3. `stop_all` disables everything and sets `min_epoch = epoch`. Any `enable` with a lower epoch is rejected (`stale_epoch`), so commands that were in flight before the stop cannot resurrect effects. With `hold: true` every enable is rejected until `resume`.
4. Dead-man: if nothing arrives from the server for `deadman_ms` (10 s), disable everything with reason `deadman`, then keep reconnecting with backoff 0.5 s -> 8 s plus jitter.
5. On reconnect send a fresh `hello` with current `state`. The server adopts it: entries it does not know are shown as "unknown"; entries it expected but that are missing are closed.
6. A repeated command `id` returns the stored ack and does nothing.
7. At most one agent connection is live per room. While the current agent is healthy (a frame within the last 10 s), a second authenticated agent is **rejected** with close code 4409; it does not replace the first, otherwise two auto-reconnecting agents kick each other in a loop. The operator panel has a "drop agent" button for the rare takeover. Development uses a separate room (`/r/dev`, its own agent token) so fake agents never touch the show room.

Epoch resync: on every `hello` the server sets `epoch = max(server_epoch, hello.min_epoch)` and adopts the agent's `held` flag from its first `state`. Without this, a server that lost its state (eviction, or a switch to a fallback rung) would restart at epoch 0 and every `enable` would be rejected as `stale_epoch`. The server also persists its epoch in the snapshot.

Server rules: mark the agent offline when its socket closes or no frame has arrived for 10 s; while offline, pause purchases (never take credits for something that cannot happen) and show "AGENT OFFLINE" on the board.

### Phone <-> server

Join over HTTP so the session cookie can be `HttpOnly`:

```
POST /api/join            -> 200, Set-Cookie: sid=<payload>.<hmac>; HttpOnly; Secure; SameSite=Strict; Max-Age=14400
```

```json
{ "you": { "nick": "Wobbly Otter", "team": "chaos", "credits": 50 }, "ws": "/ws" }
```

The cookie payload carries `{sid, nick, team, iat}` signed with a server secret, so a server restart can rebuild the session (credits reset to the start value).

Phone -> server:

```json
{ "v": 1, "t": "pledge", "cid": "5b0c7c1e-...", "effect": "input.keyboard_lag", "amount": 10 }
```

```json
{ "v": 1, "t": "sync", "cid": "9d2f...", "action": "fix", "amount": 10 }
```

```json
{ "v": 1, "t": "reroll", "cid": "17aa..." }
```

`pledge` names an effect only. There is one pool per effect, and the level that fires is the single level the operator has published for that effect (default: the first in the manifest), shown in the menu as `level`. `sync.action` is `fix` (end the oldest active effect) or `shield`; each has its own pool.

Server -> phone:

```json
{ "v": 1, "t": "result", "cid": "5b0c7c1e-...", "ok": true,
  "you": { "credits": 40, "credits_at": 1764331200500 } }
```

```json
{ "v": 1, "t": "result", "cid": "9d2f...", "ok": false, "code": "insufficient_credits" }
```

Codes: `insufficient_credits`, `cooldown`, `armed`, `not_available`, `paused`, `agent_offline`, `rate_limited`, `duplicate`, `wrong_team`, `room_closed`.

Public snapshot, broadcast to players and the board, coalesced to at most 2 per second:

```json
{
  "v": 1, "t": "snapshot", "server_now": 1764331200500,
  "room": { "open": true, "paused": false, "calm": false, "agent_online": true,
            "scale": 50, "players": 287, "max_concurrent": 3 },
  "wallet_rules": { "start": 50, "cap": 100, "regen": 5, "regen_every_ms": 5000 },
  "menu": [
    { "effect": "input.keyboard_lag", "name": "Keyboard lag", "category": "input", "tier": 2,
      "level": { "id": "mild", "label": "150 ms" },
      "goal": 2000, "pool": 1340, "state": "open", "cooldown_until": 0, "duration_ms": 15000 }
  ],
  "active": [
    { "activation": "a_981", "effect": "input.keyboard_lag", "name": "Keyboard lag",
      "by": "Wobbly Otter", "others": 41, "expires_at": 1764331215500 }
  ],
  "sync": { "fix": { "goal": 1500, "pool": 300 },
            "shield": { "goal": 3000, "pool": 0, "cooldown_until": 0, "active_until": 0 } },
  "meter": 62,
  "teams": { "chaos": { "players": 191, "landed": 18200 }, "sync": { "players": 96, "landed": 6100 } },
  "feed": [ { "n": 77, "kind": "fired", "effect": "input.keyboard_lag", "by": "Wobbly Otter", "others": 41 } ],
  "top": [ { "nick": "Wobbly Otter", "team": "chaos", "landed": 320 } ]
}
```

Notes:

- Countdown timers are driven by `expires_at` and `server_now`; clients compute their own clock offset and tick locally. No per-second broadcasts.
- Wallet regeneration is computed, not pushed: `credits = min(cap, credits + regen * floor((now - credits_at) / regen_every_ms))` on both sides.
- Full snapshots (2 to 4 kB) are simpler and self-healing; deltas are not needed at this scale.
- `feed[].n` is a monotonically increasing number so the board plays each alert exactly once, even after a reconnect.

### Operator <-> server

The operator token is typed or pasted once, exchanged at `POST /api/op/login` for an `HttpOnly` cookie. Commands (WebSocket, role `operator`):

```json
{ "v": 1, "t": "op.set_effect", "cid": "o1", "effect": "display.flip", "purchasable": false, "level": "mild" }
{ "v": 1, "t": "op.config", "cid": "o2", "tier_ceiling": 2, "intensity_ceiling": 0.6, "max_concurrent": 2, "scale_override": null, "teams": true }
{ "v": 1, "t": "op.pause", "cid": "o3", "on": true }
{ "v": 1, "t": "op.stop_all", "cid": "o4", "hold": true }
{ "v": 1, "t": "op.calm", "cid": "o5", "on": true }
{ "v": 1, "t": "op.fire", "cid": "o6", "effect": "input.keyboard_lag", "params": { "delay_ms": 300 }, "ttl_ms": 10000 }
{ "v": 1, "t": "op.preset", "cid": "o7", "preset": "tutorial" }
{ "v": 1, "t": "op.open", "cid": "o8", "on": true }
{ "v": 1, "t": "op.reset_round", "cid": "o9" }
```

Stop-all also exists as plain HTTP, `POST /api/op/stop_all` with the operator cookie or bearer token, so it works from `curl` or a phone shortcut when the socket is flaky.

### Phone-side transport: WebSocket vs Socket.IO vs SSE + POST

| | Plain WebSocket | Socket.IO | SSE + POST |
|---|---|---|---|
| Works on Durable Objects | Yes, native | Not natively (it is its own protocol: "Socket.IO is NOT a WebSocket implementation", docs: https://socket.io/docs/v4/ ) | Yes, but each POST is a full billed request instead of 1/20, and an open stream keeps the object awake |
| Works through a quick tunnel | Not stated in docs (unverified) | Same | **No**: "Quick Tunnels do not support Server-Sent Events" |
| Reconnect and resync | Write about 20 lines: backoff + take the next snapshot | Built in (reconnect, buffering, acks, long-polling fallback; client 10.4 kB gzipped per the same docs page) | Built into EventSource |
| Extra weight | None | Library on both ends; long-polling needs sticky routing | Two code paths |
| Fit at 300 clients | Trivial load | Trivial load | Trivial load |

**Choice: plain WebSocket.** The snapshot-on-connect design makes reconnection trivial, so Socket.IO's extras buy little, and SSE is ruled out by the tunnel fallback and by request billing. Do not add HTTP polling as a fallback on the free plan: 300 phones polling every 3 s is 6,000 requests/min and would exhaust 100,000/day in about 17 minutes (est.).

Client reconnect rules: backoff 0.5 s -> 5 s with jitter; reconnect on `visibilitychange` (phones suspend sockets when locked or backgrounded); show a visible "reconnecting" state.

## Game design options

The capacity fact that drives everything: with at most 3 effects at once and 10 to 20 s durations, a 3 to 4 minute demo has room for roughly 25 to 40 activations. With 300 phones, individual purchases mean most people never see theirs land.

### Option A: individual donation board (Crowd Control style)

Each phone has a wallet and buys an effect outright; purchases queue; alerts name the buyer.

- For: simplest to build and explain; the strongest "donation alert" feel; ideal for 3 to 10 phones at a judging table.
- Against: does not scale. At 300 phones the queue is permanently full and about 85% of buyers are refunded or wait forever. A handful of fast tappers own the show.

### Option B: chaos vote (Chaos Mod / Twitch Plays "democracy")

Every 20 s the server offers 3 or 4 effects; everyone votes; the winner fires.

- For: scales to any audience; perfectly paced; trivial anti-abuse (one vote per session per round).
- Against: no credits, no alerts with nicknames, no personal agency. It is a poll, not a donation board. Twitch Plays Pokémon shows the voting mode is the less loved one.

### Option C: tug-of-war donation board with crowdfunded pools

Wallets as in A, but credits are **pledged** into a per-effect pool. The pool's goal is the effect's price multiplied by a scale factor that follows audience size. When a pool fills, the effect fires and the alert credits the top contributor "+ N others". Team Chaos funds effects, Team Sync funds fixes, and a shared Desync meter builds to a finale.

- For: one mechanic that degrades gracefully. With 1 to 6 phones the scale factor is 1 and it behaves exactly like Option A; with 300 it behaves like a set of hype trains. Everyone's tap moves a visible bar. Abuse is bounded by global caps.
- Against: more server logic than A (pools, scale factor, teams). Mitigated by building it in layers.

## Recommended game design

**Option C, built in layers so that Option A is the shippable midpoint.** All numbers below are starting values to tune in rehearsal; every one of them is an operator-adjustable config field.

### Layers (build order)

| Layer | Content | Demo-able alone? |
|---|---|---|
| 0 | Operator panel fires and stops effects, stop-all, board shows timers | Yes (no audience) |
| 1 | Wallets, buy outright, cap, cooldowns, alerts with nickname (Option A, scale = 1) | Yes |
| 2 | Pools with scale factor; "+ N others" attribution | Yes, stage-ready |
| 3 | Teams, fixes, Desync meter, finale, leaderboard | The full show |

### Credits

| Item | Value |
|---|---|
| Starting balance | 50 |
| Regeneration | +5 every 5 s (1 credit/s) |
| Wallet cap | 100 |
| Pledge sizes | tap = 10; "all in" = everything, limited to what the pool still needs |
| Per-session action rate | token bucket: 5 actions/s, burst 10 |
| Refunds | none needed; credits are fake and pools never expire within a round |

### Menu, prices by intensity, durations, cooldowns

| Tier | Feel | Examples (other tracks supply the real list) | Base price | Duration | Per-effect cooldown after it ends | Meter |
|---|---|---|---|---|---|---|
| 1 Nudge | Noticeable, harmless | clock wrong, 150 ms audio delay | 20 | 20 s | 20 s | +6 |
| 2 Glitch | Clearly impairing | 300 ms keyboard lag, inverted scroll | 40 | 15 s | 30 s | +9 |
| 3 Meltdown | Brutal but brief | mirrored mouse, flipped screen | 80 | 10 s | 60 s | +14 |
| Sync: Fix | Ends the oldest active effect (respects `min_on_ms`) | | 30 | instant | 5 s global | -4 |
| Sync: Shield | No new activations start | | 60 | 8 s | 45 s global | 0 |

- The stronger the effect, the shorter it runs. That keeps the volunteer able to make progress.
- Each effect defines at most 3 fixed `levels` in the manifest. The operator publishes one level per effect at a time (default: the first); each step up multiplies the price by 1.5. Phones never choose a level and never send numbers.

### Scaling to the room

- `goal = base_price x S`, with `S = max(1, round(active_players / 6))`, recomputed every 10 s. `active_players` = open player sockets.
- Why this works (est.): income is 1 credit/s per player, so activations per minute is about `360 / mean_base_price` at any audience size. With a 2:1 Chaos:Sync split and a mean chaos price of 40, that is about 6 chaos activations and 4 fixes per minute, an average of 1 to 2 effects on screen.
- Opening rush: starting balances fill about 5 pools in the first seconds; 3 fire and 2 wait armed. That is the intended strong start.
- The operator has a pace knob (`scale_override`): if the show is dead, lower it; if it is a mess, raise it.

### Caps that keep it watchable

| Cap | Value |
|---|---|
| Concurrent effects | 3 (operator can set 1 to 5) |
| Per category (`exclusive_group`) | 1, so two display transforms never stack |
| Gap between activation starts | at least 3 s, so each alert can be read |
| Waiting | a full pool is "armed" and fires when a slot and its category are free, oldest first. Armed pools are the queue; no separate queue, no expiry logic |
| Same effect | cannot re-arm until its cooldown ends |
| Hard ceiling per effect | the agent's `max_duration_ms` and the global 60 s TTL |

### Team Sync vs Team Chaos

- Auto-assigned on join, 2 Chaos : 1 Sync. No choosing (almost everyone would pick Chaos).
- **Sync is reactive only**: it can fix and shield, but cannot drain chaos pools. A symmetric tug-of-war with equal income settles at "nothing happens", which is the worst outcome on stage.
- With fewer than 8 active players, or with the operator's `teams: false`, everyone gets both tabs.

### Community goal: the Desync meter

- 0 to 100. Chaos activations add (+6/+9/+14 by tier), fixes subtract 4, passive decay of 1 every 10 s. A `meter_gain` multiplier is an operator config field.
- Expected timing (est.): the opening rush (about 5 activations) adds roughly +45 in the first 20 s; after that about 6 activations, 4 fixes and decay net roughly +32 per minute. The meter therefore fills about 2 minutes after doors open, which matches the run sheet. Verify in rehearsal with the fake agent and scripted phones.
- At 100: **TOTAL DESYNC**. A preset combination of up to 4 effects (one per category) for 12 s with a full-width banner, then a forced 15 s **RESYNC**: everything off, purchases paused, meter back to 0. That calm is the natural moment for the pitch line.
- The operator can trigger the finale manually and can disable it.

### Alerts and leaderboard

- Alert text: `Wobbly Otter + 41 others unleashed MIRRORED MOUSE (10 s)`. Fix alert: `Team Sync restored the keyboard (Calm Heron + 12 others)`.
- One alert at a time, 3 s each, queued, with a short non-startling sound. Drop to "N more" if more than 5 are waiting.
- Leaderboard: top 5 by "credits landed" (credits pledged into pools that fired), plus team totals.

### Fairness and anti-abuse behind one NAT

IP-based limits are useless here: eduroam and carrier NAT put most phones behind a few addresses.

| Measure | Detail |
|---|---|
| Session identity | HMAC-signed, `HttpOnly`, `Secure`, `SameSite=Strict` cookie set by `POST /api/join`. No account, no token in the URL |
| Per-session limits | action token bucket (5/s), wallet cap, idempotency `cid` (60 s window) |
| **Global limits (the binding ones)** | concurrency cap 3, one per category, 3 s start gap, per-effect cooldowns, at most 20 activations/min |
| Fresh-session farming | A script can mint sessions for fresh starting credits, and a cookie cannot stop that. So: keep the starting balance small relative to scaled goals; limit joins globally (token bucket: burst 150, then 20 per second, so a whole room scanning within the join slide is never throttled; 600 sessions total); let the operator rotate the room code in the join URL; let the operator raise `scale_override` or pause. The worst a farmer achieves is "pools fill faster", which is bounded by the global caps |
| Nicknames | Generated only: adjective + animal from a vetted list (about 50 x 50), 3 rerolls. No typed names, no chat, no free text anywhere on the projector |
| Optional | Cloudflare Turnstile on join (not researched in this session) |

### Stage run sheet (3 to 4 minutes)

| Time | Stage | Operator |
|---|---|---|
| 0:00 | Join slide: full-screen QR. Presenter explains in 2 sentences | Preset "tutorial": one tier-1 effect so the audience sees cause and effect |
| 0:30 | Doors open, opening rush | Watch pace; adjust `scale_override` |
| 0:30 to 2:30 | Volunteer tasks: type a sentence, do a sum in the calculator, drag a file, rename it | Tier ceiling up to 3 after the first minute |
| about 2:30 | TOTAL DESYNC, then RESYNC | Trigger manually if the meter is short |
| 2:45 | Calm mode: pitch and architecture | Calm mode on |

For table-side judging: teams off, scale 1, a 60 s round.

## On-screen layout

### Where to draw

| Place | Verdict | Why |
|---|---|---|
| Inside the guest as an overlay | **No** | It would be flipped, delayed or recoloured by the display effects, could be hit by input effects, and puts the QR code at the mercy of the thing being scrambled |
| Host browser page beside the VM window | **Yes (primary)** | Zero extra software; always readable; survives a guest crash; the page is the same `board.html` served by the room server |
| OBS (window capture of the VM + browser source), fullscreen projector | Optional | Adds scenes (join, live, calm, "technical difficulties"), alerts over the picture, and records the demo video. One more thing to break; only if someone already knows OBS. The board page works unchanged as a browser source (Streamlabs alert boxes are delivered the same way: https://streamlabs.com/obs-widgets/alert-box ) |

### Single projector, 1920 x 1080, mirrored from the laptop

```
+--------------------------------------------------+---------------------+
|                                                  |  JOIN  desync.xyz   |
|                                                  |  [    QR  320px   ] |
|                                                  +---------------------+
|        VM window (guest at 1440 x 1080, 4:3)     |  DESYNC  [#####---] |
|                                                  +---------------------+
|                                                  |  ACTIVE             |
|                                                  |  Keyboard lag  11s  |
|                                                  |  Wrong clock    4s  |
|                                                  +---------------------+
|                                                  |  ALERT (one at a    |
|                                                  |  time, 3 s)         |
|                                                  +---------------------+
|                                                  |  CHAOS 18k | SYNC 6k|
+--------------------------------------------------+---------------------+
        1440 px                                          480 px
```

- The board has three modes switched from the operator panel: **join** (QR full screen), **live** (the rail above), **calm** (rail collapses to the QR and "in sync").
- QR size: a common rule of thumb is that scan distance is about 10 times the code's width (unverified). For a back row 15 m away that means a code about 1.5 m wide on the wall, which is why the join slide is full screen for the first 30 s. Keep the small QR in the rail afterwards for late joiners near the front.
- Always print the URL in text under the QR for people whose camera will not scan.
- Light background, dark modules, a quiet zone of 4 modules, error correction M.
- Timers are bars that shrink, plus seconds. Colour by team.
- Alerts animate with a slide or fade only. No flashing.

### QR, URL and the join flow

- **Short URL = sparser QR = easier to scan from far away.** A short custom domain is worth a few pounds; otherwise `https://<name>.<account>.workers.dev` works out of the box. Do not use a public URL shortener (an extra hop that can be blocked or show an interstitial).
- Trick (unverified, from memory of the QR spec): QR "alphanumeric mode" covers `0-9 A-Z $%*+-./:` and space, so an all-uppercase URL such as `HTTPS://DESYNC.XYZ/J/ABCD` encodes more compactly. Hostnames are case-insensitive; make the path case-insensitive on the server. Test with iOS and Android cameras first.
- Libraries (not fetched; pick one and vendor the file, do not load from a CDN on stage): browser `qrcode-generator` or `qrcode` (npm), `uqr`; Python `segno` or `qrcode`. Generate in the board page from `location.origin` so every fallback rung gets the right code automatically.
- Join flow, target under 5 s to the first tap:
  1. Scan. The page is one HTML file under about 50 kB, inline CSS and JS, no web fonts, no framework download.
  2. The page calls `POST /api/join` on load. No button, no form.
  3. The server assigns nickname and team, sets the cookie, the page opens the WebSocket and renders the menu.
  4. A 2 s toast: "You are Wobbly Otter, Team Chaos. Tap to pledge." Reroll is optional.
- Returning or refreshing reuses the cookie. If the room is not open the page says "starting soon" and retries.

## Operator panel

Runs on a phone or second laptop, never in the VM. One page, big touch targets, works one-handed.

| Control | Behaviour |
|---|---|
| **STOP ALL** (red, pinned to the top, no confirmation) | `stop_all` with `hold: true`; bumps the epoch; pauses audience input; board shows "RESYNCING". A separate "Resume" releases it |
| Agent status | online/offline, last heartbeat age, active effects with remaining time and a per-effect "stop" |
| Open / close doors | Whether joins and pledges are accepted at all. Default closed |
| Pause audience | Freezes pledges and pools; running effects finish on their TTL |
| Calm mode | stop-all + pause + board to calm layout, in one tap. For the pitch |
| Effect list | Per effect: purchasable on/off, fire now (bounded sliders from the manifest), last error |
| Tier ceiling | 1, 2 or 3. Effects above it disappear from the menu |
| Intensity ceiling | 0 to 100%. Scales the usable top of every numeric range: `max_allowed = min + ceiling x (max - min)` |
| Max concurrent | 1 to 5 |
| Pace | `scale_override` slider and "auto" |
| Teams | on/off |
| Presets | `tutorial` (one mild effect, audience closed), `warm-up` (tier 1 only, cap 2), `full chaos` (tier 3, cap 3), `finale` (fires TOTAL DESYNC), `calm` |
| Round | reset wallets, pools, meter and leaderboard |
| Board mode | join / live / calm |
| Room code | rotate (invalidates the old join URL) |
| Kick | remove a session; block new joins for N seconds |

Rehearse the red button with the volunteer watching, so they have seen it work.

## Tech stack and repo layout

### Choices

| Decision | Choice | Reason |
|---|---|---|
| Languages | Two: Python for the agent, TypeScript for server and pages | The agent needs python-evdev / python-xlib. The server shares far more surface with the three web pages than with the agent, and Durable Objects are TypeScript. The contract folder bridges the two |
| Server | Cloudflare Worker (routing, cookies, tokens, static assets) + one Durable Object | See hosting. Keep the game rules in a pure module `room.ts`: `(state, event, now) -> { state, outbound[] }`. It unit-tests without any runtime and could be re-hosted under Node or Bun in an hour if Cloudflare is abandoned |
| State | In memory in the Durable Object, JSON snapshot written to its storage on change (debounced to 1 write per 2 s), reloaded in the constructor | Survives eviction and deploys. Well inside 100,000 rows written/day |
| Timers | Prefer lazy time maths (`expires_at`, computed wallets) and agent `event`s over `setInterval`; use a Durable Object alarm for the few scheduled moments (finale end, shield end) | Timers prevent hibernation (docs: https://developers.cloudflare.com/durable-objects/best-practices/websockets/ ). Staying awake during the show is affordable; it just should not be the default all day |
| Sockets | WebSocket Hibernation API (`acceptWebSocket`, tags for role), per-socket attachment for `{role, sid}` (limit 16,384 bytes per the same docs page) | Recommended API; gives `getWebSockets(tag)` for fan-out |
| Front end | Three static pages, no build step. Vanilla JS, or Preact + htm from a vendored file | Fast, tiny, works offline in LAN mode. No CDN dependencies |
| Agent client | `websockets` (asyncio) in Python, one small module `agent/control/` | Reconnect loop, idempotency LRU, TTL on `time.monotonic()` |
| Alternative | If the team wants one language: Starlette/FastAPI + uvicorn, single process, on Fly.io (London region), same process on the laptop for fallback | Same protocol and contract. Decide in the first hour and do not mix |

### Repo layout

```
contract/
  protocol.md              # this document's Protocol section, kept current
  schemas/*.schema.json    # JSON Schema for every message type and the manifest
  fixtures/*.json          # valid and invalid examples; both sides test against them
  manifest.example.json    # 6 to 8 fake effects across categories and tiers
server/
  src/worker.ts            # routes, cookies, tokens, Origin check
  src/room-do.ts           # Durable Object adapter: sockets, storage, alarms
  src/room.ts              # pure game logic (credits, pools, caps, meter)
  src/room.test.ts
  wrangler.jsonc
web/
  index.html               # phone
  board.html               # projector
  operator.html            # operator panel
  vendor/                  # qr lib, preact+htm if used
agent/
  control/                 # WS client, registry validation, TTL, dead-man
  effects/                 # plugins (other tracks)
tools/
  fake_agent.py            # see below
  loadtest/phones.mjs      # N fake phones
```

### Who works in parallel

| Person | Hours 0 to 2 | Then |
|---|---|---|
| A (server) | Freeze `contract/` with B and C | `room.ts`, Durable Object, deploy |
| B (web) | Freeze `contract/` | Phone page, board, operator panel against the deployed server + fake agent |
| C (agent core) | Freeze `contract/`; `agent/control/` | Effect plugin API, dead-man, panic path |
| D (effects) | Effect plugins against C's API | More effects, manifest entries, safety review |

Nobody needs the VM to build the web side, and nobody needs the web side to build effects.

### The fake agent

`tools/fake_agent.py` imports the real `agent/control/` client and plugs in a dummy registry loaded from `contract/manifest.example.json`. It therefore tests the real protocol code.

- Connects, sends `hello`, obeys `enable` / `disable` / `stop_all`, runs real TTL timers, prints a live table of "active effects".
- Flags to rehearse failure: `--nack-rate 0.1`, `--ack-delay-ms 800`, `--drop-every 30s`, `--freeze` (stops heartbeats to trigger offline handling), `--clock-jump` (proves TTLs ignore wall time).
- Used by B all day, and in CI as the contract test.

### Load-testing the fan-out

- Quickest: a 40-line Node or Bun script that joins N sessions, opens N sockets, pledges at random intervals and records the delay between a pledge and the snapshot that contains it. Report p50/p95 and dropped sockets.
- k6 and Artillery both have WebSocket support (not fetched: https://grafana.com/docs/k6/latest/javascript-api/k6-websockets/ , https://www.artillery.io/docs/reference/engines/websocket ).
- Run logic-heavy tests against `wrangler dev` locally; run the 300-socket test against production two or three times only (each run costs about 600 requests per counter). Not on demo day afternoon.
- A script on one laptop does not test phone radios. Do one real test with 10 or more phones on venue Wi-Fi and mobile data.

## Security and safety

### Allow-list and clamping, twice

| Layer | Check |
|---|---|
| Phone input | Only `{effect, amount}` or `{action, amount}`. No numbers that reach the VM, no strings that are displayed |
| Server | `effect` in manifest AND purchasable AND tier <= ceiling AND `audience_allowed`; params taken from the level the operator published for that effect (must be one of the manifest's `levels`), clamped to `[min, max]` and to the intensity ceiling; `ttl_ms` from the manifest, never from a client |
| Agent | Looks the id up in its **in-code** registry; clamps again; clamps TTL; rejects everything else. The manifest is generated from the registry, so the server cannot add effects |
| Result | A fully compromised server can do no more than the operator panel: toggle allow-listed effects, within bounds, for at most 60 s each |

No message field is ever used as a command, path, shell argument, URL or `eval` input. Message size limit 4 kB from phones; anything larger closes the socket.

### Secrets

- `AGENT_TOKEN`, `OPERATOR_TOKEN`, `COOKIE_SECRET`: Worker secrets (`wrangler secret put`), never committed, never in the QR or any audience-visible URL, never on the projector.
- Agent: token in the `Authorization` header of the upgrade request, read from an environment variable or a root-only file in the VM.
- Operator: token entered once on the login form, exchanged for an `HttpOnly` cookie. Do not put it in a query string (it ends up in history and logs). Do not open the operator panel on the projected machine.
- Compare tokens in constant time. Rotate all three after the event.

### Exposure window

- The room starts **closed**. Joins and pledges are rejected until the operator opens the doors.
- The agent is started by hand in the VM, exits after a maximum session length (for example 30 min) and does not auto-start on boot.
- After the demo: close the room, stop the agent, delete or disable the deployment, rotate the tokens.

### Abuse cases

| Attack | Defence |
|---|---|
| Script spams pledges | Per-session token bucket; idempotency keys; wallet cap; global activation caps. Excess messages are dropped, repeated abuse closes the socket |
| Script mints sessions for free credits | Low starting balance, global join rate limit, session cap, room-code rotation, pace knob, pause. Bounded by global caps in any case |
| HTTP flood to exhaust the free daily quota | The paid plan as insurance; the tunnel fallback rung; keep the URL off the internet until doors open |
| Replaying another phone's session | Cookie is `HttpOnly` + `Secure` + `SameSite=Strict` over TLS and never appears in a URL. Replayed commands are no-ops because of `cid` |
| Cross-site page opening a socket with a victim's cookie | `Origin` check on upgrade; `SameSite=Strict` |
| Forged agent | Agent token required; one live agent; a replacement is logged and shown on the operator panel |
| Forged operator | Token + cookie; operator commands are also clamped by the agent |
| Offensive text on the projector | No free text exists. Nicknames come from a vetted list |
| Stale commands after a stop | Epoch check on the agent |
| Server vanishes | TTLs + 10 s dead-man on the agent |
| Guest becomes unusable for the operator | Operator panel is on another device; local panic path on the host |

### Photosensitivity and comfort

- WCAG 2.3.1: content must not flash "more than three times in any one second period". docs: https://www.w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold.html . A projector fills the visual field, so treat this as a hard rule.
- Manifest flag `safety.photosensitive: true` makes an effect operator-only or excluded. Recommended: no strobe, no rapid colour inversion, no full-screen flicker effects at all.
- The audience can create a strobe by toggling a display effect on and off. Prevent it in the rules: display-category effects have `min_on_ms` of at least 3 s, fixes respect it, and a display-category effect cannot restart within its cooldown.
- Audio: `safety.loud` effects are capped by the agent to a fixed maximum volume; no sudden full-volume sounds; alert sounds are quiet.
- Motion: screen shake or spin effects get low amplitude limits and short durations (motion sickness on a large screen).

### Consent wording for the volunteer

Read aloud before they sit down, and show it on a slide:

> "This is a comedy demo. For the next three minutes the computer in front of you will misbehave on purpose: the keyboard, mouse, sound and screen may lag, flip or lie to you, and the audience chooses how. Nothing you type is saved or sent anywhere, and it is not your account or your data. There are no flashing lights. You can stop at any time by saying 'stop' or raising your hand, and we will switch everything off within a second. Are you happy to take part, and happy to be on the projector?"

- Do not use the volunteer's real name on the board. Do not ask them to log in to anything personal. Use a throwaway account inside the VM.
- Ask the audience not to film faces if the venue requires it.

## Prior art

| Prior art | What it does | What to borrow | URL |
|---|---|---|---|
| Crowd Control (Warp World) | Viewers spend coins (exchanged from Bits or Channel Points) to trigger effects in 330+ games; a testimonial on the site mentions 50 free coins per viewer; a customisable effect menu. Its Unity SDK lets an effect be toggled sellable/visible, repriced at runtime, capped per session, and delayed or retried (search snippet of the SDK reference, not fetched) | Free starter coins; per-effect sellable toggle and live repricing on the operator panel; per-session caps; an effect can report "cannot run now" and be retried | https://crowdcontrol.live/ , https://developer.crowdcontrol.live/unity/classes/Effects/CCEffectBase.html |
| GTA V Chaos Mod (ChaosModV) | Effects are small units registered with `OnStart`, `OnStop`, `OnTick` and metadata; the repo ships a Twitch voting proxy and overlay. Voting specifics (number of options, proportional chance) were not retrievable from the pages fetched (unverified) | The plugin shape; on-screen timer bars for each running effect; the vote mode as Option B | https://github.com/gta-chaos-mod/ChaosModV |
| Twitch Plays Pokémon | Anarchy: every input applied at once. Democracy: inputs tallied over a window (usually 30 s) and the winner applied. Switching to democracy needed a supermajority, back to anarchy a majority. Viewers protested democracy by spamming `start9`; a throttle on Start was added. Peak of about 121,000 simultaneous participants | Crowds weaponise any control over the rules, so keep meta-controls (pause, mode, ceilings) with the operator. Pure voting is slow and unloved; pure anarchy is illegible; cap and queue instead. Throttle individual inputs. Feedback must be immediate and attributed | https://en.wikipedia.org/wiki/Twitch_Plays_Pok%C3%A9mon |
| Twitch Channel Points | Free currency earned by watching; custom rewards with cost, cooldowns and per-stream / per-user limits (the help page failed to load and the API field list was not retrieved: unverified, from memory) | Regenerating free credits; per-reward cooldown; pause switch | https://help.twitch.tv/s/article/channel-points-guide , https://dev.twitch.tv/docs/api/reference/#create-custom-rewards |
| Twitch Hype Train | Third-party guides: starts after a threshold of events (3 to 25) within 5 minutes; 5 levels; a 5 minute timer per level. Guides disagree on timer extensions (third-party, unverified) | A shared progress bar with levels and urgency: the Desync meter and finale | https://streamlabs.com/content-hub/post/what-are-twitch-hype-trains |
| Streamlabs Alert Box | An alert widget delivered as a URL added as a browser source; settings include alert delay, moderation delay, a profanity filter and custom bad words (search snippets). StreamElements was not researched | The board is just a web page, usable as an OBS browser source; play alerts one at a time; filter text (we go further and allow none) | https://streamlabs.com/obs-widgets/alert-box , https://support.streamlabs.com/hc/en-us/articles/52499995174299-Setting-up-Your-Streamlabs-Alerts |
| Jackbox | Join at jackbox.tv with the room code on the host screen; extra joiners become an audience whose votes are pooled; room code can be hidden; moderation and streamer settings. The audience size cap was not found (unverified) | Phone as controller with no install and no login; a short code on the shared screen; pooled audience input | https://www.jackboxgames.com/how-to-play , https://www.jackboxgames.com/how-to-keep-your-stream-safe-while-playing-jackbox-games/ |
| Kahoot | Join with a game PIN at kahoot.it; a "friendly nickname generator" combining adjective + animal (800 combinations, up to 3 spins); an automatic filter replaces inappropriate names; the host can remove a player by clicking the name (search snippets of Kahoot's blog and support pages) | Generated nicknames with limited rerolls; operator kick; a join screen that doubles as the lobby | https://kahoot.com/blog/2017/11/09/generate-funny-nicknames-players-live-kahoots/ , https://support.kahoot.com/hc/en-us/articles/115002201267 |

## Pitfalls

1. **Untested venue network.** Captive portals, client isolation or a filtered domain discovered on stage. Test the join page on eduroam, guest Wi-Fi and mobile data as soon as the URL exists, and again in the room.
2. **The stop button depends on the thing that broke.** If stop-all only travels cloud -> agent and the laptop's Wi-Fi drops, there is no stop. Build the dead-man (10 s) and the local panic path first, and rehearse both.
3. **Effects that break the control channel.** A network effect that delays the agent's socket, or a clock effect that breaks TLS validation or TTL timing, turns a joke into a hang. Monotonic TTLs and the control-connection exemption are contracts for the other tracks.
4. **Free-tier cliffs.** 100,000 requests/day on Workers and on Durable Objects, reset at 00:00 UTC. A flood or an afternoon of load tests can end the demo with Error 1027. Budget tests, consider the $5 plan, keep rung 2 ready.
5. **Deploying during the show.** A deploy restarts the Durable Object and drops every socket. Code freeze 30 minutes before; persist state anyway.
6. **Too much chaos to watch.** Without the concurrency cap, per-category exclusivity and the 3 s start gap, the demo is noise and the volunteer does nothing. Start conservative and loosen from the operator panel.
7. **Nothing happens.** The opposite failure: goals too high for the crowd, or a symmetric tug-of-war. Keep Sync reactive, keep the pace knob, have the `tutorial` and `finale` presets.
8. **Individual purchases at 300 phones.** Most people never see their purchase. Use pools with attribution.
9. **Quick tunnel as the plan.** 200 in-flight requests, no SSE, a new hostname on every restart. Emergency use only.
10. **Phones sleep.** Mobile browsers drop sockets when locked or backgrounded. Reconnect on `visibilitychange` and resync from the snapshot.
11. **QR too small or too dense.** Full-screen join slide, short URL, printed text URL underneath.
12. **Operator panel on the scrambled machine**, or the operator token visible on the projector.
13. **Strobing by toggling.** Rapid enable/disable of display effects is a flash hazard even if no single effect flashes. Enforce `min_on_ms` and cooldowns.
14. **In-memory-only state.** A Durable Object eviction or a crash wipes wallets mid-show. Snapshot to storage; make the signed cookie enough to rebuild a session.
15. **Late contract changes.** The JSON contract is shared by all four people. Freeze it in the first two hours; changes after that go through the board.
16. **CDN dependencies.** A script tag pointing at a CDN fails in LAN mode and on filtered networks. Vendor everything.

## Sources

Fetched in this session (numbers in this document come from these pages):

- Cloudflare Workers limits: https://developers.cloudflare.com/workers/platform/limits/
- Cloudflare Durable Objects pricing: https://developers.cloudflare.com/durable-objects/platform/pricing/
- Cloudflare Durable Objects limits: https://developers.cloudflare.com/durable-objects/platform/limits/
- Cloudflare Durable Objects WebSockets and hibernation: https://developers.cloudflare.com/durable-objects/best-practices/websockets/
- Cloudflare Workers static assets billing: https://developers.cloudflare.com/workers/static-assets/billing-and-limitations/
- Cloudflare Quick Tunnels: https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/trycloudflare/
- PartyKit docs (shutdown notice): https://docs.partykit.io/
- ngrok free plan limits: https://ngrok.com/docs/pricing-limits/free-plan-limits/
- Tailscale Funnel: https://tailscale.com/kb/1223/funnel
- Render free instances: https://render.com/docs/free
- Railway plans: https://docs.railway.com/reference/pricing/plans
- Fly.io pricing: https://docs.fly.io/about/pricing
- Vercel Functions WebSockets: https://vercel.com/docs/functions/websockets
- Firebase Realtime Database limits: https://firebase.google.com/docs/database/usage/limits
- Supabase Realtime limits: https://supabase.com/docs/guides/realtime/limits
- Ably free package: https://ably.com/docs/platform/pricing/free
- Pusher Channels pricing: https://pusher.com/channels/pricing/
- Socket.IO introduction: https://socket.io/docs/v4/
- WCAG 2.3.1 Three Flashes or Below Threshold: https://www.w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold.html
- Crowd Control: https://crowdcontrol.live/
- ChaosModV repository: https://github.com/gta-chaos-mod/ChaosModV
- Twitch Plays Pokémon (Wikipedia): https://en.wikipedia.org/wiki/Twitch_Plays_Pok%C3%A9mon

Seen in search results only (snippets, third-party or not opened):

- Crowd Control Unity SDK reference: https://developer.crowdcontrol.live/unity/classes/Effects/CCEffectBase.html
- Streamlabs on Hype Trains: https://streamlabs.com/content-hub/post/what-are-twitch-hype-trains
- Streamlabs Alert Box: https://streamlabs.com/obs-widgets/alert-box
- Streamlabs alert setup: https://support.streamlabs.com/hc/en-us/articles/52499995174299-Setting-up-Your-Streamlabs-Alerts
- Jackbox how to play: https://www.jackboxgames.com/how-to-play
- Jackbox stream safety: https://www.jackboxgames.com/how-to-keep-your-stream-safe-while-playing-jackbox-games/
- Kahoot nickname generator: https://kahoot.com/blog/2017/11/09/generate-funny-nicknames-players-live-kahoots/
- Kahoot inappropriate nicknames: https://support.kahoot.com/hc/en-us/articles/115002201267
- Meraki wireless client isolation: https://documentation.meraki.com/MR/Firewall_and_Traffic_Shaping/Wireless_Client_Isolation
- Apple Personal Hotspot: https://support.apple.com/en-uk/HT204023

Attempted but not usable (page did not load or did not contain the detail):

- Twitch Hype Train guide: https://help.twitch.tv/s/article/hype-train-guide
- Twitch Channel Points guide: https://help.twitch.tv/s/article/channel-points-guide
- Twitch API reference, custom rewards: https://dev.twitch.tv/docs/api/reference/#create-custom-rewards
- ChaosModV wiki, Twitch integration: https://github.com/gta-chaos-mod/ChaosModV/wiki
- Wrangler `dev` flags: https://developers.cloudflare.com/workers/wrangler/commands/

Pointers not fetched (check before relying on them):

- Cloudflare Workers pricing (paid plan): https://developers.cloudflare.com/workers/platform/pricing/
- k6 WebSockets: https://grafana.com/docs/k6/latest/javascript-api/k6-websockets/
- Artillery WebSocket engine: https://www.artillery.io/docs/reference/engines/websocket
