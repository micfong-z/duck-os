#!/usr/bin/env python3
"""Out of Sync control server: MVP reference implementation of contract/protocol.md.

One process, state in memory. It implements layer 1 of the game in docs/PLAN.md:
wallets of fake credits, outright purchases, cooldowns and a concurrency cap.

Phones send an effect id and nothing else. Parameters and durations come from
the agent's manifest, and the agent clamps them again.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import io
import json
import math
import os
import random
import secrets
import time
from pathlib import Path
from typing import Optional

import segno
from aiohttp import WSMsgType, web

WEB = Path(os.environ.get("OOS_WEB_DIR") or Path(__file__).resolve().parent.parent / "web")
AGENT_TOKEN = os.environ.get("OOS_AGENT_TOKEN", "")
OPERATOR_TOKEN = os.environ.get("OOS_OPERATOR_TOKEN", "")
COOKIE_SECRET = (os.environ.get("OOS_COOKIE_SECRET") or secrets.token_hex(16)).encode()
PUBLIC_URL = os.environ.get("OOS_PUBLIC_URL", "").rstrip("/")

PRICES = {1: 20, 2: 40, 3: 80}
FIX_PRICE = 30
WALLET_START, WALLET_CAP, REGEN_PER_S = 50, 100, 1.0
MIN_ON_S = 3.0                 # an effect cannot be fixed before it has been visible this long
AGENT_TIMEOUT_S = 10.0
ACK_S = 3.0                    # how long a command waits for the agent's ack
ENABLE_ACK_S = 9.0             # an enable may take longer: the rm -rf pauses every troll and opens a terminal first.
                               # Under the agent's 10 s dead-man and the 12 s a phone waits for its answer
SEND_TIMEOUT_S = 5.0           # a page that cannot take one snapshot in this long is cut off (it reconnects)
MAX_SESSIONS = 600
MAX_CONCURRENT_DEFAULT = 3
# Console settings (op.config, issue #115): they last until changed, through op.reset_round and new rounds.
# unlock_after stands in for the manifest's unlock_after of 1..998 (the rm -rf has 5); 0 and 999 or more
# (OPERATOR_ONLY: phones never see it) keep their own. The ranges op.config clamps each setting to:
UNLOCK_AFTER_DEFAULT, OPERATOR_ONLY = 0, 999
SETTING_RANGES = {"unlock_after": (0, 998), "challenge_cooldown_s": (0, 300), "cooldown_scale": (0.0, 4.0),
                  "solo_rebuy_s": (0, 900)}
TEST_TTL_MS = 3_600_000        # TEMPORARY (test mode): what the server asks for; the agent caps it
NO_EXPIRY_MS = 300_000         # anything with more than this left is shown as "until stopped"

# A round: the OS turns on one more troll every ROUND_STEP_S, and trolls stay on until the
# volunteer wins a resync challenge (or the round ends, or something stops everything).
ROUND_STEP_S = 30
ROUND_TTL_MS = 600_000         # what the server asks for during a round; the agent caps it at 10 min
ROUND_MAX_CONCURRENT = 8
# The escalation, mildest first. Effects not listed (new ones) join after these, in random order.
BASE_TROLLS = ("window.drift", "input.key_lag", "input.backspace_betrayal", "input.stale_click",
               "display.cursor_lag", "app.stutter", "input.layout_drift", "input.mouse_lag",
               "input.drunk_cursor", "input.key_shift", "display.cursor_mirror", "input.mouse_mirror")
# Not background trolls, so a round never escalates to them and a penalty never draws them (the rm -rf
# is a penalty only through FAKE_RM_CHANCE): penalties, one-shots, and network.reorder, which the
# volunteer cannot see unless they happen to be online (only the operator fires it, on a cue).
# display.flip: a round or penalty would leave the whole screen upside down for the rest of the demo
# (the RESYNC card and the rm -rf included); bought from a phone it keeps its own 15 s, even in a round.
NEVER_ESCALATE = {"terminal.fake_rm", "display.freeze", "network.reorder", "display.flip"}
ROUND_TRIES = 4                # trolls a round step tries in turn when one cannot start
START_FAILED = {"plugin_error", "unknown_effect"}         # the agent could not start that effect; another may start
NOTHING_STARTS = {"busy", "held", "agent_offline", "agent_timeout", "stale_epoch"}   # no other effect would start either
FAILED_REST_S = 60             # rounds and penalties skip an effect this long after it could not start
RESYNC_REST_S = 120            # the round brings back a troll the volunteer resynced only after this (or if nothing else fits)
CHALLENGE = {"bpm": 100, "beats": 8, "tolerance_ms": 120, "need": 6}
CHALLENGE_COOLDOWN_S = 20
FAKE_RM, FAKE_RM_CHANCE = "terminal.fake_rm", 0.03
SOLO_ROUND_COOLDOWN_S = 180    # in a round, phones get the rm -rf (a solo effect) once per demo
# Ambient effects (manifest "ambient"): the OS's own, never the audience's. "round" ones come on with every
# round; a "random" one first comes on AMBIENT_FIRST_S after Start round (within a 3-minute demo), then
# AMBIENT_GAP_S after it last ended, each time for its own default duration. One that cannot come on yet
# (a challenge or a solo show is on, the room is full) tries again AMBIENT_RETRY_S later.
AMBIENT_FIRST_S, AMBIENT_GAP_S, AMBIENT_RETRY_S = (20, 50), (90, 180), 5
JOKE_DEFAULT_MS, JOKE_MAX_MS = 4000, 10_000   # how long the pages say JK WE GOT YOU (event "joke"), and the cap

ADJECTIVES = ("Wobbly Calm Laggy Sleepy Jumpy Dizzy Brave Quiet Fuzzy Rapid Mellow Sneaky "
              "Jolly Drifty Bouncy Patient Giddy Loopy Nimble Soggy").split()
ANIMALS = ("Otter Heron Badger Newt Lynx Puffin Gecko Walrus Finch Tapir Marmot Ibis "
           "Lemur Stoat Wombat Pika Dugong Quokka Raven Vole").split()


def sign(value: str) -> str:
    return value + "." + hmac.new(COOKIE_SECRET, value.encode(), hashlib.sha256).hexdigest()[:32]


def unsign(cookie: Optional[str]) -> Optional[str]:
    if not cookie or "." not in cookie:
        return None
    value = cookie.rsplit(".", 1)[0]
    return value if hmac.compare_digest(sign(value), cookie) else None


class Room:
    def __init__(self) -> None:
        self.sessions: dict = {}        # sid -> {nick, credits, at, tokens, tokens_at}
        self.sockets: dict = {}         # ws -> {role, sid}
        self.agent = None
        self.agent_seen = 0.0
        self.manifest: dict = {}        # effect id -> manifest entry
        self.active: list = []          # [{activation, effect, remaining_ms, seen}]
        self.by: dict = {}              # activation -> nickname
        self.started: dict = {}         # activation -> monotonic start
        self.cooldown: dict = {}        # effect id -> monotonic time it is available again
        self.pending: dict = {}         # command id -> future for its ack
        self.feed: list = []
        self.feed_n = 0
        self.epoch = 0
        self.paused = False
        self.held = False
        self.max_concurrent = MAX_CONCURRENT_DEFAULT
        self.unlock_after = UNLOCK_AFTER_DEFAULT        # trolls run before a locked troll reaches the phones
        self.challenge_cooldown_s = CHALLENGE_COOLDOWN_S   # F9's recharge after a passed or failed challenge
        self.cooldown_scale = 1.0                       # times each troll's own cooldown_ms after it ends
        self.solo_rebuy_s = SOLO_ROUND_COOLDOWN_S       # in a round, phones wait at least this to rebuy a solo effect
        self.test_mode = False          # TEMPORARY (test mode): free purchases
        self.agent_test_mode = False    # TEMPORARY (test mode): the agent has lifted its time limits
        self.round_on = False
        self.round_step_s = ROUND_STEP_S
        self.next_troll_at = 0.0        # monotonic
        self.challenge: Optional[dict] = None   # the current or last resync challenge
        self.challenge_ready_at = 0.0
        self.n = 0
        self.boot = secrets.token_hex(3)   # in every activation id: the agent's trolls outlive a server restart, so ids never repeat
        self.failed: dict = {}          # effect id -> monotonic time rounds and penalties may try it again
        self.resynced: dict = {}        # effect id -> monotonic time the round may bring it back after a won resync
        self.recharge_said = 0.0        # the challenge_ready_at that "Resync recharging" was said for
        self.trolls = 0                 # trolls that have run this round, from anyone (unlocks); never ambient ones
        self.always_on_due: set = set() # "round" ambient effect ids the round tick still has to turn on
        self.ambient_next: dict = {}    # "random" ambient effect id -> monotonic time the round may turn it on
        self.always_due: set = set()    # "always" ambient effect ids still to turn on, round or not
        self.joke_until = 0.0           # monotonic: every phone and the board say JK WE GOT YOU until then
        self.dirty = asyncio.Event()
        self.lock = asyncio.Lock()

    # ---- helpers -----------------------------------------------------------
    def online(self) -> bool:
        return self.agent is not None and time.monotonic() - self.agent_seen < AGENT_TIMEOUT_S

    def joke(self, event: dict) -> None:
        """The desktop shows "jk we got you" (the end of rm -rf /) for event["ms"]: the pages show it too."""
        try:
            ms = max(0, min(JOKE_MAX_MS, int(event.get("ms", JOKE_DEFAULT_MS))))
        except (TypeError, ValueError, OverflowError):         # never let a bad frame drop the agent's socket
            ms = JOKE_DEFAULT_MS
        if self.held:
            return                                            # a stop or panic already cleared the desktop
        self.joke_until = time.monotonic() + ms / 1000
        self.dirty.set()

    def clear_joke(self) -> None:
        if self.joke_until:
            self.joke_until = 0.0
            self.dirty.set()

    def say(self, text: str) -> None:
        self.feed_n += 1
        self.feed.append({"n": self.feed_n, "text": text})
        del self.feed[:-20]
        self.dirty.set()

    def credits(self, sess: dict) -> float:
        now = time.monotonic()
        sess["credits"] = min(WALLET_CAP, sess["credits"] + (now - sess["at"]) * REGEN_PER_S)
        sess["at"] = now
        return sess["credits"]

    @staticmethod
    def allow(sess: dict) -> bool:
        """Token bucket per session: 5 actions a second, burst 10."""
        now = time.monotonic()
        sess["tokens"] = min(10.0, sess.get("tokens", 10.0) + (now - sess.get("tokens_at", now)) * 5)
        sess["tokens_at"] = now
        if sess["tokens"] < 1:
            return False
        sess["tokens"] -= 1
        return True

    def name_of(self, effect_id: str) -> str:
        return self.manifest.get(effect_id, {}).get("name", effect_id)

    def ambient(self, effect_id: str) -> Optional[str]:
        """The manifest's "ambient" ("round" or "random"), or None for an ordinary troll."""
        return self.manifest.get(effect_id, {}).get("ambient") or None

    def ambient_ids(self, kind: str) -> list:
        return [e for e, m in self.manifest.items() if m.get("ambient") == kind]

    def counted(self) -> int:
        """The trolls that take a slot: every active one except the "always" ambient ones, which are the
        OS's own and invisible to the room."""
        return sum(1 for a in self.active if self.ambient(a["effect"]) != "always")

    # ---- agent link --------------------------------------------------------
    async def command(self, body: dict, timeout: float = ACK_S) -> dict:
        if not self.online():
            return {"ok": False, "code": "agent_offline"}
        self.n += 1
        cid = f"c_{self.n}_{secrets.token_hex(3)}"
        future = asyncio.get_running_loop().create_future()
        self.pending[cid] = future
        try:
            await self.agent.send_json({"v": 1, "id": cid, "ts": int(time.time() * 1000), **body})
            return await asyncio.wait_for(future, timeout)
        except (asyncio.TimeoutError, ConnectionError):
            return {"ok": False, "code": "agent_timeout"}
        finally:
            self.pending.pop(cid, None)

    def adopt(self, state: dict) -> None:
        """The agent's report of what is running always wins."""
        now = time.monotonic()
        self.active = [{**a, "seen": now} for a in state.get("active", []) if isinstance(a, dict)]
        self.epoch = max(self.epoch, int(state.get("min_epoch", 0)))
        self.agent_test_mode = bool(state.get("test_mode"))   # TEMPORARY (test mode)
        held = bool(state.get("held"))
        if held and not self.held:
            self.say("PANIC: everything stopped and held")
            self.end_challenge("cancelled")                   # the agent dropped it with no result
        if held:
            self.clear_joke()                                 # panic (or a hold) cleared the desktop's joke too
        self.held = held
        self.dirty.set()

    def ended(self, event: dict) -> None:
        effect = self.manifest.get(event.get("effect"), {})
        if effect:
            wait = effect.get("cooldown_ms", 20000) / 1000 * self.cooldown_scale
            if self.round_on and self.one_show(effect["id"]):
                wait = max(wait, self.solo_rebuy_s)           # it ends itself now, so it could come back mid-demo
            self.cooldown[effect["id"]] = time.monotonic() + wait
            # An always-on troll the agent's 10-minute cap ended mid-round comes back at the next tick, so it
            # stays on all round. Never after STOP ALL, End round, panic, the dead-man or an operator Stop.
            if effect.get("ambient") == "round" and event.get("reason") == "ttl" and self.round_on and not self.held:
                # Forget the ended activation now: the agent's next state may come after the next tick, and a
                # stale entry would make the restart look like "already_active".
                self.active = [a for a in self.active if a.get("activation") != event.get("activation")]
                self.always_on_due.add(effect["id"])
            # An "always" one is on round or not: any time limit ending it brings it back at the next tick.
            # Never after STOP ALL, panic, the dead-man or an operator Stop (they don't end with "ttl").
            if effect.get("ambient") == "always" and event.get("reason") == "ttl" and not self.held:
                self.active = [a for a in self.active if a.get("activation") != event.get("activation")]
                self.always_due.add(effect["id"])
        if event.get("effect") == FAKE_RM:
            self.clear_joke()                                 # its show is over (or it was stopped): so is the joke
        self.by.pop(event.get("activation"), None)
        self.started.pop(event.get("activation"), None)
        if event.get("reason") == "deadman":
            self.say(f"Dead-man switch ended {effect.get('name', 'an effect')}")
        self.dirty.set()

    # ---- game --------------------------------------------------------------
    # fire and fix check the caps and then wait for the agent, so they run one at a
    # time: two purchases arriving together cannot both pass the same check.
    async def fire(self, effect_id, by: str, sess: Optional[dict] = None, params=None, ttl_ms=None) -> str:
        async with self.lock:
            return await self._fire(effect_id, by, sess, params, ttl_ms)

    async def fix(self, sess: dict) -> str:
        async with self.lock:
            return await self._fix(sess)

    async def _fire(self, effect_id, by: str, sess: Optional[dict] = None, params=None, ttl_ms=None,
                    line: Optional[str] = None) -> str:
        effect = self.manifest.get(effect_id)
        now = time.monotonic()
        if effect is None:
            return "not_available"
        if sess is not None and (not self.unlocked(effect) or effect.get("ambient")):
            return "not_available"                            # phones cannot buy it (yet, or ever: ambient)
        if not self.online():
            return "agent_offline"
        if self.held:
            return "held"
        if sess is not None and self.paused:
            return "paused"
        if any(a["effect"] == effect_id for a in self.active):
            return "already_active"
        if sess is not None and self.cooldown.get(effect_id, 0) > now:
            return "cooldown"                                 # the operator may skip cooldowns
        if effect.get("ambient") != "always" and self.counted() >= self.concurrency_cap():
            return "busy"
        if not self.fits(effect_id):
            return "exclusive_conflict"
        # TEMPORARY (test mode): nothing costs credits, and effects are asked to stay on.
        price = 0 if self.test_mode else PRICES.get(effect.get("tier"), max(PRICES.values()))
        if sess is not None:
            if self.credits(sess) < price:
                return "insufficient_credits"
            sess["credits"] -= price
        if self.one_show(effect_id):
            ttl_ms = self.solo_ttl(effect, ttl_ms)
        elif self.test_mode and self.agent_test_mode:
            ttl_ms = TEST_TTL_MS
        elif self.round_on and (effect_id in NEVER_ESCALATE or effect.get("ambient") == "random"):
            ttl_ms = self.own_ttl(effect, ttl_ms)             # a one-shot (the Frozen screen), a random ambient one: its own length
        elif self.round_on:
            ttl_ms = ROUND_TTL_MS                             # stays on until resynced
        self.n += 1
        activation = f"a_{self.boot}_{self.n}"
        ack = await self.command({"t": "enable", "epoch": self.epoch, "activation": activation,
                                  "effect": effect_id, "params": params if isinstance(params, dict) else {},
                                  "ttl_ms": ttl_ms or effect.get("default_duration_ms", 15000)}, ENABLE_ACK_S)
        if not ack.get("ok"):
            code = str(ack.get("code", "agent_error"))
            if code in START_FAILED:
                self.failed[effect_id] = time.monotonic() + FAILED_REST_S
            elif code == "agent_timeout":
                # It may still start after all. Whoever asked is told it failed (and refunded), so take it
                # straight back off: the agent handles commands in order, so this lands after the enable.
                asyncio.create_task(self.command({"t": "disable", "epoch": self.epoch, "activation": activation}))
            if sess is not None:
                sess["credits"] += price                      # never charge for something that did not happen
            return code
        self.by[activation] = by
        self.started[activation] = now
        if not effect.get("ambient"):
            self.trolls += 1                                  # the OS's ambient ones unlock nothing
        if not any(a["activation"] == activation for a in self.active):
            self.active.append({"activation": activation, "effect": effect_id,
                                "remaining_ms": ack.get("remaining_ms", 0), "seen": time.monotonic()})
        remaining = ack.get("remaining_ms", 0)
        how_long = "until stopped" if remaining > NO_EXPIRY_MS else f"{remaining // 1000} s"
        if effect.get("ambient") != "always":                 # the room never hears of the OS's always-on ones
            self.say(line or f"{by} unleashed {effect['name'].upper()} ({how_long})")
        return "ok"

    async def _fix(self, sess: dict) -> str:
        if self.solo_playing():
            return "busy"                                     # the rm -rf has the screen: nothing ends, nothing is charged
        now = time.monotonic()
        screen = self.on_screen()
        screen = [a for a in screen if not self.ambient(a["effect"])] or screen   # an ambient one only if nothing else is on
        ready = [a for a in screen if now - self.started.get(a["activation"], 0) >= MIN_ON_S]
        if not ready:
            return "nothing_to_fix"
        price = 0 if self.test_mode else FIX_PRICE            # TEMPORARY (test mode)
        if self.credits(sess) < price:
            return "insufficient_credits"
        target = min(ready, key=lambda a: self.started.get(a["activation"], 0))
        sess["credits"] -= price
        ack = await self.command({"t": "disable", "epoch": self.epoch, "activation": target["activation"]})
        if not ack.get("ok"):
            sess["credits"] += price
            return str(ack.get("code", "agent_error"))
        self.say(f"{sess['nick']} re-synced {self.name_of(target['effect'])}")
        return "ok"

    async def set_test_mode(self, on: bool) -> str:
        """TEMPORARY (test mode): free purchases, and effects that stay on until stopped.
        The agent decides whether time limits may be lifted (OOS_ALLOW_TEST_MODE=1)."""
        self.test_mode = on
        ack = await self.command({"t": "test_mode", "on": on})
        self.agent_test_mode = bool(on and ack.get("ok"))
        if on and not ack.get("ok"):
            self.say("TEST MODE on: everything is free. Time limits stay: the agent did not allow lifting them")
            return str(ack.get("code", "agent_error"))
        self.say("TEST MODE on: everything is free and effects stay on until stopped" if on
                 else "Test mode off: prices and time limits are back")
        return "ok"

    async def stop_all(self, who: str) -> None:
        """The emergency stop. It ends the round too, so Resume does not bring the attack straight back:
        the operator starts a new round deliberately."""
        self.epoch += 1
        self.held = True
        self.end_challenge("cancelled")
        self.clear_joke()
        was_round, self.round_on = self.round_on, False
        self.say(f"{who}: STOP ALL" + (". The round is over" if was_round else ""))
        await self.command({"t": "stop_all", "epoch": self.epoch, "hold": True})
        if was_round:   # the agent's normal time limits again, after the stop; never delays STOP ALL's answer
            asyncio.create_task(self.command({"t": "round", "on": False}))

    # ---- rounds ------------------------------------------------------------
    def concurrency_cap(self) -> int:
        return max(self.max_concurrent, ROUND_MAX_CONCURRENT) if self.round_on else self.max_concurrent

    def fits(self, effect_id: str) -> bool:
        """Not running, and nothing from its exclusive group is running."""
        effect = self.manifest.get(effect_id)
        if effect is None or any(a["effect"] == effect_id for a in self.active):
            return False
        group = effect.get("exclusive_group")
        return not any(self.manifest.get(a["effect"], {}).get("exclusive_group") == group for a in self.active)

    def is_solo(self, effect_id: str) -> bool:
        """A solo effect (the fake rm -rf) has the screen to itself while it plays: the agent pauses
        every other troll, refuses anything new, and ends the solo effect once its show is over.
        Only the manifest's flag counts: an older agent without it may keep the rm -rf on after its
        show, and Re-sync and F9 must never wait on that."""
        return bool(self.manifest.get(effect_id, {}).get("solo"))

    def one_show(self, effect_id: str) -> bool:
        """An effect that plays one show and is over: a solo effect, or an older agent's rm -rf (no solo
        flag). It is never asked to stay on, and in a round phones get it once. Only is_solo() makes
        Re-sync and F9 wait, since an older agent's rm -rf may sit idle after its show."""
        return self.is_solo(effect_id) or effect_id == FAKE_RM

    def solo_playing(self) -> bool:
        """The agent pauses the other trolls exactly while a solo show plays, so a paused troll counts
        too: an agent that was not updated (no solo flag) is still seen playing, and nobody's Re-sync
        cuts its show."""
        return any(self.is_solo(a["effect"]) or a.get("paused") for a in self.active)

    @staticmethod
    def own_ttl(effect: dict, asked) -> int:
        """A one-shot that rounds never escalate (NEVER_ESCALATE: the Frozen screen) keeps its own length when it
        starts during a round: what was asked or its default, never more than its own max_duration_ms. The round's
        10 min would leave a still picture on the projector for the rest of the demo."""
        default = int(effect.get("default_duration_ms") or 15000)
        cap = int(effect.get("max_duration_ms") or default)
        try:
            return max(1000, min(int(asked), cap))
        except (TypeError, ValueError):
            return min(default, cap)

    @staticmethod
    def solo_ttl(effect: dict, asked) -> int:
        """A solo effect ends itself once its show is over, so it is never asked to stay on: at most its
        own max_duration_ms (55 s for the rm -rf), even in a round or test mode. That limit is only the
        backstop if its show never ends, since Re-sync and F9 wait while it is on."""
        cap = int(effect.get("max_duration_ms") or effect.get("default_duration_ms") or 15000)
        try:
            return max(1000, min(int(asked), cap))
        except (TypeError, ValueError):
            return cap

    def older_agent(self) -> bool:
        """An agent from before issue #70 sends no solo flag: Re-sync, F9 and the rm -rf then behave
        as before, so the operator must hear about it (vm/agent updates the stage VM)."""
        return bool(self.manifest) and not all("solo" in e for e in self.manifest.values())

    def on_screen(self) -> list:
        """The trolls the volunteer can see: not paused for the rm -rf, and not the rm -rf itself.
        Re-sync and the resync challenge only ever pick one of these."""
        return [a for a in self.active if not a.get("paused") and not self.is_solo(a["effect"])]

    def troll_order(self) -> list:
        """The trolls the round may turn on next, best first: the escalation order (BASE_TROLLS, then the rest
        shuffled), only those that fit. One that could not start a moment ago is left out (FAILED_REST_S). One
        still cooling down, or that the volunteer just resynced, goes to the back: a won resync is not undone at
        the next step, yet the round never stalls when nothing else fits."""
        now = time.monotonic()
        listed = [e for e in BASE_TROLLS if e in self.manifest and not self.ambient(e)]
        rest = [e for e in self.manifest if e not in BASE_TROLLS and e not in NEVER_ESCALATE and not self.ambient(e)]
        random.shuffle(rest)
        fitting = [e for e in listed + rest if self.fits(e) and self.failed.get(e, 0) <= now]
        return sorted(fitting, key=lambda e: self.cooldown.get(e, 0) > now or self.resynced.get(e, 0) > now)

    def next_troll(self) -> Optional[str]:
        return next(iter(self.troll_order()), None)

    async def set_round(self, on: bool) -> str:
        ack = await self.command({"t": "round", "on": on})
        if not ack.get("ok"):
            return str(ack.get("code", "agent_error"))
        was_on, self.round_on = self.round_on, on
        if on:
            self.next_troll_at = time.monotonic() + self.round_step_s
            self.challenge, self.challenge_ready_at = None, 0.0
            self.failed.clear()
            self.resynced.clear()
            self.always_on_due = set(self.ambient_ids("round"))   # the round tick turns on the "round" ambient ones
            self.ambient_next = {e: time.monotonic() + random.uniform(*AMBIENT_FIRST_S) for e in self.ambient_ids("random")}
            self.clear_joke()
            self.say(f"ROUND STARTED: a new troll every {self.round_step_s} s. Press F9 to fight back")
        else:
            self.end_challenge("cancelled")
            async with self.lock:                             # no escalation can land in between
                for a in list(self.active):
                    ack = await self.command({"t": "disable", "epoch": self.epoch, "activation": a["activation"]})
                    if ack.get("ok"):                         # gone now, not at the agent's next state: the
                        self.active = [b for b in self.active if b is not a]   # always-on ones come straight back
            if was_on:                                        # STOP ALL may have ended it already
                self.say("Round over: everything is back in sync")
            self.always_due = set(self.ambient_ids("always"))  # the OS's own come back on by themselves
        return "ok"

    def set_round_step(self, step_s: int) -> None:
        """A new interval applies from now, not after the troll already scheduled."""
        if step_s != self.round_step_s:
            self.round_step_s = step_s
            if self.round_on:
                self.next_troll_at = time.monotonic() + step_s

    async def round_loop(self) -> None:
        while True:
            await asyncio.sleep(0.5)
            try:
                await self._round_tick()
            except Exception as exc:                          # the round must never take the server down
                print("round tick failed:", exc, flush=True)

    async def _round_tick(self) -> None:
        now = time.monotonic()
        ch = self.challenge
        if ch and ch["state"] == "running" and now > ch["deadline"]:
            self.end_challenge("lost")
            self.say("The resync challenge got lost. Press F9 to try again")
        try:
            await self._always_tick()
        except Exception as exc:                              # never stops the round
            print("always-on tick failed:", exc, flush=True)
        if not self.round_on or self.held or not self.online():
            return
        try:
            await self._ambient_tick()
        except Exception as exc:                              # never stops the round's escalation
            print("ambient tick failed:", exc, flush=True)
        if ch and ch["state"] == "running":
            return                                            # no new troll mid-challenge (its start moved the countdown back)
        if now < self.next_troll_at:
            return
        self.next_troll_at = now + self.round_step_s
        if self.counted() >= self.concurrency_cap():
            return
        async with self.lock:
            # A troll can fail to start (window.drift with no window open): try the next one, never stall.
            for effect in self.troll_order()[:ROUND_TRIES]:
                if not self.round_on:                         # the round may have ended while we waited
                    return
                code = await self._fire(effect, "The OS")
                if code == "ok" or code not in START_FAILED:
                    return
                print(f"round: {effect} could not start ({code}); trying the next troll", flush=True)

    def ambient_blocked(self) -> bool:
        """A "random" ambient effect waits while held, out of a round, mid-challenge or while a solo show plays."""
        ch = self.challenge
        return (not self.round_on or self.held or bool(ch and ch["state"] == "running")
                or self.solo_playing())

    async def _always_tick(self) -> None:
        """The OS's "always" ambient effects, round or not: on whenever the agent is online, the game isn't
        held and no solo show plays. Due at agent connect, after Resume and End round, and when a time limit
        ends one; STOP ALL, panic and the dead-man (held) keep them off until Resume, and an operator Stop
        keeps one off until the next of those."""
        if not self.always_due or self.held or not self.online() or self.solo_playing():
            return
        async with self.lock:
            for e in sorted(self.always_due):
                if self.held or self.solo_playing():
                    return
                if e not in self.manifest or self.ambient(e) != "always":
                    self.always_due.discard(e)
                    continue
                code = await self._fire(e, "The OS", ttl_ms=ROUND_TTL_MS)   # the agent caps it; ttl brings it back
                if code in ("ok", "already_active"):
                    self.always_due.discard(e)
                elif code in START_FAILED:
                    self.always_due.discard(e)
                    print(f"always-on {e} could not start ({code})", flush=True)
                # busy (the rm -rf), held, no answer: quietly again at the next tick

    async def _ambient_tick(self) -> None:
        """The OS's ambient effects, during a round: the "round" ones at its start (and again after Resume or an
        agent reconnect; one held back by the rm -rf or a full room comes on once it can), the "random" ones
        now and then. They count towards the round's cap like any troll; STOP ALL and End round clear them."""
        if self.always_on_due and not self.solo_playing():   # the rm -rf has the screen: the next tick tries
            async with self.lock:
                for e in sorted(self.always_on_due):
                    if not self.round_on or self.held or self.solo_playing():
                        return
                    if e not in self.manifest:
                        self.always_on_due.discard(e)
                        continue
                    code = await self._fire(e, "The OS", line=f"Always on: {self.name_of(e)}")
                    if code in ("ok", "already_active"):
                        self.always_on_due.discard(e)
                    elif code in START_FAILED:                # never stalls the round: say so once and carry on
                        self.always_on_due.discard(e)
                        print(f"round: always-on {e} could not start ({code})", flush=True)
                        self.say(f"Always on: {self.name_of(e)} could not start")
                    # busy, held, stale_epoch, no answer, a full room: quietly again at the next tick
        now = time.monotonic()
        for e in self.ambient_ids("random"):
            if any(a["effect"] == e for a in self.active):   # on: the next time counts from when it ends
                self.ambient_next[e] = now + random.uniform(*AMBIENT_GAP_S)
                continue
            if self.ambient_next.setdefault(e, now + random.uniform(*AMBIENT_FIRST_S)) > now:
                continue
            async with self.lock:
                code = "blocked" if self.ambient_blocked() else await self._fire(e, "The OS")
            if code in START_FAILED:
                print(f"round: ambient {e} could not start ({code})", flush=True)
                self.ambient_next[e] = time.monotonic() + random.uniform(*AMBIENT_GAP_S)
            elif code != "ok":                                # a challenge, a solo show, a full room: soon again
                self.ambient_next[e] = time.monotonic() + AMBIENT_RETRY_S

    # ---- resync challenge --------------------------------------------------
    async def request_challenge(self, by: str) -> str:
        async with self.lock:
            now = time.monotonic()
            if self.held:
                return "held"
            if self.challenge and self.challenge["state"] == "running":
                return "challenge_running"
            if self.solo_playing():                           # the rm -rf has the screen; F9 again once it is over
                solo = next((a["effect"] for a in self.active if self.is_solo(a["effect"])), FAKE_RM)
                text = f"{self.name_of(solo)} has the screen: press F9 again once it is over"
                if not self.feed or self.feed[-1]["text"] != text:   # once, however often F9 is pressed
                    self.say(text)
                return "busy"
            if now < self.challenge_ready_at:
                if self.recharge_said != self.challenge_ready_at:     # once per recharge, however often F9 is pressed
                    self.recharge_said = self.challenge_ready_at
                    self.say(f"Resync recharging: {int(self.challenge_ready_at - now) + 1} s")
                return "cooldown"
            targets = self.on_screen()
            if not targets:
                return "nothing_to_fix"
            # A one-shot (the Frozen screen, 8 s) is over before a challenge on it could end, so a pass would
            # remove nothing: target a troll that stays on, and the one-shot only if nothing else is on.
            targets = [a for a in targets if not self.ambient(a["effect"])] or targets   # the OS's ambient ones last
            targets = [a for a in targets if a["effect"] not in NEVER_ESCALATE] or targets
            target = max(targets, key=lambda a: self.started.get(a["activation"], 0))
            name = self.name_of(target["effect"])
            cid = f"ch_{self.n}_{secrets.token_hex(2)}"
            self.n += 1
            ack = await self.command({"t": "challenge", "challenge": cid, "target": name, **CHALLENGE})
            if not ack.get("ok"):
                return str(ack.get("code", "agent_error"))
            acked = time.monotonic()
            lasts = ack.get("lasts_ms", 10_000) / 1000            # from now to its end, lead-in included
            self.challenge = {"id": cid, "state": "running", "by": by, "activation": target["activation"],
                              "effect": target["effect"], "target": name, **CHALLENGE,
                              # the agent's beat 0, to within the ack's one-way latency
                              "first_beat_at": acked + ack.get("starts_in_ms", 2000) / 1000,
                              "deadline": acked + lasts + 5}
            if self.round_on:   # no troll escalates while it runs: the countdown moves back by its length, once
                self.next_troll_at = max(self.next_troll_at, acked) + lasts + 1
            self.say(f"RESYNC ATTEMPT on {name.upper()}: tap Space on the beat!")
            self.dirty.set()
            return "ok"

    def end_challenge(self, state: str) -> None:
        if self.challenge and self.challenge["state"] == "running":
            self.challenge["state"] = state
            self.challenge["ended"] = time.monotonic()
            if state in ("passed", "failed"):                 # cancelled or lost was nobody's fault: F9 is ready at once
                self.challenge_ready_at = time.monotonic() + self.challenge_cooldown_s
            self.next_troll_at = max(self.next_troll_at, time.monotonic() + 3)   # never a troll the instant it ends
            self.dirty.set()

    async def challenge_result(self, res: dict) -> None:
        ch = self.challenge
        if not ch or ch["state"] != "running" or res.get("challenge") != ch["id"]:
            return
        ch.update({k: res.get(k) for k in ("score", "hits", "misses", "mean_abs_ms")})
        score = f"{res.get('score', 0)}/{ch['beats']}"
        if res.get("passed"):
            self.end_challenge("passed")
            # A won resync sticks: the round waits a full step, and then brings on a different troll.
            self.resynced[ch["effect"]] = time.monotonic() + RESYNC_REST_S
            self.next_troll_at = time.monotonic() + self.round_step_s
            await self.command({"t": "disable", "epoch": self.epoch, "activation": ch["activation"]})
            self.say(f"RESYNCED {ch['target'].upper()} ({score}, off by {res.get('mean_abs_ms')} ms on average)")
            return
        self.end_challenge("failed")
        off = res.get("mean_abs_ms")
        head = f"OUT OF SYNC ({score}{f', off by {off} ms' if off is not None else ''})"
        # The fake rm -rf sometimes, otherwise a random troll that fits. An effect can refuse to start
        # (the fake rm -rf needs a terminal at a prompt), so try the next one until something lands.
        now = time.monotonic()
        can = lambda e: self.fits(e) and self.failed.get(e, 0) <= now   # noqa: E731
        options = [e for e in self.manifest if e not in NEVER_ESCALATE and not self.ambient(e) and can(e)]
        random.shuffle(options)
        if FAKE_RM in self.manifest and random.random() < FAKE_RM_CHANCE and can(FAKE_RM):
            options.insert(0, FAKE_RM)
        ch["penalty"] = None
        if not options or self.counted() >= self.concurrency_cap() or self.solo_playing():
            self.say(f"{head}: no room for a penalty")        # only announce a penalty that can start
            return
        self.say(f"{head}: PENALTY!")
        for effect in options[:6]:
            code = await self.fire(effect, "Penalty")
            if code == "ok":
                ch["penalty"] = self.name_of(effect)
                return
            if code in NOTHING_STARTS:
                break                                         # full, held or no answer: another would fare no better
            # Otherwise only this one is out: it could not start, or a buy that held the lock turned it (or
            # something in its exclusive group) on after the options were drawn. Try the next.
        self.say("No penalty could start this time")

    def unlocked(self, effect: dict) -> bool:
        """Some trolls only reach the phones once enough trolls have run (manifest unlock_after). The room's
        unlock_after (op.config) stands in for any value from 1 to 998; 999 or more stays operator-only."""
        try:
            need = int(effect.get("unlock_after") or 0)
        except (TypeError, ValueError, OverflowError):
            return True
        if 0 < need < OPERATOR_ONLY:
            need = self.unlock_after
        return self.trolls >= need

    # ---- views -------------------------------------------------------------
    def snapshot(self, role: str, sid: Optional[str]) -> dict:
        now = time.monotonic()
        active_ids = {a["effect"] for a in self.active}
        # Phones and the board never get an ambient effect (the OS's own); the operator sees and can fire it.
        shown = [e for e in self.manifest.values() if role == "operator" or (self.unlocked(e) and not e.get("ambient"))]
        menu = [{
            "effect": e["id"], "name": e["name"], "description": e.get("description", ""),
            "category": e.get("category", ""), "tier": e.get("tier", 1),
            "price": PRICES.get(e.get("tier"), max(PRICES.values())),
            "duration_ms": e.get("default_duration_ms", 0),
            "cooldown_ms": max(0, int((self.cooldown.get(e["id"], 0) - now) * 1000)),
            "active": e["id"] in active_ids,
            "unlock_after": int(e.get("unlock_after") or 0),
            "ambient": e.get("ambient") or None,
        } for e in shown]
        active = [{
            "activation": a["activation"], "effect": a["effect"], "name": self.name_of(a["effect"]),
            "by": self.by.get(a["activation"], "Operator"),
            "remaining_ms": max(0, int(a.get("remaining_ms", 0) - (now - a["seen"]) * 1000)),
            "paused": bool(a.get("paused")),            # stopped while the rm -rf has the screen
        } for a in self.active if role == "operator" or self.ambient(a["effect"]) != "always"]
        snap = {"v": 1, "t": "snapshot",
                "room": {"agent_online": self.online(), "paused": self.paused, "held": self.held,
                         "max_concurrent": self.max_concurrent, "cap": self.concurrency_cap(), "fix_price": FIX_PRICE,
                         "test_mode": self.test_mode, "trolls": self.trolls, "no_expiry": self.test_mode and self.agent_test_mode,
                         "unlock_after": self.unlock_after, "challenge_cooldown_s": self.challenge_cooldown_s,
                         "cooldown_scale": self.cooldown_scale, "solo_rebuy_s": self.solo_rebuy_s,
                         "players": sum(1 for s in self.sockets.values() if s["role"] == "player"),
                         "round": {"on": self.round_on, "step_s": self.round_step_s,
                                   "next_troll_ms": max(0, int((self.next_troll_at - now) * 1000)) if self.round_on else None,
                                   # At the cap, a due step adds nothing: pages say "waiting for a free slot".
                                   "full": self.round_on and self.counted() >= self.concurrency_cap()},
                         "challenge": self.challenge_view(now),
                         "joke_ms": max(0, int((self.joke_until - now) * 1000))},
                "menu": menu, "active": active, "feed": self.feed[-8:]}
        sess = self.sessions.get(sid) if sid else None
        if sess:
            snap["you"] = {"nick": sess["nick"], "credits": int(self.credits(sess))}
        return snap

    def challenge_view(self, now: float) -> Optional[dict]:
        """The running challenge, or the last result for 6 s after it ended."""
        ch = self.challenge
        if not ch or (ch["state"] != "running" and now - ch.get("ended", now) > 6):
            return None
        keys = ("id", "state", "by", "target", "bpm", "beats", "need", "score", "hits", "misses",
                "mean_abs_ms", "penalty")
        return {**{k: ch.get(k) for k in keys},
                "first_beat_in_ms": int((ch["first_beat_at"] - now) * 1000) if "first_beat_at" in ch else None,
                "interval_ms": round(60_000 / ch["bpm"]),
                "ready_in_ms": max(0, int((self.challenge_ready_at - now) * 1000))}

    def add_page(self, ws, role: str, sid: Optional[str], transport) -> asyncio.Task:
        """A page's socket joins: it gets its own sender task, and its first snapshot goes out at once."""
        meta = {"role": role, "sid": sid, "transport": transport, "wake": asyncio.Event()}
        meta["wake"].set()
        self.sockets[ws] = meta
        return asyncio.create_task(self._pump(ws, meta))

    async def _pump(self, ws, meta: dict) -> None:
        """Sends one page the latest snapshot each time the broadcaster wakes it. Only this task ever waits on
        that page's socket, so a phone that stops reading (out of the hotspot's range, no FIN) cannot hold up
        the board, the operator or the other phones. A page that cannot take one snapshot within SEND_TIMEOUT_S
        is cut off with abort(): close() would wait on its full buffer for minutes. Pages reconnect by themselves."""
        try:
            while True:
                await meta["wake"].wait()
                meta["wake"].clear()
                await asyncio.wait_for(ws.send_json(self.snapshot(meta["role"], meta["sid"])), SEND_TIMEOUT_S)
        except Exception as exc:                              # it stopped reading, or it is gone
            if isinstance(exc, asyncio.TimeoutError):
                print(f"a {meta['role']} page took no snapshot for {SEND_TIMEOUT_S:g} s: cutting it off", flush=True)
            elif not isinstance(exc, (ConnectionError, RuntimeError)):
                print(f"snapshot to a {meta['role']} page failed: {exc!r}", flush=True)
            self.sockets.pop(ws, None)
            self.dirty.set()
            if meta.get("transport") is not None:
                meta["transport"].abort()                     # a dead page's handler ends too

    async def broadcaster(self) -> None:
        """Wakes every page's sender, at most 4 times a second. It never waits on a socket itself."""
        while True:
            try:
                await asyncio.wait_for(self.dirty.wait(), 0.5 if self.active else 2.0)
            except asyncio.TimeoutError:
                pass
            self.dirty.clear()
            for meta in list(self.sockets.values()):
                meta["wake"].set()
            await asyncio.sleep(0.25)                          # at most 4 snapshots a second


