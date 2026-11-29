// ---- OUT OF SYNC: the duck cast (inlined into every page by build.py) ----
// Every duck is drawn by duckSvg() from ONE chibi base: a round head about as big as the body,
// two big eyes with highlights, a small bill, rosy cheeks. A species only changes colours,
// markings (clipped to the head or the body) and one accessory that tells its joke.
// Parts carry classes (dk-all, dk-head, dk-eye, dk-pupil, dk-wing, dk-jaw) so CSS and the
// interaction code can bob, blink, flap, quack and move the pupils of each duck on its own.
const OL = "#2a2450";                                   // one soft outline colour for the whole cast
const sk = (w = 2.2, c = OL) => `stroke="${c}" stroke-width="${w}" stroke-linejoin="round" stroke-linecap="round"`;
const BODY_D = "M31 78C24 74 19 66 20 59C27 60 34 65 38 72C45 67 55 65 65 66C78 67 88 76 88 88C88 100 74 108 55 108C36 108 23 100 23 89C23 84 26 80 31 78Z";
const WING_D = "M66 82C62 75 48 75 41 83C37 88 38 93 42 94C52 98 64 93 66 82Z";
const BILL_D = "M63 56.5C63 52.5 68 51 73.5 51C79.5 51 84.5 52.8 84.5 57C84.5 61 79.5 63 73.5 63C68 63 63 61 63 56.5Z";
const CHEST_D = "M66 62C82 64 92 76 90 92C88 104 76 110 62 110C68 96 70 78 66 62Z";
const BACK_D = "M14 52H66V66C52 64 36 70 26 82Z";
const STAR_D = "M0-5.4 1.5-1.5 5.4 0 1.5 1.5 0 5.4-1.5 1.5-5.4 0-1.5-1.5Z";
// Shared clip paths: put DUCK_DEFS into the page once.
const DUCK_DEFS = `<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>` +
  `<clipPath id="dk-ch"><circle cx="68" cy="44" r="27"/></clipPath><clipPath id="dk-cb"><path d="${BODY_D}"/></clipPath>` +
  `<pattern id="hz" width="14" height="14" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="14" height="14" fill="#f7c61d"/><rect width="7" height="14" fill="#17170f"/></pattern>` +
  `</defs></svg>`;

const tile = (x, y, rot, ch, cls) => `<g class="${cls || ""}"><g transform="translate(${x} ${y}) rotate(${rot})"><rect x="-9" y="-9" width="18" height="18" rx="4.5" fill="#fff6e4" ${sk(1.8)}/>` +
  `<path d="M-9 4.5v1.5a4.5 4.5 0 0 0 4.5 4.5h9a4.5 4.5 0 0 0 4.5-4.5v-1.5" fill="#e6d5ae" ${sk(1.8)}/>` +
  `<text y="3.6" text-anchor="middle" font-weight="700" font-size="11.5" fill="${OL}">${ch}</text></g></g>`;
const star = (x, y, s, fill) => `<path transform="translate(${x} ${y}) scale(${s || 1})" d="${STAR_D}" fill="${fill || "#ffd23f"}" ${sk(1.2)}/>`;
const zed = (x, y, s, i) => `<g class="a-zz" style="--i:${i}"><path transform="translate(${x} ${y}) scale(${s})" d="M0 0h7l-7 8h7" fill="none" ${sk(2.4)}/></g>`;
// A colour wheel of six slices with a cream hub, in absolute units so its fill box is the wheel itself.
// A small clock face: an hour hand at hourDeg and a minute hand that spins (cls " f" fast, " r" backwards)
function clockSvg(cx, cy, r, hourDeg, cls) {
  const hx = (Math.sin(hourDeg * Math.PI / 180) * r * 0.45).toFixed(1), hy = (-Math.cos(hourDeg * Math.PI / 180) * r * 0.45).toFixed(1);
  return `<g transform="translate(${cx} ${cy})"><circle r="${r}" fill="#fff6e4" ${sk(1.9)}/>` +
    `<path d="M0 ${-(r - 2.2).toFixed(1)}V${-(r - 3.6).toFixed(1)}M${(r - 2.2).toFixed(1)} 0H${(r - 3.6).toFixed(1)}M0 ${(r - 2.2).toFixed(1)}V${(r - 3.6).toFixed(1)}M${-(r - 2.2).toFixed(1)} 0H${-(r - 3.6).toFixed(1)}" stroke="${OL}" stroke-width="1.3" stroke-linecap="round"/>` +
    `<path d="M0 0L${hx} ${hy}" stroke="${OL}" stroke-width="2.2" stroke-linecap="round"/>` +
    `<path class="a-tick${cls}" d="M0 0V${-(r * 0.72).toFixed(1)}" stroke="#d1332b" stroke-width="1.6" stroke-linecap="round"/><circle r="1.5" fill="${OL}"/></g>`;
}
// A quaver drawn as paths (no font glyphs): head, stem and flag
function noteSvg(x, y, o) {
  return `<g transform="translate(${x} ${y})" opacity="${o}"><ellipse cx="0" cy="8" rx="3.6" ry="2.7" transform="rotate(-20 0 8)" fill="${OL}"/>` +
    `<path d="M3.2 7V-4C6 -3 8 -1 8.6 2" fill="none" stroke="${OL}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></g>`;
}
// A numbered packet (a little parcel with a flap)
function packetSvg(x, y, n) {
  // the outer group is the one that moves (a CSS transform would replace the inner translate)
  return `<g><g transform="translate(${x} ${y})"><rect x="-7.5" y="-6" width="15" height="12" rx="2.2" fill="#fff6e4" ${sk(1.8)}/>` +
    `<path d="M-7.5 -3H7.5" stroke="${OL}" stroke-width="1.2" opacity=".5"/>` +
    `<text y="4.6" text-anchor="middle" font-weight="700" font-size="9" fill="#d1332b">${n}</text></g></g>`;
}
function wheelSvg(cx, cy, r) {
  const cols = ["#ff5a47", "#ffd23f", "#5fd38a", "#5fc8f0", "#6a7cf5", "#e25cbf"];
  const pt = deg => (cx + r * Math.cos(deg * Math.PI / 180)).toFixed(2) + " " + (cy + r * Math.sin(deg * Math.PI / 180)).toFixed(2);
  return cols.map((c, i) => `<path d="M${cx} ${cy}L${pt(i * 60 - 90)}A${r} ${r} 0 0 1 ${pt(i * 60 - 30)}Z" fill="${c}"/>`).join("") +
    `<circle cx="${cx}" cy="${cy}" r="${r}" fill="none" ${sk()}/><circle cx="${cx}" cy="${cy}" r="3.2" fill="#fff6e4" ${sk(1.5)}/>`;
}

// ---------- the eyes ----------
function eyeSvg(cx, cy, rx, ry, o) {
  const st = o.eye || "normal", iris = o.iris, lid = o.lid || o.head;
  if (st === "closed") return `<path d="M${cx - rx + 1} ${cy + 1}q${rx - 1} 6 ${2 * rx - 2} 0" fill="none" ${sk(2.4)}/>`;
  if (st === "happy") return `<path d="M${cx - rx + 1} ${cy + 3}q${rx - 1} -8 ${2 * rx - 2} 0" fill="none" ${sk(2.6)}/>`;
  let s = `<g class="dk-eye"><ellipse cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}" fill="${iris || "#fff"}" ${sk(1.6)}/>`;
  if (st === "dizzy") {
    s += `<path class="a-spin" d="M${cx} ${cy}a1.3 1.3 0 0 1 2.6 0a2.6 2.6 0 0 1-5.2 0a3.9 3.9 0 0 1 7.8 0a5 5 0 0 1-9.6 1" fill="none" ${sk(1.5, "#241d3f")}/>`;
  } else {
    const k = st === "wide" ? 0.46 : iris ? 0.66 : 0.7;
    s += `<g class="dk-pupil"><ellipse cx="${cx}" cy="${cy}" rx="${(rx * k).toFixed(1)}" ry="${(ry * (k + 0.02)).toFixed(1)}" fill="#241d3f"/>` +
      `<circle cx="${cx - rx * 0.26}" cy="${cy - ry * 0.3}" r="${st === "wide" ? 1.2 : 1.9}" fill="#fff"/>` +
      (st === "wide" ? "" : `<circle cx="${cx + rx * 0.25}" cy="${cy + ry * 0.28}" r=".9" fill="#fff" opacity=".85"/>`) + `</g>`;
  }
  if (st === "sleepy") s += `<path d="M${cx - rx - 1} ${cy + 0.5}A${rx + 1} ${ry + 1} 0 0 1 ${cx + rx + 1} ${cy + 0.5}Z" fill="${lid}" ${sk(1.6)}/>`;
  if (st === "flat") s += `<path d="M${cx - rx - 1} ${cy - 2.2}A${rx + 1} ${ry + 1} 0 0 1 ${cx + rx + 1} ${cy - 2.2}Z" fill="${lid}" ${sk(1.6)}/>`;
  s += `</g>`;
  if (st === "stern" || o.brow) {
    const d = cx < 72 ? `M${cx - rx - 2} ${cy - ry - 4.5}L${cx + rx - 1} ${cy - ry + 0.5}` : `M${cx + rx + 1} ${cy - ry - 4.5}L${cx - rx + 1} ${cy - ry + 0.5}`;
    s += `<path d="${d}" fill="none" ${sk(3.4, o.brow || OL)}/>`;
  }
  return s;
}

