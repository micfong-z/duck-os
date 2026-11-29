#!/usr/bin/env python3
"""tools/demo's game half: put the game back to a fresh start, through the operator's own socket.

Owner: Micfong's seat (assigned overnight, issue #71).

tools/demo pipes this file into the control server's container and runs it there with
"python3 - ARGS". It reaches the server at http://127.0.0.1:$OOS_PORT and reads the operator token
from the container's own environment, so no token is passed around. It needs only aiohttp, which
the server needs too. It does not import tests/e2e.py: the image may be older than this file.

  mode=stop    STOP ALL (which holds the game, so phones and the round can't start anything while
               the desktop is reset), end the round, test mode off (unless test_mode=1), then wait
               until nothing runs
  mode=open    reset the round (wallets, cooldowns, the challenge's recharge, unlocks; again if
               an effect's late end re-armed a cooldown) and test mode on if test_mode=1, and
               check every part from the snapshots while the game is still held, so a phone that
               buys the moment it reopens can't fail the check. Only then open the audience
               (or pause it, with paused=1) and Resume
  mode=check   change nothing; report the state for tools/demo check (paused=1: a paused
               audience is expected)

Result codes are not trusted on their own: STOP ALL and Resume answer "ok" whether or not the agent
heard them, so each step is checked against the snapshots the server sends.
The last line printed is "RESULT <json>". The exit status is 0 only if the game is as it should be.
"""
import asyncio
import json
import os
import sys
import time
import uuid

import aiohttp

SERVER = os.environ.get("OOS_DEMO_SERVER") or f"http://127.0.0.1:{os.environ.get('OOS_PORT', '8080')}"
TOKEN = os.environ.get("OOS_OPERATOR_TOKEN", "")
WALLET_START = 50                    # server/oos_server.py

problems = []


def say(text):
    print("  " + text, flush=True)


def problem(text):
    problems.append(text)
    print("  FAIL  " + text, flush=True)


class Operator:
    async def open(self):
        self.http = aiohttp.ClientSession(headers={"Authorization": f"Bearer {TOKEN}"},
                                          timeout=aiohttp.ClientTimeout(total=10))
        self.ws = await self.http.ws_connect(SERVER.replace("http", "ws", 1) + "/ws?role=operator")
        self.snap = None
        await self.until(lambda s: True, 5)
        return self

    async def _read(self, timeout):
        msg = await self.ws.receive(timeout=timeout)
        if msg.type != aiohttp.WSMsgType.TEXT:
            raise ConnectionError("the server closed the operator socket")
        body = json.loads(msg.data)
        if body.get("t") == "snapshot":
            self.snap = body
        return body

    async def call(self, **body):
        cid = uuid.uuid4().hex
        await self.ws.send_json({"v": 1, "cid": cid, **body})
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            msg = await self._read(max(0.1, deadline - time.monotonic()))
            if msg.get("t") == "result" and msg.get("cid") == cid:
                return msg.get("code")
        return "timeout"

    async def until(self, predicate, timeout):
        """The first snapshot (the latest one included) that satisfies predicate, or None."""
        if self.snap is not None and predicate(self.snap):
            return self.snap
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                msg = await self._read(max(0.05, deadline - time.monotonic()))
            except asyncio.TimeoutError:
                break
            if msg.get("t") == "snapshot" and predicate(msg):
                return msg
        return None

    async def close(self):
        await self.ws.close()
        await self.http.close()


def describe(snap):
    room = snap["room"]
    # The OS's "always" ambient effects (the shell trolls) are on all the time by design: never a leftover.
    always = {m["effect"] for m in snap["menu"] if m.get("ambient") == "always"}
    return {"agent_online": room["agent_online"], "held": room["held"], "paused": room["paused"],
            "round": bool(room["round"]["on"]), "test_mode": room["test_mode"],
            "no_expiry": room.get("no_expiry", False), "trolls": room.get("trolls", 0),
            "active": [a["name"] for a in snap["active"] if a["effect"] not in always],
            "players": room.get("players", 0),
            "menu": len(snap["menu"]), "max_concurrent": room.get("max_concurrent"),
            "round_step_s": room["round"].get("step_s"),
            "cooling": [m["effect"] for m in snap["menu"] if m.get("cooldown_ms", 0) > 0 and m["effect"] not in always],
            "challenge": (room.get("challenge") or {}).get("state")}