room: Room


def is_operator(request: web.Request) -> bool:
    if not OPERATOR_TOKEN:
        return False
    bearer = request.headers.get("Authorization", "")
    if hmac.compare_digest(bearer, f"Bearer {OPERATOR_TOKEN}"):
        return True
    return unsign(request.cookies.get("oos_op")) == "operator"


OP_COOKIE_MAX_AGE = 86_400     # a day; renewed on every operator socket handshake, so an open panel never ages out


def set_operator_cookie(response: web.StreamResponse) -> None:
    response.set_cookie("oos_op", sign("operator"), httponly=True, samesite="Strict", max_age=OP_COOKIE_MAX_AGE)


def join_url(request: web.Request) -> str:
    return PUBLIC_URL or f"{request.scheme}://{request.host}"


# ---- HTTP ------------------------------------------------------------------

def page(name: str):
    async def handler(_request: web.Request) -> web.StreamResponse:
        return web.FileResponse(WEB / name, headers={"Cache-Control": "no-store"})
    return handler


async def api_join(request: web.Request) -> web.Response:
    sid = unsign(request.cookies.get("oos_sid"))
    if sid not in room.sessions:
        if len(room.sessions) >= MAX_SESSIONS:
            return web.json_response({"error": "room_full"}, status=429)
        sid = secrets.token_urlsafe(12)
        now = time.monotonic()
        room.sessions[sid] = {"nick": f"{random.choice(ADJECTIVES)} {random.choice(ANIMALS)}",
                              "credits": float(WALLET_START), "at": now}
    sess = room.sessions[sid]
    response = web.json_response({"you": {"nick": sess["nick"], "credits": int(room.credits(sess))}})
    # No Secure flag: the MVP is served over plain http on localhost or the LAN.
    response.set_cookie("oos_sid", sign(sid), httponly=True, samesite="Strict", max_age=14400)
    return response


