#!/usr/bin/env python3
"""Checks on the control server's game logic (server/oos_server.py Room) that need no desktop:
Re-sync from a phone, the F9 resync challenge and its recharge, around the fake rm -rf (a solo
effect: it has the screen to itself, the other trolls pause while it plays) and the stop paths.

The room talks to a real safety core (agent/oos_agent/core.py Runtime) holding stand-in effects,
and the core's state and events come back to the room the way the agent sends them, so the
whole solo lifecycle runs here in a few milliseconds. Run by tools/mvp test (issue #70).
"""
import asyncio
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "server"))
sys.path.insert(0, str(HERE.parent / "agent"))
import oos_server  # noqa: E402
from oos_agent.core import Effect, Runtime  # noqa: E402

results = []
NUKE = "terminal.fake_rm"


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<66} {detail}", flush=True)


class Tracked(Effect):
    """A troll that records whether it is running."""
    def __init__(self, id):
        self.id, self.name, self.group = id, id.split(".")[-1].title(), id
        self.running = False

    async def start(self, params):
        self.running = True

    async def stop(self):
        self.running = False


class Nuke(Tracked):
    """Stands in for the fake rm -rf: solo, and its show is over when done is set. Its time limits
    and cooldown are the real one's (agent/oos_agent/effects/terminal.py FakeRm)."""
    solo = True
    default_duration_ms, max_duration_ms, cooldown_ms = 50_000, 55_000, 60_000

    def __init__(self, id=NUKE):
        super().__init__(id)
        self.name = "rm -rf /"
        self.done = asyncio.Event()

    async def start(self, params):
        await super().start(params)
        self.done.clear()

    async def played(self):
        await self.done.wait()


class Broken(Tracked):
    """A troll that cannot start, like window.drift with no window open ("no windows to move")."""
    async def start(self, params):
        raise RuntimeError("no windows to move")


class Slow(Tracked):
    """A troll that takes a while to answer, like the rm -rf pausing every troll and opening its terminal."""
    def __init__(self, id, delay):
        super().__init__(id)
        self.delay = delay

    async def start(self, params):
        await asyncio.sleep(self.delay)
        await super().start(params)


class Freeze(Tracked):
    """Stands in for display.freeze: a one-shot (8 s, at most 20 s) that rounds never escalate."""
    default_duration_ms, max_duration_ms = 8_000, 20_000

    def __init__(self):
        super().__init__("display.freeze")


class Agent:
    """Stands in for the agent's socket: every command goes to the real Runtime, and the
    Runtime's state and events go back to the room, as __main__.Control sends them.
    With background set, the send returns at once and the ack comes later, as over a real socket."""
    def __init__(self, room, rt):
        self.room, self.rt, self.sent, self.events = room, rt, [], []
        self.background = False
        rt.on_change = lambda: self.room.adopt(rt.state())
        rt.on_event = self._event

    def _event(self, ev):
        self.events.append(ev)
        self.room.ended(ev)

    def sent_t(self, t):
        return [f for f in self.sent if f.get("t") == t]

    async def send_json(self, frame):
        self.sent.append(frame)
        self.room.agent_seen = time.monotonic()
        if self.background:
            asyncio.create_task(self._answer(frame))
        else:
            await self._answer(frame)

    async def _answer(self, frame):
        t, rt = frame.get("t"), self.rt
        if t == "enable":
            ack = await rt.enable(frame.get("effect"), frame.get("params"), frame.get("ttl_ms"),
                                  frame.get("epoch", 0), frame.get("activation"))
        elif t == "disable":
            ack = await rt.disable(frame.get("activation"))
        elif t == "stop_all":
            ack = await rt.stop_all("stop_all", frame.get("epoch"), bool(frame.get("hold")))
        elif t == "resume":
            ack = await rt.resume(frame.get("epoch"))
        elif t == "round":
            ack = await rt.set_round(bool(frame.get("on")))
        elif t == "challenge":
            ack = {"ok": True, "challenge": frame.get("challenge"), "starts_in_ms": 2000, "lasts_ms": 8000}
        else:
            ack = {"ok": False, "code": "unknown_type"}
        future = self.room.pending.get(frame.get("id"))
        if future is not None and not future.done():
            future.set_result(ack)


def make(*extra):
    room = oos_server.Room()
    oos_server.room = room                       # handle_operator and handle_player use the global
    trolls = {"a": Tracked("x.a"), "b": Tracked("x.b"), "nuke": Nuke()}
    trolls.update({e.id: e for e in extra})
    rt = Runtime(list(trolls.values()))
    agent = Agent(room, rt)
    room.agent, room.agent_seen = agent, time.monotonic()
    room.manifest = {e["id"]: e for e in rt.manifest()["effects"]}
    return room, rt, agent, trolls


def phone():
    return {"nick": "Test Otter", "credits": 50.0, "at": time.monotonic()}


def effects(room):
    return [a["effect"] for a in room.active]


def entry(room, effect_id):
    return next((a for a in room.active if a["effect"] == effect_id), {})


def age(room, seconds=10.0):
    """Pretend every troll has been on screen for a while (a Re-sync needs MIN_ON_S)."""
    for k in room.started:
        room.started[k] -= seconds


async def settle():
    for _ in range(10):
        await asyncio.sleep(0)


async def resync_during_the_show():
    room, rt, agent, t = make()
    await room.fire("x.a", "The OS")
    await room.fire(NUKE, "Penalty")
    age(room)
    sess = phone()
    before = room.credits(sess)
    code = await room.fix(sess)
    check("Re-sync while the rm -rf plays is refused (busy)", code == "busy", code)
    check("  ... and costs nothing", room.credits(sess) >= before, f"{before:.1f} -> {room.credits(sess):.1f}")
    check("  ... the paused troll is still on, still paused", entry(room, "x.a").get("paused") is True, str(room.active))
    check("  ... the show is untouched", t["nuke"].running and rt.solo is not None and NUKE in effects(room))
    check("  ... nothing was sent to the agent", agent.sent_t("disable") == [], str(agent.sent_t("disable")))

    # The show is over: the rm -rf ends by itself and the paused troll comes back.
    nuke_act = entry(room, NUKE).get("activation")
    t["nuke"].done.set()
    await settle()
    check("once the show is over, the rm -rf ends by itself", NUKE not in effects(room)
          and not any(a.effect.id == NUKE for a in rt.active.values()), str(effects(room)))
    check("  ... reported ended with reason 'played'", any(e["effect"] == NUKE and e["reason"] == "played"
                                                         for e in agent.events), str(agent.events))
    check("  ... the server forgets its buyer and start time", nuke_act not in room.by and nuke_act not in room.started)
    left = room.cooldown.get(NUKE, 0) - time.monotonic()
    check("  ... and its cooldown starts (outside a round, its own 60 s)", 55 < left <= 60, f"{left:.0f} s")
    check("  ... the paused troll runs again", t["a"].running and entry(room, "x.a").get("paused") is False)
    check("  ... with nothing playing solo", rt.solo is None)

    code = await room.fix(sess)
    check("after the show, Re-sync ends the oldest troll", code == "ok" and "x.a" not in effects(room), code)
    check("  ... and charges for it", room.credits(sess) < before)
    await rt.stop_all("test")


async def resync_skips_paused_and_solo():
    """Re-sync and F9 only ever pick a troll the volunteer can see, and a paused troll means a solo show
    is playing (the agent pauses the others exactly while it plays), so then both wait."""
    room, rt, agent, t = make()
    now = time.monotonic()
    room.active = [{"activation": "a_old", "effect": "x.b", "remaining_ms": 60_000, "seen": now, "paused": True},
                   {"activation": "a_mid", "effect": "x.a", "remaining_ms": 60_000, "seen": now, "paused": False},
                   {"activation": "a_nuke", "effect": NUKE, "remaining_ms": 50_000, "seen": now, "paused": False}]
    room.started = {"a_old": now - 30, "a_mid": now - 20, "a_nuke": now - 10}
    check("on screen: neither the paused troll nor the rm -rf", [a["activation"] for a in room.on_screen()] == ["a_mid"],
          str([a["activation"] for a in room.on_screen()]))
    room.active = room.active[:2]               # the rm -rf has just ended; the agent has not resumed x.b yet
    check("a paused troll alone still means a solo show is playing", room.solo_playing())
    check("  ... so F9 waits (busy)", await room.request_challenge("The volunteer") == "busy")
    check("  ... and so does Re-sync, sending nothing", await room.fix(phone()) == "busy" and not agent.sent_t("disable"))


