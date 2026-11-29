// ---- OUT OF SYNC: shared data helpers (inlined into every page by build.py) ----
const NUKE = "terminal.fake_rm";            // not a duck: the launch console
const TIER_WORD = { 1:"Mild", 2:"Tricky", 3:"Chaos" };
const ENDLESS_MS = 300000;                  // more than this left means "until stopped"
const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;" }[c]));
const secs = ms => Math.max(0, Math.ceil(ms / 1000));
const isEndless = a => a.remaining_ms > ENDLESS_MS;
const clamp01 = v => Math.max(0, Math.min(1, v));
// Credits are shown as bread: 10 credits = 1 bread. The server still speaks credits.
const bread = credits => { const b = credits / 10; return Number.isInteger(b) ? String(b) : b.toFixed(1); };

// One short line per effect for the phone cards. Unknown ids use the first five words of the description.
const SHORT = {
  "input.key_lag":"Keys arrive late", "input.key_shift":"Type a, get b", "input.mouse_lag":"Pointer lags behind",
  "input.mouse_mirror":"Left is right", "input.stale_click":"Clicks land late", "input.drunk_cursor":"Pointer wobbles about",
  "input.layout_drift":"Keyboard turns Dvorak", "input.backspace_betrayal":"Backspace retypes", "window.drift":"Window floats off",
  "display.freeze":"Screen freezes", "display.cursor_lag":"Arrow trails behind", "display.cursor_mirror":"Arrow on the wrong side",
  "app.stutter":"App keeps freezing", "display.color_swap":"Colours go wrong", "time.clock_swarm":"Wrong clocks everywhere",
  "audio.lag":"Sound arrives late", "audio.skip":"Sound sticks and skips", "network.reorder":"Packets arrive shuffled", "terminal.fake_rm":"Deletes everything (not really)",
  "display.flip":"Screen turns upside down", "input.reverse_typing":"Typing comes out backwards", "display.window_trail":"Windows leave a trail", "display.ducks":"Ducks take over the screen"
};
const ownKey = (o, k) => Object.prototype.hasOwnProperty.call(o, k);    // a lookup that a key like "constructor" cannot fool
const shortCopy = m => (ownKey(SHORT, m.effect) && SHORT[m.effect]) || String(m.description || "").split(/\s+/).slice(0, 5).join(" ").replace(/[.,;:]+$/, "");

// Every feed line goes through this before it is shown: the board feed and announcement, the phone
// feed and the operator log. The server's "RESYNC ATTEMPT on DRIFTING WINDOW: tap Space on the beat!"
// is an instruction for the volunteer only, and the beat reaches every other screen late, so the line
// is cut at the colon and reads "Resync attempt on Drifting window". A number and its "s" stay
// together (a non-breaking space), and so does "until stopped", so a line never breaks inside them.
function feedText(text, menu) {
  let t = String(text);
  if (/^RESYNC ATTEMPT/i.test(t)) {
    t = t.split(":")[0].trim();
    const m = (menu || []).find(x => x && x.name && t.toUpperCase().endsWith(" ON " + String(x.name).toUpperCase()));
    const target = m ? m.name : t.replace(/^RESYNC ATTEMPT( ON )?/i, "").toLowerCase().replace(/^./, c => c.toUpperCase());
    t = "Resync attempt" + (target ? " on " + target : "");
  }
  return t.replace(/(\d) (m?s)\b/g, "$1 $2").replace(/\buntil stopped\b/g, "until stopped");
}