async def api_info(request: web.Request) -> web.Response:
    return web.json_response({"join_url": join_url(request)})


async def qr_svg(request: web.Request) -> web.Response:
    buffer = io.BytesIO()
    segno.make(join_url(request), error="m").save(buffer, kind="svg", scale=10, border=4, dark="#111", light="#fff")
    return web.Response(body=buffer.getvalue(), content_type="image/svg+xml",
                        headers={"Cache-Control": "no-store"})


async def api_op_login(request: web.Request) -> web.Response:
    try:
        token = str((await request.json()).get("token", ""))
    except ValueError:
        token = ""
    if not OPERATOR_TOKEN or not hmac.compare_digest(token, OPERATOR_TOKEN):
        await asyncio.sleep(0.5)
        return web.json_response({"ok": False}, status=401)
    response = web.json_response({"ok": True})
    set_operator_cookie(response)
    return response


async def api_op_stop_all(request: web.Request) -> web.Response:
    """Plain HTTP stop, so it works from curl or a phone shortcut when sockets are flaky."""
    if not is_operator(request):
        return web.json_response({"ok": False}, status=401)
    await room.stop_all("Operator")
    return web.json_response({"ok": True, "epoch": room.epoch})


# ---- WebSockets ------------------------------------------------------------

async def ws_client(request: web.Request) -> web.StreamResponse:
    origin = request.headers.get("Origin")
    if origin and origin.split("://", 1)[-1] != request.host:
        return web.Response(status=403, text="cross-origin socket refused")
    role = request.query.get("role", "player")
    sid = None
    if role == "operator":
        if not is_operator(request):
            return web.Response(status=401)
    elif role == "player":
        sid = unsign(request.cookies.get("oos_sid"))
        if sid not in room.sessions:
            return web.Response(status=401, text="join first")
    elif role != "board":
        return web.Response(status=400)
    ws = web.WebSocketResponse(heartbeat=20, max_msg_size=4096)
    if role == "operator" and request.cookies.get("oos_op"):
        set_operator_cookie(ws)            # renew the login while the panel is open (STOP ALL over HTTP needs it)
    await ws.prepare(request)
    pump = room.add_page(ws, role, sid, request.transport)
    room.dirty.set()
    try:
        async for frame in ws:
            if frame.type != WSMsgType.TEXT or role == "board":
                continue
            try:
                msg = json.loads(frame.data)
            except ValueError:
                continue
            if not isinstance(msg, dict):
                continue
            code = await (handle_operator(msg) if role == "operator" else handle_player(msg, room.sessions[sid]))
            await ws.send_json({"v": 1, "t": "result", "cid": msg.get("cid"), "ok": code == "ok", "code": code})
            room.dirty.set()
    finally:
        pump.cancel()
        room.sockets.pop(ws, None)
        room.dirty.set()
    return ws