async def older_agent():
    """An agent from before issue #70 sends no solo flag and keeps the rm -rf on after its show. While
    its show plays the other trolls are paused (that agent already does that): Re-sync and F9 must wait,
    as they do with a new agent. After the show they must not wait on the idle rm -rf for 10 minutes."""
    room, rt, agent, t = make()
    check("a current agent is not reported as older", not room.older_agent())
    for e in room.manifest.values():
        e.pop("solo", None)
    check("older agent: the server can tell (no solo flag in its manifest)", room.older_agent())
    await room.set_round(True)
    await room.fire("x.a", "The OS")
    await room.fire(NUKE, "Penalty")
    check("older agent, in a round: its rm -rf is asked for 55 s at most, not 10 min",
          0 < entry(room, NUKE).get("remaining_ms", 0) <= 55_000, f"{entry(room, NUKE).get('remaining_ms', 0) // 1000} s")
    age(room)
    sess = phone()
    before = room.credits(sess)
    code = await room.fix(sess)
    check("older agent mid-show: Re-sync is refused (busy)", code == "busy", code)
    check("  ... costs nothing and the show goes on", room.credits(sess) >= before and t["nuke"].running
          and NUKE in effects(room) and not agent.sent_t("disable"), f"{before:.1f} -> {room.credits(sess):.1f}")
    check("older agent mid-show: F9 is refused (busy)", await room.request_challenge("The volunteer") == "busy")
    t["nuke"].done.set()
    await settle()
    left = room.cooldown.get(NUKE, 0) - time.monotonic()
    check("older agent, in a round: phones wait 3 min to buy its rm -rf again",
          left > oos_server.SOLO_ROUND_COOLDOWN_S - 5, f"{left:.0f} s")
    room.active.append({"activation": "a_idle", "effect": NUKE, "remaining_ms": 50_000,
                        "seen": time.monotonic(), "paused": False})       # as the older agent would report it
    age(room)
    check("older agent: an idle rm -rf does not block F9", await room.request_challenge("The volunteer") == "ok")
    await rt.stop_all("test")


async def f9_during_the_show():
    room, rt, agent, t = make()
    await room.fire("x.a", "The OS")
    await room.fire("x.b", "The OS")
    await room.fire(NUKE, "Penalty")
    code = await room.request_challenge("The volunteer")
    check("F9 while the rm -rf plays starts no challenge (busy)", code == "busy", code)
    check("  ... nothing sent, no recharge", agent.sent_t("challenge") == [] and room.challenge is None
          and room.challenge_ready_at == 0.0, str(room.challenge))
    said = [f["text"] for f in room.feed if "has the screen" in f["text"]]
    check("  ... the feed says why (the board shows it)", len(said) == 1 and "rm -rf /" in said[0], str(said))
    await room.request_challenge("The volunteer")
    check("  ... once, however often F9 is pressed", sum("has the screen" in f["text"] for f in room.feed) == 1,
          str([f["text"] for f in room.feed]))
    code = await oos_server.handle_operator({"t": "op.challenge"})
    check("  ... nor from the operator's button", code == "busy", code)
    t["nuke"].done.set()
    await settle()
    code = await room.request_challenge("The volunteer")
    target = (room.challenge or {}).get("effect")
    check("after the show, F9 targets the newest troll, not the rm -rf", code == "ok" and target == "x.b", f"{code} {target}")
    await rt.stop_all("test")


async def penalty_in_a_round():
    """The judge-panel scenario: a failed challenge in a round fires the rm -rf as the penalty."""
    room, rt, agent, t = make()
    chance = oos_server.FAKE_RM_CHANCE
    oos_server.FAKE_RM_CHANCE = 1.0              # the penalty is always the rm -rf here
    try:
        check("a round starts", await room.set_round(True) == "ok")
        await room.fire("x.a", "The OS")
        await room.request_challenge("The volunteer")
        await room.challenge_result({"challenge": room.challenge["id"], "passed": False, "score": 1})
        await settle()
        nuke = entry(room, NUKE)
        check("a failed challenge fires the rm -rf as a penalty", room.challenge.get("penalty") == "rm -rf /"
              and nuke.get("activation"), str(room.challenge.get("penalty")))
        check("  ... asked for its own limit (55 s), not the round's 10 min: it ends itself",
              50_000 <= nuke.get("remaining_ms", 0) <= 55_000, f"{nuke.get('remaining_ms', 0) // 1000} s")
        line = next((f["text"] for f in room.feed if "unleashed RM -RF" in f["text"]), "")
        check("  ... and the feed does not call it 'until stopped'", line and "until stopped" not in line, line)
        room.challenge_ready_at = 0.0            # as op.reset_round would; the failure set a 20 s recharge
        age(room)
        check("mid-show: F9 is refused (busy)", await room.request_challenge("The volunteer") == "busy")
        check("mid-show: Re-sync is refused (busy)", await room.fix(phone()) == "busy")
        t["nuke"].done.set()
        await settle()
        check("after the show, the round's rm -rf is gone (no 10 min idle troll)", NUKE not in effects(room),
              str(effects(room)))
        code = await room.request_challenge("The volunteer")
        check("  ... and F9 targets the troll that is back on screen", code == "ok"
              and room.challenge.get("effect") == "x.a", f"{code} {room.challenge.get('effect')}")

        # Once per round for phones: on main the round's rm -rf stayed on, so nobody could buy it again.
        left = room.cooldown.get(NUKE, 0) - time.monotonic()
        check("in a round, phones wait 3 min to buy the rm -rf again", left > oos_server.SOLO_ROUND_COOLDOWN_S - 5,
              f"{left:.0f} s")
        check("  ... a phone that tries gets 'cooldown'", await room.fire(NUKE, "Test Otter", sess=phone()) == "cooldown")
        await oos_server.handle_operator({"t": "op.reset_round"})
        check("  ... until op.reset_round (Start round sends it)", await room.fire(NUKE, "Test Otter", sess=phone()) == "ok")
    finally:
        oos_server.FAKE_RM_CHANCE = chance
        await rt.stop_all("test")


def config(**fields):
    return oos_server.handle_operator({"t": "op.config", **fields})


def player_ids(room):
    return [m["effect"] for m in room.snapshot("player", None)["menu"]]


async def settings_defaults_and_unlock():
    """Issue #115: the console's settings. The rm -rf (manifest unlock_after 5) reaches the phones from the start by
    default; the room's unlock_after stands in for any manifest value from 1 to 998, never for 0 or 999."""
    room, rt, agent, t = make()
    room.manifest[NUKE]["unlock_after"] = 5                 # as the real FakeRm's manifest says
    room.manifest["x.b"]["unlock_after"] = 999              # operator-only, like Packets out of order
    r = room.snapshot("operator", None)["room"]
    check("settings: defaults reported in room (0, 20 s, x1, 180 s)",
          (r["unlock_after"], r["challenge_cooldown_s"], r["cooldown_scale"], r["solo_rebuy_s"]) == (0, 20, 1.0, 180), str(r))
    check("  ... and to phones too", room.snapshot("player", None)["room"]["unlock_after"] == 0)
    check("default: phones see the rm -rf from the start", NUKE in player_ids(room) and room.trolls == 0, str(player_ids(room)))
    check("  ... and may buy it", await room.fire(NUKE, "Test Otter", sess=phone()) == "ok")
    await rt.stop_all("test")
    await settle()
    check("an entry at 999 stays operator-only", "x.b" not in player_ids(room)
          and "x.b" in [m["effect"] for m in room.snapshot("operator", None)["menu"]], str(player_ids(room)))
    room.trolls = 998
    check("  ... even after 998 trolls", "x.b" not in player_ids(room))
    check("  ... and a phone cannot buy it", await room.fire("x.b", "Test Otter", sess=phone()) == "not_available")
    room.trolls = 0
    check("op.config unlock_after 5 is accepted", await config(unlock_after=5) == "ok" and room.unlock_after == 5)
    check("  ... phones lose the rm -rf until 5 trolls have run", NUKE not in player_ids(room), str(player_ids(room)))
    room.cooldown.clear()
    check("  ... a phone cannot buy it (not_available)", await room.fire(NUKE, "Test Otter", sess=phone()) == "not_available")
    room.trolls = 4
    check("  ... still locked after 4", NUKE not in player_ids(room))
    room.trolls = 5
    check("  ... unlocked after 5", NUKE in player_ids(room))
    await config(unlock_after=3)
    room.trolls = 3
    check("unlock_after 3: unlocked after 3", NUKE in player_ids(room))
    await config(unlock_after=8)
    room.trolls = 0
    check("unlock_after 8: an entry at 0 is still on the phones", "x.a" in player_ids(room) and NUKE not in player_ids(room))
    await config(unlock_after=5, challenge_cooldown_s=10, cooldown_scale=0.5, solo_rebuy_s=60)
    room.trolls = 7
    await oos_server.handle_operator({"t": "op.reset_round"})
    check("op.reset_round keeps every setting", (room.unlock_after, room.challenge_cooldown_s, room.cooldown_scale,
                                                 room.solo_rebuy_s) == (5, 10, 0.5, 60), str(room.snapshot("operator", None)["room"]))
    check("  ... while the count goes back to 0 and the rm -rf locks again", room.trolls == 0 and NUKE not in player_ids(room))
    await room.set_round(True)
    check("  ... and so does a new round", room.unlock_after == 5 and room.solo_rebuy_s == 60)
    r = room.snapshot("player", None)["room"]
    check("the snapshot reports the values set", (r["unlock_after"], r["challenge_cooldown_s"], r["cooldown_scale"],
                                                  r["solo_rebuy_s"]) == (5, 10, 0.5, 60), str(r))
    await room.stop_all("Operator")