// ---------- the species ----------
const DK = {
  // Pekin in a nightcap, half asleep over a tiny keyboard: keys arrive late
  key_lag: { body:"#fffdf6", wing:"#efe6d4", bill:"#ffab2e", feet:"#ff9a2e", eye:"sleepy", tint:"#d9dcff",
    hat:`<path d="M52 14C40 5 27 11 24 25" fill="none" ${sk(9.4)}/><path d="M52 14C40 5 27 11 24 25" fill="none" stroke="#7b8cf2" stroke-width="5.4" stroke-linecap="round"/>` +
      `<path d="M43 32C40 13 58 4 74 7C87 9 94 19 93 29C76 23 59 24 43 32Z" fill="#7b8cf2" ${sk()}/>` +
      `<g fill="#fff"><circle cx="58" cy="15" r="1.9"/><circle cx="72" cy="13" r="1.9"/><circle cx="83" cy="20" r="1.9"/><circle cx="65" cy="22" r="1.5"/></g>` +
      `<path d="M43 32C59 24 76 23 93 29" fill="none" ${sk(8.6)}/><path d="M43 32C59 24 76 23 93 29" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round"/>` +
      `<circle cx="23" cy="28" r="5.8" fill="#fff" ${sk()}/>`,
    front:`<g transform="rotate(-8 92 104)"><rect x="72" y="95" width="40" height="17" rx="4" fill="#3b4270" ${sk()}/>` +
      `<g fill="#dfe4ff"><rect x="76" y="98.5" width="5" height="4" rx="1"/><rect x="83" y="98.5" width="5" height="4" rx="1"/><rect x="90" y="98.5" width="5" height="4" rx="1"/><rect x="97" y="98.5" width="5" height="4" rx="1"/><rect x="104" y="98.5" width="5" height="4" rx="1"/><rect x="76" y="104.5" width="5" height="4" rx="1"/><rect x="83" y="104.5" width="19" height="4" rx="1"/><rect x="104" y="104.5" width="5" height="4" rx="1"/></g></g>` +
      zed(97, 22, 0.8, 0) + zed(104, 11, 1.05, 1) + zed(112, -2, 1.3, 2) },

  // Wood duck juggling letter tiles: type a, get b
  key_shift: { body:"#e9c078", wing:"#2f5f9a", head:"#1f8f5a", bill:"#f2543d", feet:"#ffab2e", iris:"#ff5a47", tint:"#c9f1e2", fit:"translate(5 15) scale(.9)",
    bm:`<path d="${BACK_D}" fill="#234b63"/><path d="${CHEST_D}" fill="#8a3232"/><g fill="#fff"><circle cx="78" cy="80" r="1.5"/><circle cx="83" cy="88" r="1.5"/><circle cx="76" cy="92" r="1.5"/><circle cx="80" cy="100" r="1.5"/><circle cx="73" cy="72" r="1.5"/></g>` +
      `<path d="M64.5 64C68 78 67 94 62 108" fill="none" stroke="#fff" stroke-width="3.2"/><path d="M61 65C64.5 78 63.5 94 58.5 108" fill="none" stroke="#241d3f" stroke-width="1.8"/>`,
    back:`<path d="M51 23C37 20 27 33 29 51C30 57 34 59 38 57C43 53 46 47 47 40Z" fill="#166b47" ${sk()}/><path d="M36 33C33 39 33 46 35 52" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round"/>`,
    hm:`<path d="M40 31C48 12 88 12 96 31C82 24 54 24 40 31Z" fill="#166b47"/><path d="M63 30C54 28 46 31 40 39" fill="none" stroke="#fff" stroke-width="2.4"/>` +
      `<path d="M52 49C48 53 45 58 44 64" fill="none" stroke="#fff" stroke-width="2.4"/><path d="M60 67C57 63 56 58 57 54" fill="none" stroke="#fff" stroke-width="3.2"/>`,
    billm:`<path d="M64 55.5C65.5 52.6 68.5 51.4 71.5 51.2L70.5 55.2Z" fill="#ffd23f"/><path d="M81 53.2C84 54 84.6 56 84.5 57.5C84 59 82.6 60.2 81 61Z" fill="#241d3f"/>`,
    front:tile(34, 4, -16, "A", "a-jug j0") + tile(68, -8, 6, "B", "a-jug j1") + tile(102, 6, 18, "C", "a-jug j2") +
      `<path d="M46 -3C52 -8 56 -9 58 -9M80 -8C86 -7 90 -4 93 -1" fill="none" ${sk(1.8)} stroke-dasharray="1 4.5"/>` },

  // Eider dragging its mouse on a cord: the pointer lags behind
  mouse_lag: { body:"#fffdf6", wing:"#fffdf6", bill:"#d8cf82", feet:"#9aa36a", eye:"flat", tint:"#ffd9e4", fit:"translate(11 2) scale(.94)",
    bm:`<path d="M14 90C36 82 66 86 92 96V114H14Z" fill="#2b2a3a"/><path d="M14 52H38V76H14Z" fill="#2b2a3a"/><ellipse cx="80" cy="79" rx="9" ry="7" fill="#ffd9cf"/>`,
    wm:`<path d="M43 93C50 96 58 95 64 90" fill="none" ${sk(2)}/><path d="M41 88C47 92 55 92 62 87" fill="none" ${sk(1.4)} opacity=".5"/>`,
    hm:`<path d="M38 41C40 20 58 12 72 13C86 14 96 25 97 40C89 35 79 33 67 34C55 35 45 38 38 41Z" fill="#2b2a3a"/><ellipse cx="46" cy="54" rx="6.5" ry="9" fill="#c5e6a6"/>`,
    billd:"M62 55.5C64 50.5 72 49.5 80 51C88 52.5 93 56 93 59.5C88 63 80 64 73 63.5C66 63 61 60.5 62 55.5Z",
    behind:`<path d="M42 100C30 114 20 96 9 105" fill="none" ${sk(2, "#ff7a93")}/><g class="a-lagm"><path d="M-10 110C-10 102 -5 98 1 98S12 102 12 110V112H-10Z" fill="#f4f5fa" ${sk(1.9)}/><path d="M1 98V104.5" ${sk(1.6)}/><circle cx="1" cy="102" r="1.8" fill="#ff5a47"/></g>`,
    front:`<path class="a-drop" d="M35 12C38 16 39.4 18.4 39.4 20.6A4.4 4.4 0 0 1 30.6 20.6C30.6 18.4 32 16 35 12Z" fill="#8fd3ff" ${sk(1.5)}/>` },

  // Mandarin admiring itself in a hand mirror: left is right
  mouse_mirror: { body:"#f3b85c", wing:"#2f6fa3", head:"#fff1dc", bill:"#e8433a", feet:"#ffab2e", tint:"#c9f1e2", gaze:[1.6, 0.2],
    bm:`<path d="${BACK_D}" fill="#3d5a4a"/><path d="${CHEST_D}" fill="#6b3f96"/><path d="M64.5 64C68 78 67 94 62 108" fill="none" stroke="#fff" stroke-width="3"/>` +
      `<path d="M61 65C64.5 78 63.5 94 58.5 108" fill="none" stroke="#241d3f" stroke-width="1.8"/><path d="M57.5 66C61 78 60 94 55 108" fill="none" stroke="#fff" stroke-width="2.4"/>`,
    mid:`<path d="M35 78C23 65 26 48 39 40C44 52 45 66 42 78Z" fill="#f28a2a" ${sk()}/><path d="M35 70C32 62 33 54 37 48" fill="none" stroke="#fff3df" stroke-width="1.8" stroke-linecap="round"/>`,
    back:`<path d="M45 57C36 59 32 68 34 77C41 76 47 72 51 65Z" fill="#f28a2a" ${sk()}/>`,
    hm:`<path d="M40 31C48 11 88 11 96 31C82 23 54 23 40 31Z" fill="#3a2f5c"/><path d="M70 14C82 14 92 20 96 30C88 26 80 24 70 24Z" fill="#b5462e"/>` +
      `<path d="M38 44C46 46 54 52 58 60C56 66 50 70 42 71C36 65 34 55 38 44Z" fill="#f28a2a"/><path d="M44 52C46 57 48 61 52 64M41 58C43 62 45 65 48 67" fill="none" stroke="#c96a16" stroke-width="1.4" stroke-linecap="round"/>`,
    billm:`<path d="M80.5 53C83.5 54 84.6 56 84.5 57.5C84 59.2 82.4 60.4 80.5 61.2Z" fill="#ffe3c4"/>`,
    front:`<g class="a-mirror"><path d="M106 68V96" fill="none" ${sk(6.4)}/><path d="M106 68V96" fill="none" stroke="#ff9db8" stroke-width="3.2" stroke-linecap="round"/>` +
      `<ellipse cx="106" cy="50" rx="13" ry="17" fill="#ffc2d4" ${sk()}/><ellipse cx="106" cy="50" rx="9.4" ry="13.4" fill="#d7f1ff" ${sk(1.4)}/>` +
      `<circle cx="102.6" cy="47" r="1.9" fill="${OL}"/><circle cx="109.6" cy="47" r="1.9" fill="${OL}"/><ellipse cx="104.4" cy="53.4" rx="4.2" ry="2.5" fill="#e8433a"/><path d="M111 40L113.5 43" ${sk(1.6, "#fff")}/></g>` +
      `<path class="a-heart h0" d="M92 20C92 17 96 16.5 96.5 19.5C97 16.5 101 17 101 20C101 23 97.5 25.5 96.5 26.5C95.5 25.5 92 23 92 20Z" fill="#ff7a93" ${sk(1.3)}/>` +
      `<path class="a-heart h1" d="M106 9C106 7 109 6.6 109.4 8.8C109.8 6.6 112.8 7 112.8 9C112.8 11.2 110.2 13 109.4 13.8C108.6 13 106 11.2 106 9Z" fill="#ff7a93" ${sk(1.2)}/>` },

  // Old Muscovy with glasses and a cane: its clicks land late
  stale_click: { body:"#2f2d3d", wing:"#1f4f4a", head:"#fffdf6", bill:"#ffc4b6", feet:"#d9a441", tint:"#ffefb5",
    bm:`<path d="${CHEST_D}" fill="#fffdf6"/><ellipse cx="33" cy="74" rx="9" ry="5" fill="#fffdf6"/>`,
    wm:`<path d="M42 93C50 97 60 94 65 86" fill="none" stroke="#fffdf6" stroke-width="2.4" stroke-linecap="round"/>`,
    hm:`<path d="M38 37C40 16 60 10 77 13C67 15 59 21 55 29C51 35 44 38 38 37Z" fill="#2f2d3d"/>` +
      `<path d="M53 46C54 39 62 35 72 35C82 35 91 39 93 46C93 51 89 55 85 56C82 52 78 50 73 50S64 52 61 56C56 55 52 51 53 46Z" fill="#e5483f"/>`,
    billm:`<path d="M80.500 53C83.500 54 84.600 56 84.500 57.500C84 59.200 82.400 60.400 80.500 61.200Z" fill="#5a3a44"/>`,
    face:`<g fill="#fff" fill-opacity=".2" ${sk(1.7, "#b8862b")}><circle cx="61" cy="43.5" r="9.8"/><circle cx="83" cy="43.5" r="8.8"/></g><path d="M70.8 43H74.2M51.2 42L42 38" fill="none" ${sk(2, "#b8862b")}/>`,
    front:`<g class="a-cane"><path d="M101 113V80C101 72 112 72 112 80" fill="none" ${sk(6)}/><path d="M101 113V80C101 72 112 72 112 80" fill="none" stroke="#b07a3f" stroke-width="3.2" stroke-linecap="round"/></g>` +
      `<g class="a-late"><path d="M93 115L88 118M101 119V124M109 115L114 118" fill="none" ${sk(2.2, "#ff5a79")}/></g>` },

  // Teal seeing stars: the pointer wobbles about
  drunk_cursor: { body:"#c3c6d0", wing:"#9aa0b0", head:"#a9552d", bill:"#3d404e", feet:"#8d92a3", eye:"dizzy", tint:"#e3dbff", fit:"translate(3 12) scale(.93)", cheek:"#ff8f7a",
    bm:`<path d="${CHEST_D}" fill="#efd5a2"/><g fill="#5a4a44"><circle cx="76" cy="76" r="1.4"/><circle cx="82" cy="84" r="1.4"/><circle cx="75" cy="88" r="1.4"/><circle cx="81" cy="96" r="1.4"/><circle cx="72" cy="100" r="1.4"/></g>` +
      `<path d="M64.5 65C67.5 76 67 88 64 98" fill="none" stroke="#fff" stroke-width="3"/><path d="M28 92Q32 89 36 92T44 92T52 92M30 100Q34 97 38 100T46 100T54 100" fill="none" stroke="#8d92a3" stroke-width="1.3"/><path d="M14 52H36V72H14Z" fill="#f2d57a"/>`,
    wm:`<path d="M44 90C50 92 56 92 61 89L60 94C54 97 48 96 43 94Z" fill="#1f9a6a"/>`,
    hm:`<path d="M50 39C58 32 72 34 76 43C68 51 54 57 40 60C39 52 43 44 50 39Z" fill="#1f9a6a" stroke="#f6dfa8" stroke-width="1.7"/>`,
    front:`<g transform="translate(68 8)"><g transform="scale(1 .34)"><g class="a-orbit"><circle r="36" fill="none"/><g transform="translate(30 0) scale(1 2.94)">${star(0, 0, 1.15)}</g><g transform="translate(-15 26) scale(1 2.94)">${star(0, 0, 0.9, "#fff6e4")}</g><g transform="translate(-15 -26) scale(1 2.94)">${star(0, 0, 1)}</g></g></g></g>` +
      `<path d="M97 70Q103 65 100 58T105 46" fill="none" ${sk(1.8)} stroke-dasharray="1 4.5"/><g class="a-wob"><path transform="translate(100 26)" d="M0 0V16L4.2 12.4L7 18.6L10 17.2L7.2 11.2H12.6Z" fill="#fff" ${sk(1.7)}/></g>` },

  // Shoveler scooping keycaps off the board: the keyboard turns Dvorak. Slate-blue head with a white
  // face crescent and a speckled tan body, so it is not one more green-headed duck.
  layout_drift: { body:"#dcb47c", wing:"#8fc3e8", head:"#4f69a8", bill:"#2f2d3d", feet:"#ff9a2e", tint:"#ffdcc7", fit:"translate(0 3) scale(.93)",
    bm:`<path d="${BACK_D}" fill="#7a5638"/><g fill="#8a6240"><circle cx="74" cy="73" r="1.800"/><circle cx="82" cy="81" r="1.800"/><circle cx="74" cy="86" r="1.800"/><circle cx="81" cy="94" r="1.800"/><circle cx="72" cy="99" r="1.800"/><circle cx="33" cy="94" r="1.800"/><circle cx="44" cy="101" r="1.800"/><circle cx="58" cy="103" r="1.800"/></g>`,
    hm:`<ellipse cx="57" cy="29" rx="10" ry="5" fill="#93a9de" opacity=".6" transform="rotate(-25 57 29)"/><path d="M49.500 30C45 39 45 52 51 61" fill="none" stroke="#fffdf6" stroke-width="5" stroke-linecap="round"/>`,
    billd:"M62 55.5C63 50.5 72 49 83 50.5C94 52 103 55.5 103 60.5C103 65.5 93 67.5 83 67C72 66.5 61 63.5 62 55.5Z",
    billm:`<path d="M72 54C80 52.6 90 53.6 97 57" fill="none" stroke="#fff" stroke-opacity=".3" stroke-width="1.8" stroke-linecap="round"/>`,
    front:tile(101, 43, 10, "Q", "a-jug j0") + `<path d="M104 72C110 78 112 84 112 90" fill="none" ${sk(1.8)} stroke-dasharray="1 4.5"/>` + tile(108, 78, -14, "W", "a-driftk d0") + tile(116, 106, 20, "E", "a-driftk d1") },

  // Ruddy duck in a bandit mask, making off with the backspace key
  backspace_betrayal: { body:"#b9552b", wing:"#9d4423", head:"#fffdf6", bill:"#56b9f2", feet:"#7f8aa8", tint:"#d6f2b0", gaze:[-1.5, 0.3],
    tail:`<path d="M35 81C22 72 15 56 17 39L22.5 49L25.5 37L30.5 49L34.5 40C36.5 52 39 64 43 76Z" fill="#5a2d1c" ${sk()}/>`,
    bm:`<path d="M28 101C44 108 66 108 82 101V114H28Z" fill="#d98a5a"/>`,
    back:`<path d="M43 43C34 40 28 43 24 49C29 49 32 50 34 52C30 55 28 59 29 63C34 59 39 56 44 54Z" fill="#17131f" ${sk(1.8)}/>`,
    hm:`<path d="M38 38C40 18 58 12 72 13C86 14 96 25 97 38C79 32 57 32 38 38Z" fill="#3a2a2c"/><path d="M38 36.5C58 31 78 31 97 36.5V50.5C78 46.5 58 46.5 38 50.5Z" fill="#17131f"/>`,
    front:`<g class="a-swag"><g transform="translate(93 93) rotate(12)"><rect x="-15" y="-12" width="30" height="24" rx="5.5" fill="#fff6e4" ${sk()}/><path d="M-15 6.5V7A5.5 5.5 0 0 0 -9.500 12.500H9.500A5.5 5.5 0 0 0 15 7V6.500" fill="#e6d5ae" ${sk()}/>` +
      `<path d="M-8.5 -2.5L-3.500 -8.500H8.500V3.500H-3.500Z" fill="none" ${sk(1.9)}/><path d="M-0.500 -5.500L4.500 0.500M4.500 -5.500L-0.500 0.500" fill="none" ${sk(1.7)}/></g></g>` +
      `<path d="M4 98H13M0 106H11" fill="none" ${sk(2.2)} opacity=".45"/>` },

  // Rubber duck riding an app window out to sea
  window_drift: { body:"#ffd42a", wing:"#f9bd16", bill:"#ff7a2e", feet:null, tint:"#cfe6ff", cheek:"#ff9a6b", fit:"translate(4 -2) scale(.94)",
    under:`<g transform="rotate(-5 60 106)"><rect x="10" y="97" width="100" height="23" rx="5.5" fill="#fff" ${sk()}/><path d="M11.1 104.500V102.500A4.400 4.400 0 0 1 15.500 98.100H104.500A4.400 4.400 0 0 1 108.900 102.500V104.500Z" fill="#6aa9ff"/><path d="M10 104.500H110" ${sk(1.6)}/>` +
      `<circle cx="17" cy="101.300" r="1.700" fill="#ff6b5e"/><circle cx="23" cy="101.300" r="1.700" fill="#ffd23f"/><circle cx="29" cy="101.300" r="1.700" fill="#fff"/><path d="M72 111H98M80 115.500H98" fill="none" stroke="#c9cfe6" stroke-width="2.2" stroke-linecap="round"/></g>`,
    hm:`<ellipse cx="55" cy="29" rx="8.5" ry="4.5" fill="#fff" opacity=".6" transform="rotate(-28 55 29)"/>`,
    behind:`<path d="M0 82H11M-4 91H9" fill="none" ${sk(2.2)} opacity=".45"/>`,
    front:`<path class="a-wave" d="M-2 124Q5 119 12 124T26 124T40 124T54 124T68 124T82 124T96 124T110 124T124 124" fill="none" stroke="#5aa9f0" stroke-width="3.4" stroke-linecap="round"/>` },

  // Long-tailed duck frozen in an ice cube: only its eyes still move
  freeze: { body:"#fffdf6", wing:"#e9e4dc", bill:"#4b4048", feet:"#8d92a3", eye:"wide", tint:"#e3dbff", still:true, fit:"translate(8 6) scale(.9)",
    tail:`<path d="M31 78C18 70 10 56 9 38" fill="none" ${sk(5.6)}/><path d="M31 78C18 70 10 56 9 38" fill="none" stroke="#4b4048" stroke-width="3" stroke-linecap="round"/>` +
      `<path d="M34 76C25 66 21 54 22 42" fill="none" ${sk(5.2)}/><path d="M34 76C25 66 21 54 22 42" fill="none" stroke="#4b4048" stroke-width="2.6" stroke-linecap="round"/>`,
    bm:`<path d="${BACK_D}" fill="#4b4048"/><path d="M62 62C78 64 88 72 88 86C80 80 72 77 62 76Z" fill="#4b4048"/>`,
    hm:`<ellipse cx="49" cy="52" rx="9" ry="10" fill="#a39389"/>`,
    billm:`<path d="M69.5 51.3C72.5 50.9 75.500 50.900 78.500 51.300V62.700C75.500 63.100 72.500 63.100 69.500 62.700Z" fill="#f29bb0"/>`,
    neck:`<path d="M57 73L53 90L63 92L66 76Z" fill="#ff6b5e" ${sk()}/><path d="M54.500 84L64 86" fill="none" stroke="#fff" stroke-width="2.2"/>` +
      `<path d="M46 63C60 72 78 72 92 63L94 71C78 80 60 80 44 71Z" fill="#ff6b5e" ${sk()}/><path d="M56 69.500L54.500 77M68 72.500V80.500M80 70L82 77.500" fill="none" stroke="#fff" stroke-width="2.4"/>`,
    over:`<g transform="translate(-9 -7) scale(1.11)"><rect x="5" y="4" width="110" height="112" rx="15" fill="#bfe6ff" fill-opacity=".36" stroke="#6fbbe8" stroke-width="2.6"/><path d="M15 18H37L20 46H15Z" fill="#fff" opacity=".55"/><path d="M43 18H51L34 46H26Z" fill="#fff" opacity=".32"/>` +
      `<path d="M96 96L106 80V100Q106 106 100 106H86Z" fill="#fff" opacity=".3"/><path d="M24 116L28 126L32 116ZM56 116L59 123L62 116ZM88 116L92 127L96 116Z" fill="#d9f0ff" stroke="#6fbbe8" stroke-width="1.8" stroke-linejoin="round"/></g>` +
      `<g fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round"><path d="M112 0V12M106 6H118M107.800 1.800L116.200 10.200M116.200 1.800L107.800 10.200"/></g>` },

  // Mother duck with a duckling that cannot keep up: the arrow trails behind
  cursor_lag: { body:"#c99b68", wing:"#b08352", head:"#dcb485", bill:"#ff9a2e", feet:"#ff9a2e", tint:"#c9f1e2", fit:"translate(16 1) scale(.93)", gaze:[-1.5, 0.8],
    bm:`<path d="M34 84Q38 88 42 84M48 80Q52 84 56 80M62 84Q66 88 70 84M40 96Q44 100 48 96M56 96Q60 100 64 96M72 94Q76 98 80 94M74 76Q78 80 82 76M28 92Q31 95 34 92" fill="none" stroke="#946a40" stroke-width="1.9" stroke-linecap="round"/>`,
    wm:`<path d="M43.500 88.500C49.500 91 56 91 61.500 88L60.500 93.500C54.500 96.500 48.500 96 43 93.500Z" fill="#3f7fd0" stroke="#fff" stroke-width="1.4"/>`,
    hm:`<path d="M40 31C48 12 88 12 96 31C82 24 54 24 40 31Z" fill="#8f623c"/><path d="M40 47C46 44.500 50 43.500 54 43.200M90 43.500C92 44 94 44.600 96 45.500" fill="none" stroke="#8f623c" stroke-width="3.2"/>`,
    billm:`<path d="M68.500 51.300C72 50.900 75.500 50.900 79 51.300L78 56C75 56.500 72 56.500 69.500 56Z" fill="#6b4630"/>`,
    behind:`<path d="M-17 100H-9M-20 109H-10" fill="none" ${sk(2.2)} opacity=".45"/><g class="dk-sub" style="--lag:.45s" transform="translate(-19 67) scale(.43)">%duckling%</g>` +
      `<path class="a-drop" d="M-6 66C-4 69 -3 70.500 -3 72A3 3 0 0 1 -9 72C-9 70.500 -8 69 -6 66Z" fill="#8fd3ff" ${sk(1.4)}/>` },

  // Tufted duck and its negative, either side of a mirror line: the arrow is on the wrong side
  cursor_mirror: { pair:true, tint:"#ffd9e4" },
  tufted: { body:"#fffdf6", wing:"#2b2a3a", head:"#2b2a3a", bill:"#9bbde0", feet:"#8d92a3", iris:"#ffd23f",
    bm:`<path d="${BACK_D}" fill="#2b2a3a"/><path d="${CHEST_D}" fill="#2b2a3a"/><path d="M14 52H38V76H14Z" fill="#2b2a3a"/>`,
    back:`<path d="M49 23C36 20 29 30 27 43C31 41 34 41.500 36 43.500C36 38 38.500 34.500 42 32.500Z" fill="#2b2a3a" ${sk()}/>`,
    hm:`<ellipse cx="57" cy="30" rx="11" ry="5.500" fill="#6a4fa8" opacity=".6" transform="rotate(-25 57 30)"/>`,
    billm:`<path d="M80.500 53C83.500 54 84.600 56 84.500 57.500C84 59.200 82.400 60.400 80.500 61.200Z" fill="#241d3f"/>` },
  tufted_neg: { body:"#3a3850", wing:"#fffdf6", head:"#fffdf6", bill:"#9bbde0", feet:"#8d92a3", iris:"#8fd3ff",
    bm:`<path d="${BACK_D}" fill="#fffdf6"/><path d="${CHEST_D}" fill="#fffdf6"/><path d="M14 52H38V76H14Z" fill="#fffdf6"/>`,
    back:`<path d="M49 23C36 20 29 30 27 43C31 41 34 41.500 36 43.500C36 38 38.500 34.500 42 32.500Z" fill="#fffdf6" ${sk()}/>`,
    billm:`<path d="M80.500 53C83.500 54 84.600 56 84.500 57.500C84 59.200 82.400 60.400 80.500 61.200Z" fill="#241d3f"/>` },

  // Mallard with hiccups: the app keeps freezing
  stutter: { body:"#cfd2da", wing:"#a9adb8", head:"#1f9a5a", bill:"#f2d23a", feet:"#ff9a2e", eye:"wide", tint:"#ffefb5", fit:"translate(8 6) scale(.93)",
    tail:`<path d="M25 63C17 60 17 49 25 49C31 49 31 57 26 57" fill="none" ${sk(3)}/>`,
    bm:`<path d="${CHEST_D}" fill="#8f4a2b"/><path d="M14 52H37V78H14Z" fill="#2b2a3a"/>`,
    wm:`<path d="M43.500 88.500C49.500 91 56 91 61.500 88L60.500 93.500C54.500 96.500 48.500 96 43 93.500Z" fill="#3f7fd0" stroke="#fff" stroke-width="1.4"/>`,
    hm:`<ellipse cx="56" cy="30" rx="10" ry="5" fill="#6fdc9c" opacity=".6" transform="rotate(-25 56 30)"/><path d="M41 58C51 73 85 73 95 58" fill="none" stroke="#fff" stroke-width="5.4"/>`,
    behind:`<g class="a-echo"><circle cx="56" cy="40" r="27" fill="none" ${sk(2)} stroke-dasharray="3 6" opacity=".4"/><circle cx="45" cy="37" r="27" fill="none" ${sk(2)} stroke-dasharray="3 6" opacity=".2"/></g>`,
    front:`<g class="a-hic"><g transform="translate(13 12) rotate(-12)"><path d="M0 -19L5 -10L14 -15L12 -5L21 -1L12 4L15 13L5 10L0 19L-5 10L-15 13L-12 4L-21 -1L-12 -5L-14 -15L-5 -10Z" fill="#ffd23f" ${sk(2)}/>` +
      `<text y="4" text-anchor="middle" font-weight="700" font-size="11" fill="#d1332b">HIC!</text></g></g>` },

  // A duck in all the wrong colours (magenta head, sky body, a green bill, its orange gone to its chest,
  // violet feet, yellow cheeks), holding up a colour wheel that slowly turns: every colour swaps round
  colour_swap: { body:"#63c3f0", wing:"#3b9fd6", head:"#e25cbf", bill:"#4cc982", feet:"#8b6cf0", cheek:"#ffe36b", tint:"#ffefb5", gaze:[1.5, -0.7], fit:"translate(-1 5) scale(.93)",
    bm:`<path d="${CHEST_D}" fill="#ffab2e"/><path d="M64.5 64C68 78 67 94 62 108" fill="none" stroke="#fff" stroke-width="2.6" opacity=".7"/>`,
    hm:`<ellipse cx="56" cy="30" rx="10" ry="5" fill="#f9b3e3" opacity=".75" transform="rotate(-25 56 30)"/>`,
    front:`<path d="M104 46V98" fill="none" ${sk(6.2)}/><path d="M104 46V98" fill="none" stroke="#c9a06a" stroke-width="3" stroke-linecap="round"/>` +
      `<g class="a-wheel">${wheelSvg(104, 30, 14)}</g>` +
      `<path d="M86.1 23.5A19 19 0 0 1 97.5 12.1M94.8 16.3L97.5 12.1L92.7 10.6M121.9 36.5A19 19 0 0 1 110.5 47.9M113.2 43.7L110.5 47.9L115.3 49.4" fill="none" ${sk(1.9)}/>` },

  // Goldeneye (glossy green head, white cheek spot, golden eye) among clocks that all tell a different time,
  // each ticking at its own speed: clocks everywhere, all wrong
  clock_swarm: { body:"#fffdf6", wing:"#f1ece2", head:"#1f4d3e", bill:"#2b2a3a", feet:"#ffb02e", iris:"#ffd23f", tint:"#dff1ff", gaze:[1.2, -1.2], fit:"translate(-2 8) scale(.9)",
    bm:`<path d="${BACK_D}" fill="#2b2a3a"/><path d="M30 80C42 74 56 72 66 74" fill="none" stroke="#2b2a3a" stroke-width="2.4" stroke-linecap="round"/>`,
    hm:`<ellipse cx="56" cy="30" rx="10" ry="5" fill="#4fae8c" opacity=".55" transform="rotate(-25 56 30)"/><ellipse cx="59" cy="56" rx="4.6" ry="4" fill="#fffdf6"/>`,
    front:`${clockSvg(101, 19, 11, 30, "")}${clockSvg(16, 25, 9, -60, " r")}${clockSvg(108, 76, 8.5, 110, " f")}${clockSvg(32, 6, 6, 200, " f")}` },

  // Harlequin duck (slate blue, chestnut flanks, white crescents) in headphones: the music arrives after it,
  // trailing behind in notes, and its own quack shows up late
  audio_lag: { body:"#5b6f98", wing:"#4a5c82", head:"#43547a", bill:"#5d6472", feet:"#9aa3b4", cheek:"#ff9db0", tint:"#ffe0f0", gaze:[-1.4, 0.4], fit:"translate(6 6) scale(.9)",
    bm:`<path d="M26 92C40 100 60 102 80 96L78 104C60 110 40 108 24 100Z" fill="#b5532c"/><path d="M60 70C64 80 64 90 60 98" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round"/>`,
    hm:`<path d="M58 50C61 54 62 58 61 62" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round"/><path d="M52 24C58 22 64 22 70 24" fill="none" stroke="#c46a3c" stroke-width="2.6" stroke-linecap="round"/>`,
    hat:`<path d="M40 44C38 22 52 11 68 11S98 22 96 44" fill="none" ${sk(7)}/><path d="M40 44C38 22 52 11 68 11S98 22 96 44" fill="none" stroke="#3a3d4a" stroke-width="4.2" stroke-linecap="round"/>` +
      `<rect x="33" y="38" width="12" height="20" rx="5" fill="#ff6b5e" ${sk()}/><rect x="91" y="38" width="12" height="20" rx="5" fill="#ff6b5e" ${sk()}/>` +
      `<path d="M36 42V54M100 42V54" fill="none" stroke="#fff" stroke-width="1.6" stroke-linecap="round" opacity=".7"/>`,
    behind:`<g class="a-notes">${noteSvg(14, 30, 1)}${noteSvg(2, 52, 0.85)}${noteSvg(24, 12, 0.7)}</g>`,
    front:`<g class="a-late"><g transform="translate(104 24)"><path d="M-14 -10H14Q18 -10 18 -6V5Q18 9 14 9H-2L-8 15L-7 9H-14Q-18 9 -18 5V-6Q-18 -10 -14 -10Z" fill="#fff6e4" ${sk(1.8)}/>` +
      `<g fill="${OL}"><circle cx="-7" cy="0" r="2"/><circle cx="0" cy="0" r="2"/><circle cx="7" cy="0" r="2"/></g></g></g>` },

  // Redhead (rusty head, grey back, black chest, blue bill with a black tip) juggling numbered packets that
  // come down in the wrong order: 3, 1, 2
  reorder: { body:"#c9ccd4", wing:"#aeb2bc", head:"#b5532c", bill:"#8fb3d9", feet:"#9aa3b4", iris:"#ffd23f", tint:"#e2f5d0", gaze:[1.3, -1.1], fit:"translate(-2 8) scale(.9)",
    bm:`<path d="${CHEST_D}" fill="#2b2a3a"/><path d="M20 70C30 66 40 66 50 70M22 82C32 78 42 78 52 82" fill="none" stroke="#9ea3ae" stroke-width="1.8" stroke-linecap="round"/>`,
    hm:`<ellipse cx="56" cy="30" rx="10" ry="5" fill="#e07a4c" opacity=".6" transform="rotate(-25 56 30)"/>`,
    billm:`<path d="M80.500 53C83.500 54 84.600 56 84.500 57.500C84 59.200 82.400 60.400 80.500 61.200Z" fill="#241d3f"/>`,
    front:`<path d="M86 32C92 12 112 10 116 30" fill="none" ${sk(1.8)} stroke-dasharray="3 4" opacity=".55"/>` +
      `<g class="a-juggle">${packetSvg(88, 22, "3")}${packetSvg(103, 10, "1")}${packetSvg(110, 33, "2")}</g>` },

  // Wood duck (green crest, white face stripes, red eye, chestnut chest) holding a scratched CD: the disc
  // sticks and twitches back twice, then jumps ahead, and the same note trails behind three times
  audio_skip: { body:"#d9c08a", wing:"#3a3550", head:"#2f6b4f", bill:"#e8553a", feet:"#ffb02e", iris:"#e0402f", tint:"#f3e3ff", gaze:[1.3, -0.9], fit:"translate(-2 8) scale(.9)",
    bm:`<path d="${CHEST_D}" fill="#8a3b2a"/><g fill="#fff" opacity=".8"><circle cx="76" cy="80" r="1.4"/><circle cx="82" cy="90" r="1.4"/><circle cx="74" cy="96" r="1.4"/><circle cx="84" cy="100" r="1.2"/></g>` +
      `<path d="M64 66C67 78 67 94 63 106" fill="none" stroke="#fff" stroke-width="2.4" opacity=".85"/>`,
    hm:`<ellipse cx="58" cy="30" rx="10" ry="5" fill="#6a4fa8" opacity=".55" transform="rotate(-20 58 30)"/>` +
      `<path d="M88 31C76 24 58 24 44 32" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round"/><path d="M58 65C64 69 74 69 80 65" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round"/>`,
    behind:`<g class="a-notes">${noteSvg(25, 38, 1)}${noteSvg(14, 38, 0.72)}${noteSvg(3, 38, 0.45)}</g>`,
    front:`<g transform="translate(4 -4)"><g class="a-skip"><circle cx="103" cy="28" r="14" fill="#e6e9f0" ${sk(1.9)}/>` +
      `<path d="M93.5 22A11 11 0 0 1 107.5 18" fill="none" stroke="#9fd3ff" stroke-width="2.2" stroke-linecap="round" opacity=".9"/>` +
      `<path d="M112.5 34A11 11 0 0 1 98.5 38" fill="none" stroke="#f7a8d8" stroke-width="2.2" stroke-linecap="round" opacity=".9"/>` +
      `<circle cx="103" cy="28" r="6.5" fill="none" stroke="#b9bfcc" stroke-width="1.4"/><circle cx="103" cy="28" r="3.4" fill="#fff6e4" ${sk(1.5)}/>` +
      `<path d="M95 38L99 34L97 32L101.5 28.5" fill="none" ${sk(1.6)}/></g></g>` +
      `<g class="a-late"><path d="M111 47L115 51L111 55M116 47L120 51L116 55" fill="none" ${sk(2)}/></g>` },

  // Ruddy duck (chestnut, black cap, white cheek, sky-blue bill) turned right over, feet in the air, inside two
  // arrows that slowly go round: the screen is upside down
  flip: { body:"#a8552f", wing:"#8f4526", head:"#a8552f", bill:"#5fb4f0", feet:"#7f8aa8", tint:"#dff1ff", gaze:[-1.2, 1.2], fit:"translate(117 119) rotate(180) scale(.92)",
    hm:`<path d="M40 34C46 14 88 12 96 30C80 26 56 27 40 34Z" fill="#2b2a3a"/><ellipse cx="57" cy="56" rx="9" ry="7" fill="#fffdf6"/>`,
    bm:`<path d="M64.5 64C68 78 67 94 62 108" fill="none" stroke="#c97a4c" stroke-width="2.6" opacity=".8"/>`,
    front:`<g class="a-wheel"><path d="M10 64A50 50 0 0 1 56 10" fill="none" ${sk(2.4)}/><path d="M50 4L57 10L50 16" fill="none" ${sk(2.4)}/>` +
      `<path d="M110 56A50 50 0 0 1 64 110" fill="none" ${sk(2.4)}/><path d="M70 116L63 110L70 104" fill="none" ${sk(2.4)}/></g>` },

  // Shoveler (green head, white chest, chestnut flanks) facing the wrong way, its letter tiles mirrored and in
  // reverse order: typing comes out backwards
  reverse_typing: { body:"#fffdf6", wing:"#8fb3d9", head:"#1f6b4a", bill:"#2b2a3a", feet:"#ff9a2e", iris:"#ffd23f", tint:"#ffe6cc", fit:"translate(116 14) scale(-.9 .9)",
    bm:`<path d="M24 86C34 96 52 100 70 96L68 108C50 110 32 106 22 98Z" fill="#b5532c"/><path d="${BACK_D}" fill="#2b2a3a" opacity=".85"/>`,
    hm:`<ellipse cx="56" cy="30" rx="10" ry="5" fill="#4fae8c" opacity=".55" transform="rotate(-25 56 30)"/>`,
    front:tile(34, 4, -16, "A", "a-jug j0") + tile(68, -8, 6, "B", "a-jug j1") + tile(102, 6, 18, "C", "a-jug j2") +
      `<path d="M46 -3C52 -8 56 -9 58 -9M80 -8C86 -7 90 -4 93 -1" fill="none" ${sk(1.8)} stroke-dasharray="1 4.5"/>` },

  // Mallard drake (green head, white collar, grey body) gliding along with an app window, both leaving a trail
  // of fading ghost copies behind them that catch up late: laggy windows
  window_trail: { body:"#c9ccd4", wing:"#a9adb8", head:"#2f8a4f", bill:"#ffd23f", feet:"#ff9a2e", tint:"#e6f0ff", gaze:[1.5, -0.3], fit:"translate(10 6) scale(.88)",
    bm:`<path d="${CHEST_D}" fill="#7a4a3a"/><path d="M28 66C22 70 18 76 18 82" fill="none" stroke="#2b2a3a" stroke-width="3" stroke-linecap="round"/>`,
    hm:`<ellipse cx="56" cy="30" rx="10" ry="5" fill="#6fd39a" opacity=".55" transform="rotate(-25 56 30)"/>`,
    neck:`<path d="M46 66C60 73 78 73 92 66" fill="none" stroke="#fff" stroke-width="3.4" stroke-linecap="round"/>`,
    behind:`<g class="a-lagm">` +
      [[-30, ".18"], [-16, ".34"]].map(([dx, o]) => `<g transform="translate(${dx} 2)" opacity="${o}"><path d="${BODY_D}" fill="#e6f0ff" ${sk(1.8)} stroke-dasharray="3 4"/>` +
        `<circle cx="68" cy="44" r="27" fill="#e6f0ff" ${sk(1.8)} stroke-dasharray="3 4"/><rect x="88" y="74" width="30" height="24" rx="4" fill="#e6f0ff" ${sk(1.6)} stroke-dasharray="3 4"/></g>`).join("") + `</g>`,
    front:`<g transform="rotate(6 103 86)"><rect x="88" y="74" width="30" height="24" rx="4" fill="#fff" ${sk()}/><path d="M89 81V79A4 4 0 0 1 93 75H113A4 4 0 0 1 117 79V81Z" fill="#6aa9ff"/><path d="M88 81H118" ${sk(1.4)}/>` +
      `<circle cx="92.500" cy="78.200" r="1.300" fill="#ff6b5e"/><circle cx="96.500" cy="78.200" r="1.300" fill="#ffd23f"/><path d="M93 88H112M93 92.500H106" fill="none" stroke="#c9cfe6" stroke-width="2" stroke-linecap="round"/></g>` },

  // Any effect the page has no duck for yet
  generic: { body:"#fff0c4", wing:"#f6dfa0", bill:"#ffab2e", feet:"#ff9a2e", tint:"#e6e2d6",
    front:`<g transform="translate(101 17) rotate(10)"><circle r="13.500" fill="#fff6e4" ${sk()}/><text y="6.500" text-anchor="middle" font-weight="700" font-size="19" fill="${OL}">?</text></g>` },

  // ---- supporting cast ----
  duckling: { body:"#ffe36b", wing:"#ffd23f", bill:"#ff9a2e", feet:"#ff9a2e", tint:"#fff3c9", cheek:"#ff9a6b",
    hat:`<path d="M64 19C62 13 64 9 67 7M69 18C69 12 71 9 74 8M73 19C75 15 78 13 81 13" fill="none" ${sk(2.3)}/>` },
  happy: { body:"#ffe36b", wing:"#ffd23f", bill:"#ff9a2e", feet:"#ff9a2e", eye:"happy", tint:"#c9f1e2", cheek:"#ff9a6b", wingUp:true,
    hat:`<path d="M64 19C62 13 64 9 67 7M69 18C69 12 71 9 74 8M73 19C75 15 78 13 81 13" fill="none" ${sk(2.3)}/>`,
    front:`<g class="a-twinkle">${star(22, 30, 1.5)}${star(108, 22, 1.2, "#fff6e4")}${star(104, 78, 1)}${star(14, 70, 0.9, "#fff6e4")}</g>` },
  unplugged: { body:"#fffdf6", wing:"#efe6d4", bill:"#ffab2e", feet:"#ff9a2e", eye:"flat", brow:OL, tint:"#ffd2cc",
    front:`<path d="M62 92C74 106 96 104 102 86" fill="none" ${sk(5.4)}/><path d="M62 92C74 106 96 104 102 86" fill="none" stroke="#6b7198" stroke-width="2.8" stroke-linecap="round"/>` +
      `<g transform="translate(103 76) rotate(14)"><path d="M-4 -8V-16M4 -8V-16" fill="none" ${sk(3)}/><rect x="-8.500" y="-8" width="17" height="16" rx="4" fill="#fff6e4" ${sk()}/></g>` +
      `<path d="M96 52L100 58M110 50V57M122 54L118 59" fill="none" ${sk(2.2, "#ff5a79")}/>` },
  // The duck that carries the board's announcement banner
  carrier: { body:"#fffdf6", wing:"#efe6d4", bill:"#ffab2e", feet:"#ff9a2e", tint:"#cfe6ff", flying:true,
    hat:`<path d="M42 33C39 41 40 51 44 59C48 59 51 57 52 53C50 47 49 40 50 33Z" fill="#8a5a36" ${sk()}/><path d="M41 36C40 18 54 11 68 11S96 18 95 36C77 29 59 29 41 36Z" fill="#8a5a36" ${sk()}/><path d="M56 14C62 12.600 68 12.600 74 14" fill="none" stroke="#6b4426" stroke-width="2" stroke-linecap="round"/>`,
    face:`<path d="M40 43H51M92.400 43H96" fill="none" stroke="#6b4426" stroke-width="3.6" stroke-linecap="round"/><g fill="#bfe6ff" fill-opacity=".32" stroke="#6b4426" stroke-width="3"><circle cx="61" cy="43" r="10.600"/><circle cx="83" cy="43" r="9.600"/></g><path d="M71.600 43H73.400" stroke="#6b4426" stroke-width="3"/>`,
    neck:`<g class="a-scarf"><path d="M48 65C36 63 22 62 8 68L11 77C23 72 35 73 48 75Z" fill="#ff6b5e" ${sk()}/></g><path d="M46 63C60 72 78 72 92 63L94 71C78 80 60 80 44 71Z" fill="#ff6b5e" ${sk()}/>` },
  // The duck general, the operator panel's mascot (no emblems: the hat badge is a plain brass oval)
  general: { body:"#6f7d52", wing:"#5d6b44", head:"#fffdf6", bill:"#ffab2e", feet:"#3a3d32", eye:"stern", tint:"#d8dcc0", point:true,
    bm:`<path d="M66 62C70 78 69 94 64 110" fill="none" stroke="#4a5636" stroke-width="2.2"/><path d="M20 93C42 100 68 100 90 93V100.500C68 107.500 42 107.500 20 100.500Z" fill="#6b4a2c"/>` +
      `<g fill="#f3c23a" ${sk(1.1)}><circle cx="59" cy="76" r="2.700"/><circle cx="58.500" cy="86" r="2.700"/><circle cx="76" cy="76" r="2.700"/><circle cx="76.500" cy="86" r="2.700"/><rect x="62" y="93.500" width="11" height="9" rx="1.600"/></g>` +
      `<path d="M79 70H85V77L82 79.500L79 77Z" fill="#e5483f" ${sk(1.1)}/><circle cx="82" cy="82.500" r="3.200" fill="#f3c23a" ${sk(1.1)}/>`,
    neck:`<path d="M44 66Q49 60.500 54 66T64 66T74 66T84 66T94 66V73Q89 78.500 84 73T74 73T64 73T54 73T44 73Z" fill="#b9bec9" ${sk()}/>`,
    hat:`<path d="M42 30C37 36 35 48 38 59C42 60 46 58 47.500 54C46 46 45.500 38 47 30Z" fill="#b9bec9" ${sk()}/><path d="M94 30C98.500 36 99.500 46 97.500 55C94.500 56 91.500 55 90.500 52C91.500 44 91.500 37 91 30Z" fill="#b9bec9" ${sk()}/>` +
      `<path d="M41 35C39 16 53 5 68 5S97 16 95 35C77 28 59 28 41 35Z" fill="#8a8f9c" ${sk()}/><path d="M42.500 36.500C59 29.500 77 29.500 93.500 36.500L94.500 24C77 17.500 59 17.500 41.500 24Z" fill="#b9bec9" ${sk()}/>` +
      `<path d="M50 24.500V30M58 22.500V28M78 22.500V28M86 24.500V30" fill="none" stroke="#8a8f9c" stroke-width="1.6" stroke-linecap="round"/><ellipse cx="68" cy="26" rx="4" ry="4.600" fill="#f3c23a" ${sk(1.4)}/>` +
      `<path d="M64 6C61 1 64 -1 68 2C72 -1 75 1 72 6Z" fill="#6f747e" ${sk(1.6)}/>`,
    face:`<path d="M59.500 57C63 51.500 70 51.500 73.500 55.500C77 51.500 84 51.500 87.500 57C83.500 61.500 77.500 61.500 73.500 58C69.500 61.500 63.500 61.500 59.500 57Z" fill="#e3e6ee" ${sk(1.7)}/>` }
};
const SPECIES_OF = {
  "input.key_lag":"key_lag", "input.key_shift":"key_shift", "input.mouse_lag":"mouse_lag", "input.mouse_mirror":"mouse_mirror",
  "input.stale_click":"stale_click", "input.drunk_cursor":"drunk_cursor", "input.layout_drift":"layout_drift",
  "input.backspace_betrayal":"backspace_betrayal", "window.drift":"window_drift", "display.freeze":"freeze",
  "display.cursor_lag":"cursor_lag", "display.cursor_mirror":"cursor_mirror", "app.stutter":"stutter",
  "display.color_swap":"colour_swap", "time.clock_swarm":"clock_swarm", "audio.lag":"audio_lag", "audio.skip":"audio_skip", "network.reorder":"reorder",
  "display.flip":"flip", "input.reverse_typing":"reverse_typing", "display.window_trail":"window_trail",
  "display.ducks":"duckling"
};

