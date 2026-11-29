#!/usr/bin/env python3
"""Build the UI fixtures from snapshots recorded off a real server.

    python3 web/fixtures/make_fixtures.py

Input:  web/fixtures/captured.jsonl (tools/mvp test tests/capture_snapshots.py > ...)
Output: web/fixtures/<name>.json, one per state, plus index.json listing them.

A fixture is what a page needs to render one state with no server:
  {"name", "title", "notes", "join_url", "snapshot", "toast"?}
"snapshot" is exactly what the server sends (role "player", so it carries "you"; the board and
operator pages ignore "you"). "toast" is a result code the phone page should show as if a tap
had just been refused. Variants are derived from real snapshots so the shape never drifts.
"""
import copy
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
JOIN_URL = "http://172.20.3.118:8080"
UNTIL_STOPPED_MS = 592_000          # what a round or test-mode troll shows: more than 300 s means "until stopped"

captured = {}
for line in (HERE / "captured.jsonl").read_text().splitlines():
    rec = json.loads(line)
    if rec["snapshot"]:
        captured.setdefault(rec["name"], {})[rec["role"]] = rec["snapshot"]


def base(name, role="player"):
    roles = captured[name]
    snap = copy.deepcopy(roles.get(role) or roles.get("player") or next(iter(roles.values())))
    if "you" not in snap:
        snap["you"] = {"nick": "Wobbly Otter", "credits": 50}
    return snap


def menu_set(snap, **by_effect):
    for m in snap["menu"]:
        for key, value in by_effect.get(m["effect"], {}).items():
            m[key] = value


def feed(snap, *texts, start=40):
    snap["feed"] = [{"n": start + i, "text": t} for i, t in enumerate(texts)]


def active_from_menu(snap, rows):
    """rows: (effect id, by, remaining_ms)"""
    names = {m["effect"]: m["name"] for m in snap["menu"]}
    snap["active"] = [{"activation": f"a_{70 + i}", "effect": e, "name": names[e], "by": by, "remaining_ms": ms}
                      for i, (e, by, ms) in enumerate(rows)]
    ids = {e for e, _, _ in rows}
    for m in snap["menu"]:
        m["active"] = m["effect"] in ids


fixtures = []


def add(name, title, notes, snap, toast=None):
    fx = {"name": name, "title": title, "notes": notes, "join_url": JOIN_URL, "snapshot": snap}
    if toast:
        fx["toast"] = toast
    fixtures.append(fx)


# --- everyday -------------------------------------------------------------------------------
s = base("idle")
s["room"]["players"] = 37
feed(s, "Agent connected with 14 effects", "Calm Heron re-synced Mouse lag", "Jolly Finch unleashed DRIFTING WINDOW (20 s)")
add("idle", "Idle, room open", "Nothing running, 50 credits, every effect affordable or not by tier.", s)

s = base("idle")
s["room"]["players"] = 0
s["feed"] = []
add("empty", "Fresh room", "No phones yet, empty feed. The board's join screen matters most here.", s)

s = base("busy")
s["room"]["players"] = 64
s["you"]["credits"] = 73
active_from_menu(s, [("input.key_lag", "Wobbly Otter", 11_400), ("window.drift", "Calm Heron", 4_200), ("app.stutter", "Operator", 13_900)])
feed(s, "Calm Heron unleashed DRIFTING WINDOW (20 s)", "Operator unleashed STUTTERING APP (15 s)",
     "Wobbly Otter unleashed KEYBOARD LAG (15 s)")
add("busy", "Three of three running", "The cap is reached: every buy button is blocked until a slot frees.", s)

s = base("cooldown")
s["room"]["players"] = 52
s["you"]["credits"] = 88
menu_set(s, **{"input.key_lag": {"cooldown_ms": 17_000}, "window.drift": {"cooldown_ms": 6_000},
               "app.stutter": {"cooldown_ms": 29_000}, "input.mouse_mirror": {"cooldown_ms": 2_000}})
active_from_menu(s, [("display.freeze", "Sneaky Lynx", 8_000)])
add("cooldown", "Cooling down", "Four effects on cooldown with different times left; one running.", s)

s = base("idle")
s["room"]["players"] = 41
s["you"]["credits"] = 12
active_from_menu(s, [("input.mouse_lag", "Brave Ibis", 9_000)])
add("broke", "Phone with 12 credits", "Cannot afford anything (cheapest is 20); credits refill at 1 a second. A refused tap was just answered.", s,
    toast="insufficient_credits")

s = base("idle")
s["room"]["players"] = 41
s["you"]["credits"] = 100
add("rich", "Wallet full", "100 credits, the cap: everything affordable.", s)