async def settings_recharge():
    """Resync recharge: how long F9 waits after a passed or failed challenge."""
    room, rt, agent, t = make()
    await room.fire("x.a", "The OS")
    await room.fire("x.b", "The OS")

    async def pass_one():                    # a fail: both trolls stay on and no penalty fits (nor the rm -rf, below)
        code = await room.request_challenge("The volunteer")
        await room.challenge_result({"challenge": room.challenge["id"], "passed": False, "score": 1})
        return room.challenge_ready_at - time.monotonic() if code == "ok" else 999

    chance, oos_server.FAKE_RM_CHANCE = oos_server.FAKE_RM_CHANCE, 0.0
    try:
        await recharges(room, pass_one)
    finally:
        oos_server.FAKE_RM_CHANCE = chance
        await rt.stop_all("test")


async def recharges(room, pass_one):
    left = await pass_one()
    check("recharge: 20 s by default", 19 < left <= 20, f"{left:.1f} s")
    room.challenge_ready_at = 0.0
    await config(challenge_cooldown_s=60)
    left = await pass_one()
    check("recharge 60: F9 waits 60 s", 59 < left <= 60, f"{left:.1f} s")
    check("  ... F9 now gets cooldown", await room.request_challenge("The volunteer") == "cooldown")
    room.challenge_ready_at = 0.0
    await config(challenge_cooldown_s=0)
    left = await pass_one()
    check("recharge 0: F9 is ready at once", left <= 0, f"{left:.1f} s")
    check("  ... a second challenge starts straight away", await room.request_challenge("The volunteer") == "ok")


async def settings_buy_cooldowns():
    """Buy cooldowns: each troll's own cooldown_ms times the room's cooldown_scale, in the check and in the menu."""
    room, rt, agent, t = make()

    async def buy_and_end(effect="x.a"):
        code = await room.fire(effect, "Test Otter", sess=phone())
        await oos_server.handle_operator({"t": "op.disable", "activation": entry(room, effect).get("activation")})
        await settle()
        menu = next(m for m in room.snapshot("player", None)["menu"] if m["effect"] == effect)
        return code, menu["cooldown_ms"]

    code, cool = await buy_and_end()
    check("buy cooldowns x1: its own 20 s, in the menu", code == "ok" and 19_000 < cool <= 20_000, f"{code} {cool} ms")
    check("  ... a phone that buys again gets cooldown", await room.fire("x.a", "Test Otter", sess=phone()) == "cooldown")
    room.cooldown.clear()
    await config(cooldown_scale=2)
    code, cool = await buy_and_end()
    check("buy cooldowns x2: 40 s, in the menu", code == "ok" and 39_000 < cool <= 40_000, f"{code} {cool} ms")
    room.cooldown.clear()
    await config(cooldown_scale=0.5)
    code, cool = await buy_and_end()
    check("buy cooldowns x0.5: 10 s, in the menu", code == "ok" and 9_000 < cool <= 10_000, f"{code} {cool} ms")
    room.cooldown.clear()
    await config(cooldown_scale=0)
    code, cool = await buy_and_end()
    check("buy cooldowns off: 0 in the menu", code == "ok" and cool == 0, f"{code} {cool} ms")
    check("  ... and a phone may buy it again at once", await room.fire("x.a", "Test Otter", sess=phone()) == "ok")
    await rt.stop_all("test")


async def settings_solo_rebuy():
    """Nuke rebuy wait: in a round, phones wait at least solo_rebuy_s to rebuy the rm -rf after it played."""
    room, rt, agent, t = make()
    await room.set_round(True)

    async def play():
        code = await room.fire(NUKE, "Test Otter", sess=phone())
        t["nuke"].done.set()
        await settle()
        return code, room.cooldown.get(NUKE, 0) - time.monotonic()

    await config(solo_rebuy_s=120)
    code, left = await play()
    check("nuke rebuy 120: phones wait 120 s in a round", code == "ok" and 119 < left <= 120, f"{code} {left:.0f} s")
    check("  ... a phone that tries gets cooldown", await room.fire(NUKE, "Test Otter", sess=phone()) == "cooldown")
    room.cooldown.clear()
    await config(solo_rebuy_s=0)
    code, left = await play()
    check("nuke rebuy off: only its own cooldown (60 s) is left", code == "ok" and 59 < left <= 60, f"{code} {left:.0f} s")
    room.cooldown.clear()
    await config(solo_rebuy_s=0, cooldown_scale=0)
    code, left = await play()
    check("nuke rebuy off, buy cooldowns off: no wait at all", code == "ok" and left <= 0, f"{code} {left:.0f} s")
    check("  ... a phone may buy it again at once", await room.fire(NUKE, "Test Otter", sess=phone()) == "ok")
    await room.stop_all("Operator")


async def settings_bad_values():
    """op.config answers bad_params for anything but a number, changes nothing then, and clamps numbers."""
    room, rt, agent, t = make()
    before = (room.max_concurrent, room.round_step_s, room.unlock_after, room.challenge_cooldown_s,
              room.cooldown_scale, room.solo_rebuy_s)
    bad = [{"unlock_after": "5"}, {"unlock_after": True}, {"unlock_after": None}, {"challenge_cooldown_s": [20]},
           {"cooldown_scale": float("nan")}, {"cooldown_scale": float("inf")}, {"solo_rebuy_s": float("-inf")},
           {"max_concurrent": float("inf")}, {"max_concurrent": 2, "unlock_after": "x"}]
    codes = [await config(**b) for b in bad]
    check("op.config: bad values answer bad_params", set(codes) == {"bad_params"}, str(codes))
    after = (room.max_concurrent, room.round_step_s, room.unlock_after, room.challenge_cooldown_s,
             room.cooldown_scale, room.solo_rebuy_s)
    check("  ... and change nothing, not even a good field beside a bad one", after == before, f"{before} -> {after}")
    code = await config(unlock_after=-3, challenge_cooldown_s=9999, cooldown_scale=9, solo_rebuy_s=-1)
    check("op.config clamps numbers out of range", code == "ok" and (room.unlock_after, room.challenge_cooldown_s,
          room.cooldown_scale, room.solo_rebuy_s) == (0, 300, 4.0, 0), str(room.snapshot("operator", None)["room"]))
    await config(unlock_after=5000)
    check("  ... unlock_after never reaches 999 (operator-only stays apart)", room.unlock_after == 998, str(room.unlock_after))
    check("  ... the old fields still work", await config(max_concurrent=2, round_step_s=45) == "ok"
          and room.max_concurrent == 2 and room.round_step_s == 45)


async def console_settings():
    for test in (settings_defaults_and_unlock, settings_recharge, settings_buy_cooldowns, settings_solo_rebuy,
                 settings_bad_values):
        try:
            await test()
        except Exception as exc:                          # one broken case must not hide the others' results
            check(f"{test.__name__} ran to the end", False, f"{type(exc).__name__}: {exc}")


async def stop_paths_end_the_show():
    room, rt, agent, t = make()
    await room.fire("x.a", "The OS")
    await room.fire(NUKE, "Penalty")
    await room.stop_all("Operator")
    check("STOP ALL mid-show ends the rm -rf and the paused troll at once",
          not room.active and not rt.active and not t["nuke"].running and not t["a"].running, str(effects(room)))
    await oos_server.handle_operator({"t": "op.resume"})
    t["nuke"].done.set()
    await settle()
    check("  ... and nothing comes back afterwards", not rt.active and not t["a"].running)

    room, rt, agent, t = make()
    await room.fire(NUKE, "Penalty", ttl_ms=1000)
    ttl = asyncio.create_task(rt.ttl_loop())
    await asyncio.sleep(1.4)
    check("the time limit still ends the rm -rf mid-show", NUKE not in effects(room) and rt.solo is None
          and any(e["reason"] == "ttl" for e in agent.events), str(agent.events))
    ttl.cancel()

    room, rt, agent, t = make()
    await room.fire(NUKE, "Penalty")
    await rt.stop_all("deadman")
    check("the dead-man still ends the rm -rf mid-show", not rt.active and not t["nuke"].running
          and any(e["reason"] == "deadman" for e in agent.events))


async def challenge_after_stop_paths():
    # The panic chord in the desktop during a challenge: the agent drops the challenge with no result.
    room, rt, agent, t = make()
    await room.fire("x.a", "The OS")
    check("a challenge starts", await room.request_challenge("The volunteer") == "ok")
    await rt.stop_all("panic", hold=True)        # what the agent does on the chord; its state says held
    check("panic mid-challenge: the server drops the challenge at once",
          room.held and (room.challenge or {}).get("state") != "running", str((room.challenge or {}).get("state")))
    await oos_server.handle_operator({"t": "op.resume"})
    await room.fire("x.a", "The OS")
    code = await room.request_challenge("The volunteer")
    check("  ... after Resume, F9 works straight away", code == "ok", code)

    # STOP ALL from the operator during a challenge.
    room, rt, agent, t = make()
    await room.fire("x.a", "The OS")
    await room.request_challenge("The volunteer")
    await room.stop_all("Operator")
    await oos_server.handle_operator({"t": "op.resume"})
    await room.fire("x.a", "The OS")
    code = await room.request_challenge("The volunteer")
    check("STOP ALL mid-challenge, Resume: F9 works straight away", code == "ok", code)

    # A real result still recharges.
    room, rt, agent, t = make()
    await room.fire("x.a", "The OS")
    await room.fire("x.b", "The OS")
    await room.request_challenge("The volunteer")
    await room.challenge_result({"challenge": room.challenge["id"], "passed": True, "score": 8})
    code = await room.request_challenge("The volunteer")
    check("a passed challenge still recharges F9", code == "cooldown", code)
    code = await oos_server.handle_operator({"t": "op.reset_round"})
    check("  ... until op.reset_round", await room.request_challenge("The volunteer") == "ok")