// One duck, as the inner SVG of a 120 x 120 box. o.mood "sleep" closes the eyes and drops the props.
function duckInner(key, o) {
  o = o || {};
  const base = DK[key] || DK.generic;
  if (base.pair) {
    return `<path d="M60 6V116" fill="none" ${sk(2)} stroke-dasharray="2 6" opacity=".7"/>` +
      `<g transform="translate(59 27) scale(-.62 .62)">${duckInner("tufted", { noFit:true })}</g>` +
      `<g class="dk-sub" style="--lag:.5s" transform="translate(61 27) scale(.62)">${duckInner("tufted_neg", { noFit:true })}</g>` +
      `<path transform="translate(17 8)" d="M0 0V16L4.2 12.4L7 18.6L10 17.2L7.2 11.2H12.6Z" fill="#fff" ${sk(1.7)}/>` +
      `<path class="a-ghost" transform="translate(103 8) scale(-1 1)" d="M0 0V16L4.2 12.4L7 18.6L10 17.2L7.2 11.2H12.6Z" fill="#fff" fill-opacity=".35" ${sk(1.7)} stroke-dasharray="2.200 2.600"/>`;
  }
  const s = Object.assign({ head:base.body, wing:base.body, cheek:"#ff9db0" }, base);
  const sleep = o.mood === "sleep";
  if (sleep) { s.eye = "closed"; s.front = zed(96, 26, 0.9, 0) + zed(104, 14, 1.2, 1); s.behind = ""; s.over = ""; s.face = key === "general" ? s.face : ""; }
  if (o.noProps) { s.front = ""; s.behind = ""; s.over = ""; }
  if (o.eye) s.eye = o.eye;
  const sub = k => (s[k] || "").replace("%duckling%", () => duckInner("duckling", { noFit:true }));
  const feet = s.feet ? `<g class="dk-feet"><path class="dk-foot f0" d="M39 111.500C39 105.500 53 105.500 53 111.500C50 114.500 42 114.500 39 111.500Z" fill="${s.feet}" ${sk()}/>` +
    `<path class="dk-foot f1" d="M57 111.500C57 105.500 71 105.500 71 111.500C68 114.500 60 114.500 57 111.500Z" fill="${s.feet}" ${sk()}/></g>` : "";
  let wing;
  if (s.flying) wing = `<g class="dk-wing a-flap"><path d="M65 82C59 60 42 44 25 39C22 55 31 76 49 88Z" fill="${s.wing}" ${sk()}/><path d="M38 56C42 64 48 72 55 78" fill="none" ${sk(1.6)} opacity=".45"/></g>`;
  else if (s.point) wing = `<g class="dk-wing"><path d="M58 81C70 76 84 76 97 80L96 90C84 87 72 88 61 93Z" fill="${s.wing}" ${sk()}/><path d="M96 79.500L108 84.500L96 90.500Z" fill="#fffdf6" ${sk()}/><rect x="60" y="77" width="15" height="6.500" rx="2.500" fill="#f3c23a" ${sk(1.5)}/></g>`;
  else if (s.wingUp) wing = `<g class="dk-wing"><path d="M64 84C54 76 44 62 42 50C52 52 62 62 68 76Z" fill="${s.wing}" ${sk()}/></g>`;
  else wing = `<g class="dk-wing"><path d="${WING_D}" fill="${s.wing}" ${sk()}/>${s.wm || `<path d="M45 90C51 93 57 92 62 88" fill="none" ${sk(1.6)} opacity=".4"/>`}</g>`;
  const farWing = s.flying ? `<g class="dk-wing a-flap far"><path d="M70 78C70 58 60 42 46 34C40 50 46 68 60 82Z" fill="${s.wing}" ${sk()}/></g>` : "";
  const g = o.gaze || s.gaze || [0, 0];
  const eyes = `<g class="dk-eyes" style="--gx:${g[0]};--gy:${g[1]}">${eyeSvg(61, 43, 7.4, 8.2, s)}${eyeSvg(83, 43, 6.6, 8, s)}</g>`;
  const billd = s.billd || BILL_D;
  const bill = `<g class="dk-bill"><ellipse class="dk-mouth" cx="73.500" cy="61" rx="6.500" ry="4" fill="#a8323a"/><path class="dk-jaw" d="M65.500 58C68 63.500 79 63.500 81.500 58Z" fill="${s.bill}" ${sk()}/>` +
    `<path d="${billd}" fill="${s.bill}" ${sk()}/>${s.billm || ""}<path d="M68 58.200Q73.500 61 79 58.200" fill="none" ${sk(1.3)} opacity=".5"/></g>`;
  const cheeks = `<g clip-path="url(#dk-ch)" opacity=".8"><ellipse cx="52.500" cy="55" rx="5.200" ry="3.400" fill="${s.cheek}"/><ellipse cx="90" cy="54.500" rx="4" ry="3.200" fill="${s.cheek}"/></g>`;
  const inner =
    sub("behind") +
    `<g class="dk-all${s.still ? " still" : ""}">` + farWing + (s.tail || "") + (s.under || "") + feet +
      `<path d="${BODY_D}" fill="${s.body}"/>` + (s.bm ? `<g clip-path="url(#dk-cb)">${s.bm}</g>` : "") + `<path d="${BODY_D}" fill="none" ${sk()}/>` +
      (s.mid || "") + wing +
      `<g class="dk-head">` + (s.back || "") + `<circle cx="68" cy="44" r="27" fill="${s.head}"/>` + (s.hm ? `<g clip-path="url(#dk-ch)">${s.hm}</g>` : "") +
        `<circle cx="68" cy="44" r="27" fill="none" ${sk()}/>` + cheeks + eyes + bill + (s.face || "") + (s.hat || "") + `</g>` +
      (s.neck || "") + (sleep ? "" : "") +
    `</g>` + sub("front") + (s.over || "");
  return s.fit && !o.noFit ? `<g transform="${s.fit}">${inner}</g>` : inner;
}