async def handle_player(msg: dict, sess: dict) -> str:
    if not room.allow(sess):
        return "rate_limited"
    if msg.get("t") == "buy":
        return await room.fire(msg.get("effect"), sess["nick"], sess=sess)
    if msg.get("t") == "fix":
        return await room.fix(sess)
    return "unknown_type"


async def handle_operator(msg: dict) -> str:
    t = msg.get("t")
    if t == "op.stop_all":
        await room.stop_all("Operator")
    elif t == "op.resume":
        if room.round_on:          # still on after the panic chord: a full step first, not what ran out while held.
            room.next_troll_at = time.monotonic() + room.round_step_s   # Before held goes: the round loop may tick
            room.ambient_next = {e: max(at, room.next_troll_at) for e, at in room.ambient_next.items()}
            room.always_on_due = set(room.ambient_ids("round"))       # the panic chord stopped them: back on
        room.always_due = set(room.ambient_ids("always"))             # STOP ALL or panic stopped them: back on
        room.held = False                                               # while the resume below waits for its ack
        await room.command({"t": "resume", "epoch": room.epoch})
        room.say("Operator: resumed")
    elif t == "op.pause":
        room.paused = bool(msg.get("on"))
        room.say("Operator: audience paused" if room.paused else "Operator: audience open")
    elif t == "op.fire":
        return await room.fire(msg.get("effect"), "Operator", params=msg.get("params"), ttl_ms=msg.get("ttl_ms"))
    elif t == "op.disable":
        ack = await room.command({"t": "disable", "epoch": room.epoch, "activation": msg.get("activation")})
        return "ok" if ack.get("ok") else str(ack.get("code"))
    elif t == "op.test_mode":                                  # TEMPORARY (test mode)
        return await room.set_test_mode(bool(msg.get("on")))
    elif t == "op.round":
        return await room.set_round(bool(msg.get("on")))
    elif t == "op.challenge":                                  # the same as the volunteer pressing F9
        return await room.request_challenge("Operator")
    elif t == "op.reset_round":
        room.cooldown.clear()
        room.failed.clear()
        room.resynced.clear()
        room.challenge_ready_at = 0.0
        room.trolls = 0                                       # locked trolls lock again
        room.clear_joke()
        now = time.monotonic()
        for sess in room.sessions.values():
            sess["credits"], sess["at"] = float(WALLET_START), now
        room.feed.clear()                                     # the next audience starts on a clean feed
        room.say("Operator: new round, wallets and cooldowns reset")
    elif t == "op.config":
        try:                                                  # every field first, so a bad one changes nothing
            max_concurrent = max(1, min(5, int(msg.get("max_concurrent", room.max_concurrent))))
            step_s = max(5, min(120, int(msg.get("round_step_s", room.round_step_s))))
            settings = {}
            for key, (lo, hi) in SETTING_RANGES.items():
                value = msg.get(key, getattr(room, key))
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                    return "bad_params"                       # a number only: never true, "5", NaN or Infinity
                settings[key] = max(lo, min(hi, type(lo)(value)))
        except (TypeError, ValueError, OverflowError):        # JSON Infinity makes int() overflow
            return "bad_params"
        room.max_concurrent = max_concurrent
        room.set_round_step(step_s)
        for key, value in settings.items():
            setattr(room, key, value)
    else:
        return "unknown_type"
    return "ok"