// LIVE IS THE DEFAULT. Fixture mode only when the URL has ?fixture=<name> (an empty name means idle):
// the page then renders one recorded state with a frozen clock, opens no socket and sends nothing.
// &t=<ms> advances that clock (countdowns and every animation loop), &run=1 lets it tick so the
// motion can be watched. Live pages ignore both.
const QS = new URLSearchParams(location.search);
const IS_FIXTURE = QS.has("fixture");                              // the one "is this fixture mode" flag every page reads
const FIXTURE = IS_FIXTURE ? (QS.get("fixture") || "idle") : "";   // the fixture's name, or "" when live
const CLOCK_MS = IS_FIXTURE ? Number(QS.get("t")) || 0 : 0;
const RUN = IS_FIXTURE && QS.get("run") === "1";
const REDUCED = matchMedia("(prefers-reduced-motion: reduce)").matches;
document.documentElement.style.setProperty("--clk", (-CLOCK_MS) + "ms");
const FIXTURE_BASE = "fixtures/";               // relative to the page, as the structure spec says
async function loadFixture(name) {
  const r = await fetch(FIXTURE_BASE + encodeURIComponent(name) + ".json");
  if (!r.ok) throw new Error("no fixture named " + name);
  return r.json();
}
// Calls step(ageMs) once (frozen) or four times a second (&run=1).
function fixtureClock(step) {
  const t0 = performance.now();
  step(CLOCK_MS);
  if (RUN) setInterval(() => step(CLOCK_MS + performance.now() - t0), 250);
}
// Fixture mode has no console to hand: show script errors on the page. Never live, where a harmless
// error must not paint a white bar over an audience phone's header.
if (IS_FIXTURE) addEventListener("error", ev => {
  const d = document.createElement("pre");
  d.style.cssText = "position:fixed;left:0;right:0;top:0;z-index:999;margin:0;padding:8px;background:#fff;color:#b00020;font:12px/1.3 monospace;white-space:pre-wrap";
  d.textContent = "Script error: " + ev.message + " (" + (ev.filename || "").split("/").pop() + ":" + ev.lineno + ")";
  document.body.appendChild(d);
});

// ---- SCREENSHOT AID: fixture mode only ----
// Headless Chrome cannot open a window narrower than 500 px: a 390, 320 or 430 px screenshot is a
// crop of a 500 px layout. The page lays itself out from the width of #app (container queries), so
// for fixture stills only (headless at exactly 500 px, or an explicit &w=<px>) that width is pinned here.
// No frame, no extra request. A live page never takes this path: it returns at once without IS_FIXTURE.
function pinPageWidth(pick) {
  if (!IS_FIXTURE) return;
  const asked = Number(QS.get("w")) || 0;
  const headless = /HeadlessChrome/.test(navigator.userAgent) && innerWidth === 500;
  if (asked || headless) document.documentElement.style.setProperty("--page-w", (asked || pick(innerHeight)) + "px");
}

// Shrinks one-line text until it fits its box, so a wider fallback font cannot push it out of its card.
// The element needs white-space:nowrap and a width set by its container. Re-run when the text changes.
function fitText(el, minPx) {
  if (!el) return false;
  el.style.fontSize = "";
  let px = parseFloat(getComputedStyle(el).fontSize), guard = 0;
  while (el.scrollWidth > el.clientWidth + 1 && px > minPx && guard++ < 48) { px = Math.max(minPx, px * 0.95); el.style.fontSize = px + "px"; }
  return el.scrollWidth > el.clientWidth + 1;      // true: still too wide at the minimum size
}

// Ducks look at the finger or the pointer. Pupils move at most 2.2 units; after 2.5 s of nothing
// they drift back to their own gaze. Reduced motion: the pupils stay put.
function watchPointer(root) {
  if (REDUCED) return;
  let px = 0, py = 0, last = 0, timer = 0, idle = 0;
  const ducks = () => root.querySelectorAll("svg.dk");
  const aim = () => {
    timer = 0; last = performance.now();
    for (const d of ducks()) {
      const r = d.getBoundingClientRect();
      if (r.bottom < -50 || r.top > innerHeight + 50 || !r.width) continue;
      const dx = px - (r.left + r.width * 0.58), dy = py - (r.top + r.height * 0.36), len = Math.hypot(dx, dy) || 1, k = Math.min(1, len / 60) * 2.2;
      d.classList.add("look");
      d.style.setProperty("--lx", (dx / len * k).toFixed(2)); d.style.setProperty("--ly", (dy / len * k).toFixed(2));
    }
  };
  const move = ev => {
    const p = ev.touches ? ev.touches[0] : ev; if (!p) return;
    px = p.clientX; py = p.clientY;
    if (performance.now() - last > 40) aim(); else if (!timer) timer = setTimeout(aim, 40);      // at most 25 times a second
    clearTimeout(idle);
    idle = setTimeout(() => { for (const d of ducks()) { d.classList.remove("look"); d.style.removeProperty("--lx"); d.style.removeProperty("--ly"); } }, 2500);
  };
  addEventListener("pointermove", move, { passive:true });
  addEventListener("pointerdown", move, { passive:true });
  addEventListener("touchmove", move, { passive:true });
}
