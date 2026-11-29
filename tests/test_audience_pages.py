#!/usr/bin/env python3
"""Checks on the audience page effects and JK WE GOT YOU (issue #110) in the built pages, no browser needed.
Run by tools/mvp test, or here: python3 tests/test_audience_pages.py

  * the phone (web/index.html) and the board (web/board.html) put a class on <html> per running effect id
    that has a page effect, from active[] by id: the phone for display.color_swap, display.flip and
    input.reverse_typing, the board for display.color_swap only; the operator panel never;
  * both show JK WE GOT YOU while room.joke_ms (counted from the snapshot) is above 0, and its words are not
    in the page until it shows (a surprise);
  * the built pages are current with their sources (python3 web/_src/build.py was run);
  * the fixtures for each page effect and for the joke exist and say what they should.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if not (ROOT / "web").is_dir():                       # inside the container the repo is /opt/oos
    ROOT = Path("/opt/oos")
WEB = ROOT / "web"
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name:<70} {detail}", flush=True)


def page(name):
    return (WEB / name).read_text(encoding="utf-8")


phone, board, operator = page("index.html"), page("board.html"), page("operator.html")
PHONE_FX = {"display.color_swap": "fx-colour", "display.flip": "fx-flip", "input.reverse_typing": "fx-backwards",
            "time.clock_swarm": "fx-clocks"}

# ---- the mechanism: one map of ids to <html> classes, read from active[] by id ----
m = re.search(r"const PAGE_FX = (\{[^}]*\});", phone)
fx = json.loads(m.group(1)) if m else {}
check("the phone maps each page-effect id to an <html> class", fx == PHONE_FX, str(fx))
m = re.search(r"const PAGE_FX = (\{[^}]*\});", board)
bfx = json.loads(m.group(1)) if m else {}
check("the board maps only display.color_swap", bfx == {"display.color_swap": "fx-colour"}, str(bfx))
for name, html in (("phone", phone), ("board", board)):
    check(f"the {name} toggles the classes on <html> from active[] ids",
          "document.documentElement.classList.toggle(PAGE_FX[id], on.has(id))" in html and ".map(a => a.effect)" in html)
    check(f"the {name} clears them when the link drops, everything is held or the desktop is offline",
          "pageFx(fxOn ? snap.active : [])" in html and re.search(r"const fxOn = state\.link === \"ok\" && [^;]*agent_online[^;]*&& !(snap\.)?room\.held;", html))
    check(f"the {name} skips a troll paused for the nuke", "paused" in (re.search(r"function pageFx\(active\) \{.*?\n\}", html, re.S) or [""])[0])
check("phone CSS: colour swap, upside down, backwards text",
      "html.fx-colour #app {" in phone and "html.fx-flip #app {" in phone and "rotate(180deg)" in phone
      and "html.fx-backwards #app" in phone and "unicode-bidi:bidi-override" in phone)
check("phone: while upside down, the NUKE jump chip scrolls #app (the scroller then), not the window",
      'if (document.documentElement.classList.contains("fx-flip"))' in phone and "app.scrollTo({ top:app.scrollTop" in phone)
check("phone: Clock swarm piles wrong clocks under the header that never take a tap, and goes when it leaves active[]",
      'clockSwarm(on.has("time.clock_swarm"))' in phone and re.search(r"\.clks \{[^}]*pointer-events:none", phone) is not None
      and "clearInterval(clk.timer); clk.el.remove()" in phone and "Date.UTC(3000, 0, 1)" in phone)
check("board CSS: colour swap only", "html.fx-colour #stage {" in board and "fx-flip" not in board and "fx-backwards" not in board)
for name, html in (("phone", phone), ("board", board)):
    rules = re.findall(r"html\.fx-[a-z]+ [^{]*\{[^}]*\}", html)
    check(f"{name}: no page effect animates brightness or opacity", rules and not any(re.search(r"brightness|invert|opacity", r) for r in rules), str(len(rules)))
    check(f"{name}: the global reduced-motion rule is still there", "@media (prefers-reduced-motion: reduce)" in html
          and "animation:none !important; transition:none !important;" in html)
check("the operator panel has no page effects and no joke",
      "PAGE_FX" not in operator and "fx-colour" not in operator and "WE GOT YOU" not in operator and "joke_ms" not in operator)

# ---- JK WE GOT YOU ----
check("phone: JK while room.joke_ms minus the snapshot's age is above 0",
      "showJoke(fxOn && numOr(room.joke_ms, 0) - age > 0)" in phone)
check("board: JK while room.joke_ms minus the snapshot's age is above 0",
      "showJoke(fxOn && bNum(snap.room.joke_ms) - age > 0)" in board)
for name, html in (("phone", phone), ("board", board)):
    check(f"{name}: the JK layer starts hidden and empty (a surprise)", '<div id="jk" class="jk" role="status" aria-live="assertive" hidden></div>' in html)
    check(f"{name}: a hidden JK layer stays hidden despite display:grid", ".jk[hidden] { display:none; }" in html)
    check(f"{name}: the JK layer never takes a tap", re.search(r"\.jk \{[^}]*pointer-events:none", html) is not None)
    body = html.split("<body>", 1)[1].split("<script>", 1)[0]
    check(f"{name}: no page-effect or joke words in the markup beforehand",
          not re.search(r"upside|backwards|WE GOT YOU|colour swap", body, re.I))

# ---- the built pages are current ----
src = (WEB / "_src" / "phone.src.html").read_text(encoding="utf-8")
check("web/index.html was rebuilt from phone.src.html", "const PAGE_FX" in src and "const PAGE_FX" in phone)
ducks = (WEB / "_src" / "ducks.js").read_text(encoding="utf-8")
for effect, species in (("display.flip", "flip"), ("input.reverse_typing", "reverse_typing"), ("display.window_trail", "window_trail")):
    check(f"a duck for {effect}", f'"{effect}":"{species}"' in ducks and f"\n  {species}: {{" in ducks
          and f'"{effect}":"{species}"' in phone and f'"{effect}":"{species}"' in board)
shared = (WEB / "_src" / "shared.js").read_text(encoding="utf-8")
check("a short line for each new effect", all(f'"{e}":"' in shared for e in ("display.flip", "input.reverse_typing", "display.window_trail")))

# ---- fixtures ----
def fixture(name):
    p = WEB / "fixtures" / f"{name}.json"
    return json.loads(p.read_text()) if p.exists() else None


index = {f["name"] for f in json.loads((WEB / "fixtures" / "index.json").read_text())}
for name, ids in (("fx_colour", {"display.color_swap"}), ("fx_flip", {"display.flip"}), ("fx_backwards", {"input.reverse_typing"}),
                  ("fx_clocks", {"time.clock_swarm"}), ("fx_all", set(PHONE_FX) - {"time.clock_swarm"})):
    fx = fixture(name)
    running = {a["effect"] for a in fx["snapshot"]["active"]} if fx else set()
    check(f"fixture {name} runs {sorted(ids)}", fx and ids <= running and name in index, str(sorted(running)))
fx = fixture("joke")
check("fixture joke has room.joke_ms and rm -rf / still on", fx and fx["snapshot"]["room"].get("joke_ms", 0) > 0
      and any(a["effect"] == "terminal.fake_rm" for a in fx["snapshot"]["active"]) and "joke" in index)

print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if results and all(results) else 1)
