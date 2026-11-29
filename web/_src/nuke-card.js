/* nuke-card.js: the "rm -rf /" launch plate (phone card) and the board's doomsday block.
   Plain JS, no modules, no libraries, no external requests. Everything is prefixed nk- / nkc- / nkb-.

   window.NukeCard = {
     css, boardCss                     CSS text; inject each once. They carry no @font-face: the page owns Fredoka.
     render(state)                     -> HTML string for the phone card
     mount(el, getState, onBuy)        -> { update(), destroy(), el }: builds the card once, then only patches it
     renderBoard({ name, by, remainingS, durationS })   -> HTML string for the board block (remainingS null: "until stopped")
     updateBoard(el, { by, remainingS, durationS })     -> patches a rendered block (seconds, thread, by-line; remainingS null: endless)
   }
   The card is 358 x 284 units (aspect-ratio is set by the CSS). Board block: 292 px tall; add class nkb-tight for the
   board's 236 px layout, nkb-xd for its 190 px one.
   state = { kind, priceBread, readyInS, cooldownS, full:{n,max}, remainingS, durationS, tier, name, short, bread? }
   kind  = locked-bread | cooldown | full | held | paused | offline | busy | unlocked | open | running | free

   The view is a drafting-table oblique: anything that rises off the plate is drawn shifted up the screen, so the
   button shows its front wall, the clear cap is a real box, and the lid turns on its hinge in CSS 3D.
   One unit (--u) is 1/358 of the card width on the phone; the board sets --u in px. */