# ---- demo fixes from the overnight audit ----------------------------------------------------------

def feed(room, word):
    return [f["text"] for f in room.feed if word in f["text"]]


def due(room):
    """The round's next step is due now."""
    room.next_troll_at = time.monotonic() - 0.1


class Base:
    """Puts stand-in effects at the head of the round's escalation order (BASE_TROLLS)."""
    def __init__(self, *ids):
        self.ids = ids

    def __enter__(self):
        self.old, oos_server.BASE_TROLLS = oos_server.BASE_TROLLS, self.ids

    def __exit__(self, *exc):
        oos_server.BASE_TROLLS = self.old


async def a_won_resync_sticks():
    """The challenge targets the newest troll, which is then also first in line again: a pass must not be
    undone ~3 s later by the round turning the same troll back on."""
    with Base("x.a", "x.b", "x.c"):
        room, rt, agent, t = make(Tracked("x.c"))
        await room.set_round(True)
        await room.fire("x.a", "The OS")
        await room.fire("x.b", "The OS")
        room.next_troll_at = time.monotonic() + 2         # the next step comes due during the challenge
        await room.request_challenge("The volunteer")
        await room.challenge_result({"challenge": room.challenge["id"], "passed": True, "score": 8})
        await settle()
        check("a pass removes the newest troll", "x.b" not in effects(room), str(effects(room)))
        left = room.next_troll_at - time.monotonic()
        check("  ... and the round waits a full step after it (a breather)", left > room.round_step_s - 1, f"{left:.1f} s")
        check("  ... and then picks another troll, not the one just resynced", room.next_troll() == "x.c",
              str(room.next_troll()))
        for _ in range(8):                                # the old code fired ~3 s after the pass: run past that
            await room._round_tick()
        check("  ... nothing comes back in the meantime", effects(room) == ["x.a"], str(effects(room)))
        due(room)
        await room._round_tick()
        check("  ... at the next step the round turns on x.c", effects(room) == ["x.a", "x.c"], str(effects(room)))
        due(room)
        await room._round_tick()
        check("with nothing else left, the resynced troll may come back (the round never stalls)",
              "x.b" in effects(room), str(effects(room)))
        await rt.stop_all("test")


async def countdown_during_a_challenge():
    """While a challenge runs no troll escalates. The countdown moves back by the challenge's length once,
    instead of being pinned at 3 s (a frozen countdown on every page)."""
    room, rt, agent, t = make()
    await room.set_round(True)
    await room.fire("x.a", "The OS")
    room.next_troll_at = time.monotonic() + 5
    await room.request_challenge("The volunteer")
    left = room.next_troll_at - time.monotonic()
    check("a challenge moves the next troll back by its length (8 s, +1 s for the result)", 13 < left <= 14.1, f"{left:.1f} s")
    before = room.next_troll_at
    room.next_troll_at = time.monotonic() + 1             # even when the step comes due mid-challenge...
    await room._round_tick()
    check("  ... no troll escalates while it runs", effects(room) == ["x.a"], str(effects(room)))
    check("  ... and the countdown is not pinned to 3 s", room.next_troll_at - time.monotonic() < 1.1,
          f"{room.next_troll_at - time.monotonic():.1f} s")
    room.next_troll_at = before
    await room.challenge_result({"challenge": room.challenge["id"], "passed": False, "score": 1})
    await settle()
    left = room.next_troll_at - time.monotonic()
    check("after a failed challenge the countdown carries on where it was", 8 < left <= 14.1, f"{left:.1f} s")
    await rt.stop_all("test")


async def a_slow_page_cannot_freeze_the_rest():
    """A phone that stops reading (out of the hotspot's range, no FIN) must never hold up the snapshots of
    every other page: the board, the operator, the other phones."""
    room, rt, agent, t = make()

    class Page:
        def __init__(self, stuck=False):
            self.stuck, self.got = stuck, 0

        async def send_json(self, data):
            if self.stuck:
                await asyncio.Event().wait()              # its buffers are full: the send never completes
            self.got += 1

    class Transport:
        aborted = False

        def abort(self):
            self.aborted = True

    timeout, oos_server.SEND_TIMEOUT_S = oos_server.SEND_TIMEOUT_S, 0.5
    stuck, board, transport = Page(stuck=True), Page(), Transport()
    pumps = [room.add_page(stuck, "player", None, transport), room.add_page(board, "board", None, None)]
    loop = asyncio.create_task(room.broadcaster())
    try:
        for i in range(10):
            room.say(f"line {i}")
            await asyncio.sleep(0.3)
        check("a page that stops reading never holds up the others", board.got >= 6, f"board got {board.got} snapshots in 3 s")
        check("  ... it is dropped, its connection cut (abort, not a close that waits)",
              stuck not in room.sockets and transport.aborted, f"aborted {transport.aborted}")
        check("  ... and the board is still there", board in room.sockets)
    finally:
        oos_server.SEND_TIMEOUT_S = timeout
        for task in pumps + [loop]:
            task.cancel()


async def activation_ids_survive_a_server_restart():
    """The control server restarts and the agent reconnects within its dead-man, so its trolls run on. The
    new server's activation ids must not repeat the old ones: the agent would overwrite a live troll, which
    then answers to no stop path at all."""
    room, rt, agent, t = make()
    await room.fire("x.a", "The OS")
    old = entry(room, "x.a").get("activation")
    restarted = oos_server.Room()                         # what a restarted server starts with
    oos_server.room, agent.room = restarted, restarted
    restarted.agent, restarted.agent_seen, restarted.manifest = agent, time.monotonic(), room.manifest
    restarted.adopt(rt.state())                           # the hello
    await restarted.fire("x.b", "The OS")
    new = entry(restarted, "x.b").get("activation")
    check("activation ids do not repeat after a server restart", old and new and old != new, f"{old} then {new}")
    check("  ... both trolls are on, and the agent tracks both", t["a"].running and t["b"].running
          and len(rt.active) == 2, str(list(rt.active)))
    await restarted.stop_all("Operator")
    check("  ... and STOP ALL stops both", not t["a"].running and not t["b"].running)


async def a_failed_start_does_not_stall_the_round():
    """window.drift raises "no windows to move" when the volunteer closed every window. The round must try the
    next troll, and skip the broken one for a while, instead of retrying it every step and never escalating."""
    with Base("x.broken", "x.a", "x.b"):
        room, rt, agent, t = make(Broken("x.broken"))
        await room.set_round(True)
        due(room)
        await room._round_tick()
        check("a troll that cannot start: the round turns on the next one in the same step",
              effects(room) == ["x.a"], str(effects(room)))
        left = room.next_troll_at - time.monotonic()
        check("  ... and the countdown restarts as usual", left > room.round_step_s - 1, f"{left:.1f} s")
        due(room)
        await room._round_tick()
        check("  ... the next step does not retry the broken one first", effects(room) == ["x.a", "x.b"],
              str(effects(room)))
        check("  ... which is not offered while it is resting", room.next_troll() is None, str(room.next_troll()))
        await oos_server.handle_operator({"t": "op.reset_round"})
        check("  ... until op.reset_round", room.next_troll() == "x.broken", str(room.next_troll()))
        await rt.stop_all("test")


async def stop_all_ends_the_round():
    """STOP ALL is the emergency stop: it ends the round too, so Resume does not fire a troll within 0.5 s.
    The operator starts a new round deliberately."""
    room, rt, agent, t = make()
    await room.set_round(True)
    await room.fire("x.a", "The OS")
    await room.stop_all("Operator")
    await settle()                                        # the round off goes out after the stop, unawaited
    snap = room.snapshot("operator", None)
    check("STOP ALL ends the round", not room.round_on and snap["room"]["round"]["on"] is False, str(snap["room"]["round"]))
    check("  ... on the agent too (normal time limits again)", not rt.round_mode)
    check("  ... with the stop sent before the round off", [f["t"] for f in agent.sent][-2:] == ["stop_all", "round"],
          str([f["t"] for f in agent.sent][-2:]))
    code = await oos_server.handle_operator({"t": "op.round", "on": False})   # what tools/demo reset sends next
    check("  ... End round after it still answers ok", code == "ok", code)
    check("  ... and adds no second 'Round over' line", feed(room, "Round over") == [], str(feed(room, "Round over")))
    await oos_server.handle_operator({"t": "op.resume"})
    due(room)
    await room._round_tick()
    check("after Resume no troll fires", not room.active and not rt.active, str(effects(room)))

    # The panic chord (the agent holds by itself) during a round, then Resume: the round goes on after a
    # full step, not at once with whatever time had run out during the hold.
    room, rt, agent, t = make()
    await room.set_round(True)
    await room.fire("x.a", "The OS")
    await rt.stop_all("panic", hold=True)
    due(room)
    await room._round_tick()
    check("panic chord in a round: nothing fires while held", not rt.active)
    await oos_server.handle_operator({"t": "op.resume"})
    left = room.next_troll_at - time.monotonic()
    check("  ... Resume gives the volunteer a full step before the next troll", left > room.round_step_s - 1, f"{left:.1f} s")
    await rt.stop_all("test")


