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


class Agent:
    """Stands in for the agent's socket: every command goes to the real Runtime, and the
    Runtime's state and events go back to the room, as __main__.Control sends them."""
    def __init__(self, room, rt):
        self.room, self.rt, self.sent, self.events = room, rt, [], []
        rt.on_change = lambda: room.adopt(rt.state())
        rt.on_event = self._event

    def _event(self, ev):
        self.events.append(ev)
        self.room.ended(ev)

    def sent_t(self, t):
        return [f for f in self.sent if f.get("t") == t]

    async def send_json(self, frame):
        self.sent.append(frame)
        self.room.agent_seen = time.monotonic()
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


def make():
    room = oos_server.Room()
    oos_server.room = room                       # handle_operator and handle_player use the global
    trolls = {"a": Tracked("x.a"), "b": Tracked("x.b"), "nuke": Nuke()}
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


async def main():
    await resync_during_the_show()
    await resync_skips_paused_and_solo()
    await older_agent()
    await f9_during_the_show()
    await penalty_in_a_round()
    await stop_paths_end_the_show()
    await challenge_after_stop_paths()


if __name__ == "__main__":
    asyncio.run(main())
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