async def ws_agent(request: web.Request) -> web.StreamResponse:
    if not AGENT_TOKEN or not hmac.compare_digest(request.headers.get("Authorization", ""), f"Bearer {AGENT_TOKEN}"):
        return web.Response(status=401)
    if room.online():
        return web.Response(status=409, text="an agent is already connected")
    ws = web.WebSocketResponse(heartbeat=None, max_msg_size=65536)
    await ws.prepare(request)
    room.agent, room.agent_seen = ws, time.monotonic()
    try:
        async for frame in ws:
            if frame.type != WSMsgType.TEXT:
                continue
            room.agent_seen = time.monotonic()
            try:
                msg = json.loads(frame.data)
            except ValueError:
                continue
            t = msg.get("t")
            if t == "hello":
                effects = msg.get("manifest", {}).get("effects", [])
                room.manifest = {e["id"]: e for e in effects if isinstance(e, dict) and "id" in e}
                room.epoch = max(room.epoch, int(msg.get("min_epoch", 0)))
                state = msg.get("state", {})
                was_held = room.held
                if state.get("held") and not was_held:
                    room.held = True                           # held from before this server started: not a panic
                room.adopt(state)
                await ws.send_json({"v": 1, "t": "welcome", "epoch": room.epoch,
                                    "heartbeat_ms": 3000, "deadman_ms": int(AGENT_TIMEOUT_S * 1000)})
                if was_held and not room.held:                 # a stop outlives an agent restart
                    room.held = True
                    await ws.send_json({"v": 1, "t": "stop_all", "id": f"c_hold_{room.epoch}",
                                        "epoch": room.epoch, "hold": True})
                if room.test_mode:                             # TEMPORARY (test mode): survives an agent restart
                    await ws.send_json({"v": 1, "t": "test_mode", "id": f"c_test_{room.epoch}_{secrets.token_hex(2)}", "on": True})
                room.always_due = set(room.ambient_ids("always"))   # on from the start; the tick waits while held
                if room.round_on:                              # a restarted agent lost its always-on ones
                    room.always_on_due = set(room.ambient_ids("round"))
                if room.round_on or state.get("round"):        # so does a round, and an agent still in one hears it is over
                    await ws.send_json({"v": 1, "t": "round", "id": f"c_round_{room.epoch}_{secrets.token_hex(2)}",
                                        "on": room.round_on})
                room.end_challenge("lost")
                room.clear_joke()
                room.say(f"Agent connected with {len(room.manifest)} effects")
                if room.older_agent():
                    print("the agent is older than this server (no solo flag): run vm/agent", flush=True)
                    room.say("The desktop agent is out of date: run vm/agent to update it")
            elif t == "state":
                room.adopt(msg)
                await ws.send_json({"v": 1, "t": "pong", "re": msg.get("id")})
            elif t == "ack":
                future = room.pending.get(msg.get("re"))
                if future and not future.done():
                    future.set_result(msg)
            elif t == "event" and msg.get("kind") == "ended":
                room.ended(msg)
            elif t == "event" and msg.get("kind") == "resync_request":
                asyncio.create_task(room.request_challenge("The volunteer"))
            elif t == "event" and msg.get("kind") == "joke":
                room.joke(msg)
            elif t == "event" and msg.get("kind") == "challenge_result":
                asyncio.create_task(room.challenge_result(msg))
    finally:
        if room.agent is ws:
            room.agent = None
            room.active = []
            room.clear_joke()
            room.say("Agent disconnected")
    return ws


async def on_startup(app: web.Application) -> None:
    global room
    room = Room()
    app["broadcaster"] = asyncio.create_task(room.broadcaster())
    app["round_loop"] = asyncio.create_task(room.round_loop())


def make_app() -> web.Application:
    app = web.Application()
    app.on_startup.append(on_startup)
    app.add_routes([
        web.get("/", page("index.html")), web.get("/board", page("board.html")),
        web.get("/operator", page("operator.html")),
        web.post("/api/join", api_join), web.get("/api/info", api_info), web.get("/qr.svg", qr_svg),
        web.post("/api/op/login", api_op_login), web.post("/api/op/stop_all", api_op_stop_all),
        web.get("/ws", ws_client), web.get("/agent", ws_agent),
    ])
    return app


if __name__ == "__main__":
    if not AGENT_TOKEN or not OPERATOR_TOKEN:
        raise SystemExit("set OOS_AGENT_TOKEN and OOS_OPERATOR_TOKEN")
    web.run_app(make_app(), host="0.0.0.0", port=int(os.environ.get("OOS_PORT", "8080")), print=None)