async def expect(op, what, call):
    code = await op.call(**call)
    if code != "ok":
        problem(f"{what}: the server answered {code}")
    return code == "ok"


async def stop(op, want_test_mode):
    snap = await op.until(lambda s: s["room"]["agent_online"], 6)
    if snap is None:
        problem("the agent is offline: nothing on the desktop can be stopped from here")
        return describe(op.snap)
    before = describe(snap)
    await expect(op, "STOP ALL", {"t": "op.stop_all"})
    if before["round"]:
        await expect(op, "ending the round", {"t": "op.round", "on": False})
    if (before["test_mode"] or before["no_expiry"]) and not want_test_mode:
        await expect(op, "switching test mode off", {"t": "op.test_mode", "on": False})
    snap = await op.until(lambda s: not describe(s)["active"] and s["room"]["held"], 6)
    if snap is None:
        left = describe(op.snap)["active"] if op.snap else ["?"]
        problem("these trolls are still running: " + ", ".join(left))
    what = []
    if before["active"]:
        what.append(f"stopped {len(before['active'])} troll(s) ({', '.join(before['active'])})")
    if before["round"]:
        what.append("ended the round")
    if (before["test_mode"] or before["no_expiry"]) and not want_test_mode:
        what.append("test mode off")
    what.append("game held while the desktop resets")
    say("; ".join(what))
    return before


def fresh(s, want_test_mode):
    """Nothing running, nothing cooling down, unlocks locked again, no round, test mode as asked.
    Test mode is in it because a result can arrive before the snapshot that shows it."""
    d = describe(s)
    return (not d["active"] and s["room"].get("trolls", 0) == 0 and not s["room"]["round"]["on"]
            and bool(s["room"]["test_mode"]) == want_test_mode and not d["cooling"])


async def open_game(op, want_test_mode, want_paused):
    snap = await op.until(lambda s: s["room"]["agent_online"], 6)
    if snap is None:
        problem("the agent is offline: the game can't be resumed")
        return
    # Reset and check while the game is still held: no phone can buy and the round loop fires
    # nothing, so what is checked here is what the reset did.
    await expect(op, "resetting the round", {"t": "op.reset_round"})
    if want_test_mode and not snap["room"]["test_mode"]:
        await expect(op, "switching test mode on", {"t": "op.test_mode", "on": True})
    snap = await op.until(lambda s: fresh(s, want_test_mode), 4)
    if snap is None and op.snap is not None and any(m.get("cooldown_ms", 0) for m in op.snap["menu"]):
        await op.call(t="op.reset_round")                 # an effect's end arrived after the reset
        snap = await op.until(lambda s: fresh(s, want_test_mode), 3)
    state = describe(snap or op.snap)
    for bad, text in ((not state["agent_online"], "the agent is offline"),
                      (state["round"], "a round is still running"),
                      (bool(state["active"]), "trolls are still running: " + ", ".join(state["active"])),
                      (state["test_mode"] != want_test_mode,
                       "test mode is " + ("on" if state["test_mode"] else "off")),
                      (state["trolls"] != 0, f"the unlock count is {state['trolls']}, not 0"),
                      (bool(state["cooling"]), "still cooling down: " + ", ".join(state["cooling"])),
                      (state["challenge"] == "running", "a resync challenge is still running"),
                      (state["menu"] == 0, "the agent offers no trolls")):
        if bad:
            problem(text)
    if problems:
        say("the game stays held (STOP ALL): run tools/demo reset again, or Resume in the operator panel")
        return state

    if state["paused"] != want_paused:
        await expect(op, "pausing the audience" if want_paused else "opening the audience",
                     {"t": "op.pause", "on": want_paused})
    await expect(op, "resuming", {"t": "op.resume"})
    # A phone may buy the moment the game reopens, so from here only the hold and the audience count.
    snap = await op.until(lambda s: s["room"]["agent_online"] and not s["room"]["held"]
                          and s["room"]["paused"] == want_paused, 3) or op.snap
    after = describe(snap)
    for bad, text in ((not after["agent_online"], "the agent went offline"),
                      (after["held"], "the game is still held (STOP ALL)"),
                      (after["paused"] != want_paused,
                       "the audience is " + ("still paused" if after["paused"] else "open, not paused"))):
        if bad:
            problem(text)
    if not problems:
        audience = ("audience PAUSED: Open audience in the operator panel when the judge is ready"
                    if want_paused else "open to phones")
        say(f"fresh round: every wallet back to {WALLET_START}, no cooldowns, unlocks locked again, "
            f"test mode {'ON' if want_test_mode else 'off'}, {audience} "
            f"({state['menu']} trolls on the menu, {state['players']} phone(s) connected)")
    return after