async def recharge_line_once():
    """Mashing F9 during the 20 s recharge must not flood the board's feed."""
    room, rt, agent, t = make()
    await room.fire("x.a", "The OS")
    await room.fire("x.b", "The OS")
    await room.request_challenge("The volunteer")
    await room.challenge_result({"challenge": room.challenge["id"], "passed": True, "score": 8})
    codes = [await room.request_challenge("The volunteer") for _ in range(6)]
    said = feed(room, "recharging")
    check("F9 mashed during the recharge: one feed line", len(said) == 1 and set(codes) == {"cooldown"}, str(said))
    await rt.stop_all("test")


async def penalty_wording():
    """A failed challenge says PENALTY! only when a penalty can start."""
    room, rt, agent, t = make()
    room.max_concurrent = 2
    await room.fire("x.a", "The OS")
    await room.fire("x.b", "The OS")                       # the room is full: no penalty can start
    await room.request_challenge("The volunteer")
    await room.challenge_result({"challenge": room.challenge["id"], "passed": False, "score": 1})
    await settle()
    check("a failed challenge in a full room does not announce a penalty", not feed(room, "PENALTY")
          and room.challenge.get("penalty") is None, str(feed(room, "OUT OF SYNC")))
    check("  ... it says why there is none", any("no room for a penalty" in s for s in feed(room, "OUT OF SYNC")),
          str(feed(room, "OUT OF SYNC")))
    await rt.stop_all("test")

    room, rt, agent, t = make(Broken("x.broken"))
    await room.fire("x.a", "The OS")
    await room.request_challenge("The volunteer")
    for e in ("x.b", NUKE):
        room.failed[e] = time.monotonic() + 60             # only the broken one is left to try
    await room.challenge_result({"challenge": room.challenge["id"], "passed": False, "score": 1})
    await settle()
    said = [f["text"] for f in room.feed]
    check("a penalty that fails to start: the feed ends by saying none could start", room.challenge.get("penalty") is None
          and "penalty could start" in said[-1], str(said[-3:]))
    await rt.stop_all("test")

    room, rt, agent, t = make()
    await room.fire("x.a", "The OS")
    await room.request_challenge("The volunteer")
    await room.challenge_result({"challenge": room.challenge["id"], "passed": False, "score": 1})
    await settle()
    check("a penalty that lands is still announced", feed(room, "PENALTY!") and room.challenge.get("penalty"),
          str(feed(room, "OUT OF SYNC")))
    await rt.stop_all("test")


async def a_frozen_screen_bought_in_a_round():
    """The Frozen screen is a one-shot (NEVER_ESCALATE). Bought from a phone during a round it keeps its own
    8 s, not the round's 10 min, which would leave a still picture on the projector for the whole demo."""
    room, rt, agent, t = make(Freeze())
    await room.set_round(True)
    sess = phone()
    code = await room.fire("display.freeze", sess["nick"], sess=sess)
    left = entry(room, "display.freeze").get("remaining_ms", 0)
    check("a phone's Frozen screen in a round: its own 8 s", code == "ok" and 0 < left <= 8_000, f"{code} {left // 1000} s")
    line = (feed(room, "unleashed") or [""])[-1]
    check("  ... and the feed says so", "FREEZE (8 s)" in line, line)
    await rt.stop_all("test")
    room, rt, agent, t = make(Freeze())
    await room.set_round(True)
    await room.fire("display.freeze", "Operator", ttl_ms=600_000)
    left = entry(room, "display.freeze").get("remaining_ms", 0)
    check("  ... an operator's in a round: at most its own 20 s", 0 < left <= 20_000, f"{left // 1000} s")
    await room.fire("x.a", "Operator")
    check("  ... while a normal troll still stays on", entry(room, "x.a").get("remaining_ms", 0) > 300_000)
    await rt.stop_all("test")


async def a_slow_start_is_answered():
    """The rm -rf can take several seconds to answer (it pauses every troll and opens a terminal first),
    longer than the 3 s the server used to wait: the buyer was told it failed and refunded while it played."""
    room, rt, agent, t = make(Slow("x.slow", 3.4))
    agent.background = True
    sess = phone()
    sess["credits"] = 60.0
    t0 = time.monotonic()
    code = await room.fire("x.slow", sess["nick"], sess=sess)
    check("a start that takes 3.4 s is answered ok", code == "ok", f"{code} after {time.monotonic() - t0:.1f} s")
    act = entry(room, "x.slow").get("activation")
    check("  ... the buyer is charged once and credited", room.credits(sess) < 50       # 60 - 20, plus 1/s regen
          and room.by.get(act) == sess["nick"] and room.trolls == 1, f"{room.credits(sess):.0f} credits, by {room.by.get(act)}")
    check("  ... and the feed names the buyer", feed(room, f"{sess['nick']} unleashed"), str(feed(room, "unleashed")))
    await rt.stop_all("test")

    # Slower than the server waits: told it failed, refunded, and so it must not stay on either.
    wait, oos_server.ENABLE_ACK_S = getattr(oos_server, "ENABLE_ACK_S", None), 0.3
    try:
        room, rt, agent, t = make(Slow("x.slow", 0.8))
        agent.background = True
        sess = phone()
        code = await room.fire("x.slow", sess["nick"], sess=sess)
        check("slower than the server waits: the buyer is told it failed", code == "agent_timeout", code)
        check("  ... and refunded", room.credits(sess) >= 49, f"{room.credits(sess):.0f} credits")
        await asyncio.sleep(1.0)
        await settle()
        check("  ... and it is not left playing (consistent with the refund)", not t["x.slow"].running
              and not rt.active, str(list(rt.active)))
        await rt.stop_all("test")
    finally:
        oos_server.ENABLE_ACK_S = wait


async def hello_while_held():
    """The control server restarts while the room is held (between demos): the agent's hello says held. That
    is not a panic, so the feed (and the board, in front of the next judge) must not say PANIC."""
    import aiohttp
    from aiohttp import test_utils
    token, oos_server.AGENT_TOKEN = oos_server.AGENT_TOKEN, "test-agent-token"
    server = test_utils.TestServer(oos_server.make_app())
    await server.start_server()
    try:
        async with aiohttp.ClientSession() as http:
            ws = await http.ws_connect(server.make_url("/agent"), headers={"Authorization": "Bearer test-agent-token"})
            rt = Runtime([Tracked("x.a")])
            await rt.set_round(True)                      # still in a round from before the restart
            await rt.stop_all("stop_all", epoch=3, hold=True)
            await ws.send_json({"v": 1, "t": "hello", "id": "m_1", "min_epoch": rt.min_epoch,
                                "manifest": rt.manifest(), "state": rt.state()})
            frames = []
            try:
                while True:
                    frames.append(await ws.receive_json(timeout=0.5))
            except (asyncio.TimeoutError, TypeError):
                pass
            r = oos_server.room
            check("hello while held: the restarted server is held", r.held)
            check("  ... with no PANIC line in the feed", not feed(r, "PANIC"), str([f["text"] for f in r.feed]))
            check("  ... and an agent left in round mode is told the round is off",
                  any(f.get("t") == "round" and f.get("on") is False for f in frames), str([f.get("t") for f in frames]))
            await ws.close()
    finally:
        oos_server.AGENT_TOKEN = token
        await server.close()


class Picks:
    """Forces the penalty's draw: shuffle puts `first` at the front, and the rm -rf roll never comes up."""
    def __init__(self, first):
        self.first = first

    def __enter__(self):
        self.old = oos_server.random.shuffle, oos_server.random.random
        oos_server.random.shuffle = lambda xs: xs.sort(key=lambda e: e != self.first)
        oos_server.random.random = lambda: 1.0

    def __exit__(self, *exc):
        oos_server.random.shuffle, oos_server.random.random = self.old


async def a_penalty_after_a_concurrent_buy():
    """The penalty's options are drawn before it waits for the room's lock. A phone's buy holding that lock can
    turn on the first pick meanwhile: the penalty must move on to the next one, not announce PENALTY! with
    nothing behind it."""
    room, rt, agent, t = make(Slow("x.s", 0.2), Tracked("x.c"))
    await room.fire("x.a", "The OS")
    await room.request_challenge("The volunteer")
    sess = phone()
    with Picks("x.s"):
        buy = asyncio.create_task(room.fire("x.s", sess["nick"], sess=sess))
        await asyncio.sleep(0)                            # the buy holds the lock while x.s takes 0.2 s to start
        await room.challenge_result({"challenge": room.challenge["id"], "passed": False, "score": 1})
        code = await buy
    said = [f["text"] for f in room.feed]
    check("a buy turns on the penalty's first pick first: the penalty lands on another troll",
          code == "ok" and room.challenge.get("penalty") in ("B", "C") and len(rt.active) == 3,
          f"buy {code}, penalty {room.challenge.get('penalty')}, running {effects(room)}")
    check("  ... and the feed never says none could start", not any("penalty could start" in s for s in said), str(said[-3:]))
    await rt.stop_all("test")