# --- operator states the audience must understand --------------------------------------------
s = base("held", "board")
s["you"] = {"nick": "Wobbly Otter", "credits": 64}
s["room"]["players"] = 58
feed(s, "Wobbly Otter unleashed MIRRORED MOUSE (10 s)", "Operator: STOP ALL")
add("held", "STOP ALL is holding", "Everything stopped and nothing can start until the operator resumes.", s)

s = base("idle")
s["room"]["paused"] = True
s["room"]["players"] = 58
s["you"]["credits"] = 64
feed(s, "Operator: audience paused")
add("paused", "Audience paused", "The operator has paused purchases; running effects finish on their own.", s)

s = base("idle")
s["room"]["agent_online"] = False
s["room"]["players"] = 23
feed(s, "Agent disconnected")
add("offline", "Desktop offline", "The agent in the desktop is not connected: nothing can be bought.", s)

s = base("busy")
s["room"]["test_mode"] = True
s["room"]["no_expiry"] = True
s["room"]["players"] = 3
active_from_menu(s, [("input.mouse_mirror", "Operator", 3_590_000), ("display.cursor_lag", "Calm Heron", 3_540_000)])
feed(s, "TEST MODE on: everything is free and effects stay on until stopped", "Operator unleashed MIRRORED MOUSE (until stopped)")
add("test_mode", "Test mode (rehearsal)", "Temporary: free, effects stay on until stopped. Must be unmistakable so nobody demos in it.", s)

# --- rounds and the resync challenge ----------------------------------------------------------
s = base("round", "board")
s["you"] = {"nick": "Giddy Quokka", "credits": 61}
s["room"]["players"] = 112
s["room"]["round"] = {"on": True, "step_s": 30, "next_troll_ms": 12_000}
active_from_menu(s, [("input.key_lag", "The OS", UNTIL_STOPPED_MS - 61_000), ("window.drift", "The OS", UNTIL_STOPPED_MS - 31_000),
                     ("input.drunk_cursor", "Giddy Quokka", UNTIL_STOPPED_MS - 4_000)])
feed(s, "ROUND STARTED: a new troll every 30 s. Press F9 to fight back", "Operator unleashed KEYBOARD LAG (until stopped)",
     "Operator unleashed DRIFTING WINDOW (until stopped)", "Giddy Quokka unleashed DRUNK CURSOR (until stopped)")
add("round", "Round in progress", "Trolls stay on until resynced; next troll in 12 s; the volunteer can press F9.", s)

s = base("round", "board")                     # the captured round snapshot, then at its cap
s["you"] = {"nick": "Giddy Quokka", "credits": 61}
s["room"]["players"] = 112
s["room"]["round"] = {"on": True, "step_s": 30, "next_troll_ms": 0, "full": True}
s["room"]["cap"] = 8
active_from_menu(s, [("input.key_lag", "The OS", UNTIL_STOPPED_MS - 241_000), ("window.drift", "The OS", UNTIL_STOPPED_MS - 211_000),
                     ("input.drunk_cursor", "Giddy Quokka", UNTIL_STOPPED_MS - 184_000), ("input.mouse_lag", "The OS", UNTIL_STOPPED_MS - 151_000),
                     ("input.stale_click", "Calm Heron", UNTIL_STOPPED_MS - 120_000), ("display.cursor_lag", "The OS", UNTIL_STOPPED_MS - 91_000),
                     ("app.stutter", "Brave Ibis", UNTIL_STOPPED_MS - 64_000), ("input.layout_drift", "The OS", UNTIL_STOPPED_MS - 31_000)])
feed(s, "ROUND STARTED: a new troll every 30 s. Press F9 to fight back", "Operator unleashed KEYBOARD LAG (until stopped)",
     "Calm Heron unleashed STALE CLICK (until stopped)", "Brave Ibis unleashed STUTTERING APP (until stopped)")
add("round_full", "Round at its cap", "Eight trolls on, the round's cap: the step is due but adds nothing until one is resynced (room.round.full).", s)

s = base("challenge_running", "board")
s["you"] = {"nick": "Giddy Quokka", "credits": 61}
s["room"]["players"] = 112
s["room"]["round"] = {"on": True, "step_s": 30, "next_troll_ms": 18_000}
active_from_menu(s, [("input.key_lag", "The OS", UNTIL_STOPPED_MS - 70_000), ("window.drift", "The OS", UNTIL_STOPPED_MS - 40_000)])
ch = s["room"]["challenge"]
ch.update({"target": "Drifting window", "first_beat_in_ms": 1_200, "by": "Volunteer"})
feed(s, "Operator unleashed DRIFTING WINDOW (until stopped)", "RESYNC ATTEMPT on DRIFTING WINDOW: tap Space on the beat!")
add("challenge_running", "Resync challenge running", "8 beats at 100 bpm, needs 6. Beat 0 in 1.2 s. Beat visuals off-guest are decorative (network lag).", s)