// A whole duck as an <svg>. seed gives each duck its own rhythm, so the cast is never in step.
function duckSvg(key, cls, seed, o) {
  const k = DK[key] ? key : "generic", n = (seed == null ? 0 : seed) + k.length * 3;
  const bp = (2.7 + ((n * 37) % 13) / 10).toFixed(2), ph = (-((n * 53) % 31) / 10).toFixed(2);
  const kp = (3.4 + ((n * 29) % 27) / 10).toFixed(2), kd = (-((n * 17) % 41) / 10).toFixed(2);
  return `<svg class="dk dk-${k} ${cls || ""}" viewBox="0 0 120 120" aria-hidden="true" style="--bp:${bp}s;--ph:${ph}s;--kp:${kp}s;--kd:${kd}s">${duckInner(k, o)}</svg>`;
}
const duckFor = (effect, cls, seed, o) => duckSvg(SPECIES_OF[effect] || "generic", cls, seed, o);
const tintFor = effect => (DK[SPECIES_OF[effect]] || DK.generic).tint;

// ---------- small icons ----------
// A slice of bread: the currency. 10 credits buy one.
const BREAD_D = "M5 10.500C2.800 10.500 1.500 8.600 1.500 6.500C1.500 3.600 4 1.500 7.500 1.500H16.500C20 1.500 22.500 3.600 22.500 6.500C22.500 8.600 21.200 10.500 19 10.500V20C19 21.400 18 22.500 16.500 22.500H7.500C6 22.500 5 21.400 5 20Z";
const breadIcon = cls => `<svg class="bread ${cls || ""}" viewBox="0 0 24 24" aria-hidden="true"><path d="${BREAD_D}" fill="#ffe2a0" stroke="#b9691f" stroke-width="2.400" stroke-linejoin="round"/><path d="M9 14.500H15" stroke="#e0a85a" stroke-width="2" stroke-linecap="round"/></svg>`;
const ICONS = {
  phone:`<rect x="6.500" y="2.500" width="11" height="19" rx="2.800" fill="none" stroke="currentColor" stroke-width="2.200"/><circle cx="12" cy="17.800" r="1.300" fill="currentColor"/>`,
  monitor:`<rect x="2.500" y="4" width="19" height="12.500" rx="2.400" fill="none" stroke="currentColor" stroke-width="2.200"/><path d="M8 20.500H16M12 16.500V20.500" stroke="currentColor" stroke-width="2.200" stroke-linecap="round"/>`,
  foot:`<path d="M12 22V14.500C7.500 12.500 4.800 8.500 4.500 3.500L8.700 7.200L12 2L15.300 7.200L19.500 3.500C19.200 8.500 16.500 12.500 12 14.500" fill="currentColor" stroke="currentColor" stroke-width="2.200" stroke-linejoin="round" stroke-linecap="round"/>`,
  loop:`<path d="M6.500 12C6.500 9 8.500 7.500 10.500 7.500C14.500 7.500 17.500 16.500 21.500 16.500C23.500 16.500 25.500 15 25.500 12S23.500 7.500 21.500 7.500C17.500 7.500 14.500 16.500 10.500 16.500C8.500 16.500 6.500 15 6.500 12Z" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"/>`,
  sync:`<path d="M19.500 9A8 8 0 0 0 5 8.500M4.500 15A8 8 0 0 0 19 15.500" fill="none" stroke="currentColor" stroke-width="2.500" stroke-linecap="round"/><path d="M5 3.500V8.500H10M19 20.500V15.500H14" fill="none" stroke="currentColor" stroke-width="2.500" stroke-linecap="round" stroke-linejoin="round"/>`
};
const icon = (name, cls) => `<svg class="ic ${cls || ""}" viewBox="${name === "loop" ? "0 0 32 24" : "0 0 24 24"}" aria-hidden="true">${ICONS[name]}</svg>`;
const eggSvg = cls => `<svg class="egg ${cls || ""}" viewBox="0 0 60 70" aria-hidden="true"><path d="M30 5C43 5 54 24 54 41C54 56 44 65 30 65S6 56 6 41C6 24 17 5 30 5Z" fill="#fff6e4" ${sk(2.6)}/><ellipse cx="21" cy="26" rx="5" ry="8" fill="#fff" opacity=".8" transform="rotate(20 21 26)"/><circle cx="38" cy="46" r="3" fill="#f0dfb8"/><circle cx="26" cy="52" r="2" fill="#f0dfb8"/><circle cx="41" cy="30" r="2" fill="#f0dfb8"/></svg>`;
// An empty shell: a challenge beat that has gone by. Deliberately dull, so it can never read as a hit.
const shellSvg = cls => `<svg class="shell ${cls || ""}" viewBox="0 0 60 70" aria-hidden="true"><path d="M8 45L16 39L23 46L30 38L37 46L44 39L52 45C51 57 43 65 30 65S9 57 8 45Z" fill="#fff6e4" ${sk(2.6)}/><circle cx="38" cy="53" r="3" fill="#f0dfb8"/><circle cx="25" cy="56" r="2" fill="#f0dfb8"/></svg>`;