async def resume_while_the_round_ticks():
    """Resume after the panic chord, in a round whose countdown ran out while held: the round loop can tick
    while Resume waits for the agent's ack. It must not fire a troll at that moment."""
    room, rt, agent, t = make()
    await room.set_round(True)
    await room.fire("x.a", "The OS")
    await rt.stop_all("panic", hold=True)                 # the panic chord: the agent holds by itself
    due(room)                                             # the countdown ran out during the hold
    agent.background = True                               # Resume's ack comes later, as over a real socket
    resume = asyncio.create_task(oos_server.handle_operator({"t": "op.resume"}))
    await asyncio.sleep(0)                                # Resume is waiting for its ack...
    await room._round_tick()                              # ...when the round loop ticks
    code = await resume
    await settle()
    check("Resume after the panic chord: no troll fires while its ack is on the way",
          code == "ok" and not room.active and not rt.active, f"{code} {effects(room)}")
    left = room.next_troll_at - time.monotonic()
    check("  ... the next one waits a full step", left > room.round_step_s - 1, f"{left:.1f} s")
    agent.background = False
    await rt.stop_all("test")


async def f9_skips_a_one_shot():
    """A phone's Frozen screen keeps its own 8 s in a round, so it is gone before a challenge on it could end:
    F9 targets a troll that stays on instead. With nothing else on, it may still target the one-shot."""
    room, rt, agent, t = make(Freeze())
    await room.set_round(True)
    await room.fire("x.a", "The OS")
    sess = phone()
    await room.fire("display.freeze", sess["nick"], sess=sess)  # the newest troll on screen
    code = await room.request_challenge("The volunteer")
    check("F9 with a Frozen screen and a troll on: the challenge targets the troll", code == "ok"
          and room.challenge.get("effect") == "x.a", f"{code} {room.challenge.get('effect')}")
    await rt.stop_all("test")

    room, rt, agent, t = make(Freeze())
    await room.fire("display.freeze", "Operator")
    code = await room.request_challenge("The volunteer")
    check("  ... with only the Frozen screen on, F9 still has a target", code == "ok"
          and room.challenge.get("effect") == "display.freeze", f"{code} {room.challenge.get('effect')}")
    await rt.stop_all("test")


async def round_full_flag():
    """At the round's cap a due step adds nothing, so the snapshot says so (round.full) and pages can show
    "waiting for a free slot" instead of a countdown that reaches 0 with no troll."""
    room, rt, agent, t = make()
    saved = oos_server.ROUND_MAX_CONCURRENT
    oos_server.ROUND_MAX_CONCURRENT = 2
    try:
        room.max_concurrent = 1
        check("round.full is false with no round", room.snapshot("operator", None)["room"]["round"]["full"] is False)
        await room.set_round(True)
        await room.fire("x.a", "The OS")
        check("round.full is false below the cap", room.snapshot("operator", None)["room"]["round"]["full"] is False,
              str(effects(room)))
        await room.fire("x.b", "The OS")
        snap = room.snapshot("player", None)
        check("round.full is true at the cap", snap["room"]["round"]["full"] is True, str(effects(room)))
        await room.stop_all("Operator")
        await settle()
        check("round.full is false once STOP ALL ends the round", room.snapshot("operator", None)["room"]["round"]["full"] is False)
        await oos_server.handle_operator({"t": "op.resume"})
    finally:
        oos_server.ROUND_MAX_CONCURRENT = saved


# ---- ambient trolls (issue #109): the OS's own, never the audience's --------------------------------

class Ambient(Tracked):
    """Stands in for an ambient effect such as the clock swarm: "round" comes on with every round,
    "random" now and then during one, each time for its own default duration."""
    default_duration_ms, max_duration_ms = 20_000, 30_000

    def __init__(self, id, kind):
        super().__init__(id)
        self.ambient = kind


class BrokenAmbient(Broken):
    ambient = "round"


def menu_ids(room, role):
    return [m["effect"] for m in room.snapshot(role, None)["menu"]]


def soon(room, effect_id):
    """The "random" ambient effect is due now."""
    room.ambient_next[effect_id] = time.monotonic() - 0.1


async def ambient_never_reaches_the_audience():
    room, rt, agent, t = make(Ambient("x.always", "round"), Ambient("x.sometimes", "random"))
    check("ambient: the manifest says which effects are ambient",
          room.manifest["x.always"].get("ambient") == "round" and room.manifest["x.sometimes"].get("ambient") == "random"
          and room.manifest["x.a"].get("ambient") is None, str({e: m.get("ambient") for e, m in room.manifest.items()}))
    for role in ("player", "board"):
        ids = menu_ids(room, role)
        check(f"ambient: never on the {role}'s menu", "x.always" not in ids and "x.sometimes" not in ids
              and "x.a" in ids, str(ids))
    ops = room.snapshot("operator", None)["menu"]
    check("ambient: the operator's menu lists them, marked", {m["effect"]: m["ambient"] for m in ops
                                                             if m["ambient"]} == {"x.always": "round", "x.sometimes": "random"})
    sess = phone()
    before = room.credits(sess)
    code = await room.fire("x.always", sess["nick"], sess=sess)
    check("ambient: a phone that tries to buy one gets not_available", code == "not_available" and not room.active, code)
    check("  ... and pays nothing", room.credits(sess) >= before)
    code = await oos_server.handle_operator({"t": "op.fire", "effect": "x.always"})
    check("ambient: the operator can still fire one", code == "ok" and "x.always" in effects(room), code)
    check("  ... which does not count towards the unlocks", room.trolls == 0, str(room.trolls))
    await room.fire("x.a", "Operator")
    check("  ... while an ordinary troll does", room.trolls == 1, str(room.trolls))
    await rt.stop_all("test")

    with Base("x.always", "x.sometimes", "x.a"):
        room, rt, agent, t = make(Ambient("x.always", "round"), Ambient("x.sometimes", "random"))
        order = room.troll_order()
        check("ambient: rounds never escalate to one, even if listed in BASE_TROLLS",
              "x.always" not in order and "x.sometimes" not in order and order[0] == "x.a", str(order))
        await room.set_round(True)
        await room.fire("x.a", "The OS")
        await room.fire("x.b", "The OS")
        room.failed[NUKE] = time.monotonic() + 60             # only the ambient ones would be left to draw
        await room.request_challenge("The volunteer")
        await room.challenge_result({"challenge": room.challenge["id"], "passed": False, "score": 1})
        await settle()
        check("ambient: never drawn as a penalty", room.challenge.get("penalty") is None
              and "x.sometimes" not in effects(room) and "x.always" not in effects(room), str(effects(room)))
        check("  ... the feed says there was no room for one", feed(room, "no room for a penalty"), str(feed(room, "OUT OF SYNC")))
        await rt.stop_all("test")


async def f9_and_resync_skip_ambient():
    room, rt, agent, t = make(Ambient("x.always", "round"))
    await room.fire("x.a", "The OS")
    await room.fire("x.always", "The OS")                     # the newest troll on screen
    code = await room.request_challenge("The volunteer")
    check("ambient: F9 targets an ordinary troll, not the newer ambient one", code == "ok"
          and room.challenge.get("effect") == "x.a", f"{code} {room.challenge.get('effect')}")
    await rt.stop_all("test")

    room, rt, agent, t = make(Ambient("x.always", "round"))
    await room.fire("x.always", "The OS")
    code = await room.request_challenge("The volunteer")
    check("  ... with only the ambient one on, F9 targets it", code == "ok"
          and room.challenge.get("effect") == "x.always", f"{code} {room.challenge.get('effect')}")
    await rt.stop_all("test")

    room, rt, agent, t = make(Ambient("x.always", "round"))
    await room.fire("x.always", "The OS")                     # the oldest troll on screen
    await room.fire("x.a", "The OS")
    age(room)
    code = await room.fix(phone())
    check("ambient: a phone's Re-sync ends an ordinary troll, not the older ambient one", code == "ok"
          and effects(room) == ["x.always"], f"{code} {effects(room)}")
    code = await room.fix(phone())
    check("  ... and the ambient one once nothing else is on", code == "ok" and not room.active, f"{code} {effects(room)}")
    await room.fire("x.always", "The OS")
    age(room)
    await room.fire("x.a", "The OS")                          # on for less than 3 s
    sess = phone()
    before = room.credits(sess)
    code = await room.fix(sess)
    check("  ... not while a fresh ordinary troll is on (nothing_to_fix, free)", code == "nothing_to_fix"
          and effects(room) == ["x.always", "x.a"] and room.credits(sess) >= before, f"{code} {effects(room)}")
    await rt.stop_all("test")


