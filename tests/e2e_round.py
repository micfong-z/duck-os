#!/usr/bin/env python3
"""End-to-end checks for rounds (escalating trolls that stay on) and the resync challenge.
Runs inside the desktop container: tools/mvp test runs it, or tools/mvp test e2e_round.py.

The volunteer's keys go in through the agent's VNC proxy, exactly as a browser sends them:
F9 to ask for a challenge, Space on the beat. The logging window shows what reaches the desktop.
"""
import asyncio
import subprocess
import sys
import time

sys.path.insert(0, "/opt/oos/tests")
from e2e import SERVER, Client, Rfb, keylog_window, log_lines, operator  # noqa: E402

XK_F9, XK_SPACE = 0xFFC6, 0x20
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<56} {detail}", flush=True)

def trolls(snap):
    """The trolls running, without the OS's "always" ambient ones (the shell trolls), which are on all
    the time and come straight back after Resume and End round by design."""
    always = {m["effect"] for m in snap.get("menu", []) if m.get("ambient") == "always"}
    return [a for a in snap.get("active", []) if a["effect"] not in always]



def challenge(snap):
    return (snap or {}).get("room", {}).get("challenge") or {}


def plain(snap):
    """The trolls on screen that are not the OS's ambient ones (the operator's menu marks those)."""
    ambient = {m["effect"] for m in (snap or {}).get("menu", []) if m.get("ambient")}
    return [a for a in (snap or {}).get("active", []) if a["effect"] not in ambient]


def keys_since(n):
    return [line.split(" ", 2)[1] for line in log_lines()[n:]]