def report(ok, good, bad, level="FAIL"):
    if ok:
        print("  ok    " + good, flush=True)
    elif level == "FAIL":
        problem(bad)
    else:
        print(f"  {level:<5} " + bad, flush=True)


async def check(op, want_test_mode, want_paused=False):
    snap = await op.until(lambda s: s["room"]["agent_online"], 3) or op.snap
    s = describe(snap)
    report(True, "the game server answers", "")
    report(s["agent_online"], f"the agent is online ({s['menu']} trolls on the menu)",
           "the agent is offline: no desktop holds the game")
    report(s["test_mode"] == want_test_mode, "test mode " + ("on, as asked" if want_test_mode else "off"),
           "test mode is " + ("off" if want_test_mode else "ON: everything is free and nothing times out"))
    report(not s["held"], "not held", "the game is held (STOP ALL or the panic keys): Resume, or tools/demo reset")
    if want_paused:
        report(s["paused"], "the audience is paused, as asked: Open audience in the operator panel when the judge is ready",
               "the audience is open: phones can troll the desktop before the judge starts", "WARN")
    else:
        report(not s["paused"], "the audience is open", "the audience is paused: phones can't buy")
    report(not s["round"], "no round running", "a round is already running")
    report(not s["active"], "no troll running", f"{len(s['active'])} troll(s) running: " + ", ".join(s["active"]))
    report(not s["trolls"] and not s["cooling"], "the round is fresh (no unlocks, no cooldowns)",
           f"the round was not reset since the last demo ({s['trolls']} trolls so far, "
           f"{len(s['cooling'])} cooling down): tools/demo reset", "WARN")
    url = os.environ.get("OOS_PUBLIC_URL", "")
    local = not url or "localhost" in url or "127.0.0.1" in url
    report(not local, f"phones join at {url}",
           f"phones join at {url or 'http://localhost:8080'}, which only this machine can open "
           "(tools/mvp up --lan puts the network address in the QR code)", "WARN")
    print(f"  info  {s['players']} phone(s) connected; a new troll every {s['round_step_s']} s in a round; "
          f"at most {s['max_concurrent']} trolls at once outside a round", flush=True)
    return s


async def main():
    args = dict(word.partition("=")[::2] for word in sys.argv[1:])
    mode, want_test_mode = args.get("mode", "check"), args.get("test_mode") == "1"
    want_paused = args.get("paused") == "1"
    result = {"mode": mode, "public_url": os.environ.get("OOS_PUBLIC_URL", "")}
    if not TOKEN:
        problem("OOS_OPERATOR_TOKEN is not set in the control server's container")
    else:
        try:
            op = await Operator().open()
            if op.snap is None:
                raise ConnectionError("no snapshot from the server")
        except (OSError, aiohttp.ClientError, asyncio.TimeoutError, ConnectionError) as exc:
            problem(f"cannot reach the game server at {SERVER} as the operator: {exc}")
        else:
            try:
                if mode == "stop":
                    result["before"] = await stop(op, want_test_mode)
                elif mode == "open":
                    result["after"] = await open_game(op, want_test_mode, want_paused)
                else:
                    result["state"] = await check(op, want_test_mode, want_paused)
            except (OSError, aiohttp.ClientError, asyncio.TimeoutError, ConnectionError) as exc:
                problem(f"lost the game server: {exc}")
            finally:
                await op.close()
    result["problems"], result["ok"] = problems, not problems
    print("RESULT " + json.dumps(result), flush=True)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