async def always_on_with_every_round():
    room, rt, agent, t = make(Ambient("x.always", "round"))
    await room.set_round(True)
    await room._round_tick()
    on = entry(room, "x.always")
    check("ambient round: Start round turns it on (by The OS)", on and room.by.get(on.get("activation")) == "The OS",
          str(effects(room)))
    check("  ... with the round's time limit", on.get("remaining_ms", 0) > 300_000, f"{on.get('remaining_ms', 0) // 1000} s")
    check("  ... the feed says 'Always on'", feed(room, "Always on: Always"), str([f["text"] for f in room.feed]))
    check("  ... it unlocks nothing", room.trolls == 0, str(room.trolls))
    check("  ... and is no reason for a phone's menu to show it", "x.always" not in menu_ids(room, "player"))
    for _ in range(3):
        await room._round_tick()
    check("  ... it is turned on once, not at every tick", len(rt.active) == 1 and len(feed(room, "Always on")) == 1,
          str(list(rt.active)))
    await room.stop_all("Operator")
    await settle()
    check("ambient round: STOP ALL clears it", not room.active and not rt.active and not t["x.always"].running)
    await oos_server.handle_operator({"t": "op.resume"})
    await room._round_tick()
    check("  ... and it stays off after Resume (the round is over)", not rt.active, str(list(rt.active)))
    await oos_server.handle_operator({"t": "op.reset_round"})
    await oos_server.handle_operator({"t": "op.round", "on": True})
    await room._round_tick()
    check("  ... the next Start round turns it on again", effects(room) == ["x.always"] and t["x.always"].running,
          str(effects(room)))
    await oos_server.handle_operator({"t": "op.round", "on": False})
    check("ambient round: End round clears it", not rt.active and not t["x.always"].running, str(list(rt.active)))
    await room.set_round(True)
    await room._round_tick()
    check("  ... and the next Start round turns it on again", effects(room) == ["x.always"], str(effects(room)))
    await rt.stop_all("test")

    with Base("x.a"):
        room, rt, agent, t = make(BrokenAmbient("x.alwaysbroken"))
        await room.set_round(True)
        due(room)
        await room._round_tick()
        said = feed(room, "could not start")
        check("ambient round: one that cannot start is said once", len(said) == 1 and "Alwaysbroken" in said[0], str(said))
        check("  ... and the round carries on: its troll still lands", effects(room) == ["x.a"], str(effects(room)))
        for _ in range(3):
            await room._round_tick()
        check("  ... not retried at every tick", len(feed(room, "could not start")) == 1, str(feed(room, "could not start")))
        await rt.stop_all("test")


async def always_on_comes_back():
    """An always-on troll held back at Start round (the rm -rf playing, a full room) comes on once it can,
    and the panic chord followed by Resume turns it back on: it is never lost for the rest of a demo."""
    room, rt, agent, t = make(Ambient("x.always", "round"))
    await room.fire(NUKE, "Operator")                         # a phone's rm -rf is playing
    await oos_server.handle_operator({"t": "op.round", "on": True})
    for _ in range(3):
        await room._round_tick()
    check("ambient round: Start round during the rm -rf waits for the show", "x.always" not in effects(room)
          and not feed(room, "could not start"), f"{effects(room)} {feed(room, 'Always on')}")
    t["nuke"].done.set()
    await settle()
    await room._round_tick()
    check("  ... and comes on once it is over", "x.always" in effects(room) and t["x.always"].running
          and len(feed(room, "Always on")) == 1, f"{effects(room)} {feed(room, 'Always on')}")
    await rt.stop_all("test")

    room, rt, agent, t = make(Ambient("x.always", "round"))
    saved = oos_server.ROUND_MAX_CONCURRENT
    oos_server.ROUND_MAX_CONCURRENT = 1
    try:
        room.max_concurrent = 1
        await room.fire("x.a", "Operator")
        await room.set_round(True)
        await room._round_tick()
        check("ambient round: in a full room it waits, quietly", effects(room) == ["x.a"]
              and not feed(room, "could not start"), f"{effects(room)} {feed(room, 'Always on')}")
        await oos_server.handle_operator({"t": "op.disable", "activation": entry(room, "x.a")["activation"]})
        await room._round_tick()
        check("  ... and comes on once a slot frees", effects(room) == ["x.always"], str(effects(room)))
    finally:
        oos_server.ROUND_MAX_CONCURRENT = saved
        await rt.stop_all("test")

    room, rt, agent, t = make(Ambient("x.always", "round"))
    await room.set_round(True)
    await room._round_tick()
    await rt.stop_all("panic", hold=True)                     # the panic chord: the agent stops and holds by itself
    await settle()
    await room._round_tick()
    check("ambient round: the panic chord stops it", not rt.active and room.held and room.round_on)
    await oos_server.handle_operator({"t": "op.resume"})
    await room._round_tick()
    check("  ... and Resume turns it back on", effects(room) == ["x.always"] and t["x.always"].running,
          str(effects(room)))
    await rt.stop_all("test")


async def random_ambient_schedule():
    room, rt, agent, t = make(Ambient("x.sometimes", "random"))
    await room.set_round(True)
    first = room.ambient_next.get("x.sometimes", 0) - time.monotonic()
    check("ambient random: the first time is 20-50 s after Start round", 19 < first <= 50, f"{first:.1f} s")
    await room._round_tick()
    check("  ... not at once", not room.active, str(effects(room)))
    soon(room, "x.sometimes")
    await room._round_tick()
    on = entry(room, "x.sometimes")
    check("ambient random: when due, The OS turns it on", on and room.by.get(on.get("activation")) == "The OS",
          str(effects(room)))
    check("  ... for its own default duration, not the round's 10 min", 0 < on.get("remaining_ms", 0) <= 20_000,
          f"{on.get('remaining_ms', 0) // 1000} s")
    check("  ... worded like any OS troll", feed(room, "The OS unleashed SOMETIMES (19 s)") or
          feed(room, "The OS unleashed SOMETIMES (20 s)"), str(feed(room, "unleashed")))
    check("  ... it unlocks nothing", room.trolls == 0, str(room.trolls))
    await room._round_tick()
    check("  ... once (not again while it is on)", len(rt.active) == 1, str(list(rt.active)))
    await oos_server.handle_operator({"t": "op.disable", "activation": on["activation"]})
    await room._round_tick()
    gap = room.ambient_next.get("x.sometimes", 0) - time.monotonic()
    check("ambient random: after it ends, the next time is 90-180 s later", 89 < gap <= 180 and not room.active,
          f"{gap:.1f} s")
    await rt.stop_all("test")

    room, rt, agent, t = make(Ambient("x.sometimes", "random"))
    await room.set_round(True)
    await room.fire("x.a", "The OS")
    await room.request_challenge("The volunteer")
    soon(room, "x.sometimes")
    await room._round_tick()
    retry = room.ambient_next.get("x.sometimes", 0) - time.monotonic()
    check("ambient random: never while a challenge runs", "x.sometimes" not in effects(room), str(effects(room)))
    check("  ... it tries again a few seconds later", 3 < retry <= 5.1, f"{retry:.1f} s")
    await rt.stop_all("test")

    room, rt, agent, t = make(Ambient("x.sometimes", "random"))
    await room.set_round(True)
    await room.fire(NUKE, "Penalty")
    soon(room, "x.sometimes")
    await room._round_tick()
    retry = room.ambient_next.get("x.sometimes", 0) - time.monotonic()
    check("ambient random: never while a solo show plays", "x.sometimes" not in effects(room) and 3 < retry <= 5.1,
          f"{effects(room)} {retry:.1f} s")
    t["nuke"].done.set()
    await settle()
    soon(room, "x.sometimes")
    await room._round_tick()
    check("  ... and on once it is over", "x.sometimes" in effects(room), str(effects(room)))
    await rt.stop_all("test")

    room, rt, agent, t = make(Ambient("x.sometimes", "random"))
    await room.set_round(True)
    await rt.stop_all("panic", hold=True)                     # the panic chord: the agent holds by itself
    soon(room, "x.sometimes")
    await room._round_tick()
    check("ambient random: never while held", not rt.active and room.held)
    await oos_server.handle_operator({"t": "op.resume"})
    wait = room.ambient_next.get("x.sometimes", 0) - time.monotonic()
    check("  ... after Resume it waits a full step, like the round's next troll", wait > room.round_step_s - 1,
          f"{wait:.1f} s")
    await room._round_tick()
    check("  ... so nothing comes on at once", not rt.active, str(list(rt.active)))
    await rt.stop_all("test")

    room, rt, agent, t = make(Ambient("x.sometimes", "random"))
    saved = oos_server.ROUND_MAX_CONCURRENT
    oos_server.ROUND_MAX_CONCURRENT = 1
    try:
        room.max_concurrent = 1
        await room.set_round(True)
        await room.fire("x.a", "The OS")
        soon(room, "x.sometimes")
        await room._round_tick()
        check("ambient random: counts towards the round's cap (full: not on, tries again soon)",
              effects(room) == ["x.a"] and room.ambient_next["x.sometimes"] - time.monotonic() <= 5.1, str(effects(room)))
    finally:
        oos_server.ROUND_MAX_CONCURRENT = saved
        await rt.stop_all("test")

    room, rt, agent, t = make(Ambient("x.sometimes", "random"))
    soon(room, "x.sometimes")
    await room._round_tick()
    check("ambient random: never outside a round", not room.active, str(effects(room)))
    await rt.stop_all("test")