async def run():
    op = await operator()
    snap = await op.until(lambda s: s["room"]["agent_online"] and s["menu"], 20)
    if snap and snap["room"]["held"]:
        await op.call(t="op.resume")
    await op.call(t="op.round", on=False)
    await op.call(t="op.test_mode", on=False)               # test mode would keep the Frozen screen on below
    await op.clear()
    await op.call(t="op.reset_round")
    await op.call(t="op.config", round_step_s=5)
    keylog_window()
    rfb = Rfb()

    # --- escalation ---------------------------------------------------------
    seen = max((f["n"] for f in (op.snap or {}).get("feed", [])), default=0)
    check("start a round", await op.call(t="op.round", on=True) == "ok")
    snap = await op.until(lambda s: s["room"]["round"]["on"] and plain(s), 9)
    first = plain(snap)[0] if snap else {}
    check("the OS turns on a troll by itself", first.get("by") == "The OS", f"{first.get('name')} by {first.get('by')}")
    check("and it stays on (no 10-60 s limit)", first.get("remaining_ms", 0) > 300_000, f"{first.get('remaining_ms', 0) // 1000} s left")
    always = [m["effect"] for m in (snap or {}).get("menu", []) if m.get("ambient") == "round"]
    if always:                                               # the OS's always-on trolls (#109), when the agent has any
        on = {a["effect"]: a for a in (snap or {}).get("active", [])}
        check("the always-on trolls came on with the round, by The OS",
              all(on.get(e, {}).get("by") == "The OS" and on[e].get("remaining_ms", 0) > 300_000 for e in always),
              str({e: on.get(e, {}).get("by") for e in always}))
        lines = [f["text"] for f in (snap or {}).get("feed", []) if f["n"] > seen and f["text"].startswith("Always on:")]
        check("  ... each said once in the feed as 'Always on'", len(lines) == len(always)
              and not any("could not start" in x for x in lines), str(lines))
    await op.call(t="op.config", round_step_s=120)           # no more escalation during the rest of the test
    check("an operator troll in a round stays on too",
          await op.call(t="op.fire", effect="input.backspace_betrayal") == "ok")
    snap = await op.until(lambda s: any(a["effect"] == "input.backspace_betrayal" for a in s["active"]))
    bksp = next((a for a in (snap or {}).get("active", []) if a["effect"] == "input.backspace_betrayal"), {})
    check("  ... with no time limit to speak of", bksp.get("remaining_ms", 0) > 300_000, f"{bksp.get('remaining_ms', 0) // 1000} s left")

    # A one-shot is the exception: a phone's Frozen screen keeps its own 8 s in a round.
    phone = await Client("player").open()
    code = await phone.call(t="buy", effect="display.freeze")
    snap = await op.until(lambda s: any(a["effect"] == "display.freeze" for a in s["active"]), 3)
    frz = next((a for a in (snap or {}).get("active", []) if a["effect"] == "display.freeze"), {})
    check("a phone's Frozen screen in a round keeps its own 8 s", code == "ok" and 0 < frz.get("remaining_ms", 0) <= 8_000,
          f"{code}, {frz.get('remaining_ms', 0) // 1000} s left")
    await phone.close()
    snap = await op.until(lambda s: all(a["effect"] != "display.freeze" for a in s["active"]), 11)
    check("  ... and it is gone after them, by itself", snap is not None)

    # --- a failed challenge: penalty ----------------------------------------
    before_keys = len(log_lines())
    count = len(plain(snap)) if snap else 0                 # a random ambient troll may come or go meanwhile
    rfb.tap(XK_F9)
    snap = await op.until(lambda s: challenge(s).get("state") == "running", 4)
    check("F9 starts a resync challenge", snap is not None, str(challenge(snap)))
    check("  ... on the newest troll", challenge(snap).get("target") == "Backspace betrayal", challenge(snap).get("target"))
    snap = await op.until(lambda s: challenge(s).get("state") in ("passed", "failed", "lost"), 15)
    check("not tapping fails it", challenge(snap).get("state") == "failed", str(challenge(snap)))
    snap = await op.until(lambda s: any(a["by"] == "Penalty" for a in s["active"]), 4)
    penalty = next((a["name"] for a in (snap or {}).get("active", []) if a["by"] == "Penalty"), None)
    names = [f"{a['name']} by {a['by']}" for a in (snap or {}).get("active", [])]
    check("a failure adds a penalty troll", penalty is not None and len(plain(snap)) == count + 1,
          f"{penalty}; running: {names}; before: {count}")
    check("F9 never reached the desktop", "F9" not in keys_since(before_keys), str(keys_since(before_keys)))

    rfb.tap(XK_F9)
    await asyncio.sleep(1.0)
    snap = await op.until(lambda s: True)
    check("straight after, F9 is recharging", challenge(snap).get("state") != "running", str(challenge(snap).get("state")))
    if penalty == "rm -rf /":                                # the 3% penalty: F9 waits until its show is over,
        snap = await op.until(lambda s: all(a["name"] != penalty for a in s["active"]), 55)   # and then it is gone
        print(f"      (the penalty was the rm -rf; it ended by itself: {snap is not None})", flush=True)
        left = plain(snap or op.snap)                        # F9 never targets an ambient one
        penalty = max(left, key=lambda a: int(a["activation"].rsplit("_", 1)[-1]))["name"] if left else None

    # --- a passed challenge: the troll goes ---------------------------------
    await op.call(t="op.reset_round")                        # clears the 20 s challenge cooldown
    before_keys = len(log_lines())
    rfb.tap(XK_F9)
    snap = await op.until(lambda s: challenge(s).get("state") == "running" and challenge(s).get("first_beat_in_ms") is not None, 4)
    got = time.monotonic()
    ch = challenge(snap)
    target = ch.get("target")
    check("the next challenge targets the penalty troll (the newest)", target == penalty, f"{target} vs {penalty}")
    beat0 = got + ch.get("first_beat_in_ms", 2000) / 1000
    for i in range(ch.get("beats", 8)):
        await asyncio.sleep(max(0.0, beat0 + i * ch["interval_ms"] / 1000 - time.monotonic()))
        rfb.tap(XK_SPACE)
    snap = await op.until(lambda s: challenge(s).get("state") in ("passed", "failed", "lost"), 10)
    ch = challenge(snap)
    check("tapping Space on the beat passes", ch.get("state") == "passed",
          f"{ch.get('state')} {ch.get('score')}/{ch.get('beats')}, mean {ch.get('mean_abs_ms')} ms off")
    snap = await op.until(lambda s: all(a["name"] != target for a in s["active"]), 4)
    check("  ... and removes that troll", snap is not None, str(target))
    left = ((snap or op.snap)["room"]["round"].get("next_troll_ms") or 0) // 1000
    check("  ... and the round waits a full step before the next troll", left >= 110, f"next troll in {left} s (step 120 s)")
    check("Space never reached the desktop during it", "space" not in keys_since(before_keys), str(keys_since(before_keys)))

    # --- the stop paths still win, and STOP ALL ends the round ---------------
    await op.call(t="op.config", round_step_s=5)             # a countdown left running would fire at once on Resume
    async with op.http.post(SERVER + "/api/op/stop_all") as r:
        check("STOP ALL during a round", r.status == 200)
    snap = await op.until(lambda s: s["room"]["held"] and not trolls(s), 5)
    check("STOP ALL clears a round's permanent trolls", snap is not None)
    check("  ... and ends the round, as every page shows", snap is not None and not snap["room"]["round"]["on"],
          str((snap or {}).get("room", {}).get("round")))
    seen = max((f["n"] for f in (snap or op.snap)["feed"]), default=0)
    code = await op.call(t="op.round", on=False)             # what tools/demo reset sends next, still held
    snap = await op.until(lambda s: True, 1.0) or op.snap
    late = [f["text"] for f in snap["feed"] if f["n"] > seen and "Round over" in f["text"]]
    check("  ... End round while held still answers ok, with no second 'Round over'", code == "ok" and not late,
          f"{code} {late}")
    await asyncio.sleep(6)                                   # held for longer than a round step
    await op.call(t="op.resume")
    await op.until(lambda s: not s["room"]["held"])
    snap = await op.until(lambda s: bool(trolls(s)), 3)
    check("  ... so Resume brings no troll back", snap is None, str([a["name"] for a in trolls(snap or {})]))

    # --- ending a live round ------------------------------------------------
    # STOP ALL ended the round above, so start another to end it the normal way.
    await op.call(t="op.config", round_step_s=120)           # the step is still 5 from above: no escalation here
    check("a new round after STOP ALL", await op.call(t="op.round", on=True) == "ok")
    check("  ... an operator troll in it", await op.call(t="op.fire", effect="input.stale_click") == "ok")
    snap = await op.until(lambda s: s["room"]["round"]["on"]
                          and any(a["effect"] == "input.stale_click" for a in s["active"]), 3)
    stale = next((a for a in (snap or {}).get("active", []) if a["effect"] == "input.stale_click"), {})
    check("  ... stays on, with the round's cap of 8", stale.get("remaining_ms", 0) > 300_000
          and (snap or {}).get("room", {}).get("cap") == 8,
          f"{stale.get('remaining_ms', 0) // 1000} s left, cap {(snap or {}).get('room', {}).get('cap')}")
    seen = max((f["n"] for f in (snap or op.snap)["feed"]), default=0)
    check("end the round", await op.call(t="op.round", on=False) == "ok")
    snap = await op.until(lambda s: not s["room"]["round"]["on"] and not trolls(s), 5)
    check("ending it switches every troll off", snap is not None)
    room = (snap or op.snap)["room"]
    over = [f["text"] for f in (snap or op.snap)["feed"] if f["n"] > seen and "Round over" in f["text"]]
    check("  ... says 'Round over', and the cap is back to max_concurrent", over and room["cap"] == room["max_concurrent"],
          f"{over}, cap {room['cap']} of {room['max_concurrent']}")
    check("  ... and the agent's normal time limits are back",
          await op.call(t="op.fire", effect="input.stale_click", ttl_ms=600_000) == "ok")
    snap = await op.until(lambda s: any(a["effect"] == "input.stale_click" for a in s["active"]), 3)
    stale = next((a for a in (snap or {}).get("active", []) if a["effect"] == "input.stale_click"), {})
    check("  ... (10 min asked, at most 60 s given)", 0 < stale.get("remaining_ms", 0) <= 60_000,
          f"{stale.get('remaining_ms', 0) // 1000} s left")
    if stale:
        await op.call(t="op.disable", activation=stale["activation"])
    await op.until(lambda s: not trolls(s), 3)
    keylog_window()                                          # the round's trolls may have moved focus
    before_keys = len(log_lines())
    rfb.tap(XK_SPACE)
    for _ in range(30):
        if "space" in keys_since(before_keys):
            break
        await asyncio.sleep(0.05)
    check("Space reaches the desktop again", "space" in keys_since(before_keys), str(keys_since(before_keys)))
    await op.call(t="op.config", round_step_s=30)
    await op.call(t="op.reset_round")
    await op.close()


if __name__ == "__main__":
    asyncio.run(run())
    subprocess.run(["pkill", "-f", "tests/keylog.py"])
    print(f"\n{sum(results)}/{len(results)} checks passed")
    sys.exit(0 if results and all(results) else 1)