s = copy.deepcopy(s)
s["room"]["challenge"].update({"first_beat_in_ms": -2_400})
add("challenge_mid", "Challenge, halfway", "Same challenge 3.6 s later: beat 4 of 8 is due. For animation and beat-ring stills.", s)

s = base("challenge_result", "board")
s["you"] = {"nick": "Giddy Quokka", "credits": 61}
s["room"]["players"] = 112
s["room"]["round"] = {"on": True, "step_s": 30, "next_troll_ms": 24_000}
active_from_menu(s, [("input.key_lag", "The OS", UNTIL_STOPPED_MS - 80_000)])
s["room"]["challenge"].update({"state": "passed", "target": "Drifting window", "score": 7, "hits": 7, "misses": 0,
                               "mean_abs_ms": 48, "penalty": None, "ready_in_ms": 18_000})
feed(s, "RESYNC ATTEMPT on DRIFTING WINDOW: tap Space on the beat!", "RESYNCED DRIFTING WINDOW (7, off by 48 ms on average)")
add("challenge_passed", "Challenge passed", "Score 7 of 8 needed 6: the target troll is gone. Next attempt in 18 s.", s)

s = base("challenge_result", "board")
s["you"] = {"nick": "Giddy Quokka", "credits": 61}
s["room"]["players"] = 112
s["room"]["round"] = {"on": True, "step_s": 30, "next_troll_ms": 9_000}
active_from_menu(s, [("input.key_lag", "The OS", UNTIL_STOPPED_MS - 90_000), ("window.drift", "The OS", UNTIL_STOPPED_MS - 60_000),
                     ("terminal.fake_rm", "Penalty", 29_000)])
s["room"]["challenge"].update({"state": "failed", "target": "Drifting window", "score": 3, "hits": 4, "misses": 1,
                               "mean_abs_ms": 183, "penalty": "rm -rf /", "ready_in_ms": 19_000})
feed(s, "RESYNC ATTEMPT on DRIFTING WINDOW: tap Space on the beat!", "OUT OF SYNC (3, off by 183 ms): PENALTY!",
     "Penalty unleashed RM -RF / (30 s)")
add("challenge_failed", "Challenge failed, penalty", "Score 3, needed 6, off by 183 ms on average: penalty troll 'rm -rf /' fired.", s)

s = copy.deepcopy(s)
s["room"]["challenge"].update({"state": "lost", "score": None, "hits": None, "misses": None, "mean_abs_ms": None, "penalty": None})
feed(s, "The resync challenge got lost. Press F9 to try again")
add("challenge_lost", "Challenge lost", "The agent never reported a result (for example it restarted). Rare.", s)

# --- stress -----------------------------------------------------------------------------------
s = base("busy")
s["room"]["players"] = 287
s["you"] = {"nick": "Patient Dugong", "credits": 47}
active_from_menu(s, [("input.backspace_betrayal", "Patient Dugong", 9_800), ("display.cursor_mirror", "Mellow Quokka", 2_100),
                     ("terminal.fake_rm", "Sleepy Walrus", 27_400)])
menu_set(s, **{"input.layout_drift": {"cooldown_ms": 41_000}, "input.stale_click": {"cooldown_ms": 12_000}})
feed(s, "Patient Dugong unleashed BACKSPACE BETRAYAL (15 s)", "Mellow Quokka unleashed WRONG-SIDE CURSOR (10 s)",
     "Sleepy Walrus unleashed RM -RF / (30 s)", "Patient Dugong re-synced Drunk cursor", "Calm Heron re-synced Layout drift",
     "RESYNCED STALE CLICK (6, off by 97 ms on average)", "OUT OF SYNC (2, off by 240 ms): PENALTY!",
     "Dead-man switch ended Stuttering app")
add("crowded", "Full house, long text", "287 phones, the longest names and feed lines, cooldowns and a full cap at once.", s)

# --- rm -rf / has the screen ---------------------------------------------------------------
s = base("busy")
s["room"]["players"] = 96
s["room"]["trolls"] = 7
s["you"] = {"nick": "Giddy Quokka", "credits": 64}
active_from_menu(s, [("input.key_lag", "Calm Heron", 9_000), ("window.drift", "Brave Ibis", 14_000), ("terminal.fake_rm", "Sleepy Walrus", 41_000)])
for a in s["active"]:
    a["paused"] = a["effect"] != "terminal.fake_rm"
s["room"]["cap"] = s["room"]["max_concurrent"]
feed(s, "Calm Heron unleashed KEYBOARD LAG (15 s)", "Brave Ibis unleashed DRIFTING WINDOW (20 s)", "Sleepy Walrus unleashed RM -RF / (50 s)")
add("nuke_paused", "rm -rf / playing, others paused", "The nuke has the screen: the other trolls are paused (timers still run) and every buy waits until it ends.", s)