(function (root) {
"use strict";

const N = v => String(Math.round(v * 100) / 100);
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;" }[c]));
const SANS = "'DejaVu Sans',Arial,sans-serif";          /* Cyrillic and panel legends: Fredoka has no Cyrillic */
const MONO = "ui-monospace,'SF Mono',Menlo,Consolas,'DejaVu Sans Mono',monospace";
const INK = "#1f2418", RED = "#a3211a", OL = "#17170f", GUN = "#2b3035";
const BREAD_D = "M5 10.5C2.8 10.5 1.5 8.6 1.5 6.5C1.5 3.6 4 1.5 7.5 1.5H16.5C20 1.5 22.5 3.6 22.5 6.5C22.5 8.6 21.2 10.5 19 10.5V20C19 21.4 18 22.5 16.5 22.5H7.5C6 22.5 5 21.4 5 20Z";
const TIER = { 1:"MILD", 2:"TRICKY", 3:"CHAOS" };

/* the radiation trefoil, as geometry: a centre disc of R/5 and three 60 degree blades from 1.5 R/5 out to R */
function trefoilD(cx, cy, R) {
  const d = R / 5, ri = 1.5 * d, f = v => v.toFixed(2);
  const pt = (rad, deg) => f(cx + rad * Math.cos(deg * Math.PI / 180)) + " " + f(cy - rad * Math.sin(deg * Math.PI / 180));
  let p = `M${f(cx + d)} ${f(cy)}A${f(d)} ${f(d)} 0 1 0 ${f(cx - d)} ${f(cy)}A${f(d)} ${f(d)} 0 1 0 ${f(cx + d)} ${f(cy)}Z`;
  for (const a of [270, 30, 150]) p += `M${pt(ri, a - 30)}L${pt(R, a - 30)}A${f(R)} ${f(R)} 0 0 0 ${pt(R, a + 30)}L${pt(ri, a + 30)}A${f(ri)} ${f(ri)} 0 0 1 ${pt(ri, a - 30)}Z`;
  return p;
}

/* ---------------- shared paint: gradients, patterns, the engraving filters ---------------- */
const DEFS = `<defs>` +
  `<linearGradient id="nk-plate" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#bcc5b0"/><stop offset=".5" stop-color="#a9b39d"/><stop offset="1" stop-color="#98a38c"/></linearGradient>` +
  `<linearGradient id="nk-sheen" x1="0" y1="0" x2="1" y2=".6"><stop offset=".1" stop-color="#fff" stop-opacity="0"/><stop offset=".24" stop-color="#fff" stop-opacity=".2"/><stop offset=".33" stop-color="#fff" stop-opacity=".03"/><stop offset=".55" stop-color="#fff" stop-opacity=".13"/><stop offset=".68" stop-color="#fff" stop-opacity="0"/></linearGradient>` +
  `<linearGradient id="nk-bev" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".6"/><stop offset=".5" stop-color="#fff" stop-opacity=".08"/><stop offset="1" stop-color="#10140c" stop-opacity=".3"/></linearGradient>` +
  `<pattern id="nk-brush" width="160" height="2.6" patternUnits="userSpaceOnUse"><path d="M0 .6H160" stroke="#fff" stroke-opacity=".09" stroke-width=".6"/><path d="M0 1.9H160" stroke="#1b2014" stroke-opacity=".07" stroke-width=".5"/></pattern>` +
  `<pattern id="nk-hz" width="14" height="14" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="14" height="14" fill="#f7c61d"/><rect width="7" height="14" fill="#17170f"/></pattern>` +
  `<pattern id="nk-hzs" width="11" height="11" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="11" height="11" fill="#f7c61d"/><rect width="5.5" height="11" fill="#17170f"/></pattern>` +
  `<pattern id="nk-mesh" width="2.4" height="2.4" patternUnits="userSpaceOnUse"><circle cx="1.2" cy="1.2" r=".45" fill="#9ff5da" opacity=".1"/></pattern>` +
  `<linearGradient id="nk-chrome" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f6f8f9"/><stop offset=".42" stop-color="#c6cdd1"/><stop offset=".56" stop-color="#8a959b"/><stop offset="1" stop-color="#c9d0d4"/></linearGradient>` +
  `<linearGradient id="nk-chromed" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f6f8f9"/><stop offset=".5" stop-color="#b3bcc1"/><stop offset="1" stop-color="#6c777d"/></linearGradient>` +
  `<radialGradient id="nk-red" cx=".38" cy=".3" r=".8"><stop offset="0" stop-color="#ff6f58"/><stop offset=".42" stop-color="#dd2b1f"/><stop offset="1" stop-color="#a1170f"/></radialGradient>` +
  `<linearGradient id="nk-redw" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#5e0d0a"/><stop offset=".28" stop-color="#b9241b"/><stop offset=".6" stop-color="#8f1712"/><stop offset="1" stop-color="#520a06"/></linearGradient>` +
  `<radialGradient id="nk-yel" cx=".4" cy=".32" r=".8"><stop offset="0" stop-color="#ffe566"/><stop offset="1" stop-color="#f2bd12"/></radialGradient>` +
  `<linearGradient id="nk-brass" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffe58f"/><stop offset=".45" stop-color="#f3c23a"/><stop offset="1" stop-color="#b3831a"/></linearGradient>` +
  `<radialGradient id="nk-face" cx=".5" cy=".38" r=".7"><stop offset="0" stop-color="#fffdf0"/><stop offset="1" stop-color="#e6dfc2"/></radialGradient>` +
  `<linearGradient id="nk-dome" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#cf5514"/><stop offset=".34" stop-color="#ffa63f"/><stop offset=".7" stop-color="#f07f22"/><stop offset="1" stop-color="#b9480e"/></linearGradient>` +
  `<linearGradient id="nk-glass" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#172520"/><stop offset="1" stop-color="#0a120f"/></linearGradient>` +
  `<radialGradient id="nk-jewel" cx=".38" cy=".32" r=".75"><stop offset="0" stop-color="#ffb3a6"/><stop offset=".4" stop-color="#ee3d2e"/><stop offset="1" stop-color="#8d140e"/></radialGradient>` +
  `<radialGradient id="nk-halo" cx=".5" cy=".5" r=".5"><stop offset=".3" stop-color="#ff6a52" stop-opacity=".75"/><stop offset="1" stop-color="#ff6a52" stop-opacity="0"/></radialGradient>` +
  `<linearGradient id="nk-drip" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3a2f17" stop-opacity=".34"/><stop offset="1" stop-color="#3a2f17" stop-opacity="0"/></linearGradient>` +
  `<radialGradient id="nk-vig" cx=".5" cy=".46" r=".75"><stop offset=".62" stop-color="#1b2014" stop-opacity="0"/><stop offset="1" stop-color="#1b2014" stop-opacity=".2"/></radialGradient>` +
  `<clipPath id="nk-domeclip"><path d="M-9.7 -2.2V-13A9.7 9.7 0 0 1 9.7 -13V-2.2A9.7 2.6 0 0 1 -9.7 -2.2Z"/></clipPath>` +
  `<linearGradient id="nk-beam" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#ffd257" stop-opacity="0"/><stop offset=".3" stop-color="#ffd257" stop-opacity=".5"/><stop offset=".5" stop-color="#fff6c9" stop-opacity=".95"/><stop offset=".7" stop-color="#ffd257" stop-opacity=".5"/><stop offset="1" stop-color="#ffd257" stop-opacity="0"/></linearGradient>` +
  `<linearGradient id="nk-sockw" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7d878d"/><stop offset=".11" stop-color="#40474d"/><stop offset="1" stop-color="#40474d"/></linearGradient>` +
  /* cut-in lettering: a dark band inside the top edge, a light band under the bottom edge */
  `<filter id="nk-eng" x="-2%" y="-6%" width="104%" height="114%" color-interpolation-filters="sRGB"><feOffset in="SourceAlpha" dy=".9" result="o"/><feComposite in="SourceAlpha" in2="o" operator="out" result="t"/><feFlood flood-color="#000" flood-opacity=".7"/><feComposite in2="t" operator="in" result="sh"/>` +
  `<feComposite in="o" in2="SourceAlpha" operator="out" result="b"/><feFlood flood-color="#fff" flood-opacity=".72"/><feComposite in2="b" operator="in" result="hl"/><feMerge><feMergeNode in="hl"/><feMergeNode in="SourceGraphic"/><feMergeNode in="sh"/></feMerge></filter>` +
  `<filter id="nk-eng2" x="-2%" y="-8%" width="104%" height="120%" color-interpolation-filters="sRGB"><feOffset in="SourceAlpha" dy="1.5" result="o"/><feComposite in="SourceAlpha" in2="o" operator="out" result="t"/><feFlood flood-color="#000" flood-opacity=".85"/><feComposite in2="t" operator="in" result="sh"/>` +
  `<feComposite in="o" in2="SourceAlpha" operator="out" result="b"/><feFlood flood-color="#fff" flood-opacity=".62"/><feComposite in2="b" operator="in" result="hl"/><feMerge><feMergeNode in="hl"/><feMergeNode in="SourceGraphic"/><feMergeNode in="sh"/></feMerge></filter>` +
  `</defs>`;

/* ---------------- lettering ---------------- */
/* Legends are set in the system sans and pinned with textLength (letter-spacing only), so DejaVu on the venue
   machine, Arial on a Mac and Roboto on a phone all fill the same measure. Widths are DejaVu Bold's. */
function wEst(txt, size) {
  let w = 0;
  for (const c of txt) w += c === " " ? .35 : (c === "·" || c === "." || c === "," || c === "/") ? .38 : /[0-9]/.test(c) ? .7 : /[A-Z]/.test(c) ? .76 : /[Ѐ-ӿ]/.test(c) ? .8 : .64;
  return w * size;
}
function lab(x, y, txt, size, o) {
  o = o || {};
  const n = Array.from(txt).length, len = o.len || wEst(txt, size) + (n - 1) * (o.ls || 0);
  return `<text x="${N(x)}" y="${N(y)}" font-family="${SANS}" font-weight="700" font-size="${N(size)}" textLength="${N(len)}" lengthAdjust="spacing"` +
    (o.anchor ? ` text-anchor="${o.anchor}"` : "") + (o.fill ? ` fill="${o.fill}"` : "") + `>${txt}</text>`;
}

/* ---------------- small hardware ---------------- */
const screw = (x, y, r, rot) => `<g transform="translate(${N(x)} ${N(y)})"><circle r="${N(r + 2.2)}" fill="#1b2014" opacity=".16"/><circle cy=".7" r="${N(r + .7)}" fill="#10140c" opacity=".5"/>` +
  `<circle r="${N(r)}" fill="url(#nk-chromed)" stroke="${GUN}" stroke-width="1"/><path d="M${N(-r * .74)} 0H${N(r * .74)}" stroke="#1d2225" stroke-width="${N(r * .38)}" stroke-linecap="round" transform="rotate(${rot})"/>` +
  `<path d="M${N(-r * .74)} ${N(r * .3)}H${N(r * .74)}" stroke="#fff" stroke-opacity=".5" stroke-width=".5" stroke-linecap="round" transform="rotate(${rot})"/>` +
  `<path d="M${N(-r * .62)} ${N(-r * .5)}A${N(r * .8)} ${N(r * .8)} 0 0 1 ${N(r * .1)} ${N(-r * .8)}" fill="none" stroke="#fff" stroke-opacity=".9" stroke-width=".7" stroke-linecap="round"/></g>`;
const rivet = (x, y, r) => `<circle cx="${N(x)}" cy="${N(y + .5)}" r="${N(r + .5)}" fill="#10140c" opacity=".45"/><circle cx="${N(x)}" cy="${N(y)}" r="${N(r)}" fill="url(#nk-chromed)" stroke="${GUN}" stroke-width=".7"/><circle cx="${N(x - r * .3)}" cy="${N(y - r * .35)}" r="${N(r * .3)}" fill="#fff" opacity=".85"/>`;

/* A jewel lamp in a chrome collar. The halo breathes; the lens never goes dark. */
const jewel = (x, y, r, lit, i) => `<g transform="translate(${N(x)} ${N(y)})">` + (lit ? `<circle class="nk-halo" r="${N(r * 2.5)}" fill="url(#nk-halo)" style="--i:${i}"/>` : "") +
  `<circle cy=".8" r="${N(r + 1.9)}" fill="#10140c" opacity=".5"/><circle r="${N(r + 1.7)}" fill="url(#nk-chromed)" stroke="${GUN}" stroke-width=".9"/><circle r="${N(r)}" fill="${lit ? "url(#nk-jewel)" : "#5c211c"}" stroke="#4a0906" stroke-width=".8"/>` +
  `<path d="M${N(-r * .55)} ${N(-r * .15)}A${N(r * .62)} ${N(r * .62)} 0 0 1 ${N(r * .05)} ${N(-r * .6)}" fill="none" stroke="#fff" stroke-opacity="${lit ? .85 : .35}" stroke-width="${N(r * .26)}" stroke-linecap="round"/></g>`;

/* ---------------- the bread pressure gauge ---------------- */
/* Dial 0..max loaves, red from the price up: the needle climbs toward the red as credits arrive.
   The needle's pose is data (--nk-b, in dial tenths) on the outer group; the twitch lives on the inner one.
   The price itself is on the drum counter under the gauge (priceWin). */
function gauge(cx, cy, R, price) {
  const F = R - 5.6, max = price <= 8 ? 10 : Math.ceil(price * 1.25 / 2) * 2, step = max / 5, rad = d => d * Math.PI / 180;
  const ang = v => -120 + v / max * 240, px = (r, d) => cx + r * Math.sin(rad(d)), py = (r, d) => cy - r * Math.cos(rad(d));
  const pt = (r, d) => N(px(r, d)) + " " + N(py(r, d)), ns = Math.max(10.5, R * .27), k = R / 37;
  let major = "", minor = "", fine = "", nums = "";
  for (let i = 0; i <= 20; i++) {
    const a = -120 + i * 12;
    if (i % 4 === 0) major += `M${pt(F - 1, a)}L${pt(F - 7.2, a)}`; else if (i % 2 === 0) minor += `M${pt(F - 1, a)}L${pt(F - 5, a)}`; else fine += `M${pt(F - 1, a)}L${pt(F - 3.4, a)}`;
  }
  for (let i = 0; i <= 5; i++) {
    const v = i * step, a = ang(v), hot = v >= price, t = N(v), nr = F - 8.2 - ns * .6 - (t.length - 1) * ns * .16;
    nums += `<text x="${N(px(nr, a))}" y="${N(py(nr, a) + ns * .36)}" text-anchor="middle" font-family="${SANS}" font-weight="700" font-size="${N(hot ? ns + .6 : ns)}" fill="${hot ? "#b3221a" : OL}">${t}</text>`;
  }
  return `<g class="nk-gauge">` +
    `<circle cx="${cx}" cy="${cy + 3}" r="${R + .6}" fill="#10140c" opacity=".42"/><circle cx="${cx}" cy="${cy}" r="${R}" fill="${GUN}" stroke="${OL}" stroke-width="1.6"/>` +
    `<circle cx="${cx}" cy="${cy}" r="${R - 2.7}" fill="none" stroke="url(#nk-chromed)" stroke-width="3.2"/><circle cx="${cx}" cy="${cy}" r="${N(F + .5)}" fill="${OL}"/>` +
    `<circle cx="${cx}" cy="${cy}" r="${N(F)}" fill="url(#nk-face)"/>` +
    `<path d="M${pt(F - 3.3, ang(price))}A${N(F - 3.3)} ${N(F - 3.3)} 0 0 1 ${pt(F - 3.3, 120)}" fill="none" stroke="#d3261c" stroke-width="4.6"/>` +
    `<path d="${fine}" stroke="${OL}" stroke-width=".6"/><path d="${minor}" stroke="${OL}" stroke-width="1"/><path d="${major}" stroke="${OL}" stroke-width="1.5"/>` + nums +
    /* the unit, printed on the dial under the hub: a loaf */
    `<g transform="translate(${N(cx - 6.6 * k)} ${N(cy + 7 * k)}) scale(${N(.55 * k)})"><path d="${BREAD_D}" fill="#ffe2a0" stroke="#b9691f" stroke-width="2.6" stroke-linejoin="round"/><path d="M9 14.5H15" stroke="#e0a85a" stroke-width="2.2" stroke-linecap="round"/></g>` +
    /* needle with a counterweight, on a chrome hub */
    `<g transform="translate(${cx} ${cy})"><g class="nk-ndl"><g class="nk-ndlw"><path d="M-1.7 4L-.45 ${N(-(F - 9))}H.45L1.7 4Z" fill="${OL}" transform="translate(.8 1.4)" opacity=".25"/>` +
    `<path d="M-1.1 2V9.5" stroke="${OL}" stroke-width="2.4" stroke-linecap="round" transform="translate(1.1 0)"/><path d="M-3.4 9.4A3.4 3.4 0 0 0 3.4 9.4Z" fill="${OL}"/>` +
    `<path d="M-1.7 4L-.45 ${N(-(F - 9))}H.45L1.7 4Z" fill="${OL}"/><path d="M-.9 ${N(-(F - 17))}L-.45 ${N(-(F - 9))}H.45L.9 ${N(-(F - 17))}Z" fill="#e2452f"/></g></g>` +
    `<circle r="4" fill="url(#nk-chromed)" stroke="${OL}" stroke-width="1"/><circle r="1.3" fill="${OL}"/></g>` +
    /* glass */
    `<path d="M${pt(F - 2, -68)}A${N(F - 2)} ${N(F - 2)} 0 0 1 ${pt(F - 2, -8)}A${N(F * 1.5)} ${N(F * 1.5)} 0 0 0 ${pt(F - 2, -68)}Z" fill="#fff" opacity=".36"/>` +
    `<path d="M${pt(F - 3, 128)}A${N(F - 3)} ${N(F - 3)} 0 0 1 ${pt(F - 3, 168)}" fill="none" stroke="#fff" stroke-opacity=".5" stroke-width="1.3" stroke-linecap="round"/>` +
    `</g>`;
}

/* ---------------- the price counter: two number drums behind a window, labelled on the plate ---------------- */
/* pd is "08" (tens, ones) or "8.5" (ones, a point, tenths). Test mode reads 00. */
const PW = 27.4, PH = 19.8;
function priceWin(x, y, pd) {
  const d = [pd[0], pd[pd.length - 1]];
  return `<g class="nk-price"><rect x="${N(x)}" y="${N(y + 1.8)}" width="${PW}" height="${PH}" rx="3.2" fill="#10140c" opacity=".42"/>` +
    `<rect x="${N(x)}" y="${N(y)}" width="${PW}" height="${PH}" rx="3.2" fill="${GUN}" stroke="${OL}" stroke-width="1.3"/>` +
    `<rect x="${N(x + 1.2)}" y="${N(y + 1.2)}" width="${N(PW - 2.4)}" height="${N(PH - 2.4)}" rx="2.2" fill="${OL}" stroke="#8a959b" stroke-width=".7"/>` +
    [0, 1].map(i => { const dx = x + 2 + i * 11.9; return `<rect x="${N(dx)}" y="${N(y + 2)}" width="11.5" height="15.8" rx="1.2" fill="#f6f1df"/>` +
      `<rect x="${N(dx)}" y="${N(y + 2)}" width="11.5" height="3.6" rx="1.2" fill="#10140c" opacity=".42"/><rect x="${N(dx)}" y="${N(y + 14.6)}" width="11.5" height="3.2" rx="1.2" fill="#10140c" opacity=".3"/>` +
      `<text class="nk-pd" x="${N(dx + 5.75)}" y="${N(y + 14.5)}" text-anchor="middle" font-family="${SANS}" font-weight="700" font-size="13.4" fill="${i ? "#b3221a" : OL}">${esc(d[i])}</text>`; }).join("") +
    `<circle class="nk-pdot" cx="${N(x + PW / 2)}" cy="${N(y + 14.4)}" r="1.25" fill="${OL}" stroke="#f6f1df" stroke-width=".6"${pd.length === 3 ? "" : ` display="none"`}/>` +
    `<path d="M${N(x + 3)} ${N(y + 3.4)}H${N(x + PW - 3)}" stroke="#fff" stroke-opacity=".3" stroke-width=".8" stroke-linecap="round"/></g>`;
}

/* ---------------- the status window: a vacuum fluorescent display in a steel bezel ---------------- */
/* The lettering sizes are worked out in view() so that every word stays inside the glass. */
function vfd(x, y, w, h, v) {
  const gx = x + 4.6, gy = y + 4.6, gw = w - 9.2, gh = h - 9.2;
  return `<g class="nk-vfd"><rect x="${x}" y="${y + 2.4}" width="${w}" height="${h}" rx="7" fill="#10140c" opacity=".42"/>` +
    `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="7" fill="${GUN}" stroke="${OL}" stroke-width="1.6"/><rect x="${x + 2.3}" y="${y + 2.3}" width="${w - 4.6}" height="${h - 4.6}" rx="5" fill="none" stroke="url(#nk-chromed)" stroke-width="1.7"/>` +
    `<rect x="${gx}" y="${gy}" width="${N(gw)}" height="${N(gh)}" rx="3.4" fill="url(#nk-glass)" stroke="${OL}" stroke-width="1"/><rect x="${gx}" y="${gy}" width="${N(gw)}" height="${N(gh)}" rx="3.4" fill="url(#nk-mesh)"/>` +
    `<path d="M${gx + 3} ${gy + 1}H${N(gx + gw - 3)}" stroke="#000" stroke-opacity=".5" stroke-width="2.2" stroke-linecap="round"/>` +
    `<g class="nk-vloaf" transform="translate(${N(gx + 5)} ${N(gy + 10.6)}) scale(.86)"><path d="${BREAD_D}" fill="currentColor" fill-opacity=".28" stroke="currentColor" stroke-width="2.3" stroke-linejoin="round"/><path d="M9 14.5H15" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></g>` +
    `<text class="nk-vm" x="${N(gx + 6)}" y="${N(gy + 29.6)}" style="font-size:${N(v.fs)}px;font-stretch:${v.st}%"><tspan class="nk-vn">${esc(v.main)}</tspan><tspan class="nk-vu" dx="4" style="font-size:${N(v.fsu)}px">${esc(v.unit)}</tspan></text>` +
    `<text class="nk-vs" x="${N(gx + 6)}" y="${N(gy + 52)}" style="font-size:${N(v.fs2)}px;font-stretch:${v.st2}%">${esc(v.sub)}</text>` +
    `<g class="nk-tick">` + [0, 1, 2, 3].map(i => `<rect x="${N(gx + gw - 26 + i * 5.4)}" y="${N(gy + gh - 8)}" width="3.6" height="3.6" rx=".8" style="--i:${i}"/>`).join("") + `</g>` +
    `<rect class="nk-fuse" x="${N(gx + 6)}" y="${N(gy + gh - 7.6)}" width="${N(gw - 12)}" height="2.8" rx="1.4"/>` +
    `<path d="M${gx + 2} ${N(gy + gh * .62)}L${N(gx + gw * .42)} ${gy + 1.4}H${N(gx + gw * .56)}L${gx + 2} ${N(gy + gh - 2)}Z" fill="#fff" opacity=".055"/></g>`;
}

/* ---------------- the key switch: a lock cylinder standing off the plate, a real key in it ---------------- */
/* Two drawings of the key: flat to the viewer (off), and turned a third of the way round (on), where the bow
   is seen at an angle with its hole still open and the thickness of the brass showing down one side. */
function keySwitch(cx, cy) {
  const KEY = `M-2.1 0V-12.6H-3.5V-14.8H-1.7C-5.4 -16.1 -8 -19.6 -8 -23.6A8 8 0 0 1 8 -23.6C8 -19.6 5.4 -16.1 1.7 -14.8H3.5V-12.6H2.1V-10.8L3.9 -9.7L2.1 -8.5V-7.3L3.5 -6.3L2.1 -5.3V-3.6L3.9 -2.5L2.1 -1.4V0Z`;
  const KEYT = `M-1.2 0V-12.6H-1.9V-14.8H-1C-3 -16.1 -4.4 -19.6 -4.4 -23.6A4.4 8 0 0 1 4.4 -23.6C4.4 -19.6 3 -16.1 1 -14.8H1.9V-12.6H1.2V-10.8L2.2 -9.7L1.2 -8.5V-7.3L2 -6.3L1.2 -5.3V-3.6L2.2 -2.5L1.2 -1.4V0Z`;
  return `<g class="nk-keysw" transform="translate(${cx} ${cy})"><circle cy="2.6" r="15.4" fill="#10140c" opacity=".42"/><circle r="15" fill="${GUN}" stroke="${OL}" stroke-width="1.5"/>` +
    `<circle r="12.6" fill="none" stroke="#5d676d" stroke-width="2.6" stroke-dasharray="1.5 1.9"/><circle cy="-.4" r="10.4" fill="#70797f" stroke="${OL}" stroke-width="1"/>` +
    `<circle cy="-3.2" r="10.4" fill="url(#nk-chromed)" stroke="${OL}" stroke-width="1.1"/><circle cy="-3.2" r="6.6" fill="url(#nk-brass)" stroke="${OL}" stroke-width=".9"/>` +
    `<g transform="translate(0 -3.2)"><g class="nk-keyway"><path d="M-4.6 0H4.6" stroke="${OL}" stroke-width="2.6" stroke-linecap="round"/><circle cx="7.9" r="1.1" fill="#d3261c"/></g>` +
    `<g class="nk-key nk-keya"><path d="${KEY}" fill="#10140c" opacity=".3" transform="translate(1.6 1.8)"/><path d="${KEY}" fill="url(#nk-brass)" stroke="${OL}" stroke-width="1.3" stroke-linejoin="round"/>` +
    `<circle cy="-25.2" r="2.7" fill="#a9b39d" stroke="${OL}" stroke-width="1.1"/><path d="M-5 -21A6 6 0 0 1 -1.5 -29.2" fill="none" stroke="#fff" stroke-opacity=".75" stroke-width="1.1" stroke-linecap="round"/><path d="M-.6 -11.5V-2" stroke="#fff" stroke-opacity=".55" stroke-width=".8" stroke-linecap="round"/></g>` +
    `<g class="nk-key nk-keyb"><path d="${KEYT}" fill="#10140c" opacity=".3" transform="translate(3.4 1.8)"/>` +
    `<path d="${KEYT}" fill="#9a7114" stroke="${OL}" stroke-width="1.3" stroke-linejoin="round" transform="translate(2 .3)"/>` +
    `<path d="${KEYT}" fill="url(#nk-brass)" stroke="${OL}" stroke-width="1.3" stroke-linejoin="round"/>` +
    `<ellipse cx=".5" cy="-25.2" rx="1.9" ry="2.9" fill="#8a6412" stroke="${OL}" stroke-width="1"/><ellipse cx=".1" cy="-25.2" rx="1.25" ry="2.4" fill="#a9b39d"/>` +
    `<path d="M-2.7 -20.6A3.4 6.4 0 0 1 -1 -29.6" fill="none" stroke="#fff" stroke-opacity=".8" stroke-width="1" stroke-linecap="round"/><path d="M-.4 -11.5V-2" stroke="#fff" stroke-opacity=".55" stroke-width=".7" stroke-linecap="round"/></g></g></g>`;
}
/* the two positions, cut into the plate where the keyway's red dot points: a ring for off, a red pip for on */
function keyMarks(cx, cy) {
  const y = cy - 3.2;
  return `<circle cx="${N(cx - 15.6)}" cy="${N(y - 12.2)}" r="2.2" fill="none" stroke="${INK}" stroke-width="1.5"/><circle cx="${N(cx + 12.2)}" cy="${N(y - 15.6)}" r="2.9" fill="${RED}"/>`;
}

/* ---------------- the beacon: a fresnel-ribbed dome on a collar, a reflector turning inside ---------------- */
function beacon(cx, by, s) {
  let ribs = "";
  for (let y = -3.4; y > -22; y -= 3.3) ribs += `<path d="M-10.4 ${N(y)}Q0 ${N(y + 2.2)} 10.4 ${N(y)}" stroke="#7a2c06" stroke-opacity=".5" stroke-width=".8"/><path d="M-10.4 ${N(y + 1)}Q0 ${N(y + 3.2)} 10.4 ${N(y + 1)}" stroke="#ffe2a8" stroke-opacity=".45" stroke-width=".7"/>`;
  return `<g class="nk-beacon" transform="translate(${cx} ${by}) scale(${s || 1})"><ellipse cy="3.4" rx="15.6" ry="5.6" fill="#10140c" opacity=".42"/>` +
    `<path d="M-15 -1.6V1.4A15 4.8 0 0 0 15 1.4V-1.6Z" fill="#1d2225" stroke="${OL}" stroke-width="1.3" stroke-linejoin="round"/><ellipse cy="-1.6" rx="15" ry="4.8" fill="url(#nk-chromed)" stroke="${OL}" stroke-width="1.3"/>` +
    `<circle cx="-11.6" cy="-1.2" r="1" fill="${GUN}"/><circle cx="11.6" cy="-1.2" r="1" fill="${GUN}"/><ellipse cy="-2" rx="11" ry="3.3" fill="${GUN}"/>` +
    `<path d="M-10.4 -2V-13A10.4 10.4 0 0 1 10.4 -13V-2A10.4 3 0 0 1 -10.4 -2Z" fill="url(#nk-dome)" stroke="${OL}" stroke-width="1.5" stroke-linejoin="round"/>` +
    /* inside the lens: the lamp, and the reflector's beam passing behind the ribs. The clip follows the dome's curved foot */
    `<g clip-path="url(#nk-domeclip)"><ellipse cy="-10" rx="3.4" ry="5" fill="#fff0b8" opacity=".55"/><g class="nk-sweep"><rect x="-10" y="-26" width="20" height="28" fill="url(#nk-beam)"/></g><g fill="none">${ribs}</g></g>` +
    `<path d="M-10.4 -2V-13A10.4 10.4 0 0 1 10.4 -13V-2" fill="none" stroke="${OL}" stroke-width="1.5"/><path d="M-7 -13.6A7.4 7.4 0 0 1 -2.4 -20" fill="none" stroke="#fff" stroke-opacity=".85" stroke-width="1.5" stroke-linecap="round"/>` +
    `<ellipse cy="-23.6" rx="2.6" ry="1.2" fill="url(#nk-chromed)" stroke="${OL}" stroke-width=".8"/></g>`;
}

/* ---------------- a guarded toggle (board only): hex nut, threaded collar, chrome bat, red hinged guard ---------------- */
function toggle(x, y, up) {
  const hex = [0, 60, 120, 180, 240, 300].map(a => N(8.6 * Math.cos(a * Math.PI / 180)) + " " + N(8.6 * Math.sin(a * Math.PI / 180))).join("L");
  const bat = up ? `<path d="M-2 -4L-3.3 -22A3.5 3.5 0 0 1 3.3 -22L2 -4Z" fill="url(#nk-chrome)" stroke="${OL}" stroke-width="1.2" stroke-linejoin="round"/><path d="M-1.2 -20.5V-7" stroke="#fff" stroke-opacity=".8" stroke-width="1" stroke-linecap="round"/><ellipse cy="-22.6" rx="3.5" ry="2.6" fill="#f6f8f9" stroke="${OL}" stroke-width="1"/>`
    : `<path d="M-2 -3L-3 6A3.2 3.2 0 0 0 3 6L2 -3Z" fill="url(#nk-chrome)" stroke="${OL}" stroke-width="1.2" stroke-linejoin="round"/><ellipse cy="6.6" rx="3.4" ry="3" fill="#f6f8f9" stroke="${OL}" stroke-width="1"/>`;
  return `<g class="nk-toggle" transform="translate(${x} ${y})"><rect x="-13" y="-33" width="26" height="50" rx="4" fill="#10140c" opacity=".35" transform="translate(0 2.4)"/><rect x="-13" y="-33" width="26" height="50" rx="4" fill="${GUN}" stroke="${OL}" stroke-width="1.5"/>` +
    `<rect x="-11" y="-31" width="22" height="46" rx="2.6" fill="none" stroke="#5d676d" stroke-width="1"/><path d="M${hex}Z" fill="url(#nk-chromed)" stroke="${OL}" stroke-width="1.2" stroke-linejoin="round"/>` +
    `<ellipse cy="-.6" rx="5.2" ry="4.6" fill="#70797f" stroke="${OL}" stroke-width="1"/><ellipse cy="-2" rx="5.2" ry="4.6" fill="#8a959b" stroke="${OL}" stroke-width=".8"/><ellipse cy="-3.4" rx="5.2" ry="4.6" fill="#c6cdd1" stroke="${OL}" stroke-width="1"/><ellipse cy="-3.6" rx="2.6" ry="2.2" fill="#1d2225"/>` + bat +
    /* the guard, lifted: a red channel standing on its hinge above the switch */
    `<path d="M-10.5 -27.5L-8.4 -45H8.4L10.5 -27.5Z" fill="#e5483f" fill-opacity=".9" stroke="#5e0d0a" stroke-width="1.4" stroke-linejoin="round"/><path d="M-6.4 -30L-5.2 -41.5H5.2L6.4 -30Z" fill="#8f1712" opacity=".55"/><path d="M-6.8 -43H1" stroke="#ffb3a6" stroke-width="1.2" stroke-linecap="round"/>` +
    `<rect x="-11.5" y="-30" width="23" height="4.6" rx="2.3" fill="url(#nk-chrome)" stroke="${OL}" stroke-width="1"/><circle cx="-8.6" cy="-27.7" r=".9" fill="${OL}"/><circle cx="8.6" cy="-27.7" r=".9" fill="${OL}"/></g>`;
}

/* ---------------- the danger placard: a riveted enamel plate, stamped lettering ---------------- */
function placard(x, y, w, h, tref, split) {
  const b = 4.6, ix = x + b, iy = y + b, iw = w - 2 * b, ih = h - 2 * b, sq = tref === false ? -1.2 : ih, tx = ix + sq / 2, ty = iy + ih / 2, lx = ix + sq + 4.8, lw = ix + iw - 4.4 - lx;
  const rh = ih * (split || .6), s1 =Math.min(rh * .72, lw / 5.02), s2 = Math.min((ih - rh) * .66, lw / 6.4);
  return `<g class="nk-plac"><rect x="${x}" y="${N(y + 2.2)}" width="${w}" height="${h}" rx="4.4" fill="#10140c" opacity=".42"/><rect x="${x}" y="${y}" width="${w}" height="${h}" rx="4.4" fill="url(#nk-hzs)" stroke="${OL}" stroke-width="1.7"/>` +
    `<rect x="${N(ix - 1)}" y="${N(iy - 1)}" width="${N(iw + 2)}" height="${N(ih + 2)}" rx="2.4" fill="${OL}"/>` +
    (tref === false ? "" : `<rect x="${N(ix)}" y="${N(iy)}" width="${N(sq)}" height="${N(ih)}" rx="1.6" fill="#f7c61d"/><path d="M${N(ix + 1.4)} ${N(iy + 1.6)}H${N(ix + sq - 1.4)}" stroke="#fff" stroke-opacity=".55" stroke-width="1"/>` +
    `<circle cx="${N(tx)}" cy="${N(ty)}" r="${N(sq * .43)}" fill="none" stroke="${OL}" stroke-width="1.2"/><path d="${trefoilD(tx, ty, sq * .36)}" fill="${OL}"/>`) +
    `<rect x="${N(ix + sq + 1.2)}" y="${N(iy)}" width="${N(iw - sq - 1.2)}" height="${N(rh)}" rx="1.6" fill="#c8281e"/><path d="M${N(ix + sq + 2.6)} ${N(iy + 1.6)}H${N(ix + iw - 1.4)}" stroke="#ff9a8a" stroke-opacity=".7" stroke-width="1"/>` +
    `<g filter="url(#nk-eng)">` + lab(lx, iy + rh / 2 + s1 * .365, "ОПАСНО", s1, { len:lw, fill:"#fff6e4" }) + lab(lx, iy + rh + 1 + (ih - rh - 1) / 2 + s2 * .365, "DANGER", s2, { len:lw, fill:"#f7c61d" }) + `</g>` +
    rivet(x + 2.4, y + 2.4, 1.1) + rivet(x + w - 2.4, y + 2.4, 1.1) + rivet(x + 2.4, y + h - 2.4, 1.1) + rivet(x + w - 2.4, y + h - 2.4, 1.1) + `</g>`;
}

/* ---------------- the launch assembly, in a 136 x 208 box whose corner is (ox, oy) ---------------- */
/* Three layers: what lies on the plate (well, bezel, button), the clear cap (HTML, CSS 3D), and what sits on
   top (hinge, staple, padlock). Classes on any ancestor: .nk-is-unlocked (padlock open), .nk-is-open (lid up),
   .nk-is-on (button in), .nk-is-armed (lid up, not yet pressed).
   The raised lid stands in front of the plate above the hinge for the whole run, so no lettering goes there:
   only a warning triangle cut into the metal and the lift chevrons, which go out when the lid is up. The launch
   legend is set by the caller, clear of the lid. */
function asmMark(ox, oy) {
  const x = ox + 68;
  return `<g fill="none" stroke="${INK}" stroke-linejoin="round" stroke-linecap="round"><path d="M${x} ${oy - 2}L${x + 22.5} ${oy + 36}H${x - 22.5}Z" stroke-width="3"/>` +
    `<path class="nk-chev" d="M${x - 10} ${oy + 52}l10 -6l10 6M${x - 10} ${oy + 60}l10 -6l10 6" stroke-width="2.2"/></g>` +
    `<path d="${trefoilD(x, oy + 23, 8.8)}"/>`;
}
function asmBase(ox, oy) {
  const cx = ox + 68, by = oy + 128, ty = by - 9.4, R = 26.6, x0 = ox + 16.6, y0 = oy + 82.6, w = 102.8, h = 80.8, sy = by - 3.2;
  return `<g class="nk-asm">` +
    `<path class="nk-lidsh" d="M${ox + 16} ${oy + 76}L${ox + 8} ${oy - 9}H${ox + 128}L${ox + 120} ${oy + 76}Z" fill="#10140c"/>` +
    `<rect x="${ox + 5}" y="${oy + 73.6}" width="126" height="103" rx="11" fill="#10140c" opacity=".4"/><rect x="${ox + 5}" y="${oy + 71}" width="126" height="103" rx="11" fill="url(#nk-hz)" stroke="${OL}" stroke-width="2"/>` +
    `<rect x="${ox + 6.6}" y="${oy + 72.6}" width="122.8" height="99.8" rx="9.6" fill="none" stroke="#fff" stroke-opacity=".3" stroke-width="1"/>` +
    /* the well: a recess, so its far wall shows along the top */
    `<rect x="${ox + 15}" y="${oy + 81}" width="106" height="84" rx="8" fill="${OL}"/><rect x="${N(x0)}" y="${N(y0)}" width="${w}" height="${h}" rx="6.6" fill="#23282c"/>` +
    `<path d="M${N(x0)} ${N(y0 + 12)}V${N(y0 + 6.6)}a6.6 6.6 0 0 1 6.6 -6.6h${N(w - 13.2)}a6.6 6.6 0 0 1 6.6 6.6V${N(y0 + 12)}Z" fill="#3e454b"/><path d="M${N(x0)} ${N(y0 + 6)}H${N(x0 + w)}V${N(y0 + 15)}H${N(x0)}Z" fill="#0c0e0f" opacity=".5" transform="translate(0 6)"/>` +
    `<path d="M${N(x0 + 5)} ${N(y0 + h - 1.2)}H${N(x0 + w - 5)}" stroke="#596168" stroke-width="1" stroke-linecap="round"/>` +
    /* bezel ring, knurled, with its front wall; then the socket */
    `<circle cx="${cx}" cy="${by + 3.4}" r="35.4" fill="#0c0e0f" opacity=".6"/><circle cx="${cx}" cy="${by + 2}" r="35" fill="#5c666c" stroke="${OL}" stroke-width="1.4"/><circle cx="${cx}" cy="${by}" r="35" fill="url(#nk-chromed)" stroke="${OL}" stroke-width="1.4"/>` +
    `<circle cx="${cx}" cy="${by}" r="32.4" fill="none" stroke="#566066" stroke-width="2.6" stroke-dasharray="1.6 2.1" opacity=".8"/><circle cx="${cx}" cy="${by}" r="30" fill="#0e1011" stroke="${OL}" stroke-width="1.2"/>` +
    `<circle class="nk-ring" cx="${cx}" cy="${by}" r="37.6" fill="none" stroke="#ff5a45" stroke-width="2.4"/>` +
    /* pressed in: the head has gone down the socket, so the socket's far wall shows above it (a dark crescent with
       a lit lower lip) and the near rim catches the light */
    `<g class="nk-sunk"><path d="M${N(cx - 29.96)} ${N(by + 1.6)}A30 30 0 1 1 ${N(cx + 29.96)} ${N(by + 1.6)}A30 30 0 0 0 ${N(cx - 29.96)} ${N(by + 1.6)}Z" fill="url(#nk-sockw)"/>` +
    `<path d="M${N(cx - 27.5)} ${N(by - 8.8)}A30 30 0 0 1 ${N(cx + 27.5)} ${N(by - 8.8)}" fill="none" stroke="#aeb7bc" stroke-width="1" stroke-linecap="round"/>` +
    `<path d="M${N(cx - 21)} ${N(by + 22.2)}A30.6 30.6 0 0 0 ${N(cx + 21)} ${N(by + 22.2)}" fill="none" stroke="#fff" stroke-opacity=".55" stroke-width="1" stroke-linecap="round"/></g>` +
    /* the mushroom button: contact shadow, side wall, domed top with the trefoil. The wall is in two pieces so the
       band above the pressed head can go when the head goes down */
    `<ellipse cx="${cx}" cy="${by + 2.6}" rx="${R + 1.4}" ry="${R - .4}" fill="#000" opacity=".7"/>` +
    `<path d="M${cx - R} ${N(sy)}V${by}A${R} ${R} 0 0 0 ${cx + R} ${by}V${N(sy)}Z" fill="url(#nk-redw)"/><path d="M${cx - R} ${N(sy)}V${by}A${R} ${R} 0 0 0 ${cx + R} ${by}V${N(sy)}" fill="none" stroke="#3d0806" stroke-width="1.4" stroke-linejoin="round"/>` +
    `<path class="nk-wallsh" d="M${cx - R} ${N(sy)}V${by}A${R} ${R} 0 0 0 ${cx + R} ${by}V${N(sy)}Z" fill="#1c0302"/>` +
    `<g class="nk-wallu"><rect x="${cx - R}" y="${N(ty)}" width="${2 * R}" height="${N(sy - ty + .4)}" fill="url(#nk-redw)"/><path d="M${cx - R} ${N(ty)}V${N(sy + .4)}M${cx + R} ${N(ty)}V${N(sy + .4)}" fill="none" stroke="#3d0806" stroke-width="1.4"/></g>` +
    `<path d="M${N(cx - R * .62)} ${N(by + R * .62)}A${R} ${R} 0 0 0 ${N(cx - R * .1)} ${N(by + R * .96)}" fill="none" stroke="#ff9a8a" stroke-width="1.6" stroke-linecap="round" opacity=".55" transform="translate(0 -2.4)"/>` +
    `<g class="nk-btn"><circle cx="${cx}" cy="${N(ty)}" r="${R}" fill="url(#nk-red)" stroke="#5e0d0a" stroke-width="1.5"/>` +
    `<path d="M${N(cx - R * .8)} ${N(ty - R * .3)}A${N(R * .86)} ${N(R * .86)} 0 0 1 ${N(cx + R * .22)} ${N(ty - R * .82)}" fill="none" stroke="#ffb3a6" stroke-width="2.2" stroke-linecap="round" opacity=".9"/>` +
    `<path d="M${N(cx + R * .86)} ${N(ty + R * .2)}A${N(R * .88)} ${N(R * .88)} 0 0 1 ${N(cx + R * .2)} ${N(ty + R * .86)}" fill="none" stroke="#7d1410" stroke-width="2" stroke-linecap="round" opacity=".7"/>` +
    /* the bezel's shadow, falling across the far side of the head once it is below the rim */
    `<path class="nk-bsh" d="M${N(cx - R * .94)} ${N(ty - R * .34)}A${R} ${R} 0 0 1 ${N(cx + R * .94)} ${N(ty - R * .34)}A${N(R * 1.25)} ${N(R * 1.25)} 0 0 0 ${N(cx - R * .94)} ${N(ty - R * .34)}Z" fill="#240403"/>` +
    `<circle cx="${cx}" cy="${N(ty + .9)}" r="18.6" fill="#7d1410"/><circle cx="${cx}" cy="${N(ty)}" r="18" fill="url(#nk-yel)" stroke="${OL}" stroke-width="1.3"/><path d="${trefoilD(cx, ty, 14.2)}" fill="${OL}"/>` +
    `<ellipse cx="${cx - 8.5}" cy="${N(ty - 15)}" rx="9" ry="3.4" fill="#fff" opacity=".4" transform="rotate(-24 ${cx - 8.5} ${N(ty - 15)})"/></g>` +
    /* the cap's shadow on the frame while it is shut */
    `<rect class="nk-capsh" x="${ox + 12}" y="${oy + 80}" width="112" height="92" rx="9" fill="none" stroke="#10140c" stroke-width="3"/>` +
    `</g>`;
}
function asmCap() {
  return `<div class="nk-scene"><div class="nk-obl"><div class="nk-lid"><div class="nk-lidw"><i class="nk-f nk-wt"></i><i class="nk-f nk-wl"></i><i class="nk-f nk-wr"></i><i class="nk-f nk-wb"></i><i class="nk-f nk-ft"></i><i class="nk-hasp"><b></b></i></div></div></div></div>`;
}
function asmTop(ox, oy) {
  const cx = ox + 68, hy = oy + 78, sy = oy + 173.5;
  const knuckle = (x, w) => `<rect x="${N(cx + x)}" y="${N(hy - 4.8)}" width="${w}" height="9.6" rx="4.6" fill="url(#nk-chrome)" stroke="${GUN}" stroke-width="1.2"/><path d="M${N(cx + x + 3.5)} ${N(hy - 2.6)}H${N(cx + x + w - 3.5)}" stroke="#fff" stroke-width="1.1" stroke-linecap="round" opacity=".9"/>`;
  return `<g class="nk-hinge"><rect x="${cx - 37}" y="${N(hy - 12.2)}" width="74" height="9" rx="2.2" fill="#10140c" opacity=".35" transform="translate(0 1.6)"/><rect x="${cx - 37}" y="${N(hy - 12.2)}" width="74" height="9" rx="2.2" fill="url(#nk-chromed)" stroke="${GUN}" stroke-width="1.2"/>` +
    screw(cx - 28, hy - 7.9, 2.1, 30) + screw(cx + 28, hy - 7.9, 2.1, -50) +
    `<circle cx="${cx - 40.5}" cy="${hy}" r="2.4" fill="#8a959b" stroke="${GUN}" stroke-width="1"/><circle cx="${cx + 40.5}" cy="${hy}" r="2.4" fill="#8a959b" stroke="${GUN}" stroke-width="1"/>` +
    knuckle(-38.5, 22) + knuckle(-12.5, 25) + knuckle(16.5, 22) + `</g>` +
    /* the staple, poking through the hasp slot, and the padlock on it */
    `<g transform="translate(${cx} ${N(sy)})"><rect x="-5.6" y="-3.6" width="11.2" height="7.6" rx="3.4" fill="none" stroke="${GUN}" stroke-width="4.4"/><rect x="-5.6" y="-3.6" width="11.2" height="7.6" rx="3.4" fill="none" stroke="#e3e8ec" stroke-width="2"/>` +
    `<g class="nk-lock"><g class="nk-locksway"><g class="nk-shk"><path d="M-8 22V4.5a8 8 0 0 1 16 0V13" fill="none" stroke="${OL}" stroke-width="6.2" stroke-linecap="round"/><path d="M-8 22V4.5a8 8 0 0 1 16 0V13" fill="none" stroke="#dfe5e9" stroke-width="3.3" stroke-linecap="round"/>` +
    `<path d="M-8.9 20V4.5a8.9 8.9 0 0 1 6 -8.4" fill="none" stroke="#fff" stroke-width="1" stroke-linecap="round"/></g>` +
    `<g class="nk-pad"><rect x="-15.5" y="12.6" width="31" height="23" rx="4.6" fill="#10140c" opacity=".35"/><rect x="-15.5" y="10.6" width="31" height="23" rx="4.6" fill="url(#nk-brass)" stroke="${OL}" stroke-width="1.7"/>` +
    `<path d="M-12 14.4H12" stroke="#fff4c4" stroke-width="1.6" stroke-linecap="round"/><path d="M-13.6 28.4H13.6" stroke="#8a6412" stroke-width="1.2" stroke-linecap="round" opacity=".7"/>` +
    `<circle cx="-11.4" cy="22" r="1.1" fill="#8a6412"/><circle cx="11.4" cy="22" r="1.1" fill="#8a6412"/>` +
    `<circle cy="20.4" r="4.6" fill="#b3831a" stroke="${OL}" stroke-width="1"/><circle cy="19.6" r="2.3" fill="${OL}"/><path d="M0 20.5V24.6" stroke="${OL}" stroke-width="2.3" stroke-linecap="round"/></g></g></g></g>`;
}


/* ---------------- the state, in words ---------------- */
function norm(s) {
  s = s || {};
  return { kind:s.kind || "locked-bread", priceBread:s.priceBread != null ? s.priceBread : 8, readyInS:s.readyInS, cooldownS:s.cooldownS, full:s.full || { n:3, max:3 },
    remainingS:s.remainingS, durationS:s.durationS != null ? s.durationS : 30, tier:s.tier != null ? s.tier : 3, name:s.name || "rm -rf /",
    short:s.short || "Deletes everything (not really)", bread:s.bread };
}
/* Fredoka's advance widths (em, weight 600 to 700), so the status window can size its words before they are drawn */
const FWD = { a:.56, b:.56, c:.5, d:.56, e:.54, f:.42, g:.55, h:.56, i:.25, j:.24, k:.51, l:.31, m:.8, n:.57, o:.56, p:.55, q:.55, r:.43, s:.46, t:.43, u:.57, v:.58, w:.75, x:.54, y:.58, z:.55,
  A:.71, B:.62, C:.64, D:.67, E:.61, F:.62, G:.72, H:.66, I:.24, J:.54, K:.6, L:.57, M:.81, N:.68, O:.72, P:.6, Q:.79, R:.61, S:.55, T:.65, U:.69, V:.73, W:.95, X:.69, Y:.64, Z:.6,
  0:.57, 1:.38, 2:.58, 3:.57, 4:.55, 5:.5, 6:.53, 7:.53, 8:.55, 9:.53, " ":.24, ".":.22, ",":.22, "-":.41, "/":.5 };
function fwid(t) { let w = 0; for (const c of String(t)) w += FWD[c] != null ? FWD[c] : .7; return w; }
const VX = 97, VY = 102, VW = 107, VH = 81, VAV = VW - 9.2 - 12, VLOAF = 21;        /* the status window, and the measure its lettering may fill */
/* the price as the counter shows it: "08", or "8.5" for a half loaf */
function drums(p, free) {
  if (free) return "00";
  const r = Math.round(p * 10) / 10;
  return r < 10 && r % 1 ? Math.floor(r) + "." + (Math.round(r * 10) % 10) : ("0" + Math.round(r)).slice(-2);
}
/* ui is the card's own memory (mount only): open = the first tap flipped the cap, fired = the second tap pressed
   the button and the answer is still on its way. kind "open" forces the cap up for a still. */
function view(s, ui) {
  const k = s.kind, p = s.priceBread, P = N(p), tap = k === "unlocked" || k === "free" || k === "open", fired = !!(ui && ui.fired) && k !== "running";
  const on = k === "running" || fired, open = on || k === "open" || (tap && !!(ui && ui.open)), sec = v => Math.max(0, Math.ceil(v || 0));
  const cost = k === "free" ? "free" : P + " bread";
  let main, unit = "", sub = "", loaf = false, tone, say;
  if (k === "running") { main = "ON"; sub = s.remainingS == null ? "until stopped" : sec(s.remainingS) + " s left"; tone = "on"; say = cost + ". On, " + sub; }
  else if (fired) { main = "LAUNCHED"; tone = "on"; say = cost + ". Launched"; }
  else if (open) { main = "LAUNCH"; sub = "press the button"; tone = "armed"; say = cost + ". The cap is open, tap again to launch"; }
  else if (k === "free") { main = "free"; sub = "flip to open"; tone = "go"; say = "free. Padlock open: tap to flip the cap, then tap again to launch"; }
  else if (k === "unlocked") { main = P; unit = "bread"; loaf = true; sub = "flip to open"; tone = "go"; say = P + " bread. Padlock open: tap to flip the cap, then tap again to launch"; }
  else if (k === "cooldown") { main = "cooling"; sub = sec(s.cooldownS) + " s"; tone = "cool"; say = P + " bread, cooling, " + sub + ". Locked"; }
  else if (k === "full") { main = "full"; sub = s.full.n + " of " + s.full.max; tone = "full"; say = P + " bread, full, " + sub + ". Locked"; }
  else if (k === "held" || k === "paused" || k === "offline" || k === "busy") { main = k === "busy" ? "wait" : k; sub = "hold on"; tone = "wait"; say = P + " bread, " + main + ", hold on. Locked"; }
  else { main = P; unit = "bread"; loaf = true; sub = s.readyInS == null ? "too dear" : "ready in " + sec(s.readyInS) + " s"; tone = "poor"; say = P + " bread, " + sub + ". Locked"; }
  /* the pressure needle: loaves in hand, in tenths of the dial */
  const max = p <= 8 ? 10 : Math.ceil(p * 1.25 / 2) * 2;
  let have = s.bread != null ? s.bread : k === "locked-bread" ? (s.readyInS == null ? 0 : p - s.readyInS / 10) : k === "free" ? 0 : p + (on ? max * .13 : max * .05);
  have = Math.max(0, Math.min(max * 1.03, have));
  /* lettering: the headline is 22 units (25 beside the loaf); a long word is first set narrower, then smaller */
  const lim = VAV * .97; let fs = 22, fsu = 14.8, st = 100, fs2 = 14.8, st2 = 88;
  if (loaf) { const q = Math.min(1, (lim - VLOAF - 4) / (fwid(main) * 25 + fwid(unit) * 14.8)); fs = 25 * q; fsu = 14.8 * q; }
  else { if (k === "running") fs = 27; let w = fwid(main) * fs; if (w > lim) { st = 80; w *= .88; } if (w > lim) fs *= lim / w; }
  let w2 = fwid(sub) * fs2 * .93; if (w2 > lim) { st2 = 78; w2 = fwid(sub) * fs2 * .87; } if (w2 > lim) fs2 *= lim / w2;
  const unlocked = tap || on;
  return { cls:"nk-k-" + k + " nk-t-" + tone + (unlocked ? " nk-is-unlocked" : " nk-is-locked") + (open ? " nk-is-open" : "") + (on ? " nk-is-on" : "") + (open && !on ? " nk-is-armed" : "") + (loaf ? " nk-loaf" : ""),
    main, unit, sub, tap, on, loaf, needle:have / max * 10, label:s.name + ": " + say + ".", fs, fsu, st, fs2, st2, pd:drums(p, k === "free") };
}

/* ---------------- the phone card ---------------- */
/* One plate, 358 x 284 units. Left of the seam: what it is and what it costs. Right of the seam: the launch
   station, with its legend on the top rail, above where the raised lid stands. */
const CW = 358, CH = 284, AX = 214, AY = 52;
function render(state) {
  const s = norm(state), v = view(s, null), tierN = Math.max(1, Math.min(3, s.tier | 0)), dur = N(s.durationS) + " s";
  const dfs = dur.length > 4 ? 13.5 : 15.5, dx = 204 - fwid(dur) * dfs - 8.6;
  const plate =
    `<rect x="1.2" y="1.2" width="${CW - 2.4}" height="${CH - 2.4}" rx="13" fill="url(#nk-plate)"/><rect x="1.2" y="1.2" width="${CW - 2.4}" height="${CH - 2.4}" rx="13" fill="url(#nk-brush)"/><rect x="1.2" y="1.2" width="${CW - 2.4}" height="${CH - 2.4}" rx="13" fill="url(#nk-sheen)"/>` +
    /* hazard band along the top edge, painted on the metal */
    `<path d="M1.2 12.6V14.2A13 13 0 0 1 14.2 1.2H${CW - 14.2}A13 13 0 0 1 ${CW - 1.2} 14.2V12.6Z" fill="url(#nk-hzs)"/><path d="M1.2 12.6H${CW - 1.2}" stroke="${OL}" stroke-width="1.8"/><path d="M2 14.2H${CW - 2}" stroke="#fff" stroke-opacity=".4" stroke-width="1"/>` +
    `<rect x="3.6" y="3.6" width="${CW - 7.2}" height="${CH - 7.2}" rx="10.8" fill="none" stroke="url(#nk-bev)" stroke-width="1.4"/>` +
    /* wear: scratches, chipped paint on the band, grime */
    `<g fill="none" stroke-linecap="round"><path d="M112 204l24 -4M152 277l40 -3M228 262l22 -5M312 48l20 -7M306 232l26 -4" stroke="#fff" stroke-opacity=".32" stroke-width=".6"/><path d="M113 205l24 -4M153 278l40 -3M229 263l22 -5M307 233l26 -4" stroke="#1b2014" stroke-opacity=".18" stroke-width=".5"/></g>` +
    `<path d="M40 12.6l3 -3.4l4 1.2l2 2.2ZM172 12.6l2 -2.6l5 .6l1 2ZM301 12.6l4 -4l3 1.6l1 2.4ZM118 1.4l3 2.6l5 -.8l1 -1.8Z" fill="#a9b39d"/>` +
    /* stains running down from the fixings, chips along the edges */
    `<g fill="url(#nk-drip)"><rect x="9.2" y="27" width="2.6" height="15"/><rect x="${CW - 11.8}" y="27" width="2.6" height="13"/></g>` +
    `<path d="M70 ${CH - 1.4}l3 -2.2l6 .4l2 1.8ZM250 ${CH - 1.4}l2 -2.6l4 .6l3 2ZM${CW - 1.4} 150l-2.4 3l.4 6l2 2ZM1.4 120l2.2 2l-.2 5l-2 2Z" fill="#c9d1bd"/>` +
    `<rect x="1.2" y="1.2" width="${CW - 2.4}" height="${CH - 2.4}" rx="13" fill="url(#nk-vig)"/>` +
    `<rect x="1.2" y="1.2" width="${CW - 2.4}" height="${CH - 2.4}" rx="13" fill="none" stroke="#1c210f" stroke-width="2.4"/>` +
    screw(10.5, 23, 3.5, 24) + screw(CW - 10.5, 23, 3.5, -38) + screw(10.5, CH - 10.5, 3.5, 70) + screw(CW - 10.5, CH - 10.5, 3.5, 8) + rivet(209.5, 21, 1.5) + rivet(209.5, CH - 7, 1.5);
  const engraved =
    `<g filter="url(#nk-eng)" fill="${INK}">` +
    /* the top rail: system and tier on the left, the launch legend on the right, one baseline */
    lab(20, 29, "ПЕРИМЕТР", 10.5, { ls:1.5 }) + lab(204, 29, TIER[tierN] || "", 11, { anchor:"end", ls:1.3 }) +
    `<rect x="20" y="33.4" width="184" height="1.3" rx=".6"/>` +
    lab(222, 29, "ПУСК", 16, { len:54, fill:RED }) + lab(338, 29, "LAUNCH", 11, { anchor:"end", len:52 }) +
    `<rect x="222" y="33.4" width="116" height="1.3" rx=".6"/>` +
    /* a stopwatch, in front of the duration */
    `<g transform="translate(${N(dx)} 60.2)" fill="none" stroke="${INK}" stroke-linecap="round" stroke-linejoin="round"><circle r="4.8" stroke-width="1.5"/><path d="M0 -2.6V0L1.9 1.2" stroke-width="1.3"/><path d="M0 -7V-5.2M-1.6 -7.3H1.6" stroke-width="1.4"/></g>` +
    `<rect x="14" y="93" width="190" height="1.3" rx=".6"/>` +
    /* the price counter's label and unit, either side of its window */
    lab(12.6, 196.3, "PRICE", 10.5, { len:34 }) +
    `<g transform="translate(80.7 186.4) scale(.5)" fill="none" stroke="${INK}" stroke-linejoin="round" stroke-linecap="round"><path d="${BREAD_D}" stroke-width="3.2"/><path d="M9 14.5H15" stroke-width="3"/></g>` +
    lab(204, 196.3, "ТАБЛО · STATUS", 10.5, { anchor:"end", len:97 }) +
    lab(138, 271.4, "КЛЮЧ", 10.5, { anchor:"middle", ls:1.2 }) + keyMarks(138, 241) +
    `<rect x="208.9" y="24" width="1.2" height="${CH - 34}" rx=".6"/>` +
    asmMark(AX, AY) + `</g>` +
    /* the large lettering is cut deeper and left a shade lighter, so the dark upper lip of the cut shows */
    `<g filter="url(#nk-eng2)" fill="#3a4230"><text x="13" y="66" font-family="${MONO}" font-weight="700" font-size="31" textLength="${N(Math.min(140, s.name.length * 17.5))}" lengthAdjust="spacingAndGlyphs">${esc(s.name)}</text></g>` +
    `<g filter="url(#nk-eng)" fill="#333a2a"><text class="nk-fred" x="204" y="66" text-anchor="end" font-size="${dfs}" font-weight="700">${esc(dur)}</text>` +
    `<text class="nk-fred nk-short" x="14" y="86" font-size="14" font-weight="500"${s.short.length > 27 ? ` textLength="190" lengthAdjust="spacingAndGlyphs"` : ""}>${esc(s.short)}</text></g>`;
  const lamps = [0, 1, 2].map(i => jewel(117 + i * 11, 25.2, 3.3, i < tierN, i)).join("");
  const dyn = gauge(53, 139, 37, s.priceBread) + vfd(VX, VY, VW, VH, v) + priceWin(50.5, 182.5, v.pd) + keySwitch(138, 241) + beacon(183.5, 251, 1.3) + lamps + asmBase(AX, AY);
  return `<div class="nkc ${v.cls}" role="button" tabindex="0" aria-label="${esc(v.label)}" aria-disabled="${v.tap ? "false" : "true"}" style="--nk-b:${N(v.needle)}">` +
    `<div class="nkc-in" style="--ox:${AX};--oy:${AY}">` +
    `<svg class="nkc-l nkc-plate" viewBox="0 0 ${CW} ${CH}" aria-hidden="true">${DEFS}${plate}${engraved}${placard(14, 212, 96, 48, false, .57)}</svg>` +
    `<svg class="nkc-l nkc-dyn" viewBox="0 0 ${CW} ${CH}" aria-hidden="true">${dyn}</svg>` + asmCap() +
    `<svg class="nkc-l nkc-top" viewBox="0 0 ${CW} ${CH}" aria-hidden="true">${asmTop(AX, AY)}</svg>` +
    `</div></div>`;
}
const STATE_CLS = /^nk-(k-|t-|is-|loaf$)/;
/* If the page's font turns out wider than Fredoka (a fallback), the words are measured and brought back inside the glass */
function fitWords(card, v) {
  const m = card.querySelector(".nk-vm"), sb = card.querySelector(".nk-vs"), u = card.querySelector(".nk-vu");
  if (!m || !m.getComputedTextLength) return;
  const lm = m.getComputedTextLength(), am = VAV - (v.loaf ? VLOAF : 0);
  if (lm > am) { const q = am / lm * .98; m.style.fontSize = N(v.fs * q) + "px"; if (u) u.style.fontSize = N(v.fsu * q) + "px"; }
  const ls = sb ? sb.getComputedTextLength() : 0;
  if (ls > VAV) sb.style.fontSize = N(v.fs2 * VAV / ls * .98) + "px";
}
function patch(card, v, force) {
  const key = [v.cls, v.main, v.unit, v.sub, N(v.needle), v.label, v.pd].join("|");
  if (card._nk === key && !force) return;
  card._nk = key;
  const keep = card.className.split(/\s+/).filter(c => c && !STATE_CLS.test(c));
  card.className = keep.concat(v.cls.split(" ")).join(" ");
  card.setAttribute("aria-label", v.label); card.setAttribute("aria-disabled", v.tap ? "false" : "true");
  card.style.setProperty("--nk-b", N(v.needle));
  const set = (e, t) => { if (e && e.textContent !== t) e.textContent = t; }, q = sel => card.querySelector(sel);
  set(q(".nk-vn"), v.main); set(q(".nk-vu"), v.unit); set(q(".nk-vs"), v.sub);
  const m = q(".nk-vm"), u = q(".nk-vu"), sb = q(".nk-vs");
  if (m) { m.style.fontSize = N(v.fs) + "px"; m.style.fontStretch = v.st + "%"; } if (u) u.style.fontSize = N(v.fsu) + "px";
  if (sb) { sb.style.fontSize = N(v.fs2) + "px"; sb.style.fontStretch = v.st2 + "%"; }
  const pd = card.querySelectorAll(".nk-pd"), dot = q(".nk-pdot");
  if (pd.length === 2) { set(pd[0], v.pd[0]); set(pd[1], v.pd[v.pd.length - 1]); }
  if (dot) { if (v.pd.length === 3) dot.removeAttribute("display"); else dot.setAttribute("display", "none"); }
  fitWords(card, v);
}
function mount(el, getState, onBuy) {
  let card = el.classList && el.classList.contains("nkc") ? el : el.querySelector(".nkc");
  if (!card) { el.innerHTML = render(getState()); card = el.querySelector(".nkc"); }
  const ui = { open:false, fired:false }; let openT = 0, fireT = 0, ratT = 0, dead = false;
  let fit = null;
  if (!(root.CSS && CSS.supports && CSS.supports("width", "1cqw"))) {          /* no container units: size --u by hand */
    const inn = card.querySelector(".nkc-in"); fit = () => inn.style.setProperty("--u", card.clientWidth / CW + "px");
    fit(); root.addEventListener("resize", fit);
  }
  function sync(force) {
    const s = norm(getState());
    if (s.kind === "running") { ui.fired = false; ui.open = false; clearTimeout(fireT); }            /* the room confirmed it */
    else if (s.kind !== "unlocked" && s.kind !== "free" && s.kind !== "open" && !ui.fired) ui.open = false;
    patch(card, view(s, ui), force === true);
  }
  function tap() {
    const s = norm(getState()), v = view(s, ui);
    if (s.kind === "running" || ui.fired) return;
    if (!v.tap) {                                                                                     /* locked: the padlock rattles on its staple */
      card.classList.remove("nk-rattle"); void card.offsetWidth; card.classList.add("nk-rattle");
      clearTimeout(ratT); ratT = setTimeout(() => card.classList.remove("nk-rattle"), 560); return;
    }
    if (!ui.open && s.kind !== "open") {                                                              /* first tap: the cap flips up; about 4 s of hesitation shuts it */
      ui.open = true; clearTimeout(openT); openT = setTimeout(() => { if (!ui.fired) { ui.open = false; sync(); } }, 4000); sync(); return;
    }
    ui.fired = true; clearTimeout(openT);                                                             /* second tap: the button goes in at once, and stays in until the room answers */
    clearTimeout(fireT); fireT = setTimeout(() => { ui.fired = false; ui.open = false; sync(); }, 2600);
    sync(); if (onBuy) onBuy();
  }
  /* Enter or Space, once per press: a held key must not open the cap and then launch on its own repeat */
  const onKey = e => { if (e.key !== "Enter" && e.key !== " ") return; e.preventDefault(); if (e.repeat) return; tap(); };
  card.addEventListener("click", tap); card.addEventListener("keydown", onKey);
  const iv = setInterval(sync, 250); sync(true);
  if (root.document && document.fonts && document.fonts.ready) document.fonts.ready.then(() => { if (!dead) sync(true); });
  return { el:card, update:sync, destroy() { dead = true; clearInterval(iv); clearTimeout(openT); clearTimeout(fireT); clearTimeout(ratT); card.removeEventListener("click", tap); card.removeEventListener("keydown", onKey); if (fit) root.removeEventListener("resize", fit); } };
}

/* ---------------- the board's doomsday block ---------------- */
/* A mushroom cloud made of rubber ducks: the board's joke, kept. It rises behind the countdown window. */
function duckCloud() {
  const DO = "#2a2450", sk = w => `stroke="${DO}" stroke-width="${w}" stroke-linejoin="round" stroke-linecap="round"`;
  const rub = (x, y, s, r, i) => `<g class="nkb-cd" style="--i:${i}"><g transform="translate(${x} ${y}) rotate(${r}) scale(${s})"><path d="M-9 4C-13 4 -15 -1 -11 -4C-7 -6 -4 -3 -3 -1C-1 -1 1 -2 1 -6C1 -12 13 -12 13 -5C13 -2 11 0 9 1C11 6 7 10 0 10C-5 10 -9 8 -9 4Z" fill="#ffd42a" ${sk(1.5)}/>` +
    `<path d="M-6.5 3.5C-4 6 1 6 3.5 3" fill="none" stroke="#e0a400" stroke-width="1.3" stroke-linecap="round"/><path d="M12 -6.5L17.5 -5L12.5 -2.5Z" fill="#ff7a2e" ${sk(1.2)}/><circle cx="8" cy="-7" r="1.5" fill="${DO}"/><circle cx="8.5" cy="-7.5" r=".5" fill="#fff"/></g></g>`;
  const cap = [[150,74,2.1,-8],[108,92,1.8,10],[194,90,1.9,-14],[76,118,1.7,-6],[226,116,1.7,8],[128,124,2,4],[176,126,2,-10],[150,104,2.2,6],[100,148,1.6,12],[204,148,1.6,-12],[56,146,1.4,-16],[246,144,1.4,14],[152,150,1.8,0],[124,60,1.5,12],[180,58,1.5,-10],[88,84,1.3,-20],[216,82,1.3,18]];
  const stem = [[150,186,1.7,6],[140,214,1.5,-10],[160,240,1.5,10],[146,266,1.6,-4],[156,292,1.5,8],[136,300,1.3,-14],[168,304,1.3,14]];
  const foot = [[84,330,1.4,-8],[112,322,1.5,6],[190,322,1.5,-6],[218,330,1.4,10],[150,326,1.7,0],[56,338,1.1,-14],[246,338,1.1,12]];
  let i = 0;
  return `<svg class="nkb-cloud" viewBox="0 0 300 350" aria-hidden="true">` +
    `<path d="M150 22C196 16 244 44 262 86C290 96 296 140 268 156C240 176 196 172 180 160C176 200 172 262 190 312C204 322 226 322 250 334C200 346 100 346 50 334C74 322 96 322 110 312C128 262 124 200 120 160C104 172 60 176 32 156C4 140 10 96 38 86C56 44 104 16 150 22Z" fill="#ffb48a" stroke="#e8794f" stroke-width="3" stroke-linejoin="round"/>` +
    `<path d="M150 40C186 36 222 56 238 88C258 96 264 124 246 138C226 150 192 148 176 138C160 148 140 148 124 138C108 148 74 150 54 138C36 124 42 96 62 88C78 56 114 36 150 40Z" fill="#ffd2b0"/>` +
    `<path d="M112 196C128 204 172 204 188 196" fill="none" stroke="#e8794f" stroke-width="3" stroke-linecap="round" opacity=".7"/><path d="M96 180C120 194 180 194 204 180C214 186 206 200 150 202C94 200 86 186 96 180Z" fill="#ffc7a2" stroke="#e8794f" stroke-width="2.4" stroke-linejoin="round"/>` +
    `<g>${cap.map(c => rub(c[0], c[1], c[2], c[3], i++)).join("")}</g><g>${stem.map(c => rub(c[0], c[1], c[2], c[3], i++)).join("")}</g><g>${foot.map(c => rub(c[0], c[1], c[2], c[3], i++)).join("")}</g>` +
    `<g class="nkb-cup">${rub(60, 60, 1.1, -20, 3)}${rub(250, 50, 1, 16, 7)}${rub(150, 6, 1.2, 4, 11)}</g></svg>`;
}
/* The instrument cluster's own grid, in units: it is as tall as the block, so a unit is the block height / 232.
   The launch station stands at the left with its lid up (the lid's top edge rises a few px into the header gap);
   the launch legend is cut into the plate beside it, where the lid never comes. */
const BW = 310, BH = 232, BOX = 2, BOY = 8;
function boardParts(o) {
  const dur = o.durationS != null ? o.durationS : 30, endless = o.remainingS == null;
  const left = endless ? null : Math.max(0, Math.ceil(o.remainingS)), frac = endless ? 1 : Math.max(0, Math.min(1, o.remainingS / (dur || 1)));
  return { left, frac, endless };
}
const numHtml = p => p.endless ? "until stopped" : `<em>${p.left}</em><span>s</span>`;
function renderBoard(o) {
  o = o || {};
  const name = o.name || "rm -rf /", p = boardParts(o), n = Array.from(name).length;
  /* a long name is first set smaller, and only then squeezed */
  const nfs = Math.max(46, Math.min(88, 500 / (n * .602))), nlen = Math.min(500, n * nfs * .602);
  const eng = `<g filter="url(#nk-eng)" fill="${INK}">` +
    lab(150, 51, "ПУСК", 24, { len:80, fill:RED }) + `<g class="nkb-cap">` + lab(150, 69, "LAUNCH", 13.5, { len:80 }) + `</g>` +
    `<path d="M230 78.5H153.5M161 73.5l-7.5 5l7.5 5" fill="none" stroke="${INK}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>` +
    `<g class="nkb-cap">` + lab(277, 107, "ВЗВОД", 13, { anchor:"middle", len:54 }) + `</g>` + keyMarks(277, 151) + `</g>`;
  const dyn = gauge(198, 168, 46, 8) + toggle(262, 73, true) + toggle(292, 73, true) + keySwitch(277, 151) + beacon(277, 210, 1.35) +
    [0, 1, 2].map(i => jewel(161 + i * 16, 100, 4.6, true, i)).join("") + asmBase(BOX, BOY);
  return `<div class="nkb nk-is-unlocked nk-is-open nk-is-on${o.enter ? " nkb-enter" : ""}" style="--nk-b:9.5;--nkb-frac:${N(p.frac)}">` + duckCloud() +
    `<div class="nkb-plate"><i class="nkb-band"></i>` + [["l","t",20],["r","t",-34],["l","b",64],["r","b",12]].map(c => `<svg class="nkb-screw nkb-s${c[0]} nkb-s${c[1]}" viewBox="-8 -8 16 16" aria-hidden="true">${screw(0, 0, 5, c[2])}</svg>`).join("") + `</div>` +
    `<div class="nkb-clu" style="--ox:${BOX};--oy:${BOY}"><svg class="nkb-l" viewBox="0 0 ${BW} ${BH}" aria-hidden="true">${DEFS}${eng}${dyn}</svg>` + asmCap() + `<svg class="nkb-l" viewBox="0 0 ${BW} ${BH}" aria-hidden="true">${asmTop(BOX, BOY)}</svg></div>` +
    `<div class="nkb-txt"><div class="nkb-tags"><svg class="nkb-plac" viewBox="0 0 196 74" aria-hidden="true">${placard(1, 1, 194, 70, true, .56)}</svg>` +
    `<svg class="nkb-sys" viewBox="0 0 250 74" aria-hidden="true"><g filter="url(#nk-eng)" fill="${INK}">${lab(2, 34, "ПЕРИМЕТР", 30, { len:246 })}<rect x="2" y="42" width="246" height="2"/>${lab(2, 66, "DEAD HAND · 15Э601", 19, { len:246 })}</g></svg></div>` +
    `<svg class="nkb-name" viewBox="0 0 520 100" preserveAspectRatio="xMinYMid meet" role="img" aria-label="${esc(name)}"><g filter="url(#nk-eng2)" fill="#333a2a"><text x="2" y="${N(50 + nfs * .318)}" font-family="${MONO}" font-weight="700" font-size="${N(nfs)}" textLength="${N(nlen)}" lengthAdjust="spacingAndGlyphs">${esc(name)}</text></g></svg>` +
    `<div class="nkb-by">by <b>${esc(o.by || "")}</b></div><div class="nkb-thread"><i></i></div></div>` +
    `<div class="nkb-disp"><i class="nkb-glare"></i><small>T MINUS</small><b class="nkb-num${p.endless ? " nkb-endless" : ""}">${numHtml(p)}</b></div>` +
    `</div>`;
}
/* Patches a rendered block. Pass remainingS to move the seconds and the thread: a number counts down, null switches
   the window to "until stopped" (and back). Leave remainingS out to change only the by-line. */
function updateBoard(el, o) {
  const b = el.classList && el.classList.contains("nkb") ? el : el.querySelector(".nkb"); if (!b) return;
  o = o || {};
  const p = boardParts(o), num = b.querySelector(".nkb-num"), timed = "remainingS" in o;
  if (timed) b.style.setProperty("--nkb-frac", N(p.frac));
  if (num && timed) {
    if (num.classList.contains("nkb-endless") !== p.endless) { num.classList.toggle("nkb-endless", p.endless); num.innerHTML = numHtml(p); }
    else if (!p.endless) { const em = num.querySelector("em"); if (em && em.textContent !== String(p.left)) em.textContent = p.left; }
  }
  if (o.by != null) { const by = b.querySelector(".nkb-by b"); if (by && by.textContent !== o.by) by.textContent = o.by; }
}

/* ---------------- CSS ---------------- */
const FONT = `"Fredoka", system-ui, "Segoe UI", Roboto, "Helvetica Neue", Arial, "Noto Sans", "DejaVu Sans", sans-serif`;
/* shared by the card and the board block: the moving parts. --nk-clk seeks every loop (stills). */
const partsCss = `
.nk-fred, .nk-vm, .nk-vs { font-family:${FONT}; } .nk-short { font-stretch:90%; }
/* the lid: a clear box turning on its hinge. Oblique drafting view (depth goes up the screen) plus a little perspective */
.nk-scene { position:absolute; left:calc(var(--u) * (var(--ox) + 14)); top:calc(var(--u) * (var(--oy) + 78)); width:calc(var(--u) * 108); height:calc(var(--u) * 88); perspective:calc(var(--u) * 560); perspective-origin:50% 30%; pointer-events:none; }
.nk-obl { position:absolute; left:0; top:0; width:100%; height:100%; transform-style:preserve-3d; transform:matrix3d(1,0,0,0, 0,1,0,0, 0,-.4,1,0, 0,0,0,1); }
.nk-lid, .nk-lidw { position:absolute; left:0; top:0; width:100%; height:100%; transform-style:preserve-3d; transform-origin:50% 0; }
.nk-lid { transition:transform .24s cubic-bezier(.5, 0, .9, .5); }
.nk-is-open .nk-lid { transform:rotateX(103deg); transition:transform .7s cubic-bezier(.28, 1.36, .5, 1); }                /* overshoots a little, then settles: a sprung hinge */
.nk-is-open .nk-lidw { animation:nk-lid 4.6s ease-in-out calc(var(--nk-clk, 0s) - 1.2s) infinite alternate; }
@keyframes nk-lid { from { transform:rotateX(-1.6deg); } to { transform:rotateX(1.8deg); } }
.nk-t-go:not(.nk-is-open) .nk-lidw { animation:nk-nudge 3.4s ease-in-out calc(var(--nk-clk, 0s) - .2s) infinite; }                   /* unlocked: the cap lifts a finger's width, asking to be flipped */
@keyframes nk-nudge { 0%, 58%, 100% { transform:rotateX(0deg); } 72% { transform:rotateX(7deg); } 82% { transform:rotateX(1.5deg); } 90% { transform:rotateX(4deg); } }
.nk-f, .nk-hasp { position:absolute; display:block; box-sizing:border-box; }
.nk-f { border:calc(var(--u) * 1.5) solid rgba(255,255,255,.94); outline:calc(var(--u) * .9) solid rgba(28,58,82,.6); }
.nk-ft { left:0; top:0; width:100%; height:100%; transform:translateZ(calc(var(--u) * 23)); border-radius:calc(var(--u) * 9); border-width:calc(var(--u) * 2);
  background:linear-gradient(118deg, rgba(255,255,255,.6) 0 9%, rgba(196,232,255,.16) 9% 19%, rgba(255,255,255,.34) 19% 24%, rgba(196,232,255,.1) 24% 78%, rgba(255,255,255,.2) 78% 100%);
  box-shadow:inset 0 0 0 calc(var(--u) * 1.2) rgba(64,134,184,.6), inset 0 0 calc(var(--u) * 12) rgba(150,210,245,.4); }
.nk-ft::before { content:""; position:absolute; left:calc(var(--u) * 7); right:calc(var(--u) * 7); top:calc(var(--u) * 7); bottom:calc(var(--u) * 7); border:calc(var(--u) * 1.2) solid rgba(255,255,255,.62); border-radius:calc(var(--u) * 4);
  box-shadow:0 0 0 calc(var(--u) * .7) rgba(64,134,184,.35); }
.nk-ft::after { content:""; position:absolute; right:calc(var(--u) * 12); bottom:calc(var(--u) * 11); width:calc(var(--u) * 30); height:calc(var(--u) * 2.4); border-radius:calc(var(--u) * 2); background:linear-gradient(90deg, rgba(255,255,255,0), rgba(255,255,255,.75) 40%, rgba(255,255,255,.75) 80%, rgba(255,255,255,0)); }
.nk-wb, .nk-wt { left:calc(var(--u) * 5); right:calc(var(--u) * 5); height:calc(var(--u) * 23); }
.nk-wl, .nk-wr { top:calc(var(--u) * 5); bottom:calc(var(--u) * 5); width:calc(var(--u) * 23); }
.nk-wt, .nk-wl, .nk-wr { outline:none; border-color:rgba(255,255,255,.55); }
.nk-wb { bottom:0; transform-origin:50% 100%; transform:rotateX(-90deg); background:linear-gradient(0deg, rgba(255,255,255,.82), rgba(176,222,250,.42) 55%, rgba(255,255,255,.55)); }
.nk-wt { top:0; transform-origin:50% 0; transform:rotateX(90deg); background:linear-gradient(180deg, rgba(120,180,220,.34), rgba(196,232,255,.2)); }
.nk-wl { left:0; transform-origin:0 50%; transform:rotateY(-90deg); background:linear-gradient(90deg, rgba(120,180,220,.4), rgba(214,240,255,.3)); }
.nk-wr { right:0; transform-origin:100% 50%; transform:rotateY(90deg); background:linear-gradient(270deg, rgba(120,180,220,.4), rgba(214,240,255,.3)); }
.nk-hasp { left:calc(50% - var(--u) * 10); top:100%; width:calc(var(--u) * 20); height:calc(var(--u) * 14); border:calc(var(--u) * 1.3) solid #2b3035; border-top-width:calc(var(--u) * .6); border-radius:0 0 calc(var(--u) * 6) calc(var(--u) * 6);
  background:linear-gradient(180deg, #f6f8f9, #c6cdd1 45%, #8a959b); }
.nk-hasp b { position:absolute; left:50%; top:46%; width:calc(var(--u) * 12.4); height:calc(var(--u) * 7.6); transform:translate(-50%, -50%); border-radius:calc(var(--u) * 3.8); background:#23282b; }
.nk-lidsh { opacity:0; transition:opacity .25s; } .nk-is-open .nk-lidsh { opacity:.1; }
.nk-capsh { opacity:.34; transition:opacity .2s; } .nk-is-open .nk-capsh { opacity:0; }
.nk-chev { transition:opacity .2s; } .nk-is-open .nk-chev { opacity:0; }                                                    /* the lift chevrons go out once the lid is up */
/* button. Pressed, the head goes 6 units down its socket and is seen a little more from above: a band of wall still
   shows under it, the socket's far wall shows over it, and the bezel's shadow lies across its far side */
.nk-btn { transform-box:fill-box; transform-origin:50% 50%; transition:transform .1s ease-out; } .nk-is-on .nk-btn { transform:translateY(6.1px) scaleY(.87); }
.nk-sunk, .nk-bsh, .nk-wallsh { opacity:0; transition:opacity .12s; } .nk-is-on .nk-sunk { opacity:1; } .nk-is-on .nk-bsh { opacity:.4; } .nk-is-on .nk-wallsh { opacity:.3; }
.nk-wallu { transition:opacity .08s; } .nk-is-on .nk-wallu { opacity:0; }
.nk-ring { opacity:0; } .nk-is-armed .nk-ring { animation:nk-ring 2.6s ease-in-out var(--nk-clk, 0s) infinite alternate; }
@keyframes nk-ring { from { opacity:.12; } to { opacity:.7; } }
/* padlock: shut by default. Unlocked, the shackle has popped and the body hangs askew off one leg, swaying */
.nk-lock, .nk-pad { transition:transform .3s cubic-bezier(.3, 1.9, .5, 1); } .nk-pad { transform-origin:-8px 11px; }
.nk-is-unlocked .nk-lock { transform:rotate(-8deg); } .nk-is-unlocked .nk-pad { transform:translateY(4.5px) rotate(26deg); }
.nk-is-unlocked .nk-locksway { animation:nk-sway 3.1s ease-in-out calc(var(--nk-clk, 0s) - .8s) infinite alternate; }
@keyframes nk-sway { from { transform:rotate(-3.5deg); } to { transform:rotate(4.5deg); } }
.nk-rattle .nk-lock { animation:nk-rattle .52s ease-in-out; }
@keyframes nk-rattle { 0%, 100% { transform:rotate(0deg); } 18% { transform:rotate(-12deg); } 40% { transform:rotate(10deg); } 62% { transform:rotate(-6deg); } 82% { transform:rotate(3deg); } }
/* key: flat to the viewer when off. Turned, the first drawing narrows and gives way to the second (the bow seen
   at an angle), and the keyway's red dot comes round to the red pip */
.nk-key { transition:transform .3s cubic-bezier(.3, 1.3, .5, 1), opacity .1s linear .1s; } .nk-keyway { transform:rotate(-142deg); transition:transform .34s cubic-bezier(.3, 1.4, .5, 1); }
.nk-keyb { opacity:0; transform:scaleX(1.8); }
.nk-is-open .nk-keya { opacity:0; transform:scaleX(.55); } .nk-is-open .nk-keyb { opacity:1; transform:scaleX(1); } .nk-is-open .nk-keyway { transform:rotate(-52deg); }
/* gauge: the pose is data, the twitch is idle */
.nk-ndl { transform:rotate(calc(-120deg + var(--nk-b, 0) * 24deg)); transition:transform .7s cubic-bezier(.3, 1.5, .5, 1); }
.nk-ndlw { animation:nk-twitch 5.3s ease-in-out calc(var(--nk-clk, 0s) - 1.7s) infinite; }
.nk-is-on .nk-ndlw { animation:nk-hot 1.9s ease-in-out var(--nk-clk, 0s) infinite alternate; }
@keyframes nk-twitch { 0%, 100% { transform:rotate(-.8deg); } 22% { transform:rotate(1.1deg); } 31% { transform:rotate(-.3deg); } 58% { transform:rotate(.9deg); } 64% { transform:rotate(2.6deg); } 71% { transform:rotate(.2deg); } }
@keyframes nk-hot { from { transform:rotate(-2.4deg); } to { transform:rotate(2.8deg); } }
/* beacon: a reflector turning behind the lens. A slow sweep, never a blink */
.nk-sweep { animation:nk-sweep 5.2s linear calc(var(--nk-clk, 0s) - 2.2s) infinite; } .nk-is-open .nk-sweep { animation-duration:3.4s; }
@keyframes nk-sweep { from { transform:translateX(-21px); } to { transform:translateX(21px); } }
/* lamps breathe */
.nk-halo { animation:nk-breathe 3.6s ease-in-out calc(var(--nk-clk, 0s) - var(--i, 0) * 1.1s) infinite alternate; }
@keyframes nk-breathe { from { opacity:.25; } to { opacity:.95; } }
/* the display. Font sizes are set inline by the script, per word */
.nk-vfd { color:#ffc94d; }
.nk-vm { font-weight:700; font-size:22px; fill:currentColor; paint-order:stroke; stroke:currentColor; stroke-opacity:.2; stroke-width:3.4px; stroke-linejoin:round; font-variant-numeric:tabular-nums; }
.nk-vs { font-weight:600; font-size:14.8px; font-stretch:88%; fill:#bff3e4; paint-order:stroke; stroke:#bff3e4; stroke-opacity:.16; stroke-width:2.6px; stroke-linejoin:round; font-variant-numeric:tabular-nums; }
.nk-vu { font-size:14.8px; font-weight:600; }
.nk-vloaf { display:none; } .nk-loaf .nk-vloaf { display:inline; } .nk-loaf .nk-vm { transform:translateX(21px); }
.nk-t-go .nk-vs { fill:#ffe14a; stroke:#ffe14a; animation:nk-hint 2.6s ease-in-out var(--nk-clk, 0s) infinite alternate; }
@keyframes nk-hint { from { opacity:.82; } to { opacity:1; } }
.nk-t-armed .nk-vfd { color:#ff8a70; } .nk-t-armed .nk-vs { fill:#fff1d6; stroke:#fff1d6; }
.nk-t-on .nk-vfd { color:#8ff0d2; } .nk-t-cool .nk-vfd { color:#b7dbff; } .nk-t-full .nk-vfd { color:#d2c5ff; } .nk-t-wait .nk-vfd { color:#d9dfe6; } .nk-t-go.nk-k-free .nk-vfd { color:#8ff0d2; }
.nk-tick rect { fill:currentColor; opacity:.18; animation:nk-tick 3.2s ease-in-out calc(var(--nk-clk, 0s) - var(--i) * .8s) infinite; }
@keyframes nk-tick { 0%, 60%, 100% { opacity:.18; } 20% { opacity:.95; } }
.nk-fuse { display:none; fill:currentColor; transform-box:fill-box; transform-origin:0 50%; }
.nk-is-armed .nk-fuse { display:inline; animation:nk-fuse 4s linear forwards; } .nk-is-armed .nk-tick { display:none; }
@keyframes nk-fuse { to { transform:scaleX(0); } }
`;
const css = `
/* ---- rm -rf /: the launch plate. One metal panel; the whole card is the tap target ---- */
.nkc, .nkc *, .nkc *::before, .nkc *::after { box-sizing:border-box; }
.nkc { position:relative; display:block; width:100%; aspect-ratio:${CW} / ${CH}; container-type:inline-size; cursor:pointer; outline:none; font-family:${FONT};
  -webkit-tap-highlight-color:transparent; -webkit-user-select:none; user-select:none; touch-action:manipulation; }
.nkc[aria-disabled="true"] { cursor:default; }
.nkc-in { position:absolute; left:0; top:0; width:100%; height:100%; --u:1px; border-radius:calc(var(--u) * 14); box-shadow:0 calc(var(--u) * 3) 0 #171b0c, 0 calc(var(--u) * 9) calc(var(--u) * 18) rgba(8,12,40,.38);
  transform-origin:50% 100%; transition:transform .3s cubic-bezier(.3, 1.8, .5, 1); }
@supports (width:1cqw) { .nkc-in { --u:calc(100cqw / ${CW}); } }
.nkc:active .nkc-in { transform:scale(1.01, .98); transition-duration:.07s; }
.nkc:focus-visible .nkc-in { outline:3px solid #f8b840; outline-offset:3px; }
.nkc-l { position:absolute; left:0; top:0; width:100%; height:100%; display:block; overflow:visible; pointer-events:none; }
.nkc-plate { will-change:transform; }
${partsCss}
.nk-still, .nk-still * , .nk-still *::before, .nk-still *::after { animation-play-state:paused !important; }
@media (prefers-reduced-motion: reduce) { .nkc, .nkc *, .nkc *::before, .nkc *::after { animation:none !important; transition:none !important; } }
`;
const boardCss = `
/* ---- the board's doomsday block: the same plate at projector size, always running ----
   .nkb is 292 px tall. Add .nkb-tight for the board's dense layout (236 px, everything to scale) and .nkb-xd for
   its extra-dense one (190 px: the placards and the T MINUS caption go, the name, by-line and seconds stay large). */
.nkb, .nkb *, .nkb *::before, .nkb *::after { box-sizing:border-box; }
.nkb small, .nkb b, .nkb em { margin:0; padding:0; }
.nkb { --bu:1px; --bh:292; --pt:18; --pb:8; position:relative; flex:none; height:calc(var(--bu) * var(--bh)); display:grid; grid-template-columns:auto minmax(0, 1fr) calc(var(--bu) * 250); column-gap:calc(var(--bu) * 24); align-items:center;
  padding:calc(var(--bu) * var(--pt)) calc(var(--bu) * 22) calc(var(--bu) * var(--pb)) calc(var(--bu) * 20); font-family:${FONT}; color:${INK}; }
.nkb-plate { position:absolute; left:0; top:0; right:0; bottom:0; border:calc(var(--bu) * 4) solid #1c210f; border-radius:calc(var(--bu) * 26); overflow:hidden;
  background:linear-gradient(112deg, rgba(255,255,255,0) 8%, rgba(255,255,255,.2) 17%, rgba(255,255,255,.02) 24%, rgba(255,255,255,.12) 44%, rgba(255,255,255,0) 56%),
    repeating-linear-gradient(0deg, rgba(255,255,255,.07) 0 1px, rgba(27,32,20,.05) 1px 2px, rgba(255,255,255,0) 2px 4px), linear-gradient(#bcc5b0, #a9b39d 50%, #98a38c);
  box-shadow:0 calc(var(--bu) * 5) 0 #171b0c, 0 calc(var(--bu) * 14) calc(var(--bu) * 26) rgba(8,12,40,.4); }
.nkb-plate::after { content:""; position:absolute; left:calc(var(--bu) * 3); top:calc(var(--bu) * 17); right:calc(var(--bu) * 3); bottom:calc(var(--bu) * 3); border-radius:calc(var(--bu) * 4) calc(var(--bu) * 4) calc(var(--bu) * 18) calc(var(--bu) * 18);
  box-shadow:inset 0 calc(var(--bu) * 2) 0 rgba(255,255,255,.5), inset 0 calc(var(--bu) * -3) 0 rgba(16,20,12,.22), inset calc(var(--bu) * 2) 0 0 rgba(255,255,255,.25), inset calc(var(--bu) * -2) 0 0 rgba(16,20,12,.12); }
.nkb-band { position:absolute; left:0; right:0; top:0; height:calc(var(--bu) * 14); background:repeating-linear-gradient(-45deg, #f7c61d 0 calc(var(--bu) * 16), #17170f calc(var(--bu) * 16) calc(var(--bu) * 32)); border-bottom:calc(var(--bu) * 3) solid #17170f; }
.nkb-screw { position:absolute; width:calc(var(--bu) * 22); height:calc(var(--bu) * 22); }
.nkb-sl { left:calc(var(--bu) * 3); } .nkb-sr { right:calc(var(--bu) * 3); } .nkb-st { top:calc(var(--bu) * 20); } .nkb-sb { bottom:calc(var(--bu) * 3); }
/* the cluster fills the block's height (it cancels the block's padding), so its units map straight onto the block */
.nkb-clu { position:relative; z-index:2; --u:calc(var(--bu) * var(--bh) / ${BH}); width:calc(var(--u) * ${BW}); height:calc(var(--u) * ${BH}); align-self:start; margin-top:calc(var(--bu) * var(--pt) * -1); margin-bottom:calc(var(--bu) * var(--pb) * -1); }
.nkb-l { position:absolute; left:0; top:0; width:100%; height:100%; display:block; overflow:visible; }
.nkb-clu::after { content:""; position:absolute; right:calc(var(--bu) * -13); top:16%; bottom:8%; width:calc(var(--bu) * 2); border-radius:calc(var(--bu) * 1); background:#1f2418; box-shadow:calc(var(--bu) * 1.5) 0 0 rgba(255,255,255,.55); }
/* on the board the padlock is always open: it hangs a little further round, clear of the plate's lower rim */
.nkb.nk-is-unlocked .nk-lock { transform:rotate(-25deg); } .nkb.nk-is-unlocked .nk-pad { transform:translateY(4.5px) rotate(19deg); }
.nkb-txt { position:relative; z-index:2; min-width:0; align-self:center; padding-top:calc(var(--bu) * 4); }
.nkb-tags { display:flex; gap:calc(var(--bu) * 14); align-items:center; } .nkb-tags svg { display:block; height:calc(var(--bu) * 66); width:auto; flex:none; overflow:visible; }
.nkb-name { display:block; width:100%; height:calc(var(--bu) * 94); margin-top:calc(var(--bu) * 1); overflow:visible; }
.nkb-by { font-size:calc(var(--bu) * 40); line-height:1.1; font-weight:500; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; color:#2c3223; text-shadow:0 calc(var(--bu) * 1.6) 0 rgba(255,255,255,.55); }
.nkb-by b { font-weight:700; color:#14180e; }
/* the countdown tape: a slot milled in the plate, a hazard tape that is drawn out of it as time runs down */
.nkb-thread { position:relative; height:calc(var(--bu) * 18); margin-top:calc(var(--bu) * 7); border-radius:calc(var(--bu) * 9); background:#1b1f14; box-shadow:inset 0 calc(var(--bu) * 3) 0 rgba(0,0,0,.6), 0 calc(var(--bu) * 2) 0 rgba(255,255,255,.55); overflow:hidden; }
.nkb-thread i { position:absolute; left:calc(var(--bu) * 3); top:calc(var(--bu) * 4); bottom:calc(var(--bu) * 3); width:calc((100% - var(--bu) * 6) * var(--nkb-frac, 1)); min-width:calc(var(--bu) * 10); border-radius:calc(var(--bu) * 6);
  background:repeating-linear-gradient(115deg, #f7c61d 0 calc(var(--bu) * 12), #c8281e calc(var(--bu) * 12) calc(var(--bu) * 17)); box-shadow:inset 0 calc(var(--bu) * -3) 0 rgba(0,0,0,.2); transition:width .3s linear; }
/* T MINUS: a deep window with a chrome lip */
.nkb-disp { position:relative; z-index:3; align-self:end; margin-bottom:calc(var(--bu) * 12); padding:calc(var(--bu) * 8) calc(var(--bu) * 10) calc(var(--bu) * 12); border:calc(var(--bu) * 4) solid #17170f; border-radius:calc(var(--bu) * 18); background:linear-gradient(#172520, #0a120f); text-align:center; overflow:hidden;
  box-shadow:inset 0 0 0 calc(var(--bu) * 3) #8a959b, inset 0 0 0 calc(var(--bu) * 5) #17170f, inset 0 calc(var(--bu) * 14) calc(var(--bu) * 10) rgba(0,0,0,.55), 0 calc(var(--bu) * 4) 0 rgba(16,20,12,.45), 0 0 0 calc(var(--bu) * 3) #2b3035; }
.nkb-disp small { display:block; font-size:calc(var(--bu) * 25); font-weight:700; letter-spacing:.16em; line-height:1.3; color:#f6efcf; }
.nkb-num { display:block; font-size:calc(var(--bu) * 128); font-weight:700; line-height:.88; color:#f7c61d; font-variant-numeric:tabular-nums; text-shadow:0 0 calc(var(--bu) * 18) rgba(247,198,29,.35); }
.nkb-num em { font-style:normal; } .nkb-num span { font-size:.4em; margin-left:.06em; }
.nkb-num.nkb-endless { font-size:calc(var(--bu) * 40); line-height:1.05; padding:calc(var(--bu) * 22) 0; }
.nkb-glare { position:absolute; left:-10%; top:-30%; width:60%; height:120%; background:linear-gradient(105deg, rgba(255,255,255,0) 30%, rgba(255,255,255,.07) 45%, rgba(255,255,255,0) 60%); pointer-events:none; }
/* the duck cloud rises out of the plate, behind the window, into the header gap */
.nkb-cloud { position:absolute; z-index:1; right:calc(var(--bu) * -8); bottom:calc(var(--bu) * 86); width:calc(var(--bu) * 286); height:calc(var(--bu) * 334); transform-origin:50% 100%; animation:nkb-rise 7s ease-in-out var(--nk-clk, 0s) infinite alternate; }
.nkb-enter .nkb-cloud { animation:nkb-grow 2.4s cubic-bezier(.2, .8, .3, 1) backwards, nkb-rise 7s ease-in-out calc(var(--nk-clk, 0s) + 2.4s) infinite alternate; }
@keyframes nkb-grow { from { transform:scale(.25, .1); } }
@keyframes nkb-rise { from { transform:scale(1) translateY(0); } to { transform:scale(1.05, 1.03) translateY(-6px); } }
.nkb-cd { transform-box:fill-box; transform-origin:50% 50%; animation:nkb-bob 3.2s ease-in-out calc(var(--i) * -.37s + var(--nk-clk, 0s)) infinite alternate; }
@keyframes nkb-bob { from { transform:translateY(2px) rotate(-7deg); } to { transform:translateY(-3px) rotate(7deg); } }
.nkb-cup { animation:nkb-up 6.5s linear var(--nk-clk, 0s) infinite; }
@keyframes nkb-up { 0% { transform:translateY(34px); opacity:0; } 20%, 70% { opacity:1; } 100% { transform:translateY(-30px); opacity:0; } }
.nkb.nkb-tight { --bu:.81px; }
/* extra-dense: 190 px. The instrument cluster shrinks with the height; the words do not */
.nkb.nkb-xd { --bu:1px; --bh:190; --pt:12; --pb:6; }
.nkb-xd .nkb-tags, .nkb-xd .nkb-disp small, .nkb-xd .nkb-cap { display:none; } .nkb-xd .nkb-clu { top:calc(var(--bu) * -2); }
.nkb-xd .nkb-txt { padding-top:0; } .nkb-xd .nkb-name { height:calc(var(--bu) * 78); margin-top:0; } .nkb-xd .nkb-by { font-size:calc(var(--bu) * 36); }
.nkb-xd .nkb-thread { height:calc(var(--bu) * 14); margin-top:calc(var(--bu) * 6); }
.nkb-xd .nkb-disp { margin-bottom:calc(var(--bu) * 10); padding-top:calc(var(--bu) * 14); } .nkb-xd .nkb-num { font-size:calc(var(--bu) * 104); }
.nkb-xd .nkb-num.nkb-endless { font-size:calc(var(--bu) * 36); padding:calc(var(--bu) * 12) 0; }
.nkb-xd .nkb-cloud { bottom:calc(var(--bu) * 40); width:calc(var(--bu) * 250); height:calc(var(--bu) * 292); }
${partsCss}
.nk-still, .nk-still *, .nk-still *::before, .nk-still *::after { animation-play-state:paused !important; }
@media (prefers-reduced-motion: reduce) { .nkb, .nkb *, .nkb *::before, .nkb *::after { animation:none !important; transition:none !important; } }
`;

root.NukeCard = { css, boardCss, render, mount, renderBoard, updateBoard };
})(window);