// ---------- the radiation trefoil ----------
// Drawn as geometry (never an emoji or a font glyph): a centre disc of radius R/5 and three 60 degree
// blades from 1.5 R/5 out to R, one pointing straight down, with 60 degree gaps between them.
function trefoilD(cx, cy, R) {
  const d = R / 5, ri = 1.5 * d, f = v => v.toFixed(2);
  const pt = (rad, deg) => f(cx + rad * Math.cos(deg * Math.PI / 180)) + " " + f(cy - rad * Math.sin(deg * Math.PI / 180));
  let p = `M${f(cx + d)} ${f(cy)}A${f(d)} ${f(d)} 0 1 0 ${f(cx - d)} ${f(cy)}A${f(d)} ${f(d)} 0 1 0 ${f(cx + d)} ${f(cy)}Z`;
  for (const a of [270, 30, 150]) p += `M${pt(ri, a - 30)}L${pt(R, a - 30)}A${f(R)} ${f(R)} 0 0 0 ${pt(R, a + 30)}L${pt(ri, a + 30)}A${f(ri)} ${f(ri)} 0 0 1 ${pt(ri, a - 30)}Z`;
  return p;
}
// The launch button face: red dome, yellow inset, black trefoil, crisp and centred.
const launchFace = (cx, cy, r) => `<circle cx="${cx}" cy="${cy}" r="${r}" fill="#d3261c" stroke="#5e0d0a" stroke-width="${(r * 0.06).toFixed(2)}"/>` +
  `<path d="M${cx - r * 0.78} ${cy - r * 0.3}A${r * 0.84} ${r * 0.84} 0 0 1 ${cx + r * 0.3} ${cy - r * 0.78}" fill="none" stroke="#ff8a7a" stroke-width="${(r * 0.09).toFixed(2)}" stroke-linecap="round" opacity=".8"/>` +
  `<circle cx="${cx}" cy="${cy}" r="${(r * 0.68).toFixed(2)}" fill="#ffd21f" stroke="#17170f" stroke-width="${(r * 0.05).toFixed(2)}"/><path d="${trefoilD(cx, cy, r * 0.54)}" fill="#17170f"/>`;
// The small mark used wherever rm -rf is named: board chips, the announcement, operator rows, the phone's jump chip.
// (The launch plate itself and the board's doomsday block are nuke-card.js.)
const nukeIcon = cls => `<svg class="nki ${cls || ""}" viewBox="0 0 48 48" aria-hidden="true"><rect x="1.500" y="1.500" width="45" height="45" rx="10" fill="url(#hz)" stroke="#17170f" stroke-width="2"/><circle cx="24" cy="24" r="19.500" fill="#17170f"/>${launchFace(24, 24, 17)}</svg>`;