# --- the audience gets trolled too (issue #110) ----------------------------------------------
# Page effects: the phone (and for Colours the board) changes while these ids are in active[]. The captured
# menus predate them, so their menu entries are added here in the server's shape.
NEW_EFFECTS = {
    "display.color_swap": ("Colour swap", "Every colour on screen swaps around.", "display", 2),
    "display.flip": ("Upside down", "The whole screen turns upside down.", "display", 2),
    "time.clock_swarm": ("Clock swarm", "Clocks everywhere, all wrong. On average, exactly right.", "time", 2),
    "input.reverse_typing": ("Backwards typing", "Everything you type comes out backwards.", "input", 2),
    "display.window_trail": ("Laggy windows", "Windows leave a trail of ghost copies behind them.", "display", 1),
}


def with_new_effects(snap):
    have = {m["effect"] for m in snap["menu"]}
    for effect, (name, desc, cat, tier) in NEW_EFFECTS.items():
        if effect not in have:
            snap["menu"].append({"effect": effect, "name": name, "description": desc, "category": cat, "tier": tier,
                                 "price": {1: 20, 2: 40, 3: 80}[tier], "duration_ms": 15000, "cooldown_ms": 0, "active": False})
    return snap


for name, title, notes, rows in (
        ("fx_colour", "Colour swap on the audience too", "display.color_swap runs: the phone and the board swap their colours "
         "round (html.fx-colour) until it leaves active[].", [("display.color_swap", "Calm Heron", 12_000), ("input.key_lag", "Brave Ibis", 9_000)]),
        ("fx_flip", "Upside down on the phones", "display.flip runs: the phone page turns upside down (html.fx-flip); the board does not.",
         [("display.flip", "Sneaky Lynx", 13_000)]),
        ("fx_backwards", "Backwards typing on the phones", "input.reverse_typing runs: the phone's text reads backwards (html.fx-backwards); "
         "the board does not.", [("input.reverse_typing", "Jolly Finch", 11_000)]),
        ("fx_clocks", "Clock swarm on the phones", "time.clock_swarm runs: wrong clocks pile up under the phone's header, "
         "a mirrored pair every 2 s (1970 and its mirror first), until it leaves active[].", [("time.clock_swarm", "The OS", 20_000)]),
        ("fx_all", "Every page effect at once", "Colour swap, upside down and backwards typing together, plus Laggy windows (no page effect).",
         [("display.color_swap", "Calm Heron", 12_000), ("display.flip", "Sneaky Lynx", 13_000), ("input.reverse_typing", "Jolly Finch", 11_000),
          ("display.window_trail", "Brave Ibis", 8_000)])):
    s = with_new_effects(base("busy"))
    s["room"]["players"] = 48
    s["room"]["cap"] = s["room"]["max_concurrent"] = max(3, len(rows))
    active_from_menu(s, rows)
    feed(s, *[f"{by} unleashed {next(m['name'] for m in s['menu'] if m['effect'] == e).upper()} (15 s)" for e, by, _ in rows])
    add(name, title, notes, s)

s = with_new_effects(base("busy"))
s["room"]["players"] = 96
s["room"]["trolls"] = 7
s["room"]["joke_ms"] = 3_600
s["you"] = {"nick": "Giddy Quokka", "credits": 64}
active_from_menu(s, [("input.key_lag", "Calm Heron", 9_000), ("display.color_swap", "Brave Ibis", 14_000), ("terminal.fake_rm", "Sleepy Walrus", 6_000)])
for a in s["active"]:
    a["paused"] = a["effect"] != "terminal.fake_rm"
s["room"]["cap"] = s["room"]["max_concurrent"]
feed(s, "Calm Heron unleashed KEYBOARD LAG (15 s)", "Brave Ibis unleashed COLOUR SWAP (15 s)", "Sleepy Walrus unleashed RM -RF / (50 s)")
add("joke", "JK WE GOT YOU", "The desktop says 'jk we got you' at the end of rm -rf /: every phone and the board show it for room.joke_ms "
    "(3.6 s left; gone from &t=3600). Colour swap is paused while the nuke has the screen, so its page effect is off.", s)

for fx in fixtures:
    (HERE / f"{fx['name']}.json").write_text(json.dumps(fx, indent=1) + "\n")
(HERE / "index.json").write_text(json.dumps([{"name": f["name"], "title": f["title"], "notes": f["notes"]} for f in fixtures], indent=1) + "\n")
print(len(fixtures), "fixtures:", ", ".join(f["name"] for f in fixtures))