async def always_on_after_ttl():
    """The agent caps every activation at 10 min (ROUND_MAX_TTL_MS): an always-on troll that hits it mid-round
    comes back, so it stays on all round; an operator Stop (or any stop) is final."""
    room, rt, agent, t = make(Ambient("x.always", "round"))
    await room.set_round(True)
    await room._round_tick()
    act = next(iter(rt.active.values()))
    await rt._end(act, "ttl")
    await settle()
    await room._round_tick()
    check("ambient round: back on after the agent's time limit ends it mid-round",
          effects(room) == ["x.always"] and t["x.always"].running, str(effects(room)))
    act = next(iter(rt.active.values()))
    await rt._end(act, "disabled")
    await settle()
    await room._round_tick()
    check("  ... but not after an operator Stop", not rt.active and not t["x.always"].running
          and "x.always" not in room.always_on_due, f"{list(rt.active)} {room.always_on_due}")
    await rt.stop_all("test")


async def flip_never_escalates():
    room, rt, agent, t = make(Tracked("display.flip"))
    await room.set_round(True)
    check("Upside down is never in the round's escalation order", "display.flip" not in room.troll_order(),
          str(room.troll_order()))
    check("  ... nor among the penalties (NEVER_ESCALATE)", "display.flip" in oos_server.NEVER_ESCALATE)
    await rt.stop_all("test")
async def the_joke_reaches_the_pages():
    """Issue #110: when the desktop says "jk we got you", the agent sends event "joke" (core.emit), and every
    snapshot carries room.joke_ms (time left, 0 when none) so every phone and the board say it too. Capped at
    10 s; STOP ALL, panic, a new round, the end of rm -rf /, and an agent that goes or comes back clear it."""
    from oos_agent import core
    room, rt, agent, t = make()
    joke_ms = lambda: room.snapshot("player", None)["room"]["joke_ms"]        # noqa: E731
    check("joke_ms is 0 when nothing is joking", joke_ms() == 0, str(joke_ms()))
    saved = core.EMIT
    core.EMIT = lambda ev: room.joke(ev) if ev.get("kind") == "joke" else None   # as ws_agent routes it
    try:
        await room.fire(NUKE, "Penalty")
        t["nuke"].emit({"kind": "joke", "ms": 4000})                            # what FakeRm._joke sends
        check("event joke sets joke_ms on every snapshot", 3500 < joke_ms() <= 4000
              and 3500 < room.snapshot("board", None)["room"]["joke_ms"] <= 4000, str(joke_ms()))
        check("  ... and wakes the broadcaster", room.dirty.is_set())
        t["nuke"].done.set()
        await settle()
        check("the end of the rm -rf show clears it", joke_ms() == 0 and NUKE not in effects(room), str(joke_ms()))
    finally:
        core.EMIT = saved
    room.joke({"kind": "joke", "ms": 60_000})
    check("joke_ms is capped at 10 s", 9000 < joke_ms() <= 10_000, str(joke_ms()))
    room.joke({"kind": "joke", "ms": "soon"})
    check("a bad ms falls back to 4 s, never raises", 3000 < joke_ms() <= 4000, str(joke_ms()))
    room.joke({"kind": "joke", "ms": float("inf")})
    check("an infinite ms (JSON Infinity) falls back to 4 s, never raises", 3000 < joke_ms() <= 4000, str(joke_ms()))
    room.joke({"kind": "joke", "ms": -5})
    check("a negative ms shows nothing", joke_ms() == 0, str(joke_ms()))
    room.joke({"kind": "joke", "ms": 4000})
    await room.stop_all("Operator")
    check("STOP ALL clears it", joke_ms() == 0, str(joke_ms()))
    room.joke({"kind": "joke", "ms": 4000})
    check("  ... and no joke starts while everything is held", joke_ms() == 0, str(joke_ms()))
    await oos_server.handle_operator({"t": "op.resume"})
    room.joke({"kind": "joke", "ms": 4000})
    await rt.stop_all("panic", hold=True)
    await settle()
    check("panic (both Shifts+Esc) clears it", room.held and joke_ms() == 0, str(joke_ms()))
    await oos_server.handle_operator({"t": "op.resume"})
    room.joke({"kind": "joke", "ms": 4000})
    await oos_server.handle_operator({"t": "op.reset_round"})
    check("a new round (reset) clears it", joke_ms() == 0, str(joke_ms()))
    room.joke({"kind": "joke", "ms": 4000})
    await room.set_round(True)
    check("starting a round clears it", joke_ms() == 0, str(joke_ms()))
    await room.stop_all("Operator")


async def always_ambient_is_always_on_and_invisible():
    """ambient "always" (the shell trolls): on round or not, restarted when a time limit ends it, cleared by
    STOP ALL until Resume, back after End round; never on phones or the board, never taking a slot."""
    room, rt, agent, t = make(Ambient("x.duck", "always"), Ambient("x.cd", "always"))
    room.max_concurrent = 2
    room.always_due = set(room.ambient_ids("always"))         # as the agent's hello sets it
    feed_before = len(room.feed)
    await room._round_tick()
    check("always: on with no round", sorted(effects(room)) == ["x.cd", "x.duck"] and t["x.duck"].running
          and t["x.cd"].running and not room.round_on, str(effects(room)))
    check("always: no feed line for the room", len(room.feed) == feed_before, str(room.feed[feed_before:]))
    for role in ("player", "board"):
        snap = room.snapshot(role, None)
        check(f"always: not in the {role}'s running list", not snap["active"], str(snap["active"]))
    ops = [a["effect"] for a in room.snapshot("operator", None)["active"]]
    check("always: the operator sees both (to Stop one)", sorted(ops) == ["x.cd", "x.duck"], str(ops))
    check("always: they take no slot", room.counted() == 0, str(room.counted()))
    sess = phone()
    a = await room.fire("x.a", sess["nick"], sess=sess)
    b = await room.fire("x.b", sess["nick"], sess=sess)
    check("always: phones still get the full cap for their own trolls", (a, b) == ("ok", "ok"), f"{a} {b}")
    check("  ... and the room shows only those", sorted(x["effect"] for x in room.snapshot("player", None)["active"])
          == ["x.a", "x.b"])
    for k in ("x.a", "x.b"):
        await oos_server.handle_operator({"t": "op.disable", "activation": entry(room, k)["activation"]})
    await settle()

    act = next(a for a in rt.active.values() if a.effect.id == "x.duck")
    await rt._end(act, "ttl")
    await settle()
    await room._round_tick()
    check("always: back on after a time limit ends it, out of a round", "x.duck" in effects(room)
          and t["x.duck"].running, str(effects(room)))

    act = next(a for a in rt.active.values() if a.effect.id == "x.cd")
    await oos_server.handle_operator({"t": "op.disable", "activation": act.id})
    await settle()
    await room._round_tick()
    check("always: an operator Stop keeps it off", "x.cd" not in effects(room) and not t["x.cd"].running)

    await room.stop_all("Operator")
    await settle()
    await room._round_tick()
    check("always: STOP ALL clears them and they stay off while held", not rt.active and not t["x.duck"].running)
    await oos_server.handle_operator({"t": "op.resume"})
    await settle()
    await room._round_tick()
    check("always: Resume brings both back (the Stopped one too)", sorted(effects(room)) == ["x.cd", "x.duck"],
          str(effects(room)))

    await room.set_round(True)
    await room._round_tick()
    await room.set_round(False)
    await settle()
    await room._round_tick()
    check("always: End round turns everything off, then they come straight back",
          sorted(effects(room)) == ["x.cd", "x.duck"] and t["x.duck"].running and t["x.cd"].running,
          str(effects(room)))
    await rt.stop_all("test")


async def always_waits_for_the_nuke():
    room, rt, agent, t = make(Ambient("x.duck", "always"))
    await room.fire(NUKE, "Operator")
    await settle()
    room.always_due = {"x.duck"}
    await room._round_tick()
    check("always: never starts while the rm -rf has the screen", not t["x.duck"].running
          and "x.duck" in room.always_due, str(effects(room)))
    t["nuke"].done.set()
    for _ in range(5):
        await settle()
        await asyncio.sleep(0.01)
    await room._round_tick()
    check("  ... and comes on once it is over", t["x.duck"].running, str(effects(room)))
    await rt.stop_all("test")


async def main():
    await resync_during_the_show()
    await resync_skips_paused_and_solo()
    await older_agent()
    await f9_during_the_show()
    await penalty_in_a_round()
    await console_settings()
    await stop_paths_end_the_show()
    await challenge_after_stop_paths()
    for test in (a_won_resync_sticks, countdown_during_a_challenge, a_slow_page_cannot_freeze_the_rest,
                 activation_ids_survive_a_server_restart, a_failed_start_does_not_stall_the_round,
                 stop_all_ends_the_round, recharge_line_once, penalty_wording, a_frozen_screen_bought_in_a_round,
                 a_slow_start_is_answered, hello_while_held, a_penalty_after_a_concurrent_buy,
                 resume_while_the_round_ticks, f9_skips_a_one_shot, round_full_flag,
                 ambient_never_reaches_the_audience, f9_and_resync_skip_ambient, always_on_with_every_round,
                 always_on_comes_back, random_ambient_schedule, always_on_after_ttl, flip_never_escalates,
                 the_joke_reaches_the_pages, always_ambient_is_always_on_and_invisible,
                 always_waits_for_the_nuke):
        try:
            await test()
        except Exception as exc:                          # one broken case must not hide the others' results
            check(f"{test.__name__} ran to the end", False, f"{type(exc).__name__}: {exc}")


if __name__ == "__main__":
    asyncio.run(main())
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
